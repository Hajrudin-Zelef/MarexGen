package main

// Lot 19-44 : un Python gardé en mémoire (src/service_rapide.py) répond aux
// commandes courtes des pages Documents, Agenda, Notes, Prix et Tableur. Les
// longues (PDF, Word, recherche de prix…) gardent leur propre processus, donc
// leur propre cœur, et ne font attendre personne.
//
// Il ne peut pas bloquer l'app : occupé, arrêté ou absent, l'appelant lance un
// Python comme avant. Une seule règle : une écriture déjà envoyée n'est jamais
// relancée ailleurs, elle serait faite deux fois.

import (
	"bufio"
	"encoding/json"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"time"
	"unicode"

	"marexgen/win/socle"
)

const (
	attenteRapide = 150 * time.Millisecond // son tour ; au-delà, un autre Python ira plus vite
	delaiRapide   = 20 * time.Second       // une commande courte qui dure est bloquée
	delaiDepart   = 30 * time.Second
	pauseDepart   = 5 * time.Second // entre deux départs ratés
	appelsParVie  = 2000            // puis un Python neuf : la mémoire ne grossit pas sans fin
)

// commandesRapides : vrai = lecture seule, relançable sans risque.
var commandesRapides = map[string]map[string]bool{
	"documents.py": {
		"types": true, "champs": true, "formulaire": true, "valider": true, "reglages-lire": true,
		"liste": true, "brouillons-lister": true, "brouillon-lire": true, "clients-lister": true,
		"sites-lire": true, "suivi-lire": true, "contrats-lister": true, "contrats-lecture": true,
		"document-ouvrir": true, "apercu-donnees": true, "modeles-lire": true, "modeles-apercu": true,
		"brouillon-ecrire": false, "brouillon-supprimer": false, "client-ecrire": false,
		"client-supprimer": false, "suivi-ecrire": false, "suivi-supprimer": false,
		"suivi-reglage": false, "contrats-action": false,
	},
	"agenda.py": {
		"lister": true, "ecrire": false, "supprimer": false, "restaurer": false,
		"pas-besoin": false, "rythme-refuser": false,
	},
	"notes.py": {"lister": true, "lire": true, "ecrire": false, "supprimer": false},
	"prix.py": {
		"fournisseurs-lire": true, "historique": true, "calculer": true,
		"fournisseurs-ecrire": false, "noter": false, "oublier": false,
	},
	"tableur_service.py": {
		"liste": true, "ouvrir": true, "brouillon-lire": true,
		"brouillon-ecrire": false, "brouillon-supprimer": false, "enregistrer": false,
	},
}

type demandeRapide struct {
	Module string            `json:"module"`
	Args   []string          `json:"args"`
	Entree string            `json:"entree"`
	Env    map[string]string `json:"env,omitempty"`
}

type reponseRapide struct {
	Pret   bool   `json:"pret"`
	Code   int    `json:"code"`
	Sortie string `json:"sortie"`
	Panne  string `json:"panne"`
}

var (
	errRapideOccupe = errors.New("python rapide occupé") // rien n'a été envoyé
	errRapidePerdu  = errors.New("python rapide arrêté") // pendant la commande
)

type pythonRapide struct {
	preparer func() *exec.Cmd
	tour     chan struct{} // une place : une commande à la fois

	// Protégés par la place.
	entree io.WriteCloser
	lignes chan []byte // fermé quand le processus s'arrête
	appels int

	mu     sync.Mutex
	cmd    *exec.Cmd
	ferme  bool
	depart time.Time
}

func nouveauPythonRapide(preparer func() *exec.Cmd) *pythonRapide {
	p := &pythonRapide{preparer: preparer, tour: make(chan struct{}, 1)}
	p.tour <- struct{}{}
	return p
}

// Chauffer démarre le processus en arrière-plan, s'il ne tourne pas.
func (p *pythonRapide) Chauffer() {
	go func() {
		defer socle.Rattraper("démarrage du Python rapide")
		<-p.tour
		defer func() { p.tour <- struct{}{} }()
		p.demarrer()
	}()
}

// demarrer : place tenue.
func (p *pythonRapide) demarrer() {
	if p.entree != nil {
		return
	}
	p.mu.Lock()
	if p.ferme || time.Since(p.depart) < pauseDepart {
		p.mu.Unlock()
		return
	}
	p.depart = time.Now()
	cmd := p.preparer()
	entree, err1 := cmd.StdinPipe()
	sortie, err2 := cmd.StdoutPipe()
	if errors.Join(err1, err2) != nil || cmd.Start() != nil {
		p.mu.Unlock()
		return
	}
	p.cmd = cmd
	p.mu.Unlock()
	lignes := make(chan []byte, 1)
	go func() {
		defer socle.Rattraper("lecture du Python rapide")
		defer close(lignes)
		lecteur := bufio.NewReaderSize(sortie, 1<<16)
		for {
			ligne, err := lecteur.ReadBytes('\n')
			if err != nil {
				break
			}
			lignes <- ligne
		}
		_ = cmd.Wait()
	}()
	p.entree, p.lignes, p.appels = entree, lignes, 0
	if rep, err := p.lire(delaiDepart); err != nil || !rep.Pret {
		p.arreter()
	}
}

func (p *pythonRapide) lire(delai time.Duration) (reponseRapide, error) {
	var rep reponseRapide
	horloge := time.NewTimer(delai)
	defer horloge.Stop()
	select {
	case ligne, ouvert := <-p.lignes:
		if !ouvert {
			return rep, errRapidePerdu
		}
		return rep, json.Unmarshal(ligne, &rep)
	case <-horloge.C:
		return rep, errRapidePerdu
	}
}

// arreter : place tenue. Le prochain appel repartira d'un processus neuf.
func (p *pythonRapide) arreter() {
	if p.entree == nil {
		return
	}
	_ = p.entree.Close()
	p.tuer()
	for range p.lignes { // le lecteur finit toujours : le processus est mort
	}
	p.entree, p.lignes = nil, nil
}

func (p *pythonRapide) tuer() {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.cmd != nil && p.cmd.Process != nil {
		_ = p.cmd.Process.Kill()
	}
}

func (p *pythonRapide) Demander(d demandeRapide) (reponseRapide, error) {
	horloge := time.NewTimer(attenteRapide)
	defer horloge.Stop()
	select {
	case <-p.tour:
	case <-horloge.C:
		return reponseRapide{}, errRapideOccupe
	}
	defer func() { p.tour <- struct{}{} }()
	if p.entree == nil {
		p.Chauffer() // prêt pour la suivante ; celle-ci n'attend pas
		return reponseRapide{}, errRapideOccupe
	}
	brut, err := json.Marshal(d)
	if err != nil {
		return reponseRapide{}, errRapideOccupe
	}
	// Un Python figé ne lirait pas une longue demande : l'envoi a son délai aussi.
	garde := time.AfterFunc(delaiRapide, p.tuer)
	defer garde.Stop()
	if _, err := p.entree.Write(append(brut, '\n')); err != nil {
		p.arreter()
		p.Chauffer()
		return reponseRapide{}, errRapidePerdu
	}
	rep, err := p.lire(delaiRapide)
	p.appels++
	if err != nil || p.appels >= appelsParVie {
		p.arreter()
		p.Chauffer()
	}
	return rep, err
}

// Fermer : à la fin de l'app, sans attendre son tour.
func (p *pythonRapide) Fermer() {
	p.mu.Lock()
	p.ferme = true
	p.mu.Unlock()
	p.tuer()
}

// demarrerPythonRapide : appelé une fois par main ; sans lui (tests), chaque
// commande garde son processus.
func (a *App) demarrerPythonRapide() {
	a.rapide = nouveauPythonRapide(func() *exec.Cmd {
		python := a.pythonMedia
		if python == "" {
			python = "python"
		}
		script := filepath.Join("src", "service_rapide.py")
		if a.scriptMedia != "" {
			script = filepath.Join(filepath.Dir(a.scriptMedia), "service_rapide.py")
		}
		cmd := exec.Command(python, script)
		env := append(os.Environ(), "PYTHONIOENCODING=utf-8", "MAREXGEN_PID="+strconv.Itoa(os.Getpid()))
		if a.dossierApp != "" {
			env = append(env, "MAREXGEN_APP="+a.dossierApp)
		} else {
			env = append(env, a.envMedia...)
		}
		cmd.Env = env // sans la clé de l'appli : elle part avec chaque demande
		cmd.Dir = a.dirMedia
		sansConsole(cmd)
		return cmd
	})
	a.rapide.Chauffer()
}

// repondreVite : fait=false, l'appelant lance un Python comme avant.
func (a *App) repondreVite(script string, stdin []byte, args []string) (rep map[string]any, fait bool, err error) {
	if a.rapide == nil || len(args) == 0 {
		return nil, false, nil
	}
	lecture, connue := commandesRapides[script][args[0]]
	if !connue {
		return nil, false, nil
	}
	d := demandeRapide{Module: strings.TrimSuffix(script, ".py"), Args: args, Entree: string(stdin)}
	if cle := a.clePourDocuments(); cle != "" {
		d.Env = map[string]string{"MAREXGEN_CLE_APPLI": cle}
	}
	r, err := a.rapide.Demander(d)
	if errors.Is(err, errRapideOccupe) {
		return nil, false, nil
	}
	if err == nil && r.Panne == "" {
		ligne := strings.TrimSpace(r.Sortie)
		if i := strings.LastIndexByte(ligne, '\n'); i >= 0 {
			ligne = ligne[i+1:]
		}
		if json.Unmarshal([]byte(ligne), &rep) == nil && rep != nil {
			return rep, true, nil
		}
	}
	if lecture {
		return nil, false, nil
	}
	return map[string]any{"erreur": script + " indisponible"}, true, errRapidePerdu
}

// seuilLent : au-delà, la personne attend vraiment.
const seuilLent = time.Second

// chronoScript : le script et sa commande, jamais les données.
func chronoScript(script string, args []string) func() {
	if len(args) > 0 {
		script += " " + args[0]
	}
	return socle.Chrono(script, seuilLent)
}

// NoterLenteur : l'écran s'est figé (Chat.tsx). Le nom de la page seulement.
func (a *App) NoterLenteur(page string, ms int) {
	page = strings.Map(func(r rune) rune {
		if unicode.IsLetter(r) || r == ' ' {
			return r
		}
		return -1
	}, page)
	if r := []rune(page); len(r) > 30 {
		page = string(r[:30])
	}
	if ms > 0 && ms < 600_000 {
		socle.Lenteur("écran figé, "+page, time.Duration(ms)*time.Millisecond)
	}
}

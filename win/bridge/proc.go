// Package bridge : supervision du pont Python (src/bridge.py) par l'app Go.
//
// Le pont parle JSON Lines sur stdin/stdout (voir src/bridge_protocol.py) :
// une ligne = un objet {"name": str, **args} ; les commandes Go→pont portent
// en plus "id" (corrélation), le pont répond {"name": "ok"/"erreur", "id": ...}
// et émet des événements purs. Tous les messages lus arrivent sur le canal de
// Pont.Evenements().
//
// Aucune dépendance Wails à ce stade : la couche Wails (Task 7) consommera
// Evenements() et Crashes() et fera le pont vers le frontend.
package bridge

import (
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"marexgen/win/socle"
)

// ProcessusPont est l'unité supervisée par le Superviseur — le contrat que
// Pont réalise, réduit à ce que la boucle de supervision utilise (et ce que
// les tests remplacent par une fausse unité).
type ProcessusPont interface {
	Demarrer() error
	Attendre() error // bloque jusqu'à la mort du processus courant
	Arreter()        // arrêt volontaire (ne compte pas comme un crash)
}

// Pont lance un processus du pont Python et parle JSON Lines avec lui.
//
// Le canal de Evenements() est créé une fois pour toutes : il reste le même
// pendant toute la vie du Pont, relances comprises (la supervision peut donc
// recréer le processus sans que l'UI perde son abonnement).
type Pont struct {
	argv     []string
	dir      string
	stderrIO io.Writer
	env      []string // variables d'environnement ajoutées au lancement (DefinirEnv)

	evenements chan map[string]any

	mu       sync.Mutex // protège les champs ci-dessous
	ecritMu  sync.Mutex // un seul écrivain à la fois sur stdin
	compteur atomicID   // ids de corrélation des commandes
	cmd      *exec.Cmd
	stdin    io.WriteCloser
	enCours  bool
	termine  chan struct{} // fermé quand le processus courant est mort
	errFin   error         // erreur de fin du processus courant (lue après termine)
}

// atomicID : compteur d'ids de corrélation, incrémenté atomiquement.
type atomicID struct {
	mu sync.Mutex
	n  int
}

func (a *atomicID) suivant() int {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.n++
	return a.n
}

// NouveauPont prépare un pont qui lancera cmdPython (forme quotée shell, voir
// decouperCommande — p. ex. `"C:\Python\python.exe" src/bridge.py`) dans
// travailDir. La commande ne porte jamais de mot de passe (Global Constraints).
func NouveauPont(cmdPython, travailDir string) *Pont {
	return nouveauPont(decouperCommande(cmdPython), travailDir, os.Stderr)
}

// DefinirStderr remplace la destination du stderr du pont (défaut :
// os.Stderr, perdu dans l'exe GUI sans console — lot stabilité : main.go y
// branche pont.log). À poser avant Demarrer ; chaque relance le réutilise.
func (p *Pont) DefinirStderr(w io.Writer) {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.stderrIO = w
}

// tailleLogMax : au-delà, pont.log tourne au démarrage (un seul ancien,
// pont.log.1, est gardé).
const tailleLogMax = 5 << 20 // 5 Mo

// OuvrirLogPont ouvre (en ajout) pont.log dans dossier, après rotation
// simple si le fichier existant dépasse 5 Mo : renommé pont.log.1 (l'ancien
// .1 est écrasé). Le dossier est créé au besoin.
func OuvrirLogPont(dossier string) (*os.File, error) {
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		return nil, err
	}
	chemin := filepath.Join(dossier, "pont.log")
	if st, err := os.Stat(chemin); err == nil && st.Size() > tailleLogMax {
		_ = os.Remove(chemin + ".1")
		_ = os.Rename(chemin, chemin+".1") // échec = on continue en ajout
	}
	return os.OpenFile(chemin, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o600)
}

// DefinirEnv ajoute des variables d'environnement au processus du pont
// (additionnées à l'environnement du processus Go). Le pont Python en a besoin
// avant son premier import : PYTHONIOENCODING=utf-8 (son stdout est une pipe,
// qui sinon prend la codepage locale — sous Windows surtout) et les chemins du
// harnais dans les tests. À poser avant Demarrer ; chaque relance repart de la
// liste complète.
func (p *Pont) DefinirEnv(env ...string) {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.env = append(p.env, env...)
}

// decouperCommande découpe une chaîne de commande en argv à la shell : un
// segment entre guillemets doubles ou simples forme un seul mot. Convention
// figée Task 7 — nécessaire pour un chemin Python contenant des espaces
// (p. ex. "C:\Program Files\…"). Les backslashes ne sont PAS des échappements
// (chemins Windows tels quels) ; un guillemet non fermé absorbe le reste de la
// chaîne. Sans guillemets, comportement historique : découpage sur les espaces.
func decouperCommande(s string) []string {
	var mots []string
	var mot strings.Builder
	ouvert := rune(0) // guillemet courant ('"' ou '\''), 0 sinon
	for _, r := range s {
		switch {
		case ouvert != 0:
			if r == ouvert {
				ouvert = 0
			} else {
				mot.WriteRune(r)
			}
		case r == '"' || r == '\'':
			ouvert = r
		case r == ' ' || r == '\t':
			if mot.Len() > 0 {
				mots = append(mots, mot.String())
				mot.Reset()
			}
		default:
			mot.WriteRune(r)
		}
	}
	if mot.Len() > 0 {
		mots = append(mots, mot.String())
	}
	return mots
}

// nouveauPont : variante interne à argv direct, pour les tests (commande
// injectable sans vrai Python).
func nouveauPont(argv []string, dir string, stderr io.Writer) *Pont {
	return &Pont{
		argv:       argv,
		dir:        dir,
		stderrIO:   stderr,
		evenements: make(chan map[string]any, tailleFileEvenements),
	}
}

// Demarrer lance le processus du pont et la goroutine de lecture. Erreur si le
// pont est déjà en cours ou si le lancement échoue.
func (p *Pont) Demarrer() error {
	p.mu.Lock()
	if p.enCours {
		p.mu.Unlock()
		return errors.New("pont déjà démarré")
	}
	if len(p.argv) == 0 {
		p.mu.Unlock()
		return errors.New("commande du pont vide")
	}
	cmd := exec.Command(p.argv[0], p.argv[1:]...)
	preparerArbre(cmd) // groupe de processus (non-Windows) : tuerArbre vise tout l'arbre
	cmd.Dir = p.dir
	if len(p.env) > 0 {
		cmd.Env = append(os.Environ(), p.env...)
	}
	if p.stderrIO != nil {
		cmd.Stderr = p.stderrIO
	}
	stdin, err := cmd.StdinPipe()
	if err != nil {
		p.mu.Unlock()
		return err
	}
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		p.mu.Unlock()
		return err
	}
	if err := cmd.Start(); err != nil {
		p.mu.Unlock()
		return err
	}
	p.cmd, p.stdin, p.enCours = cmd, stdin, true
	termine := make(chan struct{})
	p.termine = termine
	p.mu.Unlock()

	// sans filet : arrêtée par surprise, elle laisserait croire SAM en vie. Le
	// décodage, seule partie à risque, est protégé ligne par ligne.
	go p.lire(stdout, cmd, termine)
	return nil
}

var errLigneIllisible = errors.New("ligne illisible")

// lire consomme stdout du pont (une ligne = un message JSON) jusqu'à la mort
// du processus, puis publie l'erreur de fin et ferme termine. Les lignes
// invalides (non JSON, sans "name" string) sont ignorées : le pont ne devrait
// pas en émettre. cmd.Wait est appelé après la fin de lecture, comme le
// veut le contrat de StdoutPipe.
//
// Une erreur du scanner (p. ex. bufio.ErrTooLong : une ligne dépasse le
// buffer max de 64 Mo) laisse le processus vivant — sans traitement, la fin
// serait publiée comme une sortie propre et le superviseur relancerait un
// DOUBLON. Le flux étant alors corrompu (ligne partiale, pas de
// resynchronisation possible avec un Scanner), on tue le processus AVANT de
// publier la fin : la relance part d'un pont réellement mort.
func (p *Pont) lire(stdout io.Reader, cmd *exec.Cmd, termine chan struct{}) {
	attente := make(chan error, 1)
	go func() { attente <- cmd.Wait() }() // sans filet : ne panique pas

	scanner := newScannerLignes(stdout)
	for scanner.Scan() {
		var message map[string]any
		err := errLigneIllisible
		socle.Proteger("ligne de SAM", func() { message, err = decoderLigne(scanner.Bytes()) })
		if err != nil {
			continue // ligne illisible : on l'ignore, le lecteur survit
		}
		p.evenements <- message // backpressure : le consommateur doit lire
	}

	var errFin error
	if errLecture := scanner.Err(); errLecture != nil {
		tuerArbre(cmd) // tout l'arbre : pas de Chromium orphelin non plus
		errFin = fmt.Errorf("lecture du flux du pont (processus tué) : %w", errLecture)
	}
	errAttente := <-attente
	if errFin == nil {
		errFin = errAttente
	}

	p.mu.Lock()
	p.enCours = false
	p.errFin = errFin
	p.mu.Unlock()
	close(termine)
}

// Attendre bloque jusqu'à la mort du processus courant et renvoie son erreur
// de fin (nil si sortie propre). Erreur si le pont n'a jamais été démarré.
func (p *Pont) Attendre() error {
	p.mu.Lock()
	termine := p.termine
	p.mu.Unlock()
	if termine == nil {
		return errors.New("pont non démarré")
	}
	<-termine
	p.mu.Lock()
	defer p.mu.Unlock()
	return p.errFin
}

// Arreter arrête volontairement le processus courant : EOF sur stdin d'abord,
// kill après un délai de grâce. Idempotent et sans effet si le pont tourne
// déjà plus (arrêté ou mort) ; ne bloque pas au-delà de ~3 s.
func (p *Pont) Arreter() {
	p.mu.Lock()
	termine, stdin, cmd := p.termine, p.stdin, p.cmd
	p.mu.Unlock()
	if termine == nil {
		return
	}
	select {
	case <-termine:
		return
	default:
	}
	if stdin != nil {
		_ = stdin.Close() // EOF → le pont s'arrête proprement
	}
	select {
	case <-termine:
	case <-time.After(2 * delaiGrace):
		tuerArbre(cmd) // grâce écoulée : tout l'arbre, pas seulement le Python
		select {
		case <-termine:
		case <-time.After(delaiGrace):
		}
	}
}

// Tuer tue immédiatement le processus courant et tout son arbre, sans délai
// de grâce (détection d'un pont gelé par l'App, lot robustesse) : le
// superviseur voit la mort, relance et l'app se ré-authentifie comme après
// un crash. Sans effet si le pont ne tourne pas.
func (p *Pont) Tuer() {
	p.mu.Lock()
	cmd := p.cmd
	p.mu.Unlock()
	tuerArbre(cmd)
}

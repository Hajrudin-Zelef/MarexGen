package main

// Lot 19-6 : modules au choix, côté Go.
//
// Une seule liste : modules.json à la racine de l'appli (à côté de
// l'exe installé, racine du dépôt en développement), lue aussi par
// l'installateur et le pont (src/modules.py). L'écran la reçoit par le
// binding ModulesEtat — pas de copie dans le frontend.
//
// Les choix vivent dans %LOCALAPPDATA%\MarexGen\choix-installation.json
// (écrits par l'installateur, puis par Paramètres > Modules ici).
// Absent ou illisible (PC déjà installé) : tout allumé, rien ne
// disparaît après une mise à jour. Développement (pas de bundle à côté
// de l'exe) : tout allumé, aucun fichier touché, Chromium compris.
//
// Éteindre un module n'efface aucune donnée : on arrête ses tâches de
// fond, l'écran masque ses entrées, le pont retire ses consignes.
// Rallumer retrouve tout.

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"

	"marexgen/win/chemins"
)

// ModuleInfo : un module de la liste unique, avec son état.
type ModuleInfo struct {
	ID       string `json:"id"`
	Nom      string `json:"nom"`
	Phrase   string `json:"phrase"`
	Contient string `json:"contient"`
	Place    int64  `json:"place"`
	Allume   bool   `json:"allume"`
}

// ChromiumEtat : le seul gros morceau facultatif (ms-playwright).
type ChromiumEtat struct {
	Present        bool   `json:"present"`
	Taille         int64  `json:"taille"`
	Telechargement bool   `json:"telechargement"`
	Pourcent       int    `json:"pourcent"`
	Erreur         string `json:"erreur,omitempty"`
}

// EtatModules : photographie pour Paramètres > Modules et le menu.
type EtatModules struct {
	Modules       []ModuleInfo `json:"modules"`
	Profil        string       `json:"profil"`
	Dev           bool         `json:"dev"`
	RappelsAVenir int          `json:"rappels_a_venir"`
	Chromium      ChromiumEtat `json:"chromium"`
	Erreur        string       `json:"erreur,omitempty"`
}

type moduleBrut struct {
	ID       string `json:"id"`
	Nom      string `json:"nom"`
	Phrase   string `json:"phrase"`
	Contient string `json:"contient"`
	Place    int64  `json:"place"`
}

func (a *App) dossierExeModules() string {
	if a.modulesDossierExe != "" {
		return a.modulesDossierExe
	}
	return chemins.DossierExe()
}

func (a *App) modulesEnDev() bool {
	if a.modulesDevForce != nil {
		return *a.modulesDevForce
	}
	return !chemins.EstBundle(a.dossierExeModules())
}

// chargerListeModules : la liste unique, à côté de l'exe installé ou à
// la racine du dépôt en développement. Illisible : erreur dite, aucun
// module inventé ici.
func (a *App) chargerListeModules() ([]moduleBrut, error) {
	candidats := []string{}
	if a.modulesCheminListe != "" {
		candidats = append(candidats, a.modulesCheminListe)
	} else {
		exe := a.dossierExeModules()
		candidats = append(candidats,
			filepath.Join(exe, "modules.json"),
			filepath.Join(chemins.TrouverRacine(".", exe), "modules.json"),
			"modules.json")
	}
	var derniere error
	for _, chemin := range candidats {
		brut, err := os.ReadFile(chemin)
		if err != nil {
			derniere = err
			continue
		}
		var fichier struct {
			Modules []moduleBrut `json:"modules"`
		}
		if err := json.Unmarshal(brut, &fichier); err != nil {
			return nil, err
		}
		modules := []moduleBrut{}
		for _, m := range fichier.Modules {
			if m.ID != "" {
				modules = append(modules, m)
			}
		}
		return modules, nil
	}
	return nil, derniere
}

func (a *App) cheminChoixModules() string {
	if a.modulesCheminChoix != "" {
		return a.modulesCheminChoix
	}
	// Même fichier que le chantier Tools (app_outils.go) :
	// %LOCALAPPDATA%\MarexGen\choix-installation.json.
	return a.cheminChoixInstallation()
}

// lireChoixModules : le fichier tel quel (pour garder applis, dossier…)
// et les modules éteints. Absent/illisible/dev : tout allumé.
func (a *App) lireChoixModules() (brut map[string]any, profil string, eteints map[string]bool) {
	eteints = map[string]bool{}
	if a.modulesEnDev() {
		return nil, "complet", eteints
	}
	chemin := a.cheminChoixModules()
	if chemin == "" {
		return nil, "complet", eteints
	}
	contenu, err := os.ReadFile(chemin)
	if err != nil {
		return nil, "complet", eteints
	}
	if json.Unmarshal(contenu, &brut) != nil || brut == nil {
		return nil, "complet", eteints
	}
	profil, _ = brut["profil"].(string)
	if profil == "" {
		profil = "personnaliser"
	}
	if modules, ok := brut["modules"].(map[string]any); ok {
		for id, valeur := range modules {
			if valeur == false {
				eteints[id] = true
			}
		}
	}
	return brut, profil, eteints
}

func (a *App) moduleAllume(id string) bool {
	_, _, eteints := a.lireChoixModules()
	return !eteints[id]
}

// ModulesEtat : liste unique + état, pour l'écran.
func (a *App) ModulesEtat() EtatModules {
	return a.etatModules("")
}

func (a *App) etatModules(erreur string) EtatModules {
	liste, err := a.chargerListeModules()
	etat := EtatModules{
		Modules: []ModuleInfo{},
		Dev:     a.modulesEnDev(),
		Erreur:  erreur,
	}
	if err != nil && etat.Erreur == "" {
		etat.Erreur = "La liste des modules est introuvable."
	}
	_, profil, eteints := a.lireChoixModules()
	etat.Profil = profil
	for _, m := range liste {
		etat.Modules = append(etat.Modules, ModuleInfo{
			ID: m.ID, Nom: m.Nom, Phrase: m.Phrase,
			Contient: m.Contient, Place: m.Place,
			Allume: !eteints[m.ID],
		})
	}
	etat.RappelsAVenir = a.rappelsAVenir()
	etat.Chromium = a.etatChromium()
	return etat
}

func (a *App) emettreModules() {
	if a.emetteur != nil {
		a.emetteur.Emit("modules:maj", a.etatModules(""))
	}
}

// ecrireChoixModules : profil personnaliser, modules complets, le reste
// du fichier (applis, applis_a_installer, dossier) gardé tel quel.
func (a *App) ecrireChoixModules(allumes map[string]bool) error {
	chemin := a.cheminChoixModules()
	if chemin == "" {
		return errors.New("emplacement des choix inconnu")
	}
	brut, _, _ := a.lireChoixModules()
	if brut == nil {
		brut = map[string]any{}
	}
	modules := map[string]any{}
	for id, allume := range allumes {
		modules[id] = allume
	}
	brut["version"] = 1
	brut["profil"] = "personnaliser"
	brut["modules"] = modules
	contenu, err := json.MarshalIndent(brut, "", "  ")
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		return err
	}
	tmp := chemin + ".tmp"
	if err := os.WriteFile(tmp, append(contenu, '\n'), 0o600); err != nil {
		return err
	}
	return os.Rename(tmp, chemin)
}

// ModuleDefinir : interrupteur de Paramètres > Modules, effet immédiat
// (fond arrêté ou relancé, consignes relues au tour suivant par le
// pont). Chromium : allumer télécharge, éteindre retire (l'écran a
// demandé confirmation avant). En développement : rien n'est touché.
func (a *App) ModuleDefinir(id string, allume bool) EtatModules {
	liste, err := a.chargerListeModules()
	if err != nil {
		return a.etatModules("La liste des modules est introuvable.")
	}
	connu := false
	allumes := map[string]bool{}
	_, _, eteints := a.lireChoixModules()
	for _, m := range liste {
		allumes[m.ID] = !eteints[m.ID]
		if m.ID == id {
			connu = true
		}
	}
	if !connu {
		return a.etatModules("Module inconnu.")
	}
	if a.modulesEnDev() {
		return a.etatModules("") // tout allumé, aucun fichier touché
	}
	allumes[id] = allume
	if err := a.ecrireChoixModules(allumes); err != nil {
		return a.etatModules("Ton choix n'a pas pu être enregistré.")
	}
	if id == "chromium" {
		if allume {
			a.telechargerChromium()
		} else {
			a.annulerChromium()
			if err := a.retirerChromium(); err != nil {
				a.appliquerFondModules()
				a.emettreModules()
				return a.etatModules("Chromium n'a pas pu être retiré.")
			}
		}
	}
	a.appliquerFondModules()
	a.emettreModules()
	return a.etatModules("")
}

// ChromiumAnnuler : bouton Annuler pendant le téléchargement. Le choix
// repasse éteint : la personne a changé d'avis.
func (a *App) ChromiumAnnuler() EtatModules {
	if a.modulesEnDev() {
		return a.etatModules("")
	}
	a.annulerChromium()
	liste, err := a.chargerListeModules()
	if err == nil {
		_, _, eteints := a.lireChoixModules()
		allumes := map[string]bool{}
		for _, m := range liste {
			allumes[m.ID] = !eteints[m.ID]
		}
		allumes["chromium"] = false
		_ = a.ecrireChoixModules(allumes)
	}
	a.emettreModules()
	return a.etatModules("")
}

// ── tâches de fond ───────────────────────────────────────────────────

// demarreursFondModules : un démarreur par module à fond. Chacun rend
// sa fonction d'arrêt. demarrerCollecte vient de main (collecteur
// système + Gardien, Windows seulement).
func (a *App) demarreursFondModules(demarrerCollecte func(stop <-chan struct{})) map[string]func() func() {
	return map[string]func() func(){
		"actualites": func() func() {
			a.demarrerActualites()
			return a.arreterActualitesFond
		},
		"agenda": func() func() {
			stop := make(chan struct{})
			if a.rappels != nil {
				a.rappels.demarrer(stop)
			}
			return func() { close(stop) }
		},
		"monpc": func() func() {
			stop := make(chan struct{})
			if demarrerCollecte != nil {
				demarrerCollecte(stop)
			}
			a.demarrerPlansPC(stop)
			return func() {
				close(stop)
				// Le Gardien ne redémarre pas sur le même moteur
				// (demarre déjà vrai) : le prochain allumage en
				// crée un neuf, données relues sur disque.
				gardienMu.Lock()
				moteurGardien = nil
				gardienMu.Unlock()
			}
		},
	}
}

// arreterActualitesFond : coupe le relevé des flux sans fermer le
// moteur (Fermer est définitif ; il reste pour la fermeture de l'app).
func (a *App) arreterActualitesFond() {
	a.actualitesMu.Lock()
	stop := a.stopActualites
	a.stopActualites = nil
	a.actualitesMu.Unlock()
	if stop != nil {
		close(stop)
	}
}

// enregistrerFondModules : posé par main à OnStartup, à la place des
// démarrages directs. Seuls les modules allumés démarrent.
func (a *App) enregistrerFondModules(stopGlobal <-chan struct{}, demarreurs map[string]func() func()) {
	a.modulesMu.Lock()
	a.fondDemarreurs = demarreurs
	if a.fondEnCours == nil {
		a.fondEnCours = map[string]func(){}
	}
	a.modulesMu.Unlock()
	a.appliquerFondModules()
	a.chromiumChoisi()
	if stopGlobal != nil {
		go func() {
			<-stopGlobal
			a.arreterFondModules()
		}()
	}
}

// appliquerFondModules : démarre ce qui doit tourner, arrête le reste.
// Idempotent, effet immédiat à chaque interrupteur.
func (a *App) appliquerFondModules() {
	a.fondMu.Lock() // deux interrupteurs de suite : un seul à la fois
	defer a.fondMu.Unlock()
	a.modulesMu.Lock()
	demarreurs := a.fondDemarreurs
	if a.fondEnCours == nil {
		a.fondEnCours = map[string]func(){}
	}
	enCours := a.fondEnCours
	a.modulesMu.Unlock()
	if demarreurs == nil {
		return
	}
	for id, demarrer := range demarreurs {
		_, tourne := enCours[id]
		switch {
		case a.moduleAllume(id) && !tourne:
			enCours[id] = demarrer()
		case !a.moduleAllume(id) && tourne:
			enCours[id]()
			delete(enCours, id)
		}
	}
}

func (a *App) arreterFondModules() {
	a.fondMu.Lock()
	defer a.fondMu.Unlock()
	a.modulesMu.Lock()
	enCours := a.fondEnCours
	a.fondDemarreurs = nil // l'appli se ferme : plus rien ne repart
	a.fondEnCours = map[string]func(){}
	a.modulesMu.Unlock()
	for _, arreter := range enCours {
		arreter()
	}
}

// ── rappels à venir (avertissement avant d'éteindre Agenda) ─────────

func (a *App) rappelsAVenir() int {
	maintenant := time.Now()
	nombre := 0
	repris := map[string]bool{}
	brut, err := os.ReadFile(filepath.Join(a.dossierDonnees(), "agenda", "agenda.json"))
	if err == nil {
		var magasin struct {
			Elements []struct {
				Origine string `json:"origine"`
				Debut   string `json:"debut"`
				Statut  string `json:"statut"`
			} `json:"elements"`
			Reprise struct {
				IDs []string `json:"ids"`
			} `json:"reprise"`
		}
		if json.Unmarshal(brut, &magasin) == nil {
			for _, id := range magasin.Reprise.IDs {
				repris[id] = true
			}
			for _, e := range magasin.Elements {
				if e.Origine != "rappel" && e.Origine != "ancien-rappel" {
					continue
				}
				if e.Statut == "fait" || e.Statut == "annule" {
					continue
				}
				if quand, ok := lireQuandModule(e.Debut); ok && quand.After(maintenant) {
					nombre++
				}
			}
		}
	}
	// Anciens rappels pas encore repris dans l'agenda.
	brut, err = os.ReadFile(filepath.Join(a.dossierDonnees(), "rappels.json"))
	if err == nil {
		var anciens []struct {
			ID    string `json:"id"`
			Quand string `json:"quand"`
		}
		if json.Unmarshal(brut, &anciens) == nil {
			for _, r := range anciens {
				if repris[r.ID] {
					continue
				}
				if quand, ok := lireQuandModule(r.Quand); ok && quand.After(maintenant) {
					nombre++
				}
			}
		}
	}
	return nombre
}

func lireQuandModule(valeur string) (time.Time, bool) {
	if quand, err := time.Parse(time.RFC3339, valeur); err == nil {
		return quand, true
	}
	if len(valeur) == 10 {
		quand, err := time.ParseInLocation("2006-01-02", valeur, time.Local)
		return quand, err == nil
	}
	return time.Time{}, false
}

// ── Chromium ─────────────────────────────────────────────────────────

func (a *App) dossierChromium() string {
	if a.modulesDossierChromium != "" {
		return a.modulesDossierChromium
	}
	return filepath.Join(a.dossierExeModules(), "ms-playwright")
}

// chromiumChoisi : coché dans l'installateur, qui ne le contient plus.
// Téléchargé au premier démarrage, et repris au suivant sans internet.
// Aucun choix écrit (PC d'avant ce lot) : rien ne se télécharge seul.
func (a *App) chromiumChoisi() {
	brut, _, _ := a.lireChoixModules()
	modules, _ := brut["modules"].(map[string]any)
	if modules["chromium"] == true {
		a.telechargerChromium()
	}
}

// chromiumComplet : Playwright pose ce fichier en dernier. Sans lui, le
// téléchargement a été coupé et le navigateur ne démarrerait pas.
func (a *App) chromiumComplet() bool {
	for _, dossier := range a.dossiersChromium() {
		if _, err := os.Stat(filepath.Join(dossier, "INSTALLATION_COMPLETE")); err == nil &&
			strings.HasPrefix(filepath.Base(dossier), "chromium-") {
			return true
		}
	}
	return false
}

// dossiersChromium : les dossiers chromium* de ms-playwright, rien
// d'autre (ffmpeg et le reste ne sont pas à nous de retirer ici).
func (a *App) dossiersChromium() []string {
	entrees, err := os.ReadDir(a.dossierChromium())
	if err != nil {
		return nil
	}
	dossiers := []string{}
	for _, e := range entrees {
		if e.IsDir() && strings.HasPrefix(e.Name(), "chromium") {
			dossiers = append(dossiers, filepath.Join(a.dossierChromium(), e.Name()))
		}
	}
	return dossiers
}

func (a *App) etatChromium() ChromiumEtat {
	dossiers := a.dossiersChromium()
	etat := ChromiumEtat{Present: a.chromiumComplet()}
	for _, dossier := range dossiers {
		_ = filepath.Walk(dossier, func(_ string, info os.FileInfo, err error) error {
			if err == nil && !info.IsDir() {
				etat.Taille += info.Size()
			}
			return nil
		})
	}
	a.modulesMu.Lock()
	etat.Telechargement = a.chromiumEnCours
	etat.Pourcent = a.chromiumPourcent
	etat.Erreur = a.chromiumErreur
	a.modulesMu.Unlock()
	if etat.Present && !etat.Telechargement {
		etat.Pourcent = 100
		etat.Erreur = ""
	}
	return etat
}

// telechargerChromium : python -m playwright install chromium, dans
// ms-playwright à côté de l'exe. Vraie barre : le pourcentage lu dans
// la sortie du programme. Annuler tue le programme.
func (a *App) telechargerChromium() {
	if a.modulesEnDev() || a.chromiumComplet() {
		return
	}
	a.modulesMu.Lock()
	if a.chromiumEnCours {
		a.modulesMu.Unlock()
		return
	}
	ctx, annuler := context.WithCancel(context.Background())
	a.chromiumEnCours = true
	a.chromiumPourcent = 0
	a.chromiumErreur = ""
	a.chromiumAnnulerFn = annuler
	commande := a.chromiumCommandeFn
	a.modulesMu.Unlock()
	if commande == nil {
		commande = a.commandeTelechargementChromium
	}
	dossier := a.dossierChromium()
	go func() {
		err := commande(ctx, dossier, func(ligne string) {
			if pourcent, ok := pourcentChromium(ligne); ok {
				a.modulesMu.Lock()
				change := pourcent != a.chromiumPourcent
				a.chromiumPourcent = pourcent
				a.modulesMu.Unlock()
				if change {
					a.emettreModules()
				}
			}
		})
		a.modulesMu.Lock()
		a.chromiumEnCours = false
		a.chromiumAnnulerFn = nil
		switch {
		case ctx.Err() != nil:
			a.chromiumErreur = "" // annulé par la personne
			a.chromiumPourcent = 0
		case err != nil || !a.chromiumComplet():
			a.chromiumErreur = "Le téléchargement de Chromium n'a pas abouti. Vérifie ta connexion, puis réessaie."
			a.chromiumPourcent = 0
		default:
			a.chromiumErreur = ""
			a.chromiumPourcent = 100
		}
		a.modulesMu.Unlock()
		a.emettreModules()
	}()
}

var rePourcentChromium = regexp.MustCompile(`(\d{1,3})\s*%`)

func pourcentChromium(ligne string) (int, bool) {
	m := rePourcentChromium.FindStringSubmatch(ligne)
	if m == nil {
		return 0, false
	}
	n, err := strconv.Atoi(m[1])
	if err != nil || n < 0 || n > 100 {
		return 0, false
	}
	return n, true
}

// commandeTelechargementChromium : le vrai programme (injectable en
// test par un faux). PLAYWRIGHT_BROWSERS_PATH désigne ms-playwright,
// comme pour le pont.
func (a *App) commandeTelechargementChromium(ctx context.Context, dossier string, ligne func(string)) error {
	python := a.pythonMedia
	if python == "" {
		python = "python"
	}
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		return err
	}
	cmd := exec.CommandContext(ctx, python, "-m", "playwright", "install", "chromium")
	cmd.Env = append(os.Environ(), "PLAYWRIGHT_BROWSERS_PATH="+dossier)
	sansConsole(cmd)
	// Python lance un second programme, qui télécharge : le tuer aussi,
	// sinon Annuler attendrait la fin du téléchargement.
	cmd.Cancel = func() error {
		tuerEnfantsMAJ(cmd.Process.Pid)
		return cmd.Process.Kill()
	}
	sortie, err := cmd.StdoutPipe()
	if err != nil {
		return err
	}
	cmd.Stderr = cmd.Stdout
	if err := cmd.Start(); err != nil {
		return err
	}
	lecteur := bufio.NewReader(sortie)
	for {
		morceau, err := lecteur.ReadString('\n')
		for _, bout := range strings.FieldsFunc(morceau, func(r rune) bool {
			return r == '\r' || r == '\n'
		}) {
			ligne(bout)
		}
		if err != nil {
			if err != io.EOF {
				_ = cmd.Wait()
				return err
			}
			break
		}
	}
	return cmd.Wait()
}

func (a *App) annulerChromium() {
	a.modulesMu.Lock()
	annuler := a.chromiumAnnulerFn
	a.modulesMu.Unlock()
	if annuler == nil {
		return
	}
	annuler()
	// Laisser le programme finir : ses fichiers sont encore ouverts.
	for i := 0; i < 50; i++ {
		a.modulesMu.Lock()
		enCours := a.chromiumEnCours
		a.modulesMu.Unlock()
		if !enCours {
			return
		}
		time.Sleep(100 * time.Millisecond)
	}
}

// retirerChromium : libère la place, seulement les dossiers chromium*
// de ms-playwright. L'écran a demandé confirmation avant l'appel.
func (a *App) retirerChromium() error {
	if a.modulesEnDev() {
		return nil
	}
	for _, dossier := range a.dossiersChromium() {
		if filepath.Dir(dossier) != a.dossierChromium() ||
			!strings.HasPrefix(filepath.Base(dossier), "chromium") {
			continue
		}
		if err := os.RemoveAll(dossier); err != nil {
			return err
		}
	}
	a.modulesMu.Lock()
	a.chromiumPourcent = 0
	a.chromiumErreur = ""
	a.modulesMu.Unlock()
	return nil
}

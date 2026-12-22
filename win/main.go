// Commande win : app de bureau MarexGen (Wails v2, WebView2 côté Windows).
//
// Bootstrap : pont Python (src/bridge.py) supervisé (relance backoff), app de
// bindings (app.go) exposée au frontend, relais direct des événements IPC vers
// le runtime Wails sous le préfixe « pont: » (pont:texte_delta, pont:statut,
// pont:tour_fin {meta}, …).
//
// NOTE build : sans les tags -tags desktop,production (posés par `wails build`
// — build réel sur Windows, Task 12), `wails.Run` compile mais renvoie une
// erreur à l'exécution — c'est le comportement voulu de Wails v2 ; il permet
// la vérification `go build ./...` / `go vet ./...` sur une machine sans
// webkit2gtk.
package main

import (
	"context"
	"embed"
	"flag"
	"log"
	"os"
	"path/filepath"
	"sync"

	"github.com/wailsapp/wails/v2"
	"github.com/wailsapp/wails/v2/pkg/options"
	"github.com/wailsapp/wails/v2/pkg/options/assetserver"
	"github.com/wailsapp/wails/v2/pkg/runtime"

	"marexgen/win/bridge"
	"marexgen/win/chemins"
)

//go:embed all:frontend/dist
var assets embed.FS

// envPont : variables d'environnement du pont en mode portable (Task 3).
// Vide hors bundle (dev intact) ; en bundle, redirige données + coffre vers
// AppData et pointe Playwright sur le Chromium embarqué du bundle.
func envPont(dossierExe, donneesPortables string) []string {
	if donneesPortables == "" {
		return nil
	}
	return []string{
		"MAREXGEN_DATA=" + donneesPortables,
		"MAREXGEN_COFFRE=" + filepath.Join(donneesPortables, "coffre.enc"),
		"PLAYWRIGHT_BROWSERS_PATH=" + filepath.Join(dossierExe, "ms-playwright"),
	}
}

func main() {
	var (
		cmdPython  string
		travailDir string
		cache      bool
	)
	// Défauts portables (Task 1) : appliqués UNIQUEMENT quand src/bridge.py est
	// à côté de l'exe (dossier portable). Sinon (wails dev, go run, exe seul
	// dans win/build/bin) : historiques verbatim, le dev ne bouge pas. Les
	// flags explicites restent toujours prioritaires.
	dossierExe := chemins.DossierExe()
	defautPython, defautTravail := "python src/bridge.py", "."
	donneesPortables := "" // vide hors bundle : aucun env posé (dev intact)
	if chemins.EstBundle(dossierExe) {
		pythonBin := "python"
		if embarque, err := os.Stat(filepath.Join(dossierExe, "python-embarqué", "python.exe")); err == nil && !embarque.IsDir() {
			pythonBin = filepath.Join(dossierExe, "python-embarqué", "python.exe")
		}
		defautPython = "\"" + pythonBin + "\" \"" + filepath.Join(dossierExe, "src", "bridge.py") + "\""
		if data, err := chemins.DossierData(); err != nil {
			log.Fatalf("dossier de données inaccessible : %v", err)
		} else {
			defautTravail = data
			donneesPortables = data
		}
	}
	flag.StringVar(&cmdPython, "python", defautPython,
		"commande du pont Python, forme quotée shell — ex. `\"C:\\Python\\python.exe\" src/bridge.py`")
	flag.StringVar(&travailDir, "travail", defautTravail, "répertoire de travail du pont (données : sessions, coffre, paramètres)")
	flag.BoolVar(&cache, "cache", false,
		"démarrer caché dans la zone de notification (démarrage automatique Windows)")
	flag.Parse()

	pont := bridge.NouveauPont(cmdPython, travailDir)
	// Le stdout du pont est une pipe : sans cette variable, Python peut y
	// écrire dans la codepage locale (surtout sous Windows). Le protocole est
	// du JSON UTF-8 — forcer l'encodage.
	pont.DefinirEnv("PYTHONIOENCODING=utf-8")
	pont.DefinirEnv(envPont(dossierExe, donneesPortables)...)
	// Logs du pont (lot stabilité) : stderr du pont dans pont.log du dossier
	// de données (AppData en bundle, répertoire de travail en dev) au lieu
	// d'os.Stderr, perdu dans l'exe GUI sans console. Rotation > 5 Mo au
	// démarrage (bridge.OuvrirLogPont) ; échec d'ouverture = repli os.Stderr.
	dossierLog := donneesPortables
	if dossierLog == "" {
		dossierLog = travailDir
	}
	logPont, errLog := bridge.OuvrirLogPont(dossierLog)
	if errLog != nil {
		log.Printf("pont.log inaccessible (%v) : stderr du pont sur la console", errLog)
	} else {
		pont.DefinirStderr(logPont)
		defer logPont.Close()
	}
	surveillant := bridge.NouveauSuperviseurPour(pont)
	relais := &relaisWails{}
	app := NouvelleApp(pont, surveillant, relais)
	app.fenetre.definirCache(cache) // --cache : caché dès le départ
	app.surTour = func(enCours bool) {
		if enCours {
			definirInfobulleTray("MarexGen — en train d'écrire…")
		} else {
			definirInfobulleTray("MarexGen")
		}
	}
	// afficher/cacher/quitter : partagés par l'icône, le 2e lancement et le
	// clic sur une bulle. Le contexte Wails n'existe qu'après OnStartup :
	// relais.ctx() le fournit (nil avant, les actions sont alors sans effet).
	afficher := func() {
		if ctx := relais.contexte(); ctx != nil {
			runtime.WindowShow(ctx)
			runtime.WindowUnminimise(ctx)
		}
		app.fenetre.definirCache(false)
	}
	cacher := func() {
		if ctx := relais.contexte(); ctx != nil {
			runtime.WindowHide(ctx)
		}
		app.fenetre.definirCache(true)
	}
	quitter := func() {
		arreterTray() // retirer l'icône avant de quitter
		if ctx := relais.contexte(); ctx != nil {
			runtime.Quit(ctx) // → OnShutdown actuel, inchangé
		}
	}
	poserClicBulle(afficher)

	err := wails.Run(&options.App{
		Title:  "MarexGen",
		Width:  1200,
		Height: 800,
		// Fond sombre (spec §4.1 : écran de connexion sur fond noir) — le
		// frontend Task 8 pose ses propres couleurs, ici on évite le flash blanc.
		BackgroundColour: options.NewRGB(11, 11, 15),
		AssetServer:      &assetserver.Options{Assets: assets},
		Bind:             []interface{}{app},
		// Icône de notification : fermer la fenêtre la cache (l'app vit
		// dans l'icône) ; quitter vraiment = menu de l'icône seulement.
		HideWindowOnClose: true,
		StartHidden:       cache,
		SingleInstanceLock: &options.SingleInstanceLock{
			UniqueId: "marexgen",
			OnSecondInstanceLaunch: func(options.SecondInstanceData) {
				afficher()
			},
		},
		OnStartup: func(ctx context.Context) {
			relais.regler(ctx)
			surveillant.Demarrer() // lance le pont, le relance en cas de crash
			app.Demarrer()         // relais des événements pont → frontend
			demarrerTray(actionsTray{
				afficher:  afficher,
				cacher:    cacher,
				quitter:   quitter,
				estCache:  app.fenetre.estCache,
				estAuto:   estAuto,
				poserAuto: poserAuto,
			})
		},
		OnShutdown: func(ctx context.Context) {
			app.Fermer() // termine le relais (contrat de fermeture Evenements())
			surveillant.Arreter()
		},
	})
	if err != nil {
		log.Fatal(err)
	}
}

// relaisWails : EmetteurEvenements vers le frontend via runtime.EventsEmit —
// chaque message du pont part sous « pont: » + nom d'événement IPC, payload =
// le message IPC tel quel. Le contexte Wails n'existe qu'après OnStartup.
type relaisWails struct {
	mu  sync.Mutex
	ctx context.Context
}

// contexte rend le contexte Wails (nil avant OnStartup).
func (r *relaisWails) contexte() context.Context {
	r.mu.Lock()
	defer r.mu.Unlock()
	return r.ctx
}

// regler pose le contexte (OnStartup, avant app.Demarrer).
func (r *relaisWails) regler(ctx context.Context) {
	r.mu.Lock()
	r.ctx = ctx
	r.mu.Unlock()
}

func (r *relaisWails) Emit(nom string, donnees ...any) {
	r.mu.Lock()
	ctx := r.ctx
	r.mu.Unlock()
	if ctx != nil {
		runtime.EventsEmit(ctx, nom, donnees...)
	}
}

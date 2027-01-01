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
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"sync"
	"time"

	"github.com/wailsapp/wails/v2"
	"github.com/wailsapp/wails/v2/pkg/options"
	"github.com/wailsapp/wails/v2/pkg/options/assetserver"
	"github.com/wailsapp/wails/v2/pkg/options/windows"
	"github.com/wailsapp/wails/v2/pkg/runtime"

	"strings"

	"marexgen/win/bridge"
	"marexgen/win/chemins"
	"marexgen/win/outils"
	"marexgen/win/socle"
	"marexgen/win/systeme"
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

// dossierDonneesApp : dossier des données ajoutées par les lots 8 à 12
// (systeme/, captures/, rappels.json, raccourci.json). C'est le MÊME dossier
// que les données du pont : AppData en bundle (MAREXGEN_DATA), sinon
// <travail>/data comme les sessions du pont en dev. Chemin absolu : il est
// passé au pont (MAREXGEN_APP) et écrit dans les consignes de l'agent.
func dossierDonneesApp(travailDir, donneesPortables string) string {
	dossier := donneesPortables
	if dossier == "" {
		dossier = filepath.Join(travailDir, "data")
	}
	if absolu, err := filepath.Abs(dossier); err == nil {
		dossier = absolu
	}
	return dossier
}

// themeEnregistre : dernier thème choisi, lu dans parametres.json
// (réglage non secret) pour peindre la fenêtre dans la bonne couleur
// dès l'ouverture — pas d'éclair blanc en sombre ni noir en clair
// (lot 18-2 E). Fichier absent/illisible → clair, le défaut du pont.
func themeEnregistre(dossierApp string) string {
	brut, err := os.ReadFile(filepath.Join(dossierApp, "parametres.json"))
	if err != nil {
		return "clair"
	}
	var reglages struct {
		Theme string `json:"theme"`
	}
	if json.Unmarshal(brut, &reglages) == nil && reglages.Theme == "sombre" {
		return "sombre"
	}
	return "clair"
}

func fondFenetre(theme string) *options.RGBA {
	if theme == "sombre" {
		return options.NewRGB(11, 11, 15)
	}
	return options.NewRGB(255, 255, 255)
}

func main() {
	// Lot 19-4 : copie provisoire de l'ancien exe, lancée par MarexGen
	// lui-même pour appliquer une mise à jour vérifiée pendant qu'il
	// est fermé. Option interne, arguments fermés et revérifiés.
	if len(os.Args) > 1 && os.Args[1] == "--appliquer-maj" {
		os.Exit(executerApplicateurMAJ(os.Args[2:]))
	}
	if len(os.Args) > 1 && os.Args[1] == "--reprendre-maj" {
		os.Exit(executerRepriseMAJ(os.Args[2:]))
	}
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
	} else {
		// Lot 14i : lancé par l'icône, l'exe part de win/build/bin et le pont
		// (src/bridge.py, chemin relatif) était introuvable.
		defautTravail = chemins.TrouverRacine(".", dossierExe)
	}
	flag.StringVar(&cmdPython, "python", defautPython,
		"commande du pont Python, forme quotée shell — ex. `\"C:\\Python\\python.exe\" src/bridge.py`")
	flag.StringVar(&travailDir, "travail", defautTravail, "répertoire de travail du pont (données : sessions, coffre, paramètres)")
	flag.BoolVar(&cache, "cache", false,
		"démarrer caché dans la zone de notification (démarrage automatique Windows)")
	flag.Parse()

	outils.CompleterPath() // avant le pont, qui hérite du PATH
	pont := bridge.NouveauPont(cmdPython, travailDir)
	// Le stdout du pont est une pipe : sans cette variable, Python peut y
	// écrire dans la codepage locale (surtout sous Windows). Le protocole est
	// du JSON UTF-8 — forcer l'encodage.
	pont.DefinirEnv("PYTHONIOENCODING=utf-8")
	pont.DefinirEnv(envPont(dossierExe, donneesPortables)...)
	dossierApp := dossierDonneesApp(travailDir, donneesPortables)
	pont.DefinirEnv("MAREXGEN_APP=" + dossierApp)
	// Logs du pont (lot stabilité) : stderr du pont dans pont.log du dossier
	// de données (AppData en bundle, répertoire de travail en dev) au lieu
	// d'os.Stderr, perdu dans l'exe GUI sans console. Rotation > 5 Mo au
	// démarrage (bridge.OuvrirLogPont) ; échec d'ouverture = repli os.Stderr.
	dossierLog := donneesPortables
	if dossierLog == "" {
		dossierLog = travailDir
	}
	// Lot 18-2 E : l'ouverture de pont.log (rotation du fichier) est
	// différée à OnStartup, juste avant le démarrage du pont — la
	// fenêtre s'affiche d'abord, avec le rond « Chargement… ».
	// Lot 19-45 : ce que l'app signale va dans marexgen.log, à côté.
	if journal, err := socle.OuvrirJournal(dossierLog); err == nil {
		defer journal.Close()
	}
	var logPont *os.File
	surveillant := bridge.NouveauSuperviseurPour(pont)
	relais := &relaisWails{}
	app := NouvelleApp(pont, surveillant, relais)
	app.activerLicenceReelle() // lot 19-3 : licence obligatoire
	app.pythonMedia, app.scriptMedia = commandeMedia(cmdPython)
	app.dirMedia = travailDir
	app.envMedia = []string{"MAREXGEN_APP=" + dossierApp}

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
			app.ramener()
		}
		app.fenetre.definirCache(false)
	}
	cacher := func() {
		if ctx := relais.contexte(); ctx != nil {
			runtime.WindowHide(ctx)
		}
		app.fenetre.definirCache(true)
		app.suspendreDirect("fenêtre cachée")
	}
	quitter := func() {
		arreterTray() // retirer l'icône avant de quitter
		if ctx := relais.contexte(); ctx != nil {
			runtime.Quit(ctx) // → OnShutdown actuel, inchangé
		}
	}
	app.majQuitterFn = quitter // lot 19-4 : fermeture propre pour appliquer
	poserClicBulle(func(args, saisie string) {
		if app.ReponseBulle(args, saisie) {
			return // écrit depuis la bulle : la fenêtre ne s'ouvre pas
		}
		if app.AccordBulle(args) {
			return // accord donné ou refusé sur place
		}
		afficher()
		if args == "monpc" {
			relais.Emit("monpc:ouvrir")
		} else if strings.HasPrefix(args, "presence:") {
			// Lot 16C : clic sur une bulle de présence → fenêtre
			// réaffichée (ci-dessus) et message signalé à l'écran.
			relais.Emit("presence:ouvrir", strings.TrimPrefix(args, "presence:"))
		} else if strings.HasPrefix(args, "gardien:") {
			// Lot 16E : clic sur une bulle Gardien → Mon PC sur la
			// panne (jamais de bouton Appliquer dans la bulle).
			relais.Emit("gardien:ouvrir", strings.TrimPrefix(args, "gardien:"))
		} else if args != "" {
			app.ActionBulle(args)
		}
	})
	// Mode compact : runtime fenêtre, dossier de fenetre.json (même dossier
	// que pont.log), Réduire = même cacher() que l'icône, bascule auto.
	app.fenetreRuntime = &fenetreWails{relais: relais}
	app.dossierFenetre = dossierLog
	app.chargerFenetre()
	app.surCacher = cacher
	app.sondeUsage = nouvelleSondeUsage() // barre mini : décidée côté Go
	app.dossierApp = dossierApp
	// Lot 10 : sélecteur de fichiers Windows (menu « + » de la saisie).
	app.dialogueFichiers = func() ([]string, error) {
		ctx := relais.contexte()
		if ctx == nil {
			return nil, errors.New("fenêtre pas encore prête")
		}
		return runtime.OpenMultipleFilesDialog(ctx, runtime.OpenDialogOptions{Title: "Joindre des fichiers"})
	}
	// Lot 14j-1 : « Enregistrer sous » Windows pour Télécharger.
	app.dialogueEnregistrement = func(nom string) (string, error) {
		ctx := relais.contexte()
		if ctx == nil {
			return "", errors.New("fenêtre pas encore prête")
		}
		return runtime.SaveFileDialog(ctx, runtime.SaveDialogOptions{Title: "Télécharger", DefaultFilename: nom})
	}
	// Lot 11 : dossier des documents du corpus.
	app.dialogueDossier = func() (string, error) {
		ctx := relais.contexte()
		if ctx == nil {
			return "", errors.New("fenêtre pas encore prête")
		}
		return runtime.OpenDirectoryDialog(ctx, runtime.OpenDialogOptions{Title: "Dossier de tes documents"})
	}

	// Lot 18-1 : sélecteur d'un fichier (logo, thème de documents).
	app.dialogueDocument = func(titre string) (string, error) {
		ctx := relais.contexte()
		if ctx == nil {
			return "", errors.New("fenêtre pas encore prête")
		}
		choix := runtime.OpenDialogOptions{Title: titre}
		if strings.Contains(titre, "classeur") {
			choix.Filters = []runtime.FileFilter{{DisplayName: "Classeurs (*.xlsx, *.csv)", Pattern: "*.xlsx;*.csv"}}
		}
		if strings.Contains(titre, "activation") {
			choix.Filters = []runtime.FileFilter{{DisplayName: "Fichier d'activation (*.marexgen)", Pattern: "*.marexgen"}}
		}
		return runtime.OpenFileDialog(ctx, choix)
	}
	// Lot 11c : liens des réponses → navigateur par défaut.
	app.ouvrirLien = func(url string) {
		if ctx := relais.contexte(); ctx != nil {
			runtime.BrowserOpenURL(ctx, url)
		}
	}
	// Lot 12 : raccourci global (afficher/cacher le panneau compact) et
	// rappels (bulles à l'heure dite, toujours affichées).
	app.raccourci = nouveauRaccourciGlobal(idRaccourci)
	app.raccourciParler = nouveauRaccourciGlobal(idRaccourciParler)
	app.surRaccourci = func() {
		if !app.fenetre.estCache() && app.fenetre.modeActuel() == modeCompact {
			cacher()
			return
		}
		app.surAfficherCompact() // caché, complet ou mini → panneau compact
	}
	app.rappels = nouveauSurveillantRappels(dossierApp,
		func(titre, corps string) { app.notifieur.Notifier(titre, corps) }, relais.Emit)
	// Lot 18-4 A : bulle d'alerte avec boutons, heures de silence de
	// Présence (sauf rendez-vous important).
	if n, ok := app.notifieur.(interface {
		NotifierAlerte(string, string, string)
	}); ok {
		app.rappels.notifierBulle = n.NotifierAlerte
	}
	app.rappels.silence = func(maintenant time.Time) bool {
		return app.presenceMoteur().Reglages().EnSilence(maintenant)
	}

	// Lot 8 : collecte du système en lecture seule (Windows seulement ;
	// NouvelleSource rend nil ailleurs). Alertes en bulles, toujours
	// affichées (elles parlent du PC, pas de la conversation).
	stopSysteme := make(chan struct{})
	var stopSystemeOnce sync.Once
	// Lot 18-2 E : collecte système + Gardien démarrés dans OnStartup,
	// après l'affichage de la fenêtre (ils ne la servent pas).
	// Lot 19-6 : le canal d'arrêt vient du module Mon PC (allumé ou
	// éteint dans Paramètres > Modules), plus du seul arrêt de l'app.
	demarrerCollecte := func(stop <-chan struct{}) {
		if source := systeme.NouvelleSource(); source != nil {
			collecteur := systeme.NouveauCollecteur(source, filepath.Join(dossierApp, "systeme"),
				func(titre, corps string) { app.notifieur.Notifier(titre, corps) })
			// Lot 16A : « Mon PC » sur le même collecteur. Coffre
			// verrouillé = pas de relevé ; fin de relevé signalée à
			// l'écran (« monpc:maj », niveau seul).
			collecteur.Deverrouille = func() bool { return !app.coffreVerrouille() }
			collecteur.Emettre = relais.Emit
			collecteur.NotifierCible = func(titre, corps, cible string) {
				if app.notifieur == nil {
					return
				}
				if n, ok := app.notifieur.(interface{ NotifierCible(string, string, string) }); ok {
					n.NotifierCible(titre, corps, cible)
				} else {
					app.notifieur.Notifier(titre, corps)
				}
			}
			app.monPCMu.Lock()
			app.collecteurSysteme = collecteur
			app.monPCMu.Unlock()
			collecteur.Demarrer(stop)
			// Lot 16E : surveillance légère du Gardien (2 min, Go pur),
			// même canal d'arrêt que la collecte système.
			app.demarrerGardien(stop)
		}
	}
	// Lot 14n : « Parler à SAM » — cachée : petite barre mini sans voler
	// le focus autant que Wails le permet ; ouverte : taille gardée.
	app.surParler = func() {
		cacheAvant := app.fenetre.estCache()
		modeAvant := app.fenetre.modeActuel()
		app.mu.Lock()
		verrouille := app.motDePasse == ""
		app.mu.Unlock()
		if cacheAvant && verrouille {
			// Écran de connexion : fenêtre complète, pas la barre mini.
			app.DefinirMode(modeComplet)
			afficher()
		} else if cacheAvant {
			app.DefinirMode(modeMini)
			if !afficherSansFocus() {
				if ctx := relais.contexte(); ctx != nil {
					runtime.WindowShow(ctx)
				}
			}
			app.fenetre.definirCache(false)
		}
		if verrouille {
			relais.Emit("parler:verrouille", map[string]any{
				"cacheAvant": cacheAvant, "modeAvant": modeAvant})
			return
		}
		relais.Emit("parler:appui", map[string]any{
			"cacheAvant": cacheAvant, "modeAvant": modeAvant})
	}
	app.surParlerTermine = func(cacheAvant bool, modeAvant string) {
		// Toujours restaurer le mode d'avant ; cacher seulement si cachée.
		if modeAvant == modeComplet || modeAvant == modeCompact || modeAvant == modeMini {
			app.DefinirMode(modeAvant)
		}
		if cacheAvant {
			cacher()
		}
	}
	app.surAfficherCompact = func() {
		app.BasculerCompact(true) // réduire AVANT d'afficher : pas de flash plein écran
		afficher()
	}

	err := wails.Run(&options.App{
		Title:  "MarexGen",
		Width:  largeurComplete,
		Height: hauteurComplete,
		// Fond selon le dernier thème choisi (lot 18-2 E) : la fenêtre
		// naît dans la couleur de l'écran de connexion, sans éclair.
		BackgroundColour: fondFenetre(themeEnregistre(dossierApp)),
		AssetServer:      &assetserver.Options{Assets: assets, Handler: app.fichierHandler()},
		Bind:             []interface{}{app},
		// Icône de notification : fermer la fenêtre la cache (l'app vit
		// dans l'icône) ; quitter vraiment = menu de l'icône seulement.
		HideWindowOnClose: true,
		StartHidden:       cache,
		// Lot 10 : fichiers lâchés sur la fenêtre → chemins absolus rendus au
		// frontend (runtime.OnFileDrop côté JS, sans cible CSS : toute la
		// fenêtre accepte le dépôt ; les écouteurs Wails empêchent aussi la
		// WebView d'ouvrir elle-même le fichier lâché).
		DragAndDrop: &options.DragAndDrop{EnableFileDrop: true},
		// Classe de fenêtre propre : retrouver NOTRE HWND pour l'opacité.
		Windows: &windows.Options{WindowClassName: classeFenetre},
		SingleInstanceLock: &options.SingleInstanceLock{
			UniqueId: "marexgen",
			OnSecondInstanceLaunch: func(options.SecondInstanceData) {
				afficher()
			},
		},
		OnStartup: func(ctx context.Context) {
			relais.regler(ctx)
			app.demarrerPythonRapide()
			// Lot 14j-1 : dépôt de fichiers enregistré côté Go uniquement.
			runtime.OnFileDrop(ctx, func(_ int, _ int, chemins []string) {
				app.marquerFichiersChoisis(chemins)
			})
			go socle.Proteger("nettoyage du direct", app.direct.NettoyerAuDemarrage) // lot 14c : mxlive-* restants
			if fichierLog, errLog := bridge.OuvrirLogPont(dossierLog); errLog != nil {
				log.Printf("pont.log inaccessible (%v) : stderr du pont sur la console", errLog)
			} else {
				logPont = fichierLog
				pont.DefinirStderr(logPont)
				app.direct.DefinirJournal(func(ligne string) {
					_, _ = fmt.Fprintln(logPont, ligne)
				})
			}
			app.souris = nouveauSuiviSouris(app, func() {
				if !afficherSansFocus() {
					if ctx := relais.contexte(); ctx != nil {
						runtime.WindowShow(ctx)
					}
				}
			})
			surveillant.Demarrer()  // lance le pont, le relance en cas de crash
			app.Demarrer()          // relais des événements pont → frontend
			app.demarrerMiseAJour() // lot 19-4 : reprise, santé, vérif silencieuse
			app.demarrerRaccourci()
			app.souris.Demarrer(stopSysteme)
			app.demarrerPresence(stopSysteme) // lot 16C : présence de SAM
			// Lot 19-6 : actualités (lot 17), plans PC (lot 16d),
			// rappels/agenda (lots 12/18-4) et collecte+Gardien ne
			// démarrent que si leur module est allumé, et s'arrêtent
			// dès qu'on l'éteint dans Paramètres > Modules.
			app.enregistrerFondModules(stopSysteme,
				app.demarreursFondModules(demarrerCollecte))
			go socle.Proteger("inactivité", func() { app.surveillerInactivite(stopSysteme) })
			demarrerTray(actionsTray{
				afficher:  afficher,
				cacher:    cacher,
				quitter:   quitter,
				estCache:  app.fenetre.estCache,
				estAuto:   estAuto,
				poserAuto: poserAuto,
				basculerCompact: func() {
					app.BasculerCompact(app.fenetre.modeActuel() != modeCompact)
					afficher()
				},
				parler: func() {
					if app.surParler != nil {
						app.surParler()
					}
				},
			})
		},
		// « Actualiser » recharge l'interface : la page web ouverte
		// par-dessus ne doit pas rester seule à l'écran.
		OnDomReady: func(context.Context) { app.RechercheWebAction("fermer") },
		OnShutdown: func(ctx context.Context) {
			stopSystemeOnce.Do(func() { close(stopSysteme) })
			if app.raccourci != nil {
				app.raccourci.Retirer()
			}
			if app.raccourciParler != nil {
				app.raccourciParler.Retirer()
			}
			app.fermerRechercheWeb()
			if app.rapide != nil {
				app.rapide.Fermer()
			}
			app.sauverFenetre() // si on quitte en mode compact
			app.Fermer()        // termine le relais (contrat de fermeture Evenements())
			surveillant.Arreter()
			if logPont != nil {
				_ = logPont.Close()
			}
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

// fenetreWails : FenetreRuntime sur le runtime Wails (contexte posé à
// OnStartup ; avant, les lectures rendent 0 et les écritures sont sans effet).
type fenetreWails struct {
	relais *relaisWails
}

func (f *fenetreWails) Taille() (int, int) {
	if ctx := f.relais.contexte(); ctx != nil {
		return runtime.WindowGetSize(ctx)
	}
	return 0, 0
}

func (f *fenetreWails) Position() (int, int) {
	if ctx := f.relais.contexte(); ctx != nil {
		return runtime.WindowGetPosition(ctx)
	}
	return 0, 0
}

func (f *fenetreWails) DefinirTaille(largeur, hauteur int) {
	if ctx := f.relais.contexte(); ctx != nil {
		runtime.WindowSetSize(ctx, largeur, hauteur)
	}
}

// DefinirPosition reçoit des coordonnées physiques ABSOLUES (celles de
// Position()), mais WindowSetPosition de Wails v2 sous Windows les ajoute à
// l'origine de la zone de travail de l'écran (winc SetPos) : on la retire,
// sinon la fenêtre glisse à chaque bascule si la barre des tâches est en
// haut ou à gauche.
func (f *fenetreWails) DefinirPosition(x, y int) {
	if ctx := f.relais.contexte(); ctx != nil {
		if zx, zy, _, _, ok := zoneTravailPlateforme(); ok {
			x, y = x-zx, y-zy
		}
		runtime.WindowSetPosition(ctx, x, y)
	}
}

func (f *fenetreWails) DefinirTailleMin(largeur, hauteur int) {
	if ctx := f.relais.contexte(); ctx != nil {
		runtime.WindowSetMinSize(ctx, largeur, hauteur)
	}
}

func (f *fenetreWails) ToujoursDevant(devant bool) {
	if ctx := f.relais.contexte(); ctx != nil {
		runtime.WindowSetAlwaysOnTop(ctx, devant)
	}
}

func (f *fenetreWails) Maximisee() bool {
	if ctx := f.relais.contexte(); ctx != nil {
		return runtime.WindowIsMaximised(ctx)
	}
	return false
}

func (f *fenetreWails) Maximiser() {
	if ctx := f.relais.contexte(); ctx != nil {
		runtime.WindowMaximise(ctx)
	}
}

func (f *fenetreWails) DeMaximiser() {
	if ctx := f.relais.contexte(); ctx != nil {
		runtime.WindowUnmaximise(ctx)
	}
}

func (f *fenetreWails) Reduite() (bool, bool) { return reduitePlateforme() }

func (f *fenetreWails) Derouler() { afficherSansFocus() }

func (f *fenetreWails) Echelle() float64 { return echellePlateforme() }

func (f *fenetreWails) Opacite(pourcent int) {
	if err := opacitePlateforme(pourcent); err != nil {
		log.Printf("opacité : %v", err)
	}
}

// ZoneTravail : SPI_GETWORKAREA sous Windows ; ailleurs, écran principal
// (ScreenGetAll) moins 48 px pour la barre des tâches supposée en bas.
func (f *fenetreWails) ZoneTravail() (int, int, int, int, bool) {
	if x, y, l, h, ok := zoneTravailPlateforme(); ok {
		return x, y, l, h, true
	}
	ctx := f.relais.contexte()
	if ctx == nil {
		return 0, 0, 0, 0, false
	}
	ecrans, err := runtime.ScreenGetAll(ctx)
	if err != nil || len(ecrans) == 0 {
		return 0, 0, 0, 0, false
	}
	for _, e := range ecrans {
		if e.IsPrimary {
			return 0, 0, e.Size.Width, e.Size.Height - 48, true
		}
	}
	return 0, 0, ecrans[0].Size.Width, ecrans[0].Size.Height - 48, true
}

package main

import (
	"context"
	"os"
	"path/filepath"
	"strconv"
	"sync"
	"time"

	"github.com/wailsapp/wails/v2/pkg/runtime"

	"marexgen/tools/internal/outils"
)

// App : les bindings exposés à l'écran (window.go.main.App).
type App struct {
	ctx     context.Context
	service *outils.Service

	mu      sync.Mutex
	journal []string
	// Lot 19-3 : licence (licence.go), posée par nouvelApp.
	licenceActive       bool
	licenceChemin       string
	licenceDateChemin   string
	licenceClePublique  []byte
	licenceNumeroPC     string
	licenceMaintenantFn func() time.Time
	vendeurChemin       string
	// travail : une seule installation ou suppression à la fois.
	travail sync.Mutex
	liaison sync.Mutex
}

func nouvelApp(catalogue []outils.Outil, paquets outils.SourcePaquets, journalInitial []string) *App {
	app := &App{journal: append([]string{}, journalInitial...)}
	app.service = &outils.Service{
		Catalogue:    catalogue,
		Racine:       outils.RacineParDefaut(),
		EtatChemin:   outils.EtatParDefaut(),
		Paquets:      paquets,
		PlaceLibre:   outils.PlaceLibreSysteme,
		Lanceur:      outils.LanceurSysteme{},
		Detecteur:    outils.DetecteurSysteme{},
		VerifVersion: outils.VerifierVersion,
		Ouvrir:       outils.OuvrirProgramme,
		Journal:      app.ajouterJournal,
		Progression: func(id string, pourcent int, etape string) {
			if app.ctx != nil {
				runtime.EventsEmit(app.ctx, "progression",
					evenementProgression(id, pourcent, etape))
			}
		},
	}
	app.activerLicenceReelle()
	app.service.RefusLicence = func() string {
		return app.refusLicence("travail")
	}
	app.ajouterJournal("dossier des outils : " + app.service.Racine)
	app.ajouterJournal("état partagé : " + app.service.EtatChemin)
	if choix := app.service.EtatApplisChoisies(); choix.Present {
		app.ajouterJournal("applis choisies : " +
			strconv.Itoa(choix.Faites) + " sur " + strconv.Itoa(choix.Total) +
			", " + strconv.Itoa(len(choix.Restantes)) + " à installer")
	}
	return app
}

func (a *App) demarrer(ctx context.Context) {
	a.ctx = ctx
	a.ajouterJournal("MarexGen-Tools " + a.VersionApp())
	if exe, err := cheminExe(); err == nil {
		a.service.NoterTools(exe)
	}
}

func (a *App) ajouterJournal(ligne string) {
	a.mu.Lock()
	a.journal = append(a.journal, ligne)
	if len(a.journal) > 500 {
		a.journal = a.journal[len(a.journal)-500:]
	}
	a.mu.Unlock()
	if a.ctx != nil {
		runtime.EventsEmit(a.ctx, "journal", ligne)
	}
}

// Outils renvoie l'état de chaque outil, dans l'ordre du catalogue.
func (a *App) Outils() []outils.VueOutil { return a.service.Vues() }

// Installer installe un outil (ou le met à jour).
func (a *App) Installer(id string) outils.Resultat {
	a.travail.Lock()
	defer a.travail.Unlock()
	return a.service.Installer(id)
}

// preparerMAJ : la clé publique des mises à jour est celle des
// licences (cle_publique.txt), relue ici pour que les tests qui
// injectent leur clé soient suivis.
func (a *App) preparerMAJ() {
	if a.service.ClePubliqueMAJ == nil {
		a.service.ClePubliqueMAJ = a.licencePublique()
	}
}

// VerifierMisesAJour : vérification silencieuse à l'ouverture (lot
// 19-4). Pas d'internet : silence. Rien ne se télécharge sans clic.
func (a *App) VerifierMisesAJour() bool {
	a.preparerMAJ()
	return a.service.VerifierMisesAJour()
}

// TelechargerInstaller : paquet absent du fichier, ou mise à jour
// d'un outil installé par Tools. versionAffichee et tailleAffichee
// sont ce que la carte montrait au clic ; si ça a changé, le résultat
// demande confirmation avec la vraie taille (voir maj.go).
func (a *App) TelechargerInstaller(id, versionAffichee string, tailleAffichee int64) outils.Resultat {
	a.preparerMAJ()
	a.travail.Lock()
	defer a.travail.Unlock()
	return a.service.TelechargerInstaller(id, versionAffichee, tailleAffichee)
}

// ApplisChoisies : où en sont les applis choisies dans
// l'installateur (lot 19-6), relu dans le fichier de choix.
func (a *App) ApplisChoisies() outils.EtatChoix {
	return a.service.EtatApplisChoisies()
}

// InstallerApplisChoisies pose les applis choisies encore en
// attente, sans reposer la question (déjà dit oui dans
// l'installateur). L'écran l'appelle dès que la licence est valable,
// et au clic « réessayer » ; sans licence, le Go refuse et rien ne
// s'installe.
func (a *App) InstallerApplisChoisies() outils.ResultatChoix {
	a.preparerMAJ()
	a.travail.Lock()
	defer a.travail.Unlock()
	return a.service.InstallerApplisChoisies()
}

// Supprimer enlève un outil installé par MarexGen-Tools (confirmation côté écran).
func (a *App) Supprimer(id string) outils.Resultat {
	a.travail.Lock()
	defer a.travail.Unlock()
	return a.service.Supprimer(id)
}

// UtiliserMaCopie ouvre le choix du dossier, puis enregistre la copie
// vérifiée, sans jamais la déplacer.
func (a *App) UtiliserMaCopie(id string) outils.Resultat {
	if a.ctx == nil {
		return outils.Resultat{ID: id, Etat: outils.EtatProbleme, Message: "La fenêtre n'est pas prête."}
	}
	dossier, err := runtime.OpenDirectoryDialog(a.ctx, runtime.OpenDialogOptions{
		Title: "Choisis le dossier de l'outil",
	})
	if err != nil || dossier == "" {
		return outils.Resultat{ID: id, Etat: "", Message: ""} // annulé : rien à dire
	}
	a.travail.Lock()
	defer a.travail.Unlock()
	return a.service.UtiliserCopie(id, dossier)
}

// OuvrirDossier ouvre le dossier de l'outil dans l'explorateur.
func (a *App) OuvrirDossier(id string) outils.Resultat {
	for _, vue := range a.service.Vues() {
		if vue.ID == id && vue.Dossier != "" {
			if err := outils.OuvrirDossier(vue.Dossier); err != nil {
				a.ajouterJournal("ouverture du dossier impossible : " + err.Error())
				return outils.Resultat{ID: id, Etat: vue.Etat,
					Message: "Je n'arrive pas à ouvrir ce dossier : " + vue.Dossier}
			}
			return outils.Resultat{ID: id, OK: true, Etat: vue.Etat, Message: ""}
		}
	}
	return outils.Resultat{ID: id, Etat: outils.EtatProbleme, Message: "Je ne sais pas où est cet outil."}
}

// RelierBrowse ouvre la page de l'extension et attend la liaison ; vrai
// quand le navigateur est relié. Un second clic pendant l'attente est ignoré.
func (a *App) RelierBrowse() bool {
	if !a.liaison.TryLock() {
		return false
	}
	defer a.liaison.Unlock()
	return a.service.Relier("browse")
}

// ConfirmerLiaison : la personne dit que Browse est déjà relié.
func (a *App) ConfirmerLiaison(id string) { a.service.ConfirmerLiaison(id) }

// Journal renvoie les lignes du journal (détails techniques, repliés à l'écran).
func (a *App) Journal() []string {
	a.mu.Lock()
	defer a.mu.Unlock()
	return append([]string{}, a.journal...)
}

// evenementProgression : le contrat de l'événement « progression » côté
// écran. pourcent -1 : inconnu, la barre ondule sans chiffre. etape :
// "verification", "installation", "controle", "pret", ou "" (plus rien en
// cours, après un échec).
func evenementProgression(id string, pourcent int, etape string) map[string]any {
	return map[string]any{"id": id, "pourcent": pourcent, "etape": etape}
}

// LicenceOutil : une ligne de la page « Licences des programmes ». Texte est le texte
// officiel complet, inchangé ; EnClair n'est qu'un résumé, seul le texte
// officiel compte.
type LicenceOutil struct {
	ID      string `json:"id"`
	Nom     string `json:"nom"`
	Version string `json:"version"`
	Editeur string `json:"editeur"`
	Licence string `json:"licence"`
	EnClair string `json:"enClair"`
	Source  string `json:"source"` // adresse du code source (GPL), sinon vide
	Texte   string `json:"texte"`
}

// Licences renvoie les 9 licences, avec l'adresse du code source pour les GPL.
func (a *App) Licences() []LicenceOutil {
	licences := make([]LicenceOutil, 0, len(a.service.Catalogue))
	for _, o := range a.service.Catalogue {
		licences = append(licences, LicenceOutil{
			ID: o.ID, Nom: o.Nom, Version: o.Version, Editeur: o.Editeur,
			Licence: o.Licence, EnClair: o.EnClair, Source: o.Source,
			Texte: outils.TexteLicence(o),
		})
	}
	return licences
}

// cheminExe : le fichier en cours, pour lire ses paquets collés.
func cheminExe() (string, error) {
	exe, err := os.Executable()
	if err != nil {
		return "", err
	}
	if resolu, err := filepath.EvalSymlinks(exe); err == nil {
		exe = resolu
	}
	return exe, nil
}

package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"marexgen/win/outils"
)

// Lot 19-2 : Paramètres > Outils. La liste vient de src/outils.py
// (façon actuelle de chaque outil d'abord : registre VLC/MPC compris),
// repli sur win/outils si Python ne répond pas. « Ouvrir
// MarexGen-Tools » : nom fermé, résolution côté Go (à côté de l'exe,
// puis dossier d'installation) — le front ne fournit aucun chemin, et
// MarexGen ne télécharge rien. SAM ne peut ni lancer MarexGen-Tools ni
// écrire l'état partagé (motifs protégés côté pont).

// ResultatOutils : les 9 outils (Prêt ou Manque) pour la page Outils.
type ResultatOutils struct {
	Outils []outils.EtatOutil `json:"outils"`
	Erreur string             `json:"erreur,omitempty"`
}

// OutilsEtat : état des 9 outils externes.
func (a *App) OutilsEtat() ResultatOutils {
	if a.etatOutilsFn != nil {
		return ResultatOutils{Outils: a.etatOutilsFn()}
	}
	if liste, ok := a.etatOutilsPython(); ok {
		return ResultatOutils{Outils: liste}
	}
	return ResultatOutils{Outils: outils.Etat()}
}

// etatOutilsPython : src/outils.py etat (lecture seule, une ligne JSON),
// même interpréteur et même dossier que media.py.
func (a *App) etatOutilsPython() ([]outils.EtatOutil, bool) {
	python := a.pythonMedia
	if python == "" {
		python = "python"
	}
	script := filepath.Join("src", "outils.py")
	if a.scriptMedia != "" {
		script = filepath.Join(filepath.Dir(a.scriptMedia), "outils.py")
	}
	ctx, annuler := context.WithTimeout(context.Background(), 20*time.Second)
	defer annuler()
	cmd := exec.CommandContext(ctx, python, script, "etat")
	cmd.Env = append(append(os.Environ(), "PYTHONIOENCODING=utf-8"), a.envMedia...)
	cmd.Dir = a.dirMedia
	sansConsole(cmd)
	var sortie bytes.Buffer
	cmd.Stdout = &sortie
	if cmd.Run() != nil {
		return nil, false
	}
	ligne := strings.TrimSpace(sortie.String())
	if i := strings.LastIndexByte(ligne, '\n'); i >= 0 {
		ligne = ligne[i+1:]
	}
	var rep ResultatOutils
	if json.Unmarshal([]byte(ligne), &rep) != nil || len(rep.Outils) == 0 {
		return nil, false
	}
	return rep.Outils, true
}

// dossiersTools : où chercher MarexGen-Tools.exe — à côté de l'exe de
// MarexGen, puis dans le dossier d'installation.
func (a *App) dossiersTools() []string {
	if a.dossiersToolsFn != nil {
		return a.dossiersToolsFn()
	}
	var dossiers []string
	if exe, err := os.Executable(); err == nil {
		dossiers = append(dossiers, filepath.Dir(exe))
	}
	if local := strings.TrimSpace(os.Getenv("LOCALAPPDATA")); local != "" {
		dossiers = append(dossiers,
			filepath.Join(local, "Programs", "MarexGen"))
	}
	return dossiers
}

// OuvrirMarexGenTools : lance MarexGen-Tools.exe s'il est là, sinon le
// dit simplement. Aucun téléchargement, aucun chemin venu du front.
func (a *App) OuvrirMarexGenTools() Resultat {
	return a.lancerTools(a.candidatsTools(""))
}

// candidatsTools : les MarexGen-Tools.exe possibles, dans l'ordre.
// dossierChoisi (lot 19-6, dossier noté par l'installateur) passe en
// premier : si le Tools complet de la clé USB y a été posé, c'est lui
// qui sert, sans internet. Sinon le léger posé par l'installateur
// télécharge les applis depuis le manifeste signé (lot 19-4).
func (a *App) candidatsTools(dossierChoisi string) []string {
	var candidats []string
	vus := map[string]bool{}
	ajouter := func(chemin string) {
		if chemin != "" && !vus[chemin] {
			vus[chemin] = true
			candidats = append(candidats, chemin)
		}
	}
	if strings.TrimSpace(dossierChoisi) != "" {
		ajouter(filepath.Join(dossierChoisi, "MarexGen-Tools.exe"))
	}
	for _, dossier := range a.dossiersTools() {
		ajouter(filepath.Join(dossier, "MarexGen-Tools.exe"))
	}
	if a.dossiersToolsFn == nil {
		ajouter(outils.CheminTools())
	}
	return candidats
}

// sourceTools : le Tools complet de la clé USB, si elle est encore là.
func sourceTools(choix choixInstallation) []string {
	if filepath.IsAbs(choix.ToolsSource) &&
		strings.EqualFold(filepath.Base(choix.ToolsSource), "MarexGen-Tools.exe") {
		return []string{choix.ToolsSource}
	}
	return nil
}

// lancerTools lance le premier MarexGen-Tools.exe présent.
func (a *App) lancerTools(candidats []string) Resultat {
	for _, chemin := range candidats {
		info, err := os.Stat(chemin)
		if err != nil || info.IsDir() {
			continue
		}
		lancer := a.lancerToolsFn
		if lancer == nil {
			lancer = func(c string) error {
				cmd := exec.Command(c)
				cmd.Dir = filepath.Dir(c)
				sansConsole(cmd)
				return cmd.Start()
			}
		}
		if err := lancer(chemin); err != nil {
			return Resultat{Erreur: "MarexGen-Tools n'a pas pu s'ouvrir."}
		}
		return Resultat{Valeur: chemin}
	}
	return Resultat{Erreur: "Demande le fichier MarexGen-Tools à la " +
		"personne qui t'a donné MarexGen."}
}

// ── Lot 19-6 : applis choisies dans l'installateur ──────────────────
//
// L'installateur note les choix dans
// %LOCALAPPDATA%\MarexGen\choix-installation.json (contrat partagé,
// version 1 : profil, modules, applis, applis_a_installer, dossier).
// MarexGen le lit seulement — il ne l'écrit jamais ; MarexGen-Tools
// met applis_a_installer à jour au fur et à mesure. Après la licence
// seulement, MarexGen ouvre Tools, qui installe sans reposer la
// question. La carte dit la progression réelle, relue dans le
// fichier : « J'installe tes applis : 2 sur 5 ». Pas d'internet :
// MarexGen marche, les applis restent « à installer », le clic sur la
// carte relance Tools (reprise). SAM ne peut ni lancer Tools ni
// écrire le fichier de choix (motifs protégés côté pont) ; ces
// bindings ne sont appelés que par l'écran.

// choixInstallation : le fichier de choix, en lecture seule ici.
type choixInstallation struct {
	Version          int             `json:"version"`
	Profil           string          `json:"profil"`
	Modules          map[string]bool `json:"modules"`
	Applis           []string        `json:"applis"`
	ApplisAInstaller []string        `json:"applis_a_installer"`
	Dossier          string          `json:"dossier"`
	// ToolsSource : Tools complet de la clé USB, noté par l'installateur.
	ToolsSource string `json:"tools_source,omitempty"`
}

// CarteApplisChoisies : la carte d'accueil des applis choisies.
// Visible tant qu'il en reste à installer. Titre et compteurs sont
// réels, relus dans le fichier à chaque appel (l'écran peut
// redemander toutes les quelques secondes pendant l'installation).
type CarteApplisChoisies struct {
	Visible       bool     `json:"visible"`
	Titre         string   `json:"titre"`
	Faites        int      `json:"faites"`
	Total         int      `json:"total"`
	Restantes     []string `json:"restantes"`
	NomsRestantes []string `json:"noms_restantes"`
	Message       string   `json:"message"`
	// PeutReprendre : le bouton de la carte peut relancer Tools
	// (licence valable et applis en attente).
	PeutReprendre bool `json:"peut_reprendre"`
}

// cheminChoixInstallation : à côté de licence.json, même dossier
// MarexGen.
func (a *App) cheminChoixInstallation() string {
	if a.licenceChemin != "" {
		return filepath.Join(filepath.Dir(a.licenceChemin),
			"choix-installation.json")
	}
	return filepath.Join(dossierLicence(), "choix-installation.json")
}

// lireChoixInstallation : absent, illisible ou version inconnue =
// pas de carte, rien à lancer (PC d'avant ce lot : tout allumé,
// aucune appli en attente).
func (a *App) lireChoixInstallation() (choixInstallation, bool) {
	brut, err := os.ReadFile(a.cheminChoixInstallation())
	if err != nil {
		return choixInstallation{}, false
	}
	var choix choixInstallation
	if json.Unmarshal(brut, &choix) != nil || choix.Version != 1 {
		return choixInstallation{}, false
	}
	return choix, true
}

// restantesChoix : choisies encore en attente, sans doublon, dans
// l'ordre choisi. Même règle que côté Tools (choix.go) : applis vide
// mais attente non vide = l'attente fait foi ; décochée = sortie de
// l'attente, jamais désinstallée.
func restantesChoix(choix choixInstallation) (choisies, restantes []string) {
	source := choix.Applis
	if len(source) == 0 {
		source = choix.ApplisAInstaller
	}
	enAttente := map[string]bool{}
	for _, id := range choix.ApplisAInstaller {
		enAttente[id] = true
	}
	vues := map[string]bool{}
	for _, id := range source {
		if id == "" || vues[id] {
			continue
		}
		vues[id] = true
		choisies = append(choisies, id)
		if enAttente[id] {
			restantes = append(restantes, id)
		}
	}
	return choisies, restantes
}

// ApplisChoisiesCarte : l'état de la carte, sans rien lancer.
func (a *App) ApplisChoisiesCarte() CarteApplisChoisies {
	choix, present := a.lireChoixInstallation()
	if !present {
		return CarteApplisChoisies{Restantes: []string{}, NomsRestantes: []string{}}
	}
	choisies, restantes := restantesChoix(choix)
	if restantes == nil {
		restantes = []string{}
	}
	carte := CarteApplisChoisies{
		Total:     len(choisies),
		Faites:    len(choisies) - len(restantes),
		Restantes: restantes,
	}
	carte.Visible = carte.Total > 0 && len(restantes) > 0
	if !carte.Visible {
		carte.NomsRestantes = []string{}
		return carte
	}
	carte.Titre = fmt.Sprintf("J'installe tes applis : %d sur %d",
		carte.Faites, carte.Total)
	noms := map[string]string{}
	for _, outil := range a.OutilsEtat().Outils {
		noms[outil.ID] = outil.Nom
	}
	for _, id := range restantes {
		nom := noms[id]
		if nom == "" {
			nom = id
		}
		carte.NomsRestantes = append(carte.NomsRestantes, nom)
	}
	if refus := a.refusLicence("travail"); refus != "" {
		// Sans licence, rien ne s'installe : la carte le dit, le
		// bouton ne lance rien.
		carte.Message = refus
		return carte
	}
	carte.PeutReprendre = true
	carte.Message = "Reste à installer : " +
		strings.Join(carte.NomsRestantes, ", ") +
		". Sans internet, elles attendent ici ; clique pour réessayer."
	return carte
}

// applisDejaLancees : les applis pour lesquelles Tools a déjà été
// ouvert automatiquement dans cette session. Évite de rouvrir Tools
// en boucle après un échec (pas d'internet) : la reprise passe par
// le clic sur la carte. Une nouvelle attente (réinstallation, autre
// choix) relance, elle.
var (
	applisLanceesMu sync.Mutex
	applisLancees   = map[string]bool{}
)

// LancerApplisChoisies ouvre MarexGen-Tools pour installer les
// applis choisies encore en attente. L'écran l'appelle au démarrage
// et juste après l'activation de la licence (reprise=false : une
// seule fois par appli et par session), et au clic sur la carte
// (reprise=true : toujours, c'est la reprise demandée). Sans licence
// valable ou sans attente, rien n'est lancé. Tools complet posé dans
// le dossier noté par l'installateur (clé USB) d'abord, sans
// internet ; sinon le Tools léger installé, qui télécharge les
// applis depuis le manifeste signé (lot 19-4).
func (a *App) LancerApplisChoisies(reprise bool) CarteApplisChoisies {
	carte := a.ApplisChoisiesCarte()
	if !carte.Visible || !carte.PeutReprendre {
		return carte
	}
	applisLanceesMu.Lock()
	nouvelle := reprise
	for _, id := range carte.Restantes {
		if !applisLancees[id] {
			nouvelle = true
		}
	}
	if !nouvelle {
		applisLanceesMu.Unlock()
		return carte
	}
	for _, id := range carte.Restantes {
		applisLancees[id] = true
	}
	applisLanceesMu.Unlock()

	choix, _ := a.lireChoixInstallation()
	if resultat := a.lancerTools(append(sourceTools(choix), a.candidatsTools(choix.Dossier)...)); resultat.Erreur != "" {
		carte.Message = resultat.Erreur
		carte.PeutReprendre = false
	}
	return carte
}

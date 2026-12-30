package main

// Lot 19-6 : modules au choix, côté Go. Liste unique lue au runtime,
// choix absent = tout allumé, dev = tout allumé sans toucher de
// fichier, fond arrêté/relancé par interrupteur, applis_a_installer
// préservé, Chromium téléchargé/annulé/retiré avec un faux programme,
// données identiques éteint puis rallumé.

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

const listeModulesTest = `{"modules":[
 {"id":"documents","nom":"Documents","phrase":"Devis, fiches, rapports, tableaux et prix","contient":"Documents, Tableur, Contrats, Suivi, Prix, signature","place":0},
 {"id":"agenda","nom":"Agenda","phrase":"Rendez-vous, rappels, tâches et notes","contient":"Agenda, Rappels, Tâches, Notes, résumé du matin","place":0},
 {"id":"actualites","nom":"Actualités","phrase":"Lire les nouvelles et les blogs dans MarexGen","contient":"Actualités, Blogs, lecture","place":0},
 {"id":"monpc","nom":"Mon PC","phrase":"Surveiller et dépanner l'ordinateur","contient":"Mon PC, Gardien, alertes PC","place":0},
 {"id":"chromium","nom":"Chromium","phrase":"Navigateur de secours pour SAM, à télécharger","contient":"ms-playwright","place":188743680}]}`

func appModulesTest(t *testing.T, dev bool) *App {
	t.Helper()
	dossier := t.TempDir()
	liste := filepath.Join(dossier, "modules.json")
	if err := os.WriteFile(liste, []byte(listeModulesTest), 0o644); err != nil {
		t.Fatal(err)
	}
	app := &App{dossierApp: filepath.Join(dossier, "data")}
	app.modulesCheminListe = liste
	app.modulesCheminChoix = filepath.Join(dossier, "local", "MarexGen", "choix-installation.json")
	app.modulesDossierChromium = filepath.Join(dossier, "ms-playwright")
	app.modulesDevForce = &dev
	return app
}

func ecrireChoixTest(t *testing.T, app *App, contenu string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(app.modulesCheminChoix), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(app.modulesCheminChoix, []byte(contenu), 0o600); err != nil {
		t.Fatal(err)
	}
}

func allumeDe(etat EtatModules, id string) bool {
	for _, m := range etat.Modules {
		if m.ID == id {
			return m.Allume
		}
	}
	return false
}

func TestModulesSansChoixToutAllume(t *testing.T) {
	app := appModulesTest(t, false)
	etat := app.ModulesEtat()
	if len(etat.Modules) != 5 || etat.Profil != "complet" {
		t.Fatalf("état = %+v", etat)
	}
	for _, m := range etat.Modules {
		if !m.Allume {
			t.Fatalf("module %s éteint sans choix enregistré", m.ID)
		}
	}
	if etat.Modules[0].Phrase != "Devis, fiches, rapports, tableaux et prix" {
		t.Fatalf("phrase documents = %q", etat.Modules[0].Phrase)
	}
}

func TestModulesDevToutAllumeAucunFichier(t *testing.T) {
	app := appModulesTest(t, true)
	ecrireChoixTest(t, app, `{"version":1,"profil":"rapide","modules":{"documents":false,"agenda":false,"actualites":false,"monpc":false,"chromium":false},"applis":[],"applis_a_installer":["hex"],"dossier":""}`)
	etat := app.ModuleDefinir("documents", false)
	if !etat.Dev || !allumeDe(etat, "documents") {
		t.Fatalf("dev : %+v", etat)
	}
	// Chromium en dev ne touche aucun fichier.
	etat = app.ModuleDefinir("chromium", false)
	if _, err := os.Stat(app.modulesDossierChromium); !os.IsNotExist(err) {
		t.Fatalf("dossier chromium créé en dev : %v", err)
	}
	if etat.Chromium.Telechargement {
		t.Fatal("téléchargement lancé en dev")
	}
}

func TestModuleDefinirPersisteEtPreserveApplis(t *testing.T) {
	app := appModulesTest(t, false)
	ecrireChoixTest(t, app, `{"version":1,"profil":"complet","modules":{"documents":true,"agenda":true,"actualites":true,"monpc":true,"chromium":true},"applis":["hex","vlc"],"applis_a_installer":["vlc"],"dossier":"D:\\MarexGen"}`)
	etat := app.ModuleDefinir("agenda", false)
	if etat.Erreur != "" || allumeDe(etat, "agenda") || !allumeDe(etat, "documents") {
		t.Fatalf("état = %+v", etat)
	}
	brut, err := os.ReadFile(app.modulesCheminChoix)
	if err != nil {
		t.Fatal(err)
	}
	var choix map[string]any
	if err := json.Unmarshal(brut, &choix); err != nil {
		t.Fatal(err)
	}
	if choix["profil"] != "personnaliser" {
		t.Fatalf("profil = %v", choix["profil"])
	}
	attente, _ := choix["applis_a_installer"].([]any)
	if len(attente) != 1 || attente[0] != "vlc" {
		t.Fatalf("applis_a_installer modifié : %v", choix["applis_a_installer"])
	}
	if choix["dossier"] != `D:\MarexGen` {
		t.Fatalf("dossier modifié : %v", choix["dossier"])
	}
	// Rallumer retrouve l'état, sans rien effacer.
	etat = app.ModuleDefinir("agenda", true)
	if !allumeDe(etat, "agenda") {
		t.Fatalf("agenda pas rallumé : %+v", etat)
	}
	if etat := app.ModuleDefinir("inconnu", true); etat.Erreur == "" {
		t.Fatal("module inconnu accepté")
	}
}

func TestFondModulesArreteEtRelance(t *testing.T) {
	app := appModulesTest(t, false)
	compteurs := map[string]*int{"actualites": new(int), "agenda": new(int), "monpc": new(int)}
	arretes := map[string]*int{"actualites": new(int), "agenda": new(int), "monpc": new(int)}
	demarreurs := map[string]func() func(){}
	for id := range compteurs {
		id := id
		demarreurs[id] = func() func() {
			*compteurs[id]++
			return func() { *arretes[id]++ }
		}
	}
	// Rapide : rien ne démarre.
	ecrireChoixTest(t, app, `{"version":1,"profil":"rapide","modules":{"documents":false,"agenda":false,"actualites":false,"monpc":false,"chromium":false}}`)
	stop := make(chan struct{})
	app.enregistrerFondModules(stop, demarreurs)
	for id, n := range compteurs {
		if *n != 0 {
			t.Fatalf("fond %s démarré en Rapide", id)
		}
	}
	// Allumer Agenda démarre son fond, les autres restent arrêtés.
	app.ModuleDefinir("agenda", true)
	if *compteurs["agenda"] != 1 || *compteurs["actualites"] != 0 {
		t.Fatalf("compteurs = %v %v", *compteurs["agenda"], *compteurs["actualites"])
	}
	// Éteindre arrête, rallumer relance.
	app.ModuleDefinir("agenda", false)
	if *arretes["agenda"] != 1 {
		t.Fatalf("agenda pas arrêté : %d", *arretes["agenda"])
	}
	app.ModuleDefinir("agenda", true)
	if *compteurs["agenda"] != 2 {
		t.Fatalf("agenda pas relancé : %d", *compteurs["agenda"])
	}
	close(stop)
}

func TestRappelsAVenir(t *testing.T) {
	app := appModulesTest(t, false)
	dossierAgenda := filepath.Join(app.dossierApp, "agenda")
	if err := os.MkdirAll(dossierAgenda, 0o755); err != nil {
		t.Fatal(err)
	}
	futur := time.Now().Add(48 * time.Hour).Format(time.RFC3339)
	passe := time.Now().Add(-48 * time.Hour).Format(time.RFC3339)
	contenu := `{"elements":[` +
		`{"origine":"rappel","debut":"` + futur + `","statut":"a_faire"},` +
		`{"origine":"rappel","debut":"` + passe + `","statut":"a_faire"},` +
		`{"origine":"rappel","debut":"` + futur + `","statut":"fait"},` +
		`{"origine":"manuel","debut":"` + futur + `","statut":"a_faire"}],` +
		`"reprise":{"ids":["ancien1"]}}`
	if err := os.WriteFile(filepath.Join(dossierAgenda, "agenda.json"),
		[]byte(contenu), 0o600); err != nil {
		t.Fatal(err)
	}
	anciens := `[{"id":"ancien1","quand":"` + futur + `"},` +
		`{"id":"ancien2","quand":"` + futur + `"}]`
	if err := os.WriteFile(filepath.Join(app.dossierApp, "rappels.json"),
		[]byte(anciens), 0o600); err != nil {
		t.Fatal(err)
	}
	if n := app.ModulesEtat().RappelsAVenir; n != 2 {
		t.Fatalf("rappels à venir = %d, voulu 2", n)
	}
}

func attendreChromium(t *testing.T, app *App) EtatModules {
	t.Helper()
	for i := 0; i < 200; i++ {
		etat := app.ModulesEtat()
		if !etat.Chromium.Telechargement {
			return etat
		}
		time.Sleep(10 * time.Millisecond)
	}
	t.Fatal("téléchargement chromium jamais fini")
	return EtatModules{}
}

func TestChromiumTelechargementFauxProgramme(t *testing.T) {
	app := appModulesTest(t, false)
	app.chromiumCommandeFn = func(ctx context.Context, dossier string, ligne func(string)) error {
		ligne("Downloading Chromium 45%")
		ligne("Downloading Chromium 100%")
		chemin := filepath.Join(dossier, "chromium-1148", "chrome.exe")
		if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
			return err
		}
		if err := os.WriteFile(chemin, []byte("faux"), 0o644); err != nil {
			return err
		}
		return os.WriteFile(filepath.Join(filepath.Dir(chemin), "INSTALLATION_COMPLETE"), nil, 0o644)
	}
	etat := app.ModuleDefinir("chromium", true)
	if etat.Erreur != "" {
		t.Fatalf("erreur = %q", etat.Erreur)
	}
	etat = attendreChromium(t, app)
	if !etat.Chromium.Present || etat.Chromium.Taille != 4 || etat.Chromium.Pourcent != 100 {
		t.Fatalf("chromium = %+v", etat.Chromium)
	}
	// Retrait confirmé côté écran : seuls les dossiers chromium* partent.
	autre := filepath.Join(app.modulesDossierChromium, "ffmpeg-1011")
	if err := os.MkdirAll(autre, 0o755); err != nil {
		t.Fatal(err)
	}
	etat = app.ModuleDefinir("chromium", false)
	if etat.Chromium.Present || allumeDe(etat, "chromium") {
		t.Fatalf("chromium pas retiré : %+v", etat.Chromium)
	}
	if _, err := os.Stat(autre); err != nil {
		t.Fatalf("ffmpeg retiré à tort : %v", err)
	}
}

func TestChromiumAnnuleEtEchoue(t *testing.T) {
	app := appModulesTest(t, false)
	app.chromiumCommandeFn = func(ctx context.Context, dossier string, ligne func(string)) error {
		ligne("Downloading Chromium 10%")
		<-ctx.Done()
		return ctx.Err()
	}
	app.ModuleDefinir("chromium", true)
	etat := app.ChromiumAnnuler()
	if allumeDe(etat, "chromium") {
		t.Fatal("choix chromium resté allumé après Annuler")
	}
	etat = attendreChromium(t, app)
	if etat.Chromium.Present || etat.Chromium.Erreur != "" {
		t.Fatalf("après annulation : %+v", etat.Chromium)
	}
	// Coupé (échec programme) : erreur dite, choix gardé pour réessayer.
	app.chromiumCommandeFn = func(ctx context.Context, dossier string, ligne func(string)) error {
		return errors.New("réseau coupé")
	}
	app.ModuleDefinir("chromium", true)
	etat = attendreChromium(t, app)
	if etat.Chromium.Erreur == "" || !allumeDe(etat, "chromium") {
		t.Fatalf("après échec : %+v allumé=%v", etat.Chromium, allumeDe(etat, "chromium"))
	}
	if !strings.Contains(etat.Chromium.Erreur, "réessaie") {
		t.Fatalf("erreur = %q", etat.Chromium.Erreur)
	}
}

func TestModulesDonneesIdentiquesEteintRallume(t *testing.T) {
	app := appModulesTest(t, false)
	fichiers := map[string]string{
		"agenda/agenda.json":      `{"elements":[{"titre":"Rendez-vous"}]}`,
		"documents/devis.json":    `{"devis":[1]}`,
		"actualites/etat.json":    `{"sources":[]}`,
		"systeme/instantane.json": `{}`,
	}
	for nom, contenu := range fichiers {
		chemin := filepath.Join(app.dossierApp, filepath.FromSlash(nom))
		if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(chemin, []byte(contenu), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	for _, id := range []string{"documents", "agenda", "actualites", "monpc"} {
		app.ModuleDefinir(id, false)
	}
	for _, id := range []string{"documents", "agenda", "actualites", "monpc"} {
		app.ModuleDefinir(id, true)
	}
	for nom, contenu := range fichiers {
		brut, err := os.ReadFile(filepath.Join(app.dossierApp, filepath.FromSlash(nom)))
		if err != nil || string(brut) != contenu {
			t.Fatalf("donnée %s modifiée : %q %v", nom, brut, err)
		}
	}
}

func TestChromiumCocheDansInstallateurTelechargeAuDemarrage(t *testing.T) {
	for _, cas := range []struct {
		choix string
		lance bool
	}{
		{`{"version":1,"modules":{"chromium":true}}`, true},
		{`{"version":1,"modules":{"chromium":false}}`, false},
		{"", false}, // PC d'avant ce lot : rien tout seul
	} {
		app := appModulesTest(t, false)
		if cas.choix != "" {
			ecrireChoixTest(t, app, cas.choix)
		}
		lance := make(chan struct{}, 1)
		app.chromiumCommandeFn = func(context.Context, string, func(string)) error {
			lance <- struct{}{}
			return errors.New("banc")
		}
		app.enregistrerFondModules(nil, map[string]func() func(){})
		attendreChromium(t, app)
		if (len(lance) == 1) != cas.lance {
			t.Fatalf("%q : lancé=%v", cas.choix, len(lance) == 1)
		}
	}
}

func TestToolsDeLaCleUSBDAbord(t *testing.T) {
	usb := filepath.Join(t.TempDir(), "MarexGen-Tools.exe")
	if s := sourceTools(choixInstallation{ToolsSource: usb}); len(s) != 1 || s[0] != usb {
		t.Fatalf("clé USB : %v", s)
	}
	for _, refuse := range []string{"", "MarexGen-Tools.exe", filepath.Join(t.TempDir(), "autre.exe")} {
		if s := sourceTools(choixInstallation{ToolsSource: refuse}); s != nil {
			t.Fatalf("%q accepté", refuse)
		}
	}
}

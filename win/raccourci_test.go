package main

import (
	"errors"
	"os"
	"path/filepath"
	"sync"
	"testing"
)

func TestAnalyserRaccourci(t *testing.T) {
	bons := map[string]string{
		"Ctrl+Espace":       "Ctrl+Espace",
		" ctrl + space ":    "Ctrl+Espace",
		"Alt+Ctrl+m":        "Ctrl+Alt+M",
		"Win+Maj+F5":        "Maj+Win+F5",
		"control+shift+F12": "Ctrl+Maj+F12",
		"Alt+7":             "Alt+7",
	}
	for entree, voulu := range bons {
		_, _, canon, err := analyserRaccourci(entree)
		if err != nil || canon != voulu {
			t.Errorf("%q → %q, %v (voulu %q)", entree, canon, err, voulu)
		}
	}
	mods, vk, _, _ := analyserRaccourci("Ctrl+Espace")
	if mods != modControl || vk != 0x20 {
		t.Errorf("Ctrl+Espace : mods=%x vk=%x", mods, vk)
	}
	if _, vk, _, _ := analyserRaccourci("Ctrl+F1"); vk != 0x70 {
		t.Errorf("F1 = %x", vk)
	}
	for _, mauvais := range []string{"", "Espace", "Maj+A", "Ctrl+", "Ctrl+Truc", "Super+A", "Ctrl+F13", "Ctrl+F01", "Ctrl++A", "A+Ctrl", "Ctrl+é"} {
		if _, _, _, err := analyserRaccourci(mauvais); err == nil {
			t.Errorf("%q devrait être refusé", mauvais)
		}
	}
}

type fauxRaccourci struct {
	mu      sync.Mutex
	actif   uint32
	refuser map[uint32]bool
	rappel  func()
}

func (f *fauxRaccourci) Enregistrer(mods, vk uint32, rappel func()) error {
	f.mu.Lock()
	defer f.mu.Unlock()
	if f.refuser[vk] {
		f.actif = 0
		return errors.New("raccourci déjà utilisé par une autre application")
	}
	f.actif, f.rappel = vk, rappel
	return nil
}

func (f *fauxRaccourci) Retirer() {
	f.mu.Lock()
	f.actif = 0
	f.mu.Unlock()
}

func TestRaccourciDemarrageChangementEtRepli(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()
	faux := &fauxRaccourci{refuser: map[uint32]bool{'K': true}}
	app.raccourci = faux
	appels := 0
	app.surRaccourci = func() { appels++ }

	app.demarrerRaccourci()
	if r := app.Raccourci(); r.Valeur != "Ctrl+Espace" || r.Erreur != "" || faux.actif != 0x20 {
		t.Fatalf("défaut : %+v (actif %x)", r, faux.actif)
	}
	faux.rappel()
	if appels != 1 {
		t.Fatal("le raccourci doit appeler surRaccourci")
	}

	if r := app.DefinirRaccourci("alt+ctrl+m"); r.Valeur != "Ctrl+Alt+M" || r.Erreur != "" || faux.actif != 'M' {
		t.Fatalf("changement : %+v", r)
	}
	// Déjà pris : erreur, l'ancien est remis.
	if r := app.DefinirRaccourci("Ctrl+K"); r.Erreur == "" || r.Valeur != "Ctrl+Alt+M" || faux.actif != 'M' {
		t.Fatalf("repli : %+v (actif %x)", r, faux.actif)
	}
	if r := app.DefinirRaccourci("Maj+A"); r.Erreur == "" || faux.actif != 'M' {
		t.Fatalf("invalide : %+v", r)
	}
	// Relu au démarrage suivant.
	app2, _, _, _ := nouvelleAppDeTest(t)
	app2.dossierApp = app.dossierApp
	app2.raccourci = &fauxRaccourci{}
	app2.demarrerRaccourci()
	if r := app2.Raccourci(); r.Valeur != "Ctrl+Alt+M" {
		t.Fatalf("relu : %+v", r)
	}
	// Désactivé : "" enregistré, rien d'actif, relu tel quel.
	if r := app.DefinirRaccourci(""); r.Valeur != "" || r.Erreur != "" || faux.actif != 0 {
		t.Fatalf("désactivé : %+v", r)
	}
	if v := app.raccourciEnregistre(); v != "" {
		t.Fatalf("désactivé relu : %q", v)
	}
}

func TestRaccourciDemarrageEchecVisibleEtSansSysteme(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()
	app.raccourci = &fauxRaccourci{refuser: map[uint32]bool{0x20: true}}
	app.demarrerRaccourci()
	if r := app.Raccourci(); r.Erreur == "" || r.Valeur != "" {
		t.Fatalf("échec au démarrage : %+v", r)
	}
	// Fichier abîmé → défaut.
	if err := os.WriteFile(filepath.Join(app.dossierApp, "raccourci.json"), []byte("{x"), 0o644); err != nil {
		t.Fatal(err)
	}
	if v := app.raccourciEnregistre(); v != raccourciDefaut {
		t.Fatalf("abîmé : %q", v)
	}
	sans, _, _, _ := nouvelleAppDeTest(t)
	sans.dossierApp = t.TempDir()
	if r := sans.DefinirRaccourci("Ctrl+M"); r.Erreur == "" {
		t.Fatal("sans système : erreur attendue")
	}
}

func TestRaccourciParlerDeuxEnsembleEtAncienFichier(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()
	// Ancien fichier sans « parler » : défaut Ctrl+Alt+Espace.
	if err := os.WriteFile(filepath.Join(app.dossierApp, "raccourci.json"),
		[]byte(`{"raccourci":"Ctrl+Espace"}`), 0o644); err != nil {
		t.Fatal(err)
	}
	faux1, faux2 := &fauxRaccourci{}, &fauxRaccourci{}
	app.raccourci, app.raccourciParler = faux1, faux2
	appels, appelsParler := 0, 0
	app.surRaccourci = func() { appels++ }
	app.surParler = func() { appelsParler++ }
	app.demarrerRaccourci()
	if r := app.Raccourci(); r.Valeur != "Ctrl+Espace" || faux1.actif != 0x20 {
		t.Fatalf("premier : %+v", r)
	}
	if r := app.RaccourciParler(); r.Valeur != "Ctrl+Alt+Espace" || faux2.actif != 0x20 {
		t.Fatalf("parler défaut : %+v (actif %x)", r, faux2.actif)
	}
	faux1.rappel()
	faux2.rappel()
	if appels != 1 || appelsParler != 1 {
		t.Fatal("les deux raccourcis doivent vivre ensemble")
	}
	// Même touche que le premier : refus clair, rien ne change.
	if r := app.DefinirRaccourciParler("Ctrl+Espace"); r.Erreur == "" ||
		r.Valeur != "Ctrl+Alt+Espace" {
		t.Fatalf("identique au premier : %+v", r)
	}
	if r := app.DefinirRaccourci("Ctrl+Alt+Espace"); r.Erreur == "" {
		t.Fatalf("identique à parler : %+v", r)
	}
	// Déjà pris par une autre app : refus, ancien remis.
	faux2.refuser = map[uint32]bool{'K': true}
	if r := app.DefinirRaccourciParler("Ctrl+K"); r.Erreur == "" ||
		r.Valeur != "Ctrl+Alt+Espace" {
		t.Fatalf("déjà pris : %+v", r)
	}
	// Désactivable, relu tel quel, premier intact dans le fichier.
	if r := app.DefinirRaccourciParler(""); r.Valeur != "" || r.Erreur != "" {
		t.Fatalf("désactivé : %+v", r)
	}
	if v := app.raccourciParlerEnregistre(); v != "" {
		t.Fatalf("désactivé relu : %q", v)
	}
	if v := app.raccourciEnregistre(); v != "Ctrl+Espace" {
		t.Fatalf("premier perdu : %q", v)
	}
}

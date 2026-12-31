package main

import (
	"testing"
	"time"
)

func TestClasseurCategoriesLicence(t *testing.T) {
	if categorieCommandePont("classeur_lister") != "lecture" ||
		categorieCommandePont("classeur_lire") != "lecture" {
		t.Error("classeur lecture : mauvaise catégorie")
	}
	for _, nom := range []string{
		"classeur_corriger", "classeur_fait_supprimer", "classeur_renommer",
		"classeur_supprimer", "classeur_privee", "classeur_restaurer",
		"classeur_annuler_note",
	} {
		if categorieCommandePont(nom) != "reglages" {
			t.Errorf("%s : veux reglages, got %s", nom, categorieCommandePont(nom))
		}
	}
}

func TestClasseurParametreDefautEtLecture(t *testing.T) {
	if !parametresDefaut().ClasseurActif {
		t.Fatal("ClasseurActif doit être vrai par défaut")
	}
	p := parametresDepuis(map[string]any{"classeur_actif": false})
	if p.ClasseurActif {
		t.Fatal("classeur_actif=false non lu")
	}
	if !parametresDepuis(map[string]any{}).ClasseurActif {
		t.Fatal("classeur_actif absent : défaut vrai attendu")
	}
}

func TestClasseurBindingsRelayentAuPont(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)

	type appel struct {
		nom      string
		attendre func(cmd map[string]any) bool
		appeler  func() map[string]any
	}
	appels := []appel{
		{"classeur_lister", func(c map[string]any) bool {
			return c["recherche"] == "onduleur" && c["rayon"] == "materiel"
		}, func() map[string]any { return app.ClasseurLister("onduleur", "materiel") }},
		{"classeur_lire", func(c map[string]any) bool { return c["cle"] == "materiel/x" },
			func() map[string]any { return app.ClasseurLire("materiel/x") }},
		{"classeur_corriger", func(c map[string]any) bool {
			return c["cle"] == "materiel/x" && c["index"] == 2 &&
				c["texte"] == "corrigé" && c["origine"] == "constaté" &&
				c["date"] == "2026-12-31"
		}, func() map[string]any {
			return app.ClasseurCorriger("materiel/x", 2, "corrigé", "constaté",
				"2026-12-31")
		}},
		{"classeur_fait_supprimer", func(c map[string]any) bool {
			return c["cle"] == "materiel/x" && c["index"] == 1
		}, func() map[string]any { return app.ClasseurFaitSupprimer("materiel/x", 1) }},
		{"classeur_renommer", func(c map[string]any) bool {
			return c["cle"] == "materiel/x" && c["titre"] == "Nouveau titre"
		}, func() map[string]any { return app.ClasseurRenommer("materiel/x", "Nouveau titre") }},
		{"classeur_privee", func(c map[string]any) bool {
			return c["cle"] == "materiel/x" && c["privee"] == true
		}, func() map[string]any { return app.ClasseurPrivee("materiel/x", true) }},
		{"classeur_supprimer", func(c map[string]any) bool { return c["cle"] == "materiel/x" },
			func() map[string]any { return app.ClasseurSupprimer("materiel/x") }},
		{"classeur_restaurer", func(c map[string]any) bool {
			return c["corbeille"] == "20261231-divers-x.md"
		}, func() map[string]any { return app.ClasseurRestaurer("20261231-divers-x.md") }},
		{"classeur_annuler_note", func(c map[string]any) bool {
			return c["note_id"] == "abc123"
		}, func() map[string]any { return app.ClasseurAnnulerNote("abc123") }},
	}

	for _, a := range appels {
		resultat := make(chan map[string]any, 1)
		go func() { resultat <- a.appeler() }()

		// attendreCommande rend la dernière commande : attendre la nouvelle.
		cmd := pont.attendreCommande(t)
		for i := 0; i < 500 && cmd["name"] != a.nom; i++ {
			time.Sleep(time.Millisecond)
			cmd = pont.dernier()
		}
		if cmd["name"] != a.nom {
			t.Fatalf("cmd = %v, veux %s", cmd["name"], a.nom)
		}
		if !a.attendre(cmd) {
			t.Fatalf("%s : champs inattendus %v", a.nom, cmd)
		}
		pont.repondre("ok", map[string]any{"fiche": map[string]any{"cle": "materiel/x"}})
		select {
		case rep := <-resultat:
			if _, ok := rep["fiche"]; !ok {
				t.Fatalf("%s : réponse perdue %v", a.nom, rep)
			}
		case <-time.After(time.Second):
			t.Fatalf("%s : bloqué sans réponse", a.nom)
		}
	}

	// Erreur du pont : courte, jamais de trace.
	resultat := make(chan map[string]any, 1)
	go func() { resultat <- app.ClasseurLire("inconnu") }()
	for i := 0; i < 500 && pont.dernier()["cle"] != "inconnu"; i++ {
		time.Sleep(time.Millisecond)
	}
	pont.repondre("erreur", map[string]any{"message": "fiche introuvable"})
	select {
	case rep := <-resultat:
		if rep["erreur"] != "fiche introuvable" {
			t.Fatalf("erreur inattendue : %v", rep)
		}
	case <-time.After(time.Second):
		t.Fatal("ClasseurLire bloqué sur erreur")
	}
}

func TestClasseurTimeoutRendErreurCourte(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.delaiAppel = 30 * time.Millisecond
	rep := app.ClasseurLister("", "")
	if _, ok := rep["erreur"].(string); !ok {
		t.Fatalf("timeout sans erreur claire : %v", rep)
	}
}

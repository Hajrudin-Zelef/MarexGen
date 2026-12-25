package main

// Lot 16A : bindings « Mon PC » — liste fixe de pages Windows
// (adresse inconnue refusée par Go, jamais venue de l'écran), coffre
// verrouillé, réglages d'alertes persistés.

import (
	"testing"

	"marexgen/win/systeme"
)

func appMonPCTest(t *testing.T) *App {
	t.Helper()
	app, _, _, _ := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()
	app.motDePasse = "test"
	return app
}

func TestMonPCOuvrirPageWindowsListeFixe(t *testing.T) {
	app := appMonPCTest(t)
	var recues []string
	app.ouvrirPageWindows = func(uri string) error {
		recues = append(recues, uri)
		return nil
	}
	attendues := map[string]string{
		"windows-update": "ms-settings:windowsupdate",
		"securite":       "ms-settings:windowsdefender",
		"stockage":       "ms-settings:storagesense",
		"batterie":       "ms-settings:batterysaver",
		"applications":   "ms-settings:appsfeatures",
		"reseau":         "ms-settings:network-status",
		"imprimantes":    "ms-settings:printers",
	}
	for cle, adresse := range attendues {
		r := app.MonPCOuvrirPageWindows(cle)
		if r.Erreur != "" || r.Valeur != cle {
			t.Fatalf("MonPCOuvrirPageWindows(%q) = %+v", cle, r)
		}
		if recues[len(recues)-1] != adresse {
			t.Fatalf("clé %q : adresse %q, attendue %q", cle, recues[len(recues)-1], adresse)
		}
	}
	// Adresse inconnue / venue de l'écran : refusée, rien n'est lancé.
	for _, cle := range []string{"", "ms-settings:windowsupdate", "https://exemple.invalid", "../securite"} {
		avant := len(recues)
		if r := app.MonPCOuvrirPageWindows(cle); r.Erreur == "" {
			t.Fatalf("clé %q acceptée à tort", cle)
		}
		if len(recues) != avant {
			t.Fatalf("clé %q : quelque chose a été lancé", cle)
		}
	}
}

func TestMonPCCoffreVerrouille(t *testing.T) {
	app := appMonPCTest(t)
	app.motDePasse = ""
	etat := app.MonPCEtat()
	if !etat.Verrouille || len(etat.Sections) != 0 {
		t.Fatalf("état verrouillé : %+v", etat)
	}
	app.ouvrirPageWindows = func(string) error {
		t.Fatal("rien ne doit s'ouvrir coffre verrouillé")
		return nil
	}
	if r := app.MonPCOuvrirPageWindows("securite"); r.Erreur == "" {
		t.Fatal("page ouverte coffre verrouillé")
	}
	if etat := app.MonPCVerifierMaintenant(); !etat.Verrouille {
		t.Fatal("vérification lancée coffre verrouillé")
	}
}

func TestMonPCReglagesAlertesAllerRetour(t *testing.T) {
	app := appMonPCTest(t)
	reglages := app.MonPCReglagesAlertes()
	if !reglages.AucunAntivirus || reglages.ToutCouper {
		t.Fatalf("défauts : %+v", reglages)
	}
	reglages.EcranBleu = false
	reglages.ToutCouper = true
	if relu := app.MonPCDefinirReglagesAlertes(reglages); relu.EcranBleu || !relu.ToutCouper {
		t.Fatalf("réglages rendus : %+v", relu)
	}
	// Nouvel App sur le même dossier : réglages relus du disque.
	app2 := appMonPCTest(t)
	app2.dossierApp = app.dossierApp
	if relu := app2.MonPCReglagesAlertes(); relu.EcranBleu || !relu.ToutCouper {
		t.Fatalf("réglages persistés : %+v", relu)
	}
	// L'état expose les réglages pour Paramètres > Mon PC.
	etat := app.MonPCEtat()
	if etat.Reglages == nil || !etat.Reglages.ToutCouper {
		t.Fatalf("réglages dans l'état : %+v", etat.Reglages)
	}
	var _ systeme.ReglagesAlertesSante = reglages
}

func TestMonPCIgnorerConseilCoffreVerrouille(t *testing.T) {
	app := appMonPCTest(t)
	// Aucun conseil dans cet état vide : l'appel ne panique pas.
	etat := app.MonPCIgnorerConseil("inconnu")
	if etat.Verrouille {
		t.Fatal("coffre déverrouillé attendu")
	}
	app.motDePasse = ""
	etat = app.MonPCIgnorerConseil("batterie-arrets")
	if !etat.Verrouille {
		t.Fatal("coffre verrouillé doit refuser sans écrire")
	}
}

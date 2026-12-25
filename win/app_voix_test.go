package main

import (
	"errors"
	"testing"
)

func TestParametresVoixParseEtDefauts(t *testing.T) {
	p := parametresDepuis(map[string]any{})
	if p.VoixNom != "" || p.VoixVitesse != 1.0 || p.VoixAuto {
		t.Fatalf("défauts voix : %+v", p)
	}
	p = parametresDepuis(map[string]any{
		"voix_nom":     "Microsoft Hortense",
		"voix_vitesse": 1.25,
		"voix_auto":    true,
	})
	if p.VoixNom != "Microsoft Hortense" || p.VoixVitesse != 1.25 || !p.VoixAuto {
		t.Fatalf("voix parsée : %+v", p)
	}
	p = parametresDepuis(map[string]any{"voix_vitesse": 1})
	if p.VoixVitesse != 1.0 {
		t.Fatalf("vitesse entier : %+v", p.VoixVitesse)
	}
}

func TestOuvrirReglagesVocauxAdresseFixe(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	var recu string
	app.ouvrirParametresVocaux = func(uri string) error {
		recu = uri
		return nil
	}
	r := app.OuvrirReglagesVocaux()
	if r.Erreur != "" || recu != "ms-settings:speech" {
		t.Fatalf("OuvrirReglagesVocaux = %+v, uri = %q", r, recu)
	}
	app.ouvrirParametresVocaux = func(string) error { return errors.New("boom") }
	if r := app.OuvrirReglagesVocaux(); r.Erreur == "" {
		t.Fatal("erreur d'ouverture non signalée")
	}
}

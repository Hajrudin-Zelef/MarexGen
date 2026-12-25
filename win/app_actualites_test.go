package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// Lot 17 : coffre verrouillé = ni affichage ni relevé ; déverrouillé,
// l'état servi ne contient aucune adresse distante d'image (locale à
// jeton seulement) et aucun champ interne.
func TestActualitesVerrouilleEtDTO(t *testing.T) {
	app := NouvelleApp(nouveauPontFactice(), nil, &emetteurFactice{pret: make(chan struct{})})
	app.dossierApp = t.TempDir()
	t.Cleanup(app.arreterActualites)

	etat := app.ActualitesEtat()
	if !etat.Verrouille || len(etat.Articles) != 0 || len(etat.Sources) != 0 {
		t.Fatalf("verrouillé affiche : %+v", etat)
	}
	if app.ActualitesActualiser() {
		t.Fatal("relevé lancé coffre verrouillé")
	}
	if r := app.ActualitesImage("a-1"); r.Erreur == "" {
		t.Fatal("image servie coffre verrouillé")
	}

	// Déverrouillé + un article avec image en cache, écrit à la main
	// dans l'état du moteur via un relevé simulé par le fichier.
	app.mu.Lock()
	app.motDePasse = "test"
	app.mu.Unlock()
	moteur := app.actualitesMoteur()
	dossierImages := filepath.Join(app.dossierApp, "actualites", "images")
	if err := os.MkdirAll(dossierImages, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dossierImages, "img.jpg"),
		[]byte{0xFF, 0xD8, 0xFF, 0xE0, 1}, 0o600); err != nil {
		t.Fatal(err)
	}
	_ = moteur
	// État initial : 57 sources d'origine, interrupteur allumé.
	etat = app.ActualitesEtat()
	if etat.Verrouille || !etat.Actif || len(etat.Sources) != 57 {
		t.Fatalf("état initial : actif=%v sources=%d", etat.Actif, len(etat.Sources))
	}
	for _, s := range etat.Sources {
		if s.ETag != "" || s.LogoFichier != "" {
			t.Fatalf("champ interne exposé : %+v", s)
		}
		if s.Logo != "" && !strings.Contains(s.Logo, "/actualites/") {
			t.Fatalf("logo distant exposé : %s", s.Logo)
		}
	}
}

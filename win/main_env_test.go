package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// Mode bundle : le pont doit trouver le Chromium embarqué du bundle
// (ms-playwright à côté de l'exe), sinon Playwright cherche dans le cache
// système et la navigation échoue sur le PC destinataire.
func TestEnvPontBundleExposeChromiumEmbarque(t *testing.T) {
	dossierExe := filepath.Join("C:", "App", "MarexGen-portable")
	donnees := filepath.Join("C:", "Users", "X", "AppData", "Roaming", "MarexGen")

	env := envPont(dossierExe, donnees)

	var data, coffre, playwright string
	for _, ligne := range env {
		switch {
		case strings.HasPrefix(ligne, "MAREXGEN_DATA="):
			data = strings.TrimPrefix(ligne, "MAREXGEN_DATA=")
		case strings.HasPrefix(ligne, "MAREXGEN_COFFRE="):
			coffre = strings.TrimPrefix(ligne, "MAREXGEN_COFFRE=")
		case strings.HasPrefix(ligne, "PLAYWRIGHT_BROWSERS_PATH="):
			playwright = strings.TrimPrefix(ligne, "PLAYWRIGHT_BROWSERS_PATH=")
		}
	}
	if data == "" || coffre == "" || playwright == "" {
		t.Fatalf("envPont bundle = %v, attendu MAREXGEN_DATA, MAREXGEN_COFFRE et PLAYWRIGHT_BROWSERS_PATH", env)
	}
	if filepath.Base(playwright) != "ms-playwright" {
		t.Errorf("PLAYWRIGHT_BROWSERS_PATH = %q, attendu un dossier ms-playwright", playwright)
	}
	if !strings.HasPrefix(playwright, dossierExe) {
		t.Errorf("PLAYWRIGHT_BROWSERS_PATH = %q hors du dossier exe %q", playwright, dossierExe)
	}
	if coffre != filepath.Join(data, "coffre.enc") {
		t.Errorf("MAREXGEN_COFFRE = %q, attendu %q", coffre, filepath.Join(data, "coffre.enc"))
	}
}

// Hors bundle (dev, wails dev, go run) : aucun env portable — le Chromium
// système et les chemins historiques restent utilisés.
func TestEnvPontHorsBundleVide(t *testing.T) {
	if env := envPont(filepath.Join("C:", "dev", "win", "build", "bin"), ""); len(env) != 0 {
		t.Fatalf("envPont hors bundle = %v, attendu vide", env)
	}
}

// Lots 8-12 : le dossier des données ajoutées suit celui du pont — AppData
// en bundle, <travail>/data en dev — et il est toujours absolu (il part
// dans les consignes de l'agent et dans l'environnement du pont).
func TestDossierDonneesApp(t *testing.T) {
	bundle := filepath.Join(t.TempDir(), "MarexGen")
	if got := dossierDonneesApp(".", bundle); got != bundle {
		t.Errorf("bundle : %q, voulu %q", got, bundle)
	}
	got := dossierDonneesApp("depot", "")
	if !filepath.IsAbs(got) || filepath.Base(got) != "data" || filepath.Base(filepath.Dir(got)) != "depot" {
		t.Errorf("dev : %q, voulu <abs>/depot/data", got)
	}
}

// Lot 18-2 E : la fenêtre naît dans la couleur du dernier thème choisi.
func TestThemeEnregistre(t *testing.T) {
	dossier := t.TempDir()
	if theme := themeEnregistre(dossier); theme != "clair" {
		t.Fatalf("sans fichier : %q, clair attendu", theme)
	}
	ecrire := func(contenu string) {
		if err := os.WriteFile(filepath.Join(dossier, "parametres.json"),
			[]byte(contenu), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	ecrire(`{"theme":"sombre"}`)
	if theme := themeEnregistre(dossier); theme != "sombre" {
		t.Fatalf("sombre enregistré : %q", theme)
	}
	ecrire(`{"theme":"clair"}`)
	if theme := themeEnregistre(dossier); theme != "clair" {
		t.Fatalf("clair enregistré : %q", theme)
	}
	ecrire(`pas du json`)
	if theme := themeEnregistre(dossier); theme != "clair" {
		t.Fatalf("fichier illisible : %q, clair attendu", theme)
	}
	if fondFenetre("sombre").R != 11 || fondFenetre("clair").R != 255 {
		t.Fatal("couleurs de fond de fenêtre inattendues")
	}
}

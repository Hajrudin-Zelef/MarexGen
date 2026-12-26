package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

// Lot 14d : binding EcranPageInfo — service absent, présent, coffre
// verrouillé, fichier invalide. Le jeton ne sort que par ce binding.

func appPageTest(t *testing.T, contenu string) *App {
	t.Helper()
	dossier := t.TempDir()
	if contenu != "" {
		if err := os.MkdirAll(filepath.Join(dossier, "page"), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(dossier, "page", "service.json"), []byte(contenu), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	return &App{dossierApp: dossier, motDePasse: "ouvert"}
}

func TestEcranPageInfoAbsent(t *testing.T) {
	if info := appPageTest(t, "").EcranPageInfo(); info != (EcranPage{}) {
		t.Fatalf("service absent : attendu vide, reçu %+v", info)
	}
	if info := (&App{motDePasse: "ouvert"}).EcranPageInfo(); info != (EcranPage{}) {
		t.Fatalf("dossier inconnu : attendu vide, reçu %+v", info)
	}
}

func TestEcranPageInfoPresent(t *testing.T) {
	app := appPageTest(t, `{"port": 51234, "jeton": "abc123", "pid": 4242}`)
	info := app.EcranPageInfo()
	if info.URL != "ws://127.0.0.1:51234/ecran" || info.Jeton != "abc123" {
		t.Fatalf("service présent : reçu %+v", info)
	}
}

func TestEcranPageInfoCoffreVerrouille(t *testing.T) {
	app := appPageTest(t, `{"port": 51234, "jeton": "abc123", "pid": 4242}`)
	app.motDePasse = ""
	if info := app.EcranPageInfo(); info != (EcranPage{}) {
		t.Fatalf("coffre verrouillé : le jeton ne doit pas sortir, reçu %+v", info)
	}
}

func TestEcranPageInfoInvalide(t *testing.T) {
	for _, contenu := range []string{
		`pas du json`,
		`{"port": 0, "jeton": "abc"}`,
		`{"port": 70000, "jeton": "abc"}`,
		`{"port": 51234, "jeton": ""}`,
		`{}`,
	} {
		if info := appPageTest(t, contenu).EcranPageInfo(); info != (EcranPage{}) {
			t.Fatalf("fichier %q : attendu vide, reçu %+v", contenu, info)
		}
	}
}

// Lot 14d : réglage page_sans_fenetre côté Go — défaut vrai, lecture
// settings_get (parametresDepuis), clé JSON relue par le front après
// rechargement (ParametresLire → appliquerParametres).
func TestParametresPageSansFenetre(t *testing.T) {
	if !parametresDefaut().PageSansFenetre {
		t.Fatal("défaut page_sans_fenetre : attendu vrai")
	}
	if p := parametresDepuis(map[string]any{}); !p.PageSansFenetre {
		t.Fatal("clé absente (ancien fichier) : attendu vrai")
	}
	if p := parametresDepuis(map[string]any{"page_sans_fenetre": false}); p.PageSansFenetre {
		t.Fatal("clé false : attendu faux")
	}
	if p := parametresDepuis(map[string]any{"page_sans_fenetre": "non"}); !p.PageSansFenetre {
		t.Fatal("clé invalide : attendu défaut vrai")
	}
	brut, err := json.Marshal(parametresDepuis(map[string]any{"page_sans_fenetre": false}))
	if err != nil {
		t.Fatal(err)
	}
	var relu map[string]any
	if err := json.Unmarshal(brut, &relu); err != nil {
		t.Fatal(err)
	}
	if v, ok := relu["page_sans_fenetre"].(bool); !ok || v {
		t.Fatalf("JSON vers le front : page_sans_fenetre=false attendu, reçu %s", brut)
	}
}

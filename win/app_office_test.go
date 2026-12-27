package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"marexgen/win/fichiers"
)

// Lot 18-3 A : accord de la carte « Modifier ce fichier ? » et
// vérification Office des Réglages. Aucun nom réel.
func TestOfficeAccordPreuve(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	proposition := "0123456789abcdef"
	hash := strings.Repeat("a", 64)
	if rep := app.OfficeAccord(proposition, hash); rep["ok"] != true {
		t.Fatalf("accord refusé : %v", rep)
	}
	chemin := filepath.Join(app.dossierApp, "documents",
		"accord-modification-"+proposition+".json")
	brut, err := os.ReadFile(chemin)
	if err != nil {
		t.Fatal(err)
	}
	var preuve map[string]any
	if err := json.Unmarshal(brut, &preuve); err != nil ||
		preuve["hash"] != hash {
		t.Fatalf("preuve illisible : %s", brut)
	}
	// Proposition ou hash illisibles : refus, aucun fichier écrit.
	for _, cas := range [][2]string{
		{"../evil", hash}, {proposition, "court"}, {"", ""},
	} {
		if rep := app.OfficeAccord(cas[0], cas[1]); rep["erreur"] == nil {
			t.Fatalf("accord illisible accepté : %v", cas)
		}
	}
}

func TestOfficeVerifierRelaie(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	app.executerOfficeFn = func() (map[string]any, error) {
		return map[string]any{
			"word": true, "excel": true, "powerpoint": false,
			"phrase": "Microsoft Office : trouvé (Word, Excel)"}, nil
	}
	rep := app.OfficeVerifier()
	if rep["phrase"] != "Microsoft Office : trouvé (Word, Excel)" {
		t.Fatalf("réponse inattendue : %v", rep)
	}
}

func TestCarteFichierModifieExtraite(t *testing.T) {
	contenu := "Fait.\n:::carte {\"type\":\"fichier-modifie\"," +
		"\"chemin\":\"C:\\\\data\\\\contrat_modifié.docx\"} :::"
	chemins := fichiers.ExtraireCartesFichier(contenu)
	if len(chemins) != 1 || chemins[0] != `C:\data\contrat_modifié.docx` {
		t.Fatalf("chemins inattendus : %v", chemins)
	}
}

func TestOfficePropositionLueDansLesDonnees(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	id := "0123456789abcdef"
	if rep := app.OfficeProposition(id); rep["erreur"] == nil {
		t.Fatalf("proposition absente acceptée : %v", rep)
	}
	dossier := filepath.Join(app.dossierApp, "documents", "propositions-fichiers")
	_ = os.MkdirAll(dossier, 0o755)
	_ = os.WriteFile(filepath.Join(dossier, id+".json"),
		[]byte(`{"carte":{"nom":"a.docx"}}`), 0o600)
	if rep := app.OfficeProposition(id); rep["nom"] != "a.docx" {
		t.Fatalf("carte inattendue : %v", rep)
	}
	if rep := app.OfficeProposition("../../x"); rep["erreur"] == nil {
		t.Fatal("chemin accepté")
	}
}

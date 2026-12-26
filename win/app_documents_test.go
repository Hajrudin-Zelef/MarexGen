package main

import (
	"os"
	"path/filepath"
	"testing"

	"marexgen/win/fichiers"
)

// Lot 18-1 : dossiers documents créés au démarrage, bindings relayés à
// documents.py, carte document enregistrée pour l'aperçu.

func TestDocumentsDossiersAuDemarrage(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	app.assurerDossiersDocuments()
	for _, sous := range []string{
		"modeles", "logos", "brouillons", "devis", "interventions",
		"rapports", "reunions", "visites",
	} {
		chemin := filepath.Join(app.dossierApp, "documents", sous)
		if st, err := os.Stat(chemin); err != nil || !st.IsDir() {
			t.Fatalf("dossier manquant : %s", chemin)
		}
	}
	// existant jamais déplacé ni supprimé : un fichier témoin survit
	temoin := filepath.Join(app.dossierApp, "documents", "devis", "temoin.txt")
	if err := os.WriteFile(temoin, []byte("x"), 0o644); err != nil {
		t.Fatal(err)
	}
	app.assurerDossiersDocuments()
	if _, err := os.Stat(temoin); err != nil {
		t.Fatal("fichier existant supprimé")
	}
}

func TestDocumentsBindingsRelayent(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	var appels [][]string
	app.executerDocumentsFn = func(stdin []byte, args ...string) (map[string]any, error) {
		appels = append(appels, args)
		return map[string]any{"prochain_numero": "DEV2027-001"}, nil
	}
	rep := app.DocumentsLire()
	if rep["prochain_numero"] != "DEV2027-001" {
		t.Fatalf("réponse inattendue : %v", rep)
	}
	app.DocumentsEnregistrer(map[string]any{"reglages": map[string]any{}})
	if len(appels) != 2 || appels[0][0] != "reglages-lire" || appels[1][0] != "reglages-ecrire" {
		t.Fatalf("appels inattendus : %v", appels)
	}
}

func TestDocumentsViergeEnregistreLePdf(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	pdf := filepath.Join(t.TempDir(), "Vierge_Devis.pdf")
	word := filepath.Join(t.TempDir(), "Vierge_Devis.docx")
	_ = os.WriteFile(pdf, []byte("%PDF"), 0o644)
	_ = os.WriteFile(word, []byte("docx"), 0o644)
	app.executerDocumentsFn = func(stdin []byte, args ...string) (map[string]any, error) {
		if len(args) != 2 || args[0] != "vierge" || args[1] != "devis" {
			t.Fatalf("args inattendus : %v", args)
		}
		return map[string]any{"chemin_pdf": pdf, "chemin_word": word}, nil
	}
	rep := app.DocumentsVierge("devis")
	fichier, ok := rep["fichier"].(map[string]any)
	if !ok || fichier["id"] == "" || fichier["nom"] != "Vierge_Devis.pdf" {
		t.Fatalf("fichier aperçu manquant : %v", rep)
	}
	if infos := app.DecrireFichiers([]string{pdf, word}); len(infos) != 2 ||
		infos[0].ID == "" || infos[1].ID == "" {
		t.Fatalf("pdf/word non enregistrés : %+v", infos)
	}
}

func TestCarteDocumentExtraite(t *testing.T) {
	contenu := "Voici le devis.\n:::carte {\"type\":\"document\",\"titre\":\"Devis\"," +
		"\"pdf\":\"C:\\\\data\\\\devis.pdf\",\"word\":\"C:\\\\data\\\\devis.docx\"," +
		"\"dossier\":\"C:\\\\data\"} :::"
	chemins := fichiers.ExtraireCartesFichier(contenu)
	if len(chemins) != 2 || chemins[0] != `C:\data\devis.pdf` ||
		chemins[1] != `C:\data\devis.docx` {
		t.Fatalf("chemins inattendus : %v", chemins)
	}
}

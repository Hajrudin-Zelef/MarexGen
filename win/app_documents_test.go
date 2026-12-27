package main

import (
	"crypto/sha256"
	"encoding/hex"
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

// Lot 18-2 F : dossier signature-cachet créé au démarrage, commandes
// de la page relayées, commande inconnue toujours refusée.
func TestDocumentsSignatureCachet(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	app.assurerDossiersDocuments()
	chemin := filepath.Join(app.dossierApp, "documents", "signature-cachet")
	if st, err := os.Stat(chemin); err != nil || !st.IsDir() {
		t.Fatalf("dossier signature-cachet manquant : %s", chemin)
	}
	var appels []string
	app.executerDocumentsFn = func(stdin []byte, args ...string) (map[string]any, error) {
		appels = append(appels, args[0])
		return map[string]any{"ok": true}, nil
	}
	for _, commande := range []string{
		"signature-cachet-lire", "signature-cachet-enregistrer",
		"signature-cachet-supprimer", "signature-cachet-largeur",
	} {
		if rep := app.DocumentsOutil(commande, map[string]any{}); rep["ok"] != true {
			t.Fatalf("commande %s refusée : %v", commande, rep)
		}
	}
	if len(appels) != 4 {
		t.Fatalf("appels inattendus : %v", appels)
	}
	if rep := app.DocumentsOutil("signature-cachet-inconnue", nil); rep["erreur"] == nil {
		t.Fatalf("commande inconnue acceptée : %v", rep)
	}
}

func TestCleDocumentsEmpreinteSeuleSurDisque(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	cle := app.clePourDocuments()
	brut, err := os.ReadFile(filepath.Join(app.dossierApp, "documents", "signature-cachet", "appli.sha256"))
	somme := sha256.Sum256([]byte(cle))
	if err != nil || len(cle) != 64 || string(brut) != hex.EncodeToString(somme[:]) || app.clePourDocuments() != cle {
		t.Fatalf("clé %d caractères, disque %q, %v", len(cle), brut, err)
	}
}

// Lot 18-1 B : commandes de l'éditeur de modèles relayées, import /
// export / logo candidat par les sélecteurs Windows seulement.
func TestDocumentsModelesEditeur(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	var appels [][]string
	app.executerDocumentsFn = func(stdin []byte, args ...string) (map[string]any, error) {
		appels = append(appels, args)
		return map[string]any{"ok": true}, nil
	}
	for _, commande := range []string{
		"modeles-lire", "modeles-apercu", "modeles-essai",
		"modeles-brouillon-ecrire", "modeles-brouillon-abandonner",
		"modeles-valider", "modeles-dupliquer", "modeles-renommer",
		"modeles-utiliser", "modeles-retablir", "modeles-supprimer",
		"modeles-exporter",
	} {
		if rep := app.DocumentsOutil(commande, map[string]any{}); rep["ok"] != true {
			t.Fatalf("commande %s refusée : %v", commande, rep)
		}
	}
	// Chemin venu du frontend : jamais relayé.
	for _, commande := range []string{
		"modeles-importer", "modeles-logo-choisir", "modeles-inconnue",
	} {
		if rep := app.DocumentsOutil(commande, map[string]any{}); rep["erreur"] == nil {
			t.Fatalf("commande %s acceptée sans sélecteur : %v", commande, rep)
		}
	}
	app.dialogueDocument = func(titre string) (string, error) {
		return filepath.Join(t.TempDir(), "choix.json"), nil
	}
	if rep := app.DocumentsImporterModeles(); rep["ok"] != true {
		t.Fatalf("import modèles refusé : %v", rep)
	}
	if rep := app.DocumentsChoisirLogoModele(); rep["ok"] != true {
		t.Fatalf("logo candidat refusé : %v", rep)
	}
	cible := filepath.Join(t.TempDir(), "modeles-documents.json")
	app.dialogueEnregistrement = func(nom string) (string, error) {
		if nom != "modeles-documents.json" {
			t.Fatalf("nom d'export inattendu : %s", nom)
		}
		return cible, nil
	}
	if rep := app.DocumentsExporterModeles(); rep["exporte"] != true {
		t.Fatalf("export modèles refusé : %v", rep)
	}
	if brut, err := os.ReadFile(cible); err != nil || len(brut) == 0 {
		t.Fatalf("fichier d'export absent : %v", err)
	}
	dernieres := appels[len(appels)-3:]
	if dernieres[0][0] != "modeles-importer" ||
		dernieres[1][0] != "modeles-logo-choisir" ||
		dernieres[2][0] != "modeles-exporter" {
		t.Fatalf("appels sélecteurs inattendus : %v", dernieres)
	}
}

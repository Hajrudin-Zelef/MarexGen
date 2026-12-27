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

// Lot 18-3 B : Arrêter/Enregistrer/Annuler/Ouvrir/Filee, clics seulement.
func TestOfficeArreterVisible(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	if rep := app.OfficeArreterVisible("0123456789abcdef"); rep["ok"] != true {
		t.Fatalf("arrêt refusé : %v", rep)
	}
	chemin := filepath.Join(app.dossierApp, "documents",
		"arret-visible-0123456789abcdef.flag")
	if _, err := os.Stat(chemin); err != nil {
		t.Fatal("drapeau d'arrêt absent")
	}
	if rep := app.OfficeArreterVisible("../evil"); rep["erreur"] == nil {
		t.Fatal("proposition illisible acceptée")
	}
	// Un nouvel accord efface l'ancien arrêt (nouvelle intention).
	_ = app.OfficeAccord("0123456789abcdef", strings.Repeat("a", 64))
	if _, err := os.Stat(chemin); !os.IsNotExist(err) {
		t.Fatal("ancien arrêt non effacé par le nouvel accord")
	}
}

func TestOfficeVisibleActionRelaie(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	var commande string
	app.executerOfficeCommandeFn = func(c string, stdin []byte) (map[string]any, error) {
		commande = c
		return map[string]any{"ok": true}, nil
	}
	if rep := app.OfficeVisibleAction("enregistrer", "0123456789abcdef"); rep["ok"] != true {
		t.Fatalf("enregistrer refusé : %v", rep)
	}
	if commande != "enregistrer-visible" {
		t.Fatalf("commande relayée : %s", commande)
	}
	if rep := app.OfficeVisibleAction("effacer", "0123456789abcdef"); rep["erreur"] == nil {
		t.Fatal("action inconnue acceptée")
	}
	if rep := app.FileeVerifier(); rep["ok"] != true || commande != "filee" {
		t.Fatalf("filee non relayé : %v %s", rep, commande)
	}
}

func TestOfficeOuvrirExtensions(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	var ouvert string
	app.ouvrirAvecFichier = func(chemin string) error { ouvert = chemin; return nil }
	chemin := filepath.Join(t.TempDir(), "contrat.docx")
	_ = os.WriteFile(chemin, []byte("x"), 0o600)
	if rep := app.OfficeOuvrir(chemin); rep["ok"] != true || ouvert != chemin {
		t.Fatalf("ouverture refusée : %v", rep)
	}
	exe := filepath.Join(t.TempDir(), "programme.exe")
	_ = os.WriteFile(exe, []byte("x"), 0o600)
	if rep := app.OfficeOuvrir(exe); rep["erreur"] == nil {
		t.Fatal("exécutable ouvert")
	}
	if rep := app.OfficeOuvrir(chemin + ".docx"); rep["erreur"] == nil {
		t.Fatal("fichier absent ouvert")
	}
}

func TestParametresOfficeFilee(t *testing.T) {
	p := parametresDepuis(map[string]any{
		"office_fichier_ouvert": "visible",
		"filee_dossier":         `C:\Filee`,
		"filee_confirme":        `C:\Filee\filee.exe`,
	})
	if p.OfficeFichierOuvert != "visible" || p.FileeDossier == "" ||
		p.FileeConfirme == "" {
		t.Fatalf("paramètres 18-3 B perdus : %+v", p)
	}
	if parametresDefaut().OfficeFichierOuvert != "demander" {
		t.Fatal("défaut fichier ouvert != demander")
	}
	p = parametresDepuis(map[string]any{"office_fichier_ouvert": "nimporte"})
	if p.OfficeFichierOuvert != "demander" {
		t.Fatal("valeur inconnue acceptée")
	}
}

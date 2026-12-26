package main

// Lot 15 : clés fournisseurs d'appli — aller-retour DPAPI (fichier 0600),
// validation fermée, transmission au pont (RAM), relais état/test, et fuite :
// la fausse clé ne doit apparaître dans AUCUN retour destiné au front.

import (
	"encoding/json"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

const fausseCleFournisseur = "fausse-cle-fournisseur-0000wxyz"

// sansFuite : sérialise un retour front et vérifie l'absence de la clé
// (l'indice ••••wxyz, lui, est autorisé).
func sansFuite(t *testing.T, retours ...map[string]any) {
	t.Helper()
	for _, rep := range retours {
		brut, err := json.Marshal(rep)
		if err != nil {
			t.Fatalf("marshal %v : %v", rep, err)
		}
		if strings.Contains(string(brut), fausseCleFournisseur) ||
			strings.Contains(string(brut), "fausse-cle-fournisseur") {
			t.Fatalf("clé dans un retour front : %s", brut)
		}
	}
}

func TestFournisseurCleAllerRetourStatutSupprimer(t *testing.T) {
	dossier := t.TempDir()
	// Un coffre factice : il ne doit jamais être touché.
	coffre := filepath.Join(dossier, "coffre.enc")
	if err := os.WriteFile(coffre, []byte("coffre-intact"), 0o600); err != nil {
		t.Fatal(err)
	}
	a := &App{dossierApp: dossier}

	statut := a.FournisseurCleEnregistrer("deepseek", fausseCleFournisseur, "hote.exemple")
	if statut["enregistree"] != true || statut["indice"] != "••••wxyz" ||
		statut["source"] != "appli" {
		t.Fatalf("statut après enregistrement = %v", statut)
	}
	chemin := filepath.Join(dossier, "secrets", "fournisseur-deepseek.cle")
	info, err := os.Stat(chemin)
	if err != nil {
		t.Fatalf("fournisseur-deepseek.cle absent : %v", err)
	}
	if runtime.GOOS != "windows" && info.Mode().Perm() != 0o600 {
		t.Fatalf("permissions = %o, veux 600", info.Mode().Perm())
	}
	if a.lireCleFournisseur("deepseek") != fausseCleFournisseur {
		t.Fatal("aller-retour clé deepseek")
	}
	// Aucun temporaire d'écriture atomique ne traîne.
	entrees, _ := os.ReadDir(filepath.Join(dossier, "secrets"))
	for _, e := range entrees {
		if strings.HasSuffix(e.Name(), ".tmp") {
			t.Fatalf("temporaire restant : %s", e.Name())
		}
	}
	sansFuite(t, statut, a.FournisseurCleStatut("deepseek"))

	// Ré-enregistrement (remplacement) : nouvel indice, même fichier.
	statut2 := a.FournisseurCleEnregistrer("deepseek", "autre-fausse-cle-abcd", "hote.exemple")
	if statut2["indice"] != "••••abcd" {
		t.Fatalf("indice après remplacement = %v", statut2)
	}

	// Suppression = revenir à la clé du coffre : fichier retiré.
	suppr := a.FournisseurCleSupprimer("deepseek")
	if suppr["enregistree"] != false {
		t.Fatalf("suppression = %v", suppr)
	}
	if _, err := os.Stat(chemin); !os.IsNotExist(err) {
		t.Fatal("fichier toujours là après suppression")
	}
	if st := a.FournisseurCleStatut("deepseek"); st["enregistree"] != false ||
		st["indice"] != "" {
		t.Fatalf("statut après suppression = %v", st)
	}
	// Supprimer sans fichier : sans erreur (idempotent).
	if rep := a.FournisseurCleSupprimer("deepseek"); rep["erreur"] != nil {
		t.Fatalf("double suppression = %v", rep)
	}

	brut, err := os.ReadFile(coffre)
	if err != nil || string(brut) != "coffre-intact" {
		t.Fatalf("coffre.enc touché : %q %v", brut, err)
	}
}

func TestFournisseurCleValidation(t *testing.T) {
	a := &App{dossierApp: t.TempDir()}

	// Id hors liste fermée refusé partout, rien n'est écrit.
	for _, rep := range []map[string]any{
		a.FournisseurCleStatut("inconnu"),
		a.FournisseurCleEnregistrer("inconnu", fausseCleFournisseur, "hote.exemple"),
		a.FournisseurCleEnregistrer("../deepseek", fausseCleFournisseur, "hote.exemple"),
		a.FournisseurCleSupprimer("inconnu"),
	} {
		if _, ok := rep["erreur"]; !ok {
			t.Fatalf("id inconnu accepté : %v", rep)
		}
		sansFuite(t, rep)
	}
	if _, err := os.Stat(filepath.Join(a.dossierApp, "secrets")); !os.IsNotExist(err) {
		t.Fatal("dossier secrets créé pour un id inconnu")
	}

	// Clé vide / blancs / trop longue / avec espace : refusées, sans écho.
	for _, cle := range []string{"", "   ", strings.Repeat("x", tailleMaxCleFournisseur+1),
		"cle avec espace", "cle\nsaut"} {
		rep := a.FournisseurCleEnregistrer("ollama", cle, "hote.exemple")
		if _, ok := rep["erreur"]; !ok {
			t.Fatalf("clé invalide acceptée (longueur %d) : %v", len(cle), rep)
		}
	}
	if st := a.FournisseurCleStatut("ollama"); st["enregistree"] != false {
		t.Fatalf("clé invalide enregistrée : %v", st)
	}

	// Tous les ids du contrat sont acceptés.
	for _, id := range []string{"deepseek", "openrouter", "opencode", "freeai",
		"freellmapi", "llamacpp", "ollama", "lmstudio", "strata", "basalt"} {
		if rep := a.FournisseurCleEnregistrer(id, fausseCleFournisseur, "hote.exemple"); rep["erreur"] != nil {
			t.Fatalf("%s refusé : %v", id, rep)
		}
	}
}

// Transmission au pont : enregistrer/supprimer envoient fournisseurs_cles
// (RAM seulement) ; FournisseursCles envoie toutes les clés déchiffrables.
func TestFournisseursTransmissionPont(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()

	app.FournisseurCleEnregistrer("deepseek", fausseCleFournisseur, "hote.exemple")
	cmd := pont.dernier()
	if cmd["name"] != "fournisseurs_cles" {
		t.Fatalf("commande = %v", cmd)
	}
	cles, _ := cmd["cles"].(map[string]any)
	if cleTransmise(cles, "deepseek") != fausseCleFournisseur+"@hote.exemple" || len(cles) != 1 {
		t.Fatalf("cles transmises = %v", cles)
	}

	app.FournisseurCleEnregistrer("ollama", "fausse-cle-locale-1234", "hote.exemple")
	app.FournisseursCles() // comme après auth/réauth
	cles, _ = pont.dernier()["cles"].(map[string]any)
	if cleTransmise(cles, "deepseek") != fausseCleFournisseur+"@hote.exemple" ||
		cleTransmise(cles, "ollama") != "fausse-cle-locale-1234@hote.exemple" || len(cles) != 2 {
		t.Fatalf("FournisseursCles = %v", cles)
	}

	// Suppression : "" transmis = revenir à la clé du coffre côté pont.
	app.FournisseurCleSupprimer("deepseek")
	cles, _ = pont.dernier()["cles"].(map[string]any)
	if cleTransmise(cles, "deepseek") != "@" {
		t.Fatalf("suppression transmise = %v", cles)
	}
}

// Pont absent : état vide, test Injoignable — jamais de panique ni de clé.
func TestFournisseursEtatEtTesterPontAbsent(t *testing.T) {
	a := &App{dossierApp: t.TempDir()}
	a.FournisseurCleEnregistrer("deepseek", fausseCleFournisseur, "hote.exemple")
	a.FournisseursCles() // sans pont : sans effet, sans panique

	etat := a.FournisseursEtat()
	fournisseurs, ok := etat["fournisseurs"].([]any)
	if !ok || len(fournisseurs) != 0 {
		t.Fatalf("état sans pont = %v", etat)
	}
	test := a.FournisseurTester("deepseek")
	if test["etat"] != "Injoignable" || test["message"] != "pont indisponible" ||
		test["fournisseur"] != "deepseek" {
		t.Fatalf("test sans pont = %v", test)
	}
	// Id inconnu : Injoignable aussi, message dédié.
	if rep := a.FournisseurTester("inconnu"); rep["etat"] != "Injoignable" {
		t.Fatalf("test id inconnu = %v", rep)
	}
	sansFuite(t, etat, test)
}

// Pont présent mais muet : les délais (raccourcis ici) bornent l'attente.
func TestFournisseursEtatEtTesterPontMuet(t *testing.T) {
	ancienEtat, ancienTester := delaiFournisseursEtat, delaiFournisseurTester
	delaiFournisseursEtat, delaiFournisseurTester = 30*time.Millisecond, 30*time.Millisecond
	t.Cleanup(func() {
		delaiFournisseursEtat, delaiFournisseurTester = ancienEtat, ancienTester
	})

	app, _, _, _ := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()
	if etat := app.FournisseursEtat(); len(etat["fournisseurs"].([]any)) != 0 {
		t.Fatalf("état pont muet = %v", etat)
	}
	if test := app.FournisseurTester("ollama"); test["etat"] != "Injoignable" ||
		test["message"] != "pont indisponible" {
		t.Fatalf("test pont muet = %v", test)
	}
}

// Relais état : la réponse du pont est renvoyée, indice/source d'appli
// fusionnés depuis le DPAPI quand le pont ne les a pas, jamais d'écrasement
// d'une valeur présente, et une clé glissée par le pont est retirée.
func TestFournisseursEtatFusionIndiceAppli(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()
	app.FournisseurCleEnregistrer("deepseek", fausseCleFournisseur, "hote.exemple")
	app.FournisseurCleEnregistrer("ollama", "fausse-cle-locale-1234", "hote.exemple")

	pont.surEnvoyer = func(cmd map[string]any) {
		if cmd["name"] != "fournisseurs_etat" {
			return
		}
		app.distribuer(map[string]any{
			"name": "fournisseurs_etat", "id": cmd["id"],
			"fournisseurs": []any{
				// Sans indice/source : à compléter depuis le DPAPI.
				map[string]any{"id": "deepseek", "etat": "Prêt",
					"cle": fausseCleFournisseur},
				// Indice/source déjà connus du pont : intacts.
				map[string]any{"id": "ollama", "etat": "Prêt",
					"indice": "••••1234", "source": "appli"},
				// Sans clé d'appli : rien n'est inventé.
				map[string]any{"id": "openrouter", "etat": "Clé absente"},
			},
		})
	}

	etat := app.FournisseursEtat()
	sansFuite(t, etat)
	fournisseurs := etat["fournisseurs"].([]any)
	if len(fournisseurs) != 3 {
		t.Fatalf("fournisseurs = %v", fournisseurs)
	}
	deepseek := fournisseurs[0].(map[string]any)
	if deepseek["indice"] != "••••wxyz" || deepseek["source"] != "appli" ||
		deepseek["enregistree"] != true {
		t.Fatalf("fusion deepseek = %v", deepseek)
	}
	if _, present := deepseek["cle"]; present {
		t.Fatalf("clé du pont non retirée : %v", deepseek)
	}
	ollama := fournisseurs[1].(map[string]any)
	if ollama["indice"] != "••••1234" || ollama["source"] != "appli" {
		t.Fatalf("valeurs du pont écrasées : %v", ollama)
	}
	openrouter := fournisseurs[2].(map[string]any)
	if _, present := openrouter["indice"]; present {
		t.Fatalf("indice inventé sans clé d'appli : %v", openrouter)
	}
}

// Relais test : commande fournisseur_tester, réponse du pont renvoyée
// (clé éventuelle retirée, fournisseur complété si absent).
func TestFournisseurTesterRelaisPont(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()
	app.FournisseurCleEnregistrer("basalt", fausseCleFournisseur, "hote.exemple")

	var recue map[string]any
	pont.surEnvoyer = func(cmd map[string]any) {
		if cmd["name"] != "fournisseur_tester" {
			return
		}
		recue = cmd
		app.distribuer(map[string]any{
			"name": "fournisseur_tester", "id": cmd["id"],
			"etat": "Prêt", "modele": "qwen4", "duree_ms": float64(42),
			"cle": fausseCleFournisseur,
		})
	}

	rep := app.FournisseurTester("basalt")
	if recue["fournisseur"] != "basalt" {
		t.Fatalf("commande test = %v", recue)
	}
	if rep["etat"] != "Prêt" || rep["fournisseur"] != "basalt" ||
		rep["modele"] != "qwen4" {
		t.Fatalf("réponse test = %v", rep)
	}
	sansFuite(t, rep)
}

// « clé@hôte » d'une entrée transmise au pont.
func cleTransmise(cles map[string]any, id string) string {
	entree, ok := cles[id].(map[string]any)
	if !ok {
		return "absente"
	}
	return entree["cle"].(string) + "@" + entree["hote"].(string)
}

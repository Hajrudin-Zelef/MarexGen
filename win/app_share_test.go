package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"

	"marexgen/win/fichiers"
)

func TestEnregistrerPartageDialogueAnnulationEtTaille(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	dir := t.TempDir()
	var nomPropose string
	app.dialogueEnregistrement = func(nom string) (string, error) {
		nomPropose = nom
		return filepath.Join(dir, "sortie.md"), nil
	}
	r := app.EnregistrerPartage("# Réponse", `Demande: essai / test`)
	if r.Erreur != "" || r.Valeur == "" {
		t.Fatalf("EnregistrerPartage = %+v", r)
	}
	if nomPropose != "Demande essai test.md" {
		t.Fatalf("nom proposé = %q", nomPropose)
	}
	got, _ := os.ReadFile(r.Valeur)
	if string(got) != "# Réponse" {
		t.Fatalf("contenu = %q", got)
	}

	// Annulation : dialogue vide, aucun fichier écrit.
	app.dialogueEnregistrement = func(string) (string, error) { return "", nil }
	if r := app.EnregistrerPartage("x", "q"); r.Erreur != "" || r.Valeur != "" {
		t.Fatalf("annulation = %+v", r)
	}

	// Plus de 5 Mo : refusé avant le dialogue.
	appele := false
	app.dialogueEnregistrement = func(string) (string, error) { appele = true; return "", nil }
	if r := app.EnregistrerPartage(strings.Repeat("x", fichiers.MaxPartageOctets+1), "q"); r.Erreur == "" {
		t.Fatal("taille > 5 Mo acceptée")
	}
	if appele {
		t.Fatal("dialogue ouvert pour un contenu trop gros")
	}

	// Dialogue en erreur : erreur propre, aucun fichier.
	app.dialogueEnregistrement = func(string) (string, error) { return "", os.ErrPermission }
	if r := app.EnregistrerPartage("x", "q"); r.Erreur == "" {
		t.Fatal("erreur du dialogue ignorée")
	}
}

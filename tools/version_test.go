package main

// Lot 19-4 : version de MarexGen-Tools affichée — valeur de
// construction par défaut, fichier VERSION voisin prioritaire.

import (
	"os"
	"path/filepath"
	"testing"
)

func TestVersionParDefaut(t *testing.T) {
	if versionApp != "1.0.0" {
		t.Fatalf("versionApp par défaut : %q", versionApp)
	}
	if got := lireVersion(t.TempDir()); got != "1.0.0" {
		t.Fatalf("sans fichier VERSION : %q", got)
	}
	if got := lireVersion(""); got != "1.0.0" {
		t.Fatalf("sans dossier : %q", got)
	}
}

func TestVersionFichierVoisinPrime(t *testing.T) {
	dossier := t.TempDir()
	if err := os.WriteFile(filepath.Join(dossier, "VERSION"),
		[]byte("1.2.3\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if got := lireVersion(dossier); got != "1.2.3" {
		t.Fatalf("fichier VERSION voisin : %q", got)
	}
	// Illisible : on garde la valeur de construction, jamais un texte libre.
	if err := os.WriteFile(filepath.Join(dossier, "VERSION"),
		[]byte("pas-une-version"), 0o644); err != nil {
		t.Fatal(err)
	}
	if got := lireVersion(dossier); got != "1.0.0" {
		t.Fatalf("VERSION illisible : %q", got)
	}
}

package fichiers

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"unicode/utf8"
)

func TestNomFichierPartageNettoyage(t *testing.T) {
	cas := []struct{ demande, attendu string }{
		{"Résume ce document", "Résume ce document.md"},
		{`a/b\c:d*e?f"g<h>i|j`, "a b c d e f g h i j.md"},
		{"CON", "reponse CON.md"},
		{"nul", "reponse nul.md"},
		{"CON.txt", "reponse CON.txt.md"},
		{"   ...   ", "reponse.md"},
		{"", "reponse.md"},
		{"ligne 1\nligne 2", "ligne 1.md"},
		{"rapport.md", "rapport.md"},
	}
	for _, c := range cas {
		if got := NomFichierPartage(c.demande); got != c.attendu {
			t.Fatalf("NomFichierPartage(%q) = %q, veux %q", c.demande, got, c.attendu)
		}
	}
	long := NomFichierPartage(strings.Repeat("é", 200))
	if !strings.HasSuffix(long, ".md") || utf8.RuneCountInString(strings.TrimSuffix(long, ".md")) > longueurMaxNomPartage {
		t.Fatalf("nom trop long : %d runes", utf8.RuneCountInString(long))
	}
	if strings.ContainsAny(long, `<>:"/\|?*`) {
		t.Fatalf("caractère interdit restant : %q", long)
	}
}

func TestEcrirePartageTailleEtEcriture(t *testing.T) {
	dir := t.TempDir()
	dest := filepath.Join(dir, "partage.md")
	if err := EcrirePartage(dest, []byte("# Bonjour\n")); err != nil {
		t.Fatal(err)
	}
	got, _ := os.ReadFile(dest)
	if string(got) != "# Bonjour\n" {
		t.Fatalf("contenu = %q", got)
	}
	trop := make([]byte, MaxPartageOctets+1)
	if err := EcrirePartage(filepath.Join(dir, "trop.md"), trop); err == nil {
		t.Fatal("contenu > 5 Mo accepté")
	}
	if _, err := os.Stat(filepath.Join(dir, "trop.md")); !os.IsNotExist(err) {
		t.Fatal("fichier trop gros créé")
	}
	if err := EcrirePartage("  ", []byte("x")); err == nil {
		t.Fatal("destination vide acceptée")
	}
}

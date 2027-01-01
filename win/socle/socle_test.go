package socle

import (
	"log"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestUnePanneResteDansSaTacheEtSeVoitAuJournal(t *testing.T) {
	dossier := t.TempDir()
	journal, err := OuvrirJournal(dossier)
	if err != nil {
		t.Fatal(err)
	}
	rendu, fini := false, make(chan struct{})
	go func() {
		defer close(fini)
		defer Rattraper("essai")
		defer func() { rendu = true }()
		panic("aïe")
	}()
	<-fini
	tours := 0
	for range 3 {
		Proteger("boucle", func() { tours++; panic("encore") })
	}
	Lenteur("documents.py liste", 1500*time.Millisecond)
	Lenteur("documents.py liste", 9*time.Second) // même minute : une ligne
	Chrono("rapide", time.Hour)()
	log.Print("message ordinaire")
	if err := journal.Close(); err != nil {
		t.Fatal(err)
	}
	brut, _ := os.ReadFile(filepath.Join(dossier, "marexgen.log"))
	texte := string(brut)
	if !rendu || tours != 3 {
		t.Errorf("rendu=%v tours=%d", rendu, tours)
	}
	for _, attendu := range []string{"panne rattrapée (essai) : aïe", "(boucle)", "documents.py liste, 1.5 s", "message ordinaire"} {
		if !strings.Contains(texte, attendu) {
			t.Errorf("journal sans %q", attendu)
		}
	}
	if strings.Count(texte, "lent :") != 1 {
		t.Error("lenteur répétée ou inventée")
	}
}

func TestEcrireAtomique(t *testing.T) {
	dossier := filepath.Join(t.TempDir(), "neuf")
	chemin := filepath.Join(dossier, "a.json")
	for _, contenu := range []string{"premier", "second"} {
		if err := EcrireAtomique(chemin, []byte(contenu), 0o600); err != nil {
			t.Fatal(err)
		}
		if brut, _ := os.ReadFile(chemin); string(brut) != contenu {
			t.Fatalf("lu %q", brut)
		}
	}
	// Renommage impossible : l'ancien reste, aucun temporaire ne traîne.
	occupe := filepath.Join(dossier, "dossier")
	_ = os.MkdirAll(filepath.Join(occupe, "x"), 0o755)
	if err := EcrireAtomique(occupe, []byte("x"), 0o600); err == nil {
		t.Error("échec attendu")
	}
	if entrees, _ := os.ReadDir(dossier); len(entrees) != 2 {
		t.Errorf("fichiers restants : %v", entrees)
	}
}

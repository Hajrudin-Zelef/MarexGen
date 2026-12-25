package fichiers

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func TestContenuInterditMemesReglesQuePython(t *testing.T) {
	brut, err := os.ReadFile(filepath.Join("..", "..", "tests", "contenu_interdit.json"))
	if err != nil {
		t.Fatal(err)
	}
	var cas struct{ Refuses, Acceptes []string }
	if err := json.Unmarshal(brut, &cas); err != nil || len(cas.Refuses) == 0 || len(cas.Acceptes) == 0 {
		t.Fatalf("cas illisibles : %v", err)
	}
	for _, nom := range cas.Refuses {
		if !EstContenuInterdit(nom) {
			t.Errorf("devrait être refusé : %q", nom)
		}
	}
	for _, nom := range cas.Acceptes {
		if EstContenuInterdit(nom) {
			t.Errorf("devrait être accepté : %q", nom)
		}
	}
}

func TestServeurMediaRefuseContenuInterdit(t *testing.T) {
	chemin := filepath.Join(t.TempDir(), "porno.mp4")
	if err := os.WriteFile(chemin, []byte("x"), 0o600); err != nil {
		t.Fatal(err)
	}
	reg := NouveauRegistre()
	srv := NouveauServeurMedia(reg)
	defer func() { _ = srv.Arreter() }()
	id := marquerInterditTest(t, reg, chemin)
	if _, err := srv.URLMedia(id); !errors.Is(err, ErrContenuInterdit) {
		t.Fatalf("média interdit servi : %v", err)
	}
	if srv.Adresse() != "" {
		t.Fatal("serveur démarré pour un média refusé")
	}
}

func marquerInterditTest(t *testing.T, reg *Registre, chemin string) string {
	t.Helper()
	id, err := reg.MarquerVu(chemin)
	if err != nil {
		t.Fatal(err)
	}
	return id
}

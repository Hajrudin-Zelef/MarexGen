package actualites

import (
	"context"
	"fmt"
	"os"
	"testing"
	"time"
)

// Essai réel des sources par défaut (lecture seule), lancé à la main :
// ESSAI_SOURCES=1 go test ./actualites/ -run TestEssaiSources -v
func TestEssaiSources(t *testing.T) {
	if os.Getenv("ESSAI_SOURCES") == "" {
		t.Skip("essai réel non demandé")
	}
	m := NouveauMoteur(t.TempDir()+"/actualites", func(string, ...any) {})
	m.Deverrouille = func() bool { return true }
	m.ReleverAsync(true)
	m.AttendreTravaux()
	etat := m.Etat()
	fmt.Printf("ARTICLES %d SOURCES %d\n", len(etat.Articles), len(etat.Sources))
	vues := map[string]bool{}
	for _, a := range etat.Articles {
		if vues[a.SourceID] {
			continue
		}
		vues[a.SourceID] = true
		ctx, annuler := context.WithTimeout(context.Background(), 20*time.Second)
		lecture := m.LireArticle(ctx, a.ID)
		annuler()
		fmt.Printf("SOURCE %s | %s | blocs %d\n", a.Source, lecture.Statut, len(lecture.Blocs))
	}
	for _, s := range etat.Sources {
		if !vues[s.ID] {
			fmt.Printf("SOURCE %s | aucun article relevé\n", s.Nom)
		}
	}
}

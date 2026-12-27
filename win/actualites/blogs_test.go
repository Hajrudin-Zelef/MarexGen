package actualites

import (
	"path/filepath"
	"testing"
	"time"
)

func TestCatalogueBlogs(t *testing.T) {
	vues := map[string]bool{}
	for _, s := range sourcesOrigine() {
		if vues[cleURL(s.URL)] || Libelles[s.Sujet] == "" {
			t.Fatalf("double ou sujet inconnu : %s", s.URL)
		}
		vues[cleURL(s.URL)] = true
	}
	allumes := 0
	for _, s := range sourcesOrigine() {
		if s.Blog && s.Actif {
			allumes++
		}
	}
	if allumes != 9 {
		t.Fatalf("%d blogs allumés, veux 9", allumes)
	}
	if limiteRetention(SujetBlogs, SousIA) != 60*24*time.Hour {
		t.Fatal("rétention des blogs")
	}
}

// Flux du catalogue déjà ajouté à la main : sujet et case gardés.
func TestCatalogueRespecteFluxManuel(t *testing.T) {
	blog := sourcesBlogs()[0]
	m := NouveauMoteur(filepath.Join(t.TempDir(), "actualites"), nil)
	m.charge = true
	m.etat.Sources = []Source{{ID: blog.ID, Nom: "Mon flux", URL: blog.URL,
		Sujet: SujetTech, Manuel: true, Actif: true}}
	m.fusionnerSourcesOrigine()
	n := 0
	for _, s := range m.etat.Sources {
		if s.ID == blog.ID {
			n++
			if s.Nom != "Mon flux" || s.Sujet != SujetTech || !s.Actif {
				t.Fatalf("flux manuel changé : %+v", s)
			}
		}
	}
	if n != 1 {
		t.Fatalf("%d fois, veux 1", n)
	}
}

func TestImporterOPML(t *testing.T) {
	m := NouveauMoteur(filepath.Join(t.TempDir(), "actualites"), nil)
	liste := `<?xml version='1.0' encoding='utf-8'?><opml version="2.0"><body>
<outline text="IA"><outline text="Un &amp; deux" xmlUrl="https://exemple.org/a.xml"/>
<outline text="Local" xmlUrl="http://127.0.0.1/a"/><outline text="Fichier" xmlUrl="file:///c"/></outline>
<outline text="Tout"><outline text="Un" xmlUrl="https://exemple.org/a.xml"/>
<outline text="Korben" xmlUrl="https://korben.info/feed"/></outline></body></opml>`
	ajoutes, presents, err := m.ImporterOPML(liste)
	if err != nil || ajoutes != 1 || presents != 1 {
		t.Fatalf("ajoutés %d, présents %d, %v", ajoutes, presents, err)
	}
	s := m.etat.Sources[len(m.etat.Sources)-1]
	if s.Nom != "Un & deux" || s.SousSujet != SousIA || s.Actif || !s.Blog || !s.Manuel {
		t.Fatalf("source : %+v", s)
	}
	if _, _, err := m.ImporterOPML("bonjour"); err == nil {
		t.Fatal("fichier quelconque accepté")
	}
}

// Même article dans un blog puis dans une source d'actualités.
func TestBlogPuisActualite(t *testing.T) {
	m := NouveauMoteur(filepath.Join(t.TempDir(), "actualites"), nil)
	maintenant := time.Now()
	brut := func(titre, lien string) []articleBrut {
		return []articleBrut{{titre: titre, lien: lien, date: maintenant}}
	}
	m.mu.Lock()
	m.charger()
	blog := Source{ID: "b", Nom: "Blog", Sujet: SujetBlogs, SousSujet: SujetTech}
	site := Source{ID: "s", Nom: "Site", Sujet: SujetTech}
	m.integrer(blog, brut("Un titre inventé assez long ici", "https://exemple.org/a"))
	m.integrer(site, brut("Un titre inventé assez long ici", "https://exemple.org/a"))
	m.integrer(site, brut("Autre titre inventé assez long aussi", "https://exemple.org/b"))
	m.integrer(blog, brut("Autre titre inventé assez long aussi", "https://exemple.org/c"))
	articles := m.etat.Articles
	m.mu.Unlock()
	if len(articles) != 3 {
		t.Fatalf("%d articles, veux 3", len(articles))
	}
	a := articles[0]
	if a.Sujet != SujetTech || a.SourceID != "s" || len(a.AussiSur) != 1 || a.AussiSur[0] != "Blog" {
		t.Fatalf("article partagé : %+v", a)
	}
}

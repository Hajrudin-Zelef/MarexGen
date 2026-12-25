package actualites

// Tests des 5 dernières corrections du lot 17 (sur la v2) : un par
// point 1 à 4, sans internet (faux serveurs locaux). Le point 5 est
// la limite du test de performance (limite_race_test.go /
// limite_norace_test.go).

import (
	"context"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

// serveurLent : chaque requête signale son entrée puis attend la
// libération ou l'annulation du client.
func serveurLent(t *testing.T, repondre func(w http.ResponseWriter, r *http.Request)) (*httptest.Server, chan struct{}, chan struct{}) {
	t.Helper()
	entree := make(chan struct{}, 64)
	liberer := make(chan struct{})
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		entree <- struct{}{}
		select {
		case <-liberer:
		case <-r.Context().Done():
			return
		}
		repondre(w, r)
	}))
	t.Cleanup(func() {
		close(liberer)
		serveur.Close()
	})
	return serveur, entree, liberer
}

func attendreEntree(t *testing.T, entree chan struct{}) {
	t.Helper()
	select {
	case <-entree:
	case <-time.After(5 * time.Second):
		t.Fatal("la requête n'est jamais arrivée au faux serveur")
	}
}

// Correction v3-1 : Fermer annule flux, images et logos, attend 2 s
// au plus, écrit l'état ; après Fermer plus aucun travail ni écriture ;
// une annulation ne compte ni échec de flux, ni ImageEchec, ni
// LogoEchec, ni OgEssayee.
func TestCorrectionV31FermerAnnuleTout(t *testing.T) {
	// Flux lent : quitter n'attend pas la fin du téléchargement.
	serveur, entree, _ := serveurLent(t, func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(fluxAvecArticles(serveurURL(r), [][3]string{
			{"Article du flux lent", "/a", "Thu, 25 Dec 2026 17:00:00 +0000"},
		})))
	})
	m := moteurTest(t, []Source{sourceTest("A", serveur.URL+"/feed", SujetTech, "")})
	if !m.ReleverAsync(true) {
		t.Fatal("relevé non lancé")
	}
	attendreEntree(t, entree)
	debut := time.Now()
	m.Fermer()
	if duree := time.Since(debut); duree > 2*time.Second {
		t.Fatalf("Fermer a pris %v, veux 2 s au plus", duree)
	}
	if len(m.etat.Articles) != 0 {
		t.Fatalf("articles intégrés malgré l'annulation : %d", len(m.etat.Articles))
	}
	if m.etat.Sources[0].Echecs != 0 || m.etat.Sources[0].EnPanne {
		t.Fatalf("annulation comptée comme échec de flux : %+v", m.etat.Sources[0])
	}
	if !m.etat.DernierReleve.IsZero() {
		t.Fatalf("DernierReleve avancé malgré l'annulation : %v", m.etat.DernierReleve)
	}
	// Après Fermer : plus aucun travail ni écriture.
	ecritures := m.ecrituresEtat
	if m.ReleverAsync(true) {
		t.Fatal("relevé lancé après Fermer")
	}
	m.DefinirSourceActif(m.etat.Sources[0].ID, false)
	m.MarquerVues()
	m.lancerPrefetch()
	m.AttendreTravaux()
	if m.ecrituresEtat != ecritures {
		t.Fatalf("écriture après Fermer : %d → %d", ecritures, m.ecrituresEtat)
	}
	if !m.etat.Sources[0].Actif {
		t.Fatal("réglage appliqué après Fermer")
	}

	// Image lente (chemin ActualitesImage) : ni ImageEchec ni OgEssayee.
	serveurImg, entreeImg, _ := serveurLent(t, func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte{0xFF, 0xD8, 0xFF, 0xE0})
	})
	m2 := moteurTest(t, []Source{sourceTest("A", "https://a.fr/feed", SujetTech, "")})
	m2.etat.Articles = []Article{{
		ID: "a-img", Titre: "Avec image lente", URL: serveurImg.URL + "/article",
		SourceID: m2.etat.Sources[0].ID, Source: "A", Sujet: SujetTech,
		Date:             instantTest.Add(-time.Hour),
		ImagesCandidates: []string{serveurImg.URL + "/image.jpg"},
	}}
	fini := make(chan struct{})
	go func() {
		defer close(fini)
		if nom, _ := m2.ImageArticle(context.Background(), "a-img"); nom != "" {
			t.Errorf("image rendue malgré l'annulation : %s", nom)
		}
	}()
	attendreEntree(t, entreeImg)
	debut = time.Now()
	m2.Fermer()
	if duree := time.Since(debut); duree > 2*time.Second {
		t.Fatalf("Fermer (image) a pris %v", duree)
	}
	<-fini
	if !m2.etat.Articles[0].ImageEchec.IsZero() {
		t.Fatal("annulation comptée comme ImageEchec")
	}
	if m2.etat.Articles[0].OgEssayee {
		t.Fatal("annulation comptée comme OgEssayee")
	}

	// Logo lent : pas de LogoEchec.
	serveurLogo, entreeLogo, _ := serveurLent(t, func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte("<html></html>"))
	})
	m3 := moteurTest(t, []Source{sourceTest("A", serveurLogo.URL+"/feed", SujetTech, "")})
	finiLogo := make(chan struct{})
	go func() {
		defer close(finiLogo)
		m3.logoSource(context.Background(), m3.etat.Sources[0])
	}()
	attendreEntree(t, entreeLogo)
	m3.Fermer()
	<-finiLogo
	if !m3.etat.Sources[0].LogoEchec.IsZero() {
		t.Fatal("annulation comptée comme LogoEchec")
	}
}

func serveurURL(r *http.Request) string {
	return "http://" + r.Host
}

// Correction v3-2 : source décochée pendant un relevé ignorée ; relevé
// demandé pendant un autre part juste après ; un 304 ne remet pas un
// ETag / Last-Modified effacé entre-temps.
func TestCorrectionV32DecochePendantReleve(t *testing.T) {
	// Décochée pendant le relevé : ses articles ne reviennent pas.
	var base string
	serveur, entree, liberer := serveurLent(t, func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("ETag", "v1")
		_, _ = w.Write([]byte(fluxAvecArticles(base, [][3]string{
			{"Article de la source décochée", "/a", "Thu, 25 Dec 2026 17:00:00 +0000"},
		})))
	})
	base = serveur.URL
	m := moteurTest(t, []Source{sourceTest("A", base+"/feed", SujetTech, "")})
	m.ReleverAsync(true)
	attendreEntree(t, entree)
	m.DefinirSourceActif(m.etat.Sources[0].ID, false)
	liberer <- struct{}{}
	m.AttendreTravaux()
	if len(m.etat.Articles) != 0 {
		t.Fatalf("articles d'une source décochée revenus : %d", len(m.etat.Articles))
	}
	if m.etat.Sources[0].ETag != "" || m.etat.Sources[0].Echecs != 0 {
		t.Fatalf("résultat d'une source décochée appliqué : %+v", m.etat.Sources[0])
	}
	m.Fermer()

	// Relevé demandé pendant un autre : il part juste après.
	var appels atomic.Int32
	entree2 := make(chan struct{}, 64)
	liberer2 := make(chan struct{})
	var base2 string
	serveur2 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/feed" {
			http.NotFound(w, r) // logo etc.
			return
		}
		if appels.Add(1) == 1 {
			entree2 <- struct{}{}
			select {
			case <-liberer2:
			case <-r.Context().Done():
				return
			}
		}
		_, _ = w.Write([]byte(fluxAvecArticles(base2, [][3]string{
			{"Article relevé deux fois", "/a", "Thu, 25 Dec 2026 17:00:00 +0000"},
		})))
	}))
	defer serveur2.Close()
	base2 = serveur2.URL
	m2 := moteurTest(t, []Source{sourceTest("A", base2+"/feed", SujetTech, "")})
	m2.ReleverAsync(true)
	attendreEntree(t, entree2)
	if !m2.ReleverAsync(true) {
		t.Fatal("relevé demandé pendant un autre refusé")
	}
	close(liberer2)
	m2.AttendreTravaux()
	if appels.Load() != 2 {
		t.Fatalf("flux relevé %d fois, veux 2 (le second demandé n'est pas perdu)", appels.Load())
	}
	m2.Fermer()

	// 304 : un ETag effacé entre-temps n'est pas remis.
	serveur3, entree3, liberer3 := serveurLent(t, func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("ETag", "v1")
		w.Header().Set("Last-Modified", "Thu, 25 Dec 2026 17:00:00 GMT")
		w.WriteHeader(http.StatusNotModified)
	})
	m3 := moteurTest(t, []Source{sourceTest("A", serveur3.URL+"/feed", SujetTech, "")})
	m3.etat.Sources[0].ETag = "v1"
	m3.etat.Sources[0].Modifie = "Thu, 25 Dec 2026 17:00:00 GMT"
	m3.ReleverAsync(true)
	attendreEntree(t, entree3)
	// Effacés pendant le relevé (décoche/re-coche, « aussi sur »…).
	m3.mu.Lock()
	m3.etat.Sources[0].ETag = ""
	m3.etat.Sources[0].Modifie = ""
	m3.mu.Unlock()
	liberer3 <- struct{}{}
	// Attendre la fin du relevé (le préchargement du logo, lui, bute
	// sur le serveur lent : Fermer l'annule).
	for i := 0; i < 500; i++ {
		m3.mu.Lock()
		fini := !m3.enCours && !m3.etat.DernierReleve.IsZero()
		m3.mu.Unlock()
		if fini {
			break
		}
		time.Sleep(10 * time.Millisecond)
	}
	m3.Fermer()
	if m3.etat.Sources[0].ETag != "" || m3.etat.Sources[0].Modifie != "" {
		t.Fatalf("304 a remis un ETag/Last-Modified effacé : %+v", m3.etat.Sources[0])
	}
	m3.Fermer()
}

// Correction v3-3 : DatesSansDate n'est nettoyé que pour une source
// relue en 200 — un 304 garde les dates de première vue.
func TestCorrectionV33DatesSansDate304(t *testing.T) {
	var base string
	var vide atomic.Bool
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("If-None-Match") == "v1" && !vide.Load() {
			w.WriteHeader(http.StatusNotModified)
			return
		}
		w.Header().Set("ETag", "v1")
		if vide.Load() {
			_, _ = w.Write([]byte(`<?xml version="1.0"?><rss version="2.0"><channel><title>F</title></channel></rss>`))
			return
		}
		// Article sans date.
		_, _ = w.Write([]byte(`<?xml version="1.0"?><rss version="2.0"><channel><title>F</title>` +
			`<item><title>Article sans date du flux</title><link>` + base + `/sans-date</link></item>` +
			`</channel></rss>`))
	}))
	defer serveur.Close()
	base = serveur.URL
	m := moteurTest(t, []Source{sourceTest("A", base+"/feed", SujetTech, "")})
	m.relever(true)
	if len(m.etat.DatesSansDate) != 1 {
		t.Fatalf("dates de première vue = %d après le 200, veux 1", len(m.etat.DatesSansDate))
	}
	m.maintenant = func() time.Time { return instantTest.Add(30 * time.Minute) }
	m.relever(true) // 304
	if len(m.etat.DatesSansDate) != 1 {
		t.Fatalf("dates de première vue = %d après le 304, veux 1 (pas nettoyées)", len(m.etat.DatesSansDate))
	}
	// Flux relu en 200 sans l'article : là, la date est oubliée.
	// L'horloge avance pour que DernierVu soit avant le relevé.
	vide.Store(true)
	m.maintenant = func() time.Time { return instantTest.Add(time.Hour) }
	m.mu.Lock()
	m.etat.Sources[0].ETag = ""
	m.mu.Unlock()
	m.relever(true)
	if len(m.etat.DatesSansDate) != 0 {
		t.Fatalf("dates de première vue = %d après un 200 sans l'article, veux 0", len(m.etat.DatesSansDate))
	}
	m.Fermer()
}

// Correction v3-4 : DefinirSourceActif construit une nouvelle tranche
// AussiSur — l'état déjà envoyé à l'écran n'est pas modifié.
func TestCorrectionV34AussiSurNouvelleTranche(t *testing.T) {
	m := moteurTest(t, []Source{
		sourceTest("A", "https://a.fr/feed", SujetTech, ""),
		sourceTest("B", "https://b.fr/feed", SujetTech, ""),
	})
	m.etat.Articles = []Article{{
		ID: "a-1", Titre: "Article partagé", URL: "https://a.fr/1",
		SourceID: m.etat.Sources[0].ID, Source: "A", Sujet: SujetTech,
		Date:     instantTest.Add(-time.Hour),
		AussiSur: []string{"B", "C"},
	}}
	ecran := m.Etat() // photographie déjà envoyée à l'écran
	m.DefinirSourceActif(m.etat.Sources[1].ID, false)
	if len(ecran.Articles) != 1 || len(ecran.Articles[0].AussiSur) != 2 ||
		ecran.Articles[0].AussiSur[0] != "B" || ecran.Articles[0].AussiSur[1] != "C" {
		t.Fatalf("état de l'écran modifié en place : %+v", ecran.Articles)
	}
	if len(m.etat.Articles[0].AussiSur) != 1 || m.etat.Articles[0].AussiSur[0] != "C" {
		t.Fatalf("AussiSur du moteur = %v, veux [C]", m.etat.Articles[0].AussiSur)
	}
	m.Fermer()
}

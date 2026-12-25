package actualites

import (
	"context"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

var instantTest = time.Date(2026, 12, 25, 18, 0, 0, 0, time.UTC)

// moteurTest : moteur sur dossier temporaire, client autorisant le faux
// serveur local (127.0.0.1 seulement), horloge figée.
func moteurTest(t *testing.T, sources []Source) *Moteur {
	t.Helper()
	m := NouveauMoteur(filepath.Join(t.TempDir(), "actualites"), nil)
	m.client = clientTest()
	m.maintenant = func() time.Time { return instantTest }
	m.charge = true
	m.etat = fichierEtat{
		Actif: true, Sources: sources,
		Ouverts: map[string]bool{}, Masques: map[string]bool{},
	}
	return m
}

func sourceTest(nom, adresse, sujet, sous string) Source {
	return Source{
		ID: idSource(adresse), Nom: nom, URL: adresse,
		Sujet: sujet, SousSujet: sous, Actif: true,
	}
}

func fluxAvecArticles(base string, articles [][3]string) string {
	var b strings.Builder
	b.WriteString(`<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Flux</title>`)
	for _, a := range articles {
		fmt.Fprintf(&b, "<item><title>%s</title><link>%s%s</link><pubDate>%s</pubDate></item>", a[0], base, a[1], a[2])
	}
	b.WriteString(`</channel></rss>`)
	return b.String()
}

func TestReleveDedupAussiSurEtInterdit(t *testing.T) {
	var base string
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/a":
			_, _ = w.Write([]byte(fluxAvecArticles(base, [][3]string{
				{"Les processeurs quantiques arrivent en force", "/article1?utm_source=rss", "Thu, 25 Dec 2026 17:00:00 +0000"},
				{"Vidéo porno gratuite", "/interdit", "Thu, 25 Dec 2026 16:00:00 +0000"},
				{"Deuxième nouvelle du jour", "/article2", "Thu, 25 Dec 2026 15:00:00 +0000"},
			})))
		case "/b":
			_, _ = w.Write([]byte(fluxAvecArticles(base, [][3]string{
				{"LES PROCESSEURS QUANTIQUES ARRIVENT EN FORCE !", "/autre", "Thu, 25 Dec 2026 17:05:00 +0000"},
				{"Deuxième nouvelle du jour", "/article2?utm_medium=rss", "Thu, 25 Dec 2026 14:00:00 +0000"},
			})))
		}
	}))
	defer serveur.Close()
	base = serveur.URL
	m := moteurTest(t, []Source{
		sourceTest("Source A", base+"/a", SujetTech, ""),
		sourceTest("Source B", base+"/b", SujetTech, ""),
	})
	m.relever(true)
	etat := m.Etat()
	if len(etat.Articles) != 2 {
		t.Fatalf("%d articles, veux 2 (doublons fusionnés, interdit retiré) : %+v", len(etat.Articles), etat.Articles)
	}
	var principal *Article
	for i := range etat.Articles {
		if strings.Contains(strings.ToLower(etat.Articles[i].Titre), "processeurs") {
			principal = &etat.Articles[i]
		}
	}
	if principal == nil || len(principal.AussiSur) != 1 ||
		(principal.AussiSur[0] != "Source A" && principal.AussiSur[0] != "Source B") ||
		principal.AussiSur[0] == principal.Source {
		t.Fatalf("aussi sur = %+v", principal)
	}
	if etat.Nouveautes != 0 {
		t.Fatalf("premier relevé : pastille %d, veux 0", etat.Nouveautes)
	}
	// Deuxième relevé avec un nouvel article : pastille à 1, puis remise
	// à zéro à l'ouverture.
	m.etat.Sources = m.etat.Sources[:1]
	serveur2 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(fluxAvecArticles(base, [][3]string{
			{"Nouvelle fraîche du soir", "/article3", "Thu, 25 Dec 2026 17:30:00 +0000"},
		})))
	}))
	defer serveur2.Close()
	m.etat.Sources[0].URL = serveur2.URL + "/a"
	m.relever(true)
	if m.Etat().Nouveautes != 1 {
		t.Fatalf("pastille = %d, veux 1", m.Etat().Nouveautes)
	}
	m.MarquerVues()
	if m.Etat().Nouveautes != 0 {
		t.Fatal("pastille non remise à zéro")
	}
}

func TestFluxEnPanneLentTropGrosEtBackoff(t *testing.T) {
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/panne":
			http.Error(w, "boom", http.StatusInternalServerError)
		case "/gros":
			_, _ = w.Write(make([]byte, tailleFluxMax+1))
		case "/ok":
			_, _ = w.Write([]byte(fluxAvecArticles("https://exemple.fr", [][3]string{
				{"Article sain", "/sain", "Thu, 25 Dec 2026 17:00:00 +0000"},
			})))
		}
	}))
	defer serveur.Close()
	m := moteurTest(t, []Source{
		sourceTest("Panne", serveur.URL+"/panne", SujetTech, ""),
		sourceTest("Gros", serveur.URL+"/gros", SujetTech, ""),
		sourceTest("Sain", serveur.URL+"/ok", SujetTech, ""),
	})
	m.relever(true)
	etat := m.Etat()
	if len(etat.Articles) != 1 {
		t.Fatalf("un flux en panne bloque les autres : %d articles", len(etat.Articles))
	}
	for _, s := range etat.Sources {
		if s.Nom == "Sain" {
			if s.EnPanne {
				t.Fatal("source saine marquée en panne")
			}
			continue
		}
		if !s.EnPanne || s.Echecs != 1 {
			t.Fatalf("%s : enPanne=%v echecs=%d", s.Nom, s.EnPanne, s.Echecs)
		}
		if !s.ProchainEssai.Equal(instantTest.Add(10 * time.Minute)) {
			t.Fatalf("%s : prochain essai %v, veux +10 min", s.Nom, s.ProchainEssai)
		}
	}
	// Relevé automatique immédiat : les flux en panne sont espacés.
	m.relever(false)
	for _, s := range m.Etat().Sources {
		if s.Nom != "Sain" && s.Echecs != 1 {
			t.Fatalf("%s réessayé trop tôt (echecs=%d)", s.Nom, s.Echecs)
		}
	}
}

func TestETagNonModifie(t *testing.T) {
	var appels atomic.Int32
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		appels.Add(1)
		if r.Header.Get("If-None-Match") == `"abc"` {
			w.WriteHeader(http.StatusNotModified)
			return
		}
		w.Header().Set("ETag", `"abc"`)
		_, _ = w.Write([]byte(fluxAvecArticles("https://exemple.fr", [][3]string{
			{"Article ETag", "/etag", "Thu, 25 Dec 2026 17:00:00 +0000"},
		})))
	}))
	defer serveur.Close()
	m := moteurTest(t, []Source{sourceTest("ETag", serveur.URL+"/feed", SujetTech, "")})
	m.relever(true)
	m.relever(true)
	if appels.Load() != 2 || len(m.Etat().Articles) != 1 {
		t.Fatalf("appels=%d articles=%d", appels.Load(), len(m.Etat().Articles))
	}
	if m.Etat().Sources[0].EnPanne {
		t.Fatal("304 traité comme une panne")
	}
}

func TestRetentionEtPlafondParFlux(t *testing.T) {
	m := moteurTest(t, []Source{sourceTest("A", "https://exemple.fr/feed", SujetTech, "")})
	ajouter := func(id, sujet, sous string, age time.Duration) {
		m.etat.Articles = append(m.etat.Articles, Article{
			ID: id, Titre: id, URL: "https://exemple.fr/" + id,
			SourceID: m.etat.Sources[0].ID, Sujet: sujet, SousSujet: sous,
			Date: instantTest.Add(-age),
		})
	}
	ajouter("recent", SujetTech, "", 24*time.Hour)
	ajouter("vieux-tech", SujetTech, "", 8*24*time.Hour)
	ajouter("vieux-secu", SujetTech, SousSecurite, 20*24*time.Hour)
	ajouter("tres-vieux-secu", SujetTech, SousSecurite, 31*24*time.Hour)
	ajouter("vieux-copieurs", SujetCopieurs, "", 20*24*time.Hour)
	ajouter("vieux-ia", SujetTech, SousIA, 20*24*time.Hour)
	m.purger()
	restants := map[string]bool{}
	for _, a := range m.etat.Articles {
		restants[a.ID] = true
	}
	for _, attendu := range []string{"recent", "vieux-secu", "vieux-copieurs", "vieux-ia"} {
		if !restants[attendu] {
			t.Errorf("%s purgé à tort", attendu)
		}
	}
	for _, parti := range []string{"vieux-tech", "tres-vieux-secu"} {
		if restants[parti] {
			t.Errorf("%s aurait dû être purgé", parti)
		}
	}
}

func TestHorsLigneEtCoffreVerrouille(t *testing.T) {
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(fluxAvecArticles("https://exemple.fr", [][3]string{
			{"Article en cache", "/cache", "Thu, 25 Dec 2026 17:00:00 +0000"},
		})))
	}))
	m := moteurTest(t, []Source{sourceTest("A", serveur.URL+"/feed", SujetTech, "")})
	m.relever(true)
	serveur.Close() // hors ligne

	// Nouveau moteur, même dossier : l'écran affiche le cache.
	m2 := NouveauMoteur(m.dossier, nil)
	m2.maintenant = func() time.Time { return instantTest }
	etat := m2.Etat()
	if len(etat.Articles) != 1 || etat.Articles[0].Titre != "Article en cache" {
		t.Fatalf("hors ligne : %+v", etat.Articles)
	}
	if etat.DernierReleve.IsZero() {
		t.Fatal("dernier relevé perdu")
	}
	// Coffre verrouillé : ni affichage, ni relevé.
	m2.Deverrouille = func() bool { return false }
	if etat := m2.Etat(); !etat.Verrouille || len(etat.Articles) != 0 {
		t.Fatalf("verrouillé affiche : %+v", etat)
	}
	if m2.ReleverAsync(true) {
		t.Fatal("relevé lancé coffre verrouillé")
	}
	// Interrupteur éteint : pas de relevé.
	m2.Deverrouille = func() bool { return true }
	m2.etat.Actif = false
	if m2.ReleverAsync(true) || m2.Actualiser() {
		t.Fatal("relevé lancé interrupteur éteint")
	}
}

func TestAjouterSourceTesteeAvantGarde(t *testing.T) {
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/bon" {
			_, _ = w.Write([]byte(`<?xml version="1.0"?><rss version="2.0"><channel><title>Mon Flux Perso</title>` +
				`<item><title>Article perso</title><link>https://exemple.fr/p1</link></item></channel></rss>`))
			return
		}
		http.Error(w, "non", http.StatusNotFound)
	}))
	defer serveur.Close()
	m := moteurTest(t, []Source{sourceTest("A", "https://exemple.fr/feed", SujetTech, "")})
	defer m.AttendreTravaux() // correction 14 : plus d'écriture après le test
	if err := m.AjouterSource(context.Background(), serveur.URL+"/mauvais", SujetTech); err == nil {
		t.Fatal("flux en panne gardé")
	}
	if len(m.Etat().Sources) != 1 {
		t.Fatal("flux refusé quand même ajouté")
	}
	if err := m.AjouterSource(context.Background(), serveur.URL+"/bon", SousIA); err != nil {
		t.Fatal(err)
	}
	sources := m.Etat().Sources
	if len(sources) != 2 || !sources[1].Manuel || sources[1].Nom != "Mon Flux Perso" ||
		sources[1].Sujet != SujetTech || sources[1].SousSujet != SousIA {
		t.Fatalf("source ajoutée : %+v", sources)
	}
	if err := m.AjouterSource(context.Background(), serveur.URL+"/bon", SujetTech); err == nil {
		t.Fatal("doublon accepté")
	}
	// Retrait : manuel oui, origine non.
	if err := m.RetirerSource(sources[0].ID); err == nil {
		t.Fatal("source d'origine retirée")
	}
	if err := m.RetirerSource(sources[1].ID); err != nil {
		t.Fatal(err)
	}
}

var jpegTest = append([]byte{0xFF, 0xD8, 0xFF, 0xE0}, make([]byte, 100)...)
var pngTest = append([]byte{0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A}, make([]byte, 100)...)
var icoTest = append([]byte{0x00, 0x00, 0x01, 0x00}, make([]byte, 100)...)

func TestImageArticleFausseTropLourdeEtOg(t *testing.T) {
	var pagesOg atomic.Int32
	var base string
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/fausse.jpg":
			_, _ = w.Write([]byte("<html>pas une image</html>"))
		case "/lourde.jpg":
			_, _ = w.Write(append(append([]byte{}, jpegTest...), make([]byte, tailleImageMax)...))
		case "/bonne.jpg":
			_, _ = w.Write(jpegTest)
		case "/article-og":
			pagesOg.Add(1)
			_, _ = w.Write([]byte(`<html><head><meta property="og:image" content="` + base + `/bonne.jpg"></head></html>`))
		case "/article-sans-og":
			pagesOg.Add(1)
			_, _ = w.Write([]byte(`<html><head><title>Rien</title></head></html>`))
		}
	}))
	defer serveur.Close()
	base = serveur.URL
	m := moteurTest(t, []Source{sourceTest("A", base+"/feed", SujetTech, "")})
	m.etat.Articles = []Article{
		{ID: "fausse", Titre: "Fausse", URL: base + "/x1", SourceID: m.etat.Sources[0].ID,
			ImagesCandidates: []string{base + "/fausse.jpg", base + "/lourde.jpg"}},
		{ID: "og", Titre: "OG", URL: base + "/article-og", SourceID: m.etat.Sources[0].ID},
		{ID: "sans", Titre: "Sans", URL: base + "/article-sans-og", SourceID: m.etat.Sources[0].ID},
	}
	// Image fausse puis trop lourde : og essayé ensuite (page /x1 en 404
	// de fait : le handler ne répond rien, corps vide) → pas d'image.
	if nom, _ := m.ImageArticle(context.Background(), "fausse"); nom != "" {
		t.Fatalf("image fausse/lourde acceptée : %s", nom)
	}
	nom, typeImage := m.ImageArticle(context.Background(), "og")
	if nom == "" || typeImage != "image/jpeg" {
		t.Fatalf("og:image : %q %q", nom, typeImage)
	}
	if _, err := os.Stat(filepath.Join(m.dossier, "images", nom)); err != nil {
		t.Fatal("image og absente du cache")
	}
	// Une seule tentative og par article.
	m.ImageArticle(context.Background(), "sans")
	m.ImageArticle(context.Background(), "sans")
	if pagesOg.Load() != 2 {
		t.Fatalf("pages og lues : %d, veux 2 (une par article)", pagesOg.Load())
	}
}

func TestLogoTrouveEtAbsent(t *testing.T) {
	var accueils atomic.Int32
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/":
			accueils.Add(1)
			_, _ = w.Write([]byte(`<html><head>
				<link rel="icon" sizes="32x32" href="/petit.png">
				<link rel="apple-touch-icon" sizes="180x180" href="/apple.png">
				<link rel="icon" sizes="192x192" href="/grand.png">
				</head></html>`))
		case "/apple.png":
			_, _ = w.Write(pngTest)
		case "/favicon.ico":
			_, _ = w.Write(icoTest)
		default:
			http.NotFound(w, r)
		}
	}))
	defer serveur.Close()
	m := moteurTest(t, []Source{sourceTest("Site", serveur.URL+"/feed.xml", SujetTech, "")})
	m.logoSource(context.Background(), m.etat.Sources[0])
	source := m.Etat().Sources[0]
	if source.LogoFichier == "" || source.LogoType != "image/png" {
		t.Fatalf("logo apple-touch-icon non pris : %+v", source)
	}
	if !strings.HasSuffix(source.LogoFichier, ".png") {
		t.Fatalf("logo : %s", source.LogoFichier)
	}
	// Gardé 30 jours : pas de nouvel essai.
	m.logoSource(context.Background(), m.etat.Sources[0])
	if accueils.Load() != 1 {
		t.Fatal("logo retéléchargé avant 30 jours")
	}

	// Logo absent : pas d'icône déclarée, favicon en 404 → échec daté,
	// une tentative par jour.
	sansLogo := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/" {
			accueils.Add(1)
			_, _ = w.Write([]byte(`<html><head><title>Sans logo</title></head></html>`))
			return
		}
		http.NotFound(w, r)
	}))
	defer sansLogo.Close()
	m2 := moteurTest(t, []Source{sourceTest("Sans", sansLogo.URL+"/feed", SujetTech, "")})
	m2.logoSource(context.Background(), m2.etat.Sources[0])
	source = m2.Etat().Sources[0]
	if source.LogoFichier != "" || source.LogoEchec.IsZero() {
		t.Fatalf("logo absent : %+v", source)
	}
	avant := accueils.Load()
	m2.logoSource(context.Background(), m2.etat.Sources[0])
	if accueils.Load() != avant {
		t.Fatal("nouvelle tentative le même jour")
	}
	// favicon.ico seul (pas d'icône déclarée) : accepté, magic ICO.
	avecFavicon := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/favicon.ico" {
			_, _ = w.Write(icoTest)
			return
		}
		_, _ = w.Write([]byte(`<html><head><title>F</title></head></html>`))
	}))
	defer avecFavicon.Close()
	m3 := moteurTest(t, []Source{sourceTest("Favicon", avecFavicon.URL+"/feed", SujetTech, "")})
	m3.logoSource(context.Background(), m3.etat.Sources[0])
	if s := m3.Etat().Sources[0]; s.LogoType != "image/x-icon" {
		t.Fatalf("favicon.ico : %+v", s)
	}
}

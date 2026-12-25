package actualites

// Tests des 17 corrections du lot 17 (relecture) : un par point côté
// Go (1-7, 11, 12, 14-17) ; 8-10 et 13 sont côté écran
// (actualites.test.tsx). Aucun internet : faux serveurs locaux.

import (
	"context"
	"fmt"
	"net"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

// Correction 1 : un article plus vieux que la rétention n'est jamais
// compté nouveau — la pastille ne gonfle pas à chaque relevé.
func TestCorrection1PastilleNeGonflePas(t *testing.T) {
	var base string
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(fluxAvecArticles(base, [][3]string{
			{"Article récent du jour", "/recent", "Thu, 25 Dec 2026 17:00:00 +0000"},
			{"Article vieux de vingt jours", "/vieux", "Sat, 05 Dec 2026 17:00:00 +0000"},
		})))
	}))
	defer serveur.Close()
	base = serveur.URL
	m := moteurTest(t, []Source{sourceTest("A", base+"/feed", SujetTech, "")})
	// Un article déjà là : ce n'est pas le premier relevé.
	m.etat.Articles = []Article{{
		ID: "a-x", Titre: "Déjà là", URL: "https://exemple.fr/x",
		SourceID: m.etat.Sources[0].ID, Source: "A", Sujet: SujetTech,
		Date: instantTest.Add(-time.Hour),
	}}
	for i := 0; i < 3; i++ {
		m.relever(true)
	}
	etat := m.Etat()
	if etat.Nouveautes != 1 {
		t.Fatalf("nouveautés = %d après 3 relevés identiques, veux 1", etat.Nouveautes)
	}
	for _, a := range etat.Articles {
		if strings.Contains(a.Titre, "vieux") {
			t.Fatalf("article hors rétention affiché : %+v", a)
		}
	}
}

// Correction 2 : même source = doublon par adresse seulement ;
// sources différentes = 90 % du titre le plus long + mêmes nombres.
func TestCorrection2DoublonsTitre(t *testing.T) {
	m := moteurTest(t, []Source{
		sourceTest("CERT", "https://a.fr/feed", SujetTech, SousSecurite),
		sourceTest("Autre", "https://b.fr/feed", SujetTech, SousSecurite),
	})
	cert, autre := m.etat.Sources[0], m.etat.Sources[1]
	date := instantTest.Add(-time.Hour)
	brut := func(titre, lien string) articleBrut {
		return articleBrut{titre: titre, lien: lien, date: date}
	}
	// Les deux alertes Red Hat / SUSE ne fusionnent pas.
	m.integrer(cert, []articleBrut{
		brut("Multiples vulnérabilités dans le noyau Linux de Red Hat (24 décembre 2026)", "https://a.fr/1"),
		brut("Multiples vulnérabilités dans le noyau Linux de SUSE (24 décembre 2026)", "https://a.fr/2"),
	})
	if len(m.etat.Articles) != 2 {
		t.Fatalf("alertes fusionnées à tort : %d articles", len(m.etat.Articles))
	}
	// Même source, titre identique, adresse différente : pas un doublon.
	m.integrer(cert, []articleBrut{
		brut("Multiples vulnérabilités dans le noyau Linux de Red Hat (24 décembre 2026)", "https://a.fr/3"),
	})
	if len(m.etat.Articles) != 3 {
		t.Fatalf("même source fusionnée par titre : %d articles", len(m.etat.Articles))
	}
	// Autre source, titre identique : doublon, « aussi sur ».
	m.integrer(autre, []articleBrut{
		brut("Multiples vulnérabilités dans le noyau Linux de Red Hat (24 décembre 2026)", "https://b.fr/1"),
	})
	if len(m.etat.Articles) != 3 {
		t.Fatalf("doublon inter-sources non fusionné : %d articles", len(m.etat.Articles))
	}
	// Autre source, 90 % mais nombres différents : pas un doublon.
	m.integrer(autre, []articleBrut{
		brut("Multiples vulnérabilités dans le noyau Linux de Red Hat (25 décembre 2026)", "https://b.fr/2"),
	})
	if len(m.etat.Articles) != 4 {
		t.Fatalf("nombres différents fusionnés : %d articles", len(m.etat.Articles))
	}
}

// Correction 3 : integrer() sur 52 x 40 = 2 080 articles en moins de
// 0,5 s (mots de chaque titre calculés une seule fois).
func TestCorrection3IntegrerRapide(t *testing.T) {
	m := moteurTest(t, nil)
	debut := time.Now()
	for s := 0; s < 52; s++ {
		source := sourceTest(fmt.Sprintf("S%d", s),
			fmt.Sprintf("https://s%d.fr/feed", s), SujetTech, "")
		m.etat.Sources = append(m.etat.Sources, source)
		var bruts []articleBrut
		for i := 0; i < 40; i++ {
			bruts = append(bruts, articleBrut{
				titre: fmt.Sprintf("Nouvelle numero %d du flux %d avec des mots varies %d", i, s, i*7+s),
				lien:  fmt.Sprintf("https://s%d.fr/a%d", s, i),
				date:  instantTest.Add(-time.Duration(i) * time.Minute),
			})
		}
		m.integrer(source, bruts)
	}
	duree := time.Since(debut)
	if len(m.etat.Articles) != 2080 {
		t.Fatalf("%d articles, veux 2080", len(m.etat.Articles))
	}
	// Correction v3-5 : 5 s sous -race, 0,5 s sinon.
	if duree > limiteIntegrer {
		t.Fatalf("integrer 2080 articles : %v, veux < %v", duree, limiteIntegrer)
	}
	t.Logf("integrer 2080 articles : %v", duree)
}

// Correction 4 : tous les flux en échec = DernierReleve inchangé,
// aucun échec compté, réessai 2 min plus tard.
func TestCorrection4TousFluxEnEchec(t *testing.T) {
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.Error(w, "non", http.StatusInternalServerError)
	}))
	defer serveur.Close()
	m := moteurTest(t, []Source{
		sourceTest("A", serveur.URL+"/a", SujetTech, ""),
		sourceTest("B", serveur.URL+"/b", SujetTech, ""),
	})
	avant := instantTest.Add(-time.Hour)
	m.etat.DernierReleve = avant
	m.relever(true)
	if !m.etat.DernierReleve.Equal(avant) {
		t.Fatalf("DernierReleve avancé hors ligne : %v", m.etat.DernierReleve)
	}
	for _, s := range m.etat.Sources {
		if s.Echecs != 0 || s.EnPanne || !s.ProchainEssai.IsZero() {
			t.Fatalf("échec compté hors ligne : %+v", s)
		}
	}
	if !m.reessaiHorsLigne.Equal(instantTest.Add(2 * time.Minute)) {
		t.Fatalf("réessai hors ligne : %v", m.reessaiHorsLigne)
	}
}

// Correction 5 : enCours s'arrête dès la fin des flux, le
// préchargement continue à part, un seul à la fois.
func TestCorrection5EnCoursEtPrefetchSepare(t *testing.T) {
	var base string
	imageLente := make(chan struct{})
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/feed":
			_, _ = w.Write([]byte(`<?xml version="1.0"?><rss version="2.0" ` +
				`xmlns:media="http://search.yahoo.com/mrss/"><channel><title>F</title>` +
				`<item><title>Article avec image lente</title><link>` + base + `/a1</link>` +
				`<pubDate>Thu, 25 Dec 2026 17:00:00 +0000</pubDate>` +
				`<media:content url="` + base + `/img.jpg" medium="image"/></item>` +
				`</channel></rss>`))
		case "/img.jpg":
			<-imageLente // image bloquée : le préchargement dure
			_, _ = w.Write(jpegTest)
		default:
			_, _ = w.Write([]byte(`<html><head><title>S</title></head></html>`))
		}
	}))
	defer serveur.Close()
	base = serveur.URL
	m := moteurTest(t, []Source{sourceTest("A", base+"/feed", SujetTech, "")})
	if !m.ReleverAsync(true) {
		t.Fatal("relevé refusé")
	}
	// enCours retombe pendant que l'image est encore bloquée.
	limite := time.Now().Add(5 * time.Second)
	for m.Etat().EnCours {
		if time.Now().After(limite) {
			t.Fatal("enCours dure jusqu'à la fin des images")
		}
		time.Sleep(5 * time.Millisecond)
	}
	if len(m.Etat().Articles) != 1 {
		t.Fatal("article absent après le relevé")
	}
	// Un second préchargement demandé ne part pas en parallèle.
	m.lancerPrefetch()
	m.mu.Lock()
	enAttente := m.prefetchEnAttente
	m.mu.Unlock()
	if !enAttente {
		t.Fatal("second préchargement non mis en attente")
	}
	close(imageLente)
	m.AttendreTravaux()
}

// Correction 6 : écritures images/logos groupées (une toutes les 5 s
// au plus), une à la fermeture ; réglages immédiats.
func TestCorrection6EcrituresGroupees(t *testing.T) {
	m := moteurTest(t, []Source{sourceTest("A", "https://a.fr/feed", SujetTech, "")})
	m.delaiSauve = 60 * time.Millisecond
	m.mu.Lock()
	m.sauver()
	base := m.ecrituresEtat
	for i := 0; i < 5; i++ {
		m.sauverDifferee()
	}
	avant := m.ecrituresEtat
	m.mu.Unlock()
	if avant != base {
		t.Fatal("écriture différée immédiate")
	}
	time.Sleep(200 * time.Millisecond)
	m.mu.Lock()
	apres := m.ecrituresEtat
	m.mu.Unlock()
	if apres != base+1 {
		t.Fatalf("5 demandes différées = %d écritures, veux 1", apres-base)
	}
	// Réglage : écrit tout de suite.
	m.DefinirActif(false)
	m.mu.Lock()
	if m.ecrituresEtat != apres+1 {
		m.mu.Unlock()
		t.Fatal("réglage non écrit immédiatement")
	}
	m.mu.Unlock()
	// Fermeture : l'écriture différée restante part.
	m.mu.Lock()
	m.sauverDifferee()
	m.mu.Unlock()
	m.Fermer()
	m.mu.Lock()
	final := m.ecrituresEtat
	m.mu.Unlock()
	if final != apres+2 {
		t.Fatalf("fermeture : %d écritures, veux %d", final, apres+2)
	}
	// Après Fermer, plus aucune écriture (correction v3-1).
	m.DefinirActif(true)
	m.mu.Lock()
	defer m.mu.Unlock()
	if m.ecrituresEtat != final {
		t.Fatal("écriture après Fermer")
	}
}

// Correction 7 : décoche = articles retirés, ETag/Last-Modified
// effacés ; « aussi sur » une source cochée = son ETag effacé aussi
// et relevé lancé, l'article reste visible sous son nom.
func TestCorrection7DecocheSource(t *testing.T) {
	var base string
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("If-None-Match") == `"v1"` {
			w.WriteHeader(http.StatusNotModified)
			return
		}
		w.Header().Set("ETag", `"v1"`)
		_, _ = w.Write([]byte(fluxAvecArticles(base, [][3]string{
			{"Grande nouvelle partagée partout", r.URL.Path + "-article",
				"Thu, 25 Dec 2026 17:00:00 +0000"},
		})))
	}))
	defer serveur.Close()
	base = serveur.URL
	m := moteurTest(t, []Source{
		sourceTest("A", base+"/a", SujetTech, ""),
		sourceTest("B", base+"/b", SujetTech, ""),
	})
	m.relever(true)
	if len(m.Etat().Articles) != 1 {
		t.Fatalf("avant décoche : %d articles", len(m.Etat().Articles))
	}
	principal := m.Etat().Articles[0].SourceID
	autre := m.etat.Sources[0].ID
	if autre == principal {
		autre = m.etat.Sources[1].ID
	}
	m.DefinirSourceActif(principal, false)
	// Le relevé relancé doit ramener l'article sous l'autre source.
	limite := time.Now().Add(5 * time.Second)
	for {
		etat := m.Etat()
		if len(etat.Articles) == 1 && etat.Articles[0].SourceID == autre {
			break
		}
		if time.Now().After(limite) {
			t.Fatalf("article perdu après décoche : %+v", etat.Articles)
		}
		time.Sleep(5 * time.Millisecond)
	}
	m.AttendreTravaux()
	for _, s := range m.etat.Sources {
		if s.ID == principal && (s.ETag != "" || s.Modifie != "") {
			t.Fatalf("ETag de la source décochée gardé : %+v", s)
		}
	}
	// Décoche simple : articles retirés aussitôt.
	m.DefinirSourceActif(autre, false)
	if len(m.Etat().Articles) != 0 {
		t.Fatal("articles de la source décochée encore là")
	}
	m.AttendreTravaux()
}

// Correction 11 : logo absent du domaine du flux → site du dernier
// article essayé (mêmes règles, une tentative par jour).
func TestCorrection11LogoSiteDernierArticle(t *testing.T) {
	site := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/":
			_, _ = w.Write([]byte(`<html><head><link rel="apple-touch-icon" href="/logo.png"></head></html>`))
		case "/logo.png":
			_, _ = w.Write(pngTest)
		default:
			http.NotFound(w, r)
		}
	}))
	defer site.Close()
	flux := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.NotFound(w, r) // ni page d'accueil ni favicon sur le domaine du flux
	}))
	defer flux.Close()
	source := sourceTest("Équipe", flux.URL+"/api/rss", SujetSport, SousFoot)
	m := moteurTest(t, []Source{source})
	m.etat.Articles = []Article{{
		ID: "a-1", Titre: "Match", URL: site.URL + "/football/article",
		SourceID: source.ID, Source: "Équipe", Sujet: SujetSport,
		Date: instantTest.Add(-time.Hour),
	}}
	m.logoSource(context.Background(), source)
	if s := m.Etat().Sources[0]; s.LogoFichier == "" || s.LogoType != "image/png" {
		t.Fatalf("logo du site du dernier article non pris : %+v", s)
	}
}

// Correction 12 : User-Agent ASCII exact.
func TestCorrection12UserAgentASCII(t *testing.T) {
	var ua atomic.Value
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		ua.Store(r.Header.Get("User-Agent"))
		_, _ = w.Write([]byte("ok"))
	}))
	defer serveur.Close()
	c := clientTest()
	if _, err := c.obtenir(context.Background(), serveur.URL, nil, 1024, false); err != nil {
		t.Fatal(err)
	}
	if ua.Load() != "Mozilla/5.0 (compatible; MarexGen/1.0)" {
		t.Fatalf("User-Agent : %q", ua.Load())
	}
}

// Correction 14 : le moteur attend ses travaux de fond (le test
// instable TestAjouterSourceTesteeAvantGarde s'appuie dessus,
// vérifié en -race -count=100).
func TestCorrection14AttendreTravaux(t *testing.T) {
	m := moteurTest(t, nil)
	var fini atomic.Bool
	m.lancerTravail(func() {
		time.Sleep(50 * time.Millisecond)
		fini.Store(true)
	})
	m.AttendreTravaux()
	if !fini.Load() {
		t.Fatal("AttendreTravaux revenu avant la fin du travail")
	}
}

// Correction 15 : article sans date — date de première vue gardée
// tant qu'il reste dans le flux ; après 7 jours il ne revient pas
// daté du jour.
func TestCorrection15ArticleSansDate(t *testing.T) {
	var base string
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`<?xml version="1.0"?><rss version="2.0"><channel><title>F</title>` +
			`<item><title>Article sans aucune date</title><link>` + base + `/sans-date</link></item>` +
			`</channel></rss>`))
	}))
	defer serveur.Close()
	base = serveur.URL
	maintenant := instantTest
	m := moteurTest(t, []Source{sourceTest("A", base+"/feed", SujetTech, "")})
	m.maintenant = func() time.Time { return maintenant }
	m.relever(true)
	if len(m.Etat().Articles) != 1 || !m.Etat().Articles[0].Date.Equal(instantTest) {
		t.Fatalf("première vue : %+v", m.Etat().Articles)
	}
	maintenant = instantTest.Add(3 * 24 * time.Hour)
	m.relever(true)
	if len(m.Etat().Articles) != 1 || !m.Etat().Articles[0].Date.Equal(instantTest) {
		t.Fatalf("date de première vue non gardée : %+v", m.Etat().Articles)
	}
	maintenant = instantTest.Add(8 * 24 * time.Hour)
	m.relever(true)
	if len(m.Etat().Articles) != 0 {
		t.Fatalf("article sans date revenu daté du jour : %+v", m.Etat().Articles)
	}
}

// Correction 16 : un seul http.Transport réutilisé par clientSur.
func TestCorrection16TransportUnique(t *testing.T) {
	c := clientTest()
	if c.transportPartage() != c.transportPartage() {
		t.Fatal("transport recréé")
	}
	if c.httpClient(false).Transport != c.httpClient(true).Transport {
		t.Fatal("clients sur des transports différents")
	}
	var connexions atomic.Int32
	serveur := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte("ok"))
	}))
	serveur.Config.ConnState = func(_ net.Conn, etat http.ConnState) {
		if etat == http.StateNew {
			connexions.Add(1)
		}
	}
	serveur.Start()
	defer serveur.Close()
	for i := 0; i < 3; i++ {
		if _, err := c.obtenir(context.Background(), serveur.URL, nil, 1024, false); err != nil {
			t.Fatal(err)
		}
	}
	if connexions.Load() != 1 {
		t.Fatalf("%d connexions pour 3 requêtes, veux 1 (transport réutilisé)", connexions.Load())
	}
}

// Correction 17 : IPv6 cachant une adresse privée refusées.
func TestCorrection17IPv6Cachees(t *testing.T) {
	refusees := []string{
		"64:ff9b::192.168.0.1", "64:ff9b::a9fe:a9fe",
		"64:ff9b:1::192.168.0.1", "64:ff9b:1:2:3:4:5:6",
		"2002:c0a8:1::1", "2002::1",
		"::192.168.0.1", "::127.0.0.1", "::1", "::",
	}
	for _, adresse := range refusees {
		if !ipRefusee(net.ParseIP(adresse)) {
			t.Errorf("%s devrait être refusée", adresse)
		}
	}
	acceptees := []string{"2606:4700:4700::1111", "2001:4860:4860::8888", "64:ff9c::1"}
	for _, adresse := range acceptees {
		if ipRefusee(net.ParseIP(adresse)) {
			t.Errorf("%s devrait être acceptée", adresse)
		}
	}
}

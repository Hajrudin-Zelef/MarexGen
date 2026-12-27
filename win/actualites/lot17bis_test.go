package actualites

// Tests du lot 17-bis, chantier A (points 3 et 4) : 57 sources, les
// deux lecteurs spéciaux, migration de l'état enregistré, délai
// Tonernews, raison de panne, demande automatique non mise en attente.
// Sans internet : faux serveurs locaux, comme les autres tests.

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestLot17bisSources57(t *testing.T) {
	sources := sourcesActualites()
	if len(sources) != 57 {
		t.Fatalf("%d sources, veux 57", len(sources))
	}
	parNom := map[string]Source{}
	for _, s := range sources {
		parNom[s.Nom] = s
		if s.Nom != "Tonernews" && s.delai != 0 {
			t.Fatalf("%s : délai propre %v, veux 0 (normal)", s.Nom, s.delai)
		}
		if s.Nom != "Hugging Face Papers" && s.Nom != "Artificial Analysis" && s.Lecteur != "" {
			t.Fatalf("%s : lecteur %q inattendu", s.Nom, s.Lecteur)
		}
	}
	attendues := []struct {
		nom, url, sujet, sous, lecteur string
		en                             bool
	}{
		{"Clubic", "https://www.clubic.com/feed/rss", SujetTech, "", "", false},
		{"Tom's Hardware", "https://www.tomshardware.fr/feed/", SujetTech, "", "", false},
		{"Hardware Cooking", "https://www.hardwarecooking.fr/feed/", SujetTech, "", "", false},
		{"Hugging Face Papers", "https://huggingface.co/api/daily_papers?limit=15", SujetTech, SousIA, lecteurHuggingFacePapers, true},
		{"Artificial Analysis", "https://artificialanalysis.ai/articles", SujetTech, SousIA, lecteurArtificialAnalysis, true},
		{"L'Usine Digitale", "https://www.usine-digitale.fr/arc/outboundfeeds/rss/", SujetTech, SousIA, "", false},
	}
	for _, a := range attendues {
		s, ok := parNom[a.nom]
		if !ok {
			t.Fatalf("source %s absente", a.nom)
		}
		if s.URL != a.url || s.Sujet != a.sujet || s.SousSujet != a.sous ||
			s.Lecteur != a.lecteur || s.EN != a.en || !s.Actif {
			t.Fatalf("%s = %+v, veux url=%s sujet=%s sous=%s lecteur=%s en=%v",
				a.nom, s, a.url, a.sujet, a.sous, a.lecteur, a.en)
		}
	}
	if toner := parNom["Tonernews"]; toner.delai != 25*time.Second {
		t.Fatalf("Tonernews : délai %v, veux 25 s", toner.delai)
	}
}

// Lecteur Hugging Face Papers, en relevé complet : nominal, vignette
// absente (aucune candidate, og:image prendra le relais), id hostile
// écarté, titre nettoyé, contenu interdit filtré comme les flux.
func TestLot17bisLecteurHuggingFacePapers(t *testing.T) {
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`[
			{"paper": {"id": "2512.01234", "title": "Un <b>modèle</b> &amp; ses amis",
				"summary": "Résumé <script>alert(1)</script>du papier.",
				"submittedOnDailyAt": "2026-12-24T00:00:00.000Z"},
			 "thumbnail": "https://cdn.exemple.fr/vignette.jpg"},
			{"paper": {"id": "2512.05678", "title": "Sans vignette",
				"summary": "Texte.", "submittedOnDailyAt": "2026-12-25T00:00:00.000Z"}},
			{"paper": {"id": "../../etc/passwd", "title": "Hostile un",
				"summary": "x", "submittedOnDailyAt": "2026-12-25T00:00:00.000Z"}},
			{"paper": {"id": "abc?redirect=ailleurs", "title": "Hostile deux",
				"summary": "x", "submittedOnDailyAt": "2026-12-25T00:00:00.000Z"}},
			{"paper": {"id": "2512.09999", "title": "Vidéo porno gratuite",
				"summary": "x", "submittedOnDailyAt": "2026-12-25T00:00:00.000Z"}}
		]`))
	}))
	defer serveur.Close()
	source := sourceTest("Hugging Face Papers", serveur.URL+"/api/daily_papers?limit=15", SujetTech, SousIA)
	source.Lecteur = lecteurHuggingFacePapers
	source.EN = true
	m := moteurTest(t, []Source{source})
	m.relever(true)
	etat := m.Etat()
	if len(etat.Articles) != 2 {
		t.Fatalf("%d articles, veux 2 (hostiles et interdit écartés) : %+v", len(etat.Articles), etat.Articles)
	}
	parTitre := map[string]Article{}
	for _, a := range etat.Articles {
		parTitre[a.Titre] = a
		if !a.EN || a.Sujet != SujetTech || a.SousSujet != SousIA {
			t.Fatalf("article mal classé : %+v", a)
		}
	}
	avec, ok := parTitre["Un modèle & ses amis"]
	if !ok {
		t.Fatalf("titre non nettoyé ou absent : %+v", etat.Articles)
	}
	if avec.URL != "https://huggingface.co/papers/2512.01234" {
		t.Fatalf("lien = %s", avec.URL)
	}
	if avec.Description != "Résumé du papier." {
		t.Fatalf("description = %q", avec.Description)
	}
	if !avec.Date.Equal(time.Date(2026, 12, 24, 0, 0, 0, 0, time.UTC)) {
		t.Fatalf("date = %v", avec.Date)
	}
	if len(avec.ImagesCandidates) != 1 || avec.ImagesCandidates[0] != "https://cdn.exemple.fr/vignette.jpg" {
		t.Fatalf("vignette = %v", avec.ImagesCandidates)
	}
	if sans := parTitre["Sans vignette"]; len(sans.ImagesCandidates) != 0 {
		t.Fatalf("sans vignette : candidates %v, veux aucune (og:image ensuite)", sans.ImagesCandidates)
	}
	if etat.Sources[0].EnPanne {
		t.Fatal("source saine marquée en panne")
	}
}

func TestLot17bisLecteurHuggingFacePanne(t *testing.T) {
	for nom, corps := range map[string]string{
		"JSON cassé":       `{"paper": `,
		"pas un tableau":   `{"paper": {"id": "1"}}`,
		"tableau vide":     `[]`,
		"que des hostiles": `[{"paper": {"id": "../x", "title": "T"}}]`,
	} {
		if _, err := lirePapiersHF([]byte(corps), "", "https://huggingface.co/api/daily_papers"); err == nil {
			t.Fatalf("%s : aucune erreur, veux panne", nom)
		}
	}
	for _, id := range []string{"2512.01234", "abc-DEF.123"} {
		if !idPapierValide(id) {
			t.Fatalf("id %q refusé à tort", id)
		}
	}
	for _, id := range []string{"", "..", ".", "a..b", "a/b", "a?b", "a#b", "a b", "a%2fb", strings.Repeat("a", 101)} {
		if idPapierValide(id) {
			t.Fatalf("id hostile %q accepté", id)
		}
	}
}

// Lecteur Artificial Analysis : nominal (entités décodées, image
// relative résolue, date en toutes lettres), liens sans h3 ou hors
// /articles/<nom> ignorés, faux lien dans un script ignoré, doublon
// complété. Page changée / zéro article = panne.
func TestLot17bisLecteurArtificialAnalysis(t *testing.T) {
	page := `<html><head><title>Articles</title>
		<script>var x = '<a href="/articles/faux"><h3>Faux article</h3></a>';</script>
		</head><body>
		<a href="/articles">Tous les articles</a>
		<a href="/articles/premier-modele"><div>
			<img src="https://cdn.exemple.fr/a.jpg?x=1&amp;y=2">
			<h3>Premier <span>modèle</span> &amp; suite</h3>
			<p>December 24, 2026</p>
		</div></a>
		<a href="/articles/deuxieme"><img src="/images/b.png"><h3>Deuxième</h3><p>December 25, 2026</p></a>
		<a href="/articles/deuxieme"><h3>Deuxième</h3></a>
		<a href="/articles/sans-titre"><img src="/images/c.png"><p>December 25, 2026</p></a>
		<a href="/articles/trop/profond"><h3>Trop profond</h3><p>December 25, 2026</p></a>
		<a href="https://ailleurs.fr/articles/externe"><h3>Externe</h3><p>December 23, 2026</p></a>
		</body></html>`
	articles, err := lireArticlesAA([]byte(page), "", "https://artificialanalysis.ai/articles")
	if err != nil {
		t.Fatalf("lecture : %v", err)
	}
	if len(articles) != 3 {
		t.Fatalf("%d articles, veux 3 : %+v", len(articles), articles)
	}
	premier := articles[0]
	if premier.titre != "Premier modèle & suite" ||
		premier.lien != "https://artificialanalysis.ai/articles/premier-modele" ||
		!premier.date.Equal(time.Date(2026, 12, 24, 0, 0, 0, 0, time.UTC)) ||
		len(premier.images) != 1 || premier.images[0] != "https://cdn.exemple.fr/a.jpg?x=1&y=2" {
		t.Fatalf("premier article = %+v", premier)
	}
	deuxieme := articles[1]
	if len(deuxieme.images) != 1 || deuxieme.images[0] != "https://artificialanalysis.ai/images/b.png" {
		t.Fatalf("image relative non résolue : %+v", deuxieme)
	}
	// Page changée (plus de h3) et page vide : panne, jamais succès vide.
	for nom, corps := range map[string]string{
		"page changée": `<html><body><a href="/articles/x"><h2>Titre</h2><p>December 24, 2026</p></a></body></html>`,
		"page vide":    `<html><body><p>Rien.</p></body></html>`,
		"pas du HTML":  `{"erreur": true}`,
	} {
		if _, err := lireArticlesAA([]byte(corps), "", "https://artificialanalysis.ai/articles"); err == nil {
			t.Fatalf("%s : aucune erreur, veux panne", nom)
		}
	}
}

// Zéro article lu par un lecteur spécial = source en panne (relevé
// complet), avec sa raison.
func TestLot17bisLecteurZeroArticlePanne(t *testing.T) {
	var base string
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/articles" {
			_, _ = w.Write([]byte(`<html><body><p>Page changée.</p></body></html>`))
			return
		}
		_, _ = w.Write([]byte(fluxAvecArticles(base, [][3]string{
			{"Article sain", "/sain", "Thu, 25 Dec 2026 17:00:00 +0000"},
		})))
	}))
	defer serveur.Close()
	base = serveur.URL
	aa := sourceTest("Artificial Analysis", base+"/articles", SujetTech, SousIA)
	aa.Lecteur = lecteurArtificialAnalysis
	aa.EN = true
	m := moteurTest(t, []Source{aa, sourceTest("Sain", base+"/ok", SujetTech, "")})
	m.relever(true)
	for _, s := range m.Etat().Sources {
		if s.Nom == "Artificial Analysis" {
			if !s.EnPanne || s.RaisonPanne != "flux illisible" {
				t.Fatalf("AA : enPanne=%v raison=%q, veux panne « flux illisible »", s.EnPanne, s.RaisonPanne)
			}
		}
	}
}

// Migration : état enregistré du lot 17 (ancienne adresse de L'Usine
// Digitale décochée, avec ETag) → nouvelle adresse, case gardée, pas
// de doublon, ETag effacé, articles suivent, nouvelles sources
// arrivées, source manuelle intacte.
func TestLot17bisMigrationEtat(t *testing.T) {
	ancienneURL := "https://www.usine-digitale.fr/rss"
	nouvelleURL := "https://www.usine-digitale.fr/arc/outboundfeeds/rss/"
	usine := Source{
		ID: idSource(ancienneURL), Nom: "L'Usine Digitale", URL: ancienneURL,
		Sujet: SujetTech, SousSujet: SousIA, Actif: false,
		ETag: "vieux-etag", Modifie: "Thu, 25 Dec 2026 17:00:00 GMT",
		EnPanne: true, Echecs: 2, RaisonPanne: "403",
		ProchainEssai: instantTest.Add(time.Hour),
	}
	manuelle := Source{
		ID: idSource("https://exemple.fr/feed"), Nom: "Mon flux",
		URL: "https://exemple.fr/feed", Sujet: SujetTech, Manuel: true, Actif: false,
	}
	etat := fichierEtat{
		Actif:   true,
		Sources: []Source{usine, manuelle},
		Articles: []Article{{
			ID: "a-usine", Titre: "Article Usine", URL: "https://www.usine-digitale.fr/article",
			SourceID: usine.ID, Source: "L'Usine Digitale", Sujet: SujetTech,
			SousSujet: SousIA, Date: instantTest.Add(-time.Hour),
		}},
		Ouverts: map[string]bool{}, Masques: map[string]bool{},
		DatesSansDate: map[string]dateSansDate{
			"https://www.usine-digitale.fr/article": {
				Date: instantTest, DernierVu: instantTest, SourceID: usine.ID,
			},
		},
	}
	dossier := filepath.Join(t.TempDir(), "actualites")
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		t.Fatal(err)
	}
	brut, err := json.Marshal(etat)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dossier, "etat.json"), brut, 0o644); err != nil {
		t.Fatal(err)
	}
	m := NouveauMoteur(dossier, nil)
	m.maintenant = func() time.Time { return instantTest }
	lu := m.Etat()
	if len(lu.Sources) != 58+len(sourcesBlogs()) {
		t.Fatalf("%d sources, veux 57 d'origine + 1 manuelle", len(lu.Sources))
	}
	parNom := map[string][]Source{}
	for _, s := range lu.Sources {
		parNom[s.Nom] = append(parNom[s.Nom], s)
		if s.URL == ancienneURL {
			t.Fatalf("ancienne adresse encore présente : %+v", s)
		}
	}
	if len(parNom["L'Usine Digitale"]) != 1 {
		t.Fatalf("L'Usine Digitale en %d exemplaires", len(parNom["L'Usine Digitale"]))
	}
	migree := parNom["L'Usine Digitale"][0]
	if migree.URL != nouvelleURL || migree.ID != idSource(nouvelleURL) {
		t.Fatalf("migration : url=%s id=%s", migree.URL, migree.ID)
	}
	if migree.Actif {
		t.Fatal("case décochée perdue pendant la migration")
	}
	if migree.ETag != "" || migree.Modifie != "" {
		t.Fatalf("ETag/Last-Modified de l'ancienne adresse gardés : %q %q", migree.ETag, migree.Modifie)
	}
	// Correction v2-5 : les échecs de l'ancienne adresse ne retardent
	// pas la nouvelle — état de panne effacé au changement d'adresse.
	if migree.EnPanne || migree.Echecs != 0 || migree.RaisonPanne != "" ||
		!migree.ProchainEssai.IsZero() {
		t.Fatalf("état de panne de l'ancienne adresse gardé : %+v", migree)
	}
	for _, nom := range []string{"Clubic", "Tom's Hardware", "Hardware Cooking", "Hugging Face Papers", "Artificial Analysis"} {
		if len(parNom[nom]) != 1 || !parNom[nom][0].Actif {
			t.Fatalf("nouvelle source %s : %+v", nom, parNom[nom])
		}
	}
	if parNom["Hugging Face Papers"][0].Lecteur != lecteurHuggingFacePapers ||
		parNom["Artificial Analysis"][0].Lecteur != lecteurArtificialAnalysis {
		t.Fatal("lecteurs spéciaux perdus à la migration")
	}
	if toner := parNom["Tonernews"][0]; toner.delai != 25*time.Second {
		t.Fatalf("délai Tonernews après migration : %v", toner.delai)
	}
	if man := parNom["Mon flux"]; len(man) != 1 || !man[0].Manuel || man[0].Actif {
		t.Fatalf("source manuelle touchée : %+v", man)
	}
	// L'article de l'ancienne adresse suit le nouvel identifiant.
	m.mu.Lock()
	defer m.mu.Unlock()
	if len(m.etat.Articles) != 1 || m.etat.Articles[0].SourceID != migree.ID {
		t.Fatalf("article non remappé : %+v", m.etat.Articles)
	}
	for _, d := range m.etat.DatesSansDate {
		if d.SourceID != migree.ID {
			t.Fatalf("DatesSansDate non remappé : %+v", d)
		}
	}
}

// Migration, doublons déjà présents : ancienne + nouvelle adresse, et
// même adresse ajoutée à la main à côté de la source d'origine
// décochée → un seul exemplaire, case de la source d'origine gardée.
func TestLot17bisMigrationDoublons(t *testing.T) {
	ancienneURL := "https://www.usine-digitale.fr/rss"
	nouvelleURL := "https://www.usine-digitale.fr/arc/outboundfeeds/rss/"
	clubicURL := "https://www.clubic.com/feed/rss"
	m := NouveauMoteur(filepath.Join(t.TempDir(), "actualites"), nil)
	m.charge = true
	m.etat = fichierEtat{
		Actif: true,
		Sources: []Source{
			{ID: idSource(nouvelleURL), Nom: "L'Usine Digitale", URL: nouvelleURL,
				Sujet: SujetTech, SousSujet: SousIA, Actif: true},
			{ID: idSource(ancienneURL), Nom: "L'Usine Digitale", URL: ancienneURL,
				Sujet: SujetTech, SousSujet: SousIA, Actif: false},
			{ID: idSource(clubicURL), Nom: "Clubic", URL: clubicURL,
				Sujet: SujetTech, Actif: false},
			{ID: idSource(clubicURL), Nom: "clubic.com", URL: clubicURL,
				Sujet: SujetTech, Manuel: true, Actif: true},
		},
		Ouverts: map[string]bool{}, Masques: map[string]bool{},
		DatesSansDate: map[string]dateSansDate{},
	}
	m.fusionnerSourcesOrigine()
	if len(m.etat.Sources) != 57+len(sourcesBlogs()) {
		t.Fatalf("%d sources, veux 57 (doublons retirés)", len(m.etat.Sources))
	}
	for _, s := range m.etat.Sources {
		switch s.Nom {
		case "L'Usine Digitale":
			if s.URL != nouvelleURL || !s.Actif {
				t.Fatalf("Usine Digitale = %+v", s)
			}
		case "Clubic":
			if s.Actif || s.Manuel {
				t.Fatalf("Clubic : case d'origine perdue ou manuelle gardée : %+v", s)
			}
		}
		if s.URL == ancienneURL {
			t.Fatalf("ancienne adresse encore présente : %+v", s)
		}
	}
}

// Délai allongé (Tonernews) : une source lente au-delà du délai normal
// mais dans son délai propre est acceptée ; la même lenteur sans délai
// propre tombe en panne « délai dépassé ». Délai normal injecté court
// pour ne pas attendre 10 s (le vrai délai Tonernews, 25 s, est
// vérifié dans TestLot17bisSources57).
func TestLot17bisDelaiSourceLente(t *testing.T) {
	var base string
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-time.After(400 * time.Millisecond):
		case <-r.Context().Done():
			return
		}
		_, _ = w.Write([]byte(fluxAvecArticles(base, [][3]string{
			{"Article du flux lent", "/lent", "Thu, 25 Dec 2026 17:00:00 +0000"},
		})))
	}))
	defer serveur.Close()
	base = serveur.URL
	lente := sourceTest("Tonernews", base+"/lent", SujetCopieurs, "")
	lente.delai = 2 * time.Second // comme les 25 s, à l'échelle du test
	normale := sourceTest("Normale", base+"/lent2", SujetTech, "")
	m := moteurTest(t, []Source{lente, normale})
	m.delaiParDefaut = 100 * time.Millisecond
	m.relever(true)
	if len(m.Etat().Articles) != 1 {
		t.Fatalf("%d articles, veux 1 (source lente acceptée)", len(m.Etat().Articles))
	}
	for _, s := range m.Etat().Sources {
		switch s.Nom {
		case "Tonernews":
			if s.EnPanne {
				t.Fatalf("source lente en panne malgré son délai : %q", s.RaisonPanne)
			}
		case "Normale":
			if !s.EnPanne || s.RaisonPanne != "délai dépassé" {
				t.Fatalf("Normale : enPanne=%v raison=%q, veux « délai dépassé »", s.EnPanne, s.RaisonPanne)
			}
		}
	}
}

// Raison de panne : 403, adresse refusée, flux illisible — persistée
// sous « raisonPanne », effacée au succès suivant.
func TestLot17bisRaisonPanne(t *testing.T) {
	var base string
	var refuse atomic.Bool
	refuse.Store(true)
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/403":
			if refuse.Load() {
				http.Error(w, "non", http.StatusForbidden)
				return
			}
			_, _ = w.Write([]byte(fluxAvecArticles(base, [][3]string{
				{"Article revenu", "/revenu", "Thu, 25 Dec 2026 17:00:00 +0000"},
			})))
		case "/illisible":
			_, _ = w.Write([]byte(`<html><body>Pas un flux.</body></html>`))
		default:
			_, _ = w.Write([]byte(fluxAvecArticles(base, [][3]string{
				{"Article sain", "/sain", "Thu, 25 Dec 2026 17:00:00 +0000"},
			})))
		}
	}))
	defer serveur.Close()
	base = serveur.URL
	m := moteurTest(t, []Source{
		sourceTest("Refusee403", base+"/403", SujetTech, ""),
		sourceTest("Illisible", base+"/illisible", SujetTech, ""),
		// Identifiants dans l'adresse : refusée avant tout appel.
		sourceTest("AdresseRefusee", "https://utilisateur:secret@exemple.fr/feed", SujetTech, ""),
		sourceTest("Sain", base+"/ok", SujetTech, ""),
	})
	m.relever(true)
	raisons := map[string]string{}
	for _, s := range m.Etat().Sources {
		raisons[s.Nom] = s.RaisonPanne
		if s.Nom != "Sain" && !s.EnPanne {
			t.Fatalf("%s pas en panne", s.Nom)
		}
	}
	if raisons["Refusee403"] != "403" ||
		raisons["Illisible"] != "flux illisible" ||
		raisons["AdresseRefusee"] != "adresse refusée" ||
		raisons["Sain"] != "" {
		t.Fatalf("raisons = %v", raisons)
	}
	// Persistée sous le nom du contrat avec l'écran.
	brut, err := json.Marshal(m.Etat().Sources)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(brut), `"raisonPanne":"403"`) {
		t.Fatalf("raisonPanne absente du JSON : %s", brut)
	}
	// Succès suivant : raison effacée, panne levée.
	refuse.Store(false)
	m.relever(true)
	for _, s := range m.Etat().Sources {
		if s.Nom == "Refusee403" && (s.EnPanne || s.RaisonPanne != "") {
			t.Fatalf("après succès : enPanne=%v raison=%q", s.EnPanne, s.RaisonPanne)
		}
	}
}

// Point 4 : pendant un relevé, la demande automatique (forcer=false)
// est ignorée — pas mise en attente, pas rejouée. La demande forcée,
// elle, part juste après (correction v3-2 inchangée).
func TestLot17bisDemandeAutomatiqueNonEnAttente(t *testing.T) {
	var appels atomic.Int32
	entree := make(chan struct{}, 64)
	liberer := make(chan struct{})
	var base string
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/feed" {
			http.NotFound(w, r) // logo etc.
			return
		}
		if appels.Add(1) == 1 {
			entree <- struct{}{}
			select {
			case <-liberer:
			case <-r.Context().Done():
				return
			}
		}
		_, _ = w.Write([]byte(fluxAvecArticles(base, [][3]string{
			{"Article du relevé", "/a", "Thu, 25 Dec 2026 17:00:00 +0000"},
		})))
	}))
	defer serveur.Close()
	base = serveur.URL
	m := moteurTest(t, []Source{sourceTest("A", base+"/feed", SujetTech, "")})
	if !m.ReleverAsync(false) {
		t.Fatal("premier relevé automatique non lancé")
	}
	attendreEntree(t, entree)
	if m.ReleverAsync(false) {
		t.Fatal("demande automatique pendant un relevé acceptée, veux ignorée")
	}
	m.mu.Lock()
	enAttente := m.releveEnAttente
	m.mu.Unlock()
	if enAttente {
		t.Fatal("demande automatique mise en attente")
	}
	if !m.ReleverAsync(true) {
		t.Fatal("demande forcée pendant un relevé refusée")
	}
	// Une automatique après la forcée ne doit pas l'effacer.
	if m.ReleverAsync(false) {
		t.Fatal("demande automatique acceptée après la forcée")
	}
	close(liberer)
	m.AttendreTravaux()
	if appels.Load() != 2 {
		t.Fatalf("flux relevé %d fois, veux 2 (initial + forcé en attente)", appels.Load())
	}
	m.Fermer()
}

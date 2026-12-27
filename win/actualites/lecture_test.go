package actualites

import (
	"bytes"
	"image"
	"image/color"
	"image/jpeg"
	"image/png"
	"math/rand"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func pageInventee() string {
	para := "<p>Un paragraphe inventé assez long pour compter comme du vrai texte d'article, avec des détails, des chiffres et une explication complète du sujet traité ici même.</p>"
	return `<html lang="fr"><head><title>Titre</title>
<meta name="author" content="Auteur Exemple">
<script>alert(1)</script></head><body>
<header><nav>Menu Accueil Sport Tech</nav></header>
<div class="cookie">Acceptez les cookies</div>
<article><h1>Titre inventé</h1>` + para + para +
		`<p>Voir <a href="/autre">ce lien</a> et <a href="javascript:alert(1)">celui-ci</a>.</p>` +
		para + `<ul><li>Premier point</li><li>Deuxième point</li></ul>` +
		`<img src="/photo.jpg" alt="Photo" onerror="alert(1)">` +
		`<img src="http://127.0.0.1/secret.png" alt="privée">` +
		para + `</article>
<div class="commentaires">Commentaire à retirer, très long texte de commentaire qui ne doit pas apparaître dans la lecture.</div>
<footer>Pied de page</footer></body></html>`
}

func TestExtractionArticle(t *testing.T) {
	blocs, statut, auteur, langue := extraireArticle([]byte(pageInventee()), "https://exemple.org/article")
	if statut != "complet" || auteur != "Auteur Exemple" || langue != "fr" {
		t.Fatalf("statut=%s auteur=%s langue=%s", statut, auteur, langue)
	}
	texte := ""
	for _, b := range blocs {
		texte += b.Texte + " "
		for _, s := range b.Segments {
			if strings.HasPrefix(s.Lien, "javascript:") {
				t.Fatalf("lien javascript gardé : %+v", s)
			}
		}
		if b.Type == "image" && strings.Contains(b.AdresseImage, "127.0.0.1") && b.Alt == "privée" {
			// L'adresse privée est gardée comme référence mais le
			// téléchargement Go la refusera (client sûr) ; elle ne
			// part jamais vers l'écran (DTO).
		}
	}
	for _, interdit := range []string{"Menu Accueil", "cookies", "Commentaire à retirer", "Pied de page", "alert"} {
		if strings.Contains(texte, interdit) {
			t.Fatalf("%q présent dans les blocs : %s", interdit, texte)
		}
	}
	lecture := ArticleLecture{Blocs: blocs}
	for _, b := range lecture.DTO().Blocs {
		if b.AdresseImage != "" {
			t.Fatal("adresse d'image du site dans le DTO")
		}
	}
}

func TestExtractionPayanteEtCourte(t *testing.T) {
	_, statut, _, _ := extraireArticle([]byte(
		`<html><body><article><p>Court.</p><p>Article réservé aux abonnés.</p></article></body></html>`),
		"https://exemple.org/a")
	if statut != "non-disponible" {
		t.Fatalf("statut %s, veux non-disponible", statut)
	}
	long := "<p>" + strings.Repeat("Phrase inventée du début de l'article payant. ", 20) + "</p>"
	blocs, statut, _, _ := extraireArticle([]byte(
		`<html><body><article>`+long+long+`<p>Lire la suite</p></article></body></html>`),
		"https://exemple.org/a")
	if statut != "partiel" || len(blocs) == 0 {
		t.Fatalf("statut %s blocs %d, veux partiel", statut, len(blocs))
	}
}

func TestLiensDuJour(t *testing.T) {
	dossier := t.TempDir()
	m := NouveauMoteur(filepath.Join(dossier, "actualites"), nil)
	maintenant := time.Date(2027, 1, 5, 20, 14, 0, 0, time.Local)
	m.maintenant = func() time.Time { return maintenant }
	article := Article{
		ID: "a-1", Titre: "Titre\navec *retour*", Source: "Site Exemple",
		URL:   "https://exemple.org/a?utm_source=x&id=3&fbclid=abc",
		Sujet: SujetTech, SousSujet: SousSecurite,
		Date:        time.Date(2027, 1, 4, 0, 0, 0, 0, time.Local),
		Description: "Une description.",
	}
	lecture := ArticleLecture{URL: article.URL, Statut: "complet", Langue: "fr"}
	m.noterLienDuJour(lecture, article)
	m.noterLienDuJour(lecture, article) // même jour : pas de doublon
	jours := m.LiensJours()
	if len(jours) != 1 || jours[0].Nombre != 1 || jours[0].Envoye {
		t.Fatalf("jours %+v", jours)
	}
	chemin := filepath.Join(dossier, "actualites", "liens", "2027", "01", "2027-01-05-mardi.md")
	brut, err := os.ReadFile(chemin)
	if err != nil {
		t.Fatal(err)
	}
	texte := string(brut)
	for _, attendu := range []string{"# Articles lus le mardi 5 janvier 2027",
		"- url: https://exemple.org/a?id=3", "- sujet: Sécurité",
		"- texte: complet", "- ouvert: 2027-01-05 20:14"} {
		if !strings.Contains(texte, attendu) {
			t.Fatalf("%q absent de :\n%s", attendu, texte)
		}
	}
	if strings.Contains(texte, "utm_") || strings.Contains(texte, "\navec") {
		t.Fatalf("suivi ou retour non neutralisé :\n%s", texte)
	}
	// Rouvert un autre jour : pas remis.
	maintenant = maintenant.AddDate(0, 0, 1)
	m.noterLienDuJour(lecture, article)
	if len(m.LiensJours()) != 1 {
		t.Fatal("article remis un autre jour")
	}
	// Copier tout, marquer, nouvel article après envoi ressort seul.
	if copie := m.CopieLiens("tout", "liens"); copie != "https://exemple.org/a?id=3" {
		t.Fatalf("copie %q", copie)
	}
	m.MarquerLiensEnvoyes("tout", true)
	if j, a := m.LiensEnAttente(); j != 0 || a != 0 {
		t.Fatalf("attente %d/%d après envoi", j, a)
	}
	article2 := article
	article2.URL = "https://exemple.org/b"
	article2.Titre = "Autre"
	m.noterLienDuJour(ArticleLecture{URL: article2.URL, Statut: "non-disponible"}, article2)
	if copie := m.CopieLiens("tout", "liens"); copie != "https://exemple.org/b" {
		t.Fatalf("copie après envoi %q, veux le nouveau seul", copie)
	}
	// Retirer de la liste.
	m.RetirerLien("2027-01-06", "https://exemple.org/b")
	if _, a := m.LiensEnAttente(); a != 0 {
		t.Fatalf("attente après retrait %d", a)
	}
}

func TestCacheLectureBorne(t *testing.T) {
	m := NouveauMoteur(filepath.Join(t.TempDir(), "actualites"), nil)
	for i := 0; i < lectureArticlesMax+3; i++ {
		m.ecrireCacheLecture(ArticleLecture{
			ID:     string(rune('a')) + "-" + strings.Repeat("x", i+1),
			Statut: "complet", Blocs: []BlocLecture{{Type: "paragraphe", Texte: "texte"}},
		})
		time.Sleep(time.Millisecond)
	}
	entrees, _ := os.ReadDir(m.dossierLecture())
	if len(entrees) > lectureArticlesMax {
		t.Fatalf("%d articles en cache, max %d", len(entrees), lectureArticlesMax)
	}
}

func TestExtractionPagesCourantes(t *testing.T) {
	para := "<p>Un paragraphe inventé assez long pour compter comme du vrai texte, avec <b>l'</b><em>eau</em> et <a href=\"/x\">un lien</a>, puis la suite de la phrase.</p>"
	corps := `<html><body class="single has-sidebar comments-open header-fixed"><script>var paywall=0</script>
<div id="page" class="content-with-sidebar"><div class="elementor-widget-text">` +
		strings.Repeat(para, 3) + "<p>Read more : un autre sujet, au milieu.</p>" +
		"<pre>ligne 1\n  ligne 2</pre>Texte posé sans paragraphe, <i>gardé</i> lui aussi." +
		strings.Repeat(para+"<p>Autre phrase.</p>", 3) + `</div></div></body></html>`
	blocs, statut, _, _ := extraireArticle([]byte(corps), "https://exemple.org/a")
	if statut != "complet" {
		t.Fatalf("statut %s", statut)
	}
	texte := blocsEnMarkdown(blocs)
	for _, attendu := range []string{"avec l'eau et un lien, puis", "ligne 1\n  ligne 2",
		"Texte posé sans paragraphe, gardé lui aussi."} {
		if !strings.Contains(texte, attendu) {
			t.Fatalf("%q absent de :\n%s", attendu, texte)
		}
	}
	payant := strings.Replace(corps, "var paywall=0", `{"isAccessibleForFree": "False"}`, 1)
	if _, statut, _, _ = extraireArticle([]byte(payant), "https://exemple.org/a"); statut != "partiel" {
		t.Fatalf("payant : %s", statut)
	}
}

func TestAnnulerSeulementLeDernierEnvoi(t *testing.T) {
	m := NouveauMoteur(filepath.Join(t.TempDir(), "actualites"), nil)
	jour := time.Date(2027, 1, 4, 10, 0, 0, 0, time.Local)
	m.maintenant = func() time.Time { return jour }
	noter := func(adresse string) {
		m.noterLienDuJour(ArticleLecture{URL: adresse, Statut: "complet"}, Article{URL: adresse, Titre: adresse})
	}
	noter("https://exemple.org/a")
	m.MarquerLiensEnvoyes("tout", true)
	noter("https://exemple.org/b")
	if copie := m.CopieLiens("2027-01-04", "liens"); copie != "https://exemple.org/b" {
		t.Fatalf("copie du jour : %q", copie)
	}
	jour = jour.AddDate(0, 0, 1)
	noter("https://exemple.org/c")
	m.MarquerLiensEnvoyes("tout", true)
	m.MarquerLiensEnvoyes("tout", false)
	if _, attente := m.LiensEnAttente(); attente != 2 {
		t.Fatalf("attente après annulation : %d, veux 2", attente)
	}
}

func TestCorpusRelecture(t *testing.T) {
	m := NouveauMoteur(filepath.Join(t.TempDir(), "actualites"), nil)
	article := ArticleLecture{ID: "a-1", Titre: "Titre", URL: "https://exemple.org/a",
		Statut: "complet", OuvertLe: time.Date(2027, 1, 31, 10, 0, 0, 0, time.Local),
		Blocs: []BlocLecture{{Type: "paragraphe", Texte: "text"}}}
	m.ecrireCacheLecture(article)
	m.enregistrerCorpus(article)
	// Relu le mois suivant puis traduit : un seul fichier, traduction dedans.
	article.OuvertLe = article.OuvertLe.AddDate(0, 0, 1)
	m.ecrireCacheLecture(article)
	m.SauverTraduction("a-1", []BlocLecture{{Type: "paragraphe", Texte: "texte"}}, 0)
	if n, _ := m.statsCorpus(); n != 1 {
		t.Fatalf("%d fichiers, veux 1", n)
	}
	brut, _ := os.ReadFile(m.CheminCorpusArticle("a-1"))
	if !strings.Contains(string(brut), "## Traduction") {
		t.Fatal("traduction absente du corpus")
	}
	// Retiré puis retraduit : il ne revient pas.
	_ = os.Remove(m.CheminCorpusArticle("a-1"))
	m.SauverTraduction("a-1", []BlocLecture{{Type: "paragraphe", Texte: "texte"}}, 0)
	if n, _ := m.statsCorpus(); n != 0 {
		t.Fatal("article retiré revenu")
	}
}

func TestMiseEnFormeEtEtiquettes(t *testing.T) {
	para := "<p>Un paragraphe inventé assez long pour compter comme du vrai texte, avec <strong>un mot fort</strong>, <em>un autre</em> et <code>du code</code>, puis la suite de la phrase.</p>"
	corps := `<html><body><article><p><a href="/a">Apple</a>, <a href="/l">Linux</a></p>` +
		strings.Repeat(para+"<p>Autre phrase.</p>", 4) +
		`<ol><li>Un</li><li>Deux</li></ol><p><a href="/t">Partager</a></p></article></body></html>`
	blocs, statut, _, _ := extraireArticle([]byte(corps), "https://exemple.org/a")
	if statut != "complet" || !blocs[0].Segments[1].Fort || !blocs[0].Segments[3].Italique ||
		!blocs[0].Segments[5].Code {
		t.Fatalf("%s %+v", statut, blocs[0].Segments)
	}
	if fin := blocs[len(blocs)-1]; fin.Type != "liste" || !fin.Numerotee {
		t.Fatalf("fin : %+v", fin)
	}
	if md := blocsEnMarkdown(blocs); !strings.HasSuffix(md, "1. Un\n2. Deux") {
		t.Fatalf("markdown : %s", md)
	}
	if a := imageAdaptee("https://e.org/p.jpg 300w, https://e.org/m.jpg 800w, https://e.org/g.jpg 2400w"); a != "https://e.org/m.jpg" {
		t.Fatalf("image choisie : %s", a)
	}
}

func TestAllegerImages(t *testing.T) {
	photo := image.NewRGBA(image.Rect(0, 0, 2400, 1200))
	for i := range photo.Pix {
		photo.Pix[i] = uint8(rand.Uint32()) //nolint:gosec // bruit d'image
	}
	for i := 3; i < len(photo.Pix); i += 4 {
		photo.Pix[i] = 255
	}
	var brut bytes.Buffer
	_ = png.Encode(&brut, photo)
	petit, typeImage, ext := alleger(brut.Bytes(), "image/png", ".png")
	config, format, err := image.DecodeConfig(bytes.NewReader(petit))
	if err != nil || format != "jpeg" || typeImage != "image/jpeg" || ext != ".jpg" ||
		config.Width != 1200 || config.Height != 600 || len(petit) >= brut.Len() {
		t.Fatalf("%v %s %s %s %+v %d/%d", err, format, typeImage, ext, config, len(petit), brut.Len())
	}
	// Transparence gardée, image tournée laissée telle quelle.
	photo.Set(0, 0, color.RGBA{})
	brut.Reset()
	_ = png.Encode(&brut, photo)
	if _, typeImage, _ = alleger(brut.Bytes(), "image/png", ".png"); typeImage != "image/png" {
		t.Fatal("transparence perdue")
	}
	brut.Reset()
	_ = jpeg.Encode(&brut, photo, nil)
	exif := append([]byte{0xFF, 0xD8, 0xFF, 0xE1, 0, 34}, []byte("Exif\x00\x00MM\x00\x2a\x00\x00\x00\x08\x00\x01\x01\x12\x00\x03\x00\x00\x00\x01\x00\x06\x00\x00\x00\x00\x00\x00")...)
	tournee := append(exif, brut.Bytes()[2:]...)
	if sortie, _, _ := alleger(tournee, "image/jpeg", ".jpg"); len(sortie) != len(tournee) {
		t.Fatal("image tournée refaite sans son orientation")
	}
}

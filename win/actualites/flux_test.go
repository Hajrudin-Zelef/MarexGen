package actualites

import (
	"strings"
	"testing"
	"time"
)

const fluxRSS2 = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/" xmlns:content="http://purl.org/rss/1.0/modules/content/">
<channel><title>Exemple Tech</title>
<item><title>Premier article</title><link>https://exemple.fr/a1?utm_source=rss</link>
<description>Une &lt;b&gt;description&lt;/b&gt; propre</description>
<pubDate>Thu, 25 Dec 2026 10:30:00 +0100</pubDate>
<media:content url="https://exemple.fr/petit.jpg" width="320" type="image/jpeg"/>
<media:content url="https://exemple.fr/grand.jpg" width="1600" type="image/jpeg"/>
<media:content url="https://exemple.fr/bon.jpg" width="800" type="image/jpeg"/>
<media:thumbnail url="https://exemple.fr/mini.jpg"/>
</item>
<item><title><![CDATA[<script>alert(1)</script>Deuxième <i>article</i>]]></title>
<link>/a2</link><pubDate><![CDATA[25 Dec 2026 09:00:00 GMT]]></pubDate>
<content:encoded><![CDATA[<p>Texte</p><img src="https://exemple.fr/contenu.png">]]></content:encoded>
</item>
<item><title>Sans lien</title></item>
</channel></rss>`

const fluxRSS1 = `<?xml version="1.0" encoding="UTF-8"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
 xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">
<channel rdf:about="https://exemple.fr/"><title>Exemple RDF</title></channel>
<item rdf:about="https://exemple.fr/r1"><title>Article RDF</title>
<link>https://exemple.fr/r1</link><description>Résumé RDF</description>
<dc:date>2026-12-25T08:15:00+01:00</dc:date></item>
</rdf:RDF>`

const fluxAtom = `<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/">
<title>Exemple Atom</title>
<entry><title>Article Atom</title>
<link rel="self" href="https://exemple.fr/feed"/>
<link rel="alternate" href="https://exemple.fr/atom1"/>
<link rel="enclosure" type="image/png" href="https://exemple.fr/atom.png"/>
<summary>Résumé Atom</summary><published>2026-12-25T07:00:00Z</published>
</entry></feed>`

func TestLireFluxTroisFormats(t *testing.T) {
	articles, titre, err := lireFlux([]byte(fluxRSS2), "", "https://exemple.fr/feed")
	if err != nil {
		t.Fatal(err)
	}
	if titre != "Exemple Tech" || len(articles) != 2 {
		t.Fatalf("RSS2 : titre %q, %d articles", titre, len(articles))
	}
	premier := articles[0]
	if premier.description != "Une description propre" {
		t.Fatalf("description = %q", premier.description)
	}
	if !premier.date.Equal(time.Date(2026, 12, 25, 9, 30, 0, 0, time.UTC)) {
		t.Fatalf("date = %v", premier.date)
	}
	// media:content la plus proche de 800 px d'abord, thumbnail ensuite.
	if len(premier.images) < 2 || premier.images[0] != "https://exemple.fr/bon.jpg" {
		t.Fatalf("images = %v", premier.images)
	}
	deuxieme := articles[1]
	if deuxieme.titre != "Deuxième article" {
		t.Fatalf("titre HTML/script = %q, veux texte brut", deuxieme.titre)
	}
	if deuxieme.lien != "https://exemple.fr/a2" {
		t.Fatalf("lien relatif = %q", deuxieme.lien)
	}
	if len(deuxieme.images) != 1 || deuxieme.images[0] != "https://exemple.fr/contenu.png" {
		t.Fatalf("image du contenu = %v", deuxieme.images)
	}

	articles, titre, err = lireFlux([]byte(fluxRSS1), "", "https://exemple.fr/feed")
	if err != nil || titre != "Exemple RDF" || len(articles) != 1 || articles[0].titre != "Article RDF" {
		t.Fatalf("RSS1 : %v %q %v", err, titre, articles)
	}
	if !articles[0].date.Equal(time.Date(2026, 12, 25, 7, 15, 0, 0, time.UTC)) {
		t.Fatalf("date RDF = %v", articles[0].date)
	}

	articles, titre, err = lireFlux([]byte(fluxAtom), "", "https://exemple.fr/feed")
	if err != nil || titre != "Exemple Atom" || len(articles) != 1 {
		t.Fatalf("Atom : %v %q %v", err, titre, articles)
	}
	if articles[0].lien != "https://exemple.fr/atom1" {
		t.Fatalf("lien Atom = %q", articles[0].lien)
	}
	if len(articles[0].images) != 1 || articles[0].images[0] != "https://exemple.fr/atom.png" {
		t.Fatalf("enclosure Atom = %v", articles[0].images)
	}
}

func TestLireFluxEncodages(t *testing.T) {
	// ISO-8859-1 : é = 0xE9.
	latin := []byte("<?xml version=\"1.0\" encoding=\"ISO-8859-1\"?><rss version=\"2.0\"><channel><title>T</title>" +
		"<item><title>Caf\xe9 ferm\xe9</title><link>https://exemple.fr/l1</link></item></channel></rss>")
	articles, _, err := lireFlux(latin, "", "https://exemple.fr/feed")
	if err != nil || len(articles) != 1 || articles[0].titre != "Café fermé" {
		t.Fatalf("latin1 : %v %v", err, articles)
	}
	// Windows-1252 : ’ = 0x92, € = 0x80.
	cp := []byte("<?xml version=\"1.0\" encoding=\"windows-1252\"?><rss version=\"2.0\"><channel><title>T</title>" +
		"<item><title>L\x92article \x80</title><link>https://exemple.fr/l2</link></item></channel></rss>")
	articles, _, err = lireFlux(cp, "", "https://exemple.fr/feed")
	if err != nil || len(articles) != 1 || articles[0].titre != "L’article €" {
		t.Fatalf("cp1252 : %v %q", err, articles[0].titre)
	}
	// Encodage seulement dans l'en-tête HTTP.
	sansDecl := []byte("<rss version=\"2.0\"><channel><title>T</title>" +
		"<item><title>Caf\xe9</title><link>https://exemple.fr/l3</link></item></channel></rss>")
	articles, _, err = lireFlux(sansDecl, "iso-8859-1", "https://exemple.fr/feed")
	if err != nil || len(articles) != 1 || articles[0].titre != "Café" {
		t.Fatalf("charset HTTP : %v %v", err, articles)
	}
}

func TestAnalyserDateVariantes(t *testing.T) {
	cas := map[string]time.Time{
		"Thu, 25 Dec 2026 10:30:00 +0100": time.Date(2026, 12, 25, 9, 30, 0, 0, time.UTC),
		"25 Dec 2026 10:30:00 GMT":        time.Date(2026, 12, 25, 10, 30, 0, 0, time.UTC),
		"Thu, 25 Dec 2026 10:30:00 CET":   time.Date(2026, 12, 25, 9, 30, 0, 0, time.UTC),
		"Thu, 5 Dec 2026 10:30:00 +0000":  time.Date(2026, 12, 5, 10, 30, 0, 0, time.UTC),
		"2026-12-25T10:30:00+01:00":       time.Date(2026, 12, 25, 9, 30, 0, 0, time.UTC),
		"2026-12-25T10:30:00Z":            time.Date(2026, 12, 25, 10, 30, 0, 0, time.UTC),
		"2026-12-25 10:30:00":             time.Date(2026, 12, 25, 10, 30, 0, 0, time.UTC),
		"25 déc. 2026 10:30:00 +0100":     time.Date(2026, 12, 25, 9, 30, 0, 0, time.UTC),
		"":                                {},
		"demain":                          {},
	}
	for brut, attendu := range cas {
		if obtenu := analyserDate(brut); !obtenu.Equal(attendu) {
			t.Errorf("analyserDate(%q) = %v, veux %v", brut, obtenu, attendu)
		}
	}
}

func TestTexteBrutRetireHTMLEtScript(t *testing.T) {
	brut := `<p>Bonjour <b>le</b> monde</p><script>alert("x")</script> &amp; suite`
	if obtenu := texteBrut(brut, 0); obtenu != "Bonjour le monde & suite" {
		t.Fatalf("texteBrut = %q", obtenu)
	}
	if obtenu := texteBrut("&lt;script&gt;alert(1)&lt;/script&gt;Titre", 0); obtenu != "Titre" {
		t.Fatalf("texteBrut entités = %q", obtenu)
	}
	long := texteBrut(strings.Repeat("mot ", 100), 20)
	if len([]rune(long)) > 21 {
		t.Fatalf("texteBrut borné = %q", long)
	}
}

func TestCleURLNormalisation(t *testing.T) {
	a := cleURL("https://Exemple.fr/article/?utm_source=rss&utm_medium=x&id=3#section")
	b := cleURL("https://exemple.fr/article?id=3")
	if a != b {
		t.Fatalf("cleURL : %q != %q", a, b)
	}
}

func TestSourcesOrigine57(t *testing.T) {
	sources := sourcesActualites()
	if len(sources) != 57 {
		t.Fatalf("%d sources, veux 57", len(sources))
	}
	vues := map[string]bool{}
	for _, s := range sources {
		if vues[s.ID] || vues[s.URL] {
			t.Fatalf("source en double : %s", s.URL)
		}
		vues[s.ID] = true
		vues[s.URL] = true
		if Libelles[s.Sujet] == "" {
			t.Fatalf("sujet inconnu pour %s", s.URL)
		}
		if s.SousSujet != "" && sujetDuSous(s.SousSujet) != s.Sujet {
			t.Fatalf("sous-sujet incohérent pour %s", s.URL)
		}
	}
}

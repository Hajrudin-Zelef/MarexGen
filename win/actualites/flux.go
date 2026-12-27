package actualites

// Lecture des flux RSS 2.0, RSS 1.0 (RDF) et Atom (lot 17, §1) :
// arbre XML générique borné (profondeur, nombre d'éléments), encodages
// UTF-8 / ISO-8859-1 / Windows-1252 convertis à la main (aucune
// dépendance), dates RFC 822 / RFC 3339 et variantes, HTML retiré des
// titres et descriptions (texte brut seulement).

import (
	"bytes"
	"encoding/xml"
	"errors"
	"fmt"
	"html"
	"io"
	"net/url"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"
)

// ── encodages ───────────────────────────────────────────────────────────────

// table1252 : octets 0x80–0x9F de Windows-1252 (les indéfinis → U+FFFD).
var table1252 = [32]rune{
	0x20AC, 0xFFFD, 0x201A, 0x0192, 0x201E, 0x2026, 0x2020, 0x2021,
	0x02C6, 0x2030, 0x0160, 0x2039, 0x0152, 0xFFFD, 0x017D, 0xFFFD,
	0xFFFD, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2013, 0x2014,
	0x02DC, 0x2122, 0x0161, 0x203A, 0x0153, 0xFFFD, 0x017E, 0x0178,
}

// convertirLatin : ISO-8859-1 (windows1252=false) ou Windows-1252 → UTF-8.
func convertirLatin(brut []byte, windows1252 bool) []byte {
	var b bytes.Buffer
	b.Grow(len(brut) + len(brut)/4)
	for _, octet := range brut {
		switch {
		case octet < 0x80:
			b.WriteByte(octet)
		case windows1252 && octet < 0xA0:
			b.WriteRune(table1252[octet-0x80])
		default:
			b.WriteRune(rune(octet))
		}
	}
	return b.Bytes()
}

var reDeclarationXML = regexp.MustCompile(`(?is)^\s*<\?xml[^>]*?encoding\s*=\s*["']([^"']+)["']`)

// normaliserEncodage : rend un corps XML en UTF-8. L'encodage déclaré dans
// le XML gagne, sinon celui de l'en-tête HTTP. Latin/1252 : conversion du
// corps entier et déclaration réécrite en UTF-8 (le décodeur ne voit plus
// que de l'UTF-8, CDATA compris).
func normaliserEncodage(corps []byte, charsetHTTP string) []byte {
	corps = bytes.TrimPrefix(corps, []byte{0xEF, 0xBB, 0xBF}) // BOM UTF-8
	encodage := strings.ToLower(strings.TrimSpace(charsetHTTP))
	if m := reDeclarationXML.FindSubmatch(corps); m != nil {
		encodage = strings.ToLower(strings.TrimSpace(string(m[1])))
	}
	switch encodage {
	case "iso-8859-1", "iso8859-1", "iso88591", "latin1", "iso-8859-15", "iso8859-15", "latin9":
		corps = convertirLatin(corps, false)
	case "windows-1252", "cp1252", "x-cp1252":
		corps = convertirLatin(corps, true)
	default:
		// UTF-8 (ou inconnu) : les octets invalides deviennent U+FFFD,
		// jamais une erreur qui perdrait tout le flux.
		if !utf8.Valid(corps) {
			corps = []byte(strings.ToValidUTF8(string(corps), "�"))
		}
		return corps
	}
	// Déclaration réécrite : le corps est maintenant en UTF-8.
	return reDeclarationXML.ReplaceAll(corps, []byte(`<?xml version="1.0" encoding="UTF-8"`))
}

// charsetDepuisType : charset= d'un Content-Type.
func charsetDepuisType(typeContenu string) string {
	for _, morceau := range strings.Split(typeContenu, ";") {
		morceau = strings.TrimSpace(morceau)
		if strings.HasPrefix(strings.ToLower(morceau), "charset=") {
			return strings.Trim(strings.TrimSpace(morceau[len("charset="):]), `"'`)
		}
	}
	return ""
}

// ── arbre XML générique ─────────────────────────────────────────────────────

type noeudXML struct {
	nom     string // nom local, en minuscules
	espace  string // URI de namespace (ou préfixe si non déclaré)
	attrs   map[string]string
	enfants []*noeudXML
	texte   strings.Builder
}

func (n *noeudXML) attr(nom string) string {
	if n == nil || n.attrs == nil {
		return ""
	}
	return n.attrs[nom]
}

// enfantsNom : enfants directs de ce nom local.
func (n *noeudXML) enfantsNom(nom string) []*noeudXML {
	var sortie []*noeudXML
	for _, e := range n.enfants {
		if e.nom == nom {
			sortie = append(sortie, e)
		}
	}
	return sortie
}

func (n *noeudXML) premier(nom string) *noeudXML {
	for _, e := range n.enfants {
		if e.nom == nom {
			return e
		}
	}
	return nil
}

// texteComplet : texte de l'élément et de ses descendants (CDATA inclus,
// le décodeur le rend comme du texte ordinaire).
func (n *noeudXML) texteComplet() string {
	if n == nil {
		return ""
	}
	var b strings.Builder
	b.WriteString(n.texte.String())
	for _, e := range n.enfants {
		b.WriteString(e.texteComplet())
	}
	return b.String()
}

const (
	profondeurMaxXML = 64
	elementsMaxXML   = 200000
)

// analyserXML : arbre borné ; un flux hostile ou cassé rend une erreur,
// jamais une panique ni une explosion mémoire.
func analyserXML(corps []byte) (*noeudXML, error) {
	decodeur := xml.NewDecoder(bytes.NewReader(corps))
	decodeur.Strict = false
	// Le corps est déjà en UTF-8 (normaliserEncodage) ; tout autre
	// encodage annoncé ici est lu tel quel plutôt que refusé.
	decodeur.CharsetReader = func(_ string, entree io.Reader) (io.Reader, error) {
		return entree, nil
	}
	decodeur.Entity = map[string]string{
		"nbsp": " ", "eacute": "é", "egrave": "è", "agrave": "à",
		"ccedil": "ç", "rsquo": "’", "lsquo": "‘", "rdquo": "”",
		"ldquo": "“", "hellip": "…", "mdash": "—", "ndash": "–",
		"laquo": "«", "raquo": "»", "deg": "°", "euro": "€",
	}
	var pile []*noeudXML
	var racine *noeudXML
	elements := 0
	for {
		jeton, err := decodeur.Token()
		if errors.Is(err, io.EOF) {
			break
		}
		if err != nil {
			if racine != nil && len(pile) == 0 {
				break // queue illisible après la racine : on garde l'arbre
			}
			return nil, fmt.Errorf("XML illisible : %w", err)
		}
		switch t := jeton.(type) {
		case xml.StartElement:
			elements++
			if elements > elementsMaxXML || len(pile) >= profondeurMaxXML {
				return nil, errors.New("XML trop gros ou trop profond")
			}
			noeud := &noeudXML{
				nom:    strings.ToLower(t.Name.Local),
				espace: t.Name.Space,
				attrs:  map[string]string{},
			}
			for _, a := range t.Attr {
				noeud.attrs[strings.ToLower(a.Name.Local)] = a.Value
			}
			if len(pile) > 0 {
				parent := pile[len(pile)-1]
				parent.enfants = append(parent.enfants, noeud)
			} else if racine == nil {
				racine = noeud
			}
			pile = append(pile, noeud)
		case xml.EndElement:
			if len(pile) > 0 {
				pile = pile[:len(pile)-1]
			}
		case xml.CharData:
			if len(pile) > 0 {
				haut := pile[len(pile)-1]
				if haut.texte.Len() < 200000 {
					haut.texte.Write([]byte(t))
				}
			}
		}
	}
	if racine == nil {
		return nil, errors.New("XML sans racine")
	}
	return racine, nil
}

// ── texte brut ──────────────────────────────────────────────────────────────

var (
	reScriptStyle = regexp.MustCompile(`(?is)<(script|style|iframe|object|embed|form)[^>]*>.*?</(script|style|iframe|object|embed|form)\s*>`)
	reBalise      = regexp.MustCompile(`(?s)<[^>]*>`)
	reEspaces     = regexp.MustCompile(`\s+`)
)

// texteBrut : HTML retiré, entités décodées, espaces normalisés, borné.
// Un titre « <script>…</script>Bonjour » devient « Bonjour », affiché en
// texte par l'écran (jamais interprété).
func texteBrut(brut string, maxRunes int) string {
	texte := reScriptStyle.ReplaceAllString(brut, " ")
	texte = reBalise.ReplaceAllString(texte, " ")
	texte = html.UnescapeString(texte)
	// Second passage : les entités peuvent cacher des balises (&lt;b&gt;).
	texte = reScriptStyle.ReplaceAllString(texte, " ")
	texte = reBalise.ReplaceAllString(texte, " ")
	texte = strings.TrimSpace(reEspaces.ReplaceAllString(texte, " "))
	if maxRunes > 0 {
		runes := []rune(texte)
		if len(runes) > maxRunes {
			texte = strings.TrimSpace(string(runes[:maxRunes])) + "…"
		}
	}
	return texte
}

// ── dates ───────────────────────────────────────────────────────────────────

var zonesDate = map[string]string{
	"UT": "+0000", "UTC": "+0000", "GMT": "+0000", "Z": "+0000",
	"CET": "+0100", "CEST": "+0200", "EET": "+0200", "EEST": "+0300",
	"BST": "+0100", "IST": "+0530",
	"EST": "-0500", "EDT": "-0400", "CST": "-0600", "CDT": "-0500",
	"MST": "-0700", "MDT": "-0600", "PST": "-0800", "PDT": "-0700",
	"AKST": "-0900", "AKDT": "-0800", "HST": "-1000",
}

var moisFrancais = []struct{ de, vers string }{
	{"janv.", "Jan"}, {"févr.", "Feb"}, {"fevr.", "Feb"}, {"mars", "Mar"},
	{"avr.", "Apr"}, {"mai", "May"}, {"juin", "Jun"}, {"juil.", "Jul"},
	{"août", "Aug"}, {"aout", "Aug"}, {"sept.", "Sep"}, {"oct.", "Oct"},
	{"nov.", "Nov"}, {"déc.", "Dec"}, {"dec.", "Dec"},
}

var formatsDate = []string{
	time.RFC3339Nano, time.RFC3339,
	time.RFC1123Z, time.RFC1123, time.RFC822Z, time.RFC822,
	"Mon, 2 Jan 2006 15:04:05 -0700", "Mon, 2 Jan 2006 15:04:05 MST",
	"2 Jan 2006 15:04:05 -0700", "2 Jan 2006 15:04:05 MST",
	"Mon, 02 Jan 2006 15:04 -0700", "Mon, 2 Jan 2006 15:04 -0700",
	"2006-01-02T15:04:05", "2006-01-02 15:04:05 -0700",
	"2006-01-02 15:04:05", "2006-01-02",
	// Jour en toutes lettres (lot 17-bis, Artificial Analysis :
	// « December 24, 2026 »). Sans fuseau : UTC, comme les autres.
	"January 2, 2006", "Jan 2, 2006", "2 January 2006",
}

// analyserDate : RFC 822, RFC 3339 et variantes (jour à un chiffre,
// zone nommée, mois français, CDATA déjà déballé par le décodeur).
// Sans fuseau : UTC. Échec : zéro, l'appelant met l'heure du relevé.
func analyserDate(brut string) time.Time {
	texte := strings.TrimSpace(brut)
	if texte == "" {
		return time.Time{}
	}
	for _, m := range moisFrancais {
		texte = strings.ReplaceAll(texte, " "+m.de+" ", " "+m.vers+" ")
	}
	// Zone nommée finale → décalage numérique (Go ne connaît que UTC/local).
	if champs := strings.Fields(texte); len(champs) > 0 {
		dernier := champs[len(champs)-1]
		if decalage, ok := zonesDate[strings.ToUpper(dernier)]; ok {
			texte = strings.TrimSpace(strings.TrimSuffix(texte, dernier)) + " " + decalage
		}
	}
	for _, format := range formatsDate {
		if t, err := time.Parse(format, texte); err == nil {
			return t.UTC()
		}
	}
	return time.Time{}
}

// ── extraction des articles ─────────────────────────────────────────────────

// articleBrut : article tel que lu dans le flux, avant filtre/dédup.
type articleBrut struct {
	titre       string
	auteur      string
	contenu     string
	description string
	lien        string
	date        time.Time
	sansDate    bool     // aucune date dans le flux (correction 15)
	images      []string // candidates, dans l'ordre du brief
}

// resoudre : adresse absolue http(s) depuis une base, "" si inutilisable.
func resoudre(base *url.URL, adresse string) string {
	adresse = strings.TrimSpace(html.UnescapeString(adresse))
	if adresse == "" || strings.HasPrefix(strings.ToLower(adresse), "data:") {
		return ""
	}
	u, err := url.Parse(adresse)
	if err != nil {
		return ""
	}
	if base != nil {
		u = base.ResolveReference(u)
	}
	if !strings.EqualFold(u.Scheme, "http") && !strings.EqualFold(u.Scheme, "https") {
		return ""
	}
	if u.Host == "" || u.User != nil {
		return ""
	}
	return u.String()
}

var reImgHTML = regexp.MustCompile(`(?is)<img[^>]+src\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s>]+))`)

// premiereImageHTML : première <img> d'un contenu HTML.
func premiereImageHTML(contenu string) string {
	m := reImgHTML.FindStringSubmatch(contenu)
	if m == nil {
		return ""
	}
	for _, groupe := range m[1:] {
		if groupe != "" {
			return groupe
		}
	}
	return ""
}

type candidatMedia struct {
	url     string
	largeur int
}

// imagesDeLElement : candidates dans l'ordre du brief — media:content
// (la plus proche de 800 px), media:thumbnail, enclosure image, première
// <img> du contenu. media:group est traversé.
func imagesDeLElement(item *noeudXML, base *url.URL, contenuHTML string) []string {
	var contents, thumbnails []candidatMedia
	var enclosures []string
	var parcourir func(n *noeudXML)
	parcourir = func(n *noeudXML) {
		for _, e := range n.enfants {
			estMedia := strings.Contains(e.espace, "mrss") || strings.Contains(e.espace, "media")
			switch {
			case e.nom == "content" && estMedia:
				adresse := resoudre(base, e.attr("url"))
				typeMedia := strings.ToLower(e.attr("type"))
				medium := strings.ToLower(e.attr("medium"))
				if adresse != "" && (medium == "image" || strings.HasPrefix(typeMedia, "image/") ||
					(medium == "" && typeMedia == "" && extensionImage(adresse))) {
					largeur, _ := strconv.Atoi(e.attr("width"))
					contents = append(contents, candidatMedia{adresse, largeur})
				}
			case e.nom == "thumbnail" && estMedia:
				if adresse := resoudre(base, e.attr("url")); adresse != "" {
					largeur, _ := strconv.Atoi(e.attr("width"))
					thumbnails = append(thumbnails, candidatMedia{adresse, largeur})
				}
			case e.nom == "enclosure":
				adresse := resoudre(base, e.attr("url"))
				if adresse != "" && (strings.HasPrefix(strings.ToLower(e.attr("type")), "image/") ||
					(e.attr("type") == "" && extensionImage(adresse))) {
					enclosures = append(enclosures, adresse)
				}
			case e.nom == "link" && strings.EqualFold(e.attr("rel"), "enclosure"):
				adresse := resoudre(base, e.attr("href"))
				if adresse != "" && strings.HasPrefix(strings.ToLower(e.attr("type")), "image/") {
					enclosures = append(enclosures, adresse)
				}
			case e.nom == "group" && estMedia:
				parcourir(e)
			}
		}
	}
	parcourir(item)

	// media:content : la plus proche de 800 px (sans largeur = en dernier,
	// ordre d'origine conservé entre égales).
	trierProche800 := func(liste []candidatMedia) {
		sort.SliceStable(liste, func(i, j int) bool {
			di, dj := distance800(liste[i].largeur), distance800(liste[j].largeur)
			return di < dj
		})
	}
	trierProche800(contents)
	trierProche800(thumbnails)

	var sortie []string
	vues := map[string]bool{}
	ajouter := func(adresse string) {
		if adresse == "" || vues[adresse] || estSVG(adresse) {
			return
		}
		vues[adresse] = true
		sortie = append(sortie, adresse)
	}
	for _, c := range contents {
		ajouter(c.url)
	}
	for _, c := range thumbnails {
		ajouter(c.url)
	}
	for _, e := range enclosures {
		ajouter(e)
	}
	ajouter(resoudre(base, premiereImageHTML(contenuHTML)))
	return sortie
}

func distance800(largeur int) int {
	if largeur <= 0 {
		return 1 << 30
	}
	d := largeur - 800
	if d < 0 {
		return -d
	}
	return d
}

func extensionImage(adresse string) bool {
	u, err := url.Parse(adresse)
	if err != nil {
		return false
	}
	chemin := strings.ToLower(u.Path)
	for _, ext := range []string{".jpg", ".jpeg", ".png", ".gif", ".webp"} {
		if strings.HasSuffix(chemin, ext) {
			return true
		}
	}
	return false
}

func estSVG(adresse string) bool {
	u, err := url.Parse(adresse)
	return err == nil && strings.HasSuffix(strings.ToLower(u.Path), ".svg")
}

// lireFlux : articles d'un flux (RSS 2.0, RSS 1.0, Atom) + titre du flux.
// base = adresse finale du flux (après redirections) pour les liens
// relatifs. Les articles sans titre ou sans lien http(s) sont écartés.
func lireFlux(corps []byte, charsetHTTP, adresseFlux string) ([]articleBrut, string, error) {
	racine, err := analyserXML(normaliserEncodage(corps, charsetHTTP))
	if err != nil {
		return nil, "", err
	}
	base, _ := url.Parse(adresseFlux)
	var items []*noeudXML
	titreFlux := ""
	switch racine.nom {
	case "rss": // RSS 2.0 : rss > channel > item
		canal := racine.premier("channel")
		if canal == nil {
			return nil, "", errors.New("flux RSS sans canal")
		}
		titreFlux = texteBrut(canal.premier("title").texteComplet(), 120)
		items = canal.enfantsNom("item")
	case "rdf": // RSS 1.0 : rdf:RDF > item (channel à côté)
		if canal := racine.premier("channel"); canal != nil {
			titreFlux = texteBrut(canal.premier("title").texteComplet(), 120)
		}
		items = racine.enfantsNom("item")
	case "feed": // Atom : feed > entry
		titreFlux = texteBrut(racine.premier("title").texteComplet(), 120)
		items = racine.enfantsNom("entry")
	default:
		return nil, "", fmt.Errorf("format de flux inconnu (%s)", racine.nom)
	}

	articles := make([]articleBrut, 0, len(items))
	for _, item := range items {
		article := articleBrut{
			titre: texteBrut(item.premier("title").texteComplet(), 300),
		}
		// Lien : <link> texte (RSS) ou <link rel="alternate"> (Atom),
		// sinon guid permalien.
		for _, lien := range item.enfantsNom("link") {
			rel := strings.ToLower(lien.attr("rel"))
			if href := lien.attr("href"); href != "" {
				if rel == "" || rel == "alternate" {
					article.lien = resoudre(base, href)
					if article.lien != "" {
						break
					}
				}
			} else if texte := strings.TrimSpace(lien.texteComplet()); texte != "" {
				article.lien = resoudre(base, texte)
				if article.lien != "" {
					break
				}
			}
		}
		if article.lien == "" {
			if guid := item.premier("guid"); guid != nil &&
				!strings.EqualFold(guid.attr("ispermalink"), "false") {
				article.lien = resoudre(base, strings.TrimSpace(guid.texteComplet()))
			}
		}
		if article.titre == "" || article.lien == "" {
			continue
		}
		// Description : description / summary, sinon début du contenu.
		description := ""
		for _, nom := range []string{"description", "summary"} {
			if d := item.premier(nom); d != nil {
				description = d.texteComplet()
				break
			}
		}
		contenu := ""
		for _, e := range item.enfants {
			// content:encoded (RSS) ou content (Atom).
			if e.nom == "encoded" || e.nom == "content" && !strings.Contains(e.espace, "mrss") {
				contenu = e.texteComplet()
				break
			}
		}
		if description == "" {
			description = contenu
		}
		article.description = texteBrut(description, 500)
		if len(contenu) > 300000 {
			contenu = "" // coupé, il passerait pour complet : la page sera lue
		}
		article.contenu = contenu
		for _, nom := range []string{"creator", "author"} {
			if a := item.premier(nom); a != nil {
				nomAuteur := texteBrut(a.texteComplet(), 120)
				// Atom : <author><name>…</name></author>.
				if n := a.premier("name"); n != nil {
					nomAuteur = texteBrut(n.texteComplet(), 120)
				}
				if nomAuteur != "" && !strings.Contains(nomAuteur, "@") {
					article.auteur = nomAuteur
					break
				}
			}
		}
		// Date : pubDate / dc:date / published / updated.
		for _, nom := range []string{"pubdate", "date", "published", "updated"} {
			if d := item.premier(nom); d != nil {
				if t := analyserDate(d.texteComplet()); !t.IsZero() {
					article.date = t
					break
				}
			}
		}
		article.images = imagesDeLElement(item, base, contenu+" "+description)
		articles = append(articles, article)
	}
	return articles, titreFlux, nil
}

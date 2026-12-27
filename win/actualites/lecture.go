package actualites

// Lecture d'un article dans l'appli : Go télécharge la page avec le
// client sûr, n'en garde que l'article et rend une liste de blocs
// (type + texte). Aucun HTML du site ne part vers l'écran.

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"

	"golang.org/x/net/html"

	"marexgen/win/fichiers"
	"marexgen/win/systeme"
)

const (
	lectureArticlesMax = 50
	lectureCacheMax    = 50 << 20
	taillePageLecture  = 4 << 20
	texteLectureMin    = 500
	// versionLecture : gardés avec une version plus ancienne, les
	// articles sont relus une fois pour prendre la nouvelle présentation.
	versionLecture = 2
)

// SegmentLecture : morceau de texte, lien éventuel (http/https seul).
type SegmentLecture struct {
	Texte    string `json:"texte"`
	Lien     string `json:"lien,omitempty"`
	Fort     bool   `json:"fort,omitempty"`
	Italique bool   `json:"italique,omitempty"`
	Code     bool   `json:"code,omitempty"`
}

func (s SegmentLecture) memeStyle(t SegmentLecture) bool {
	return s.Lien == t.Lien && s.Fort == t.Fort && s.Italique == t.Italique && s.Code == t.Code
}

// BlocLecture : un bloc affiché. AdresseImage reste côté Go : l'écran
// demande l'image par son identifiant quand elle devient visible.
type BlocLecture struct {
	Type         string             `json:"type"` // titre|paragraphe|liste|citation|code|tableau|image
	Texte        string             `json:"texte,omitempty"`
	Niveau       int                `json:"niveau,omitempty"`
	Segments     []SegmentLecture   `json:"segments,omitempty"`
	Elements     [][]SegmentLecture `json:"elements,omitempty"`
	Numerotee    bool               `json:"numerotee,omitempty"` // liste 1, 2, 3
	Lignes       [][]string         `json:"lignes,omitempty"`
	ImageID      string             `json:"imageId,omitempty"`
	AdresseImage string             `json:"adresseImage,omitempty"`
	Alt          string             `json:"alt,omitempty"`
}

// ArticleLecture : article prêt à lire (ou message simple si le site
// ne permet pas la lecture ici).
type ArticleLecture struct {
	ID           string        `json:"id"`
	Titre        string        `json:"titre"`
	Source       string        `json:"source"`
	Auteur       string        `json:"auteur,omitempty"`
	Date         time.Time     `json:"date"`
	URL          string        `json:"url"`
	Description  string        `json:"description,omitempty"`
	Image        string        `json:"image,omitempty"` // adresse locale, posée par l'app
	ImageFichier string        `json:"-"`
	ImageType    string        `json:"-"`
	EN           bool          `json:"en,omitempty"`
	Langue       string        `json:"langue,omitempty"`
	Statut       string        `json:"statut"` // complet|partiel|non-disponible
	Message      string        `json:"message,omitempty"`
	TempsMinutes int           `json:"tempsMinutes,omitempty"`
	Blocs        []BlocLecture `json:"blocs"`
	Traduction   []BlocLecture `json:"traduction,omitempty"`
	// TraductionJusqua : nombre de blocs déjà traduits quand la
	// traduction a été arrêtée avant la fin ; 0 = finie.
	TraductionJusqua int       `json:"traductionJusqua,omitempty"`
	OuvertLe         time.Time `json:"ouvertLe"`
	Version          int       `json:"version,omitempty"` // mise en forme du texte gardé
	AGarder          bool      `json:"-"`                 // à écrire dans le corpus
	Sujet            string    `json:"sujet,omitempty"`
}

func idImageLecture(adresse string) string {
	somme := sha256.Sum256([]byte(adresse))
	return hex.EncodeToString(somme[:12])
}

var motsRetires = []string{
	"menu", "nav", "sidebar", "footer", "header", "cookie", "consent",
	"publicite", "pub", "ad", "ads", "advert", "advertisement", "promo",
	"newsletter", "comment", "comments", "commentaire", "commentaires",
	"related", "recommande", "recommandes", "recommended", "share",
	"sharing", "partage", "social", "popup", "modal", "paywall",
	"abonnement", "subscribe", "breadcrumb", "breadcrumbs", "ariane",
	"toolbar", "pagination", "banner", "bandeau", "navigation", "cookies",
}

// motRetire : comparaison par mot entier (« content-with-sidebar »,
// « no-header » ou « unavailable » ne sont pas des menus).
func motRetire(classes string) bool {
	avant := ""
	for _, mot := range strings.FieldsFunc(classes, func(r rune) bool {
		return !unicode.IsLetter(r) && !unicode.IsDigit(r)
	}) {
		nie := avant == "has" || avant == "with" || avant == "no" ||
			avant == "without" || avant == "avec" || avant == "sans"
		avant = mot
		if nie {
			continue
		}
		for _, m := range motsRetires {
			if mot == m {
				return true
			}
		}
	}
	return false
}

func attribut(n *html.Node, nom string) string {
	for _, a := range n.Attr {
		if strings.EqualFold(a.Key, nom) {
			return a.Val
		}
	}
	return ""
}

func classeID(n *html.Node) string {
	return strings.ToLower(attribut(n, "class") + " " + attribut(n, "id") + " " + attribut(n, "role"))
}

func noeudRetire(n *html.Node) bool {
	switch n.Data {
	case "script", "style", "iframe", "form", "noscript", "button", "select",
		"textarea", "input", "svg", "nav", "header", "footer", "aside",
		"object", "embed", "video", "audio", "canvas", "map":
		return true
	}
	// La page entière et l'article ne sont jamais un menu, quelles que
	// soient leurs classes (« has-sidebar », « comments-open »…).
	switch n.Data {
	case "html", "body", "main", "article":
	default:
		if motRetire(classeID(n)) {
			return true
		}
	}
	if strings.EqualFold(attribut(n, "aria-hidden"), "true") {
		return true
	}
	style := strings.ReplaceAll(strings.ToLower(attribut(n, "style")), " ", "")
	return strings.Contains(style, "display:none") || strings.Contains(style, "visibility:hidden")
}

func texteNoeud(n *html.Node) string {
	var b strings.Builder
	var marcher func(*html.Node)
	marcher = func(x *html.Node) {
		if x.Type == html.TextNode {
			b.WriteString(x.Data)
			b.WriteByte(' ')
		}
		if x.Type == html.ElementNode && noeudRetire(x) {
			return
		}
		for c := x.FirstChild; c != nil; c = c.NextSibling {
			marcher(c)
		}
	}
	marcher(n)
	return strings.Join(strings.Fields(b.String()), " ")
}

func longueurLiens(n *html.Node) int {
	total := 0
	var marcher func(*html.Node)
	marcher = func(x *html.Node) {
		if x.Type == html.ElementNode && x.Data == "a" {
			total += utf8.RuneCountInString(texteNoeud(x))
			return
		}
		for c := x.FirstChild; c != nil; c = c.NextSibling {
			marcher(c)
		}
	}
	marcher(n)
	return total
}

// candidatArticle : le nœud qui contient le plus de paragraphes, en
// pénalisant les zones pleines de liens (menus, listes d'articles).
func candidatArticle(racine *html.Node) *html.Node {
	var meilleur *html.Node
	meilleurScore := 0
	var marcher func(*html.Node)
	marcher = func(n *html.Node) {
		if n.Type == html.ElementNode {
			if noeudRetire(n) && n != racine {
				return
			}
			if n.Data == "article" || n.Data == "main" || n.Data == "div" ||
				n.Data == "section" || strings.Contains(strings.ToLower(attribut(n, "itemprop")), "articlebody") {
				score := 0
				var paras func(*html.Node)
				paras = func(x *html.Node) {
					if x.Type == html.ElementNode && (x.Data == "p" || x.Data == "li" || x.Data == "blockquote") {
						l := utf8.RuneCountInString(texteNoeud(x))
						if l >= 40 {
							score += l
						}
					}
					for c := x.FirstChild; c != nil; c = c.NextSibling {
						if c.Type != html.ElementNode || !noeudRetire(c) {
							paras(c)
						}
					}
				}
				paras(n)
				score -= longueurLiens(n) * 2
				if n.Data == "article" || strings.Contains(strings.ToLower(attribut(n, "itemprop")), "articlebody") {
					score = score * 3 / 2
				}
				ci := classeID(n)
				if strings.Contains(ci, "article") || strings.Contains(ci, "content") ||
					strings.Contains(ci, "post") || strings.Contains(ci, "entry") {
					score = score * 5 / 4
				}
				if score > meilleurScore {
					meilleurScore = score
					meilleur = n
				}
			}
		}
		for c := n.FirstChild; c != nil; c = c.NextSibling {
			marcher(c)
		}
	}
	marcher(racine)
	if meilleur == nil {
		return racine
	}
	return meilleur
}

func segmentsDe(n *html.Node, base *url.URL) []SegmentLecture {
	var segments []SegmentLecture
	// Espaces du site gardés tels quels (un seul à la fois) : « l'eau »
	// et « lien, suite » ne sont pas coupés par une balise.
	ajouter := func(texte string, style SegmentLecture) {
		texte = reBlancsLecture.ReplaceAllString(texte, " ")
		if len(segments) == 0 || strings.HasSuffix(segments[len(segments)-1].Texte, " ") {
			texte = strings.TrimPrefix(texte, " ")
		}
		if texte == "" {
			return
		}
		if len(segments) > 0 && (segments[len(segments)-1].memeStyle(style) || texte == " ") {
			segments[len(segments)-1].Texte += texte
			return
		}
		style.Texte = texte
		segments = append(segments, style)
	}
	var marcher func(*html.Node, SegmentLecture)
	marcher = func(x *html.Node, style SegmentLecture) {
		if x.Type == html.TextNode {
			ajouter(x.Data, style)
			return
		}
		if x.Type != html.ElementNode {
			return
		}
		if noeudRetire(x) || x.Data == "img" {
			return
		}
		switch x.Data {
		case "strong", "b":
			style.Fort = true
		case "em", "i", "cite":
			style.Italique = true
		case "code", "kbd", "samp":
			style.Code = true
		case "a":
			style.Lien = ""
			if href := strings.TrimSpace(attribut(x, "href")); href != "" {
				if u, err := base.Parse(href); err == nil &&
					(u.Scheme == "http" || u.Scheme == "https") && u.User == nil {
					style.Lien = u.String()
				}
			}
		}
		if x.Data == "br" {
			ajouter(" ", style)
			return
		}
		if baliseBloc[x.Data] {
			ajouter(" ", style)
		}
		for c := x.FirstChild; c != nil; c = c.NextSibling {
			marcher(c, style)
		}
	}
	marcher(n, SegmentLecture{})
	if i := len(segments) - 1; i >= 0 {
		segments[i].Texte = strings.TrimSuffix(segments[i].Texte, " ")
		if segments[i].Texte == "" {
			segments = segments[:i]
		}
	}
	return segments
}

var reBlancsLecture = regexp.MustCompile(`[\s\x{00a0}]+`)

var baliseBloc = map[string]bool{
	"p": true, "div": true, "li": true, "ul": true, "ol": true, "section": true,
	"article": true, "main": true, "figure": true, "figcaption": true,
	"table": true, "blockquote": true, "pre": true, "h1": true, "h2": true,
	"h3": true, "h4": true, "h5": true, "h6": true, "dl": true, "dt": true,
	"dd": true, "hr": true, "details": true, "summary": true, "center": true,
	"img": true, "picture": true, "body": true, "html": true, "head": true,
}

// texteCode : texte exact d'un bloc de code, lignes et retraits gardés.
func texteCode(n *html.Node) string {
	var b strings.Builder
	var marcher func(*html.Node)
	marcher = func(x *html.Node) {
		if x.Type == html.TextNode {
			b.WriteString(x.Data)
		} else if x.Type == html.ElementNode && x.Data == "br" {
			b.WriteByte('\n')
		}
		for c := x.FirstChild; c != nil; c = c.NextSibling {
			marcher(c)
		}
	}
	marcher(n)
	return strings.Trim(b.String(), "\r\n")
}

func texteSegments(segments []SegmentLecture) string {
	parties := make([]string, 0, len(segments))
	for _, s := range segments {
		parties = append(parties, s.Texte)
	}
	return strings.Join(parties, "")
}

var reSrcset = regexp.MustCompile(`,\s+`)

// imageAdaptee : la plus petite version encore nette pour la page, le
// site n'envoie alors que ce qu'il faut. "" si les largeurs sont inconnues.
func imageAdaptee(srcset string) string {
	choix, largeurChoix := "", 0
	for _, candidat := range reSrcset.Split(srcset, -1) {
		mots := strings.Fields(strings.Trim(candidat, ", "))
		var largeur int
		if len(mots) != 2 || strings.HasPrefix(mots[0], "data:") {
			continue
		}
		if _, err := fmt.Sscanf(mots[1], "%dw", &largeur); err != nil || largeur < 700 {
			continue
		}
		if choix == "" || largeur < largeurChoix {
			choix, largeurChoix = mots[0], largeur
		}
	}
	return choix
}

func imageDe(n *html.Node, base *url.URL) (string, string) {
	adresse := imageAdaptee(attribut(n, "srcset") + ", " + attribut(n, "data-srcset"))
	for _, nom := range []string{"src", "data-src", "data-lazy-src", "data-original"} {
		if adresse != "" {
			break
		}
		if v := strings.TrimSpace(attribut(n, nom)); v != "" && !strings.HasPrefix(v, "data:") {
			adresse = v
			break
		}
	}
	if adresse == "" {
		if srcset := attribut(n, "srcset"); srcset != "" {
			premier := strings.Fields(strings.Split(srcset, ",")[0])
			if len(premier) > 0 {
				adresse = premier[0]
			}
		}
	}
	if adresse == "" {
		return "", ""
	}
	u, err := base.Parse(adresse)
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") || u.User != nil {
		return "", ""
	}
	// Petites icônes et pixels de suivi écartés quand la taille est dite.
	for _, nom := range []string{"width", "height"} {
		var v int
		if _, err := fmt.Sscanf(attribut(n, nom), "%d", &v); err == nil && v > 0 && v < 80 {
			return "", ""
		}
	}
	return u.String(), strings.Join(strings.Fields(attribut(n, "alt")), " ")
}

func blocsDepuis(racine *html.Node, base *url.URL) []BlocLecture {
	var blocs []BlocLecture
	imagesVues := map[string]bool{}
	ajouterTexte := func(typeBloc string, n *html.Node, niveau int) {
		segments := segmentsDe(n, base)
		texte := texteSegments(segments)
		if utf8.RuneCountInString(texte) < 2 || fichiers.EstContenuInterdit(texte) {
			return
		}
		if len(blocs) > 0 && blocs[len(blocs)-1].Texte == texte {
			return
		}
		blocs = append(blocs, BlocLecture{Type: typeBloc, Texte: texte, Niveau: niveau, Segments: segments})
	}
	var marcher func(*html.Node)
	marcher = func(n *html.Node) {
		if n.Type != html.ElementNode {
			for c := n.FirstChild; c != nil; c = c.NextSibling {
				marcher(c)
			}
			return
		}
		if noeudRetire(n) {
			return
		}
		switch n.Data {
		case "h1", "h2", "h3", "h4", "h5", "h6":
			niveau := int(n.Data[1] - '0')
			ajouterTexte("titre", n, niveau)
			return
		case "p":
			// Un paragraphe qui ne contient qu'une image devient image.
			ajouterTexte("paragraphe", n, 0)
			var images func(*html.Node)
			images = func(x *html.Node) {
				for c := x.FirstChild; c != nil; c = c.NextSibling {
					if c.Type != html.ElementNode || noeudRetire(c) {
						continue
					}
					if c.Data == "img" {
						marcher(c)
					} else {
						images(c)
					}
				}
			}
			images(n)
			return
		case "figcaption", "head", "title":
			return
		case "blockquote":
			ajouterTexte("citation", n, 0)
			return
		case "pre":
			texte := texteCode(n)
			if strings.TrimSpace(texte) != "" && !fichiers.EstContenuInterdit(texte) {
				blocs = append(blocs, BlocLecture{Type: "code", Texte: texte})
			}
			return
		case "ul", "ol":
			var elements [][]SegmentLecture
			for c := n.FirstChild; c != nil; c = c.NextSibling {
				if c.Type == html.ElementNode && c.Data == "li" && !noeudRetire(c) {
					segments := segmentsDe(c, base)
					if texte := texteSegments(segments); texte != "" && !fichiers.EstContenuInterdit(texte) {
						elements = append(elements, segments)
					}
				}
			}
			if len(elements) > 0 {
				blocs = append(blocs, BlocLecture{Type: "liste", Elements: elements, Numerotee: n.Data == "ol"})
			}
			return
		case "table":
			var lignes [][]string
			var lignesNoeud func(*html.Node)
			lignesNoeud = func(x *html.Node) {
				if x.Type == html.ElementNode && x.Data == "tr" {
					var cellules []string
					for c := x.FirstChild; c != nil; c = c.NextSibling {
						if c.Type == html.ElementNode && (c.Data == "td" || c.Data == "th") {
							cellules = append(cellules, texteNoeud(c))
						}
					}
					if len(cellules) > 0 {
						lignes = append(lignes, cellules)
					}
					return
				}
				for c := x.FirstChild; c != nil; c = c.NextSibling {
					lignesNoeud(c)
				}
			}
			lignesNoeud(n)
			if len(lignes) > 0 && len(lignes) <= 60 {
				blocs = append(blocs, BlocLecture{Type: "tableau", Lignes: lignes})
			}
			return
		case "img":
			adresse, alt := imageDe(n, base)
			if adresse != "" && !imagesVues[adresse] && len(imagesVues) < 20 {
				imagesVues[adresse] = true
				blocs = append(blocs, BlocLecture{
					Type: "image", ImageID: idImageLecture(adresse),
					AdresseImage: adresse, Alt: alt,
				})
			}
			return
		}
		// Texte posé directement dans un cadre, sans <p> : gardé aussi,
		// sinon un article incomplet passerait pour complet.
		ligne := &html.Node{Type: html.ElementNode, Data: "span"}
		vider := func() {
			if ligne.FirstChild != nil {
				ajouterTexte("paragraphe", ligne, 0)
				ligne = &html.Node{Type: html.ElementNode, Data: "span"}
			}
		}
		for c := n.FirstChild; c != nil; c = c.NextSibling {
			if c.Type == html.TextNode || c.Type == html.ElementNode &&
				!noeudRetire(c) && !contientBloc(c) && c.Data != "br" {
				ligne.AppendChild(copieNoeud(c))
				continue
			}
			vider()
			marcher(c)
		}
		vider()
	}
	marcher(racine)
	return blocs
}

// sansEtiquettes : lignes de mots-clés ou de partage (rien que des liens)
// avant et après l'article.
func sansEtiquettes(blocs []BlocLecture) []BlocLecture {
	etiquettes := func(b BlocLecture) bool {
		segments := b.Segments
		if b.Type == "liste" {
			for _, e := range b.Elements {
				segments = append(append([]SegmentLecture{}, segments...), e...)
			}
		} else if b.Type != "paragraphe" {
			return false
		}
		total, liens := 0, 0
		for _, s := range segments {
			n := utf8.RuneCountInString(strings.Trim(s.Texte, " ,;|·•/#-:"))
			total += n
			if s.Lien != "" {
				liens += n
			}
		}
		return total > 0 && total <= 160 && liens*10 >= total*8
	}
	for len(blocs) > 1 && etiquettes(blocs[0]) {
		blocs = blocs[1:]
	}
	for len(blocs) > 1 && etiquettes(blocs[len(blocs)-1]) {
		blocs = blocs[:len(blocs)-1]
	}
	return blocs
}

func contientBloc(n *html.Node) bool {
	if n.Type != html.ElementNode {
		return false
	}
	if baliseBloc[n.Data] {
		return true
	}
	for c := n.FirstChild; c != nil; c = c.NextSibling {
		if contientBloc(c) {
			return true
		}
	}
	return false
}

func copieNoeud(n *html.Node) *html.Node {
	copie := &html.Node{Type: n.Type, DataAtom: n.DataAtom, Data: n.Data, Attr: n.Attr}
	for c := n.FirstChild; c != nil; c = c.NextSibling {
		copie.AppendChild(copieNoeud(c))
	}
	return copie
}

func longueurBlocs(blocs []BlocLecture) int {
	total := 0
	for _, b := range blocs {
		total += utf8.RuneCountInString(b.Texte)
		for _, e := range b.Elements {
			total += utf8.RuneCountInString(texteSegments(e))
		}
		for _, ligne := range b.Lignes {
			for _, cellule := range ligne {
				total += utf8.RuneCountInString(cellule)
			}
		}
	}
	return total
}

var reTronque = regexp.MustCompile(`(?i)(\[\s*(?:\.\.\.|…)\s*\]|lire la suite|read more|continue reading|article réservé|réservé aux abonnés|subscribers only|sign in to continue|connectez-vous pour lire)`)

var rePayant = regexp.MustCompile(`(?i)"isAccessibleForFree"\s*:\s*"?false`)

// estTronque : « lire la suite » ou « […] » en fin de texte seulement.
// Un article complet peut citer ces mots au milieu.
func estTronque(blocs []BlocLecture) bool {
	debut := len(blocs) - 3
	if debut < 0 {
		debut = 0
	}
	for _, b := range blocs[debut:] {
		if utf8.RuneCountInString(b.Texte) <= 160 && reTronque.MatchString(b.Texte) {
			return true
		}
	}
	for i := len(blocs) - 1; i >= 0; i-- {
		if texte := strings.TrimSpace(blocs[i].Texte); texte != "" {
			for _, fin := range []string{"[…]", "[...]", "[ … ]", "…", "..."} {
				if strings.HasSuffix(texte, fin) {
					return true
				}
			}
			break
		}
	}
	return false
}

func metas(racine *html.Node) map[string]string {
	sortie := map[string]string{}
	var marcher func(*html.Node)
	marcher = func(n *html.Node) {
		if n.Type == html.ElementNode && n.Data == "meta" {
			cle := strings.ToLower(firstNonEmpty(attribut(n, "property"), attribut(n, "name"), attribut(n, "itemprop")))
			if cle != "" && sortie[cle] == "" {
				sortie[cle] = strings.TrimSpace(attribut(n, "content"))
			}
		}
		if n.Type == html.ElementNode && n.Data == "html" && sortie["lang"] == "" {
			sortie["lang"] = strings.ToLower(attribut(n, "lang"))
		}
		for c := n.FirstChild; c != nil; c = c.NextSibling {
			marcher(c)
		}
	}
	marcher(racine)
	return sortie
}

func firstNonEmpty(valeurs ...string) string {
	for _, v := range valeurs {
		if strings.TrimSpace(v) != "" {
			return v
		}
	}
	return ""
}

// extraireArticle : page HTML (ou fragment du flux) → blocs + statut.
// Jamais de texte coupé présenté comme complet.
func extraireArticle(corps []byte, adresse string) ([]BlocLecture, string, string, string) {
	base, err := url.Parse(adresse)
	if err != nil {
		return nil, "non-disponible", "", ""
	}
	doc, err := html.Parse(bytes.NewReader(corps))
	if err != nil {
		return nil, "non-disponible", "", ""
	}
	m := metas(doc)
	auteur := firstNonEmpty(m["author"], m["article:author"], m["dc.creator"], m["twitter:creator"])
	langue := m["lang"]
	if i := strings.IndexAny(langue, "-_"); i > 0 {
		langue = langue[:i]
	}
	blocs := blocsDepuis(candidatArticle(doc), base)
	longueur := longueurBlocs(blocs)
	payant := strings.EqualFold(m["isaccessibleforfree"], "false") ||
		rePayant.Match(corps)
	tronque := estTronque(blocs) || payant
	blocs = sansEtiquettes(blocs)
	if longueur < texteLectureMin {
		return nil, "non-disponible", auteur, langue
	}
	if tronque {
		return blocs, "partiel", auteur, langue
	}
	return blocs, "complet", auteur, langue
}

func (m *Moteur) dossierLecture() string {
	return filepath.Join(m.dossier, "lecture")
}

func (m *Moteur) cheminLecture(id string) string {
	return filepath.Join(m.dossierLecture(), filepath.Base(id)+".json")
}

func (m *Moteur) lireCacheLecture(id string) (ArticleLecture, bool) {
	brut, err := os.ReadFile(m.cheminLecture(id))
	if err != nil {
		return ArticleLecture{}, false
	}
	var article ArticleLecture
	if json.Unmarshal(brut, &article) != nil || article.ID != id {
		return ArticleLecture{}, false
	}
	return article, true
}

func (m *Moteur) ecrireCacheLecture(article ArticleLecture) {
	m.ecrireArticleCache(article)
	m.bornerCacheLecture()
}

func (m *Moteur) ecrireArticleCache(article ArticleLecture) {
	if err := os.MkdirAll(m.dossierLecture(), 0o755); err != nil {
		return
	}
	brut, err := json.Marshal(article)
	if err != nil {
		return
	}
	_ = systeme.EcrireAtomique(m.cheminLecture(article.ID), brut)
}

// bornerCacheLecture : 50 articles et 50 Mo (fichiers + images citées),
// le plus ancien part en premier.
func (m *Moteur) bornerCacheLecture() {
	entrees, err := os.ReadDir(m.dossierLecture())
	if err != nil {
		return
	}
	type entree struct {
		chemin string
		taille int64
		date   time.Time
	}
	var liste []entree
	var total int64
	for _, e := range entrees {
		if e.IsDir() || !strings.HasSuffix(e.Name(), ".json") {
			continue
		}
		info, err := e.Info()
		if err != nil {
			continue
		}
		taille := info.Size()
		if brut, err := os.ReadFile(filepath.Join(m.dossierLecture(), e.Name())); err == nil {
			var article ArticleLecture
			if json.Unmarshal(brut, &article) == nil {
				for _, b := range article.Blocs {
					if b.AdresseImage != "" {
						somme := sha256.Sum256([]byte(b.AdresseImage))
						for _, ext := range []string{".jpg", ".png", ".gif", ".webp"} {
							if st, err := os.Stat(filepath.Join(m.dossier, "images", hex.EncodeToString(somme[:16])+ext)); err == nil {
								taille += st.Size()
							}
						}
					}
				}
			}
		}
		liste = append(liste, entree{filepath.Join(m.dossierLecture(), e.Name()), taille, info.ModTime()})
		total += taille
	}
	sort.Slice(liste, func(i, j int) bool { return liste[i].date.Before(liste[j].date) })
	for len(liste) > lectureArticlesMax || total > lectureCacheMax {
		if len(liste) == 0 {
			break
		}
		ancien := liste[0]
		liste = liste[1:]
		if os.Remove(ancien.chemin) == nil {
			total -= ancien.taille
		} else {
			break
		}
	}
}

// ArticleParID : copie de l'article du flux (pour l'app).
func (m *Moteur) ArticleParID(id string) (Article, bool) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.charger()
	for _, a := range m.etat.Articles {
		if a.ID == id {
			a.Ouvert = m.etat.Ouverts[id]
			return a, true
		}
	}
	return Article{}, false
}

// LireArticle : ouvre l'article dans l'appli. Cache d'abord (relire
// sans internet), sinon flux complet, sinon téléchargement sûr.
// Marque ouvert et note le lien du jour dans tous les cas.
func (m *Moteur) LireArticle(ctx context.Context, id string) ArticleLecture {
	article, ok := m.ArticleParID(id)
	if !ok {
		return ArticleLecture{ID: id, Statut: "non-disponible",
			Message: "Ce site ne permet pas la lecture ici.", Blocs: []BlocLecture{}}
	}
	m.MarquerOuvert(id)
	ancien, dejaLu := m.lireCacheLecture(id)
	dejaLu = dejaLu && ancien.Statut != "non-disponible"
	rendreCache := func(cache ArticleLecture) ArticleLecture {
		cache.ImageFichier, cache.ImageType = article.ImageFichier, article.ImageType
		cache.OuvertLe = m.maintenant()
		m.ecrireArticleCache(cache)
		m.noterLienDuJour(cache, article)
		return cache
	}
	if dejaLu && (ancien.Version == versionLecture || len(ancien.Traduction) > 0) {
		return rendreCache(ancien)
	}
	lecture := ArticleLecture{
		ID: id, Titre: article.Titre, Source: article.Source,
		Auteur: article.Auteur, Date: article.Date, URL: article.URL,
		Description: article.Description, EN: article.EN,
		ImageFichier: article.ImageFichier, ImageType: article.ImageType,
		OuvertLe: m.maintenant(), Version: versionLecture, Sujet: firstNonEmpty(article.SousSujet, article.Sujet),
		Blocs: []BlocLecture{},
	}
	if article.EN {
		lecture.Langue = "en"
	}
	// Flux complet : aucun téléchargement.
	if utf8.RuneCountInString(article.ContenuFlux) >= 1500 {
		blocs, statut, auteur, langue := extraireArticle([]byte(article.ContenuFlux), article.URL)
		// Résumé long ou coupé dans le flux : la page est lue à la place.
		if statut == "complet" && longueurBlocs(blocs) >= 1500 {
			lecture.Blocs, lecture.Statut = blocs, statut
			if lecture.Auteur == "" {
				lecture.Auteur = auteur
			}
			if langue != "" {
				lecture.Langue = langue
			}
		}
	}
	if lecture.Statut == "" {
		ctx, annuler := m.contexteLie(ctx)
		defer annuler()
		ctxPage, annulerPage := context.WithTimeout(ctx, 15*time.Second)
		defer annulerPage()
		rep, err := m.client.obtenir(ctxPage, article.URL, map[string]string{
			"Accept": "text/html,application/xhtml+xml,*/*;q=0.5",
		}, taillePageLecture, false)
		if err == nil && rep.Statut == http.StatusOK {
			corps := normaliserEncodage(rep.Corps, charsetDepuisType(rep.Entetes.Get("Content-Type")))
			blocs, statut, auteur, langue := extraireArticle(corps, rep.URLFinale)
			lecture.Blocs, lecture.Statut = blocs, statut
			if lecture.Auteur == "" {
				lecture.Auteur = auteur
			}
			if langue != "" {
				lecture.Langue = langue
			}
			// Adresse finale pour les liens du jour, sauf page illisible :
			// ce peut être une page de connexion ou de cookies.
			if statut != "non-disponible" {
				lecture.URL = rep.URLFinale
			}
		} else {
			lecture.Statut = "non-disponible"
			if err != nil {
				lecture.Message = "Pas de réponse du site pour le moment."
			}
		}
	}
	if dejaLu && lecture.Statut != "complet" {
		return rendreCache(ancien) // site muet : la version gardée reste lisible
	}
	if lecture.Blocs == nil {
		lecture.Blocs = []BlocLecture{}
	}
	switch lecture.Statut {
	case "non-disponible":
		if lecture.Message == "" {
			lecture.Message = "Ce site ne permet pas la lecture ici."
		}
		lecture.Blocs = []BlocLecture{}
	case "partiel":
		lecture.Message = "Le texte est coupé sur ce site. La suite est dans le navigateur."
	}
	// Le titre est déjà en haut de la page de lecture.
	if len(lecture.Blocs) > 1 && lecture.Blocs[0].Type == "titre" &&
		strings.EqualFold(lecture.Blocs[0].Texte, strings.TrimSpace(lecture.Titre)) {
		lecture.Blocs = lecture.Blocs[1:]
	}
	mots := longueurBlocs(lecture.Blocs) / 6
	lecture.TempsMinutes = (mots + 199) / 200
	m.ecrireArticleCache(lecture)
	m.noterLienDuJour(lecture, article)
	// Relu pour la présentation : seulement s'il est encore au corpus.
	lecture.AGarder = lecture.Statut == "complet" &&
		(!dejaLu || m.cheminCorpus(lecture) != "")
	return lecture
}

// RangerLecture : ménage du cache et corpus, après l'affichage. fini est
// appelé si le corpus a changé.
func (m *Moteur) RangerLecture(lecture ArticleLecture, fini func()) {
	m.lancerTravail(func() {
		m.bornerCacheLecture()
		if lecture.AGarder {
			m.enregistrerCorpus(lecture)
			fini()
		}
	})
}

// ImageLecture : image d'un bloc devenue visible, téléchargée par Go
// avec les mêmes contrôles que les vignettes.
func (m *Moteur) ImageLecture(ctx context.Context, idArticle, idImage string) (string, string) {
	article, ok := m.lireCacheLecture(idArticle)
	if !ok {
		return "", ""
	}
	adresse := ""
	for _, b := range append(append([]BlocLecture{}, article.Blocs...), article.Traduction...) {
		if b.ImageID == idImage {
			adresse = b.AdresseImage
			break
		}
	}
	if adresse == "" {
		return "", ""
	}
	ctx, annuler := m.contexteLie(ctx)
	defer annuler()
	ctxImage, annulerImage := context.WithTimeout(ctx, delaiFlux)
	defer annulerImage()
	corps, typeImage, extension, err := m.telechargerImage(ctxImage, adresse, tailleImageMax, false)
	if err != nil {
		return "", ""
	}
	nom, err := m.ecrireCache(adresse, corps, extension)
	if err != nil {
		return "", ""
	}
	return nom, typeImage
}

// DTO : copie sans les adresses d'images du site.
func (a ArticleLecture) DTO() ArticleLecture {
	copie := a
	copie.ImageFichier = ""
	copie.ImageType = ""
	blocs := make([]BlocLecture, len(a.Blocs))
	for i, b := range a.Blocs {
		b.AdresseImage = ""
		blocs[i] = b
	}
	copie.Blocs = blocs
	if a.Traduction != nil {
		trad := make([]BlocLecture, len(a.Traduction))
		for i, b := range a.Traduction {
			b.AdresseImage = ""
			trad[i] = b
		}
		copie.Traduction = trad
	}
	return copie
}

// LectureEnCache : article déjà lu (traduction comprise), sans réseau.
func (m *Moteur) LectureEnCache(id string) (ArticleLecture, bool) {
	return m.lireCacheLecture(id)
}

// SauverTraduction : traduction gardée avec l'article (cache + corpus).
// Deuxième clic Traduire : aucun nouvel appel modèle.
func (m *Moteur) SauverTraduction(id string, traduction []BlocLecture, jusqua int) ArticleLecture {
	article, ok := m.lireCacheLecture(id)
	if !ok {
		return ArticleLecture{ID: id, Statut: "non-disponible",
			Message: "Ce site ne permet pas la lecture ici.", Blocs: []BlocLecture{}}
	}
	article.Traduction = traduction
	article.TraductionJusqua = jusqua
	m.ecrireCacheLecture(article)
	// Traduction finie : ajoutée au fichier du corpus s'il y est encore.
	if jusqua == 0 && m.cheminCorpus(article) != "" {
		m.enregistrerCorpus(article)
	}
	return article
}

package actualites

// Lecteurs spéciaux (lot 17-bis) : deux sources Tech > IA sans RSS,
// choisies par le champ Lecteur de la source. Même client sûr, mêmes
// limites (tailleFluxMax, délai), même filtre du contenu interdit et
// même texte brut que les flux : ils rendent des articleBrut que
// releverFlux traite ensuite comme ceux d'un flux (tri, 40 plus
// récents, dédoublonnage, rétention). Zéro article lu = erreur, jamais
// un succès vide : la page ou l'API a changé, la source est en panne.

import (
	"encoding/json"
	"errors"
	"fmt"
	"html"
	"net/url"
	"regexp"
	"strings"
)

const (
	lecteurHuggingFacePapers  = "huggingface-papers"
	lecteurArtificialAnalysis = "artificial-analysis"
)

// ── Hugging Face Papers ─────────────────────────────────────────────────────

// papiersMax : borne de lecture (l'adresse demande limit=15 ; un serveur
// hostile ou changé ne doit pas faire traiter des milliers d'entrées).
const papiersMax = 200

var reIDPapier = regexp.MustCompile(`^[0-9A-Za-z.-]+$`)

// idPapierValide : chiffres, lettres, points et tirets seulement —
// l'id entre dans l'adresse de l'article, tout le reste (/, ?, ..)
// écarte l'article.
func idPapierValide(id string) bool {
	return len(id) <= 100 && reIDPapier.MatchString(id) &&
		!strings.Contains(id, "..") &&
		!strings.HasPrefix(id, ".") && !strings.HasSuffix(id, ".")
}

type entreePapierHF struct {
	Paper struct {
		ID                 string `json:"id"`
		Title              string `json:"title"`
		Summary            string `json:"summary"`
		SubmittedOnDailyAt string `json:"submittedOnDailyAt"`
		Thumbnail          string `json:"thumbnail"`
	} `json:"paper"`
	Thumbnail string `json:"thumbnail"`
}

// lirePapiersHF : tableau JSON de l'API daily_papers. Titre = paper.title,
// texte = paper.summary, date = paper.submittedOnDailyAt, lien construit
// depuis paper.id (validé), image = thumbnail si présent (sinon aucune
// candidate : og:image sera essayé comme pour les flux).
func lirePapiersHF(corps []byte, charsetHTTP, adresse string) ([]articleBrut, error) {
	var entrees []entreePapierHF
	if err := json.Unmarshal(normaliserEncodage(corps, charsetHTTP), &entrees); err != nil {
		return nil, fmt.Errorf("JSON illisible : %w", err)
	}
	base, _ := url.Parse(adresse)
	articles := make([]articleBrut, 0, len(entrees))
	for _, entree := range entrees {
		if len(articles) >= papiersMax {
			break
		}
		papier := entree.Paper
		if !idPapierValide(papier.ID) {
			continue // id hostile ou absent : article écarté
		}
		titre := texteBrut(papier.Title, 300)
		if titre == "" {
			continue
		}
		article := articleBrut{
			titre:       titre,
			description: texteBrut(papier.Summary, 500),
			lien:        "https://huggingface.co/papers/" + papier.ID,
			date:        analyserDate(papier.SubmittedOnDailyAt),
		}
		vignette := entree.Thumbnail
		if vignette == "" {
			vignette = papier.Thumbnail
		}
		if image := resoudre(base, vignette); image != "" && !estSVG(image) {
			article.images = []string{image}
		}
		articles = append(articles, article)
	}
	if len(articles) == 0 {
		return nil, errors.New("aucun papier lisible (page ou API changée ?)")
	}
	return articles, nil
}

// ── Artificial Analysis ─────────────────────────────────────────────────────

var (
	reCommentaireHTML = regexp.MustCompile(`(?s)<!--.*?-->`)
	reOuvertureA      = regexp.MustCompile(`(?is)<a\b[^>]*>`)
	reAttributHref    = regexp.MustCompile(`(?is)\bhref\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))`)
	reH3              = regexp.MustCompile(`(?is)<h3\b[^>]*>(.*?)</h3\s*>`)
	reP               = regexp.MustCompile(`(?is)<p\b[^>]*>(.*?)</p\s*>`)
	reImgSrc          = regexp.MustCompile(`(?is)<img\b[^>]*?\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))`)
)

// articlesAAMax : borne de lecture de la page (releverFlux ne garde que
// les 40 plus récents).
const articlesAAMax = 200

// lireArticlesAA : page HTML des articles. Pour chaque
// <a href="/articles/<nom>"> contenant un <h3> : titre = h3, date =
// texte du <p> (« December 24, 2026 »), image = src du <img> (entités
// décodées, liens relatifs résolus). Aucune classe CSS n'est utilisée.
// Scripts, styles et commentaires sont retirés avant lecture : le
// contenu d'un script n'est pas un article.
func lireArticlesAA(corps []byte, charsetHTTP, adresse string) ([]articleBrut, error) {
	page := string(normaliserEncodage(corps, charsetHTTP))
	page = reScriptStyle.ReplaceAllString(page, " ")
	page = reCommentaireHTML.ReplaceAllString(page, " ")
	base, _ := url.Parse(adresse)

	parLien := map[string]int{}
	var articles []articleBrut
	for _, ouverture := range reOuvertureA.FindAllStringIndex(page, -1) {
		if len(articles) >= articlesAAMax {
			break
		}
		balise := page[ouverture[0]:ouverture[1]]
		href := ""
		if m := reAttributHref.FindStringSubmatch(balise); m != nil {
			for _, groupe := range m[1:] {
				if groupe != "" {
					href = groupe
					break
				}
			}
		}
		lien := lienArticleAA(base, href)
		if lien == "" {
			continue
		}
		// Contenu du lien : jusqu'à </a> ou au prochain <a (liens
		// imbriqués ou non fermés), borné.
		reste := page[ouverture[1]:]
		fin := len(reste)
		if i := indexFermetureA(reste); i >= 0 && i < fin {
			fin = i
		}
		if i := indexOuvertureA(reste); i >= 0 && i < fin {
			fin = i
		}
		if fin > 50000 {
			fin = 50000
		}
		contenu := reste[:fin]
		m := reH3.FindStringSubmatch(contenu)
		if m == nil {
			continue // lien sans titre : pas un article (vignette seule…)
		}
		titre := texteBrut(m[1], 300)
		if titre == "" {
			continue
		}
		article := articleBrut{titre: titre, lien: lien}
		// Date : premier <p> dont le texte est une date.
		for _, p := range reP.FindAllStringSubmatch(contenu, -1) {
			if date := analyserDate(texteBrut(p[1], 80)); !date.IsZero() {
				article.date = date
				break
			}
		}
		if img := reImgSrc.FindStringSubmatch(contenu); img != nil {
			for _, groupe := range img[1:] {
				if groupe == "" {
					continue
				}
				if image := resoudre(base, groupe); image != "" && !estSVG(image) {
					article.images = []string{image}
				}
				break
			}
		}
		if index, deja := parLien[lien]; deja {
			// Même article lié deux fois : compléter ce qui manque.
			if len(articles[index].images) == 0 && len(article.images) > 0 {
				articles[index].images = article.images
			}
			if articles[index].date.IsZero() {
				articles[index].date = article.date
			}
			continue
		}
		parLien[lien] = len(articles)
		articles = append(articles, article)
	}
	if len(articles) == 0 {
		return nil, errors.New("aucun article lisible (page changée ?)")
	}
	return articles, nil
}

// lienArticleAA : adresse absolue si href vise /articles/<nom> (relatif
// ou absolu), "" sinon. Le fragment est retiré.
func lienArticleAA(base *url.URL, href string) string {
	href = strings.TrimSpace(html.UnescapeString(href))
	if href == "" {
		return ""
	}
	u, err := url.Parse(href)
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
	chemin := strings.TrimSuffix(u.Path, "/")
	if !strings.HasPrefix(chemin, "/articles/") {
		return ""
	}
	nom := strings.TrimPrefix(chemin, "/articles/")
	if nom == "" || strings.Contains(nom, "/") {
		return ""
	}
	u.Fragment = ""
	u.RawFragment = ""
	return u.String()
}

// indexFermetureA / indexOuvertureA : position du prochain </a> / <a
// (insensible à la casse, sans copier la page en minuscules).
func indexFermetureA(s string) int {
	return indexBalise(s, "</a")
}

func indexOuvertureA(s string) int {
	for i := 0; i+2 < len(s); i++ {
		if s[i] == '<' && (s[i+1] == 'a' || s[i+1] == 'A') {
			suivant := s[i+2]
			if suivant == ' ' || suivant == '\t' || suivant == '\n' ||
				suivant == '\r' || suivant == '>' || suivant == '/' {
				return i
			}
		}
	}
	return -1
}

func indexBalise(s, balise string) int {
	for i := 0; i+len(balise) <= len(s); i++ {
		if s[i] != '<' {
			continue
		}
		egal := true
		for j := 1; j < len(balise); j++ {
			c, attendu := s[i+j], balise[j]
			if 'A' <= c && c <= 'Z' {
				c += 'a' - 'A'
			}
			if c != attendu {
				egal = false
				break
			}
		}
		if egal {
			return i
		}
	}
	return -1
}

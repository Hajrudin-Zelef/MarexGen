package navigateur

import (
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"net/url"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"
)

// Onglet : un onglet tel que rendu par `browse tabs` (browse 0.5.2) :
// {"tabs":[{"tab":291858034,"url":…,"title":…,"lent":false,
// "lastUsed":"2026-12-24T20:26:33.977Z","busy":false,…}]}
// `lent` absent est traité comme lent (id requis pour être éligible).
type Onglet struct {
	Tab        string
	URL        string
	Titre      string
	Lent       bool
	LentAbsent bool
	LastUsed   time.Time
	Busy       bool
	Browser    string
	Fenetre    string
}

func (o Onglet) Nom() string {
	if o.Titre != "" {
		return o.Titre
	}
	return DomaineDe(o.URL)
}

func DomaineDe(u string) string {
	p, err := url.Parse(u)
	if err != nil || p.Host == "" {
		return ""
	}
	return strings.TrimPrefix(p.Hostname(), "www.")
}

type ongletBrut struct {
	Tab      json.RawMessage `json:"tab"`
	URL      string          `json:"url"`
	Title    string          `json:"title"`
	Lent     *bool           `json:"lent"`
	LastUsed json.RawMessage `json:"lastUsed"`
	Busy     bool            `json:"busy"`
	Browser  string          `json:"browser"`
	Window   json.RawMessage `json:"window"`
}

type reponseTabsBrute struct {
	Tabs []json.RawMessage `json:"tabs"`
}

func texteJSON(brut json.RawMessage) (string, bool) {
	if len(brut) == 0 || string(brut) == "null" {
		return "", false
	}
	var s string
	if err := json.Unmarshal(brut, &s); err == nil {
		if s == "" {
			return "", false
		}
		return s, true
	}
	var n float64
	if err := json.Unmarshal(brut, &n); err == nil {
		if math.Trunc(n) == n {
			return strconv.FormatInt(int64(n), 10), true
		}
		return strconv.FormatFloat(n, 'f', -1, 64), true
	}
	return "", false
}

func dateLastUsed(brut json.RawMessage) (time.Time, error) {
	if len(brut) == 0 || string(brut) == "null" {
		return time.Time{}, nil
	}
	var s string
	if err := json.Unmarshal(brut, &s); err == nil {
		s = strings.TrimSpace(s)
		if s == "" {
			return time.Time{}, nil
		}
		for _, layout := range []string{time.RFC3339Nano, time.RFC3339} {
			if t, err := time.Parse(layout, s); err == nil {
				return t, nil
			}
		}
		// format numérique encodé en chaîne (secondes ou millisecondes)
		if n, err := strconv.ParseFloat(s, 64); err == nil {
			return timeDepuisNombre(n), nil
		}
		return time.Time{}, fmt.Errorf("lastUsed illisible : %q", s)
	}
	var n float64
	if err := json.Unmarshal(brut, &n); err == nil {
		return timeDepuisNombre(n), nil
	}
	return time.Time{}, errors.New("lastUsed de type inattendu")
}

func timeDepuisNombre(n float64) time.Time {
	// au-delà de 1e12 : millisecondes Unix ; sinon secondes.
	if n > 1e12 {
		return time.UnixMilli(int64(n)).UTC()
	}
	return time.Unix(int64(n), 0).UTC()
}

// LireOnglets décode la réponse de `browse tabs` (sans --json). Réponse
// illisible ou format changé → erreur : l'appelant ne capture pas, sans bruit.
func LireOnglets(sortie string) ([]Onglet, error) {
	brut := strings.TrimSpace(sortie)
	if brut == "" {
		return nil, errors.New("réponse browse tabs vide")
	}
	// bruit éventuel avant/après : prendre l'objet JSON englobant.
	debut := strings.IndexByte(brut, '{')
	fin := strings.LastIndexByte(brut, '}')
	if debut < 0 || fin <= debut {
		return nil, errors.New("réponse browse tabs illisible")
	}
	brut = brut[debut : fin+1]
	var enveloppe reponseTabsBrute
	if err := json.Unmarshal([]byte(brut), &enveloppe); err != nil {
		return nil, fmt.Errorf("réponse browse tabs illisible : %w", err)
	}
	if enveloppe.Tabs == nil {
		return nil, errors.New("réponse browse tabs sans tableau tabs")
	}
	onglets := make([]Onglet, 0, len(enveloppe.Tabs))
	for _, morceau := range enveloppe.Tabs {
		var b ongletBrut
		if err := json.Unmarshal(morceau, &b); err != nil {
			return nil, fmt.Errorf("onglet illisible : %w", err)
		}
		tab, ok := texteJSON(b.Tab)
		if !ok {
			return nil, errors.New("onglet sans tab")
		}
		last, err := dateLastUsed(b.LastUsed)
		if err != nil {
			return nil, err
		}
		o := Onglet{
			Tab:      tab,
			URL:      b.URL,
			Titre:    b.Title,
			LastUsed: last,
			Busy:     b.Busy,
			Browser:  b.Browser,
		}
		if b.Lent == nil {
			o.LentAbsent = true
		} else {
			o.Lent = *b.Lent
		}
		if w, ok := texteJSON(b.Window); ok {
			o.Fenetre = w
		}
		onglets = append(onglets, o)
	}
	return onglets, nil
}

// ChoisirOnglet applique la règle exacte du lot 14c :
//   - lent=false ET lastUsed strictement postérieur au début du tour → éligible
//     sans attendre que SAM le mentionne ;
//   - lent=true ou champ lent absent → éligible seulement si son id figure dans
//     le code ou la sortie des commandes browse de SAM pendant ce tour ;
//   - plusieurs éligibles → lastUsed le plus récent (comparaison de dates UTC) ;
//   - aucun → nil (pas de capture).
//
// `courant` (l'onglet suivi) est conservé tant qu'aucun autre éligible n'a un
// lastUsed strictement plus récent : si notre propre enregistrement modifiait
// lastUsed, il ne ferait pas sauter la capture d'onglet.
func ChoisirOnglet(onglets []Onglet, idsConnus map[string]bool, debutTour time.Time, courant *Onglet) *Onglet {
	eligibles := make([]Onglet, 0, len(onglets))
	for _, o := range onglets {
		lent := o.Lent || o.LentAbsent
		connu := idsConnus[o.Tab]
		var ok bool
		if !lent {
			ok = o.LastUsed.After(debutTour)
		} else {
			ok = connu
		}
		if ok {
			eligibles = append(eligibles, o)
		}
	}
	if len(eligibles) == 0 {
		return nil
	}
	if courant != nil {
		for _, o := range eligibles {
			if o.Tab == courant.Tab {
				meilleur := o
				for _, autre := range eligibles {
					if autre.Suivant(meilleur) {
						meilleur = autre
					}
				}
				return &meilleur
			}
		}
	}
	meilleur := eligibles[0]
	for _, o := range eligibles[1:] {
		if o.Suivant(meilleur) {
			meilleur = o
		}
	}
	return &meilleur
}

// Suivant : o est-il strictement plus récent que autre ?
func (o Onglet) Suivant(autre Onglet) bool {
	return o.LastUsed.After(autre.LastUsed)
}

var (
	reTabCode     = regexp.MustCompile(`--tab(?:=|\s+|["']\s*,\s*)["']?([A-Za-z0-9_.:-]+)`)
	reTabEgal     = regexp.MustCompile(`\btab\s*[=:]\s*["']?([A-Za-z0-9_.:-]+)`)
	reHandoffCode = regexp.MustCompile(`\bbrowse\s+handoff\b[^\n]*?\s+["']?([A-Za-z0-9_.:-]+)["']?\s*(?:$|\n)`)
	reSortieTab   = regexp.MustCompile(`"tab"\s*:\s*"?([A-Za-z0-9_.:-]+)"?`)
)

func ajouterID(ids map[string]bool, id string) {
	id = strings.Trim(id, `"'.,;:)`)
	if id == "" || len(id) > 80 {
		return
	}
	ids[id] = true
}

// IDsDepuisCode : ids d'onglets explicitement visés par le code de SAM
// (--tab <id>, tab=<id>, dernier argument de browse handoff).
func IDsDepuisCode(code string) map[string]bool {
	ids := map[string]bool{}
	for _, m := range reTabCode.FindAllStringSubmatch(code, -1) {
		ajouterID(ids, m[1])
	}
	for _, m := range reTabEgal.FindAllStringSubmatch(code, -1) {
		ajouterID(ids, m[1])
	}
	for _, m := range reHandoffCode.FindAllStringSubmatch(code, -1) {
		ajouterID(ids, m[1])
	}
	return ids
}

// IDsDepuisSortie : id rendu par une commande browse de SAM (retour de
// navigate : {"tab": 291858034, …}). La sortie de `browse tabs` (tableau
// "tabs") est ignorée pour ne pas rendre tous les onglets éligibles.
func IDsDepuisSortie(sortie string) map[string]bool {
	ids := map[string]bool{}
	if strings.Contains(sortie, `"tabs"`) {
		return ids
	}
	for _, m := range reSortieTab.FindAllStringSubmatch(sortie, -1) {
		ajouterID(ids, m[1])
	}
	// forme texte : une ligne « tab: 123 » ou « tab=123 »
	for _, ligne := range strings.Split(sortie, "\n") {
		l := strings.TrimSpace(ligne)
		if m := regexp.MustCompile(`^(?:tab\s*[:=]\s*)([A-Za-z0-9_.:-]+)$`).FindStringSubmatch(l); m != nil {
			ajouterID(ids, m[1])
		}
	}
	return ids
}

var reCommandeBrowse = regexp.MustCompile(`(?i)\bbrowse(?:\.(?:exe|cmd))?(?:\s+|["']\s*,\s*["'])(navigate|snapshot|click|fill|type|press|screenshot|network|console|recording|execute|handoff|tabs|status|install|pair|restart|eval|hover|select|scroll|mouse|wait|reload)\b`)

// src/sites.py ouvrir (lot 14k-ter) lance lui-même browse navigate.
var reSitesOuvrir = regexp.MustCompile(`(?i)\bsites\.py["']*\s*,?\s*["']?(ouvrir)\b`)

// reCommandeAssistant : SAM passe souvent par une petite fonction Python
// (def b(*args): … ["browse", *args]) puis écrit b("navigate", …). Seulement
// des mots propres à browse : « status » ou « type » entre guillemets sont trop
// courants dans du code ordinaire.
var reCommandeAssistant = regexp.MustCompile(`[(\[]\s*["'](navigate|snapshot|click|fill|press|screenshot|recording|handoff)["']`)

// Dans un script `browse execute` : await handoff("…").
var reHandoffScript = regexp.MustCompile(`\bhandoff\s*\(`)

var reMotBrowse = regexp.MustCompile(`(?i)\bbrowse\b`)

// occurrenceBrowse : une commande browse et sa position dans le texte.
type occurrenceBrowse struct {
	pos int
	fin int
	cmd string
}

// commandesBrowse : commandes trouvées, dans l'ordre, en ligne de commande
// (browse navigate), en liste Python (["browse", "navigate"]) et, si
// `assistant` (browse déjà vu dans le code), par fonction : b("navigate", …).
func commandesBrowse(texte string, assistant bool) []occurrenceBrowse {
	var out []occurrenceBrowse
	for _, m := range reCommandeBrowse.FindAllStringSubmatchIndex(texte, -1) {
		if len(m) < 4 {
			continue
		}
		out = append(out, occurrenceBrowse{pos: m[0], fin: m[1], cmd: strings.ToLower(texte[m[2]:m[3]])})
	}
	for _, m := range reSitesOuvrir.FindAllStringIndex(texte, -1) {
		out = append(out, occurrenceBrowse{pos: m[0], fin: m[1], cmd: "navigate"})
	}
	if assistant {
		for _, m := range reCommandeAssistant.FindAllStringSubmatchIndex(texte, -1) {
			out = append(out, occurrenceBrowse{pos: m[0], fin: m[1], cmd: texte[m[2]:m[3]]})
		}
		for _, m := range reHandoffScript.FindAllStringIndex(texte, -1) {
			out = append(out, occurrenceBrowse{pos: m[0], fin: m[1], cmd: "handoff"})
		}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].pos < out[j].pos })
	return out
}

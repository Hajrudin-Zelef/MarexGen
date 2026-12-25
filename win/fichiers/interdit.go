package fichiers

import (
	"errors"
	"regexp"
	"strings"
	"unicode"
)

// ErrContenuInterdit : refus définitif, Godmode compris.
var ErrContenuInterdit = errors.New("Contenu interdit : lecture refusée")

// Mêmes règles que src/contenu_interdit.py (tests/contenu_interdit.json vérifie
// les deux). Contrôle sur les mots : l'image n'est pas analysée.
var (
	reNonMot    = regexp.MustCompile(`[^a-z0-9/]+`)
	reDossier   = regexp.MustCompile(`[\\/]+`)
	reInnocents = regexp.MustCompile(`pornic(?:het)?\b|\bx (?:men|files|factor)\b`)
	reInterdit  = regexp.MustCompile(`/ sexe? /|p[o0]rn|\bxxx\b|\bhentai|\bsex ?tapes?\b|\b(?:videos?|films?) (?:de |x )?sexe\b|\bsex videos?\b|` +
		`\bvideos? x\b|\bfilms? x\b|\bx rated\b|\bxvideos|\bxnxx|\bxhamster|\bredtube|\bbrazzers|\bonlyfans|` +
		`\bnudes\b|\bmasturbat|\bfellation|\bblowjob|\bgangbang|\berotique|\berotic|\bupskirt|` +
		`\bzoophil|\bbestiality\b|\bvideos? de (?:viol|decapitation|torture)\b|` +
		`\bpedo(?:phil|criminel|sexuel)|\bpaedophil|\bdecapitation\b|\bbeheading\b|\bsnuff\b`)
	sansAccents = strings.NewReplacer("à", "a", "â", "a", "ä", "a", "á", "a", "ç", "c", "é", "e", "è", "e",
		"ê", "e", "ë", "e", "î", "i", "ï", "i", "í", "i", "ô", "o", "ö", "o", "ó", "o", "ù", "u", "û", "u", "ü", "u", "ú", "u")
)

// EstContenuInterdit : nom, chemin ou titre d'un média refusé.
func EstContenuInterdit(texte string) bool {
	t := strings.Map(func(r rune) rune {
		if unicode.Is(unicode.Mn, r) { // accents décomposés
			return -1
		}
		return r
	}, strings.ToLower(texte))
	t = reNonMot.ReplaceAllString(reDossier.ReplaceAllString(sansAccents.Replace(t), " / "), " ")
	return reInterdit.MatchString(reInnocents.ReplaceAllString(t, " "))
}

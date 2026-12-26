package presence

import (
	"strings"
	"testing"
	"unicode"
	"unicode/utf8"
)

// normaliser replie casse, accents et ponctuation pour comparer les textes
// sans tenir compte de leur présentation.
func normaliser(s string) string {
	accents := map[rune]rune{
		'à': 'a', 'â': 'a', 'ä': 'a', 'á': 'a', 'ã': 'a', 'å': 'a',
		'è': 'e', 'é': 'e', 'ê': 'e', 'ë': 'e',
		'ì': 'i', 'í': 'i', 'î': 'i', 'ï': 'i',
		'ò': 'o', 'ó': 'o', 'ô': 'o', 'ö': 'o', 'õ': 'o',
		'ù': 'u', 'ú': 'u', 'û': 'u', 'ü': 'u',
		'ç': 'c', 'ÿ': 'y', 'ý': 'y', 'ñ': 'n',
	}
	var b strings.Builder
	dernierEspace := true
	for _, r := range s {
		r = unicode.ToLower(r)
		if r == 'œ' {
			b.WriteString("oe")
			dernierEspace = false
			continue
		}
		if r == 'æ' {
			b.WriteString("ae")
			dernierEspace = false
			continue
		}
		if sansAccent, ok := accents[r]; ok {
			r = sansAccent
		}
		if unicode.IsLetter(r) || unicode.IsDigit(r) {
			b.WriteRune(r)
			dernierEspace = false
		} else if !dernierEspace {
			b.WriteByte(' ')
			dernierEspace = true
		}
	}
	return strings.TrimSpace(b.String())
}

func TestCatalogueComptes(t *testing.T) {
	if len(MessagesEcrits) < 1000 {
		t.Fatalf("catalogue trop petit : %d messages, au moins 1000 attendus", len(MessagesEcrits))
	}
	for _, sorte := range []Sorte{SorteAstuce, SorteBienEtre, SorteProverbe} {
		if n := len(MessagesParSorte(sorte)); n < 250 {
			t.Errorf("sorte %q : %d messages, au moins 250 attendus", sorte, n)
		}
	}
	if n := len(MessagesParSorte(SorteInfo)); n != 0 {
		t.Errorf("sorte %q : %d messages écrits, aucun attendu", SorteInfo, n)
	}
}

func TestCatalogueUniciteEtForme(t *testing.T) {
	categories := map[string]bool{
		"windows": true, "office": true, "navigateur": true, "marexgen": true,
	}
	ids := make(map[string]bool, len(MessagesEcrits))
	textes := make(map[string]string, len(MessagesEcrits))
	for _, m := range MessagesEcrits {
		if m.ID == "" {
			t.Errorf("message sans identifiant : %q", m.Texte)
		}
		if ids[m.ID] {
			t.Errorf("identifiant en double : %q", m.ID)
		}
		ids[m.ID] = true

		if strings.TrimSpace(m.Texte) == "" {
			t.Errorf("%s : texte vide", m.ID)
		}
		if n := utf8.RuneCountInString(m.Texte); n > 280 {
			t.Errorf("%s : texte trop long (%d caractères, 280 au plus)", m.ID, n)
		}
		cle := normaliser(m.Texte)
		if autre, ok := textes[cle]; ok {
			t.Errorf("textes en double après normalisation : %s et %s (%q)", autre, m.ID, m.Texte)
		}
		textes[cle] = m.ID

		switch m.Sorte {
		case SorteAstuce:
			if !categories[m.Categorie] {
				t.Errorf("%s : catégorie d'astuce hors liste fermée : %q", m.ID, m.Categorie)
			}
			if !strings.HasPrefix(m.ID, "astuce-"+m.Categorie+"-") {
				t.Errorf("%s : identifiant incohérent avec la catégorie %q", m.ID, m.Categorie)
			}
		case SorteBienEtre, SorteProverbe:
			if m.Categorie != "" {
				t.Errorf("%s : catégorie %q inattendue pour la sorte %q", m.ID, m.Categorie, m.Sorte)
			}
		default:
			t.Errorf("%s : sorte écrite inattendue : %q", m.ID, m.Sorte)
		}
	}
}

func TestProverbesSansAttribution(t *testing.T) {
	for _, m := range MessagesParSorte(SorteProverbe) {
		if strings.Contains(m.Texte, "—") || strings.Contains(m.Texte, "–") {
			t.Errorf("%s : tiret d'attribution dans le proverbe : %q", m.ID, m.Texte)
		}
		if m.Origine != "" && m.Origine != "Proverbe français" {
			t.Errorf("%s : origine inattendue : %q", m.ID, m.Origine)
		}
	}
}

func TestMessagesParSorteCopie(t *testing.T) {
	astuces := MessagesParSorte(SorteAstuce)
	if len(astuces) == 0 {
		t.Fatal("aucune astuce retournée")
	}
	for _, m := range astuces {
		if m.Sorte != SorteAstuce {
			t.Fatalf("sorte %q retournée pour les astuces (%s)", m.Sorte, m.ID)
		}
	}
	astuces[0].Texte = "modifié"
	if MessagesEcrits[0].Texte == "modifié" {
		t.Error("modifier la tranche retournée a modifié le catalogue")
	}
	if n := len(MessagesParSorte(Sorte("inconnue"))); n != 0 {
		t.Errorf("sorte inconnue : %d messages, aucun attendu", n)
	}
}

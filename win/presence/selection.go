package presence

// Sélection du prochain message : alternance des sortes activées,
// jamais deux fois le même avant épuisement (le plus ancien vu
// revient alors), refusés jamais reproposés. Pour les astuces, la
// catégorie de l'application ouverte passe d'abord ; la
// non-répétition passe avant la catégorie (une astuce jamais vue
// d'une autre catégorie vaut mieux qu'une répétition).

import (
	"path/filepath"
	"strings"
	"time"
)

// Catégories d'astuces, déduites du processus au premier plan.
const (
	CategorieWindows    = "windows"
	CategorieOffice     = "office"
	CategorieNavigateur = "navigateur"
	CategorieMarexGen   = "marexgen"
)

// ordreSortes : alternance de la présence.
var ordreSortes = []Sorte{SorteAstuce, SorteBienEtre, SorteProverbe, SorteInfo}

// libelleSorte : titre des messages écrits (le catalogue n'a pas
// de titre, le texte porte tout).
func libelleSorte(s Sorte) string {
	switch s {
	case SorteAstuce:
		return "Astuce"
	case SorteBienEtre:
		return "Bien-être"
	case SorteProverbe:
		return "Proverbe"
	case SorteInfo:
		return "Info"
	}
	return "SAM"
}

// sortesAEssayer : sortes activées dans l'ordre d'alternance, en
// commençant après la dernière montrée. Une sorte vide (infos sans
// article, catalogue épuisé par les refus) est sautée dans le même
// créneau : l'alternance continue.
func (m *Moteur) sortesAEssayer() []Sorte {
	depart := 0
	for i, s := range ordreSortes {
		if s == m.etat.DerniereSorte {
			depart = i + 1
			break
		}
	}
	var sortie []Sorte
	for i := 0; i < len(ordreSortes); i++ {
		s := ordreSortes[(depart+i)%len(ordreSortes)]
		if m.etat.Reglages.sorteActive(s) {
			sortie = append(sortie, s)
		}
	}
	return sortie
}

// choisirVerrouille : prochain message à montrer, ou faux si rien
// n'est disponible (toutes les sortes activées sont vides ou
// refusées). m.mu tenu ; les articles sont fournis par l'appelant
// (lecture hors verrou).
func (m *Moteur) choisirVerrouille(articles []ArticleInfo, categorieAppli string) (Message, bool) {
	for _, sorte := range m.sortesAEssayer() {
		if sorte == SorteInfo {
			if msg, ok := m.choisirInfoVerrouille(articles); ok {
				return msg, true
			}
			continue
		}
		if msg, ok := m.choisirEcritVerrouille(sorte, categorieAppli); ok {
			return msg, true
		}
	}
	return Message{}, false
}

// choisirEcritVerrouille : un message écrit de la sorte demandée.
// Ordre du catalogue = rotation déterministe.
func (m *Moteur) choisirEcritVerrouille(sorte Sorte, categorieAppli string) (Message, bool) {
	var candidats []MessageEcrit
	for _, msg := range m.deps.Messages() {
		if msg.Sorte == sorte && msg.ID != "" && strings.TrimSpace(msg.Texte) != "" {
			if _, refuse := m.etat.Refuses[msg.ID]; !refuse {
				candidats = append(candidats, msg)
			}
		}
	}
	if len(candidats) == 0 {
		return Message{}, false
	}
	prioritaire := func(msg MessageEcrit) bool {
		return sorte == SorteAstuce && categorieAppli != "" && msg.Categorie == categorieAppli
	}
	// 1. Jamais vu, catégorie de l'appli ouverte d'abord.
	for _, passe := range []bool{true, false} {
		for _, msg := range candidats {
			if prioritaire(msg) != passe {
				continue
			}
			if _, vu := m.etat.Vus[msg.ID]; !vu {
				return messageEcrit(msg), true
			}
		}
	}
	// 2. Épuisé : le plus ancien vu revient, catégorie d'abord.
	var meilleur *MessageEcrit
	var meilleurVu time.Time
	for _, passe := range []bool{true, false} {
		for i := range candidats {
			msg := &candidats[i]
			if prioritaire(*msg) != passe {
				continue
			}
			vu := m.etat.Vus[msg.ID]
			if meilleur == nil || vu.Before(meilleurVu) {
				meilleur, meilleurVu = msg, vu
			}
		}
		if meilleur != nil {
			break
		}
	}
	if meilleur == nil {
		return Message{}, false
	}
	return messageEcrit(*meilleur), true
}

func messageEcrit(msg MessageEcrit) Message {
	return Message{
		ID:      msg.ID,
		Sorte:   msg.Sorte,
		Titre:   libelleSorte(msg.Sorte),
		Texte:   strings.TrimSpace(msg.Texte),
		Origine: strings.TrimSpace(msg.Origine),
	}
}

// choisirInfoVerrouille : premier article jamais montré par la
// présence (les articles arrivent du plus récent au plus ancien) ;
// tous vus = le plus ancien vu ; aucun article = sorte sautée.
// L'id est préfixé « info: » pour ne jamais heurter un id du
// catalogue écrit dans les vus/refusés.
func (m *Moteur) choisirInfoVerrouille(articles []ArticleInfo) (Message, bool) {
	var meilleur *ArticleInfo
	var meilleurVu time.Time
	for i := range articles {
		a := &articles[i]
		if a.ID == "" || strings.TrimSpace(a.Titre) == "" {
			continue
		}
		id := "info:" + a.ID
		if _, refuse := m.etat.Refuses[id]; refuse {
			continue
		}
		vu, deja := m.etat.Vus[id]
		if !deja {
			return messageInfo(*a), true
		}
		if meilleur == nil || vu.Before(meilleurVu) {
			meilleur, meilleurVu = a, vu
		}
	}
	if meilleur == nil {
		return Message{}, false
	}
	return messageInfo(*meilleur), true
}

func messageInfo(a ArticleInfo) Message {
	return Message{
		ID:     "info:" + a.ID,
		Sorte:  SorteInfo,
		Titre:  strings.TrimSpace(a.Titre),
		Texte:  strings.TrimSpace(a.Texte),
		Source: strings.TrimSpace(a.Source),
		Image:  a.Image,
		Sujet:  a.Sujet,
		Lien:   a.Lien,
	}
}

// CategoriePourProcessus : catégorie d'astuces d'un processus au
// premier plan (nom de fichier seul, jamais un titre de fenêtre).
// "" = inconnue, l'astuce suit la rotation.
func CategoriePourProcessus(processus string) string {
	nom := strings.ToLower(filepath.Base(strings.ReplaceAll(strings.TrimSpace(processus), "\\", "/")))
	nom = strings.TrimSuffix(nom, ".exe")
	switch nom {
	case "marexgen":
		return CategorieMarexGen
	case "chrome", "msedge", "firefox", "brave", "opera", "opera_gx",
		"vivaldi", "arc", "iexplore", "waterfox", "librewolf", "tor":
		return CategorieNavigateur
	case "winword", "excel", "powerpnt", "outlook", "onenote",
		"msaccess", "mspub", "visio", "winproj", "teams", "ms-teams",
		"soffice", "swriter", "scalc", "simpress", "wps", "et", "wpp":
		return CategorieOffice
	case "explorer", "systemsettings", "taskmgr", "notepad",
		"regedit", "cmd", "powershell", "pwsh", "windowsterminal",
		"mmc", "control", "snippingtool", "screenclippinghost",
		"mspaint", "calc", "calculator", "searchhost", "shellexperiencehost",
		"startmenuexperiencehost", "textinputhost", "dwm", "rundll32",
		"msiexec", "consent", "lockapp", "logonui":
		return CategorieWindows
	}
	return ""
}

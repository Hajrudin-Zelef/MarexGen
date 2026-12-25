package systeme

// Lot 16B : section Appareils (toutes les 12 h, orange au plus).

import (
	"encoding/json"
	"fmt"
	"sort"
	"strings"
)

type appareilBrut struct {
	Nom  string `json:"nom"`
	Code int    `json:"code"`
}

type appareilsBrut struct {
	Appareils []appareilBrut `json:"appareils"`
	Erreur    bool           `json:"erreur"`
}

func phraseCodeAppareil(code int) string {
	switch code {
	case 1:
		return "Windows ne parvient pas à configurer cet appareil."
	case 10:
		return "Cet appareil ne peut pas démarrer."
	case 18:
		return "Installe ou réinstalle les pilotes de cet appareil."
	case 22:
		return "Cet appareil est désactivé."
	case 24:
		return "Cet appareil est absent ou ne fonctionne pas correctement."
	case 28:
		return "Les pilotes de cet appareil ne sont pas installés."
	case 31:
		return "Windows ne parvient pas à charger les pilotes de cet appareil."
	case 43:
		return "Windows a arrêté cet appareil à cause d'un problème signalé par lui."
	case 45:
		return "Cet appareil n'est pas connecté actuellement."
	case 52:
		return "Windows ne peut pas vérifier la signature du pilote de cet appareil."
	default:
		return fmt.Sprintf("Code Windows %d.", code)
	}
}

func analyserAppareils(brut []byte) (SectionAppareils, error) {
	var sortie appareilsBrut
	if err := json.Unmarshal(brut, &sortie); err != nil {
		return SectionAppareils{}, fmt.Errorf("réponse appareils illisible")
	}
	if sortie.Erreur {
		return SectionAppareils{}, fmt.Errorf("lecture des appareils en échec")
	}
	sec := SectionAppareils{Appareils: []AppareilErreur{}}
	for _, a := range sortie.Appareils {
		if a.Code == 0 || a.Code == 45 {
			continue // 0 = aucun problème, 45 = débranché (ignoré)
		}
		nom := propre(a.Nom)
		if nom == "" {
			continue
		}
		sec.Appareils = append(sec.Appareils, AppareilErreur{
			Nom: nom, Code: a.Code, Phrase: phraseCodeAppareil(a.Code), Information: a.Code == 22,
		})
	}
	sort.SliceStable(sec.Appareils, func(i, j int) bool {
		if sec.Appareils[i].Information != sec.Appareils[j].Information {
			return !sec.Appareils[i].Information
		}
		return strings.ToLower(sec.Appareils[i].Nom) < strings.ToLower(sec.Appareils[j].Nom)
	})
	var erreurs, infos []string
	for _, a := range sec.Appareils {
		if a.Information {
			infos = append(infos, a.Nom)
		} else {
			erreurs = append(erreurs, fmt.Sprintf("%s (code %d : %s)", a.Nom, a.Code, strings.TrimSuffix(a.Phrase, ".")))
		}
	}
	switch {
	case len(erreurs) > 0:
		sec.Niveau = "orange"
		sec.Phrase = fmt.Sprintf("%s en erreur : %s.", pluriel(len(erreurs), "appareil", "appareils"), strings.Join(erreurs, " ; "))
		if len(infos) > 0 {
			sec.Phrase += " " + pluriel(len(infos), "appareil désactivé (information)", "appareils désactivés (information)") + "."
		}
	case len(infos) > 0:
		sec.Niveau = "vert"
		sec.Phrase = "Aucun appareil en erreur ; " +
			pluriel(len(infos), "appareil désactivé (information)", "appareils désactivés (information)") + "."
	default:
		sec.Niveau = "vert"
		sec.Phrase = "Aucun appareil en erreur signalé par Windows."
	}
	return sec, nil
}

package gardien

// Lot 16E, partie A : pause des mises à jour Windows, lecture seule
// (section 7 du brief). On lit le réglage propre de Windows, sans
// jamais modifier le registre : le bouton de l'écran ouvre la page
// Windows Update, où Windows limite lui-même la pause à 35 jours.
// Lecture impossible ou PC géré par une entreprise : le dire.

import (
	"encoding/json"
	"fmt"
	"time"
)

// pauseMajBrute : sortie du script fixe du domaine maj. Les dates
// de fin sont celles écrites par Windows (ISO), relues côté Go ; la
// plus tardive gagne (pause des fonctions et pause de qualité).
type pauseMajBrute struct {
	PauseFins      listeJSON[string] `json:"pauseFins"`
	GereEntreprise bool              `json:"gereEntreprise"`
	Erreur         bool              `json:"erreur"`
}

func analyserPauseMaj(principal string, maintenant time.Time) (PauseMaj, error) {
	var brut pauseMajBrute
	if err := json.Unmarshal([]byte(principal), &brut); err != nil {
		return PauseMaj{}, fmt.Errorf("réponse pause des mises à jour illisible")
	}
	if brut.Erreur {
		return PauseMaj{}, fmt.Errorf("lecture de la pause des mises à jour en échec")
	}
	pause := PauseMaj{Connue: true, GereEntreprise: brut.GereEntreprise}
	var fin time.Time
	for _, valeur := range brut.PauseFins {
		if d := dateLue(valeur); d.After(fin) {
			fin = d.Local()
		}
	}
	if !fin.IsZero() && fin.After(maintenant) {
		pause.Active = true
		pause.Fin = fin
	}
	switch {
	case pause.Active && pause.GereEntreprise:
		pause.Phrase = fmt.Sprintf("Les mises à jour Windows sont en pause jusqu'au %s. "+
			"Ce PC est géré par une entreprise : la pause dépend d'elle. "+
			"Les corrections de sécurité attendent aussi.", dateEnFrancais(fin))
	case pause.Active:
		pause.Phrase = fmt.Sprintf("Les mises à jour Windows sont en pause jusqu'au %s. "+
			"Les corrections de sécurité attendent aussi.", dateEnFrancais(fin))
	case pause.GereEntreprise:
		pause.Phrase = "Ce PC est géré par une entreprise : les mises à jour Windows " +
			"dépendent d'elle."
	default:
		pause.Phrase = "Les mises à jour Windows ne sont pas en pause."
	}
	return pause, nil
}

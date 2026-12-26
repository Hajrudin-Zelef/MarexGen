//go:build !windows

package gardien

import "time"

// Hors Windows : pas d'élévation, refus propre (jamais un lancement
// approximatif). Le diagnostic y est « inconnu », donc aucune
// réparation n'y est proposée.
func lancerAdmin(programme, arguments string, delai time.Duration) (ResultatExec, error) {
	return ResultatExec{}, errIndisponible
}

func dossierSysteme() (string, error) { return "", errIndisponible }

func sondeLegerePlateforme() ReleveLeger {
	return ReleveLeger{Services: map[string]EtatServiceLeger{}, Connexion: ConnexionInconnue}
}

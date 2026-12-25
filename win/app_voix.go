package main

// Lot 14l : réglages vocaux de Windows (ajouter une voix). Adresse fixe,
// jamais venue du frontend.
const adresseReglagesVocaux = "ms-settings:speech"

func (a *App) OuvrirReglagesVocaux() Resultat {
	fn := a.ouvrirParametresVocaux
	if fn == nil {
		fn = ouvrirReglagesVocauxPlateforme
	}
	if err := fn(adresseReglagesVocaux); err != nil {
		return Resultat{Erreur: "réglages vocaux de Windows indisponibles"}
	}
	return Resultat{Valeur: adresseReglagesVocaux}
}

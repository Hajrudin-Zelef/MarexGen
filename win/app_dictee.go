package main

// Hex-1 : dictée vocale locale (anoma.ly/hex) — bouton micro de la barre de
// saisie. Le transcript est inséré dans le champ (jamais envoyé direct) :
// l'utilisateur relit avant d'envoyer. Sans binaire : repli honnête, le
// bouton est désactivé avec explication.

// moteurDictee : contrat réduit de *dictee.Dictee (faux injecté en tests).
type moteurDictee interface {
	Disponible() bool
	Demarrer() error
	Arreter() (string, error)
}

// StatutDicteeInfo : état sérialisé vers le frontend (section Agent).
type StatutDicteeInfo struct {
	Disponible bool `json:"disponible"`
}

// ResultatDictee : retour des bindings — texte inséré tel quel (fautes
// incluses : Hex colle ce qu'il a entendu, MarexGen ne transforme rien).
type ResultatDictee struct {
	Texte  string `json:"texte,omitempty"`
	Erreur string `json:"erreur,omitempty"`
}

// StatutDictee : Hex détecté ?
func (a *App) StatutDictee() StatutDicteeInfo {
	return StatutDicteeInfo{Disponible: a.dicteeMoteur.Disponible()}
}

// DicteeDemarrer : ouvre Hex si besoin puis lance l'enregistrement.
func (a *App) DicteeDemarrer() ResultatDictee {
	if refus := a.refusLicence("travail"); refus != "" { // lot 19-3 : micro
		return ResultatDictee{Erreur: refus}
	}
	if err := a.dicteeMoteur.Demarrer(); err != nil {
		return ResultatDictee{Erreur: err.Error()}
	}
	return ResultatDictee{}
}

// DicteeArreter : stoppe et rend la transcription ("" = rien entendu, pas une
// erreur — l'UI affiche une hint au lieu d'une alerte).
func (a *App) DicteeArreter() ResultatDictee {
	texte, err := a.dicteeMoteur.Arreter()
	if err != nil {
		return ResultatDictee{Erreur: err.Error()}
	}
	return ResultatDictee{Texte: texte}
}

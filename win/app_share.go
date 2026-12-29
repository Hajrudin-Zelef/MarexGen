package main

import (
	"strings"

	"marexgen/win/fichiers"
)

// EnregistrerPartage (lot 14m) : contenu Markdown déjà préparé côté affichage
// (5 Mo max), nom proposé dérivé de la demande, chemin choisi uniquement par
// la fenêtre Windows d'enregistrement Go.
func (a *App) EnregistrerPartage(contenu, demande string) Resultat {
	if refus := a.refusLicence("lecture"); refus != "" { // lot 19-3 : exporter
		return Resultat{Erreur: refus}
	}
	if len(contenu) > fichiers.MaxPartageOctets {
		return Resultat{Erreur: "contenu trop volumineux (5 Mo max)"}
	}
	if a.dialogueEnregistrement == nil {
		return Resultat{Erreur: "dialogue d'enregistrement indisponible"}
	}
	dest, err := a.dialogueEnregistrement(fichiers.NomFichierPartage(demande))
	if err != nil {
		return Resultat{Erreur: "enregistrement impossible : " + err.Error()}
	}
	if strings.TrimSpace(dest) == "" {
		return Resultat{}
	}
	if err := fichiers.EcrirePartage(dest, []byte(contenu)); err != nil {
		return Resultat{Erreur: err.Error()}
	}
	return Resultat{Valeur: dest}
}

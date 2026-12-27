package main

import (
	"strings"

	toast "git.sr.ht/~jackmordaunt/go-toast/v2"
)

// actionAnnulerPlan : bouton Annuler des bulles de plan PC (lot 16d-fix).
// L'activation « foreground » rappelle SetActivationCallback dans l'app ;
// « protocol » lançait une URI sans appeler Annuler.
func actionAnnulerPlan(actionArgs string) toast.Action {
	return toast.Action{Type: toast.Foreground, Content: "Annuler", Arguments: actionArgs}
}

// actionsAlerte (lot 18-4 A) : Ouvrir / Fait / Reporter sur la bulle
// d'alerte agenda ; Reporter ouvre l'appli sur la bannière (10 min,
// 1 h, demain matin).
func actionsAlerte(alerteID string) []toast.Action {
	if strings.HasPrefix(alerteID, "liens-jour-") {
		// Liens du jour : Ouvrir / Plus tard (+1 h, une fois), pas de
		// « Fait » qui acquitterait sans marquer l'envoi.
		return []toast.Action{
			{Type: toast.Foreground, Content: "Ouvrir",
				Arguments: "agenda:ouvrir:" + alerteID},
			{Type: toast.Foreground, Content: "Plus tard",
				Arguments: "agenda:reporter-60:" + alerteID},
		}
	}
	return []toast.Action{
		{Type: toast.Foreground, Content: "Ouvrir",
			Arguments: "agenda:ouvrir:" + alerteID},
		{Type: toast.Foreground, Content: "Fait",
			Arguments: "agenda:fait:" + alerteID},
		{Type: toast.Foreground, Content: "Reporter",
			Arguments: "agenda:reporter:" + alerteID},
	}
}

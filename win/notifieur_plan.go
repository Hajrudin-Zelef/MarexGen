package main

import toast "git.sr.ht/~jackmordaunt/go-toast/v2"

// actionAnnulerPlan : bouton Annuler des bulles de plan PC (lot 16d-fix).
// L'activation « foreground » rappelle SetActivationCallback dans l'app ;
// « protocol » lançait une URI sans appeler Annuler.
func actionAnnulerPlan(actionArgs string) toast.Action {
	return toast.Action{Type: toast.Foreground, Content: "Annuler", Arguments: actionArgs}
}

//go:build windows

package main

import (
	"log"
	"os"
	"path/filepath"

	toast "git.sr.ht/~jackmordaunt/go-toast/v2"
)

// guidActivation : identifiant COM fixe de MarexGen pour les bulles. Ne pas
// le changer : Windows l'associe à l'AppID dans le registre (HKCU).
const guidActivation = "{7B4E9C2A-5D13-4F6B-9A8E-2C71D0F4B3A6}"

// Bulles Windows (toast). Le clic sur la bulle réaffiche la fenêtre :
// le callback d'activation est posé par main (poserClicBulle).

type notifieurToast struct{}

func nouveauNotifieur() Notifieur { return notifieurToast{} }

func (notifieurToast) Notifier(titre, corps string) {
	notifierToast(titre, corps, "")
}

func (notifieurToast) NotifierCible(titre, corps, cible string) {
	notifierToast(titre, corps, cible)
}

func (notifieurToast) NotifierPlan(titre, corps, actionArgs string) bool {
	n := toast.Notification{
		AppID: "MarexGen", Title: titre, Body: corps,
		Actions: []toast.Action{actionAnnulerPlan(actionArgs)},
	}
	if err := n.Push(); err != nil {
		log.Printf("bulle de plan : %v", err)
		return false
	}
	return true
}

// NotifierSilencieux (lot 16C) : bulle sans son (Audio: toast.Silent),
// cible de clic transmise à poserClicBulle. go-toast n'a ni tag ni
// groupe : impossible de remplacer une bulle déjà affichée — le
// moteur de présence garantit une seule bulle en attente et un délai
// minimal entre deux. Vrai si la bulle est partie.
func (notifieurToast) NotifierSilencieux(titre, corps, cible string) bool {
	n := toast.Notification{
		AppID:               "MarexGen",
		Title:               titre,
		Body:                corps,
		Audio:               toast.Silent,
		ActivationArguments: cible,
	}
	if err := n.Push(); err != nil {
		log.Printf("bulle de présence : %v", err)
		return false
	}
	return true
}

func notifierToast(titre, corps, cible string) {
	n := toast.Notification{
		AppID:               "MarexGen",
		Title:               titre,
		Body:                corps,
		ActivationArguments: cible,
	}
	if err := n.Push(); err != nil {
		log.Printf("bulle de notification : %v", err)
	}
}

// poserClicBulle enregistre MarexGen auprès de Windows (nom, icône, GUID
// d'activation, sous HKCU) puis le callback de clic. Sans SetAppData,
// Windows ne sait pas rappeler l'app : le clic sur la bulle ne fait rien et
// le nom affiché peut être celui de PowerShell (repli de go-toast).
// NotifierAlerte (lot 18-4 A) : bulle d'alerte agenda avec boutons
// Ouvrir / Fait / Reporter (activation foreground, comme les plans PC).
func (notifieurToast) NotifierAlerte(titre, corps, alerteID string) {
	n := toast.Notification{
		AppID: "MarexGen", Title: titre, Body: corps,
		ActivationArguments: "agenda:ouvrir:" + alerteID,
		Actions:             actionsAlerte(alerteID),
	}
	if err := n.Push(); err != nil {
		log.Printf("bulle d'alerte : %v", err)
	}
}

func poserClicBulle(afficher func(args string)) {
	donnees := toast.AppData{AppID: "MarexGen", GUID: guidActivation}
	if exe, err := os.Executable(); err == nil {
		donnees.ActivationExe = exe
	}
	icone := filepath.Join(os.TempDir(), "marexgen-icone.ico")
	if err := os.WriteFile(icone, iconeTray, 0o644); err == nil {
		donnees.IconPath = icone
	}
	if err := toast.SetAppData(donnees); err != nil {
		log.Printf("bulles : enregistrement de l'app : %v", err)
	}
	toast.SetActivationCallback(func(args string, data []toast.UserData) {
		afficher(args)
	})
}

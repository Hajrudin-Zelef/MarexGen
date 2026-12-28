//go:build windows

package main

import (
	_ "embed"
	"log"
	"os"
	"path/filepath"
	"sync"

	toast "git.sr.ht/~jackmordaunt/go-toast/v2"
)

// guidActivation : identifiant COM fixe de MarexGen pour les bulles. Ne pas
// le changer : Windows l'associe à l'AppID dans le registre (HKCU).
const guidActivation = "{7B4E9C2A-5D13-4F6B-9A8E-2C71D0F4B3A6}"

// Bulles Windows (toast). Le clic sur la bulle réaffiche la fenêtre :
// le callback d'activation est posé par main (poserClicBulle).

type notifieurToast struct{}

// Robot de SAM à gauche du texte : 96 px, 59 Ko (Windows refuse au-delà de
// 200 Ko et ne lit pas le WebP). S'il n'anime pas le GIF, il reste fixe.
//
//go:embed build/windows/robot-notif.gif
var robotGIF []byte

// robotBulle : chemin du GIF sur le disque, « » s'il n'a pas pu être posé.
var robotBulle = sync.OnceValue(func() string {
	chemin := filepath.Join(os.TempDir(), "marexgen-robot.gif")
	if err := os.WriteFile(chemin, robotGIF, 0o644); err != nil {
		return ""
	}
	return chemin
})

func nouveauNotifieur() Notifieur { return notifieurToast{} }

// pousser : toutes les bulles passent ici, avec leur champ de réponse.
func pousser(n toast.Notification) error {
	n.Icon = robotBulle()
	n = avecReponse(n)
	return n.Push()
}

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
	if err := pousser(n); err != nil {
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
	if err := pousser(n); err != nil {
		log.Printf("bulle de présence : %v", err)
		return false
	}
	return true
}

// NotifierAccord : Autoriser / Refuser dans la bulle, 25 secondes à l'écran ;
// elle reste ensuite dans le centre de notifications.
func (notifieurToast) NotifierAccord(corps, numero string, entier bool) {
	n := toast.Notification{
		AppID: "MarexGen", Title: titreAccord, Body: corps,
		ActivationArguments: prefixeAccord + "voir:" + numero,
		Actions:             actionsAccord(numero, entier),
		Duration:            toast.Long,
	}
	if err := pousser(n); err != nil {
		log.Printf("bulle d'accord : %v", err)
	}
}

func notifierToast(titre, corps, cible string) {
	n := toast.Notification{
		AppID:               "MarexGen",
		Title:               titre,
		Body:                corps,
		ActivationArguments: cible,
	}
	if err := pousser(n); err != nil {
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
	if err := pousser(n); err != nil {
		log.Printf("bulle d'alerte : %v", err)
	}
}

func poserClicBulle(afficher func(args, saisie string)) {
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
		saisie := ""
		for _, d := range data {
			if d.Key == champReponse {
				saisie = d.Value
			}
		}
		afficher(args, saisie)
	})
}

package main

// L'accord se donne dans la notification, sans ouvrir la fenêtre. « Autoriser »
// n'y figure que si la demande tient ENTIÈRE dans la bulle ; un texte tapé
// dans le champ n'est jamais un accord.

import (
	"strconv"
	"strings"

	toast "git.sr.ht/~jackmordaunt/go-toast/v2"
)

const (
	prefixeAccord = "accord:"
	titreAccord   = "MarexGen attend ton accord"
)

func actionsAccord(numero string, entier bool) []toast.Action {
	bouton := func(texte, action string) toast.Action {
		return toast.Action{Type: toast.Foreground, Content: texte, Arguments: prefixeAccord + action + ":" + numero}
	}
	if entier {
		return []toast.Action{bouton("Autoriser", "oui"), bouton("Refuser", "non")}
	}
	return []toast.Action{bouton("Voir la demande", "voir"), bouton("Refuser", "non")}
}

func (a *App) demanderAccord(ev map[string]any) {
	a.mu.Lock()
	a.accordNumero++
	a.accordOuvert = true
	numero := strconv.Itoa(a.accordNumero)
	a.mu.Unlock()
	// La barre mini est à l'écran, mais trop petite pour y répondre.
	if a.notifieur == nil || (a.fenetre.auPremierPlan() && a.fenetre.modeActuel() != modeMini) {
		return
	}
	corps, _ := ev["resume"].(string)
	entier := corps != ""
	if !entier {
		raison, _ := ev["sensible"].(string)
		extrait, _ := ev["extrait"].(string)
		corps = couper(strings.Trim(raison+"\n"+extrait, "\n"), 180)
	}
	if n, ok := a.notifieur.(interface {
		NotifierAccord(corps, numero string, entier bool)
	}); ok {
		n.NotifierAccord(corps, numero, entier)
		return
	}
	a.notifieur.Notifier(titreAccord, corps)
}

func (a *App) fermerAccord() {
	a.mu.Lock()
	a.accordOuvert = false
	a.mu.Unlock()
}

// AccordBulle : bouton de la bulle. Faux : la fenêtre doit s'afficher. Une
// vieille bulle du centre de notifications ne répond jamais à une autre demande.
func (a *App) AccordBulle(args string) bool {
	parties := strings.Split(args, ":")
	if len(parties) != 3 || parties[0]+":" != prefixeAccord || parties[1] == "voir" {
		return false
	}
	a.mu.Lock()
	valable := a.accordOuvert && parties[2] == strconv.Itoa(a.accordNumero)
	a.accordOuvert = a.accordOuvert && !valable
	a.mu.Unlock()
	if !valable {
		if a.notifieur != nil {
			a.notifieur.Notifier("MarexGen", "Cette demande est déjà réglée.")
		}
		return true
	}
	a.Autoriser(parties[1] == "oui", false, false, false)
	if a.emetteur != nil {
		a.emetteur.Emit("accord:repondu", map[string]any{})
	}
	return true
}

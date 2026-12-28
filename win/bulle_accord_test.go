package main

import "testing"

type notifieurAccord struct {
	notifieurFactice
	corps, numero string
	entier        bool
}

func (n *notifieurAccord) NotifierAccord(corps, numero string, entier bool) {
	n.corps, n.numero, n.entier = corps, numero, entier
}

func TestAccordDansLaBulle(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	notif := &notifieurAccord{}
	app.notifieur = notif
	app.fenetre.definirCache(true)

	app.distribuer(map[string]any{"name": "autorisation_demandee", "resume": "Je clique sur « Envoyer » ?"})
	if !notif.entier || notif.corps != "Je clique sur « Envoyer » ?" {
		t.Fatalf("bulle : %+v", notif)
	}
	ancien := notif.numero
	if app.AccordBulle("accord:voir:"+ancien) || !app.AccordBulle("accord:oui:"+ancien) {
		t.Fatal("bouton mal compris")
	}
	if c := derniereCommande(t, pont); c["name"] != "autorisation_reponse" || c["autoriser"] != true || c["session"] != false {
		t.Fatalf("réponse : %v", c)
	}

	// Demande trop longue : jamais « Autoriser » sans l'avoir vue en entier.
	app.distribuer(map[string]any{"name": "autorisation_demandee", "sensible": "suppression", "extrait": "rm x"})
	if notif.entier || actionsAccord("1", false)[0].Content != "Voir la demande" {
		t.Fatal("accord aveugle proposé")
	}
	avant := nombreCommandes(pont)
	app.AccordBulle("accord:oui:" + ancien) // vieille bulle
	if nombreCommandes(pont) != avant {
		t.Fatal("une vieille bulle a répondu à la nouvelle demande")
	}
	app.distribuer(map[string]any{"name": "tour_fin"})
	app.AccordBulle("accord:oui:" + notif.numero)
	if nombreCommandes(pont) != avant {
		t.Fatal("accord donné après la fin")
	}
}

package main

import (
	"strings"
	"testing"

	toast "git.sr.ht/~jackmordaunt/go-toast/v2"
)

func argsReponse(titre, corps string) string {
	n := avecReponse(toast.Notification{Title: titre, Body: corps, Actions: actionsAlerte("x")})
	return n.Actions[len(n.Actions)-1].Arguments
}

func TestBulleGardeSesBoutonsEtGagneLeChamp(t *testing.T) {
	n := avecReponse(toast.Notification{Title: "Rappel", Body: "14 h", Actions: actionsAlerte("x")})
	if len(n.Inputs) != 1 || len(n.Actions) != 4 { // Windows : cinq boutons au plus
		t.Fatalf("champ ou boutons : %+v", n)
	}
	if fin := n.Actions[3]; fin.InputID != n.Inputs[0].ID || fin.Type != toast.Foreground {
		t.Fatalf("bouton Envoyer mal relié : %+v", fin)
	}
}

func TestReponseBulleSansOuvrirLaFenetre(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	notif := &notifieurFactice{}
	app.notifieur = notif
	app.motDePasse = "x"
	app.fenetre.definirCache(true)
	ouvertures := 0
	app.surAfficherCompact = func() { ouvertures++ }

	if app.ReponseBulle("agenda:ouvrir:x", "") {
		t.Fatal("un clic normal doit garder son chemin")
	}
	if !app.ReponseBulle(argsReponse("Visite chez le client", "Demain 10 h"), " décale à 15 h ") {
		t.Fatal("réponse non reconnue")
	}
	cmd := derniereCommande(t, pont)
	texte, _ := cmd["texte"].(string)
	if cmd["name"] != "send" || !strings.HasSuffix(texte, "\ndécale à 15 h") ||
		!strings.Contains(texte, "Visite chez le client — Demain 10 h") {
		t.Fatalf("message envoyé : %v", cmd)
	}
	id := cmd["id"].(int)
	app.distribuer(map[string]any{"name": "tour_debut", "tour": id})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "## Fait\n\n**Visite** à 15 h.\nCHOIX : oui | non"})
	app.distribuer(map[string]any{"name": "tour_fin", "tour": id})
	if ouvertures != 0 {
		t.Fatal("la fenêtre s'est ouverte")
	}
	if notif.nb() != 1 || notif.bulles[0] != [2]string{titreReponseSAM, "Fait\nVisite à 15 h."} {
		t.Fatalf("bulle de réponse : %q", notif.bulles)
	}
	// La suite de la conversation n'est pas précédée d'une citation.
	app.ReponseBulle(argsReponse(titreReponseSAM, "Fait"), "merci")
	if cmd := derniereCommande(t, pont); cmd["texte"] != "merci" {
		t.Fatalf("suite : %v", cmd)
	}
}

func TestReponseBulleRefusee(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	notif := &notifieurFactice{}
	app.notifieur = notif
	avant := nombreCommandes(pont)
	app.ReponseBulle(argsReponse("", ""), "bonjour") // coffre verrouillé
	app.motDePasse = "x"
	app.ReponseBulle(argsReponse("", ""), "/hajrudin")
	app.ReponseBulle(argsReponse("", ""), "   ")
	if nombreCommandes(pont) != avant {
		t.Fatal("rien ne devait partir")
	}
	if notif.nb() != 2 || notif.bulles[0][0] != titreNonEnvoye || !strings.Contains(notif.bulles[0][1], "bonjour") {
		t.Fatalf("avis : %q", notif.bulles)
	}
	app.ReponseBulle(argsReponse("", ""), "un secret")
	app.distribuer(map[string]any{"name": "erreur", "id": derniereCommande(t, pont)["id"], "message": "secret_bloque"})
	if notif.nb() != 3 || len(app.toursBulle) != 0 {
		t.Fatalf("erreur non signalée : %q", notif.bulles)
	}
}

func nombreCommandes(p *pontFactice) int {
	p.mu.Lock()
	defer p.mu.Unlock()
	return len(p.envoyees)
}

func derniereCommande(t *testing.T, p *pontFactice) map[string]any {
	t.Helper()
	p.mu.Lock()
	defer p.mu.Unlock()
	if len(p.envoyees) == 0 {
		t.Fatal("aucune commande envoyée")
	}
	return p.envoyees[len(p.envoyees)-1]
}

package main

import (
	"strings"
	"sync"
	"testing"
)

// Lot icône de notification : bulles seulement fenêtre cachée ou sans focus.

type notifieurFactice struct {
	mu     sync.Mutex
	bulles [][2]string
}

func (n *notifieurFactice) Notifier(titre, corps string) {
	n.mu.Lock()
	n.bulles = append(n.bulles, [2]string{titre, corps})
	n.mu.Unlock()
}

func (n *notifieurFactice) nb() int {
	n.mu.Lock()
	defer n.mu.Unlock()
	return len(n.bulles)
}

func appAvecNotifieur(t *testing.T) (*App, *notifieurFactice) {
	t.Helper()
	app, _, _, _ := nouvelleAppDeTest(t)
	notif := &notifieurFactice{}
	app.notifieur = notif
	return app, notif
}

func TestBulleTourFinFenetreCachee(t *testing.T) {
	app, notif := appAvecNotifieur(t)
	app.fenetre.definirCache(true)
	app.distribuer(map[string]any{"name": "tour_debut"})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "## Voici le résumé\nla suite"})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": " encore"})
	app.distribuer(map[string]any{"name": "tour_fin"})
	if notif.nb() != 1 {
		t.Fatalf("bulles = %d, attendu 1", notif.nb())
	}
	if notif.bulles[0][0] != "MarexGen a fini" || notif.bulles[0][1] != "Voici le résumé" {
		t.Fatalf("bulle = %q, attendu titre + 1re ligne nettoyée", notif.bulles[0])
	}
}

func TestPasDeBulleTourFinPremierPlan(t *testing.T) {
	app, notif := appAvecNotifieur(t)
	app.DefinirFocus(true) // visible + focus connu
	app.distribuer(map[string]any{"name": "tour_debut"})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "Réponse"})
	app.distribuer(map[string]any{"name": "tour_fin"})
	if notif.nb() != 0 {
		t.Fatalf("bulles = %d, attendu 0 au premier plan", notif.nb())
	}
}

func TestBulleAutorisationCacheeEtPremierPlan(t *testing.T) {
	app, notif := appAvecNotifieur(t)
	app.fenetre.definirCache(true)
	app.distribuer(map[string]any{"name": "autorisation_demandee", "code": "rm x"})
	if notif.nb() != 1 || notif.bulles[0][0] != "MarexGen attend ton accord" {
		t.Fatalf("bulles = %v, attendu 1 « attend ton accord »", notif.bulles)
	}
	app.DefinirFocus(true)
	app.distribuer(map[string]any{"name": "autorisation_demandee", "code": "rm y"})
	if notif.nb() != 1 {
		t.Fatalf("bulles = %d, attendu toujours 1 au premier plan", notif.nb())
	}
}

func TestBulleFocusJamaisSignale(t *testing.T) {
	// DefinirFocus jamais appelé : sans focus supposé, bulle de trop plutôt
	// que bulle manquée.
	app, notif := appAvecNotifieur(t)
	app.distribuer(map[string]any{"name": "tour_fin"})
	if notif.nb() != 1 {
		t.Fatalf("bulles = %d, attendu 1 (focus inconnu)", notif.nb())
	}
}

func TestAccumulateurRemisAZeroEtBorne(t *testing.T) {
	app, notif := appAvecNotifieur(t)
	app.fenetre.definirCache(true)
	// Tour 1 : ligne longue sans retour, bornée à 120 caractères.
	app.distribuer(map[string]any{"name": "tour_debut"})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "- " + strings.Repeat("a", 200)})
	app.distribuer(map[string]any{"name": "tour_fin"})
	if got := len([]rune(notif.bulles[0][1])); got != 120 {
		t.Fatalf("1re ligne = %d caractères, attendu 120", got)
	}
	// Tour 2 : accumulateur repart de zéro, pas de reste du tour 1.
	app.distribuer(map[string]any{"name": "tour_debut"})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "> Nouvelle réponse"})
	app.distribuer(map[string]any{"name": "tour_fin"})
	if notif.bulles[1][1] != "Nouvelle réponse" {
		t.Fatalf("bulle tour 2 = %q, attendu « Nouvelle réponse »", notif.bulles[1][1])
	}
}

func TestInfobulleSurTour(t *testing.T) {
	app, _ := appAvecNotifieur(t)
	var etats []bool
	app.surTour = func(enCours bool) { etats = append(etats, enCours) }
	app.distribuer(map[string]any{"name": "tour_debut"})
	app.distribuer(map[string]any{"name": "tour_fin"})
	if len(etats) != 2 || !etats[0] || etats[1] {
		t.Fatalf("surTour = %v, attendu [true false]", etats)
	}
}

// Lot 9 : le résumé du matin ne fait jamais surgir la fenêtre ; sa fin
// donne une bulle dédiée (fenêtre cachée).
func TestResumeMatinPasDAffichageAutoEtBulleDediee(t *testing.T) {
	app, notif := appAvecNotifieur(t)
	affiche := 0
	app.surAfficherCompact = func() { affiche++ }
	app.fenetre.definirCache(true)
	app.distribuer(map[string]any{"name": "tour_debut", "resume_matin": true})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "Trois tâches aujourd'hui.\n"})
	app.distribuer(map[string]any{"name": "tour_fin", "resume_matin": true})
	if affiche != 0 {
		t.Fatalf("la fenêtre ne doit pas surgir pour le résumé du matin (%d)", affiche)
	}
	if notif.nb() != 1 || notif.bulles[0][0] != "Ton résumé du matin est prêt" ||
		notif.bulles[0][1] != "Trois tâches aujourd'hui." {
		t.Fatalf("bulles = %v", notif.bulles)
	}
}

// Lot 19-51 : résultat des agents — une seule bulle « Résultat :
// titre », fenêtre pas au premier plan, que tour_fin arrive ou
// seulement agents_resultat_pret (tour discret).
func TestNotificationResultatAgentsUneFois(t *testing.T) {
	app, notif := appAvecNotifieur(t)
	app.fenetre.definirCache(true)
	app.distribuer(map[string]any{"name": "tour_debut"})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "Résultat : Prix\nVoici le prix."})
	app.distribuer(map[string]any{"name": "tour_fin", "session": "s1",
		"notification_titre": "Résultat : Prix"})
	app.distribuer(map[string]any{"name": "agents_resultat_pret", "session": "s1",
		"groupe_id": "g1", "titre": "Prix", "texte": "Résultat prêt : Prix"})
	if notif.nb() != 1 || notif.bulles[0][0] != "Résultat : Prix" {
		t.Fatalf("une seule bulle « Résultat : Prix » attendue : %v", notif.bulles)
	}
}

func TestNotificationResultatAgentsDiscret(t *testing.T) {
	app, notif := appAvecNotifieur(t)
	app.fenetre.definirCache(true)
	app.distribuer(map[string]any{"name": "agents_resultat_pret", "session": "s2",
		"groupe_id": "g2", "titre": "Autonomie", "texte": "Résultat prêt : Autonomie"})
	if notif.nb() != 1 || notif.bulles[0][0] != "Résultat : Autonomie" {
		t.Fatalf("bulle du tour discret : %v", notif.bulles)
	}
}

func TestNotificationResultatAgentsPremierPlan(t *testing.T) {
	app, notif := appAvecNotifieur(t)
	app.DefinirFocus(true)
	app.distribuer(map[string]any{"name": "agents_resultat_pret", "session": "s3",
		"groupe_id": "g3", "titre": "Prix", "texte": "Résultat prêt : Prix"})
	app.distribuer(map[string]any{"name": "tour_fin", "session": "s3",
		"notification_titre": "Résultat : Prix"})
	if notif.nb() != 0 {
		t.Fatalf("aucune bulle au premier plan : %v", notif.bulles)
	}
}

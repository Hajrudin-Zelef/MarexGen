package main

import (
	"marexgen/win/navigateur"
)

// Lot 14c : navigateur de SAM en direct dans le chat. Le gestionnaire vit en
// Go (côté app) ; le pont ne fait que fournir le flux d'événements du tour.
// Les images restent en mémoire, ne touchent ni session ni journal ni modèle.

func (a *App) emettreDirect(ev navigateur.Evenement) {
	if a.emetteur == nil {
		return
	}
	donnees := map[string]any{"etat": ev.Etat}
	if ev.Titre != "" {
		donnees["titre"] = ev.Titre
	}
	if ev.Domaine != "" {
		donnees["domaine"] = ev.Domaine
	}
	if ev.Image != "" {
		donnees["image"] = ev.Image
	}
	if ev.Message != "" {
		donnees["message"] = ev.Message
	}
	a.emetteur.Emit("pont:navigateur_direct", donnees)
}

// observerDirect : alimente le gestionnaire depuis les événements du pont.
// Non bloquant : Texte/Sortie ne lancent aucune commande browse.
func (a *App) observerDirect(nom string, ev map[string]any) {
	if a.direct == nil {
		return
	}
	switch nom {
	case "tour_debut":
		a.direct.DebutTour()
	case "texte_delta":
		if t, ok := ev["texte"].(string); ok {
			a.direct.Texte(t)
		}
	case "exec_output", "ligne", "ligne_propre":
		if t, ok := ev["texte"].(string); ok {
			a.direct.Sortie(t)
		}
	case "tour_fin":
		a.direct.FinTour("fin de tour")
	case "session_chargee":
		a.direct.FinTour("changement de session")
	}
}

// definirDirectActif : réglage « Voir le navigateur en direct ». Éteint →
// arrêt immédiat de toute capture (aucun enregistrement lancé).
func (a *App) definirDirectActif(actif bool) {
	a.directActif.Store(actif)
	if !actif && a.direct != nil {
		a.direct.Suspendre("réglage éteint")
	}
}

// MasquerDirect : bouton Masquer (pour ce tour) — la capture est arrêtée.
func (a *App) MasquerDirect() {
	if a.direct != nil {
		a.direct.Masquer()
	}
}

// suspendreDirect : fenêtre cachée / pont mort — capture arrêtée.
func (a *App) suspendreDirect(cause string) {
	if a.direct != nil {
		a.direct.Suspendre(cause)
	}
}

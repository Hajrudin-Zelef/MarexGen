package presence

// Le cycle : à chaque pas, si le créneau est venu, on décide —
// montrer ou se taire. Dans les deux cas le prochain créneau
// repart de maintenant : un message sauté (silence, nuit, pause)
// n'est jamais rattrapé en rafale.

import (
	"log"
	"time"
)

// Verifier : un passage du moteur. Vrai si un message est parti.
// Appelé par la boucle de Demarrer ; exporté pour les tests.
func (m *Moteur) Verifier() bool {
	maintenant := m.maintenant()

	m.mu.Lock()
	m.chargerVerrouille()
	if m.etatIllisible || maintenant.Before(m.prochain) {
		m.mu.Unlock()
		return false
	}
	// Créneau venu : le suivant repart de maintenant, quoi qu'il
	// arrive ensuite (silence compris).
	m.prochain = maintenant.Add(m.frequenceVerrouille())
	reglages := m.etat.Reglages
	silenceDemarrageEnCours := maintenant.Before(m.silenceJusqua)
	m.mu.Unlock()

	if raison := m.raisonSilence(maintenant, reglages, silenceDemarrageEnCours); raison != "" {
		return false
	}

	// Articles et catégorie d'appli : lectures hors verrou.
	var articles []ArticleInfo
	if reglages.Info && m.deps.Articles != nil {
		articles = m.deps.Articles()
	}
	categorieAppli := ""
	if reglages.Astuce && m.deps.AppliOuverte != nil {
		if processus, err := m.deps.AppliOuverte(); err == nil {
			categorieAppli = CategoriePourProcessus(processus)
		}
		// Erreur : pas de priorité, rotation — pas un silence.
	}

	m.mu.Lock()
	msg, ok := m.choisirVerrouille(articles, categorieAppli)
	if !ok {
		m.mu.Unlock()
		return false
	}
	cachee := m.deps.FenetreCachee != nil && m.deps.FenetreCachee()
	if cachee {
		// Une seule bulle en attente, jamais deux rapprochées
		// (go-toast ne sait pas remplacer une bulle).
		if m.deps.Notifier == nil ||
			(m.notifID != "" && maintenant.Sub(m.notifLe) < delaiMiniNotification) {
			m.mu.Unlock()
			return false
		}
	} else if m.deps.Afficher == nil {
		m.mu.Unlock()
		return false
	}
	// Marqué vu avant l'affichage (persisté) : un plantage pendant
	// l'affichage ne reproposera pas le même message au redémarrage.
	// Si la bulle ne part pas, on dé-marque ci-dessous.
	if m.etat.Vus == nil {
		m.etat.Vus = map[string]time.Time{}
	}
	m.etat.Vus[msg.ID] = maintenant
	sorteAvant := m.etat.DerniereSorte
	m.etat.DerniereSorte = msg.Sorte
	if cachee {
		m.notifID = msg.ID
		m.notifLe = maintenant
	}
	m.sauverVerrouille()
	m.mu.Unlock()

	if cachee {
		if m.deps.Notifier(msg) {
			return true
		}
		// Bulle refusée par Windows : pas vue, elle reviendra à un
		// prochain créneau (pas tout de suite : pas de rafale).
		m.mu.Lock()
		if vu, ok := m.etat.Vus[msg.ID]; ok && vu.Equal(maintenant) {
			delete(m.etat.Vus, msg.ID)
		}
		if m.etat.DerniereSorte == msg.Sorte {
			m.etat.DerniereSorte = sorteAvant
		}
		if m.notifID == msg.ID {
			m.notifID = ""
			m.notifLe = time.Time{}
		}
		m.sauverVerrouille()
		m.mu.Unlock()
		log.Printf("présence : bulle non partie (%s)", msg.ID)
		return false
	}
	m.deps.Afficher(msg)
	return true
}

// raisonSilence : pourquoi se taire à cet instant, "" si on peut
// montrer. Ordre : réglages d'abord (gratuit), sondes ensuite.
// Une sonde en erreur vaut silence.
func (m *Moteur) raisonSilence(maintenant time.Time, reglages Reglages, silenceDemarrageEnCours bool) string {
	switch {
	case !reglages.Active:
		return "désactivée"
	case reglages.enPause(maintenant):
		return "pause"
	case reglages.enNuit(maintenant):
		return "nuit"
	case silenceDemarrageEnCours:
		return "démarrage ou veille récente"
	case m.deps.Deverrouille != nil && !m.deps.Deverrouille():
		return "coffre verrouillé"
	case m.samOccupe(maintenant):
		return "SAM occupé"
	case m.deps.AlerteRecente != nil && m.deps.AlerteRecente():
		return "alerte récente"
	}
	if m.deps.PleinEcran != nil {
		plein, err := m.deps.PleinEcran()
		if err != nil || plein {
			return "plein écran ou illisible"
		}
	}
	if m.deps.MicroCamera != nil {
		utilises, err := m.deps.MicroCamera()
		if err != nil || utilises {
			return "micro ou caméra utilisés ou illisibles"
		}
	}
	if m.deps.Inactivite != nil {
		duree, err := m.deps.Inactivite()
		if err != nil || duree >= inactiviteMax {
			return "inactivité ou illisible"
		}
	}
	return ""
}

package main

import (
	"sync"
	"time"

	"marexgen/win/socle"
)

// Barre mini (lot 7b, corrigé) : le passage compact → mini est décidé ici,
// avec des faits Windows (curseur au-dessus de la fenêtre ; fenêtre au
// premier plan ET saisie clavier/souris récente). L'ancienne décision côté
// frontend exigeait « pas de focus » : après le clic sur Mode compact la
// fenêtre garde le focus (et WebView2 ne signale pas toujours blur), donc la
// minuterie n'était jamais armée.

const (
	delaiMini      = 20 * time.Second
	pasInactivite  = time.Second
	tourMaxBlocage = 10 * time.Minute // tour sans tour_fin (pont tombé) : ne bloque plus au-delà
)

// SondeUsage : le panneau est-il utilisé en ce moment ? ok=false = inconnu
// (fenêtre introuvable, hors Windows) : considéré comme utilisé, jamais de
// réduction à l'aveugle.
type SondeUsage interface {
	Utilise() (utilise, ok bool)
}

// suiviInactivite : protégé par son propre verrou (appelé depuis la boucle
// et depuis distribuer, sans dépendre de a.mu).
type suiviInactivite struct {
	mu         sync.Mutex
	derniere   time.Time // dernier usage vu, ou entrée en compact
	enCompact  bool      // mode compact vu au pas précédent
	tourDepuis time.Time // zéro hors tour
}

func (s *suiviInactivite) tour(enCours bool, maintenant time.Time) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if enCours {
		s.tourDepuis = maintenant
		return
	}
	s.tourDepuis = time.Time{}
	s.derniere = maintenant // la réponse vient d'arriver : 20 s pour la lire
}

// verifierInactivite : un pas de la surveillance. Rend true si la fenêtre
// est passée en mini. Testable : horloge et sonde injectées.
func (a *App) verifierInactivite(maintenant time.Time) bool {
	s := &a.inactivite
	compact := a.fenetre.modeActuel() == modeCompact && !a.fenetre.estCache()
	utilise, ok := true, false
	if compact && a.sondeUsage != nil {
		utilise, ok = a.sondeUsage.Utilise()
	}
	s.mu.Lock()
	if !compact {
		s.enCompact = false
		s.mu.Unlock()
		return false
	}
	if !s.enCompact || !ok || utilise ||
		(!s.tourDepuis.IsZero() && maintenant.Sub(s.tourDepuis) < tourMaxBlocage) {
		s.enCompact = true
		s.derniere = maintenant
		s.mu.Unlock()
		return false
	}
	inactif := maintenant.Sub(s.derniere) >= delaiMini
	s.mu.Unlock()
	if !inactif {
		return false
	}
	a.changerMode(modeMini)
	return a.fenetre.modeActuel() == modeMini
}

// surveillerInactivite : boucle d'une seconde jusqu'à stop (main, OnStartup).
func (a *App) surveillerInactivite(stop <-chan struct{}) {
	t := time.NewTicker(pasInactivite)
	defer t.Stop()
	for {
		select {
		case <-stop:
			return
		case <-t.C:
			socle.Proteger("inactivité", func() { a.verifierInactivite(time.Now()) })
		}
	}
}

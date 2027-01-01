package bridge

import (
	"sync"
	"time"

	"marexgen/win/socle"
)

// États du superviseur, exposés pour l'UI.
const (
	EtatActif  = "actif"  // supervision en cours (relances possibles)
	EtatEpuise = "epuise" // tentativesMax échecs : plus de relance, échec définitif
)

// tentativesMax : nombre de tentatives de lancement avant épuisement.
const tentativesMax = 5

// seuilSainDefaut : durée de vie saine au-delà de laquelle un crash repart
// du compteur 1 — 5 crashes étalés sur des semaines ne doivent pas épuiser
// la supervision (lot stabilité).
const seuilSainDefaut = 60 * time.Second

// Superviseur relance le pont quand son processus meurt. Après chaque mort,
// un événement de crash portant le compteur de tentatives (1..5) est publié
// sur Crashes() et le pont est relancé après un backoff 1 s → 2 s → 4 s
// (plafonné à 4 s). Un pont qui a tourné au moins seuilSain avant de mourir
// repart du compteur 1. Après tentativesMax échecs rapprochés, l'état passe
// à EtatEpuise et la boucle attend un Relancer() manuel (bouton UI) ou
// l'arrêt. Un arrêt volontaire (Arreter) ne compte pas comme un crash.
//
// À la Task 7, la couche Wails s'abonnera à Crashes() pour émettre
// `pont:crash` (avec le compteur) vers le frontend — tant que Wails n'est pas
// là, Crashes() est le point d'abonnement.
type Superviseur struct {
	pont      ProcessusPont
	delai     func(tentative int) time.Duration // backoff, injectable pour les tests
	seuilSain time.Duration                     // vie saine avant reset du compteur (tests)
	crashes   chan int
	stop      chan struct{}
	relance   chan struct{} // Relancer() manuel depuis l'état épuisé

	demarre    bool
	fermerStop sync.Once
	fermerFini sync.Once
	fini       chan struct{} // fermé quand la boucle est terminée

	mu     sync.Mutex
	etat   string
	arrete bool
}

// NouveauSuperviseur prépare la supervision d'un pont lancé par cmdPython
// (p. ex. "python src/bridge.py") dans travailDir.
func NouveauSuperviseur(cmdPython, travailDir string) *Superviseur {
	return nouveauSuperviseur(NouveauPont(cmdPython, travailDir))
}

// NouveauSuperviseurPour prépare la supervision d'un pont déjà créé. La couche
// Wails doit superviser LE pont auquel elle parle (même instance) — jamais un
// doublon construit par une deuxième commande cmdPython.
func NouveauSuperviseurPour(pont ProcessusPont) *Superviseur {
	return nouveauSuperviseur(pont)
}

// nouveauSuperviseur : variante interne à unité injectable, pour les tests.
func nouveauSuperviseur(pont ProcessusPont) *Superviseur {
	return &Superviseur{
		pont:      pont,
		delai:     delaiDefaut,
		seuilSain: seuilSainDefaut,
		crashes:   make(chan int, 16),
		stop:      make(chan struct{}),
		relance:   make(chan struct{}, 1),
		fini:      make(chan struct{}),
		etat:      EtatActif,
	}
}

// delaiDefaut : backoff 1 s → 2 s → 4 s, plafonné à 4 s — le délai qui suit
// le crash numéro `tentative` (tentative 1 → 1 s, 2 → 2 s, 3 → 4 s, au-delà
// plafonné).
func delaiDefaut(tentative int) time.Duration {
	d := time.Second << (tentative - 1)
	if d > 4*time.Second {
		d = 4 * time.Second
	}
	return d
}

// Demarrer lance la boucle de supervision en arrière-plan. Idempotent : un
// deuxième appel sans effet.
func (s *Superviseur) Demarrer() {
	s.mu.Lock()
	if s.demarre {
		s.mu.Unlock()
		return
	}
	s.demarre = true
	s.mu.Unlock()
	go socle.Proteger("relance de SAM", s.boucle)
}

// boucle : démarre le pont, attend sa mort, publie le crash, relance après
// backoff — jusqu'à l'arrêt volontaire. À l'épuisement, elle attend un
// Relancer() manuel (compteur reparti à 1) au lieu de mourir.
func (s *Superviseur) boucle() {
	defer s.fermerFini.Do(func() { close(s.fini) })
	tentative := 1
	for {
		if tentative > 1 {
			select {
			case <-time.After(s.delai(tentative - 1)):
			case <-s.stop:
				return
			}
		}
		if s.estArrete() {
			return
		}
		// Une erreur de lancement (binaire absent…) est comptée comme un
		// crash : Attendre renverra immédiatement sur un pont jamais démarré.
		debut := time.Now()
		_ = s.pont.Demarrer()
		_ = s.pont.Attendre()
		if s.estArrete() {
			return
		}
		if time.Since(debut) >= s.seuilSain {
			tentative = 1 // vie saine : ce crash repart du compteur 1
		}
		if tentative == tentativesMax {
			s.mu.Lock()
			s.etat = EtatEpuise
			s.mu.Unlock()
		}
		s.emettreCrash(tentative)
		if tentative == tentativesMax {
			select {
			case <-s.relance:
				tentative = 1
				continue
			case <-s.stop:
				return
			}
		}
		tentative++
	}
}

// Relancer relance manuellement la supervision depuis l'état épuisé :
// repasse "actif", compteur à 1, la boucle repart sans backoff. Sans effet
// (false) si la supervision est déjà active ou arrêtée.
func (s *Superviseur) Relancer() bool {
	s.mu.Lock()
	if s.etat != EtatEpuise || s.arrete || !s.demarre {
		s.mu.Unlock()
		return false
	}
	s.etat = EtatActif
	s.mu.Unlock()
	select {
	case s.relance <- struct{}{}:
	default:
	}
	return true
}

// estArrete : arrêt volontaire déjà demandé ?
func (s *Superviseur) estArrete() bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.arrete
}

// emettreCrash publie le compteur de tentatives sur Crashes() ; si personne
// ne lit et que la file est pleine, l'événement est perdu (l'état Etat()
// reste la source de vérité, comme le crash lui-même).
func (s *Superviseur) emettreCrash(tentative int) {
	select {
	case s.crashes <- tentative:
	default:
	}
}

// Crashes renvoie le canal des crashes : à chaque mort du pont, le compteur
// de tentatives (1..5) y est publié. C'est l'équivalent Task 7 de
// l'événement Wails `pont:crash` — la couche Wails s'y abonnera pour
// l'émettre vers le frontend.
func (s *Superviseur) Crashes() <-chan int { return s.crashes }

// Etat renvoie EtatActif ("actif", supervision en cours) ou EtatEpuise
// ("epuise", 5 tentatives échouées, plus de relance).
func (s *Superviseur) Etat() string {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.etat
}

// Arreter stoppe la supervision : le pont en cours est arrêté (volontaire,
// donc sans crash), la boucle se termine. Bloque jusqu'à la fin de la boucle.
// Idempotent ; sans effet si Demarrer n'a jamais été appelé.
func (s *Superviseur) Arreter() {
	s.mu.Lock()
	demarre := s.demarre
	if !s.arrete {
		s.arrete = true
		if demarre {
			s.fermerStop.Do(func() { close(s.stop) })
		}
	}
	s.mu.Unlock()
	if !demarre {
		return
	}
	s.pont.Arreter() // réveille le Attendre de la boucle
	<-s.fini
}

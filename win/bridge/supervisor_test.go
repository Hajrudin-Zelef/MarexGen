package bridge

import (
	"errors"
	"sync"
	"testing"
	"time"
)

// uniteFausse : ProcessusPont de test injectable — pas de vrai Python.
type uniteFausse struct {
	uneFois sync.Once
	termine chan struct{}
	errFin  error

	mu   sync.Mutex
	nDem int
}

func uniteSaine() *uniteFausse {
	return &uniteFausse{termine: make(chan struct{})} // vivant jusqu'à Arreter
}

func uniteQuiMeurt(err error) *uniteFausse {
	u := &uniteFausse{termine: make(chan struct{})}
	u.mourir(err)
	return u
}

func (u *uniteFausse) mourir(err error) {
	u.uneFois.Do(func() {
		u.errFin = err
		close(u.termine)
	})
}

func (u *uniteFausse) Demarrer() error {
	u.mu.Lock()
	defer u.mu.Unlock()
	u.nDem++
	return nil
}

func (u *uniteFausse) Attendre() error {
	<-u.termine
	return u.errFin
}

func (u *uniteFausse) Arreter() { u.mourir(errors.New("arrêté")) }

func (u *uniteFausse) demarrages() int {
	u.mu.Lock()
	defer u.mu.Unlock()
	return u.nDem
}

func supRapide(p ProcessusPont) *Superviseur {
	s := nouveauSuperviseur(p)
	s.delai = func(int) time.Duration { return time.Millisecond }
	return s
}

// RED : un pont qui meurt est relancé — la même unité est redémarrée (design
// Pont redémarrable) — avec un événement de crash par mort portant le
// compteur de tentatives (1, 2, …), l'ancêtre de `pont:crash`.
func TestSuperviseurRelanceApresCrash(t *testing.T) {
	u := uniteQuiMeurt(errors.New("exit 1"))
	s := supRapide(u)
	s.Demarrer()
	defer s.Arreter()

	for i := 1; i <= 2; i++ {
		c := <-s.Crashes()
		if c != i {
			t.Fatalf("crash = %d, veux %d (compteur séquentiel)", c, i)
		}
	}
	// Le 3e démarrage (relance après le 2e crash) suit le backoff : on
	// l'attend avec un petit deadline plutôt qu'une assertion immédiate.
	deadline := time.Now().Add(time.Second)
	for u.demarrages() < 3 {
		if time.Now().After(deadline) {
			t.Fatalf("démarrages = %d, veux 3 (initiale + 2 relances)", u.demarrages())
		}
		time.Sleep(5 * time.Millisecond)
	}
}

// RED : un pont sain (comme `sh -c "sleep 30"`) n'est jamais relancé et
// n'émet aucun crash.
func TestSuperviseurProcessusSainPasRelance(t *testing.T) {
	u := uniteSaine() // l'équivalent d'un `sh -c "sleep 30"` injecté
	s := supRapide(u)
	s.Demarrer()

	time.Sleep(150 * time.Millisecond)
	if u.demarrages() != 1 {
		t.Fatalf("démarrages = %d, veux 1 (pas de relance d'un pont sain)", u.demarrages())
	}
	select {
	case c := <-s.Crashes():
		t.Fatalf("crash inattendu %d", c)
	default:
	}
	s.Arreter()
}

// RED : après 5 échecs, état "epuise" exposé pour l'UI, plus aucune relance
// (5 tentatives, pas une de plus).
func TestSuperviseurEpuiseApres5Echecs(t *testing.T) {
	u := uniteQuiMeurt(errors.New("exit 1"))
	s := supRapide(u)
	s.Demarrer()
	defer s.Arreter()

	for i := 1; i <= 5; i++ {
		if c := <-s.Crashes(); c != i {
			t.Fatalf("crash = %d, veux %d", c, i)
		}
	}
	if s.Etat() != EtatEpuise {
		t.Fatalf("état = %q, veux %q après 5 échecs", s.Etat(), EtatEpuise)
	}
	if n := u.demarrages(); n != 5 {
		t.Fatalf("démarrages = %d, veux exactement 5", n)
	}
	select {
	case <-s.fini:
	default:
		t.Fatal("la boucle de supervision tourne encore après épuisement")
	}
}

// RED : le backoff par défaut croît 1 s → 2 s → 4 s et plafonne à 4 s.
func TestDelaiDefaut(t *testing.T) {
	attendus := []time.Duration{time.Second, 2 * time.Second, 4 * time.Second, 4 * time.Second, 4 * time.Second}
	for tentative, veux := range attendus {
		if d := delaiDefaut(tentative + 1); d != veux {
			t.Fatalf("delaiDefaut(%d) = %v, veux %v", tentative+1, d, veux)
		}
	}
}

// RED : un arrêt volontaire (Arreter) ne compte pas comme un crash : aucun
// événement de crash après l'arrêt d'un pont sain.
func TestSuperviseurArretVolontaireSansCrash(t *testing.T) {
	u := uniteSaine()
	s := supRapide(u)
	s.Demarrer()

	time.Sleep(50 * time.Millisecond)
	s.Arreter()
	if u.demarrages() != 1 {
		t.Fatalf("démarrages = %d, veux 1", u.demarrages())
	}
	select {
	case c := <-s.Crashes():
		t.Fatalf("crash inattendu %d (l'arrêt volontaire n'est pas un crash)", c)
	default:
	}
}

// RED : intégration sur un vrai processus — un `sh -c "exit 1"` est relancé
// (1 crash publié), l'arrêt volontaire qui suit reste sans crash.
func TestSuperviseurReelRelanceProcessusMort(t *testing.T) {
	s := NouveauSuperviseur("sh -c true", t.TempDir())
	s.delai = func(int) time.Duration { return time.Millisecond }
	s.Demarrer()

	if c := <-s.Crashes(); c != 1 {
		t.Fatalf("crash = %d, veux 1", c)
	}
	s.Arreter()
	if s.Etat() != EtatActif {
		t.Fatalf("état = %q, veux %q", s.Etat(), EtatActif)
	}
}

// RED : intégration — un processus sain (`sleep 30`) n'émet aucun crash.
func TestSuperviseurReelProcessusSain(t *testing.T) {
	grace := delaiGrace // `sleep 30` ignore stdin : raccourcir la grâce du kill
	delaiGrace = 20 * time.Millisecond
	defer func() { delaiGrace = grace }()

	s := NouveauSuperviseur("sleep 30", t.TempDir())
	s.Demarrer()

	time.Sleep(150 * time.Millisecond)
	select {
	case c := <-s.Crashes():
		t.Fatalf("crash inattendu %d", c)
	default:
	}
	s.Arreter()
}

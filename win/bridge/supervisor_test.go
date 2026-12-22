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
	// Lot stabilité : la boucle ne meurt plus à l'épuisement, elle attend
	// un Relancer() manuel (ou Arreter, via le defer).
	select {
	case <-s.fini:
		t.Fatal("la boucle s'est terminée à l'épuisement : Relancer() ne pourrait plus la relancer")
	default:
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

// uniteDelai : pont factice dont chaque vie meurt après un délai fixe —
// simule un pont sain un moment puis crash (lot stabilité).
type uniteDelai struct {
	delai time.Duration

	mu      sync.Mutex
	nDem    int
	termine chan struct{}
	arrete  bool
}

func (u *uniteDelai) Demarrer() error {
	u.mu.Lock()
	u.nDem++
	termine := make(chan struct{})
	u.termine = termine
	u.mu.Unlock()
	go func() {
		time.Sleep(u.delai)
		u.mu.Lock()
		defer u.mu.Unlock()
		if !u.arrete && u.termine == termine {
			close(termine)
			u.termine = nil
		}
	}()
	return nil
}

func (u *uniteDelai) Attendre() error {
	u.mu.Lock()
	termine := u.termine
	u.mu.Unlock()
	if termine == nil {
		return errors.New("exit 1")
	}
	<-termine
	return errors.New("exit 1")
}

func (u *uniteDelai) Arreter() {
	u.mu.Lock()
	defer u.mu.Unlock()
	u.arrete = true
	if u.termine != nil {
		close(u.termine)
		u.termine = nil
	}
}

// Lot stabilité : un pont qui a tourné au moins seuilSain avant de mourir
// repart du compteur 1 — des crashes étalés n'épuisent jamais la supervision.
func TestSuperviseurCrashApresVieSaineCompteurRemisA1(t *testing.T) {
	u := &uniteDelai{delai: 80 * time.Millisecond}
	s := supRapide(u)
	s.seuilSain = 50 * time.Millisecond // injecté court (prod : 60 s)
	s.Demarrer()
	defer s.Arreter()

	for i := 1; i <= 3; i++ {
		select {
		case c := <-s.Crashes():
			if c != 1 {
				t.Fatalf("crash n°%d = %d, veux 1 (compteur remis après vie saine)", i, c)
			}
		case <-time.After(2 * time.Second):
			t.Fatalf("crash n°%d jamais publié", i)
		}
	}
	if s.Etat() != EtatActif {
		t.Fatalf("état = %q, veux %q (jamais épuisé après des vies saines)", s.Etat(), EtatActif)
	}
}

// Lot stabilité : Relancer() depuis l'état épuisé repasse actif, compteur à
// 1, et la boucle repart ; sans effet tant que la supervision est active.
func TestSuperviseurRelancerDepuisEpuise(t *testing.T) {
	u := uniteQuiMeurt(errors.New("exit 1"))
	s := supRapide(u)
	s.Demarrer()
	defer s.Arreter()

	if s.Relancer() {
		t.Fatal("Relancer() = true alors que la supervision est active, veux sans effet")
	}
	for i := 1; i <= 5; i++ {
		if c := <-s.Crashes(); c != i {
			t.Fatalf("crash = %d, veux %d", c, i)
		}
	}
	if s.Etat() != EtatEpuise {
		t.Fatalf("état = %q, veux %q", s.Etat(), EtatEpuise)
	}

	if !s.Relancer() {
		t.Fatal("Relancer() = false depuis l'état épuisé, veux true")
	}
	if s.Etat() != EtatActif {
		t.Fatalf("état après Relancer = %q, veux %q", s.Etat(), EtatActif)
	}
	select {
	case c := <-s.Crashes():
		if c != 1 {
			t.Fatalf("crash après relance = %d, veux 1 (compteur reparti)", c)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("aucun redémarrage après Relancer()")
	}
	if n := u.demarrages(); n < 6 {
		t.Fatalf("démarrages = %d, veux au moins 6 (5 + relance manuelle)", n)
	}
}

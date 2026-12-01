package bridge

import (
	"bufio"
	"bytes"
	"errors"
	"os"
	"reflect"
	"testing"
	"time"
)

// TestMain sert aussi de processus pont factice (pattern "helper process" :
// le binaire de test se relance lui-même comme enfant — pas de dépendance à
// un shell ni à un Python, déterministe sur toutes les machines).
func TestMain(m *testing.M) {
	switch os.Getenv("PONT_FACTICE") {
	case "ligne-longue":
		// Émet une ligne de 2 Mo sans '\n' (le Scanner s'étouffe à 1 Mo),
		// puis reste bloqué sur stdin : seul un kill côté Go peut terminer
		// ce processus. Si le lecteur publiait la fin sans tuer, un
		// superviseur relancerait un doublon pendant que celui-ci vit.
		_, _ = os.Stdout.Write(bytes.Repeat([]byte("a"), 2<<20))
		_ = os.Stdout.Sync()
		_, _ = os.Stdin.Read(make([]byte, 1)) // bloque jusqu'au kill / EOF
		os.Exit(0)
	}
	os.Exit(m.Run())
}

// RED : NouveauPont doit découper cmdPython en argv et fixer le répertoire de
// travail (cmd.Dir) — sans mot de passe ni guillemets dans la commande.
func TestNouveauPontDecoupeCommande(t *testing.T) {
	p := NouveauPont("python src/bridge.py", "/racine/projet")
	if len(p.argv) != 2 || p.argv[0] != "python" || p.argv[1] != "src/bridge.py" {
		t.Fatalf("argv = %v, veux [python src/bridge.py]", p.argv)
	}
	if p.dir != "/racine/projet" {
		t.Fatalf("dir = %q, veux /racine/projet", p.dir)
	}
}

// Découpage guillemets (ruling Task 7) : strings.Fields casse sur un chemin
// Python contenant des espaces. Convention figée : cmdPython en forme quotée
// shell — un segment entre guillemets doubles ou simples forme un seul mot,
// les backslashes de chemins Windows restent tels quels (pas d'échappement).
func TestNouveauPontDecoupeGuillemets(t *testing.T) {
	cas := []struct {
		nom      string
		commande string
		veux     []string
	}{
		{"chemin Windows avec espaces", `"C:\Program Files\Python\python.exe" src/bridge.py`,
			[]string{`C:\Program Files\Python\python.exe`, "src/bridge.py"}},
		{"sans guillemets (comportement historique)", "python src/bridge.py",
			[]string{"python", "src/bridge.py"}},
		{"chemin Unix quoté", "'/opt/mon python/python3' src/bridge.py",
			[]string{"/opt/mon python/python3", "src/bridge.py"}},
		{"guillemets dans le sens python", `python "src/bridge.py"`,
			[]string{"python", "src/bridge.py"}},
	}
	for _, c := range cas {
		p := NouveauPont(c.commande, "/racine")
		if !reflect.DeepEqual(p.argv, c.veux) {
			t.Errorf("%s : argv = %q, veux %q", c.nom, p.argv, c.veux)
		}
	}
}

// Anomalie de revue (Important 1) : une ligne > 1 Mo fait sortir la boucle de
// lecture avec bufio.ErrTooLong alors que le processus est VIVANT. Le lecteur
// doit tuer le pont AVANT de publier la fin : Attendre renvoie une erreur qui
// enveloppe bufio.ErrTooLong, et le processus est mort à ce moment — le
// superviseur ne peut donc pas relancer un doublon pendant que l'ancien vit.
func TestPontTueSurLigneTropLongue(t *testing.T) {
	t.Setenv("PONT_FACTICE", "ligne-longue")
	p := nouveauPont([]string{os.Args[0]}, "", &bytes.Buffer{})
	if err := p.Demarrer(); err != nil {
		t.Fatalf("Demarrer : %v", err)
	}
	t.Cleanup(p.Arreter) // filet de sécurité si le lecteur ne tue pas

	type fin struct{ err error }
	publiee := make(chan fin, 1)
	go func() { publiee <- fin{p.Attendre()} }()

	select {
	case r := <-publiee:
		if r.err == nil {
			t.Fatal("Attendre = nil : la fin a été publiée comme sortie propre")
		}
		if !errors.Is(r.err, bufio.ErrTooLong) {
			t.Fatalf("errFin = %v, veux une erreur enveloppant bufio.ErrTooLong", r.err)
		}
	case <-time.After(3 * time.Second):
		t.Fatal("Attendre bloqué 3 s : le lecteur n'a pas tué le pont sur la ligne trop longue")
	}

	// Invariant anti-doublon : au moment où la fin est publiée (termine
	// fermé), le processus courant est déjà mort (le factice ne sort jamais
	// tout seul — il est bloqué sur stdin, seul le kill le termine).
	p.mu.Lock()
	cmd := p.cmd
	p.mu.Unlock()
	if cmd == nil || cmd.ProcessState == nil {
		t.Fatal("processus encore vivant à la publication de la fin : un superviseur relancerait un doublon")
	}
}

// Même anomalie vue du superviseur, backoff instantané : chaque tentative
// rencontre l'anomalie, est tuée proprement par le lecteur, puis relancée —
// jusqu'à l'épuisement des 5 tentatives, sans hang ni doublon vivant.
func TestSuperviseurSurLigneTropLongue(t *testing.T) {
	t.Setenv("PONT_FACTICE", "ligne-longue")
	p := nouveauPont([]string{os.Args[0]}, "", &bytes.Buffer{})
	s := nouveauSuperviseur(p)
	s.delai = func(int) time.Duration { return 0 }
	s.Demarrer()
	defer s.Arreter()

	crashe := 0
	deadline := time.After(3 * time.Second)
	for crashe < tentativesMax {
		select {
		case <-s.Crashes():
			crashe++
		case <-deadline:
			t.Fatalf("%d crash(s) en 3 s, veux %d : la relance est bloquée ou l'ancien pont traîne", crashe, tentativesMax)
		}
	}
	// L'état epuise est posé avant l'émission du 5e crash (contrat §etat) :
	// la réception du 5e crash garantit l'état lisible.
	if s.Etat() != EtatEpuise {
		t.Fatalf("etat = %q, veux %q", s.Etat(), EtatEpuise)
	}
}

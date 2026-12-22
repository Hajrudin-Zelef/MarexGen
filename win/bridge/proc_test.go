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
		// Émet une ligne de 65 Mo sans '\n' (le Scanner s'étouffe à 64 Mo),
		// puis reste bloqué sur stdin : seul un kill côté Go peut terminer
		// ce processus. Si le lecteur publiait la fin sans tuer, un
		// superviseur relancerait un doublon pendant que celui-ci vit.
		_, _ = os.Stdout.Write(bytes.Repeat([]byte("a"), 65<<20))
		_ = os.Stdout.Sync()
		_, _ = os.Stdin.Read(make([]byte, 1)) // bloque jusqu'au kill / EOF
		os.Exit(0)
	case "session-5mo":
		// Émet un session_chargee d'environ 5 Mo en UNE ligne JSON (le
		// transcript d'une longue session), puis reste bloqué sur stdin.
		_, _ = os.Stdout.WriteString(`{"name":"session_chargee","texte":"`)
		_, _ = os.Stdout.Write(bytes.Repeat([]byte("x"), 5_000_000))
		_, _ = os.Stdout.WriteString("\"}\n")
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

// Anomalie de revue (Important 1) : une ligne > 64 Mo fait sortir la boucle de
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
	case <-time.After(15 * time.Second):
		t.Fatal("Attendre bloqué 15 s : le lecteur n'a pas tué le pont sur la ligne trop longue")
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
	// 5 vies × 65 Mo à travers la pipe : deadline large (machine lente).
	deadline := time.After(30 * time.Second)
	for crashe < tentativesMax {
		select {
		case <-s.Crashes():
			crashe++
		case <-deadline:
			t.Fatalf("%d crash(s) en 30 s, veux %d : la relance est bloquée ou l'ancien pont traîne", crashe, tentativesMax)
		}
	}
	// L'état epuise est posé avant l'émission du 5e crash (contrat §etat) :
	// la réception du 5e crash garantit l'état lisible.
	if s.Etat() != EtatEpuise {
		t.Fatalf("etat = %q, veux %q", s.Etat(), EtatEpuise)
	}
}

// Lot stabilité : une ligne session_chargee de ~5 Mo (transcript d'une
// longue session) est lue intégralement, sans tuer le pont — le plafond du
// scanner est passé de 1 Mo à 64 Mo.
func TestPontSession5MoSansCrash(t *testing.T) {
	t.Setenv("PONT_FACTICE", "session-5mo")
	p := nouveauPont([]string{os.Args[0]}, "", &bytes.Buffer{})
	if err := p.Demarrer(); err != nil {
		t.Fatalf("Demarrer : %v", err)
	}
	defer p.Arreter()

	e := attendreEvenement(t, p.Evenements())
	if e["name"] != "session_chargee" {
		t.Fatalf("name = %v, veux session_chargee", e["name"])
	}
	if texte, _ := e["texte"].(string); len(texte) != 5_000_000 {
		t.Fatalf("texte = %d caractères, veux 5 000 000 (ligne tronquée ?)", len(texte))
	}
	// Le pont est toujours vivant : aucun crash, Attendre ne rend pas la main.
	select {
	case <-p.termine:
		t.Fatal("pont mort après la ligne de 5 Mo")
	default:
	}
}

// Lot stabilité : pont.log tourne au démarrage quand il dépasse 5 Mo
// (renommé pont.log.1, un seul ancien gardé), puis les écritures repartent
// dans un pont.log neuf, en ajout.
func TestOuvrirLogPontRotation(t *testing.T) {
	dossier := t.TempDir()
	chemin := dossier + string(os.PathSeparator) + "pont.log"
	if err := os.WriteFile(chemin, bytes.Repeat([]byte("a"), 6<<20), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(chemin+".1", []byte("ancien"), 0o600); err != nil {
		t.Fatal(err)
	}

	f, err := OuvrirLogPont(dossier)
	if err != nil {
		t.Fatalf("OuvrirLogPont : %v", err)
	}
	if _, err := f.WriteString("nouvelle ligne\n"); err != nil {
		t.Fatal(err)
	}
	if err := f.Close(); err != nil {
		t.Fatal(err)
	}

	ancien, err := os.Stat(chemin + ".1")
	if err != nil {
		t.Fatalf("pont.log.1 absent après rotation : %v", err)
	}
	if ancien.Size() != 6<<20 {
		t.Fatalf("pont.log.1 = %d octets, veux %d (l'ancien log tourné)", ancien.Size(), 6<<20)
	}
	neuf, err := os.ReadFile(chemin)
	if err != nil {
		t.Fatal(err)
	}
	if string(neuf) != "nouvelle ligne\n" {
		t.Fatalf("pont.log = %q, veux le nouveau contenu seul", neuf)
	}
}

// Lot stabilité : sous le seuil, pas de rotation — l'ouverture ajoute au
// fichier existant.
func TestOuvrirLogPontSansRotation(t *testing.T) {
	dossier := t.TempDir()
	chemin := dossier + string(os.PathSeparator) + "pont.log"
	if err := os.WriteFile(chemin, []byte("déjà là\n"), 0o600); err != nil {
		t.Fatal(err)
	}

	f, err := OuvrirLogPont(dossier)
	if err != nil {
		t.Fatalf("OuvrirLogPont : %v", err)
	}
	if _, err := f.WriteString("en plus\n"); err != nil {
		t.Fatal(err)
	}
	if err := f.Close(); err != nil {
		t.Fatal(err)
	}

	if _, err := os.Stat(chemin + ".1"); !os.IsNotExist(err) {
		t.Fatalf("pont.log.1 créé sans rotation (err = %v)", err)
	}
	contenu, err := os.ReadFile(chemin)
	if err != nil {
		t.Fatal(err)
	}
	if string(contenu) != "déjà là\nen plus\n" {
		t.Fatalf("pont.log = %q, veux l'ajout sans rotation", contenu)
	}
}

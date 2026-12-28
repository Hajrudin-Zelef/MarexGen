package dictee

import (
	"errors"
	"testing"
)

// RED Hex-1 : dictée vocale locale via le binaire `hex` — détecté en PATH,
// jamais supposé présent (modèle français à choisir dans Hex lui-même).

func fauxExecuter(reponses map[string]appel, journal *[]string) func(string, ...string) (string, error) {
	return func(nom string, args ...string) (string, error) {
		cle := nom + " " + joinArgs(args)
		*journal = append(*journal, cle)
		if a, ok := reponses[cle]; ok {
			return a.sortie, a.erreur
		}
		return "", errors.New("commande non stubée : " + cle)
	}
}

func joinArgs(args []string) string {
	s := ""
	for i, a := range args {
		if i > 0 {
			s += " "
		}
		s += a
	}
	return s
}

type appel struct {
	sortie string
	erreur error
}

func TestDisponibleAbsent(t *testing.T) {
	d := &Dictee{Chercher: func(string) (string, error) { return "", errors.New("absent") }}
	if d.Disponible() {
		t.Fatal("sans binaire hex, Disponible doit être faux")
	}
}

func TestDemarrerDicteDirectement(t *testing.T) {
	// Lot 14n-bis : dictation start d'abord, une seule commande si ça marche.
	var journal []string
	d := &Dictee{
		Chercher: func(string) (string, error) { return "hex", nil },
		Executer: fauxExecuter(map[string]appel{
			"hex dictation start": {sortie: "recording", erreur: nil},
		}, &journal),
	}
	if err := d.Demarrer(); err != nil {
		t.Fatalf("démarrage : %v", err)
	}
	if len(journal) != 1 || journal[0] != "hex dictation start" {
		t.Fatalf("ordre inattendu : %v", journal)
	}
}

func TestDemarrerReessaieApresStart(t *testing.T) {
	var journal []string
	essais := 0
	d := &Dictee{
		Chercher: func(string) (string, error) { return "hex", nil },
		Executer: func(nom string, args ...string) (string, error) {
			cle := nom + " " + joinArgs(args)
			journal = append(journal, cle)
			if cle == "hex dictation start" {
				essais++
				if essais == 1 {
					return "", &ErreurHex{Code: 1, Sortie: "not running"}
				}
			}
			return "ok", nil
		},
	}
	if err := d.Demarrer(); err != nil {
		t.Fatalf("démarrage : %v", err)
	}
	attendu := []string{"hex dictation start", "hex start", "hex dictation start"}
	if len(journal) != 3 || journal[0] != attendu[0] || journal[1] != attendu[1] || journal[2] != attendu[2] {
		t.Fatalf("ordre inattendu : %v", journal)
	}
}

func TestErreursHexEnFrancais(t *testing.T) {
	// not listening : message dédié, pas de hex start, brut jamais affiché.
	var journal []string
	d := &Dictee{
		Chercher: func(string) (string, error) { return "hex", nil },
		Executer: fauxExecuter(map[string]appel{
			"hex dictation start": {erreur: &ErreurHex{Code: 1, Sortie: "error: not listening xyz"}},
		}, &journal),
	}
	err := d.Demarrer()
	if err == nil || err.Error() != "Hex est désactivé. Ouvre Hex et clique sur Activer." {
		t.Fatalf("not listening : %v", err)
	}
	if len(journal) != 1 {
		t.Fatalf("pas de réessai sur not listening : %v", journal)
	}
	// Autre erreur à l'arrêt : message générique, brut absent.
	d2 := &Dictee{
		Chercher: func(string) (string, error) { return "hex", nil },
		Executer: fauxExecuter(map[string]appel{
			"hex dictation stop --print": {erreur: &ErreurHex{Code: 2, Sortie: "panic brut"}},
		}, &[]string{}),
	}
	_, err = d2.Arreter()
	if err == nil || err.Error() != "Hex ne répond pas. Ouvre Hex, puis réessaie." {
		t.Fatalf("autre erreur : %v", err)
	}
}

func TestArreterRendTranscription(t *testing.T) {
	d := &Dictee{
		Chercher: func(string) (string, error) { return "hex", nil },
		Executer: fauxExecuter(map[string]appel{
			"hex dictation stop --print": {sortie: "bonjour SAM", erreur: nil},
		}, &[]string{}),
	}
	texte, err := d.Arreter()
	if err != nil {
		t.Fatalf("arrêt : %v", err)
	}
	if texte != "bonjour SAM" {
		t.Fatalf("transcription : %q", texte)
	}
}

func TestArreterSilenceNEstPasUneErreur(t *testing.T) {
	// `hex dictation stop --print` sort en code 4 quand rien n'est entendu
	// (no-speech) : le silence rend "", pas une erreur.
	d := &Dictee{
		Chercher: func(string) (string, error) { return "hex", nil },
		Executer: fauxExecuter(map[string]appel{
			"hex dictation stop --print": {sortie: "", erreur: &ErreurHex{Code: 4}},
		}, &[]string{}),
	}
	texte, err := d.Arreter()
	if err != nil {
		t.Fatalf("silence ≠ erreur : %v", err)
	}
	if texte != "" {
		t.Fatalf("silence rend vide : %q", texte)
	}
}

func TestArreterErreurPropagee(t *testing.T) {
	d := &Dictee{
		Chercher: func(string) (string, error) { return "hex", nil },
		Executer: fauxExecuter(map[string]appel{
			"hex dictation stop --print": {sortie: "refusé", erreur: &ErreurHex{Code: 1, Sortie: "refusé"}},
		}, &[]string{}),
	}
	if _, err := d.Arreter(); err == nil {
		t.Fatal("échec réel : erreur attendue")
	}
}

// Lot 19-2 : Hex hors PATH mais dans l'état partagé (installé par
// MarexGen-Tools) est reconnu et lancé par son chemin complet ;
// le PATH reste prioritaire.
func TestHexDepuisEtatPartage(t *testing.T) {
	var journal []string
	d := &Dictee{
		Chercher:   func(string) (string, error) { return "", errors.New("absent") },
		EtatChemin: func() string { return `C:\Program Files\Hex\hex.exe` },
		Executer: fauxExecuter(map[string]appel{
			`C:\Program Files\Hex\hex.exe dictation start`: {sortie: "recording"},
		}, &journal),
	}
	if !d.Disponible() {
		t.Fatal("Hex dans l'état partagé doit être disponible")
	}
	if err := d.Demarrer(); err != nil {
		t.Fatalf("démarrage : %v", err)
	}
	if len(journal) != 1 ||
		journal[0] != `C:\Program Files\Hex\hex.exe dictation start` {
		t.Fatalf("chemin complet attendu : %v", journal)
	}
	// PATH d'abord : l'état n'est pas consulté pour le chemin lancé.
	d.Chercher = func(string) (string, error) { return "hex", nil }
	d.Executer = fauxExecuter(map[string]appel{
		"hex dictation start": {sortie: "recording"},
	}, &journal)
	journal = nil
	if err := d.Demarrer(); err != nil {
		t.Fatalf("démarrage PATH : %v", err)
	}
	if len(journal) != 1 || journal[0] != "hex dictation start" {
		t.Fatalf("PATH prioritaire : %v", journal)
	}
}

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

func TestDemarrerLancePuisDicte(t *testing.T) {
	var journal []string
	d := &Dictee{
		Chercher: func(string) (string, error) { return "hex", nil },
		Executer: fauxExecuter(map[string]appel{
			"hex start":           {sortie: "ok", erreur: nil},
			"hex dictation start": {sortie: "recording", erreur: nil},
		}, &journal),
	}
	if err := d.Demarrer(); err != nil {
		t.Fatalf("démarrage : %v", err)
	}
	if len(journal) != 2 || journal[0] != "hex start" || journal[1] != "hex dictation start" {
		t.Fatalf("ordre inattendu : %v", journal)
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

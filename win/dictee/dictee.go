package dictee

import (
	"errors"
	"fmt"
	"os/exec"
)

// Hex-1 : dictée vocale locale via le binaire `hex` (anoma.ly/hex).
// Le transcript colle ce qui a été entendu (fautes incluses) : MarexGen ne
// transforme rien, l'utilisateur relit dans la barre avant d'envoyer.
// Langues et modèles se règlent dans Hex lui-même (modèle français requis).
// Chercher/Executer sont injectables : les tests n'exigent aucun binaire.
type Dictee struct {
	Chercher func(string) (string, error)
	Executer func(nom string, args ...string) (string, error)
}

// ErreurHex : échec d'une commande hex avec son code de sortie (4 = no-speech
// pour `dictation stop --print` / `transcribe` : rien entendu, pas une erreur).
type ErreurHex struct {
	Code   int
	Sortie string
}

func (e *ErreurHex) Error() string {
	return fmt.Sprintf("hex (code %d) : %s", e.Code, e.Sortie)
}

// NouveauDictee : exécution réelle (LookPath + exec.Command).
func NouveauDictee() *Dictee {
	return &Dictee{Chercher: exec.LookPath, Executer: executerReel}
}

func executerReel(nom string, args ...string) (string, error) {
	sortie, err := exec.Command(nom, args...).CombinedOutput()
	if err != nil {
		code := 1
		if sortie, ok := err.(*exec.ExitError); ok {
			code = sortie.ExitCode()
		}
		return string(sortie), &ErreurHex{Code: code, Sortie: string(sortie)}
	}
	return string(sortie), nil
}

func (d *Dictee) chercher() func(string) (string, error) {
	if d.Chercher != nil {
		return d.Chercher
	}
	return exec.LookPath
}

func (d *Dictee) executer() func(string, ...string) (string, error) {
	if d.Executer != nil {
		return d.Executer
	}
	return executerReel
}

// Disponible : binaire `hex` en PATH ?
func (d *Dictee) Disponible() bool {
	_, err := d.chercher()("hex")
	return err == nil
}

// Demarrer assure Hex ouvert (`hex start` : no-op s'il tourne déjà) puis lance
// l'enregistrement. Bloquant le temps qu'Hex réponde (première dictée lente
// côté Hex après install/mise à jour — l'UI affiche l'état aussitôt).
func (d *Dictee) Demarrer() error {
	if !d.Disponible() {
		return fmt.Errorf("hex absent (binaire non installé)")
	}
	if sortie, err := d.executer()("hex", "start"); err != nil {
		return fmt.Errorf("hex start : %w : %s", err, sortie)
	}
	if sortie, err := d.executer()("hex", "dictation", "start"); err != nil {
		return fmt.Errorf("dictation start : %w : %s", err, sortie)
	}
	return nil
}

// Arreter stoppe l'enregistrement et rend la transcription (`stop --print` :
// le texte au lieu de coller dans le champ focalisé). Silence (code 4) → "".
func (d *Dictee) Arreter() (string, error) {
	if !d.Disponible() {
		return "", fmt.Errorf("hex absent (binaire non installé)")
	}
	sortie, err := d.executer()("hex", "dictation", "stop", "--print")
	if err != nil {
		var e *ErreurHex
		if errors.As(err, &e) && e.Code == 4 {
			return "", nil
		}
		return "", fmt.Errorf("dictation stop : %w", err)
	}
	return sortie, nil
}

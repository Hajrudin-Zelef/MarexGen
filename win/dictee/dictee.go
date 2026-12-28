package dictee

import (
	"errors"
	"fmt"
	"log"
	"os/exec"
	"strings"

	"marexgen/win/outils"
)

// Hex-1 : dictée vocale locale via le binaire `hex` (anoma.ly/hex).
// Le transcript colle ce qui a été entendu (fautes incluses) : MarexGen ne
// transforme rien, l'utilisateur relit dans la barre avant d'envoyer.
// Langues et modèles se règlent dans Hex lui-même (modèle français requis).
// Chercher/Executer sont injectables : les tests n'exigent aucun binaire.
type Dictee struct {
	Chercher func(string) (string, error)
	Executer func(nom string, args ...string) (string, error)
	// EtatChemin : lot 19-2, chemin de Hex dans l'état partagé
	// (validé par win/outils), essayé après le PATH. Nil = aucun repli.
	EtatChemin func() string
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
	return &Dictee{
		Chercher:   exec.LookPath,
		Executer:   executerReel,
		EtatChemin: func() string { return outils.Chemin("hex") },
	}
}

func executerReel(nom string, args ...string) (string, error) {
	cmd := exec.Command(nom, args...)
	preparerSansFenetre(cmd)
	sortie, err := cmd.CombinedOutput()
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

// cheminHex : LookPath d'abord (façon actuelle, prioritaire), puis
// l'état partagé validé (Hex installé par MarexGen-Tools, à son
// emplacement normal). "" si Hex manque.
func (d *Dictee) cheminHex() string {
	if trouve, err := d.chercher()("hex"); err == nil && trouve != "" {
		return trouve
	}
	if d.EtatChemin != nil {
		return d.EtatChemin()
	}
	return ""
}

// Disponible : binaire `hex` trouvé (PATH, sinon état partagé) ?
func (d *Dictee) Disponible() bool {
	return d.cheminHex() != ""
}

// erreurFrancaise : message montré/lu à l'utilisateur ; le texte brut de
// Hex va seulement au journal (lot 14n-bis).
func erreurFrancaise(contexte string, err error) error {
	log.Printf("hex %s : %v", contexte, err)
	if strings.Contains(strings.ToLower(err.Error()), "not listening") {
		return errors.New("Hex est désactivé. Ouvre Hex et clique sur Activer.")
	}
	return errors.New("Hex ne répond pas. Ouvre Hex, puis réessaie.")
}

// Demarrer lance l'enregistrement. D'abord « dictation start » seul ;
// seulement s'il échoue (et pas « not listening »), « hex start » puis
// un seul réessai (moins de commandes, moins de fenêtres).
func (d *Dictee) Demarrer() error {
	hex := d.cheminHex()
	if hex == "" {
		return erreurFrancaise("absent", fmt.Errorf("hex absent (binaire non installé)"))
	}
	_, err := d.executer()(hex, "dictation", "start")
	if err == nil {
		return nil
	}
	if strings.Contains(strings.ToLower(err.Error()), "not listening") {
		return erreurFrancaise("dictation start", err)
	}
	if _, errStart := d.executer()(hex, "start"); errStart != nil {
		return erreurFrancaise("start", errStart)
	}
	if _, errRetry := d.executer()(hex, "dictation", "start"); errRetry != nil {
		return erreurFrancaise("dictation start (réessai)", errRetry)
	}
	return nil
}

// Arreter stoppe l'enregistrement et rend la transcription (`stop --print` :
// le texte au lieu de coller dans le champ focalisé). Silence (code 4) → "".
func (d *Dictee) Arreter() (string, error) {
	hex := d.cheminHex()
	if hex == "" {
		return "", erreurFrancaise("absent", fmt.Errorf("hex absent (binaire non installé)"))
	}
	sortie, err := d.executer()(hex, "dictation", "stop", "--print")
	if err != nil {
		var e *ErreurHex
		if errors.As(err, &e) && e.Code == 4 {
			return "", nil
		}
		return "", erreurFrancaise("dictation stop", err)
	}
	return sortie, nil
}

package partage

import (
	"fmt"
	"os/exec"
	"regexp"
)

// Tunnel pilote le binaire `opentunnel` (routes vers un port local).
// Chercher/Executer sont injectables : les tests n'exigent aucun binaire.
// L'amont ne publie AUCUN binaire Windows (v0.7.0 vérifiée 2026-12-04 : npm
// = linux/darwin uniquement, cargo = `compile_error!("... Unix platforms
// only")`, releases GitHub = 4 assets linux/darwin) — Disponible() rend faux
// sur Windows et l'UI affiche le repli honnête au lieu d'un ordre voué à l'échec.
// Code conservé tel quel (décision propriétaire) : prêt le jour où l'amont sort.
type Tunnel struct {
	Chercher func(string) (string, error)
	Executer func(nom string, args ...string) ([]byte, error)
}

// NouveauTunnel : exécution réelle (LookPath + exec.Command).
func NouveauTunnel() *Tunnel {
	return &Tunnel{
		Chercher: exec.LookPath,
		Executer: func(nom string, args ...string) ([]byte, error) {
			return exec.Command(nom, args...).CombinedOutput()
		},
	}
}

func (t *Tunnel) chercher() func(string) (string, error) {
	if t.Chercher != nil {
		return t.Chercher
	}
	return exec.LookPath
}

func (t *Tunnel) executer() func(string, ...string) ([]byte, error) {
	if t.Executer != nil {
		return t.Executer
	}
	return func(nom string, args ...string) ([]byte, error) {
		return exec.Command(nom, args...).CombinedOutput()
	}
}

// Disponible : binaire `opentunnel` en PATH ?
func (t *Tunnel) Disponible() bool {
	_, err := t.chercher()("opentunnel")
	return err == nil
}

var urlTunnel = regexp.MustCompile(`https://[A-Za-z0-9.-]+\.opentunnel\.xyz`)

// Partager expose portLocal (p. ex. "127.0.0.1:8080") sous nomRoute et rend
// l'URL publique. Erreur si le binaire est absent ou si route add échoue.
func (t *Tunnel) Partager(portLocal, nomRoute string) (string, error) {
	if !t.Disponible() {
		return "", fmt.Errorf("opentunnel absent (binaire non installé)")
	}
	sortie, err := t.executer()("opentunnel", "route", "add", portLocal, "--name", nomRoute)
	if err != nil {
		return "", fmt.Errorf("route add : %w : %s", err, sortie)
	}
	url := urlTunnel.FindString(string(sortie))
	if url == "" {
		return "", fmt.Errorf("route add : aucune URL dans : %s", sortie)
	}
	return url, nil
}

// Retirer ferme le partage en supprimant la route (l'identité du tunnel est
// conservée — `down` couperait tout, impoli si d'autres routes existent).
func (t *Tunnel) Retirer(nomRoute string) error {
	if !t.Disponible() {
		return fmt.Errorf("opentunnel absent (binaire non installé)")
	}
	if sortie, err := t.executer()("opentunnel", "route", "remove", nomRoute); err != nil {
		return fmt.Errorf("route remove : %w : %s", err, sortie)
	}
	return nil
}

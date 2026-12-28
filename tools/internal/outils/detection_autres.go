//go:build !windows

package outils

import "os"

func estWindows() bool { return false }

// DetecteurSysteme (hors Windows, pour le développement et les tests) :
// dossiers habituels et PATH seulement.
type DetecteurSysteme struct{}

func (DetecteurSysteme) Chercher(o Outil) (string, bool) {
	if chemin := o.CheminNormal(); chemin != "" && programmeValide(chemin, o.Programme) {
		return chemin, true
	}
	maison, _ := os.UserHomeDir()
	if chemin, ok := chercherDansDossiers(o, []string{maison}); ok {
		return chemin, true
	}
	return chercherDansPath(o)
}

//go:build !windows

package gardien

// Lot 16E, partie A : hors Windows (dev/CI), pas de lecture réelle.
// Chaque domaine rend « pas pu vérifier », jamais « tout va bien ».
// Les tests injectent un faux lecteur avec des sorties réalistes.

import "fmt"

type lecteurAbsentDiag struct{}

// NouveauLecteur : lecteur réel des diagnostics. Hors Windows,
// chaque lecture échoue proprement ; sous Windows, les scripts
// fixes de lecture (diag_source_windows.go).
func NouveauLecteur() Lecteur {
	return lecteurAbsentDiag{}
}

func (lecteurAbsentDiag) Lire(domaine string) (SortieDomaine, error) {
	if scriptDuDomaine(domaine) == "" {
		return SortieDomaine{}, fmt.Errorf("pas pu vérifier : domaine inconnu")
	}
	return SortieDomaine{}, fmt.Errorf("pas pu vérifier : lecture Windows indisponible sur ce système")
}

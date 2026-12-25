//go:build !windows

package systeme

// Hors Windows (dev/CI) : pas de PowerShell ni de winget, la source
// réelle est nil (source_autres.go) et les sections rendent
// « indisponible hors Windows ». Les tests injectent une fausse
// source avec les sorties réelles du PC cible. La priorité basse
// (nice) ne s'applique pas : aucune commande « Mon PC » ne tourne
// hors Windows.

import (
	"io/fs"
	"os/exec"
)

func preparerCommandeSante(cmd *exec.Cmd) {}

// estLienOuJonction : lien symbolique (les jonctions sont propres à
// Windows).
func estLienOuJonction(d fs.DirEntry) bool {
	return d.Type()&fs.ModeSymlink != 0
}

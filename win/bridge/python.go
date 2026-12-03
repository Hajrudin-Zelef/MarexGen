package bridge

import (
	"context"
	"os/exec"
	"path/filepath"
	"runtime"
	"time"
)

// Sélection de l'interpréteur Python (pont réel + intégration).
//
// LookPath seul ne suffit pas : le shim python3 du Windows Store EXISTE mais
// ne s'exécute pas (code 9009, ouvre le Store). Seul un candidat qui S'EXÉCUTE
// gagne, dans l'ordre : venv du dépôt, python3, python.

// pythonValide : le candidat existe ET s'exécute (sortie 0 sur `-c pass`).
func pythonValide(python string) bool {
	if python == "" {
		return false
	}
	ctx, annuler := context.WithTimeout(context.Background(), 15*time.Second)
	defer annuler()
	cmd := exec.CommandContext(ctx, python, "-c", "pass")
	return cmd.Run() == nil
}

// candidatsPython : venv du dépôt d'abord (Scripts sous Windows, bin ailleurs),
// puis python3, puis python.
func candidatsPython(racine string) []string {
	venvBin := filepath.Join(racine, "venv", "Scripts", "python.exe")
	if runtime.GOOS != "windows" {
		venvBin = filepath.Join(racine, "venv", "bin", "python")
	}
	return []string{venvBin, "python3", "python"}
}

// choisirPython : premier candidat résolu ET exécutable. `cheminer` et
// `estValide` sont injectés pour les tests (défauts : LookPath, pythonValide).
func choisirPython(cheminer func(string) (string, error), estValide func(string) bool, candidats []string) string {
	for _, c := range candidats {
		chemin := c
		if !filepath.IsAbs(chemin) {
			var err error
			chemin, err = cheminer(c)
			if err != nil {
				continue
			}
		}
		if estValide(chemin) {
			return chemin
		}
	}
	return ""
}

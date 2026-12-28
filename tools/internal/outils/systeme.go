package outils

import (
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

// LanceurSysteme lance un programme et attend sa fin. La sortie est jetée :
// rien de ce qu'un outil affiche ne finit dans le journal (le code de
// liaison de Browse, en particulier, n'est jamais journalisé).
type LanceurSysteme struct{}

func (LanceurSysteme) Lancer(chemin string, args ...string) error {
	cmd := exec.Command(chemin, args...)
	cmd.Stdout = nil
	cmd.Stderr = nil
	cmd.Stdin = nil
	sansConsole(cmd)
	return cmd.Run()
}

// VerifierVersion demande sa version au programme et exige un code de sortie 0.
func VerifierVersion(chemin string) error {
	option := "--version"
	if strings.HasPrefix(strings.ToLower(filepath.Base(chemin)), "ffmpeg") {
		option = "-version" // ffmpeg n'accepte qu'un tiret
	}
	ctx, annuler := context.WithTimeout(context.Background(), 60*time.Second)
	defer annuler()
	cmd := exec.CommandContext(ctx, chemin, option)
	sansConsole(cmd)
	return cmd.Run()
}

// OuvrirProgramme ouvre un programme sans attendre sa fin.
func OuvrirProgramme(chemin string, args ...string) error {
	return exec.Command(chemin, args...).Start()
}

// OuvrirDossier ouvre le dossier dans l'explorateur de fichiers, sans attendre.
func OuvrirDossier(dossier string) error {
	var cmd *exec.Cmd
	switch {
	case dossier == "":
		return os.ErrNotExist
	case estWindows():
		cmd = exec.Command("explorer.exe", dossier)
	default:
		cmd = exec.Command("xdg-open", dossier)
	}
	return cmd.Start()
}

// chercherDansDossiers : programme cherché dans <base>/<dossier ou nom>/,
// puis un niveau plus bas (bin\, par exemple).
func chercherDansDossiers(o Outil, bases []string) (string, bool) {
	noms := []string{}
	if o.Dossier != "" {
		noms = append(noms, o.Dossier)
	}
	noms = append(noms, o.Nom, strings.ToLower(o.Nom))
	for _, base := range bases {
		if base == "" {
			continue
		}
		for _, nom := range noms {
			dossier := filepath.Join(base, nom)
			if chemin, ok := chercherProgramme(dossier, o.Programme); ok {
				// Pas trop profond : un programme enfoui n'est pas « installé là ».
				if rel, err := filepath.Rel(dossier, chemin); err == nil &&
					strings.Count(rel, string(filepath.Separator)) <= 1 {
					return chemin, true
				}
			}
		}
	}
	return "", false
}

// chercherDansPath : le programme est-il dans le PATH ?
func chercherDansPath(o Outil) (string, bool) {
	chemin, err := exec.LookPath(o.Programme)
	if err != nil {
		return "", false
	}
	if absolu, err := filepath.Abs(chemin); err == nil {
		chemin = absolu
	}
	return chemin, true
}

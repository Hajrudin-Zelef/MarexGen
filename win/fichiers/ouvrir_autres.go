//go:build !windows

package fichiers

import (
	"errors"
	"os/exec"
)

func OuvrirAvecPlateforme(chemin string) error {
	return errors.New("« Ouvrir avec » indisponible hors Windows")
}

func AfficherDansDossierPlateforme(chemin string) error {
	return exec.Command("xdg-open", chemin).Start()
}

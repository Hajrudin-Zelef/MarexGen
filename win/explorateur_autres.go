//go:build !windows

package main

import "os/exec"

// Hors Windows (dev/CI) : xdg-open, même principe sans shell.
func ouvrirExplorateurPlateforme(chemin string) error {
	return exec.Command("xdg-open", chemin).Start()
}

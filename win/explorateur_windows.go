//go:build windows

package main

import "os/exec"

// ouvrirExplorateurPlateforme : explorer.exe sur le chemin vérifié, sans
// shell (argument direct, aucun interpréteur).
func ouvrirExplorateurPlateforme(chemin string) error {
	return exec.Command("explorer.exe", chemin).Start()
}

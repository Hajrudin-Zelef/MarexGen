//go:build windows

package main

import (
	"os/exec"
)

func ouvrirReglagesVocauxPlateforme(uri string) error {
	cmd := exec.Command("cmd", "/c", "start", "", uri)
	sansConsole(cmd)
	return cmd.Start()
}

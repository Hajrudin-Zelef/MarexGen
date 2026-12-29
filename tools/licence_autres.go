//go:build !windows

package main

import "errors"

// Hors Windows (dev/CI) : pas de MachineGuid, message clair plutôt
// qu'un numéro commun à plusieurs PC. Les tests injectent le numéro.
func machineGuid() (string, error) {
	return "", errors.New(messageNumeroIntrouvable)
}

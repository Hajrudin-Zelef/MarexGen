//go:build !windows

package main

import "errors"

func ouvrirReglagesVocauxPlateforme(string) error {
	return errors.New("réglages Windows indisponibles hors Windows")
}

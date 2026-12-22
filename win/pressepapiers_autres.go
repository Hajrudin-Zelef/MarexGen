//go:build !windows

package main

import "errors"

// Hors Windows (dev/CI) : pas d'accès au presse-papiers système.
func lirePressePapiersPlateforme() (contenuPressePapiers, error) {
	return contenuPressePapiers{}, errors.New("disponible seulement sous Windows")
}

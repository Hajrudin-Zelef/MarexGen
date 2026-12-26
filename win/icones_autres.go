//go:build !windows

package main

import (
	"errors"
	"image"
)

// Hors Windows (dev/CI) : pas d'icône système, le frontend affiche son
// icône simple avec l'extension écrite.
func iconeSysteme(extension string, taille int) (image.Image, error) {
	return nil, errors.New("icônes système : Windows seulement")
}

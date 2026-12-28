//go:build !windows && !linux

package outils

import "errors"

// PlaceLibreSysteme : non mesurée sur ce système.
func PlaceLibreSysteme(dossier string) (uint64, error) {
	return 0, errors.New("place libre non mesurée sur ce système")
}

//go:build !windows

package main

// Hors Windows (dev/CI) : pas de raccourci global système.
const (
	idRaccourci       = 0x4D47
	idRaccourciParler = 0x4D48
)

func nouveauRaccourciGlobal(id int32) RaccourciGlobal { return nil }

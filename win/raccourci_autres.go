//go:build !windows

package main

// Hors Windows (dev/CI) : pas de raccourci global système.
func nouveauRaccourciGlobal() RaccourciGlobal { return nil }

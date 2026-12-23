//go:build !windows

package main

// Hors Windows : aucune sonde, la barre mini ne s'ouvre jamais seule.
func nouvelleSondeUsage() SondeUsage { return nil }

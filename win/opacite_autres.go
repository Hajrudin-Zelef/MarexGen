//go:build !windows

package main

// Hors Windows : pas de transparence de fenêtre (dev/CI).

const classeFenetre = "MarexGenFenetre"

func opacitePlateforme(pourcent int) error { return nil }

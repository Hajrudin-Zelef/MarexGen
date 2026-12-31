//go:build !windows

package main

// Hors Windows : pas de transparence de fenêtre (dev/CI).

const classeFenetre = "MarexGenFenetre"

func opacitePlateforme(pourcent int) error { return nil }

// afficherSansFocus : hors Windows, pas d'équivalent.
func afficherSansFocus() bool { return false }

func reduitePlateforme() (bool, bool) { return false, false }

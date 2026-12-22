//go:build !windows

package main

// Hors Windows : pas de démarrage automatique (dev/CI).

func estAuto() bool { return false }

func poserAuto(actif bool) error { return nil }

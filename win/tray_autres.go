//go:build !windows

package main

// Hors Windows : pas d'icône de notification (dev/CI). Mêmes signatures que
// tray_windows.go, corps vides.

type actionsTray struct {
	afficher        func()
	cacher          func()
	quitter         func()
	basculerCompact func()
	parler          func()
	estCache        func() bool
	estAuto         func() bool
	poserAuto       func(bool) error
}

func demarrerTray(actions actionsTray) {}

func definirInfobulleTray(texte string) {}

func arreterTray() {}

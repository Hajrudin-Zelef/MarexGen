//go:build !windows

package main

// Hors Windows : pas de zone de travail système ; le repli ScreenGetAll
// moins 48 px est fait dans main.go.

func zoneTravailPlateforme() (int, int, int, int, bool) {
	return 0, 0, 0, 0, false
}

func echellePlateforme() float64 { return 1 }

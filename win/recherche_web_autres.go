//go:build !windows

package main

// Hors Windows : pas de seconde WebView (dev/CI).
func nouvelleVueWeb(func(etatWeb)) vueWeb { return nil }

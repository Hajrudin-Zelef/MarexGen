//go:build !windows

package main

import "os"

// Hors Windows (dev/CI) : renommé à côté, jamais effacé.
func versCorbeille(chemin string) error {
	return os.Rename(chemin, chemin+".corbeille")
}

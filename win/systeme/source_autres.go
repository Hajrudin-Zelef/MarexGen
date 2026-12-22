//go:build !windows

package systeme

// Hors Windows (dev/CI) : pas de source réelle, la collecte n'est pas
// lancée (main teste nil). Les tests utilisent une fausse source.
func NouvelleSource() Source { return nil }

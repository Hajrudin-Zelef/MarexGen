package main

// Lot 19-4 : numéro de version de MarexGen-Tools, affiché dans
// l'appli. Posé à la construction par
// -ldflags "-X main.versionApp=<VERSION racine>" ; un fichier VERSION
// à côté de l'exe (posé par l'installateur) prime, pour que la
// version affichée suive l'installation sans reconstruire. Illisible
// ou absent : la valeur de construction, 1.0.0 par défaut.

import (
	"os"
	"path/filepath"
	"strings"

	"marexgen/tools/internal/outils"
)

var versionApp = "1.0.0"

// lireVersion : le fichier VERSION du dossier donné, s'il contient un
// numéro lisible ; sinon la valeur de construction.
func lireVersion(dossier string) string {
	if dossier != "" {
		if brut, err := os.ReadFile(filepath.Join(dossier, "VERSION")); err == nil {
			version := strings.TrimSpace(string(brut))
			if _, err := outils.ComparerVersions(version, version); err == nil {
				return version
			}
		}
	}
	if _, err := outils.ComparerVersions(versionApp, versionApp); err == nil {
		return versionApp
	}
	return "1.0.0"
}

// VersionApp : la version affichée dans l'appli.
func (a *App) VersionApp() string {
	dossier := ""
	if exe, err := cheminExe(); err == nil {
		dossier = filepath.Dir(exe)
	}
	return lireVersion(dossier)
}

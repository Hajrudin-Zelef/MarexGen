//go:build windows

package main

import (
	"fmt"
	"os"

	"golang.org/x/sys/windows/registry"
)

// Démarrage avec Windows : clé HKCU ...\CurrentVersion\Run, valeur
// « MarexGen » = "<chemin exe>" --cache (démarrage caché, dans l'icône).
// HKCU : pas de droits admin. Désactivé par défaut (rien n'est écrit tant
// que l'utilisateur ne coche pas la case).

const cleRun = `Software\Microsoft\Windows\CurrentVersion\Run`

func estAuto() bool {
	k, err := registry.OpenKey(registry.CURRENT_USER, cleRun, registry.QUERY_VALUE)
	if err != nil {
		return false
	}
	defer k.Close()
	_, _, err = k.GetStringValue("MarexGen")
	return err == nil
}

func poserAuto(actif bool) error {
	k, _, err := registry.CreateKey(registry.CURRENT_USER, cleRun, registry.SET_VALUE)
	if err != nil {
		return err
	}
	defer k.Close()
	if !actif {
		if err := k.DeleteValue("MarexGen"); err != nil && err != registry.ErrNotExist {
			return err
		}
		return nil
	}
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	return k.SetStringValue("MarexGen", fmt.Sprintf("%q --cache", exe))
}

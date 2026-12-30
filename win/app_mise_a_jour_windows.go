//go:build windows

package main

// Lot 19-4, côté Windows : place libre du disque et vie d'un
// processus (attendre la fermeture de MarexGen, jamais tuer un autre
// programme).

import (
	"log"
	"os/exec"
	"strconv"

	"golang.org/x/sys/windows"
	"golang.org/x/sys/windows/registry"
)

func espaceLibreMAJ(chemin string) (int64, error) {
	p, err := windows.UTF16PtrFromString(chemin)
	if err != nil {
		return 0, err
	}
	var libreAppelant, total, libre uint64
	if err := windows.GetDiskFreeSpaceEx(p, &libreAppelant, &total, &libre); err != nil {
		return 0, err
	}
	return int64(libreAppelant), nil
}

func processusVivantMAJ(pid int) bool {
	if pid <= 0 {
		return false
	}
	// SYNCHRONIZE suffit pour attendre/constater la fin ; aucun droit
	// de terminer le processus n'est demandé.
	handle, err := windows.OpenProcess(windows.SYNCHRONIZE, false, uint32(pid))
	if err != nil {
		return false // introuvable ou déjà fini
	}
	defer windows.CloseHandle(handle)
	resultat, err := windows.WaitForSingleObject(handle, 0)
	return err == nil && resultat == uint32(windows.WAIT_TIMEOUT)
}

func tuerEnfantsMAJ(pid int) {
	cmd := exec.Command("taskkill", "/T", "/F", "/PID", strconv.Itoa(pid))
	cmd.SysProcAttr = sysProcHide()
	_ = cmd.Run()
}

const (
	cleRunOnce       = `Software\Microsoft\Windows\CurrentVersion\RunOnce`
	valeurRepriseMAJ = "MarexGen-Mise-a-jour"
)

func poserRepriseMAJ(exe, dossierProgramme string) {
	cle, _, err := registry.CreateKey(registry.CURRENT_USER, cleRunOnce, registry.SET_VALUE)
	if err != nil {
		log.Printf("mise à jour : reprise non posée : %v", err)
		return
	}
	defer cle.Close()
	if err := cle.SetStringValue(valeurRepriseMAJ,
		`"`+exe+`" --reprendre-maj "`+dossierProgramme+`"`); err != nil {
		log.Printf("mise à jour : reprise non posée : %v", err)
	}
}

func retirerRepriseMAJ() {
	cle, err := registry.OpenKey(registry.CURRENT_USER, cleRunOnce, registry.SET_VALUE)
	if err != nil {
		return
	}
	defer cle.Close()
	_ = cle.DeleteValue(valeurRepriseMAJ)
}

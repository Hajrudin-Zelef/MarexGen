//go:build windows

package main

// Sondes Windows de la présence (lot 16C), lecture seule, sans
// droits d'administration :
//   - micro/caméra : registre CapabilityAccessManager\ConsentStore
//     (HKCU), LastUsedTimeStart/LastUsedTimeStop par application ;
//     Stop == 0 avec un Start récent = en cours d'utilisation.
//     C'est le même signal que l'icône micro/caméra de Windows.
//   - application ouverte : processus de la fenêtre au premier
//     plan (nom de fichier seul, jamais le titre de la fenêtre).
// L'inactivité vit dans inactivite_windows.go (dureeInactivite).

import (
	"errors"
	"os"
	"path/filepath"
	"strings"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"
	"golang.org/x/sys/windows/registry"
)

const (
	// Au-delà, un LastUsedTimeStop resté à 0 est tenu pour périmé
	// (application plantée pendant l'usage) plutôt que pour un
	// appel de plus de 12 h : la présence ne doit pas se taire
	// pour toujours sur une trace morte.
	ageMaxUsageMicroCamera = 12 * time.Hour
	// Bornes de lecture du registre (boucles bornées).
	maxApplisConsentStore = 512
)

// microOuCameraUtilises : vrai si une application utilise le micro
// ou la caméra en ce moment. Clé absente = capacité jamais
// utilisée, pas une erreur ; toute autre lecture impossible =
// erreur (le moteur se tait alors).
func microOuCameraUtilises() (bool, error) {
	for _, capacite := range []string{"microphone", "webcam"} {
		utilisee, err := capaciteUtilisee(capacite, time.Now())
		if err != nil {
			return false, err
		}
		if utilisee {
			return true, nil
		}
	}
	return false, nil
}

func capaciteUtilisee(capacite string, maintenant time.Time) (bool, error) {
	chemin := `Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\` + capacite
	racine, err := registry.OpenKey(registry.CURRENT_USER, chemin,
		registry.QUERY_VALUE|registry.ENUMERATE_SUB_KEYS)
	if errors.Is(err, registry.ErrNotExist) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	defer racine.Close()
	noms, err := racine.ReadSubKeyNames(maxApplisConsentStore)
	if err != nil {
		return false, err
	}
	for _, nom := range noms {
		if strings.EqualFold(nom, "NonPackaged") {
			// Applications non packagées : un niveau de plus.
			utilisee, err := capaciteUtiliseeDossier(chemin+`\NonPackaged`, maintenant)
			if err != nil {
				return false, err
			}
			if utilisee {
				return true, nil
			}
			continue
		}
		utilisee, err := appliUtiliseCapacite(chemin+`\`+nom, maintenant)
		if err != nil {
			return false, err
		}
		if utilisee {
			return true, nil
		}
	}
	return false, nil
}

func capaciteUtiliseeDossier(chemin string, maintenant time.Time) (bool, error) {
	dossier, err := registry.OpenKey(registry.CURRENT_USER, chemin,
		registry.QUERY_VALUE|registry.ENUMERATE_SUB_KEYS)
	if errors.Is(err, registry.ErrNotExist) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	defer dossier.Close()
	noms, err := dossier.ReadSubKeyNames(maxApplisConsentStore)
	if err != nil {
		return false, err
	}
	for _, nom := range noms {
		utilisee, err := appliUtiliseCapacite(chemin+`\`+nom, maintenant)
		if err != nil {
			return false, err
		}
		if utilisee {
			return true, nil
		}
	}
	return false, nil
}

// appliUtiliseCapacite : LastUsedTimeStart > 0, LastUsedTimeStop
// == 0 et début récent = en cours. Valeurs absentes = application
// qui n'a jamais utilisé la capacité (pas une erreur).
func appliUtiliseCapacite(chemin string, maintenant time.Time) (bool, error) {
	k, err := registry.OpenKey(registry.CURRENT_USER, chemin, registry.QUERY_VALUE)
	if errors.Is(err, registry.ErrNotExist) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	defer k.Close()
	debut, _, errDebut := k.GetIntegerValue("LastUsedTimeStart")
	fin, _, errFin := k.GetIntegerValue("LastUsedTimeStop")
	if errDebut != nil && !errors.Is(errDebut, registry.ErrNotExist) {
		return false, errDebut
	}
	if errFin != nil && !errors.Is(errFin, registry.ErrNotExist) {
		return false, errFin
	}
	if debut == 0 || fin != 0 {
		return false, nil
	}
	// FILETIME (100 ns depuis 1601) → time.Time.
	debutTime := time.Unix(0, (int64(debut)-116444736000000000)*100).UTC()
	age := maintenant.Sub(debutTime)
	return age >= 0 && age <= ageMaxUsageMicroCamera, nil
}

var procGetWindowThreadProcessIdPresence = user32.NewProc("GetWindowThreadProcessId")

// processusPremierPlan : nom de fichier du processus de la fenêtre
// au premier plan (« WINWORD.EXE »). Jamais le titre de la fenêtre :
// il n'est ni lu, ni enregistré, ni affiché. Notre propre fenêtre
// rend « MarexGen.exe » (catégorie marexgen).
func processusPremierPlan() (string, error) {
	fg, _, _ := procGetForegroundWindow.Call()
	if fg == 0 {
		return "", errors.New("aucune fenêtre au premier plan")
	}
	var pid uint32
	procGetWindowThreadProcessIdPresence.Call(fg, uintptr(unsafe.Pointer(&pid)))
	if pid == 0 {
		return "", errors.New("processus du premier plan illisible")
	}
	if pid == uint32(os.Getpid()) {
		return "MarexGen.exe", nil
	}
	h, err := windows.OpenProcess(windows.PROCESS_QUERY_LIMITED_INFORMATION, false, pid)
	if err != nil {
		return "", err
	}
	defer windows.CloseHandle(h)
	buf := make([]uint16, windows.MAX_PATH)
	taille := uint32(len(buf))
	if err := windows.QueryFullProcessImageName(h, 0, &buf[0], &taille); err != nil {
		return "", err
	}
	return filepath.Base(windows.UTF16ToString(buf[:taille])), nil
}

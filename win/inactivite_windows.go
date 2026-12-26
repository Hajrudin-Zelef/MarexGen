//go:build windows

package main

import (
	"errors"
	"time"
	"unsafe"
)

// Sonde d'usage du panneau compact : curseur dans le rectangle de NOTRE
// fenêtre (GetCursorPos/GetWindowRect, pixels physiques tous les deux), ou
// fenêtre au premier plan avec une saisie de moins de 2 s (GetLastInputInfo
// est global : si nous sommes au premier plan, la saisie nous est destinée).

var (
	procGetCursorPos        = user32.NewProc("GetCursorPos")
	procGetWindowRect       = user32.NewProc("GetWindowRect")
	procGetForegroundWindow = user32.NewProc("GetForegroundWindow")
	procGetLastInputInfo    = user32.NewProc("GetLastInputInfo")
	procGetTickCount        = kernel32Pp.NewProc("GetTickCount")
)

const saisieRecenteMs = 2000

type pointWin struct{ x, y int32 }

type infoDerniereSaisie struct {
	taille uint32
	tick   uint32
}

type sondeUsageWindows struct{}

func nouvelleSondeUsage() SondeUsage { return sondeUsageWindows{} }

func (sondeUsageWindows) Utilise() (bool, bool) {
	h, err := notreFenetre()
	if err != nil {
		return false, false
	}
	var pt pointWin
	var r rectWin
	if ok, _, _ := procGetCursorPos.Call(uintptr(unsafe.Pointer(&pt))); ok == 0 {
		return false, false
	}
	if ok, _, _ := procGetWindowRect.Call(h, uintptr(unsafe.Pointer(&r))); ok == 0 {
		return false, false
	}
	if pt.x >= r.left && pt.x < r.right && pt.y >= r.top && pt.y < r.bottom {
		return true, true
	}
	if fg, _, _ := procGetForegroundWindow.Call(); fg != h {
		return false, true
	}
	info := infoDerniereSaisie{taille: uint32(unsafe.Sizeof(infoDerniereSaisie{}))}
	if ok, _, _ := procGetLastInputInfo.Call(uintptr(unsafe.Pointer(&info))); ok == 0 {
		return false, false
	}
	tick, _, _ := procGetTickCount.Call()
	// Soustraction en uint32 : correcte après le retour à zéro (49,7 jours).
	return uint32(tick)-info.tick < saisieRecenteMs, true
}

// dureeInactivite (lot 16C) : durée depuis la dernière saisie
// clavier/souris, toutes applications confondues (GetLastInputInfo
// global). Erreur = illisible, l'appelant se tait.
func dureeInactivite() (time.Duration, error) {
	info := infoDerniereSaisie{taille: uint32(unsafe.Sizeof(infoDerniereSaisie{}))}
	if ok, _, _ := procGetLastInputInfo.Call(uintptr(unsafe.Pointer(&info))); ok == 0 {
		return 0, errors.New("GetLastInputInfo en échec")
	}
	tick, _, _ := procGetTickCount.Call()
	// Soustraction en uint32 : correcte après le retour à zéro (49,7 jours).
	return time.Duration(uint32(tick)-info.tick) * time.Millisecond, nil
}

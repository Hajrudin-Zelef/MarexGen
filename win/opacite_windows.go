//go:build windows

package main

import (
	"errors"
	"os"
	"unsafe"

	"golang.org/x/sys/windows"
)

// Transparence de la fenêtre MarexGen : WS_EX_LAYERED +
// SetLayeredWindowAttributes(LWA_ALPHA). Le HWND est retrouvé par la classe
// de fenêtre posée dans options.Windows (WindowClassName) ET le processus
// courant, pour ne jamais toucher la fenêtre d'une autre application.

const classeFenetre = "MarexGenFenetre"

var (
	procFindWindowExW              = user32.NewProc("FindWindowExW")
	procGetWindowThreadProcessId   = user32.NewProc("GetWindowThreadProcessId")
	procGetWindowLongPtrW          = user32.NewProc("GetWindowLongPtrW")
	procSetWindowLongPtrW          = user32.NewProc("SetWindowLongPtrW")
	procSetLayeredWindowAttributes = user32.NewProc("SetLayeredWindowAttributes")
)

const (
	gwlExStyle  = ^uintptr(19) // GWL_EXSTYLE = -20
	wsExLayered = 0x00080000
	lwaAlpha    = 0x00000002
)

func notreFenetre() (uintptr, error) {
	classe, err := windows.UTF16PtrFromString(classeFenetre)
	if err != nil {
		return 0, err
	}
	pid := uint32(os.Getpid())
	var apres uintptr
	for {
		h, _, _ := procFindWindowExW.Call(0, apres, uintptr(unsafe.Pointer(classe)), 0)
		if h == 0 {
			return 0, errors.New("fenêtre MarexGen introuvable")
		}
		var p uint32
		procGetWindowThreadProcessId.Call(h, uintptr(unsafe.Pointer(&p)))
		if p == pid {
			return h, nil
		}
		apres = h
	}
}

func opacitePlateforme(pourcent int) error {
	h, err := notreFenetre()
	if err != nil {
		return err
	}
	style, _, _ := procGetWindowLongPtrW.Call(h, gwlExStyle)
	if pourcent >= 100 {
		if style&wsExLayered != 0 {
			procSetWindowLongPtrW.Call(h, gwlExStyle, style&^wsExLayered)
		}
		return nil
	}
	if style&wsExLayered == 0 {
		procSetWindowLongPtrW.Call(h, gwlExStyle, style|wsExLayered)
	}
	alpha := uintptr(pourcent * 255 / 100)
	if r, _, e := procSetLayeredWindowAttributes.Call(h, 0, alpha, lwaAlpha); r == 0 {
		return e
	}
	return nil
}

var procShowWindow = user32.NewProc("ShowWindow")

const swShowNoActivate = 4 // SW_SHOWNOACTIVATE

var procGetWindowPlacement = user32.NewProc("GetWindowPlacement")

// placementFenetre : WINDOWPLACEMENT (44 octets).
type placementFenetre struct {
	longueur, drapeaux, etat uint32
	_                        [8]int32 // points et rectangle, inutiles ici
}

const (
	swShowMinimized       = 2
	wpfRestoreToMaximized = 2
)

// reduitePlateforme : réduite dans la barre des tâches ? agrandie avant ?
func reduitePlateforme() (bool, bool) {
	h, err := notreFenetre()
	if err != nil {
		return false, false
	}
	p := placementFenetre{}
	p.longueur = uint32(unsafe.Sizeof(p))
	if r, _, _ := procGetWindowPlacement.Call(h, uintptr(unsafe.Pointer(&p))); r == 0 || p.etat != swShowMinimized {
		return false, false
	}
	return true, p.drapeaux&wpfRestoreToMaximized != 0
}

// afficherSansFocus : montre notre fenêtre sans prendre le focus de
// l'application en cours (lot 14n, barre mini).
func afficherSansFocus() bool {
	h, err := notreFenetre()
	if err != nil {
		return false
	}
	procShowWindow.Call(h, swShowNoActivate)
	return true
}

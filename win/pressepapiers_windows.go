//go:build windows

package main

import (
	"errors"
	"fmt"
	"runtime"
	"strings"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"
)

// Presse-papiers Windows, en lecture seule : texte Unicode (CF_UNICODETEXT)
// d'abord, sinon image (CF_DIB, que Windows fabrique aussi à partir d'une
// capture d'écran ou d'une image copiée dans un navigateur).

var (
	kernel32Pp                     = windows.NewLazySystemDLL("kernel32.dll")
	procOpenClipboard              = user32.NewProc("OpenClipboard")
	procCloseClipboard             = user32.NewProc("CloseClipboard")
	procGetClipboardData           = user32.NewProc("GetClipboardData")
	procIsClipboardFormatAvailable = user32.NewProc("IsClipboardFormatAvailable")
	procGlobalLock                 = kernel32Pp.NewProc("GlobalLock")
	procGlobalUnlock               = kernel32Pp.NewProc("GlobalUnlock")
	procGlobalSize                 = kernel32Pp.NewProc("GlobalSize")
)

const (
	cfDIB             = 8
	cfUnicodeText     = 13
	pressePapiersMaxO = 256 << 20 // au-delà : refusé (image géante)
)

func lirePressePapiersPlateforme() (contenuPressePapiers, error) {
	// Le presse-papiers ouvert appartient au thread appelant jusqu'à
	// CloseClipboard : la goroutine ne doit pas changer de thread entre-temps.
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	ouvert := false
	for essai := 0; essai < 10; essai++ {
		if r, _, _ := procOpenClipboard.Call(0); r != 0 {
			ouvert = true
			break
		}
		time.Sleep(30 * time.Millisecond)
	}
	if !ouvert {
		return contenuPressePapiers{}, errors.New("occupé par une autre application, réessaie")
	}
	defer procCloseClipboard.Call()

	if disponible(cfUnicodeText) {
		brut, err := lireBloc(cfUnicodeText)
		if err != nil {
			return contenuPressePapiers{}, err
		}
		u16 := make([]uint16, len(brut)/2)
		for i := range u16 {
			u16[i] = uint16(brut[2*i]) | uint16(brut[2*i+1])<<8
		}
		texte := strings.ReplaceAll(windows.UTF16ToString(u16), "\r\n", "\n")
		if strings.TrimSpace(texte) != "" {
			return contenuPressePapiers{Texte: texte}, nil
		}
	}
	if disponible(cfDIB) {
		brut, err := lireBloc(cfDIB)
		if err != nil {
			return contenuPressePapiers{}, err
		}
		return contenuPressePapiers{DIB: brut}, nil
	}
	return contenuPressePapiers{}, nil
}

func disponible(format uintptr) bool {
	r, _, _ := procIsClipboardFormatAvailable.Call(format)
	return r != 0
}

// lireBloc : copie le bloc mémoire du format (le presse-papiers en reste
// propriétaire : jamais libéré ici).
func lireBloc(format uintptr) ([]byte, error) {
	h, _, err := procGetClipboardData.Call(format)
	if h == 0 {
		return nil, fmt.Errorf("lecture du presse-papiers : %v", err)
	}
	taille, _, _ := procGlobalSize.Call(h)
	if taille == 0 {
		return nil, errors.New("presse-papiers vide ou illisible")
	}
	if taille > pressePapiersMaxO {
		return nil, errors.New("contenu trop gros")
	}
	p, _, err := procGlobalLock.Call(h)
	if p == 0 {
		return nil, fmt.Errorf("verrouillage du presse-papiers : %v", err)
	}
	defer procGlobalUnlock.Call(h)
	// p vient de GlobalLock (mémoire hors Go) : conversion sans copie de
	// pointeur Go, puis copie dans une tranche Go.
	source := unsafe.Slice((*byte)(*(*unsafe.Pointer)(unsafe.Pointer(&p))), int(taille))
	return append([]byte(nil), source...), nil
}

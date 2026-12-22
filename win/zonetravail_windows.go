//go:build windows

package main

import (
	"unsafe"

	"golang.org/x/sys/windows"
)

// Zone de travail Windows : SystemParametersInfoW(SPI_GETWORKAREA) —
// rectangle de l'écran principal hors barre des tâches.

type rectWin struct {
	left, top, right, bottom int32
}

var (
	user32                    = windows.NewLazySystemDLL("user32.dll")
	procSystemParametersInfoW = user32.NewProc("SystemParametersInfoW")
	procGetDpiForSystem       = user32.NewProc("GetDpiForSystem")
)

const spiGetWorkArea = 0x0030

func zoneTravailPlateforme() (int, int, int, int, bool) {
	var r rectWin
	ret, _, _ := procSystemParametersInfoW.Call(
		spiGetWorkArea, 0, uintptr(unsafe.Pointer(&r)), 0)
	if ret == 0 {
		return 0, 0, 0, 0, false
	}
	return int(r.left), int(r.top), int(r.right - r.left), int(r.bottom - r.top), true
}

// echellePlateforme : facteur DPI de l'écran principal (GetDpiForSystem,
// Windows 10 1607+). Indisponible : 1.
func echellePlateforme() float64 {
	if procGetDpiForSystem.Find() != nil {
		return 1
	}
	dpi, _, _ := procGetDpiForSystem.Call()
	if dpi == 0 {
		return 1
	}
	return float64(dpi) / 96
}

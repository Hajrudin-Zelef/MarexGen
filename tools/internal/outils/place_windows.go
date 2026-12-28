//go:build windows

package outils

import (
	"syscall"
	"unsafe"
)

var (
	kernel32               = syscall.NewLazyDLL("kernel32.dll")
	procGetDiskFreeSpaceEx = kernel32.NewProc("GetDiskFreeSpaceExW")
)

// PlaceLibreSysteme : octets libres pour l'utilisateur sur le disque du
// dossier, via kernel32 (pas de dépendance nouvelle).
func PlaceLibreSysteme(dossier string) (uint64, error) {
	chemin, err := syscall.UTF16PtrFromString(dossier)
	if err != nil {
		return 0, err
	}
	var libreUtilisateur, total, libreTotal uint64
	ret, _, errAppel := procGetDiskFreeSpaceEx.Call(
		uintptr(unsafe.Pointer(chemin)),
		uintptr(unsafe.Pointer(&libreUtilisateur)),
		uintptr(unsafe.Pointer(&total)),
		uintptr(unsafe.Pointer(&libreTotal)),
	)
	if ret == 0 {
		return 0, errAppel
	}
	return libreUtilisateur, nil
}

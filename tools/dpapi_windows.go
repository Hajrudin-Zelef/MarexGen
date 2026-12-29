//go:build windows

package main

import (
	"unsafe"

	"golang.org/x/sys/windows"
)

type blobDonnees struct {
	cbData uint32
	pbData *byte
}

var (
	crypt32          = windows.NewLazySystemDLL("crypt32.dll")
	cryptProtectData = crypt32.NewProc("CryptProtectData")
	cryptUnprotect   = crypt32.NewProc("CryptUnprotectData")
)

func chiffrerDPAPI(clair []byte) ([]byte, error) {
	if len(clair) == 0 { // fichier vide : évite la panique sur &clair[0]
		return nil, windows.ERROR_INVALID_DATA
	}
	entree := blobDonnees{uint32(len(clair)), &clair[0]}
	var sortie blobDonnees
	r, _, err := cryptProtectData.Call(
		uintptr(unsafe.Pointer(&entree)), 0, 0, 0, 0, 0,
		uintptr(unsafe.Pointer(&sortie)))
	if r == 0 {
		return nil, err
	}
	defer windows.LocalFree(windows.Handle(unsafe.Pointer(sortie.pbData)))
	return append([]byte(nil), unsafe.Slice(sortie.pbData, sortie.cbData)...), nil
}

func dechiffrerDPAPI(chiffre []byte) ([]byte, error) {
	if len(chiffre) == 0 { // fichier vide : évite la panique sur &chiffre[0]
		return nil, windows.ERROR_INVALID_DATA
	}
	entree := blobDonnees{uint32(len(chiffre)), &chiffre[0]}
	var sortie blobDonnees
	r, _, err := cryptUnprotect.Call(
		uintptr(unsafe.Pointer(&entree)), 0, 0, 0, 0, 0,
		uintptr(unsafe.Pointer(&sortie)))
	if r == 0 {
		return nil, err
	}
	defer windows.LocalFree(windows.Handle(unsafe.Pointer(sortie.pbData)))
	return append([]byte(nil), unsafe.Slice(sortie.pbData, sortie.cbData)...), nil
}

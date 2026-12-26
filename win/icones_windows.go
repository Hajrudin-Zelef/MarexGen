//go:build windows

package main

// Lot 18-2 (correction 7) : icônes réelles de Windows.
// SHGetFileInfoW avec SHGFI_USEFILEATTRIBUTES donne l'icône de
// l'extension (ou du dossier) sans qu'un fichier existe. Pour les
// grandes tailles (écran à 150/200 %), la liste d'images système
// (SHGetImageList, SHIL_EXTRALARGE 48 px, SHIL_JUMBO 256 px) fournit
// l'icône nette ; repli sur l'icône large de SHGetFileInfo (32 px).
// Conversion HICON → PNG transparent via GetIconInfo + GetDIBits.
// À vérifier sur le vrai PC (aucun Windows sur la machine de dev).
// Lot 18-2 B : iconeSysteme n'est appelée que sous extractionIconeMu
// (icones.go) — jamais deux SHGetFileInfo en parallèle — et un échec
// est retenté par l'appelant sans être mis en cache.

import (
	"errors"
	"image"
	"runtime"
	"syscall"
	"unsafe"
)

var (
	shell32Icones = syscall.NewLazyDLL("shell32.dll")
	user32Icones  = syscall.NewLazyDLL("user32.dll")
	gdi32Icones   = syscall.NewLazyDLL("gdi32.dll")
	ole32Icones   = syscall.NewLazyDLL("ole32.dll")

	procCoInitializeEx = ole32Icones.NewProc("CoInitializeEx")
	procCoUninitialize = ole32Icones.NewProc("CoUninitialize")

	procSHGetFileInfoW     = shell32Icones.NewProc("SHGetFileInfoW")
	procSHGetImageList     = shell32Icones.NewProc("SHGetImageList")
	procGetIconInfo        = user32Icones.NewProc("GetIconInfo")
	procDestroyIcon        = user32Icones.NewProc("DestroyIcon")
	procGetDC              = user32Icones.NewProc("GetDC")
	procReleaseDC          = user32Icones.NewProc("ReleaseDC")
	procGetObjectW         = gdi32Icones.NewProc("GetObjectW")
	procGetDIBits          = gdi32Icones.NewProc("GetDIBits")
	procDeleteObject       = gdi32Icones.NewProc("DeleteObject")
	procCreateCompatibleDC = gdi32Icones.NewProc("CreateCompatibleDC")
	procDeleteDC           = gdi32Icones.NewProc("DeleteDC")
)

const (
	shgfiIcon           = 0x000000100
	shgfiUseFileAttrs   = 0x000000010
	shgfiSysIconIndex   = 0x000004000
	shgfiLargeIcon      = 0x000000000
	fileAttributeNormal = 0x000000080
	fileAttributeDir    = 0x000000010
	shilExtraLarge      = 2 // 48 px
	shilJumbo           = 4 // 256 px
	ildTransparent      = 0x000000001
	dibRGBColors        = 0
)

// shFileInfoW : miroir de SHFILEINFOW (amd64/arm64).
type shFileInfoW struct {
	hIcon         uintptr
	iIcon         int32
	dwAttributes  uint32
	szDisplayName [260]uint16
	szTypeName    [80]uint16
}

type iconInfo struct {
	fIcon    int32
	xHotspot uint32
	yHotspot uint32
	hbmMask  uintptr
	hbmColor uintptr
}

type bitmapInfoHeader struct {
	biSize          uint32
	biWidth         int32
	biHeight        int32
	biPlanes        uint16
	biBitCount      uint16
	biCompression   uint32
	biSizeImage     uint32
	biXPelsPerMeter int32
	biYPelsPerMeter int32
	biClrUsed       uint32
	biClrImportant  uint32
}

type bitmap struct {
	bmType       int32
	bmWidth      int32
	bmHeight     int32
	bmWidthBytes int32
	bmPlanes     uint16
	bmBitsPixel  uint16
	bmBits       uintptr
}

// iidIImageList : {46EB5926-582E-4017-9FDF-E8998DAA0950}
var iidIImageList = [16]byte{
	0x26, 0x59, 0xEB, 0x46, 0x2E, 0x58, 0x17, 0x40,
	0x9F, 0xDF, 0xE8, 0x99, 0x8D, 0xAA, 0x09, 0x50,
}

// IImageList : seuls Release et GetIcon nous servent, les autres
// entrées de la vtable sont là pour les bons décalages.
type iImageList struct {
	vtable *iImageListVtbl
}

type iImageListVtbl struct {
	queryInterface  uintptr
	addRef          uintptr
	release         uintptr
	add             uintptr
	replaceIcon     uintptr
	setOverlayImage uintptr
	replace         uintptr
	addMasked       uintptr
	draw            uintptr
	remove          uintptr
	getIcon         uintptr
}

func iconeSysteme(extension string, taille int) (image.Image, error) {
	// SHGetFileInfo demande COM, et COM vaut par thread.
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	const coinitAppartement = 0x2
	if ret, _, _ := procCoInitializeEx.Call(0, coinitAppartement); ret == 0 || ret == 1 {
		defer procCoUninitialize.Call()
	}
	nom := "fichier" + extension
	attributs := uintptr(fileAttributeNormal)
	if extension == "dossier" {
		nom = "dossier"
		attributs = fileAttributeDir
	}
	nomUTF16, err := syscall.UTF16PtrFromString(nom)
	if err != nil {
		return nil, err
	}
	// Grandes tailles : index système puis liste d'images (48/256 px).
	if taille > 32 {
		if img, err := iconeGrande(nomUTF16, attributs, taille); err == nil {
			return img, nil
		}
	}
	var info shFileInfoW
	ret, _, _ := procSHGetFileInfoW.Call(
		uintptr(unsafe.Pointer(nomUTF16)), attributs,
		uintptr(unsafe.Pointer(&info)), unsafe.Sizeof(info),
		shgfiIcon|shgfiUseFileAttrs|shgfiLargeIcon)
	if ret == 0 || info.hIcon == 0 {
		return nil, errors.New("SHGetFileInfo sans icône")
	}
	defer procDestroyIcon.Call(info.hIcon)
	return imageDepuisHIcon(info.hIcon)
}

func iconeGrande(nomUTF16 *uint16, attributs uintptr, taille int) (image.Image, error) {
	var info shFileInfoW
	ret, _, _ := procSHGetFileInfoW.Call(
		uintptr(unsafe.Pointer(nomUTF16)), attributs,
		uintptr(unsafe.Pointer(&info)), unsafe.Sizeof(info),
		shgfiSysIconIndex|shgfiUseFileAttrs)
	if ret == 0 || info.iIcon < 0 {
		return nil, errors.New("index d'icône introuvable")
	}
	genre := uintptr(shilExtraLarge)
	if taille > 48 {
		genre = shilJumbo
	}
	var liste *iImageList
	ret, _, _ = procSHGetImageList.Call(genre,
		uintptr(unsafe.Pointer(&iidIImageList[0])),
		uintptr(unsafe.Pointer(&liste)))
	if ret != 0 || liste == nil { // S_OK = 0
		return nil, errors.New("SHGetImageList indisponible")
	}
	var hIcon uintptr
	ret, _, _ = syscall.SyscallN(liste.vtable.getIcon,
		uintptr(unsafe.Pointer(liste)), uintptr(info.iIcon),
		ildTransparent, uintptr(unsafe.Pointer(&hIcon)))
	syscall.SyscallN(liste.vtable.release, uintptr(unsafe.Pointer(liste)))
	if ret != 0 || hIcon == 0 {
		return nil, errors.New("GetIcon sans icône")
	}
	defer procDestroyIcon.Call(hIcon)
	return imageDepuisHIcon(hIcon)
}

func imageDepuisHIcon(hIcon uintptr) (image.Image, error) {
	var info iconInfo
	ret, _, _ := procGetIconInfo.Call(hIcon, uintptr(unsafe.Pointer(&info)))
	if ret == 0 || info.hbmColor == 0 {
		return nil, errors.New("GetIconInfo en échec")
	}
	defer procDeleteObject.Call(info.hbmColor)
	if info.hbmMask != 0 {
		defer procDeleteObject.Call(info.hbmMask)
	}
	var bmp bitmap
	ret, _, _ = procGetObjectW.Call(info.hbmColor, unsafe.Sizeof(bmp),
		uintptr(unsafe.Pointer(&bmp)))
	if ret == 0 || bmp.bmWidth <= 0 || bmp.bmHeight <= 0 {
		return nil, errors.New("GetObject en échec")
	}
	largeur, hauteur := int(bmp.bmWidth), int(bmp.bmHeight)
	pixels, err := bitsBitmap(info.hbmColor, largeur, hauteur)
	if err != nil {
		return nil, err
	}
	var masque []byte
	if info.hbmMask != 0 {
		masque, _ = bitsBitmap(info.hbmMask, largeur, hauteur)
	}
	return imageDepuisBGRA(largeur, hauteur, pixels, masque), nil
}

func bitsBitmap(hBitmap uintptr, largeur, hauteur int) ([]byte, error) {
	hdc, _, _ := procGetDC.Call(0)
	if hdc == 0 {
		return nil, errors.New("GetDC en échec")
	}
	defer procReleaseDC.Call(0, hdc)
	dc, _, _ := procCreateCompatibleDC.Call(hdc)
	if dc == 0 {
		return nil, errors.New("CreateCompatibleDC en échec")
	}
	defer procDeleteDC.Call(dc)
	entete := bitmapInfoHeader{
		biSize:     40,
		biWidth:    int32(largeur),
		biHeight:   -int32(hauteur), // haut en bas
		biPlanes:   1,
		biBitCount: 32,
	}
	pixels := make([]byte, largeur*hauteur*4)
	ret, _, _ := procGetDIBits.Call(dc, hBitmap, 0, uintptr(hauteur),
		uintptr(unsafe.Pointer(&pixels[0])),
		uintptr(unsafe.Pointer(&entete)), dibRGBColors)
	if ret == 0 {
		return nil, errors.New("GetDIBits en échec")
	}
	return pixels, nil
}

//go:build windows

package fichiers

import (
	"fmt"
	"os/exec"
	"runtime"
	"syscall"
	"unsafe"
)

const createNoWindow = 0x08000000

var (
	shell32              = syscall.NewLazyDLL("shell32.dll")
	procSHOpenWithDialog = shell32.NewProc("SHOpenWithDialog")
	ole32                = syscall.NewLazyDLL("ole32.dll")
	procCoInitializeEx   = ole32.NewProc("CoInitializeEx")
	procCoUninitialize   = ole32.NewProc("CoUninitialize")
)

// openasinfo : OPENASINFO (shlobj_core.h).
type openasinfo struct {
	pcszFile    *uint16
	pcszClass   *uint16
	oaifInFlags uint32
}

const (
	oaifAllowRegistration = 0x1 // case « Toujours utiliser cette application »
	oaifExec              = 0x4 // ouvre le fichier après le choix
	coinitApartment       = 0x2
	hrAnnule              = 0x800704C7 // ERROR_CANCELLED : fenêtre fermée sans choix
)

// OuvrirAvecPlateforme : fenêtre Windows native « Comment voulez-vous ouvrir
// ce fichier ? » (SHOpenWithDialog). Jamais appelée automatiquement.
func OuvrirAvecPlateforme(chemin string) error {
	fichier, err := syscall.UTF16PtrFromString(chemin)
	if err != nil {
		return err
	}
	// Fenêtre du shell : COM en mode appartement, sur un seul fil Windows.
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	if hr, _, _ := procCoInitializeEx.Call(0, coinitApartment); int32(hr) >= 0 {
		defer procCoUninitialize.Call()
	}
	info := openasinfo{pcszFile: fichier, oaifInFlags: oaifAllowRegistration | oaifExec}
	r, _, _ := procSHOpenWithDialog.Call(0, uintptr(unsafe.Pointer(&info)))
	runtime.KeepAlive(&info)
	if code := uint32(r); int32(code) < 0 && code != hrAnnule {
		return fmt.Errorf("« Ouvrir avec » a échoué (code %#x)", code)
	}
	return nil
}

// AfficherDansDossierPlateforme : explorer.exe /select,<chemin>, sans console.
func AfficherDansDossierPlateforme(chemin string) error {
	cmd := exec.Command("explorer.exe")
	// Ligne écrite à la main : Go entourerait tout l'argument de guillemets dès
	// qu'il y a un espace, et l'Explorateur ouvrirait alors « Documents ». Un
	// nom Windows ne contient jamais de guillemet.
	cmd.SysProcAttr = &syscall.SysProcAttr{
		CmdLine:       `explorer.exe /select,"` + chemin + `"`,
		CreationFlags: createNoWindow,
	}
	return cmd.Start()
}

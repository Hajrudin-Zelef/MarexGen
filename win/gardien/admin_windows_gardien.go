//go:build windows

package gardien

// Élévation (section 6) : ShellExecuteExW avec le verbe « runas »,
// PowerShell par son chemin complet, script constant en
// -EncodedCommand (amorce courte + empreinte, voir admin_gardien.go). Refus de la fenêtre
// Windows = erreur 1223 → « Refusé, rien n'a changé ». Attente
// bornée par le délai de la réparation ; handles fermés dans tous les cas.

import (
	"os/exec"
	"runtime"
	"syscall"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"
)

var (
	dllShell32              = windows.NewLazySystemDLL("shell32.dll")
	dllKernel32             = windows.NewLazySystemDLL("kernel32.dll")
	procShellExecuteExW     = dllShell32.NewProc("ShellExecuteExW")
	procGetSystemDirectoryW = dllKernel32.NewProc("GetSystemDirectoryW")
	procWaitForSingleObject = dllKernel32.NewProc("WaitForSingleObject")
	procGetExitCodeProcess  = dllKernel32.NewProc("GetExitCodeProcess")
	procTerminateProcess    = dllKernel32.NewProc("TerminateProcess")
)

const (
	seeMaskNoCloseProcess = 0x00000040
	seeMaskNoAsync        = 0x00000100
	seeMaskFlagNoUI       = 0x00000400
	swHide                = 0
	waitObject0           = 0x00000000
	waitTimeout           = 0x00000102
	erreurRefusUAC        = 1223 // ERROR_CANCELLED
)

// shellExecuteInfoW : SHELLEXECUTEINFOW (64 bits).
type shellExecuteInfoW struct {
	cbSize         uint32
	fMask          uint32
	hwnd           uintptr
	lpVerb         *uint16
	lpFile         *uint16
	lpParameters   *uint16
	lpDirectory    *uint16
	nShow          int32
	hInstApp       uintptr
	lpIDList       uintptr
	lpClass        *uint16
	hkeyClass      uintptr
	dwHotKey       uint32
	hIconOrMonitor uintptr
	hProcess       uintptr
}

// dossierSysteme : GetSystemDirectoryW (ex. C:\Windows\System32),
// rendu par Windows, jamais deviné ni pris du PATH.
func dossierSysteme() (string, error) {
	buf := make([]uint16, 512)
	r, _, err := procGetSystemDirectoryW.Call(
		uintptr(unsafe.Pointer(&buf[0])), uintptr(len(buf)))
	if r == 0 || int(r) > len(buf) {
		return "", errIndisponible
	}
	_ = err
	return windows.UTF16ToString(buf[:r]), nil
}

// lancerAdmin : delai ne compte qu'à partir du lancement réel. Le temps
// passé devant la fenêtre d'accord de Windows n'en fait pas partie,
// sinon une réponse lente ferait tuer la réparation dès son départ.
func lancerAdmin(programme, arguments string, delai time.Duration) (ResultatExec, error) {
	// ShellExecuteEx demande COM sur un fil d'exécution fixe.
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	const appartement, sansDDE = 0x2, 0x4
	if err := windows.CoInitializeEx(0, appartement|sansDDE); err == nil || err == syscall.Errno(1) {
		defer windows.CoUninitialize()
	}
	verbe, err := windows.UTF16PtrFromString("runas")
	if err != nil {
		return ResultatExec{}, errIndisponible
	}
	fichier, err := windows.UTF16PtrFromString(programme)
	if err != nil {
		return ResultatExec{}, errIndisponible
	}
	params, err := windows.UTF16PtrFromString(arguments)
	if err != nil {
		return ResultatExec{}, errIndisponible
	}
	info := shellExecuteInfoW{
		fMask:        seeMaskNoCloseProcess | seeMaskNoAsync | seeMaskFlagNoUI,
		hwnd:         uintptr(windows.GetForegroundWindow()), // accord affiché devant
		lpVerb:       verbe,
		lpFile:       fichier,
		lpParameters: params,
		nShow:        swHide,
	}
	info.cbSize = uint32(unsafe.Sizeof(info))
	r, _, callErr := procShellExecuteExW.Call(uintptr(unsafe.Pointer(&info)))
	if r == 0 {
		if errno, ok := callErr.(syscall.Errno); ok && int(errno) == erreurRefusUAC {
			return ResultatExec{RefusUAC: true}, errRefusUAC
		}
		return ResultatExec{}, errIndisponible
	}
	if info.hProcess == 0 {
		return ResultatExec{}, errIndisponible
	}
	defer windows.CloseHandle(windows.Handle(info.hProcess))

	attente, _, _ := procWaitForSingleObject.Call(info.hProcess, uintptr(uint32(delai/time.Millisecond)))
	if attente == waitTimeout {
		// Limite Go atteinte : on tente d'arrêter le processus élevé
		// (Windows peut le refuser à un compte non admin), puis on
		// rend « délai dépassé » — la relecture dira la vérité.
		procTerminateProcess.Call(info.hProcess, 1)
		procWaitForSingleObject.Call(info.hProcess, 2000)
		return ResultatExec{DelaiDepasse: true}, nil
	}
	if attente != waitObject0 {
		return ResultatExec{}, errIndisponible
	}
	var code uint32
	r, _, _ = procGetExitCodeProcess.Call(info.hProcess, uintptr(unsafe.Pointer(&code)))
	if r == 0 {
		return ResultatExec{}, errIndisponible
	}
	return ResultatExec{Code: int(code)}, nil
}

// preparerCommandeGardien : fenêtre cachée pour les commandes directes.
func preparerCommandeGardien(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{
		HideWindow:    true,
		CreationFlags: 0x08000000, // CREATE_NO_WINDOW
	}
}

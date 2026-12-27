//go:build windows

package main

import (
	"fmt"
	"syscall"
	"unsafe"
)

// versCorbeille : corbeille de Windows (SHFileOperation, sans
// confirmation, annulable depuis la corbeille).
func versCorbeille(chemin string) error {
	type shFileOp struct {
		hwnd                  uintptr
		wFunc                 uint32
		pFrom                 *uint16
		pTo                   *uint16
		fFlags                uint16
		fAnyOperationsAborted int32
		hNameMappings         uintptr
		lpszProgressTitle     *uint16
	}
	depuis, err := syscall.UTF16FromString(chemin)
	if err != nil {
		return err
	}
	depuis = append(depuis, 0) // la liste de chemins finit par deux zéros
	op := shFileOp{
		wFunc:  3, // FO_DELETE
		pFrom:  &depuis[0],
		fFlags: 0x0040 | 0x0010 | 0x0400 | 0x0004, // ALLOWUNDO | NOCONFIRMATION | NOERRORUI | SILENT
	}
	shell32 := syscall.NewLazyDLL("shell32.dll")
	proc := shell32.NewProc("SHFileOperationW")
	ret, _, _ := proc.Call(uintptr(unsafe.Pointer(&op)))
	if ret != 0 {
		return fmt.Errorf("corbeille refusée (%d)", ret)
	}
	return nil
}

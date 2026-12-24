//go:build windows

package navigateur

import (
	"os"
	"syscall"
)

// ouvrirPartage ouvre le .partial en lecture partagée (lecture + écriture +
// suppression permises) pendant que browse l'écrit/le remplace.
func ouvrirPartage(chemin string) (*os.File, error) {
	p, err := syscall.UTF16PtrFromString(chemin)
	if err != nil {
		return nil, err
	}
	h, err := syscall.CreateFile(p, syscall.GENERIC_READ,
		syscall.FILE_SHARE_READ|syscall.FILE_SHARE_WRITE|syscall.FILE_SHARE_DELETE,
		nil, syscall.OPEN_EXISTING, syscall.FILE_ATTRIBUTE_NORMAL, 0)
	if err != nil {
		return nil, err
	}
	return os.NewFile(uintptr(h), chemin), nil
}

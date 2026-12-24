//go:build !windows

package navigateur

import "os"

func ouvrirPartage(chemin string) (*os.File, error) {
	return os.Open(chemin)
}

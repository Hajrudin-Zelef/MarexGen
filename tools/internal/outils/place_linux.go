//go:build linux

package outils

import "syscall"

// PlaceLibreSysteme : octets libres sur le disque du dossier (développement).
func PlaceLibreSysteme(dossier string) (uint64, error) {
	var st syscall.Statfs_t
	if err := syscall.Statfs(dossier, &st); err != nil {
		// Le dossier n'existe peut-être pas encore : son parent suffit.
		if err := syscall.Statfs("/", &st); err != nil {
			return 0, err
		}
	}
	return st.Bavail * uint64(st.Bsize), nil
}

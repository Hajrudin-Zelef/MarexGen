//go:build !windows

package main

// Lot 19-4, hors Windows (dev/tests) : place libre via statfs, vie
// d'un processus via signal 0. La vraie installation est Windows.

import (
	"os"
	"syscall"
)

func espaceLibreMAJ(chemin string) (int64, error) {
	var stat syscall.Statfs_t
	if err := syscall.Statfs(chemin, &stat); err != nil {
		return 0, err
	}
	return int64(stat.Bavail) * int64(stat.Bsize), nil
}

func processusVivantMAJ(pid int) bool {
	if pid <= 0 {
		return false
	}
	proc, err := os.FindProcess(pid)
	if err != nil {
		return false
	}
	return proc.Signal(syscall.Signal(0)) == nil
}

func poserRepriseMAJ(string, string) {}
func retirerRepriseMAJ()             {}
func tuerEnfantsMAJ(int)             {}

//go:build windows

package outils

import (
	"os/exec"
	"syscall"
)

// sansConsole : pas de fenêtre noire (CREATE_NO_WINDOW).
func sansConsole(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
}

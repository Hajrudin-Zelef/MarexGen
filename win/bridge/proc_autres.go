//go:build !windows

package bridge

import (
	"os/exec"
	"syscall"
)

// preparerArbre : le pont part dans son propre groupe de processus, pour
// pouvoir tuer tout l'arbre (pilote Playwright, Chromium) d'un signal.
func preparerArbre(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
}

// tuerArbre tue le groupe entier du pont (SIGKILL sur -pid), Kill() en
// repli si le groupe n'existe déjà plus.
func tuerArbre(cmd *exec.Cmd) {
	if cmd == nil || cmd.Process == nil {
		return
	}
	if err := syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL); err != nil {
		_ = cmd.Process.Kill()
	}
}

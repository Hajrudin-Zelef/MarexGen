//go:build windows

package navigateur

import (
	"os/exec"
	"syscall"
)

// createNoWindow : CREATE_NO_WINDOW (lot 14c : commandes browse sans console).
const createNoWindow = 0x08000000

func preparerSansFenetre(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: createNoWindow}
}

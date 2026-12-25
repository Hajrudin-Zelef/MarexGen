//go:build windows

package partage

import (
	"os/exec"
	"syscall"
)

// createNoWindow : CREATE_NO_WINDOW (lot 14n-bis : opentunnel sans console).
const createNoWindow = 0x08000000

func preparerSansFenetre(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: createNoWindow}
}

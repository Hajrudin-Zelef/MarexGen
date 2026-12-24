//go:build !windows

package navigateur

import "os/exec"

func preparerSansFenetre(cmd *exec.Cmd) {}

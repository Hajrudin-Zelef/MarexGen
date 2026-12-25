//go:build !windows

package dictee

import "os/exec"

// Hors Windows : rien à préparer.
func preparerSansFenetre(cmd *exec.Cmd) {}

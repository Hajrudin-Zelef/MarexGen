//go:build !windows

package partage

import "os/exec"

// Hors Windows : rien à préparer.
func preparerSansFenetre(cmd *exec.Cmd) {}

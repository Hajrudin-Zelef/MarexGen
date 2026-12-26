//go:build !windows

package gardien

import "os/exec"

// Hors Windows : rien à préparer (les réparations y sont refusées
// proprement avant d'arriver ici).
func preparerCommandeGardien(cmd *exec.Cmd) {}

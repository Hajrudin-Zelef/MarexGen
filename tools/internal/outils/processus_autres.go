//go:build !windows

package outils

import "os/exec"

func sansConsole(*exec.Cmd) {}

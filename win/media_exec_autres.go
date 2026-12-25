//go:build !windows

package main

import "os/exec"

func sansConsole(cmd *exec.Cmd) {}

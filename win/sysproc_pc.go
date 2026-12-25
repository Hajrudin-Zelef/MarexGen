//go:build !windows

package main

import "syscall"

func sysProcHide() *syscall.SysProcAttr { return nil }

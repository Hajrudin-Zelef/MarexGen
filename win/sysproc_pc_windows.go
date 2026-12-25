//go:build windows

package main

import "syscall"

func sysProcHide() *syscall.SysProcAttr {
	return &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
}

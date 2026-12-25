package bridge

import (
	"os/exec"
	"strconv"
	"syscall"
)

// createNoWindow : CREATE_NO_WINDOW. L'exe est une app sans console ; sans ce
// drapeau, Windows ouvre une fenêtre noire pour python.exe et la garde tant
// que le pont vit. Les programmes lancés par le pont héritent de cette console
// invisible.
const createNoWindow = 0x08000000

// preparerArbre : pas de fenêtre de console. Rien pour l'arbre — taskkill /T
// le retrouve par les PID parents.
func preparerArbre(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: createNoWindow}
}

// tuerArbre tue le processus du pont ET tout son arbre (pilote Playwright,
// Chromium lancés par l'agent) : taskkill /T /F, Kill() en repli si
// taskkill échoue (processus déjà mort, taskkill absent…).
func tuerArbre(cmd *exec.Cmd) {
	if cmd == nil || cmd.Process == nil {
		return
	}
	tk := exec.Command("taskkill", "/T", "/F", "/PID", strconv.Itoa(cmd.Process.Pid))
	tk.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: createNoWindow}
	if err := tk.Run(); err != nil {
		_ = cmd.Process.Kill()
	}
}

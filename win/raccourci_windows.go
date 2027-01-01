//go:build windows

package main

import (
	"fmt"
	"runtime"
	"sync"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"

	"marexgen/win/socle"
)

// Raccourci global Windows : RegisterHotKey sans fenêtre (hWnd = NULL) —
// WM_HOTKEY arrive alors dans la file de messages DU THREAD qui a
// enregistré. D'où un thread système dédié (runtime.LockOSThread) qui
// enregistre, boucle sur GetMessage et désenregistre lui-même à la fin
// (UnregisterHotKey doit venir du même thread). Retirer poste WM_QUIT à ce
// thread et attend sa fin.

var (
	procRegisterHotKey     = user32.NewProc("RegisterHotKey")
	procUnregisterHotKey   = user32.NewProc("UnregisterHotKey")
	procGetMessageW        = user32.NewProc("GetMessageW")
	procPeekMessageW       = user32.NewProc("PeekMessageW")
	procPostThreadMessageW = user32.NewProc("PostThreadMessageW")
)

const (
	idRaccourci       = 0x4D47 // « MG » panneau compact
	idRaccourciParler = 0x4D48 // « MH » parler à SAM
	wmHotkey          = 0x0312
	wmQuit            = 0x0012
	wmUser            = 0x0400
	pmNoRemove        = 0x0000
	modNoRepeat       = 0x4000
)

type msgWin struct {
	hwnd     uintptr
	message  uint32
	wParam   uintptr
	lParam   uintptr
	time     uint32
	ptX, ptY int32
	lPrivate uint32
}

type raccourciWindows struct {
	id   int32
	mu   sync.Mutex
	tid  uint32
	fini chan struct{}
}

func nouveauRaccourciGlobal(id int32) RaccourciGlobal { return &raccourciWindows{id: id} }

func (r *raccourciWindows) Enregistrer(modificateurs, touche uint32, rappel func()) error {
	r.Retirer()
	resultat := make(chan error, 1)
	fini := make(chan struct{})
	go func() {
		defer socle.Rattraper("raccourci clavier")
		runtime.LockOSThread() // jamais déverrouillé : le thread meurt avec la goroutine
		defer close(fini)
		var m msgWin
		// Crée la file de messages du thread avant que Retirer puisse y poster.
		procPeekMessageW.Call(uintptr(unsafe.Pointer(&m)), 0, wmUser, wmUser, pmNoRemove)
		ok, _, err := procRegisterHotKey.Call(0, uintptr(r.id), uintptr(modificateurs|modNoRepeat), uintptr(touche))
		if ok == 0 {
			resultat <- fmt.Errorf("raccourci déjà utilisé par une autre application (%v)", err)
			return
		}
		r.mu.Lock()
		r.tid, r.fini = windows.GetCurrentThreadId(), fini
		r.mu.Unlock()
		resultat <- nil
		for {
			ret, _, _ := procGetMessageW.Call(uintptr(unsafe.Pointer(&m)), 0, 0, 0)
			if int32(ret) <= 0 { // 0 = WM_QUIT, -1 = erreur
				break
			}
			if m.message == wmHotkey && m.wParam == uintptr(r.id) && rappel != nil {
				go socle.Proteger("raccourci clavier", rappel) // jamais de travail dans la boucle de messages
			}
		}
		procUnregisterHotKey.Call(0, uintptr(r.id))
	}()
	return <-resultat
}

func (r *raccourciWindows) Retirer() {
	r.mu.Lock()
	tid, fini := r.tid, r.fini
	r.tid, r.fini = 0, nil
	r.mu.Unlock()
	if tid == 0 {
		return
	}
	procPostThreadMessageW.Call(uintptr(tid), wmQuit, 0, 0)
	select {
	case <-fini:
	case <-time.After(2 * time.Second):
	}
}

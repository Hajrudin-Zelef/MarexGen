//go:build !windows

package bridge

import (
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"testing"
	"time"
)

// Lot robustesse : Arreter() tue tout l'arbre de processus, pas seulement
// le pont — le sous-processus « sleep 60 » (pilote Playwright/Chromium
// dans la vraie vie) ne doit pas rester orphelin.
func TestArreterTueToutLArbre(t *testing.T) {
	grace := delaiGrace
	delaiGrace = 20 * time.Millisecond
	defer func() { delaiGrace = grace }()

	tmp := t.TempDir()
	pidFichier := filepath.Join(tmp, "enfant.pid")
	// Pont factice : lance un enfant, note son PID, puis attend (ignore
	// l'EOF sur stdin, comme un pont occupé : seul le kill l'arrête).
	p := nouveauPont([]string{"sh", "-c",
		`sleep 60 & echo $! > "$1"; wait`, "sh", pidFichier}, tmp, os.Stderr)
	if err := p.Demarrer(); err != nil {
		t.Fatalf("Demarrer : %v", err)
	}

	var pidEnfant int
	limite := time.After(2 * time.Second)
	for pidEnfant == 0 {
		if brut, err := os.ReadFile(pidFichier); err == nil {
			pidEnfant, _ = strconv.Atoi(strings.TrimSpace(string(brut)))
		}
		if pidEnfant == 0 {
			select {
			case <-limite:
				t.Fatal("le sous-processus n'a pas démarré en 2 s")
			default:
				time.Sleep(5 * time.Millisecond)
			}
		}
	}
	if err := syscall.Kill(pidEnfant, 0); err != nil {
		t.Fatalf("sous-processus %d déjà mort avant Arreter : %v", pidEnfant, err)
	}

	p.Arreter()

	limite = time.After(2 * time.Second)
	for {
		if err := syscall.Kill(pidEnfant, 0); err != nil {
			break // mort : ESRCH (ou zombie déjà récolté)
		}
		select {
		case <-limite:
			t.Fatalf("sous-processus %d toujours vivant après Arreter : orphelin", pidEnfant)
		default:
			time.Sleep(10 * time.Millisecond)
		}
	}
}

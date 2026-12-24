package navigateur

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"os/exec"
	"strings"
	"time"
)

// executeurCLI : lance `browse` sans fenêtre console, avec le contexte
// (délai maximum / annulation immédiate par Arrêter).
type executeurCLI struct {
	chemin string
}

func (e *executeurCLI) Executer(ctx context.Context, args ...string) (string, error) {
	cmd := exec.CommandContext(ctx, e.chemin, args...)
	preparerSansFenetre(cmd)
	// Un sous-processus qui garde la sortie ouverte (relais browse) ne doit pas
	// bloquer l'app après la fin ou l'annulation de la commande.
	cmd.WaitDelay = 500 * time.Millisecond
	var sortie, erreur bytes.Buffer
	cmd.Stdout = &sortie
	cmd.Stderr = &erreur
	if err := cmd.Run(); err != nil && !errors.Is(err, exec.ErrWaitDelay) {
		if ctx.Err() != nil {
			return "", ctx.Err() // Windows rend « exit status 1 » pour un délai dépassé
		}
		msg := strings.TrimSpace(erreur.String())
		if msg != "" {
			return "", fmt.Errorf("%w : %s", err, msg)
		}
		return "", err
	}
	return sortie.String(), nil
}

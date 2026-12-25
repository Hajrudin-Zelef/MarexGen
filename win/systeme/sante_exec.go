package systeme

// Lot 16A : exécution des lectures « Mon PC ». Commandes fixes
// seulement (scripts embarqués, arguments constants) : aucune valeur
// extérieure n'est collée dans une commande. Un seul processus à la
// fois (file d'attente par mutex), fenêtre cachée, priorité basse,
// délai maximal par section via le contexte, sortie bornée. Lecture
// seule : rien ici n'installe, ne met à jour, ne supprime, ne répare,
// et rien ne demande de droits d'administrateur.

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"log"
	"os/exec"
	"strings"
	"sync"
	"time"
)

// fileCommandesSante : un seul script à la fois, toutes sections
// confondues (PowerShell, winget, powercfg partagent la file).
var fileCommandesSante sync.Mutex

const (
	sortieMaxSante = 8 << 20 // 8 Mio : très au-dessus des sorties réelles
	erreurMaxSante = 64 << 10
)

type tamponBorne struct {
	buf bytes.Buffer
	max int
}

func (t *tamponBorne) Write(p []byte) (int, error) {
	if reste := t.max - t.buf.Len(); reste > 0 {
		if len(p) > reste {
			t.buf.Write(p[:reste])
		} else {
			t.buf.Write(p)
		}
	}
	return len(p), nil // toujours tout accepter : le processus ne bloque pas
}

// executerFixe : lance une commande fixe et rend sa sortie. Le
// contexte borne la durée et arrête le processus (délai de section,
// fermeture de l'app). Le message d'erreur rendu est en français et
// sans chemin ; le détail technique va au journal local seulement.
func executerFixe(ctx context.Context, nom string, args ...string) ([]byte, error) {
	fileCommandesSante.Lock()
	defer fileCommandesSante.Unlock()
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	chemin, err := exec.LookPath(nom)
	if err != nil {
		return nil, fmt.Errorf("%s introuvable sur ce PC", nom)
	}
	cmd := exec.CommandContext(ctx, chemin, args...)
	cmd.WaitDelay = 5 * time.Second // un enfant qui garderait la sortie ne bloque pas la fermeture
	preparerCommandeSante(cmd)      // fenêtre cachée + priorité basse (Windows)
	sortie := &tamponBorne{max: sortieMaxSante}
	erreurs := &tamponBorne{max: erreurMaxSante}
	cmd.Stdout = sortie
	cmd.Stderr = erreurs
	err = cmd.Run()
	if err != nil {
		if ctx.Err() != nil {
			return nil, ctx.Err()
		}
		detail := strings.TrimSpace(erreurs.buf.String())
		if len(detail) > 500 {
			detail = detail[:500]
		}
		log.Printf("santé du PC : %s : %v : %s", nom, err, detail)
		var sortieErr *exec.ExitError
		if errors.As(err, &sortieErr) {
			return sortie.buf.Bytes(), fmt.Errorf("%s a répondu avec le code %d", nom, sortieErr.ExitCode())
		}
		return sortie.buf.Bytes(), fmt.Errorf("%s n'a pas pu être lancé", nom)
	}
	return sortie.buf.Bytes(), nil
}

// executerPowerShell : script fixe embarqué, sans profil, non
// interactif, sans fenêtre.
func executerPowerShell(ctx context.Context, script string) ([]byte, error) {
	return executerFixe(ctx, "powershell.exe",
		"-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
		"-Command", script)
}

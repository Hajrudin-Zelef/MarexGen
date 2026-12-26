package gardien

// Exécuteur par défaut des réparations. Tout programme est lancé par
// son chemin complet dans le dossier système rendu par Windows
// (jamais par le PATH), avec des arguments constants ou le script
// constant encodé. Sortie bornée, délai du contexte, pas de console.
// Les tests injectent toujours un faux exécuteur.

import (
	"bytes"
	"context"
	"errors"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

const sortieMaxGardien = 64 << 10

type tamponBorneGardien struct {
	buf bytes.Buffer
	max int
}

func (t *tamponBorneGardien) Write(p []byte) (int, error) {
	if reste := t.max - t.buf.Len(); reste > 0 {
		if len(p) > reste {
			t.buf.Write(p[:reste])
		} else {
			t.buf.Write(p)
		}
	}
	return len(p), nil
}

// cheminPowerShell : chemin complet de PowerShell dans le dossier
// système (section 6 : jamais par le PATH).
func cheminPowerShell() (string, error) {
	systeme, err := dossierSysteme()
	if err != nil {
		return "", err
	}
	return filepath.Join(systeme, "WindowsPowerShell", "v1.0", "powershell.exe"), nil
}

func executeurDefaut(pcPy func(args ...string) (map[string]any, error)) Executeur {
	return func(ctx context.Context, cmd Commande) (ResultatExec, error) {
		switch cmd.Genre {
		case "pcpy":
			if pcPy == nil {
				return ResultatExec{}, errIndisponible
			}
			rep, err := pcPy(cmd.Args...)
			if err != nil {
				return ResultatExec{Code: codeEchec}, nil
			}
			// pc.py relit lui-même l'état (radio, son) : sans
			// « verifie » vrai, ce n'est pas un succès.
			if v, _ := rep["verifie"].(bool); !v {
				return ResultatExec{Code: codeEchec}, nil
			}
			// « wifi off » programme un retour automatique après 5 min :
			// pour un retour en arrière, l'utilisateur veut que la radio
			// reste coupée. On retire ce seul plan, par son identifiant.
			if strings.Join(cmd.Args, " ") == "wifi off" {
				plan, _ := rep["plan"].(map[string]any)
				id, _ := plan["id"].(string)
				if id == "" {
					return ResultatExec{Code: codeEchec}, nil
				}
				if _, err := pcPy("annuler", id); err != nil {
					return ResultatExec{Code: codeEchec}, nil
				}
			}
			return ResultatExec{Code: codeOK}, nil
		case "admin":
			programme, err := cheminPowerShell()
			if err != nil {
				return ResultatExec{}, err
			}
			arguments, nettoyer, err := preparerAdmin(cmd.Script)
			if err != nil {
				return ResultatExec{}, err
			}
			defer nettoyer()
			return lancerAdmin(programme, arguments, cmd.Delai)
		case "direct", "selon":
			programme, err := cheminPowerShell()
			if err != nil {
				return ResultatExec{}, err
			}
			return lancerFixe(ctx, programme, cmd.ArgumentsEncoded())
		case "fixe":
			systeme, err := dossierSysteme()
			if err != nil {
				return ResultatExec{}, err
			}
			return lancerFixe(ctx, filepath.Join(systeme, cmd.Programme), cmd.Args)
		}
		return ResultatExec{}, errIndisponible
	}
}

// lancerFixe : programme système + arguments constants, sans droits.
func lancerFixe(ctx context.Context, programme string, args []string) (ResultatExec, error) {
	c := exec.CommandContext(ctx, programme, args...)
	c.WaitDelay = 5 * time.Second // un enfant ne bloque pas la fermeture
	preparerCommandeGardien(c)
	sortie := &tamponBorneGardien{max: sortieMaxGardien}
	c.Stdout = sortie
	c.Stderr = sortie
	err := c.Run()
	if ctx.Err() != nil {
		return ResultatExec{DelaiDepasse: true, Sortie: sortie.buf.String()}, nil
	}
	if err != nil {
		var sortieErr *exec.ExitError
		if errors.As(err, &sortieErr) {
			return ResultatExec{Code: sortieErr.ExitCode(), Sortie: sortie.buf.String()}, nil
		}
		return ResultatExec{}, errIndisponible
	}
	return ResultatExec{Code: codeOK, Sortie: sortie.buf.String()}, nil
}

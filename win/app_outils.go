package main

import (
	"bytes"
	"context"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"

	"marexgen/win/outils"
)

// Lot 19-2 : Paramètres > Outils. La liste vient de src/outils.py
// (façon actuelle de chaque outil d'abord : registre VLC/MPC compris),
// repli sur win/outils si Python ne répond pas. « Ouvrir
// MarexGen-Tools » : nom fermé, résolution côté Go (à côté de l'exe,
// puis dossier d'installation) — le front ne fournit aucun chemin, et
// MarexGen ne télécharge rien. SAM ne peut ni lancer MarexGen-Tools ni
// écrire l'état partagé (motifs protégés côté pont).

// ResultatOutils : les 9 outils (Prêt ou Manque) pour la page Outils.
type ResultatOutils struct {
	Outils []outils.EtatOutil `json:"outils"`
	Erreur string             `json:"erreur,omitempty"`
}

// OutilsEtat : état des 9 outils externes.
func (a *App) OutilsEtat() ResultatOutils {
	if a.etatOutilsFn != nil {
		return ResultatOutils{Outils: a.etatOutilsFn()}
	}
	if liste, ok := a.etatOutilsPython(); ok {
		return ResultatOutils{Outils: liste}
	}
	return ResultatOutils{Outils: outils.Etat()}
}

// etatOutilsPython : src/outils.py etat (lecture seule, une ligne JSON),
// même interpréteur et même dossier que media.py.
func (a *App) etatOutilsPython() ([]outils.EtatOutil, bool) {
	python := a.pythonMedia
	if python == "" {
		python = "python"
	}
	script := filepath.Join("src", "outils.py")
	if a.scriptMedia != "" {
		script = filepath.Join(filepath.Dir(a.scriptMedia), "outils.py")
	}
	ctx, annuler := context.WithTimeout(context.Background(), 20*time.Second)
	defer annuler()
	cmd := exec.CommandContext(ctx, python, script, "etat")
	cmd.Env = append(append(os.Environ(), "PYTHONIOENCODING=utf-8"), a.envMedia...)
	cmd.Dir = a.dirMedia
	sansConsole(cmd)
	var sortie bytes.Buffer
	cmd.Stdout = &sortie
	if cmd.Run() != nil {
		return nil, false
	}
	ligne := strings.TrimSpace(sortie.String())
	if i := strings.LastIndexByte(ligne, '\n'); i >= 0 {
		ligne = ligne[i+1:]
	}
	var rep ResultatOutils
	if json.Unmarshal([]byte(ligne), &rep) != nil || len(rep.Outils) == 0 {
		return nil, false
	}
	return rep.Outils, true
}

// dossiersTools : où chercher MarexGen-Tools.exe — à côté de l'exe de
// MarexGen, puis dans le dossier d'installation.
func (a *App) dossiersTools() []string {
	if a.dossiersToolsFn != nil {
		return a.dossiersToolsFn()
	}
	var dossiers []string
	if exe, err := os.Executable(); err == nil {
		dossiers = append(dossiers, filepath.Dir(exe))
	}
	if local := strings.TrimSpace(os.Getenv("LOCALAPPDATA")); local != "" {
		dossiers = append(dossiers,
			filepath.Join(local, "Programs", "MarexGen"))
	}
	return dossiers
}

// OuvrirMarexGenTools : lance MarexGen-Tools.exe s'il est là, sinon le
// dit simplement. Aucun téléchargement, aucun chemin venu du front.
func (a *App) OuvrirMarexGenTools() Resultat {
	var candidats []string
	for _, dossier := range a.dossiersTools() {
		candidats = append(candidats, filepath.Join(dossier, "MarexGen-Tools.exe"))
	}
	if a.dossiersToolsFn == nil {
		if note := outils.CheminTools(); note != "" {
			candidats = append(candidats, note)
		}
	}
	for _, chemin := range candidats {
		info, err := os.Stat(chemin)
		if err != nil || info.IsDir() {
			continue
		}
		lancer := a.lancerToolsFn
		if lancer == nil {
			lancer = func(c string) error {
				cmd := exec.Command(c)
				cmd.Dir = filepath.Dir(c)
				sansConsole(cmd)
				return cmd.Start()
			}
		}
		if err := lancer(chemin); err != nil {
			return Resultat{Erreur: "MarexGen-Tools n'a pas pu s'ouvrir."}
		}
		return Resultat{Valeur: chemin}
	}
	return Resultat{Erreur: "Demande le fichier MarexGen-Tools à la " +
		"personne qui t'a donné MarexGen."}
}

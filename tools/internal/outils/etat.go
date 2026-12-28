package outils

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
)

// Origines possibles dans l'état partagé.
const (
	OrigineTools = "tools" // installé par MarexGen-Tools : supprimable par lui
	OrigineCopie = "copie" // copie choisie par la personne : jamais déplacée ni supprimée
)

// EntreeEtat : un outil dans %LOCALAPPDATA%\MarexGen\outils.json (section 5).
type EntreeEtat struct {
	Chemin  string `json:"chemin"` // chemin absolu du programme
	Version string `json:"version"`
	Origine string `json:"origine"` // "tools" ou "copie"
	Date    string `json:"date"`    // RFC 3339
	// ARelier : Browse copié, navigateur pas encore relié.
	ARelier bool `json:"aRelier,omitempty"`
}

// Etat : le fichier partagé avec MarexGen.
type Etat struct {
	Outils map[string]EntreeEtat `json:"outils"`
	// Tools : où est MarexGen-Tools.exe, pour le bouton de MarexGen.
	Tools string `json:"tools,omitempty"`
}

// LireEtat lit l'état. Fichier absent : état vide, pas d'erreur.
// Fichier abîmé : erreur (l'appelant décide ; on n'écrase jamais en silence).
func LireEtat(chemin string) (Etat, error) {
	etat := Etat{Outils: map[string]EntreeEtat{}}
	brut, err := os.ReadFile(chemin)
	if os.IsNotExist(err) {
		return etat, nil
	}
	if err != nil {
		return etat, err
	}
	if err := json.Unmarshal(brut, &etat); err != nil {
		return Etat{Outils: map[string]EntreeEtat{}}, fmt.Errorf("état illisible : %w", err)
	}
	if etat.Outils == nil {
		etat.Outils = map[string]EntreeEtat{}
	}
	return etat, nil
}

// EcrireEtat écrit l'état de façon atomique : fichier provisoire dans le
// même dossier, puis renommage. Un arrêt au milieu laisse l'ancien état.
func EcrireEtat(chemin string, etat Etat) error {
	if etat.Outils == nil {
		etat.Outils = map[string]EntreeEtat{}
	}
	brut, err := json.MarshalIndent(etat, "", "  ")
	if err != nil {
		return err
	}
	brut = append(brut, '\n')
	dossier := filepath.Dir(chemin)
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		return err
	}
	tmp, err := os.CreateTemp(dossier, ".outils-*.json.tmp")
	if err != nil {
		return err
	}
	nomTmp := tmp.Name()
	defer os.Remove(nomTmp) // sans effet si le renommage a réussi
	if _, err := tmp.Write(brut); err != nil {
		tmp.Close()
		return err
	}
	if err := tmp.Sync(); err != nil {
		tmp.Close()
		return err
	}
	if err := tmp.Close(); err != nil {
		return err
	}
	return os.Rename(nomTmp, chemin)
}

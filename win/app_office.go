package main

import (
	"bytes"
	"context"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"time"
)

// Lot 18-3 A : fichiers Word, Excel, PowerPoint, PDF et textes modifiés
// par SAM (src/fichiers_office.py). Go ne fait que deux choses :
// - OfficeVerifier : Réglages > Documents, « Microsoft Office : trouvé
//   (Word, Excel, PowerPoint) » ou « absent ». Office n'est cherché qu'à
//   ce moment-là, jamais au démarrage.
// - OfficeAccord : l'utilisateur a cliqué « Modifier » sur la carte
//   « Modifier ce fichier ? » du chat ; la preuve est écrite pour
//   fichiers_office.py, qui la consomme une fois. Sans elle — Godmode
//   compris — aucune modification.

var (
	rePropositionOffice = regexp.MustCompile(`^[0-9a-f]{16}$`)
	reHashOffice        = regexp.MustCompile(`^[0-9a-f]{64}$`)
)

// OfficeVerifier relaie « fichiers_office.py office » (une ligne JSON).
func (a *App) OfficeVerifier() map[string]any {
	if a.executerOfficeFn != nil {
		rep, _ := a.executerOfficeFn()
		return rep
	}
	python := a.pythonMedia
	if python == "" {
		python = "python"
	}
	script := filepath.Join("src", "fichiers_office.py")
	if a.scriptMedia != "" {
		script = filepath.Join(filepath.Dir(a.scriptMedia),
			"fichiers_office.py")
	}
	ctx, annuler := context.WithTimeout(context.Background(),
		15*time.Second)
	defer annuler()
	cmd := exec.CommandContext(ctx, python, script, "office")
	env := append(os.Environ(), "PYTHONIOENCODING=utf-8")
	if a.dossierApp != "" {
		env = append(env, "MAREXGEN_APP="+a.dossierApp)
	}
	cmd.Env = env
	cmd.Dir = a.dirMedia
	sansConsole(cmd)
	var sortie bytes.Buffer
	cmd.Stdout = &sortie
	_ = cmd.Run()
	var rep map[string]any
	ligne := strings.TrimSpace(sortie.String())
	if i := strings.LastIndexByte(ligne, '\n'); i >= 0 {
		ligne = ligne[i+1:]
	}
	if ligne != "" {
		_ = json.Unmarshal([]byte(ligne), &rep)
	}
	if rep == nil {
		return map[string]any{"erreur": "vérification impossible"}
	}
	return rep
}

// OfficeProposition rend la carte gardée par fichiers_office.py : l'écran
// montre ce qui sera vraiment fait, jamais un texte recopié par SAM.
func (a *App) OfficeProposition(proposition string) map[string]any {
	absente := map[string]any{"erreur": "Proposition trop ancienne : redemande à SAM."}
	if a.dossierApp == "" || !rePropositionOffice.MatchString(proposition) {
		return absente
	}
	brut, err := os.ReadFile(filepath.Join(a.dossierApp, "documents",
		"propositions-fichiers", proposition+".json"))
	if err != nil {
		return absente
	}
	var garde struct {
		Carte map[string]any `json:"carte"`
	}
	if json.Unmarshal(brut, &garde) != nil || garde.Carte == nil {
		return absente
	}
	return garde.Carte
}

// OfficeAccord écrit la preuve du clic « Modifier » (proposition + hash
// de la carte). Le frontend ne fournit aucun chemin.
func (a *App) OfficeAccord(proposition string, hash string) map[string]any {
	if !rePropositionOffice.MatchString(proposition) ||
		!reHashOffice.MatchString(hash) {
		return map[string]any{"erreur": "proposition illisible"}
	}
	if a.dossierApp == "" {
		return map[string]any{"erreur": "dossier de données inconnu"}
	}
	dossier := filepath.Join(a.dossierApp, "documents")
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		return map[string]any{"erreur": "accord impossible à noter"}
	}
	brut, _ := json.Marshal(map[string]any{"hash": hash})
	chemin := filepath.Join(dossier,
		"accord-modification-"+proposition+".json")
	if err := os.WriteFile(chemin, brut, 0o600); err != nil {
		return map[string]any{"erreur": "accord impossible à noter"}
	}
	return map[string]any{"ok": true}
}

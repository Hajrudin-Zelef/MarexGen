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

	"marexgen/win/fichiers"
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
	// Mode Visible terminé : la carte retire Arrêter et Modifier.
	if _, err := os.Stat(filepath.Join(a.dossierApp, "documents",
		"visible-fin-"+proposition+".json")); err == nil {
		garde.Carte["fini"] = true
	}
	return garde.Carte
}

// OfficeAccord écrit la preuve du clic « Modifier » (proposition + hash
// de la carte). Le frontend ne fournit aucun chemin.
func (a *App) OfficeAccord(proposition string, hash string) map[string]any {
	if refus := a.refusLicence("travail"); refus != "" { // modifier : finie non
		return map[string]any{"erreur": refus}
	}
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
	_ = os.Remove(filepath.Join(dossier,
		"arret-visible-"+proposition+".flag"))
	chemin := filepath.Join(dossier,
		"accord-modification-"+proposition+".json")
	if err := os.WriteFile(chemin, brut, 0o600); err != nil {
		return map[string]any{"erreur": "accord impossible à noter"}
	}
	return map[string]any{"ok": true}
}

// ── Lot 18-3 B : mode Visible et Filee ──────────────────────────────────────
// Go ne fait que relayer les clics de l'utilisateur : Arrêter (drapeau lu
// par le script Visible entre deux changements), Enregistrer / Annuler de
// la carte de fin (clé de l'appli, le backend refuse SAM seul), Ouvrir un
// fichier fermé (« Montre-moi »), et l'état Filee des Réglages. Aucun
// chemin libre pour modifier : seulement le numéro de proposition.

// executerOfficeCommande relaie fichiers_office.py <commande> (JSON stdin).
func (a *App) executerOfficeCommande(commande string, stdin []byte,
	delai time.Duration) map[string]any {
	if a.executerOfficeCommandeFn != nil {
		rep, _ := a.executerOfficeCommandeFn(commande, stdin)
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
	ctx, annuler := context.WithTimeout(context.Background(), delai)
	defer annuler()
	cmd := exec.CommandContext(ctx, python, script, commande)
	env := append(os.Environ(), "PYTHONIOENCODING=utf-8")
	if a.dossierApp != "" {
		env = append(env, "MAREXGEN_APP="+a.dossierApp)
	}
	if cle := a.clePourDocuments(); cle != "" {
		env = append(env, "MAREXGEN_CLE_APPLI="+cle)
	}
	cmd.Env = env
	cmd.Dir = a.dirMedia
	if stdin != nil {
		cmd.Stdin = bytes.NewReader(stdin)
	}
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

// FileeVerifier relaie « fichiers_office.py filee » (Réglages > Documents).
func (a *App) FileeVerifier() map[string]any {
	return a.executerOfficeCommande("filee", nil, 15*time.Second)
}

// FileeChoisirDossier ouvre le sélecteur de dossier Windows ; le frontend
// enregistre ensuite le chemin dans les paramètres (filee_dossier).
func (a *App) FileeChoisirDossier() Resultat {
	if a.dialogueDossier == nil {
		return Resultat{Erreur: "sélecteur de dossier indisponible"}
	}
	chemin, err := a.dialogueDossier()
	if err != nil {
		return Resultat{Erreur: err.Error()}
	}
	return Resultat{Valeur: chemin}
}

// OfficeArreterVisible note l'arrêt demandé : le script Visible le lit
// entre deux changements et dit combien sont faits. Rien n'est fermé.
func (a *App) OfficeArreterVisible(proposition string) map[string]any {
	if a.dossierApp == "" || !rePropositionOffice.MatchString(proposition) {
		return map[string]any{"erreur": "proposition illisible"}
	}
	dossier := filepath.Join(a.dossierApp, "documents")
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		return map[string]any{"erreur": "arrêt impossible à noter"}
	}
	chemin := filepath.Join(dossier, "arret-visible-"+proposition+".flag")
	if err := os.WriteFile(chemin, []byte("1"), 0o600); err != nil {
		return map[string]any{"erreur": "arrêt impossible à noter"}
	}
	return map[string]any{"ok": true}
}

// OfficeVisibleAction : Enregistrer ou Annuler de la carte de fin, sur le
// seul clic de l'utilisateur. Le backend exige la clé de l'appli.
func (a *App) OfficeVisibleAction(action string,
	proposition string) map[string]any {
	if refus := a.refusLicence("travail"); refus != "" {
		return map[string]any{"erreur": refus}
	}
	if action != "enregistrer" && action != "annuler" {
		return map[string]any{"erreur": "action inconnue"}
	}
	if !rePropositionOffice.MatchString(proposition) {
		return map[string]any{"erreur": "proposition illisible"}
	}
	stdin, _ := json.Marshal(map[string]any{"proposition": proposition})
	return a.executerOfficeCommande(action+"-visible", stdin,
		120*time.Second)
}

// OfficeOuvrir : bouton Ouvrir de la carte « Montre-moi » (fichier fermé).
// Extensions Office seulement, fichier existant, sur clic utilisateur.
func (a *App) OfficeOuvrir(chemin string) map[string]any {
	if refus := a.refusLicence("lecture"); refus != "" { // ouvrir : finie oui
		return map[string]any{"erreur": refus}
	}
	ext := strings.ToLower(filepath.Ext(chemin))
	switch ext {
	case ".docx", ".docm", ".xlsx", ".xlsm", ".pptx", ".pptm",
		".doc", ".xls", ".ppt":
	default:
		return map[string]any{"erreur": "je n'ouvre que les fichiers " +
			"Word, Excel et PowerPoint"}
	}
	info, err := os.Stat(chemin)
	if err != nil || info.IsDir() {
		return map[string]any{"erreur": "fichier introuvable"}
	}
	fn := a.ouvrirAvecFichier
	if fn == nil {
		fn = fichiers.OuvrirAvecPlateforme
	}
	if err := fn(chemin); err != nil {
		return map[string]any{"erreur": err.Error()}
	}
	return map[string]any{"ok": true}
}

package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

// Lot 18-1 (patch A) : documents professionnels. Go ne fait que relayer
// vers src/documents.py (moteur unique : modèles, calculs, Word, PDF) et
// enregistrer les fichiers produits pour l'aperçu. Le frontend ne fournit
// jamais de chemin : logo et thème passent par le sélecteur Windows.

var dossiersDocuments = []string{
	"modeles", "logos", "brouillons",
	"devis", "interventions", "rapports", "reunions", "visites",
}

// assurerDossiersDocuments crée data/documents/… au démarrage s'ils
// manquent. Les dossiers et fichiers existants ne sont jamais déplacés,
// renommés ni supprimés.
func (a *App) assurerDossiersDocuments() {
	if a.dossierApp == "" {
		return
	}
	base := filepath.Join(a.dossierApp, "documents")
	annee := strconv.Itoa(time.Now().Year())
	for _, sous := range dossiersDocuments {
		_ = os.MkdirAll(filepath.Join(base, sous), 0o755)
	}
	for _, sous := range []string{"devis", "interventions", "rapports", "reunions", "visites"} {
		_ = os.MkdirAll(filepath.Join(base, sous, annee), 0o755)
	}
}

// executerDocuments lance src/documents.py (UTF-8, une ligne JSON sur
// stdout, sans console Windows). Délai large : la génération PDF passe par
// Chromium (30 s au plus côté pdf.py).
func (a *App) executerDocuments(stdin []byte, args ...string) (map[string]any, error) {
	if a.executerDocumentsFn != nil {
		return a.executerDocumentsFn(stdin, args...)
	}
	python := a.pythonMedia
	if python == "" {
		python = "python"
	}
	script := filepath.Join("src", "documents.py")
	if a.scriptMedia != "" {
		script = filepath.Join(filepath.Dir(a.scriptMedia), "documents.py")
	}
	ctx, annuler := context.WithTimeout(context.Background(), 45*time.Second)
	defer annuler()
	cmd := exec.CommandContext(ctx, python, append([]string{script}, args...)...)
	env := append(os.Environ(), "PYTHONIOENCODING=utf-8")
	if a.dossierApp != "" {
		env = append(env, "MAREXGEN_APP="+a.dossierApp)
	} else {
		env = append(env, a.envMedia...)
	}
	cmd.Env = env
	cmd.Dir = a.dirMedia
	if stdin != nil {
		cmd.Stdin = bytes.NewReader(stdin)
	}
	sansConsole(cmd)
	var sortie, errSortie bytes.Buffer
	cmd.Stdout = &sortie
	cmd.Stderr = &errSortie
	err := cmd.Run()
	var rep map[string]any
	ligne := strings.TrimSpace(sortie.String())
	if i := strings.LastIndexByte(ligne, '\n'); i >= 0 {
		ligne = ligne[i+1:]
	}
	if ligne != "" {
		_ = json.Unmarshal([]byte(ligne), &rep)
	}
	if rep == nil {
		if err != nil {
			return map[string]any{"erreur": "documents.py indisponible"}, err
		}
		return map[string]any{"erreur": "réponse illisible de documents.py"},
			errors.New("réponse illisible")
	}
	return rep, nil
}

// DocumentsLire : réglages société/service/responsable, prochain numéro de
// devis, types et avertissements (modèle abîmé…) pour Paramètres.
func (a *App) DocumentsLire() map[string]any {
	a.assurerDossiersDocuments()
	rep, _ := a.executerDocuments(nil, "reglages-lire")
	return rep
}

// DocumentsEnregistrer : société/service/responsable + préfixe et prochain
// numéro de devis (validés par documents.py, numéro déjà pris refusé).
func (a *App) DocumentsEnregistrer(donnees map[string]any) map[string]any {
	brut, err := json.Marshal(donnees)
	if err != nil {
		return map[string]any{"erreur": "réglages illisibles"}
	}
	rep, _ := a.executerDocuments(brut, "reglages-ecrire")
	return rep
}

// DocumentsVierge : « Imprimer vierge » — génère le modèle vierge Word+PDF
// et rend le PDF enregistré pour l'aperçu (impression depuis l'aperçu).
func (a *App) DocumentsVierge(typeDoc string) map[string]any {
	a.assurerDossiersDocuments()
	rep, _ := a.executerDocuments(nil, "vierge", typeDoc)
	a.enregistrerDocument(rep)
	return rep
}

// enregistrerDocument marque Word et PDF comme vus (aperçu, ouvrir avec,
// afficher dans le dossier) et ajoute l'identifiant du PDF à la réponse.
func (a *App) enregistrerDocument(rep map[string]any) {
	reg := a.registreFichiers()
	for _, cle := range []string{"chemin_word", "chemin_pdf"} {
		if chemin, ok := rep[cle].(string); ok && chemin != "" {
			_, _ = reg.MarquerVu(chemin)
		}
	}
	if chemin, ok := rep["chemin_pdf"].(string); ok && chemin != "" {
		if id, err := reg.MarquerVu(chemin); err == nil {
			var taille int64
			if st, err := os.Stat(chemin); err == nil {
				taille = st.Size()
			}
			rep["fichier"] = map[string]any{
				"id": id, "nom": filepath.Base(chemin),
				"chemin": chemin, "taille": taille,
			}
		}
	}
}

// DocumentsChoisirLogo : sélecteur Windows puis validation par
// documents.py (signature PNG/JPEG, 2 Mo, 4000 px ; pas de SVG ni d'URL).
func (a *App) DocumentsChoisirLogo() map[string]any {
	if a.dialogueDocument == nil {
		return map[string]any{"erreur": "sélecteur de fichier indisponible"}
	}
	chemin, err := a.dialogueDocument("Choisir le logo (PNG ou JPEG)")
	if err != nil {
		return map[string]any{"erreur": "sélection impossible : " + err.Error()}
	}
	if strings.TrimSpace(chemin) == "" {
		return map[string]any{}
	}
	rep, _ := a.executerDocuments(nil, "logo", chemin)
	return rep
}

// DocumentsImporterTheme : import validé champ par champ par documents.py
// (5 Mo au plus, aucun chemin ni HTML ; en cas d'erreur rien n'est modifié).
// L'éditeur de modèles complet arrive au patch B.
func (a *App) DocumentsImporterTheme() map[string]any {
	if a.dialogueDocument == nil {
		return map[string]any{"erreur": "sélecteur de fichier indisponible"}
	}
	chemin, err := a.dialogueDocument("Importer un thème de documents")
	if err != nil {
		return map[string]any{"erreur": "sélection impossible : " + err.Error()}
	}
	if strings.TrimSpace(chemin) == "" {
		return map[string]any{}
	}
	rep, _ := a.executerDocuments(nil, "importer-theme", chemin)
	return rep
}

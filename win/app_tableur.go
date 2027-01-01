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

// Lot 18-2 (patch B) : volet Tableur. Go relaie vers src/tableur_service.py
// (fichiers .xlsx/.csv/PDF, brouillons) ; le calcul des formules est fait
// par le moteur TypeScript du frontend, jamais par l'IA. Le frontend ne
// fournit jamais de chemin libre : ouvrir un fichier du PC passe par le
// sélecteur Windows, et le service travaille alors sur une copie.

var commandesTableur = map[string]bool{
	"liste": true, "ouvrir": true, "enregistrer": true,
	"exporter-pdf": true, "csv-lire": true, "csv-ecrire": true,
	"brouillon-ecrire": true, "brouillon-lire": true,
	"brouillon-supprimer":  true,
	"enregistrer-original": true, "supprimer": true,
}

func (a *App) executerTableur(stdin []byte, args ...string) (map[string]any, error) {
	if a.executerTableurFn != nil {
		return a.executerTableurFn(stdin, args...)
	}
	defer chronoScript("tableur_service.py", args)()
	if rep, fait, err := a.repondreVite("tableur_service.py", stdin, args); fait {
		return rep, err
	}
	python := a.pythonMedia
	if python == "" {
		python = "python"
	}
	script := filepath.Join("src", "tableur_service.py")
	if a.scriptMedia != "" {
		script = filepath.Join(filepath.Dir(a.scriptMedia), "tableur_service.py")
	}
	ctx, annuler := context.WithTimeout(context.Background(), 60*time.Second)
	defer annuler()
	cmd := exec.CommandContext(ctx, python, append([]string{script}, args...)...)
	env := append(os.Environ(), "PYTHONIOENCODING=utf-8")
	if a.dossierApp != "" {
		env = append(env, "MAREXGEN_APP="+a.dossierApp)
	} else {
		env = append(env, a.envMedia...)
	}
	// Lot 18-2 G : même clé d'appli que les documents, pour que la
	// suppression d'un classeur ou d'un brouillon depuis l'écran soit
	// reconnue (SAM, lui, passe par la carte d'accord).
	if cle := a.clePourDocuments(); cle != "" {
		env = append(env, "MAREXGEN_CLE_APPLI="+cle)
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
			return map[string]any{"erreur": "tableur_service.py indisponible"}, err
		}
		return map[string]any{"erreur": "réponse illisible de tableur_service.py"},
			errors.New("réponse illisible")
	}
	return rep, nil
}

// TableurOutil relaie une sous-commande tableur_service.py (JSON stdin).
func (a *App) TableurOutil(commande string, donnees map[string]any) map[string]any {
	if !commandesTableur[commande] {
		return map[string]any{"erreur": "commande tableur inconnue"}
	}
	// Lot 19-3 : ouvrir/exporter permis licence finie, enregistrer refusé.
	categorie := "travail"
	switch commande {
	case "liste", "ouvrir", "exporter-pdf", "csv-lire", "brouillon-lire":
		categorie = "lecture"
	}
	if refus := a.refusLicence(categorie); refus != "" {
		return map[string]any{"erreur": refus}
	}
	a.assurerDossiersDocuments()
	_ = os.MkdirAll(filepath.Join(a.dossierApp, "documents", "tableurs"), 0o755)
	if commande == "enregistrer-original" {
		// Le chemin vient du sélecteur Windows, jamais de l'écran.
		id, _ := donnees["origine"].(string)
		chemin, ok := a.originauxTableur.Load(id)
		if !ok {
			return map[string]any{"erreur": "Fichier d'origine perdu de vue : rouvre-le, ou enregistre une copie."}
		}
		copie := make(map[string]any, len(donnees)+1)
		for cle, valeur := range donnees {
			copie[cle] = valeur
		}
		copie["chemin"] = chemin
		donnees = copie
	}
	var stdin []byte
	if donnees != nil {
		stdin, _ = json.Marshal(donnees)
	}
	rep, _ := a.executerTableur(stdin, commande)
	// Fichiers produits : identifiants pour Lire / dossier, comme Documents.
	if rep != nil {
		reg := a.registreFichiers()
		for _, champ := range []string{"chemin", "chemin_pdf", "chemin_csv"} {
			chemin, ok := rep[champ].(string)
			if absolu, a := rep["chemin_absolu"].(string); champ == "chemin" && a {
				chemin, ok = absolu, true
			}
			if !ok || chemin == "" {
				continue
			}
			if id, err := reg.MarquerVu(chemin); err == nil {
				var taille int64
				if st, err := os.Stat(chemin); err == nil {
					taille = st.Size()
				}
				rep["fichier_"+strings.TrimPrefix(champ, "chemin_")] = map[string]any{
					"id": id, "nom": filepath.Base(chemin),
					"chemin": chemin, "taille": taille,
				}
				if champ == "chemin" {
					rep["fichier"] = rep["fichier_chemin"]
				}
			}
		}
	}
	return rep
}

// TableurOuvrirPC : sélecteur Windows, puis lecture par le service. L'écran
// reçoit un identifiant, pas le droit d'écrire où il veut : l'original n'est
// réécrit que par « enregistrer-original », après accord de l'utilisateur.
func (a *App) TableurOuvrirPC() map[string]any {
	if refus := a.refusLicence("lecture"); refus != "" {
		return map[string]any{"erreur": refus}
	}
	if a.dialogueDocument == nil {
		return map[string]any{"erreur": "sélecteur de fichier indisponible"}
	}
	chemin, err := a.dialogueDocument("Ouvrir un classeur (Excel ou CSV)")
	if err != nil {
		return map[string]any{"erreur": "sélection impossible : " + err.Error()}
	}
	if strings.TrimSpace(chemin) == "" {
		return map[string]any{}
	}
	brut, _ := json.Marshal(map[string]any{"chemin": chemin, "copie": true})
	rep, _ := a.executerTableur(brut, "ouvrir")
	if ok, _ := rep["reinscriptible"].(bool); ok {
		id := strconv.FormatInt(time.Now().UnixNano(), 36)
		a.originauxTableur.Store(id, chemin)
		rep["origine"] = id
	}
	return rep
}

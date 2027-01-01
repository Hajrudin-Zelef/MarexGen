package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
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
	"modeles", "logos", "brouillons", "signature-cachet",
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
	// Lot 18-2 : suivi annuel dans data/suivi/ (à côté de documents/).
	_ = os.MkdirAll(filepath.Join(a.dossierApp, "suivi", "exports"), 0o755)
}

// clePourDocuments : clé tirée au premier appel, passée au seul documents.py
// lancé par l'écran. Le disque n'a que son empreinte : le code de SAM ne peut
// ni signer ni lire la signature en se faisant passer pour l'appli.
func (a *App) clePourDocuments() string {
	a.cleDocumentsOnce.Do(func() {
		if a.dossierApp == "" {
			return
		}
		alea := make([]byte, 32)
		if _, err := rand.Read(alea); err != nil {
			return
		}
		cle := hex.EncodeToString(alea)
		empreinte := sha256.Sum256([]byte(cle))
		dossier := filepath.Join(a.dossierApp, "documents", "signature-cachet")
		if os.MkdirAll(dossier, 0o755) != nil {
			return
		}
		if os.WriteFile(filepath.Join(dossier, "appli.sha256"), []byte(hex.EncodeToString(empreinte[:])), 0o600) == nil {
			a.cleDocuments = cle
		}
	})
	return a.cleDocuments
}

// executerDocuments lance src/documents.py (UTF-8, une ligne JSON sur
// stdout, sans console Windows). Délai large : la génération PDF passe par
// Chromium (30 s au plus côté pdf.py).
func (a *App) executerDocuments(stdin []byte, args ...string) (map[string]any, error) {
	if a.executerDocumentsFn != nil {
		return a.executerDocumentsFn(stdin, args...)
	}
	if rep, fait, err := a.repondreVite("documents.py", stdin, args); fait {
		return rep, err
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
	if refus := a.refusLicence("lecture"); refus != "" {
		return map[string]any{"erreur": refus}
	}
	a.assurerDossiersDocuments()
	rep, _ := a.executerDocuments(nil, "reglages-lire")
	return rep
}

// DocumentsEnregistrer : société/service/responsable + préfixe et prochain
// numéro de devis (validés par documents.py, numéro déjà pris refusé).
func (a *App) DocumentsEnregistrer(donnees map[string]any) map[string]any {
	if refus := a.refusLicence("reglages"); refus != "" {
		return map[string]any{"erreur": refus}
	}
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
	if refus := a.refusLicence("lecture"); refus != "" { // imprimer : finie oui
		return map[string]any{"erreur": refus}
	}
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

// ── Lot 18-1 B : éditeur de modèles (sélecteurs Windows) ───────────────────
// L'état, l'aperçu, l'essai, le brouillon et la validation passent
// par DocumentsOutil (commandes modeles-* ci-dessous). Seuls
// l'import, l'export et le choix du logo ont besoin d'un chemin :
// ils passent par les dialogues Windows, le frontend ne fournit
// jamais de chemin.

// DocumentsChoisirLogoModele : logo du candidat de l'éditeur,
// vérifié et copié par documents.py sans rien appliquer avant
// « Valider » (le candidat référence le fichier rendu).
func (a *App) DocumentsChoisirLogoModele() map[string]any {
	if a.dialogueDocument == nil {
		return map[string]any{"erreur": "sélecteur de fichier indisponible"}
	}
	chemin, err := a.dialogueDocument("Choisir le logo du modèle (PNG ou JPEG)")
	if err != nil {
		return map[string]any{"erreur": "sélection impossible : " + err.Error()}
	}
	if strings.TrimSpace(chemin) == "" {
		return map[string]any{}
	}
	rep, _ := a.executerDocuments(nil, "modeles-logo-choisir", chemin)
	return rep
}

// DocumentsImporterModeles : import de l'éditeur (thème, modèles
// dupliqués, logos), validé champ par champ par documents.py
// (5 Mo au plus ; en cas d'erreur rien n'est modifié). La
// confirmation Oui/Non est à l'écran, avant cet appel.
func (a *App) DocumentsImporterModeles() map[string]any {
	if a.dialogueDocument == nil {
		return map[string]any{"erreur": "sélecteur de fichier indisponible"}
	}
	chemin, err := a.dialogueDocument("Importer des modèles de documents")
	if err != nil {
		return map[string]any{"erreur": "sélection impossible : " + err.Error()}
	}
	if strings.TrimSpace(chemin) == "" {
		return map[string]any{}
	}
	rep, _ := a.executerDocuments(nil, "modeles-importer", chemin)
	return rep
}

// DocumentsExporterModeles : export de l'état appliqué (thème,
// modèles dupliqués, logos ; jamais signature ni cachet) vers le
// fichier choisi dans « Enregistrer sous ». Écriture atomique
// (temporaire du même dossier puis remplacement).
func (a *App) DocumentsExporterModeles() map[string]any {
	if a.dialogueEnregistrement == nil {
		return map[string]any{"erreur": "sélecteur de fichier indisponible"}
	}
	chemin, err := a.dialogueEnregistrement("modeles-documents.json")
	if err != nil {
		return map[string]any{"erreur": "sélection impossible : " + err.Error()}
	}
	if strings.TrimSpace(chemin) == "" {
		return map[string]any{}
	}
	rep, _ := a.executerDocuments([]byte("{}"), "modeles-exporter")
	if rep == nil || rep["erreur"] != nil {
		return rep
	}
	brut, err := json.MarshalIndent(rep, "", "  ")
	if err != nil {
		return map[string]any{"erreur": "export illisible"}
	}
	tmp := chemin + ".tmp-marexgen"
	if err := os.WriteFile(tmp, append(brut, '\n'), 0o600); err != nil {
		return map[string]any{"erreur": "export impossible : " + err.Error()}
	}
	if err := os.Rename(tmp, chemin); err != nil {
		_ = os.Remove(tmp)
		return map[string]any{"erreur": "export impossible : " + err.Error()}
	}
	return map[string]any{"exporte": true, "nom": filepath.Base(chemin)}
}

// ── Lot 18-2 (patch A) : volet Documents, suivi annuel, nos produits ───────
// Un seul binding relais, liste blanche de sous-commandes documents.py :
// le frontend ne fournit jamais de chemin (sauf l'import du suivi, qui
// passe par le sélecteur Windows) et ne peut pas lancer autre chose.

var commandesDocuments = map[string]bool{
	"types": true, "champs": true, "formulaire": true,
	"apercu-donnees": true, "creer": true, "vierge": true,
	"liste": true, "document-ouvrir": true,
	// Lot 18-2 G : corbeille d'une version, miniature à la demande.
	"document-supprimer": true, "document-miniature": true,
	"brouillon-ecrire": true, "brouillon-lire": true,
	"brouillons-lister": true, "brouillon-supprimer": true,
	"clients-lister": true, "client-ecrire": true,
	"client-supprimer": true,
	"sites-lire":       true, "sites-ecrire": true,
	"produits-chercher": true, "produit-ligne": true,
	"suivi-lire": true, "suivi-ecrire": true,
	"suivi-supprimer": true, "suivi-reglage": true,
	"suivi-exporter": true, "suivi-importer-accepter": true,
	"rapport-preparer": true, "bilan": true,
	// Lot 18-5 B : onglet Contrats (actions réservées à l'écran par
	// documents.py ; la lecture SAM ne passe pas par ici).
	"contrats-lister": true, "contrats-action": true,
	"contrats-preparer-fiche": true, "contrats-preparer-planning": true,
	"contrats-preparer-releve": true, "contrats-releve-info": true,
	"contrats-devis-depassement": true,
	// Lot 18-2 F : page Signature et cachet (appli seulement ; ces
	// commandes sont interdites au code de SAM, voir bridge_securite).
	"signature-cachet-lire":        true,
	"signature-cachet-enregistrer": true,
	"signature-cachet-supprimer":   true,
	"signature-cachet-largeur":     true,
	// Lot 18-1 B : éditeur de modèles (appli seulement ; ces
	// commandes sont interdites au code de SAM, voir bridge_securite,
	// et documents.py exige la clé de l'appli). Import et choix du
	// logo passent par les sélecteurs Windows ci-dessous, jamais par
	// un chemin venu du frontend.
	"modeles-lire":                 true,
	"modeles-apercu":               true,
	"modeles-essai":                true,
	"modeles-brouillon-ecrire":     true,
	"modeles-brouillon-abandonner": true,
	"modeles-valider":              true,
	"modeles-dupliquer":            true,
	"modeles-renommer":             true,
	"modeles-utiliser":             true,
	"modeles-retablir":             true,
	"modeles-supprimer":            true,
	"modeles-exporter":             true,
}

// DocumentsOutil relaie une sous-commande documents.py (données JSON sur
// stdin). Les fichiers produits (Word, PDF, Excel) sont enregistrés pour
// l'aperçu et les boutons Ouvrir avec / Afficher dans le dossier ; leurs
// identifiants reviennent dans « fichiers » (jamais de chemin libre).
func (a *App) DocumentsOutil(commande string, donnees map[string]any) map[string]any {
	if !commandesDocuments[commande] {
		return map[string]any{"erreur": "commande documents inconnue"}
	}
	// Lot 19-3 : lire/exporter/imprimer permis licence finie ;
	// créer ou modifier un document refusé ; modèles et signature
	// sont des réglages.
	if refus := a.refusLicence(categorieDocuments(commande)); refus != "" {
		return map[string]any{"erreur": refus}
	}
	a.assurerDossiersDocuments()
	args := []string{commande}
	// Commandes à type en argument (formulaire, apercu-donnees, creer,
	// vierge) : le type vient des données, validé par documents.py.
	if typeDoc, ok := donnees["type"].(string); ok &&
		(commande == "formulaire" || commande == "apercu-donnees" ||
			commande == "creer" || commande == "vierge") {
		args = append(args, typeDoc)
	}
	if commande == "brouillon-lire" {
		if id, ok := donnees["id"].(string); ok {
			args = append(args, id)
		}
	}
	var stdin []byte
	if donnees != nil {
		stdin, _ = json.Marshal(donnees)
	}
	rep, _ := a.executerDocuments(stdin, args...)
	a.enregistrerFichiersDocuments(rep)
	return rep
}

// enregistrerFichiersDocuments marque Word/PDF/Excel comme vus et joint
// leurs identifiants (fichiers.word/pdf/excel) + le fichier PDF principal
// pour l'aperçu (même forme qu'au lot 18-1).
func (a *App) enregistrerFichiersDocuments(rep map[string]any) {
	if rep == nil {
		return
	}
	reg := a.registreFichiers()
	fichiers := map[string]any{}
	for cle, champ := range map[string]string{
		"word": "chemin_word", "pdf": "chemin_pdf", "excel": "chemin_excel",
	} {
		chemin, ok := rep[champ].(string)
		if !ok || chemin == "" {
			continue
		}
		if id, err := reg.MarquerVu(chemin); err == nil {
			var taille int64
			if st, err := os.Stat(chemin); err == nil {
				taille = st.Size()
			}
			fichiers[cle] = map[string]any{
				"id": id, "nom": filepath.Base(chemin),
				"chemin": chemin, "taille": taille,
			}
		}
	}
	if len(fichiers) > 0 {
		rep["fichiers"] = fichiers
	}
	a.enregistrerDocument(rep)
	// Liste du volet : enregistrer aussi les fichiers de chaque document
	// pour Lire / Word / PDF / Excel / Ouvrir le dossier.
	if documents, ok := rep["documents"].([]any); ok {
		for _, brut := range documents {
			doc, ok := brut.(map[string]any)
			if !ok {
				continue
			}
			ids := map[string]any{}
			for cle, champ := range map[string]string{
				"word": "chemin_word", "pdf": "chemin_pdf",
				"excel": "chemin_excel",
			} {
				chemin, ok := doc[champ].(string)
				if !ok || chemin == "" {
					continue
				}
				if id, err := reg.MarquerVu(chemin); err == nil {
					var taille int64
					if st, err := os.Stat(chemin); err == nil {
						taille = st.Size()
					}
					ids[cle] = map[string]any{
						"id": id, "nom": filepath.Base(chemin),
						"chemin": chemin, "taille": taille,
					}
				}
			}
			if len(ids) > 0 {
				doc["fichiers"] = ids
			}
		}
	}
}

// DocumentsImporterSuivi : sélecteur Windows puis aperçu d'import Excel
// du suivi (rien n'est écrit avant l'acceptation dans le volet).
func (a *App) DocumentsImporterSuivi() map[string]any {
	if a.dialogueDocument == nil {
		return map[string]any{"erreur": "sélecteur de fichier indisponible"}
	}
	chemin, err := a.dialogueDocument("Importer le suivi (Excel)")
	if err != nil {
		return map[string]any{"erreur": "sélection impossible : " + err.Error()}
	}
	if strings.TrimSpace(chemin) == "" {
		return map[string]any{}
	}
	rep, _ := a.executerDocuments(nil, "suivi-importer-apercu", chemin)
	return rep
}

var commandesDocumentsLecture = map[string]bool{
	"types": true, "champs": true, "formulaire": true,
	"apercu-donnees": true, "vierge": true, "liste": true,
	"document-ouvrir": true, "document-miniature": true,
	"brouillon-lire": true, "brouillons-lister": true,
	"clients-lister": true, "sites-lire": true,
	"produits-chercher": true, "produit-ligne": true,
	"suivi-lire": true, "suivi-exporter": true,
	"contrats-lister": true, "contrats-releve-info": true,
	"signature-cachet-lire": true, "modeles-lire": true,
	"modeles-apercu": true, "modeles-exporter": true,
}

func categorieDocuments(commande string) string {
	if commandesDocumentsLecture[commande] {
		return "lecture"
	}
	if strings.HasPrefix(commande, "modeles-") ||
		strings.HasPrefix(commande, "signature-cachet-") ||
		commande == "suivi-reglage" {
		return "reglages"
	}
	return "travail"
}

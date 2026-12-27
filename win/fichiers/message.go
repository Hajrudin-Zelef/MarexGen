package fichiers

import (
	"regexp"
	"strings"
)

const marqueurJoints = "\n\n[Fichiers joints par l'utilisateur — ouvre-les et lis-les avant de répondre ; si un fichier est illisible, dis-le au lieu d’inventer :\n"

var reLigneJoint = regexp.MustCompile(`^- "(.+)"(?: \(dossier\))?$`)

// ExtraireJoints : reconnaît UNIQUEMENT le bloc technique exact produit par
// composerMessage, en fin de message. Utilisé côté Go pour enregistrer les
// chemins d'une session rouverte (jamais un chemin libre du frontend).
func ExtraireJoints(contenu string) []string {
	// Le pont retire les espaces de début : sans texte saisi, le bloc ouvre le
	// message et perd ses deux retours à la ligne.
	debut := strings.TrimPrefix(marqueurJoints, "\n\n")
	var reste string
	if idx := strings.LastIndex(contenu, marqueurJoints); idx >= 0 {
		reste = contenu[idx+len(marqueurJoints):]
	} else if strings.HasPrefix(contenu, debut) {
		reste = contenu[len(debut):]
	} else {
		return nil
	}
	if !strings.HasSuffix(reste, "]") {
		return nil
	}
	corps := reste[:len(reste)-1]
	if corps == "" {
		return nil
	}
	lignes := strings.Split(corps, "\n")
	chemins := make([]string, 0, len(lignes))
	for _, l := range lignes {
		m := reLigneJoint.FindStringSubmatch(l)
		if m == nil || m[1] == "" {
			return nil
		}
		chemins = append(chemins, m[1])
	}
	return chemins
}

var reCarte = regexp.MustCompile(`(?s):::carte\s+(.*?)\s*:::`)
var reCheminCarte = regexp.MustCompile(`"chemin"\s*:\s*"([^"]*)"`)
var reTypeFichier = regexp.MustCompile(`"type"\s*:\s*"fichier"`)
var reTypeVoix = regexp.MustCompile(`"type"\s*:\s*"voix"`)
var reTypeDocument = regexp.MustCompile(`"type"\s*:\s*"document"`)
var reTypeFichierModifie = regexp.MustCompile(`"type"\s*:\s*"fichier-modifie"`)
var rePdfCarte = regexp.MustCompile(`"pdf"\s*:\s*"([^"]*)"`)
var reWordCarte = regexp.MustCompile(`"word"\s*:\s*"([^"]*)"`)
var reExcelCarte = regexp.MustCompile(`"excel"\s*:\s*"([^"]*)"`)

// cheminsCarteDocument : lot 18-1, carte {"type":"document","pdf":…,
// "word":…} → [pdf, word] (même réparation des barres inverses).
func cheminsCarteDocument(source string) []string {
	if !reTypeDocument.MatchString(source) {
		return nil
	}
	var chemins []string
	for _, re := range []*regexp.Regexp{rePdfCarte, reWordCarte, reExcelCarte} {
		if m := re.FindStringSubmatch(source); m != nil && m[1] != "" {
			chemins = append(chemins, strings.ReplaceAll(m[1], `\\`, `\`))
		}
	}
	return chemins
}

// cheminCarteModifie : lot 18-3 A, carte {"type":"fichier-modifie",
// "chemin":…} (fichier modifié par SAM, boutons Lire/Ouvrir/dossier).
func cheminCarteModifie(source string) string {
	if !reTypeFichierModifie.MatchString(source) {
		return ""
	}
	if m := reCheminCarte.FindStringSubmatch(source); m != nil {
		return strings.ReplaceAll(m[1], `\\`, `\`)
	}
	return ""
}

// cheminCarteFichier : répare le seul champ chemin (barres obliques inverses
// de Windows) d'une carte {"type":"fichier","chemin":"…"}.
func cheminCarteFichier(source string) string {
	if m := reCheminCarte.FindStringSubmatch(source); m != nil && (reTypeFichier.MatchString(source) || strings.Contains(source, `"fichier"`)) {
		brut := m[1]
		return strings.ReplaceAll(brut, `\\`, `\`)
	}
	return ""
}

// ExtraireCartesFichier : chemins des cartes fichier et document d'une
// réponse (assistant uniquement côté appelant), 10 au plus, sans doublon.
func ExtraireCartesFichier(contenu string) []string {
	var chemins []string
	vus := map[string]bool{}
	for _, m := range reCarte.FindAllStringSubmatch(contenu, -1) {
		trouves := cheminsCarteDocument(m[1])
		if len(trouves) == 0 {
			if chemin := cheminCarteModifie(m[1]); chemin != "" {
				trouves = []string{chemin}
			}
		}
		if len(trouves) == 0 {
			if chemin := cheminCarteFichier(m[1]); chemin != "" {
				trouves = []string{chemin}
			}
		}
		for _, chemin := range trouves {
			if vus[chemin] {
				continue
			}
			vus[chemin] = true
			chemins = append(chemins, chemin)
			if len(chemins) >= 10 {
				return chemins
			}
		}
	}
	return chemins
}

// ContientCarteVoix : vraie si la réponse contient une carte {"type":"voix"}
// (les champs inconnus sont ignorés). Lot 14l.
func ContientCarteVoix(contenu string) bool {
	for _, m := range reCarte.FindAllStringSubmatch(contenu, -1) {
		if reTypeVoix.MatchString(m[1]) {
			return true
		}
	}
	return false
}

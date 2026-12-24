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

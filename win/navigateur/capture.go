package navigateur

import (
	"encoding/base64"
	"encoding/json"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

var reCheminImage = regexp.MustCompile(`(?i)(?:[a-z]:[\\/]|/)[^\n"]*?\.jpe?g`)

// imageDeScreenshot tire le JPEG de la réponse de `browse screenshot`, quelle
// que soit sa forme : octets bruts, base64 (seul ou dans un JSON) ou chemin
// d'un fichier. Un fichier image créé dans le dossier temporaire est supprimé
// après lecture : aucune image ne reste sur le disque.
func imageDeScreenshot(sortie, dossierTemp string) []byte {
	var ex ExtracteurJPEG
	if img := ex.Ajouter([]byte(sortie)); img != nil {
		return img
	}
	texte := strings.TrimSpace(sortie)
	var brut any
	if json.Unmarshal([]byte(texte), &brut) == nil {
		return imageDeValeur(brut, dossierTemp)
	}
	return imageDeTexte(texte, dossierTemp)
}

func imageDeValeur(v any, dossierTemp string) []byte {
	switch x := v.(type) {
	case string:
		return imageDeTexte(x, dossierTemp)
	case map[string]any:
		for _, e := range x {
			if img := imageDeValeur(e, dossierTemp); img != nil {
				return img
			}
		}
	case []any:
		for _, e := range x {
			if img := imageDeValeur(e, dossierTemp); img != nil {
				return img
			}
		}
	}
	return nil
}

func imageDeTexte(texte, dossierTemp string) []byte {
	texte = strings.TrimSpace(texte)
	if i := strings.Index(texte, ";base64,"); i >= 0 {
		texte = texte[i+len(";base64,"):]
	}
	if strings.HasPrefix(texte, "/9j/") { // FF D8 FF en base64
		if octets, err := base64.StdEncoding.DecodeString(texte); err == nil {
			var ex ExtracteurJPEG
			return ex.Ajouter(octets)
		}
		return nil
	}
	// « Saved to C:\…\x.jpg » : ne garder que le chemin.
	if m := reCheminImage.FindString(texte); m != "" {
		texte = m
	}
	ext := strings.ToLower(filepath.Ext(texte))
	if (ext != ".jpg" && ext != ".jpeg") || !filepath.IsAbs(texte) {
		return nil
	}
	octets, err := os.ReadFile(texte)
	if err != nil {
		return nil
	}
	if rel, err := filepath.Rel(dossierTemp, texte); err == nil && filepath.IsLocal(rel) {
		_ = os.Remove(texte)
	}
	var ex ExtracteurJPEG
	return ex.Ajouter(octets)
}

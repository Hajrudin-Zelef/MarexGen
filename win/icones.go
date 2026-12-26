package main

import (
	"bytes"
	"encoding/base64"
	"image"
	"image/png"
	"regexp"
	"strings"
	"sync"
	"time"
)

// Lot 18-2 (correction 7) : vraies icônes Windows des fichiers (Word,
// PDF, Excel, dossier) via SHGetFileInfo, rendues en PNG transparent.
// Cache mémoire par extension et taille demandée : net à 100, 150 et
// 200 % (le frontend demande la taille en pixels réels). Lot 18-2 B :
// extraction sérialisée (un seul SHGetFileInfo à la fois), 3 tentatives
// par demande, échec jamais mis en cache (ni ici ni côté React) — sur
// le vrai Windows, .docx/.pdf restaient en repli quand les icônes
// étaient demandées en parallèle. Aucun logo
// Microsoft ou Adobe dans le dépôt : l'icône vient du PC de
// l'utilisateur, comme dans l'Explorateur. Sans icône (hors Windows,
// échec), chaîne vide : le frontend affiche son icône simple avec
// l'extension écrite, jamais un carré vide.

// fournisseurIcone est remplacé par l'implémentation Windows
// (icones_windows.go) ; les tests injectent un faux Windows.
var fournisseurIcone = iconeSysteme

var (
	cacheIconesMu sync.Mutex
	cacheIcones   = map[string]string{}
	// extractionIconeMu sérialise TOUTE extraction système : un seul
	// SHGetFileInfo à la fois. Sur le vrai Windows, des extractions
	// concurrentes (dossier, .xlsx, .docx, .pdf demandés ensemble)
	// faisaient échouer certaines extensions, restées en repli.
	extractionIconeMu sync.Mutex
)

// essaisIcone : tentatives par demande avant de rendre le repli.
// delaiNouvelEssaiIcone : pause entre tentatives (les tests la mettent
// à zéro). Un échec n'est JAMAIS mis en cache : la demande suivante
// (remontage du composant, autre taille) retente pour de vrai.
const essaisIcone = 3

var delaiNouvelEssaiIcone = 60 * time.Millisecond

var reExtensionIcone = regexp.MustCompile(`^\.?[a-z0-9]{1,10}$`)

// IconeFichier rend l'icône système d'une extension (« .docx », « pdf »,
// « dossier ») en data URL PNG, ou "" si indisponible. taille = pixels
// réels souhaités (affichage × densité de l'écran).
func (a *App) IconeFichier(extension string, taille int) string {
	return iconeFichier(extension, taille)
}

func iconeFichier(extension string, taille int) string {
	ext := strings.ToLower(strings.TrimSpace(extension))
	if ext != "dossier" && !reExtensionIcone.MatchString(ext) {
		return ""
	}
	if ext != "dossier" && !strings.HasPrefix(ext, ".") {
		ext = "." + ext
	}
	if taille < 16 {
		taille = 16
	}
	if taille > 256 {
		taille = 256
	}
	// Paliers réels des icônes Windows : 16, 32, 48, 256.
	palier := 256
	for _, p := range []int{16, 32, 48, 256} {
		if taille <= p {
			palier = p
			break
		}
	}
	cle := ext + "|" + string(rune('0'+palier/16))
	cacheIconesMu.Lock()
	if url, ok := cacheIcones[cle]; ok {
		cacheIconesMu.Unlock()
		return url
	}
	cacheIconesMu.Unlock()
	// Extraction complète sous le mutex global : fournisseur (donc
	// SHGetFileInfo, COM, liste d'images, conversion) jamais en
	// parallèle. Re-vérification du cache après l'attente : une autre
	// goroutine a pu réussir pendant ce temps.
	extractionIconeMu.Lock()
	defer extractionIconeMu.Unlock()
	cacheIconesMu.Lock()
	if url, ok := cacheIcones[cle]; ok {
		cacheIconesMu.Unlock()
		return url
	}
	cacheIconesMu.Unlock()
	url := ""
	for essai := 0; essai < essaisIcone && url == ""; essai++ {
		if essai > 0 && delaiNouvelEssaiIcone > 0 {
			time.Sleep(delaiNouvelEssaiIcone)
		}
		img, err := fournisseurIcone(ext, palier)
		if err == nil && img != nil {
			var tampon bytes.Buffer
			if png.Encode(&tampon, img) == nil {
				url = "data:image/png;base64," +
					base64.StdEncoding.EncodeToString(tampon.Bytes())
			}
		}
	}
	if url == "" {
		// Échec : rien en cache, la prochaine demande retentera.
		return ""
	}
	cacheIconesMu.Lock()
	cacheIcones[cle] = url
	cacheIconesMu.Unlock()
	return url
}

// imageDepuisBGRA convertit les pixels Windows (BGRA, lignes de haut en
// bas) en image Go. Alpha tout à zéro (vieilles icônes) : le masque
// décide de la transparence.
func imageDepuisBGRA(largeur, hauteur int, pixels, masque []byte) image.Image {
	// NRGBA : Windows donne un alpha non prémultiplié (sinon halo clair).
	img := image.NewNRGBA(image.Rect(0, 0, largeur, hauteur))
	alphaPresent := false
	for i := 3; i < len(pixels); i += 4 {
		if pixels[i] != 0 {
			alphaPresent = true
			break
		}
	}
	for y := 0; y < hauteur; y++ {
		for x := 0; x < largeur; x++ {
			i := (y*largeur + x) * 4
			if i+3 >= len(pixels) {
				return img
			}
			b, g, r, a := pixels[i], pixels[i+1], pixels[i+2], pixels[i+3]
			if !alphaPresent {
				a = 255
				if masque != nil && i+2 < len(masque) &&
					masque[i] != 0 && masque[i+1] != 0 && masque[i+2] != 0 {
					a = 0
				}
			}
			j := img.PixOffset(x, y)
			img.Pix[j], img.Pix[j+1], img.Pix[j+2], img.Pix[j+3] = r, g, b, a
		}
	}
	return recadrerPetite(img)
}

// recadrerPetite : sans version 256 px, Windows pose l'icône de 48 px dans
// le coin d'une image vide ; affichée telle quelle, elle serait minuscule.
func recadrerPetite(img *image.NRGBA) image.Image {
	if img.Bounds().Dx() != 256 {
		return img
	}
	for y := 0; y < img.Bounds().Dy(); y++ {
		for x := 0; x < 256; x++ {
			if (x >= 48 || y >= 48) && img.Pix[img.PixOffset(x, y)+3] != 0 {
				return img
			}
		}
	}
	return img.SubImage(image.Rect(0, 0, 48, 48))
}

package main

import (
	"bytes"
	"crypto/rand"
	"encoding/base64"
	"encoding/binary"
	"errors"
	"fmt"
	"image"
	"image/color"
	"image/png"
	"log"
	"os"
	"path/filepath"
	"strings"
	"time"
	"unicode/utf8"

	"marexgen/win/fichiers"
)

// Lot 10 : presse-papiers (texte ou image copiée) et fichiers joints
// (glisser-déposer, sélecteur de fichiers). Ce fichier est commun ; l'accès
// Win32 au presse-papiers vit dans pressepapiers_windows.go.

// Le presse-papiers lu par la plateforme : texte OU image au format DIB
// (CF_DIB). Les deux vides = presse-papiers vide (ou format non pris en
// charge, comme des fichiers copiés dans l'Explorateur).
type contenuPressePapiers struct {
	Texte string
	DIB   []byte
}

// lecteurPressePapiers : injectable (tests) ; en prod lirePressePapiersPlateforme.
type lecteurPressePapiers func() (contenuPressePapiers, error)

const (
	textePressePapiersMax = 50_000 // caractères gardés d'un texte copié
	capturesJours         = 30     // les captures PNG plus vieilles sont supprimées
	fichiersJointsMax     = 20
	dibCoteMax            = 20_000
	contenuJointMax       = 20 << 20 // octets d'un fichier collé ou lâché sans chemin
)

// ResultatPressePapiers : retour de LirePressePapiers.
type ResultatPressePapiers struct {
	ID      string `json:"id,omitempty"`
	Genre   string `json:"genre"` // "texte", "image" ou "vide"
	Texte   string `json:"texte,omitempty"`
	Tronque bool   `json:"tronque,omitempty"`
	Fichier string `json:"fichier,omitempty"` // PNG enregistré (image)
	Nom     string `json:"nom,omitempty"`
	Taille  int64  `json:"taille,omitempty"`
	Erreur  string `json:"erreur,omitempty"`
}

// LirePressePapiers : binding du bouton « Analyser le presse-papiers ».
// Texte → rendu tel quel (50 000 caractères max) ; image → enregistrée en
// PNG dans <données>/captures et rendue comme fichier à joindre.
func (a *App) LirePressePapiers() ResultatPressePapiers {
	lire := a.lirePressePapiers
	if lire == nil {
		lire = lirePressePapiersPlateforme
	}
	contenu, err := lire()
	if err != nil {
		return ResultatPressePapiers{Erreur: "presse-papiers illisible : " + err.Error()}
	}
	if strings.TrimSpace(contenu.Texte) != "" {
		texte, tronque := tronquerTexte(contenu.Texte, textePressePapiersMax)
		return ResultatPressePapiers{Genre: "texte", Texte: texte, Tronque: tronque}
	}
	if len(contenu.DIB) == 0 {
		return ResultatPressePapiers{Genre: "vide"}
	}
	img, err := dibVersImage(contenu.DIB)
	if err != nil {
		return ResultatPressePapiers{Erreur: "image copiée illisible : " + err.Error()}
	}
	var tampon bytes.Buffer
	if err := png.Encode(&tampon, img); err != nil {
		return ResultatPressePapiers{Erreur: "conversion PNG impossible : " + err.Error()}
	}
	dossier := filepath.Join(a.dossierDonnees(), "captures")
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		return ResultatPressePapiers{Erreur: "dossier des captures inaccessible : " + err.Error()}
	}
	purgerCaptures(dossier, time.Now())
	var alea [3]byte
	if _, err := rand.Read(alea[:]); err != nil {
		return ResultatPressePapiers{Erreur: "entropie indisponible"}
	}
	nom := fmt.Sprintf("capture-%s-%x.png", time.Now().Format("20060102-150405"), alea)
	chemin := filepath.Join(dossier, nom)
	if err := os.WriteFile(chemin, tampon.Bytes(), 0o644); err != nil {
		return ResultatPressePapiers{Erreur: "enregistrement de la capture impossible : " + err.Error()}
	}
	id, _ := a.registreFichiers().MarquerVu(chemin)
	return ResultatPressePapiers{ID: id, Genre: "image", Fichier: chemin, Nom: nom, Taille: int64(tampon.Len())}
}

// dossierDonnees : dossier des lots 8-12, repli « data » (tests, dev).
func (a *App) dossierDonnees() string {
	if a.dossierApp != "" {
		return a.dossierApp
	}
	if abs, err := filepath.Abs("data"); err == nil {
		return abs
	}
	return "data"
}

// tronquerTexte : coupe à max caractères (jamais au milieu d'un caractère).
func tronquerTexte(texte string, max int) (string, bool) {
	if utf8.RuneCountInString(texte) <= max {
		return texte, false
	}
	r := []rune(texte)
	return string(r[:max]), true
}

func purgerCaptures(dossier string, maintenant time.Time) {
	entrees, err := os.ReadDir(dossier)
	if err != nil {
		return
	}
	limite := maintenant.AddDate(0, 0, -capturesJours)
	for _, e := range entrees {
		capture := strings.HasPrefix(e.Name(), "capture-") && filepath.Ext(e.Name()) == ".png"
		if e.IsDir() || !capture && !strings.HasPrefix(e.Name(), prefixeJoint) {
			continue
		}
		if info, err := e.Info(); err == nil && info.ModTime().Before(limite) {
			if err := os.Remove(filepath.Join(dossier, e.Name())); err != nil {
				log.Printf("captures : %v", err)
			}
		}
	}
}

// ── image DIB (CF_DIB) → image Go ────────────────────────────────────────────
//
// Formats pris en charge : 24 et 32 bits, non compressés (BI_RGB) ou à
// masques (BI_BITFIELDS) — ceux des captures d'écran Windows. Les autres
// (palettes, 16 bits, compression RLE/JPEG) sont refusés avec un message.

const (
	biRGB       = 0
	biBitfields = 3
)

func dibVersImage(dib []byte) (image.Image, error) {
	if len(dib) < 40 {
		return nil, errors.New("en-tête trop court")
	}
	le := binary.LittleEndian
	taillEntete := int(le.Uint32(dib[0:]))
	largeur := int(int32(le.Uint32(dib[4:])))
	hauteur := int(int32(le.Uint32(dib[8:])))
	bits := int(le.Uint16(dib[14:]))
	compression := le.Uint32(dib[16:])
	if taillEntete < 40 || taillEntete > len(dib) {
		return nil, fmt.Errorf("taille d'en-tête invalide (%d)", taillEntete)
	}
	basEnHaut := true
	if hauteur < 0 {
		basEnHaut = false
		hauteur = -hauteur
	}
	if largeur <= 0 || hauteur <= 0 || largeur > dibCoteMax || hauteur > dibCoteMax {
		return nil, fmt.Errorf("dimensions invalides (%d × %d)", largeur, hauteur)
	}
	if bits != 24 && bits != 32 {
		return nil, fmt.Errorf("format d'image non pris en charge (%d bits)", bits)
	}
	masques := [4]uint32{0x00FF0000, 0x0000FF00, 0x000000FF, 0} // R, G, B, A
	debut := taillEntete
	switch compression {
	case biRGB:
	case biBitfields:
		if bits != 32 {
			return nil, errors.New("masques sur une image 24 bits")
		}
		if taillEntete == 40 {
			// En-tête court : les 3 masques suivent l'en-tête.
			if len(dib) < 52 {
				return nil, errors.New("masques manquants")
			}
			masques[0], masques[1], masques[2] = le.Uint32(dib[40:]), le.Uint32(dib[44:]), le.Uint32(dib[48:])
			debut = 52
		} else {
			// En-têtes V2 (52 octets) et plus : masques dans l'en-tête,
			// alpha à partir de V3 (56 octets).
			if taillEntete < 52 {
				return nil, fmt.Errorf("en-tête à masques invalide (%d)", taillEntete)
			}
			masques[0], masques[1], masques[2] = le.Uint32(dib[40:]), le.Uint32(dib[44:]), le.Uint32(dib[48:])
			if taillEntete >= 56 {
				masques[3] = le.Uint32(dib[52:])
			}
		}
	default:
		return nil, fmt.Errorf("compression non prise en charge (%d)", compression)
	}
	pas := ((largeur*bits + 31) / 32) * 4
	if debut+pas*hauteur > len(dib) {
		return nil, errors.New("données d'image tronquées")
	}
	img := image.NewNRGBA(image.Rect(0, 0, largeur, hauteur))
	alphaVue := false
	octets := bits / 8
	for y := 0; y < hauteur; y++ {
		ligne := y
		if basEnHaut {
			ligne = hauteur - 1 - y
		}
		base := debut + ligne*pas
		for x := 0; x < largeur; x++ {
			p := dib[base+x*octets:]
			var c color.NRGBA
			if bits == 24 {
				c = color.NRGBA{R: p[2], G: p[1], B: p[0], A: 255}
			} else {
				v := le.Uint32(p)
				c = color.NRGBA{
					R: canal(v, masques[0]), G: canal(v, masques[1]), B: canal(v, masques[2]), A: 255,
				}
				if masques[3] != 0 {
					c.A = canal(v, masques[3])
				} else if compression == biRGB {
					c.A = p[3]
				}
				if c.A != 0 {
					alphaVue = true
				}
			}
			img.SetNRGBA(x, y, c)
		}
	}
	if bits == 32 && !alphaVue {
		// Alpha entièrement à 0 : octet « réservé » (cas courant des
		// captures) et non une image transparente — on rend opaque.
		for i := 3; i < len(img.Pix); i += 4 {
			img.Pix[i] = 255
		}
	}
	return img, nil
}

// canal : extrait un canal 8 bits selon son masque (masques contigus).
func canal(v, masque uint32) uint8 {
	if masque == 0 {
		return 0
	}
	decalage := 0
	for masque&1 == 0 {
		masque >>= 1
		decalage++
	}
	largeur := 0
	for masque&1 == 1 {
		masque >>= 1
		largeur++
	}
	brut := (v >> decalage) & ((1 << largeur) - 1)
	if largeur >= 8 {
		return uint8(brut >> (largeur - 8))
	}
	// Moins de 8 bits : étalé sur 0..255.
	return uint8(brut * 255 / ((1 << largeur) - 1))
}

// ── fichiers joints (glisser-déposer, sélecteur) ─────────────────────────────

// InfoFichier : un fichier joint, décrit pour la barre de saisie.
type InfoFichier struct {
	ID         string `json:"id,omitempty"`
	Nom        string `json:"nom"`
	Chemin     string `json:"chemin,omitempty"`
	Taille     int64  `json:"taille"`
	Dossier    bool   `json:"dossier,omitempty"`
	Erreur     string `json:"erreur,omitempty"`
	Executable bool   `json:"executable,omitempty"`
}

// attendreFichierVu : au dépôt, Wails prévient Go et le front en même temps ;
// le front peut donc demander le fichier juste avant son enregistrement.
func (a *App) attendreFichierVu(chemin string, limite time.Time) (id string, reseau bool) {
	reg := a.registreFichiers()
	for {
		if reg.ReseauChoisi(chemin) {
			return "", true
		}
		if id, vu := reg.IDPourChemin(chemin); vu {
			return id, false
		}
		if time.Now().After(limite) || fichiers.VerifierCheminBrut(chemin) != nil && !fichiers.EstReseau(chemin) {
			return "", false
		}
		time.Sleep(20 * time.Millisecond)
	}
}

// decrireReseau : fichier d'un partage, choisi par l'utilisateur lui-même
// (Windows a déjà contacté ce serveur). Joint sans identifiant ni aperçu.
func decrireReseau(chemin string) InfoFichier {
	info := InfoFichier{Nom: filepath.Base(chemin), Chemin: chemin}
	st, err := os.Stat(chemin)
	if err != nil {
		info.Chemin, info.Erreur = "", "introuvable"
		return info
	}
	info.Dossier = st.IsDir()
	if !info.Dossier {
		info.Taille = st.Size()
	}
	return info
}

// DecrireFichiers : décrit les chemins DÉJÀ VUS par Go (sélecteur, dépôt,
// capture, session rouverte). Un chemin libre jamais vu ne reçoit aucun
// identifiant et n'est jamais ouvert ici (aucun os.Stat sur un chemin front).
func (a *App) DecrireFichiers(chemins []string) []InfoFichier {
	infos := make([]InfoFichier, 0, len(chemins))
	reg := a.registreFichiers()
	limite := time.Now().Add(300 * time.Millisecond) // pour toute la liste
	for _, chemin := range chemins {
		if strings.TrimSpace(chemin) == "" {
			continue
		}
		if len(infos) >= fichiersJointsMax {
			infos = append(infos, InfoFichier{Nom: "…", Erreur: fmt.Sprintf("%d fichiers au plus par dépôt", fichiersJointsMax)})
			break
		}
		propre := filepath.Clean(chemin)
		id, reseau := a.attendreFichierVu(propre, limite)
		if reseau {
			infos = append(infos, decrireReseau(propre))
			continue
		}
		if id == "" {
			erreur := "chemin non autorisé"
			if err := fichiers.VerifierCheminBrut(propre); err != nil {
				erreur = err.Error()
			}
			infos = append(infos, InfoFichier{Nom: filepath.Base(propre), Erreur: erreur})
			continue
		}
		d := reg.Decrire(id)
		info := InfoFichier{ID: d.ID, Nom: d.Nom, Chemin: propre, Taille: d.Taille, Dossier: d.Dossier, Erreur: d.Erreur, Executable: d.Executable}
		if info.Nom == "" {
			info.Nom = filepath.Base(propre)
		}
		infos = append(infos, info)
	}
	return infos
}

const prefixeJoint = "joint-"

// nomJoint : nom sûr pour Windows, sans dossier ni caractère interdit.
func nomJoint(nom string) string {
	if i := strings.LastIndexAny(nom, `/\`); i >= 0 {
		nom = nom[i+1:]
	}
	nom = strings.Map(func(r rune) rune {
		if r < 32 || strings.ContainsRune(`<>:"|?*[]`, r) {
			return '_'
		}
		return r
	}, nom)
	nom = strings.Trim(nom, ". ")
	if nom == "" {
		return "fichier"
	}
	if r := []rune(nom); len(r) > 80 { // garder l'extension
		nom = string(r[len(r)-80:])
	}
	return nom
}

// JoindreContenu : fichier collé (Ctrl+V) ou lâché sans que Windows donne son
// chemin (image d'une page web, d'une capture). Son contenu est copié dans
// <données>/captures, purgé comme les captures, puis joint comme les autres.
func (a *App) JoindreContenu(nom, base64Contenu string) InfoFichier {
	info := InfoFichier{Nom: nomJoint(nom)}
	if fichiers.Executable(info.Nom) {
		info.Erreur = "programme ou script : joins-le avec + → Joindre des fichiers"
		return info
	}
	if base64.StdEncoding.DecodedLen(len(base64Contenu)) > contenuJointMax+2 {
		info.Erreur = "trop lourd (20 Mo au plus) : joins-le avec + → Joindre des fichiers"
		return info
	}
	donnees, err := base64.StdEncoding.DecodeString(base64Contenu)
	if err != nil || len(donnees) == 0 {
		info.Erreur = "contenu vide ou illisible"
		return info
	}
	dossier := filepath.Join(a.dossierDonnees(), "captures")
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		info.Erreur = "dossier des captures inaccessible"
		return info
	}
	purgerCaptures(dossier, time.Now())
	var alea [4]byte
	if _, err := rand.Read(alea[:]); err != nil {
		info.Erreur = "entropie indisponible"
		return info
	}
	chemin := filepath.Join(dossier, fmt.Sprintf("%s%s-%x-%s", prefixeJoint,
		time.Now().Format("20060102-150405"), alea, info.Nom))
	if err := os.WriteFile(chemin, donnees, 0o644); err != nil {
		info.Erreur = "enregistrement impossible : " + err.Error()
		return info
	}
	id, err := a.registreFichiers().MarquerVu(chemin)
	if err != nil {
		info.Erreur = err.Error()
		return info
	}
	info.ID, info.Chemin, info.Taille = id, chemin, int64(len(donnees))
	return info
}

// ChoisirFichiers : sélecteur de fichiers Windows (menu « + »). Annuler =
// liste vide. Le dialogue est posé par main (runtime Wails) ; nil = indisponible.
func (a *App) ChoisirFichiers() []InfoFichier {
	if a.dialogueFichiers == nil {
		return []InfoFichier{{Nom: "…", Erreur: "sélecteur de fichiers indisponible"}}
	}
	chemins, err := a.dialogueFichiers()
	if err != nil {
		return []InfoFichier{{Nom: "…", Erreur: "sélecteur de fichiers : " + err.Error()}}
	}
	a.marquerFichiersChoisis(chemins)
	return a.DecrireFichiers(chemins)
}

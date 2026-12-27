package actualites

// Images allégées avant d'être gardées : 1 200 points de large au plus,
// JPEG. Une image de 2 Mo tombe vers 100 à 200 Ko, l'écran l'affiche
// sans à-coup. WebP et GIF (déjà légers ou animés) restent tels quels.

import (
	"bytes"
	"encoding/binary"
	"image"
	"image/draw"
	"image/jpeg"
	"image/png"
)

const (
	largeurImageMax   = 1200
	hauteurImageMax   = 1600
	qualiteImage      = 74
	pixelsImageMax    = 40_000_000 // au-delà, jamais décodée en mémoire
	poidsImageCorrect = 90 << 10
)

// placesCompression : deux images à la fois, le reste de l'appli respire.
var placesCompression = make(chan struct{}, 2)

// alleger rend l'image réduite, ou l'originale si elle est déjà légère,
// illisible, tournée par l'appareil photo ou si on n'y gagne rien.
func alleger(corps []byte, typeImage, extension string) ([]byte, string, string) {
	if typeImage != "image/jpeg" && typeImage != "image/png" {
		return corps, typeImage, extension
	}
	config, _, err := image.DecodeConfig(bytes.NewReader(corps))
	if err != nil || config.Width <= 0 || config.Height <= 0 ||
		config.Width*config.Height > pixelsImageMax {
		return corps, typeImage, extension
	}
	largeur, hauteur := config.Width, config.Height
	if largeur > largeurImageMax {
		largeur, hauteur = largeurImageMax, max(1, hauteur*largeurImageMax/largeur)
	}
	if hauteur > hauteurImageMax {
		largeur, hauteur = max(1, largeur*hauteurImageMax/hauteur), hauteurImageMax
	}
	if largeur == config.Width && len(corps) <= poidsImageCorrect {
		return corps, typeImage, extension
	}
	if typeImage == "image/jpeg" && imageTournee(corps) {
		return corps, typeImage, extension
	}
	placesCompression <- struct{}{}
	defer func() { <-placesCompression }()
	source, _, err := image.Decode(bytes.NewReader(corps))
	if err != nil {
		return corps, typeImage, extension
	}
	reduite := reduire(source, largeur, hauteur)
	var sortie bytes.Buffer
	nouveauType, nouvelleExt := "image/jpeg", ".jpg"
	if reduite.Opaque() {
		err = jpeg.Encode(&sortie, reduite, &jpeg.Options{Quality: qualiteImage})
	} else {
		nouveauType, nouvelleExt = "image/png", ".png"
		err = png.Encode(&sortie, reduite)
	}
	if err != nil || sortie.Len() >= len(corps) {
		return corps, typeImage, extension
	}
	return sortie.Bytes(), nouveauType, nouvelleExt
}

// reduire : moyenne des points couverts (image nette, sans dépendance).
func reduire(source image.Image, largeur, hauteur int) *image.RGBA {
	b := source.Bounds()
	pleine := image.NewRGBA(image.Rect(0, 0, b.Dx(), b.Dy()))
	draw.Draw(pleine, pleine.Bounds(), source, b.Min, draw.Src)
	if largeur == b.Dx() && hauteur == b.Dy() {
		return pleine
	}
	sortie := image.NewRGBA(image.Rect(0, 0, largeur, hauteur))
	for y := 0; y < hauteur; y++ {
		y0 := y * b.Dy() / hauteur
		y1 := max(y0+1, (y+1)*b.Dy()/hauteur)
		for x := 0; x < largeur; x++ {
			x0 := x * b.Dx() / largeur
			x1 := max(x0+1, (x+1)*b.Dx()/largeur)
			var r, v, bl, a, n uint32
			for j := y0; j < y1; j++ {
				ligne := pleine.Pix[j*pleine.Stride+x0*4 : j*pleine.Stride+x1*4]
				for i := 0; i < len(ligne); i += 4 {
					r += uint32(ligne[i])
					v += uint32(ligne[i+1])
					bl += uint32(ligne[i+2])
					a += uint32(ligne[i+3])
					n++
				}
			}
			o := y*sortie.Stride + x*4
			sortie.Pix[o] = uint8(r / n)
			sortie.Pix[o+1] = uint8(v / n)
			sortie.Pix[o+2] = uint8(bl / n)
			sortie.Pix[o+3] = uint8(a / n)
		}
	}
	return sortie
}

// imageTournee : orientation EXIF autre que normale. La refaire la
// perdrait et l'image s'afficherait couchée.
func imageTournee(corps []byte) bool {
	tete := corps[:min(len(corps), 128<<10)]
	i := bytes.Index(tete, []byte("Exif\x00\x00"))
	if i < 0 || len(tete) < i+14 {
		return false
	}
	tiff := tete[i+6:]
	var ordre binary.ByteOrder = binary.LittleEndian
	if tiff[0] == 'M' {
		ordre = binary.BigEndian
	}
	debut := int64(ordre.Uint32(tiff[4:8]))
	if debut+2 > int64(len(tiff)) {
		return false
	}
	nombre := int64(ordre.Uint16(tiff[debut:]))
	for k := int64(0); k < nombre; k++ {
		p := debut + 2 + k*12
		if p+12 > int64(len(tiff)) {
			return false
		}
		if ordre.Uint16(tiff[p:]) == 0x0112 {
			return ordre.Uint16(tiff[p+8:]) > 1
		}
	}
	return false
}

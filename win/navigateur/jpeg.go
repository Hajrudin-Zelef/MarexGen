package navigateur

import "bytes"

// ExtracteurJPEG extrait les images JPEG complètes (FF D8 … FF D9) d'un flux
// MJPEG arrivé par morceaux. Seule la dernière image complète est rendue ;
// un dernier JPEG incomplet reste dans le tampon pour le morceau suivant.
type ExtracteurJPEG struct {
	tampon []byte
}

var (
	marqueurDebut = []byte{0xFF, 0xD8}
	marqueurFin   = []byte{0xFF, 0xD9}
)

func (e *ExtracteurJPEG) Ajouter(morceau []byte) []byte {
	if len(morceau) > 0 {
		e.tampon = append(e.tampon, morceau...)
	}
	var derniere []byte
	pos := 0
	for {
		debut := bytes.Index(e.tampon[pos:], marqueurDebut)
		if debut < 0 {
			// garder un éventuel 0xFF final (début de marqueur coupé)
			if n := len(e.tampon); n > 0 && e.tampon[n-1] == 0xFF {
				e.tampon = append(e.tampon[:0], 0xFF)
			} else {
				e.tampon = e.tampon[:0]
			}
			break
		}
		debut += pos
		fin := bytes.Index(e.tampon[debut+len(marqueurDebut):], marqueurFin)
		if fin < 0 {
			// garder à partir du début du JPEG incomplet
			copie := append([]byte(nil), e.tampon[debut:]...)
			e.tampon = copie[:len(copie)]
			break
		}
		finAbs := debut + len(marqueurDebut) + fin + len(marqueurFin)
		derniere = append([]byte(nil), e.tampon[debut:finAbs]...)
		pos = finAbs
		if pos >= len(e.tampon) {
			e.tampon = e.tampon[:0]
			break
		}
	}
	return derniere
}

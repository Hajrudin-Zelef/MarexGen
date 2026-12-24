package navigateur

import (
	"bytes"
	"testing"
)

var jpegA = []byte{0xFF, 0xD8, 0x01, 0x02, 0xFF, 0xD9}
var jpegB = []byte{0xFF, 0xD8, 0x0A, 0x0B, 0x0C, 0xFF, 0xD9}

func TestExtracteurJPEGCoupesEtColles(t *testing.T) {
	var e ExtracteurJPEG
	// deux JPEG collés, le dernier gagne
	got := e.Ajouter(append(append([]byte{}, jpegA...), jpegB...))
	if !bytes.Equal(got, jpegB) {
		t.Fatalf("dernier JPEG = %x, veux %x", got, jpegB)
	}
	// aucun JPEG complet : rien
	if got := e.Ajouter([]byte{0x00, 0x11, 0x22}); got != nil {
		t.Fatalf("sans JPEG = %x, veux nil", got)
	}
}

func TestExtracteurJPEGDernierIncomplet(t *testing.T) {
	var e ExtracteurJPEG
	if got := e.Ajouter(jpegA[:3]); got != nil {
		t.Fatalf("début coupé = %x, veux nil", got)
	}
	if got := e.Ajouter(append(jpegA[3:], jpegB[:4]...)); !bytes.Equal(got, jpegA) {
		t.Fatalf("JPEG coupé recollé = %x, veux %x", got, jpegA)
	}
	if got := e.Ajouter(jpegB[4:]); !bytes.Equal(got, jpegB) {
		t.Fatalf("dernier incomplet terminé = %x, veux %x", got, jpegB)
	}
	// incomplet final non émis, puis complété plus tard
	var e2 ExtracteurJPEG
	if got := e2.Ajouter(jpegB[:5]); got != nil {
		t.Fatalf("incomplet émis = %x", got)
	}
	if got := e2.Ajouter(jpegB[5:]); !bytes.Equal(got, jpegB) {
		t.Fatalf("complété = %x, veux %x", got, jpegB)
	}
}

package gardien

// Lot 16E, partie A : tests de la lecture bornée de l'en-tête
// Minidump 64 bits : valide, invalide, tronqué.

import (
	"bytes"
	"encoding/binary"
	"errors"
	"testing"
)

// enteteMinidumpDiag : en-tête DUMP_HEADER64 fabriqué pour les tests
// (aucune donnée réelle).
func enteteMinidumpDiag(code uint32, parametres [4]uint64, taille int) []byte {
	brut := make([]byte, taille)
	copy(brut[0:8], "PAGEDU64")
	binary.LittleEndian.PutUint32(brut[8:12], 15) // version majeure
	binary.LittleEndian.PutUint32(brut[12:16], 0) // version mineure
	binary.LittleEndian.PutUint32(brut[48:52], 0x8664)
	binary.LittleEndian.PutUint32(brut[52:56], 8)
	binary.LittleEndian.PutUint32(brut[56:60], code)
	for i, p := range parametres {
		binary.LittleEndian.PutUint64(brut[64+i*8:72+i*8], p)
	}
	return brut
}

func TestDiagMinidumpValide(t *testing.T) {
	parametres := [4]uint64{0x11, 0x22, 0x33, 0x44}
	brut := enteteMinidumpDiag(0x9F, parametres, 4096)
	entete, err := LireEnteteMinidump(bytes.NewReader(brut), int64(len(brut)))
	if err != nil {
		t.Fatal(err)
	}
	if entete.Code != 0x9F || entete.Parametres != parametres {
		t.Fatalf("en-tête lu : %+v", entete)
	}
	// Exactement 96 octets : accepté.
	brut = enteteMinidumpDiag(0x50, parametres, 96)
	if _, err := LireEnteteMinidump(bytes.NewReader(brut), 96); err != nil {
		t.Fatalf("96 octets : %v", err)
	}
}

func TestDiagMinidumpInvalideEtTronque(t *testing.T) {
	parametres := [4]uint64{}
	// Signature 32 bits PAGEDUMP : refusée.
	brut := enteteMinidumpDiag(0x9F, parametres, 4096)
	copy(brut[0:8], "PAGEDUMP")
	if _, err := LireEnteteMinidump(bytes.NewReader(brut), int64(len(brut))); !errors.Is(err, ErrMinidumpSignature) {
		t.Errorf("PAGEDUMP : err = %v", err)
	}
	// Signature absente.
	brut = make([]byte, 4096)
	if _, err := LireEnteteMinidump(bytes.NewReader(brut), 4096); !errors.Is(err, ErrMinidumpSignature) {
		t.Errorf("signature absente : err = %v", err)
	}
	// Tronqué : taille annoncée trop petite.
	brut = enteteMinidumpDiag(0x9F, parametres, 4096)
	if _, err := LireEnteteMinidump(bytes.NewReader(brut), 50); !errors.Is(err, ErrMinidumpTronque) {
		t.Errorf("taille 50 : err = %v", err)
	}
	// Tronqué : fichier réel plus court que la taille annoncée.
	if _, err := LireEnteteMinidump(bytes.NewReader(brut[:40]), 4096); !errors.Is(err, ErrMinidumpTronque) {
		t.Errorf("fichier court : err = %v", err)
	}
	// Lecteur nil.
	if _, err := LireEnteteMinidump(nil, 4096); !errors.Is(err, ErrMinidumpTronque) {
		t.Errorf("lecteur nil : err = %v", err)
	}
}

// lecteurBorneDiag : compte les octets lus, pour prouver la borne.
type lecteurBorneDiag struct {
	brut []byte
	lu   int
}

func (l *lecteurBorneDiag) ReadAt(p []byte, off int64) (int, error) {
	l.lu += len(p)
	return bytes.NewReader(l.brut).ReadAt(p, off)
}

func TestDiagMinidumpLectureBornee(t *testing.T) {
	brut := enteteMinidumpDiag(0x124, [4]uint64{1, 2, 3, 4}, 1<<20)
	lecteur := &lecteurBorneDiag{brut: brut}
	if _, err := LireEnteteMinidump(lecteur, int64(len(brut))); err != nil {
		t.Fatal(err)
	}
	if lecteur.lu > 96 {
		t.Errorf("lecture non bornée : %d octets lus", lecteur.lu)
	}
}

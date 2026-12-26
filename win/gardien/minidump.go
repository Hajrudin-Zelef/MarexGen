package gardien

// Lot 16E, partie A : lecture bornée de l'en-tête d'un fichier de
// plantage 64 bits (Minidump). On lit seulement les 96 premiers
// octets, on vérifie la signature PAGEDU64 et les tailles, et on en
// tire le code d'écran bleu et ses paramètres. Rien d'autre du
// fichier n'est lu : ni nom de pilote, ni chemin, ni mémoire.

import (
	"encoding/binary"
	"errors"
	"fmt"
	"io"
)

// EnteteMinidump : code d'écran bleu et paramètres lus dans
// l'en-tête d'un fichier de plantage 64 bits.
type EnteteMinidump struct {
	Code       uint32
	Parametres [4]uint64
}

// Erreurs de lecture d'en-tête, distinguées pour le dire simplement.
var (
	// ErrMinidumpTronque : fichier trop petit pour contenir l'en-tête.
	ErrMinidumpTronque = errors.New("fichier de plantage tronqué")
	// ErrMinidumpSignature : signature absente ou fichier 32 bits
	// (PAGEDUMP) : on ne lit pas ce format.
	ErrMinidumpSignature = errors.New("fichier de plantage non reconnu")
)

// tailleEnteteMinidump : octets lus au maximum. Dans DUMP_HEADER64,
// le code d'écran bleu est à l'offset 56 et ses quatre paramètres
// 64 bits aux offsets 64, 72, 80 et 88.
const tailleEnteteMinidump = 96

// LireEnteteMinidump : lit seulement l'en-tête borné d'un fichier de
// plantage 64 bits. taille est la taille du fichier annoncée par le
// système ; elle est contrôlée avant toute lecture, et la lecture
// ne dépasse jamais 96 octets, quelle que soit la taille réelle.
func LireEnteteMinidump(r io.ReaderAt, taille int64) (EnteteMinidump, error) {
	if r == nil || taille < tailleEnteteMinidump {
		return EnteteMinidump{}, ErrMinidumpTronque
	}
	entete := make([]byte, tailleEnteteMinidump)
	n, err := r.ReadAt(entete, 0)
	if n < tailleEnteteMinidump {
		if err != nil && !errors.Is(err, io.EOF) {
			return EnteteMinidump{}, fmt.Errorf("lecture de l'en-tête du fichier de plantage : %w", err)
		}
		return EnteteMinidump{}, ErrMinidumpTronque
	}
	if string(entete[0:8]) != "PAGEDU64" {
		return EnteteMinidump{}, ErrMinidumpSignature
	}
	sortie := EnteteMinidump{Code: binary.LittleEndian.Uint32(entete[56:60])}
	for i := 0; i < 4; i++ {
		debut := 64 + i*8
		sortie.Parametres[i] = binary.LittleEndian.Uint64(entete[debut : debut+8])
	}
	return sortie, nil
}

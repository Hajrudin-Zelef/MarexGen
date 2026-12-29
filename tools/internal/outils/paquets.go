package outils

import (
	"archive/tar"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path"
	"path/filepath"
	"strings"

	"github.com/klauspost/compress/zstd"
)

// Format des paquets collés à la fin de l'exe (pied de fichier maison) :
//
//	[paquet zstd de l'outil 1][paquet zstd de l'outil 2]…[index JSON]
//	[longueur de l'index : uint64 petit-boutiste][magie]
//
// Chaque paquet est une archive tar compressée en zstd : le contenu
// décompressé de l'outil (pour Hex, son installateur stocké tel quel).
// L'index donne, par outil : début et taille du paquet dans le fichier,
// empreinte SHA-256 du paquet compressé et empreinte du fichier de
// l'éditeur. Rien n'est écrit sur le disque avant que l'empreinte du
// paquet ait été contrôlée.
const MagiePaquets = "MAREXGEN-TOOLS-PAQUETS-v1"

// EntreeIndex : un paquet dans l'index collé à l'exe.
type EntreeIndex struct {
	ID           string `json:"id"`
	Version      string `json:"version"`
	Debut        int64  `json:"debut"`  // position absolue dans le fichier
	Taille       int64  `json:"taille"` // taille compressée
	SHA256       string `json:"sha256"` // empreinte du paquet compressé
	SHA256Source string `json:"sha256Source"`
	Place        int64  `json:"place"` // taille une fois installé
}

// IndexPaquets : l'index JSON du pied de fichier.
type IndexPaquets struct {
	Version int           `json:"version"`
	Paquets []EntreeIndex `json:"paquets"`
}

// PaquetAColler : un paquet prêt à coller (voir cmd/paquets).
type PaquetAColler struct {
	ID           string
	Version      string
	SHA256Source string
	Chemin       string // fichier .tar.zst sur le disque de fabrication
	Place        int64  // taille une fois installé
}

// CollerPaquets écrit dans sortie le contenu de exe suivi des paquets, de
// l'index et de la magie. Si exe porte déjà des paquets, ils sont d'abord
// retirés : la fabrication est relançable sur son propre résultat.
func CollerPaquets(exe, sortie string, paquets []PaquetAColler) (IndexPaquets, error) {
	base, err := tailleSansPaquets(exe)
	if err != nil {
		return IndexPaquets{}, err
	}
	entree, err := os.Open(exe)
	if err != nil {
		return IndexPaquets{}, err
	}
	defer entree.Close()

	tmp := sortie + ".tmp"
	sor, err := os.Create(tmp)
	if err != nil {
		return IndexPaquets{}, err
	}
	defer os.Remove(tmp)
	if _, err := io.CopyN(sor, entree, base); err != nil {
		sor.Close()
		return IndexPaquets{}, err
	}
	position := base
	index := IndexPaquets{Version: 1}
	for _, p := range paquets {
		f, err := os.Open(p.Chemin)
		if err != nil {
			sor.Close()
			return IndexPaquets{}, err
		}
		h := sha256.New()
		n, err := io.Copy(io.MultiWriter(sor, h), f)
		f.Close()
		if err != nil {
			sor.Close()
			return IndexPaquets{}, err
		}
		index.Paquets = append(index.Paquets, EntreeIndex{
			ID: p.ID, Version: p.Version, Debut: position, Taille: n,
			SHA256: hex.EncodeToString(h.Sum(nil)), SHA256Source: p.SHA256Source, Place: p.Place,
		})
		position += n
	}
	brut, err := json.Marshal(index)
	if err != nil {
		sor.Close()
		return IndexPaquets{}, err
	}
	if _, err := sor.Write(brut); err != nil {
		sor.Close()
		return IndexPaquets{}, err
	}
	var longueur [8]byte
	binary.LittleEndian.PutUint64(longueur[:], uint64(len(brut)))
	if _, err := sor.Write(longueur[:]); err != nil {
		sor.Close()
		return IndexPaquets{}, err
	}
	if _, err := sor.WriteString(MagiePaquets); err != nil {
		sor.Close()
		return IndexPaquets{}, err
	}
	if err := sor.Close(); err != nil {
		return IndexPaquets{}, err
	}
	if err := os.Rename(tmp, sortie); err != nil {
		return IndexPaquets{}, err
	}
	return index, nil
}

// tailleSansPaquets : taille du fichier sans son pied de paquets éventuel.
func tailleSansPaquets(chemin string) (int64, error) {
	info, err := os.Stat(chemin)
	if err != nil {
		return 0, err
	}
	index, debutIndex, ok, err := lireIndex(chemin)
	if err != nil || !ok {
		return info.Size(), err
	}
	debut := debutIndex
	for _, p := range index.Paquets {
		if p.Debut < debut {
			debut = p.Debut
		}
	}
	return debut, nil
}

// lireIndex lit le pied de fichier. ok=false : pas de paquets collés.
func lireIndex(chemin string) (IndexPaquets, int64, bool, error) {
	f, err := os.Open(chemin)
	if err != nil {
		return IndexPaquets{}, 0, false, err
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil {
		return IndexPaquets{}, 0, false, err
	}
	pied := int64(len(MagiePaquets)) + 8
	if info.Size() < pied {
		return IndexPaquets{}, 0, false, nil
	}
	queue := make([]byte, pied)
	if _, err := f.ReadAt(queue, info.Size()-pied); err != nil {
		return IndexPaquets{}, 0, false, err
	}
	if string(queue[8:]) != MagiePaquets {
		return IndexPaquets{}, 0, false, nil
	}
	longueur := binary.LittleEndian.Uint64(queue[:8])
	if longueur == 0 || longueur > 10<<20 || int64(longueur) > info.Size()-pied {
		return IndexPaquets{}, 0, false, fmt.Errorf("index des paquets abîmé")
	}
	debutIndex := info.Size() - pied - int64(longueur)
	brut := make([]byte, longueur)
	if _, err := f.ReadAt(brut, debutIndex); err != nil {
		return IndexPaquets{}, 0, false, err
	}
	var index IndexPaquets
	if err := json.Unmarshal(brut, &index); err != nil {
		return IndexPaquets{}, 0, false, fmt.Errorf("index des paquets illisible : %w", err)
	}
	for _, p := range index.Paquets {
		if p.Debut < 0 || p.Taille <= 0 || p.Debut+p.Taille > debutIndex {
			return IndexPaquets{}, 0, false, fmt.Errorf("index des paquets abîmé (outil %q)", p.ID)
		}
	}
	return index, debutIndex, true, nil
}

// SourcePaquets : d'où viennent les paquets (l'exe lui-même en vrai,
// un fichier fabriqué dans les tests).
type SourcePaquets interface {
	// Entree renvoie l'entrée d'index d'un outil.
	Entree(id string) (EntreeIndex, bool)
	// Ouvrir donne les octets compressés du paquet, sans contrôle.
	Ouvrir(e EntreeIndex) (io.ReadCloser, error)
}

// PaquetsFichier : les paquets collés à un fichier (l'exe en cours).
type PaquetsFichier struct {
	Chemin string
	Index  IndexPaquets
}

// OuvrirPaquets lit l'index collé au fichier. Sans paquets : erreur claire.
func OuvrirPaquets(chemin string) (*PaquetsFichier, error) {
	index, _, ok, err := lireIndex(chemin)
	if err != nil {
		return nil, err
	}
	if !ok {
		return nil, fmt.Errorf("aucun paquet collé à ce fichier")
	}
	return &PaquetsFichier{Chemin: chemin, Index: index}, nil
}

func (p *PaquetsFichier) Entree(id string) (EntreeIndex, bool) {
	for _, e := range p.Index.Paquets {
		if e.ID == id {
			return e, true
		}
	}
	return EntreeIndex{}, false
}

func (p *PaquetsFichier) Ouvrir(e EntreeIndex) (io.ReadCloser, error) {
	f, err := os.Open(p.Chemin)
	if err != nil {
		return nil, err
	}
	return &lecteurSection{f: f, r: io.NewSectionReader(f, e.Debut, e.Taille)}, nil
}

type lecteurSection struct {
	f *os.File
	r *io.SectionReader
}

func (l *lecteurSection) Read(b []byte) (int, error) { return l.r.Read(b) }
func (l *lecteurSection) Close() error               { return l.f.Close() }

// VerifierPaquet contrôle l'empreinte du paquet compressé, sans rien écrire.
func VerifierPaquet(source SourcePaquets, e EntreeIndex) error {
	return verifierPaquetSuivi(source, e, nil)
}

// verifierPaquetSuivi : même contrôle ; progression (peut être nil) reçoit
// les octets compressés lus, pour un pourcentage réel pendant la lecture.
func verifierPaquetSuivi(source SourcePaquets, e EntreeIndex, progression func(lus int64)) error {
	r, err := source.Ouvrir(e)
	if err != nil {
		return err
	}
	defer r.Close()
	var lecteur io.Reader = r
	if progression != nil {
		lecteur = &lecteurCompte{r: r, vu: progression}
	}
	h := sha256.New()
	if _, err := io.Copy(h, lecteur); err != nil {
		return err
	}
	if hex.EncodeToString(h.Sum(nil)) != e.SHA256 {
		return fmt.Errorf("paquet modifié ou abîmé (outil %q)", e.ID)
	}
	return nil
}

// NouveauCompresseur : zstd au niveau le plus fort, longue fenêtre.
func NouveauCompresseur(w io.Writer) (*zstd.Encoder, error) {
	return zstd.NewWriter(w,
		zstd.WithEncoderLevel(zstd.SpeedBestCompression),
		zstd.WithWindowSize(64<<20),
		zstd.WithEncoderConcurrency(1),
	)
}

// NouveauDecompresseur : zstd, fenêtre large acceptée.
func NouveauDecompresseur(r io.Reader) (*zstd.Decoder, error) {
	return zstd.NewReader(r,
		zstd.WithDecoderMaxWindow(256<<20),
		zstd.WithDecoderConcurrency(1),
	)
}

// PlacePaquet : octets une fois le paquet (tar.zst) décompressé.
func PlacePaquet(chemin string) (int64, error) {
	f, err := os.Open(chemin)
	if err != nil {
		return 0, err
	}
	defer f.Close()
	dec, err := NouveauDecompresseur(f)
	if err != nil {
		return 0, err
	}
	defer dec.Close()
	var total int64
	for tr := tar.NewReader(dec); ; {
		entete, err := tr.Next()
		if err == io.EOF {
			return total, nil
		}
		if err != nil {
			return 0, err
		}
		total += entete.Size
	}
}

// CheminSur contrôle un chemin d'archive : relatif, sans « .. », sans
// lecteur ni antislash. Renvoie le chemin nettoyé (séparateurs « / »).
func CheminSur(nom string) (string, error) {
	if nom == "" {
		return "", fmt.Errorf("chemin vide dans le paquet")
	}
	if strings.Contains(nom, "\\") {
		return "", fmt.Errorf("chemin refusé dans le paquet : %q", nom)
	}
	if path.IsAbs(nom) || filepath.IsAbs(nom) || (len(nom) >= 2 && nom[1] == ':') {
		return "", fmt.Errorf("chemin absolu refusé dans le paquet : %q", nom)
	}
	propre := path.Clean(nom)
	if propre == ".." || strings.HasPrefix(propre, "../") {
		return "", fmt.Errorf("chemin refusé dans le paquet : %q", nom)
	}
	return propre, nil
}

// ExtrairePaquet décompresse le paquet (tar.zst) dans dossier, qui doit
// déjà exister et être vide ou neuf. Chemins contrôlés un par un : jamais
// de « .. », de chemin absolu, de lien symbolique ou de lien dur.
// progression (peut être nil) reçoit les octets compressés lus.
func ExtrairePaquet(source SourcePaquets, e EntreeIndex, dossier string, progression func(lus int64)) error {
	r, err := source.Ouvrir(e)
	if err != nil {
		return err
	}
	defer r.Close()
	var lecteur io.Reader = r
	if progression != nil {
		lecteur = &lecteurCompte{r: r, vu: progression}
	}
	dec, err := NouveauDecompresseur(lecteur)
	if err != nil {
		return err
	}
	defer dec.Close()
	return ExtraireTar(dec, dossier)
}

type lecteurCompte struct {
	r  io.Reader
	lu int64
	vu func(lus int64)
}

func (l *lecteurCompte) Read(b []byte) (int, error) {
	n, err := l.r.Read(b)
	l.lu += int64(n)
	if n > 0 {
		l.vu(l.lu)
	}
	return n, err
}

// ExtraireTar extrait une archive tar déjà décompressée, chemins contrôlés.
func ExtraireTar(r io.Reader, dossier string) error {
	tr := tar.NewReader(r)
	for {
		entete, err := tr.Next()
		if err == io.EOF {
			return nil
		}
		if err != nil {
			return err
		}
		propre, err := CheminSur(entete.Name)
		if err != nil {
			return err
		}
		if propre == "." {
			continue
		}
		cible := filepath.Join(dossier, filepath.FromSlash(propre))
		// Ceinture et bretelles : la cible reste sous le dossier.
		rel, err := filepath.Rel(dossier, cible)
		if err != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
			return fmt.Errorf("chemin refusé dans le paquet : %q", entete.Name)
		}
		switch entete.Typeflag {
		case tar.TypeDir:
			if err := os.MkdirAll(cible, 0o755); err != nil {
				return err
			}
		case tar.TypeReg:
			if err := os.MkdirAll(filepath.Dir(cible), 0o755); err != nil {
				return err
			}
			mode := os.FileMode(entete.Mode) & 0o777
			if mode == 0 {
				mode = 0o644
			}
			f, err := os.OpenFile(cible, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, mode)
			if err != nil {
				return err
			}
			if _, err := io.Copy(f, tr); err != nil {
				f.Close()
				return err
			}
			if err := f.Close(); err != nil {
				return err
			}
		default:
			// Liens symboliques, liens durs, périphériques… : refusés.
			return fmt.Errorf("lien refusé dans le paquet : %q", entete.Name)
		}
	}
}

// Commande paquets : fabrication des paquets collés à MarexGen-Tools.exe.
//
//	paquets compresser -catalogue outils.json -id vlc -entree vlc.zip -sortie vlc.tar.zst
//	paquets coller -catalogue outils.json -exe MarexGen-Tools.exe -sortie final.exe -paquet vlc=vlc.tar.zst …
//	paquets verifier -exe final.exe [-catalogue outils.json]
//
// compresser transforme le fichier de l'éditeur (zip, tgz, ou l'installateur
// Hex stocké tel quel) en archive tar.zst : dossier racine unique retiré
// (sauf Hex), LICENCE.txt ajouté à la racine, liens refusés.
// coller ajoute les paquets, l'index et la magie à la fin de l'exe
// (format documenté dans internal/outils/paquets.go) ; relançable.
// verifier relit l'index et contrôle chaque empreinte.
package main

import (
	"archive/tar"
	"archive/zip"
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"encoding/hex"
	"flag"
	"fmt"
	"io"
	"os"
	"path"
	"sort"
	"strings"
	"time"

	"marexgen/tools/internal/outils"
)

func main() {
	if len(os.Args) < 2 {
		usage()
		os.Exit(2)
	}
	var err error
	switch os.Args[1] {
	case "compresser":
		err = compresser(os.Args[2:])
	case "coller":
		err = coller(os.Args[2:])
	case "verifier":
		err = verifier(os.Args[2:])
	default:
		usage()
		os.Exit(2)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "ERREUR :", err)
		os.Exit(1)
	}
}

func usage() {
	fmt.Fprintln(os.Stderr, "usage : paquets compresser|coller|verifier … (voir l'en-tête du fichier)")
}

func chargerCatalogue(chemin string) ([]outils.Outil, error) {
	brut, err := os.ReadFile(chemin)
	if err != nil {
		return nil, err
	}
	return outils.ChargerCatalogue(brut)
}

// fichier : un fichier à mettre dans le tar.
type fichier struct {
	nom     string // chemin dans l'archive, séparateurs « / »
	mode    int64
	modifie time.Time
	ouvrir  func() (io.ReadCloser, error)
	taille  int64
}

func compresser(args []string) error {
	fs := flag.NewFlagSet("compresser", flag.ContinueOnError)
	catalogue := fs.String("catalogue", "outils.json", "chemin du catalogue")
	id := fs.String("id", "", "identifiant de l'outil")
	entree := fs.String("entree", "", "fichier téléchargé chez l'éditeur")
	sortie := fs.String("sortie", "", "paquet .tar.zst à écrire")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *id == "" || *entree == "" || *sortie == "" {
		return fmt.Errorf("-id, -entree et -sortie sont obligatoires")
	}
	outilsCatalogue, err := chargerCatalogue(*catalogue)
	if err != nil {
		return err
	}
	o, ok := outils.Trouver(outilsCatalogue, *id)
	if !ok {
		return fmt.Errorf("outil inconnu dans le catalogue : %q", *id)
	}
	// L'empreinte du fichier de l'éditeur est contrôlée ici aussi :
	// jamais de paquet fabriqué depuis un fichier différent du catalogue.
	empreinte, err := empreinteFichier(*entree)
	if err != nil {
		return err
	}
	if empreinte != o.SHA256 {
		return fmt.Errorf("%s : empreinte différente du catalogue (%s au lieu de %s), paquet refusé",
			o.Nom, empreinte, o.SHA256)
	}

	var fichiers []fichier
	switch {
	case o.Installateur:
		// Hex : l'installateur officiel, stocké tel quel.
		info, err := os.Stat(*entree)
		if err != nil {
			return err
		}
		chemin := *entree
		fichiers = append(fichiers, fichier{
			nom: path.Base(strings.ReplaceAll(chemin, "\\", "/")), mode: 0o755,
			modifie: info.ModTime(), taille: info.Size(),
			ouvrir: func() (io.ReadCloser, error) { return os.Open(chemin) },
		})
	case strings.HasSuffix(strings.ToLower(*entree), ".zip"):
		fichiers, err = lireZip(*entree)
	case strings.HasSuffix(strings.ToLower(*entree), ".tgz"),
		strings.HasSuffix(strings.ToLower(*entree), ".tar.gz"):
		fichiers, err = lireTgz(*entree)
	default:
		return fmt.Errorf("forme inconnue pour %s : %s", o.Nom, *entree)
	}
	if err != nil {
		return err
	}
	if !o.Installateur {
		fichiers = retirerRacineUnique(fichiers, o.Programme)
	}
	// Licence copiée à côté de l'outil (section 4 du brief).
	nomLicence := "LICENCE.txt"
	for _, f := range fichiers {
		if strings.EqualFold(f.nom, nomLicence) {
			nomLicence = "LICENCE-MAREXGEN-TOOLS.txt"
		}
	}
	texte := outils.TexteLicence(o)
	fichiers = append(fichiers, fichier{
		nom: nomLicence, mode: 0o644, modifie: time.Unix(0, 0), taille: int64(len(texte)),
		ouvrir: func() (io.ReadCloser, error) { return io.NopCloser(strings.NewReader(texte)), nil },
	})
	sort.Slice(fichiers, func(i, j int) bool { return fichiers[i].nom < fichiers[j].nom })

	tmp := *sortie + ".tmp"
	sor, err := os.Create(tmp)
	if err != nil {
		return err
	}
	defer os.Remove(tmp)
	compteur := &compteurOctets{w: sor}
	encodeur, err := outils.NouveauCompresseur(compteur)
	if err != nil {
		sor.Close()
		return err
	}
	tw := tar.NewWriter(encodeur)
	var brut int64
	for _, f := range fichiers {
		propre, err := outils.CheminSur(f.nom)
		if err != nil {
			sor.Close()
			return err
		}
		entete := &tar.Header{
			Name: propre, Mode: f.mode, Size: f.taille,
			ModTime: f.modifie, Typeflag: tar.TypeReg, Format: tar.FormatPAX,
		}
		if err := tw.WriteHeader(entete); err != nil {
			sor.Close()
			return err
		}
		r, err := f.ouvrir()
		if err != nil {
			sor.Close()
			return err
		}
		n, err := io.Copy(tw, r)
		r.Close()
		if err != nil {
			sor.Close()
			return err
		}
		brut += n
	}
	if err := tw.Close(); err != nil {
		sor.Close()
		return err
	}
	if err := encodeur.Close(); err != nil {
		sor.Close()
		return err
	}
	if err := sor.Close(); err != nil {
		return err
	}
	if err := os.Rename(tmp, *sortie); err != nil {
		return err
	}
	fmt.Printf("%s %s : %d fichiers, %d octets -> %d octets compresses\n",
		o.Nom, o.Version, len(fichiers), brut, compteur.n)
	return nil
}

type compteurOctets struct {
	w io.Writer
	n int64
}

func (c *compteurOctets) Write(b []byte) (int, error) {
	n, err := c.w.Write(b)
	c.n += int64(n)
	return n, err
}

func lireZip(chemin string) ([]fichier, error) {
	r, err := zip.OpenReader(chemin)
	if err != nil {
		return nil, err
	}
	// Les lecteurs gardent r ouvert via la fermeture différée du processus :
	// compresser consomme tout avant de sortir.
	var fichiers []fichier
	for _, f := range r.File {
		if f.FileInfo().IsDir() {
			continue
		}
		if f.Mode()&os.ModeSymlink != 0 {
			return nil, fmt.Errorf("lien refusé dans l'archive : %q", f.Name)
		}
		entree := f
		mode := int64(entree.Mode().Perm())
		if mode == 0 {
			mode = 0o644
		}
		fichiers = append(fichiers, fichier{
			nom: entree.Name, mode: mode, modifie: entree.Modified,
			taille: int64(entree.UncompressedSize64),
			ouvrir: func() (io.ReadCloser, error) { return entree.Open() },
		})
	}
	return fichiers, nil
}

func lireTgz(chemin string) ([]fichier, error) {
	// Le tgz de Browse est petit : on charge les fichiers en mémoire pour
	// pouvoir trier et retirer le dossier racine avant d'écrire le tar.
	f, err := os.Open(chemin)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	gz, err := gzip.NewReader(f)
	if err != nil {
		return nil, err
	}
	tr := tar.NewReader(gz)
	var fichiers []fichier
	for {
		entete, err := tr.Next()
		if err == io.EOF {
			break
		}
		if err != nil {
			return nil, err
		}
		switch entete.Typeflag {
		case tar.TypeDir:
			continue
		case tar.TypeReg:
		default:
			return nil, fmt.Errorf("lien refusé dans l'archive : %q", entete.Name)
		}
		contenu, err := io.ReadAll(tr)
		if err != nil {
			return nil, err
		}
		mode := entete.Mode & 0o777
		if mode == 0 {
			mode = 0o644
		}
		fichiers = append(fichiers, fichier{
			nom: entete.Name, mode: mode, modifie: entete.ModTime,
			taille: int64(len(contenu)),
			ouvrir: func() (io.ReadCloser, error) {
				return io.NopCloser(bytes.NewReader(contenu)), nil
			},
		})
	}
	return fichiers, nil
}

// retirerRacineUnique retire le dossier racine quand tous les fichiers sont
// dedans (vlc-3.0.24\…, package\… de Browse, ffmpeg-…\bin\…), sauf si le
// programme est déjà à la racine.
func retirerRacineUnique(fichiers []fichier, programme string) []fichier {
	if len(fichiers) == 0 {
		return fichiers
	}
	racine := ""
	for _, f := range fichiers {
		nom := strings.TrimPrefix(f.nom, "./")
		parties := strings.SplitN(nom, "/", 2)
		if len(parties) < 2 {
			return fichiers // un fichier à la racine : on ne retire rien
		}
		if racine == "" {
			racine = parties[0]
		} else if parties[0] != racine {
			return fichiers
		}
	}
	if strings.EqualFold(racine, programme) {
		return fichiers
	}
	sortie := make([]fichier, 0, len(fichiers))
	for _, f := range fichiers {
		f.nom = strings.TrimPrefix(strings.TrimPrefix(f.nom, "./"), racine+"/")
		sortie = append(sortie, f)
	}
	return sortie
}

type listePaquets []string

func (l *listePaquets) String() string { return strings.Join(*l, ",") }
func (l *listePaquets) Set(v string) error {
	*l = append(*l, v)
	return nil
}

func coller(args []string) error {
	fs := flag.NewFlagSet("coller", flag.ContinueOnError)
	catalogue := fs.String("catalogue", "outils.json", "chemin du catalogue")
	exe := fs.String("exe", "", "exe sans paquets")
	sortie := fs.String("sortie", "", "exe final")
	var paquets listePaquets
	fs.Var(&paquets, "paquet", "id=chemin du paquet .tar.zst (répétable)")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *exe == "" || *sortie == "" || len(paquets) == 0 {
		return fmt.Errorf("-exe, -sortie et au moins un -paquet sont obligatoires")
	}
	outilsCatalogue, err := chargerCatalogue(*catalogue)
	if err != nil {
		return err
	}
	var aColler []outils.PaquetAColler
	for _, p := range paquets {
		id, chemin, ok := strings.Cut(p, "=")
		if !ok {
			return fmt.Errorf("-paquet doit être id=chemin : %q", p)
		}
		o, ok := outils.Trouver(outilsCatalogue, id)
		if !ok {
			return fmt.Errorf("outil inconnu dans le catalogue : %q", id)
		}
		place, err := outils.PlacePaquet(chemin)
		if err != nil {
			return fmt.Errorf("%s : paquet illisible : %w", o.Nom, err)
		}
		aColler = append(aColler, outils.PaquetAColler{
			ID: o.ID, Version: o.Version, SHA256Source: o.SHA256, Chemin: chemin, Place: place,
		})
	}
	// Ordre du catalogue, pour un fichier final stable.
	ordre := map[string]int{}
	for i, o := range outilsCatalogue {
		ordre[o.ID] = i
	}
	sort.Slice(aColler, func(i, j int) bool { return ordre[aColler[i].ID] < ordre[aColler[j].ID] })
	index, err := outils.CollerPaquets(*exe, *sortie, aColler)
	if err != nil {
		return err
	}
	for _, e := range index.Paquets {
		fmt.Printf("%s %s : paquet de %d octets a la position %d\n", e.ID, e.Version, e.Taille, e.Debut)
	}
	info, err := os.Stat(*sortie)
	if err == nil {
		fmt.Printf("exe final : %d octets\n", info.Size())
	}
	return nil
}

func verifier(args []string) error {
	fs := flag.NewFlagSet("verifier", flag.ContinueOnError)
	exe := fs.String("exe", "", "exe avec paquets collés")
	catalogue := fs.String("catalogue", "", "catalogue à comparer (facultatif)")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *exe == "" {
		return fmt.Errorf("-exe est obligatoire")
	}
	paquets, err := outils.OuvrirPaquets(*exe)
	if err != nil {
		return err
	}
	var outilsCatalogue []outils.Outil
	if *catalogue != "" {
		outilsCatalogue, err = chargerCatalogue(*catalogue)
		if err != nil {
			return err
		}
	}
	for _, e := range paquets.Index.Paquets {
		if err := outils.VerifierPaquet(paquets, e); err != nil {
			return err
		}
		if outilsCatalogue != nil {
			o, ok := outils.Trouver(outilsCatalogue, e.ID)
			if !ok {
				return fmt.Errorf("paquet inconnu au catalogue : %q", e.ID)
			}
			if e.SHA256Source != o.SHA256 || e.Version != o.Version {
				return fmt.Errorf("%s : le paquet ne correspond pas au catalogue", o.Nom)
			}
		}
		fmt.Printf("%s %s : %d octets, empreinte OK\n", e.ID, e.Version, e.Taille)
	}
	fmt.Printf("%d paquet(s) vérifié(s)\n", len(paquets.Index.Paquets))
	return nil
}

func empreinteFichier(chemin string) (string, error) {
	f, err := os.Open(chemin)
	if err != nil {
		return "", err
	}
	defer f.Close()
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return "", err
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

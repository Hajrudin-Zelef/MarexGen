package fichiers

import (
	"errors"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

// Lot 14m : partage en fichier Markdown. Contenu limité à 5 Mo, nom proposé
// nettoyé pour Windows, écriture uniquement au chemin rendu par la fenêtre
// d'enregistrement (jamais un chemin venu du frontend).
const MaxPartageOctets = 5 * 1024 * 1024
const longueurMaxNomPartage = 80

var reNomInterdit = regexp.MustCompile(`[<>:"/\\|?*\x00-\x1f]`)

var nomsReservesWindows = map[string]bool{
	"CON": true, "PRN": true, "AUX": true, "NUL": true, "CLOCK$": true,
	"COM1": true, "COM2": true, "COM3": true, "COM4": true, "COM5": true,
	"COM6": true, "COM7": true, "COM8": true, "COM9": true,
	"LPT1": true, "LPT2": true, "LPT3": true, "LPT4": true, "LPT5": true,
	"LPT6": true, "LPT7": true, "LPT8": true, "LPT9": true,
}

func estNomReserveWindows(nom string) bool {
	n := strings.ToUpper(strings.TrimRight(strings.TrimSpace(nom), ". "))
	if i := strings.IndexByte(n, '.'); i >= 0 {
		n = n[:i]
	}
	return nomsReservesWindows[n]
}

// NomFichierPartage : nom proposé tiré de la demande, nettoyé pour Windows
// (caractères interdits, noms réservés CON/NUL, longueur), extension .md.
func NomFichierPartage(demande string) string {
	base := strings.TrimSpace(demande)
	if i := strings.IndexAny(base, "\r\n"); i >= 0 {
		base = base[:i]
	}
	base = strings.ReplaceAll(base, "\t", " ")
	base = reNomInterdit.ReplaceAllString(base, " ")
	base = strings.Join(strings.Fields(base), " ")
	base = strings.TrimRight(base, ". ")
	if runes := []rune(base); len(runes) > longueurMaxNomPartage {
		base = strings.TrimRight(string(runes[:longueurMaxNomPartage]), ". ")
	}
	if base == "" {
		base = "reponse"
	}
	if estNomReserveWindows(base) {
		base = "reponse " + base
	}
	if !strings.HasSuffix(strings.ToLower(base), ".md") {
		base += ".md"
	}
	return base
}

// EcrirePartage : écrit le Markdown au chemin retourné par le dialogue Go
// (temporaire du même dossier puis renommage ; jamais un chemin frontend).
func EcrirePartage(dest string, contenu []byte) error {
	if strings.TrimSpace(dest) == "" {
		return errors.New("destination vide")
	}
	if len(contenu) > MaxPartageOctets {
		return errors.New("contenu trop volumineux (5 Mo max)")
	}
	abs, err := filepath.Abs(filepath.Clean(dest))
	if err != nil {
		return err
	}
	dossier := filepath.Dir(abs)
	tmp, err := os.CreateTemp(dossier, ".marexgen-partage-*")
	if err != nil {
		return err
	}
	nomTmp := tmp.Name()
	succes := false
	defer func() {
		if !succes {
			_ = tmp.Close()
			_ = os.Remove(nomTmp)
		}
	}()
	if _, err := tmp.Write(contenu); err != nil {
		return err
	}
	if err := tmp.Sync(); err != nil {
		return err
	}
	if err := tmp.Close(); err != nil {
		return err
	}
	if err := os.Rename(nomTmp, abs); err != nil {
		return err
	}
	succes = true
	return nil
}

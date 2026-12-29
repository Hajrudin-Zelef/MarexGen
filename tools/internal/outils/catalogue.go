// Package outils : logique métier de MarexGen-Tools (lot 19-2, partie A).
//
// Tout est testable hors Windows : les accès au système (place libre,
// lancement de programme, détection d'un outil déjà présent) passent par
// des interfaces ou des fonctions injectables du Service. Les implémentations
// Windows vivent dans les fichiers _windows.go, avec des stubs ailleurs.
package outils

import (
	"embed"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// Outil : une entrée du catalogue (tools/outils.json, embarqué dans l'appli).
type Outil struct {
	ID      string `json:"id"`
	Nom     string `json:"nom"`
	Version string `json:"version"`
	Adresse string `json:"adresse"` // adresse officielle de l'éditeur
	SHA256  string `json:"sha256"`  // empreinte du fichier téléchargé chez l'éditeur
	Licence string `json:"licence"`
	Editeur string `json:"editeur"` // qui fait le programme (page « Licences »)
	Source  string `json:"source"`  // adresse du code source (logiciels GPL), sinon vide
	// EnClair : résumé fidèle de la licence en 2 ou 3 lignes, pour la page
	// « Licences ». Seul le texte officiel (licences/<id>.txt) compte.
	EnClair   string `json:"en_clair"`
	Programme string `json:"programme"`
	Dossier   string `json:"dossier"` // sous C:\Outils ; vide si Emplacement
	// Emplacement : place normale choisie par l'éditeur (Hex, Browse), qui
	// se mettent à jour seuls à cet endroit précis.
	Emplacement  string `json:"emplacement"`
	Coche        bool   `json:"coche"` // coché dans « Tout installer »
	Usage        string `json:"usage"` // une phrase simple, sans mot technique
	Place        int64  `json:"place"` // taille du fichier de l'éditeur, en octets
	Installateur bool   `json:"installateur"`
	Remarque     string `json:"remarque"`
}

type catalogueJSON struct {
	Outils []Outil `json:"outils"`
}

// ChargerCatalogue lit et contrôle le catalogue embarqué.
func ChargerCatalogue(brut []byte) ([]Outil, error) {
	var c catalogueJSON
	if err := json.Unmarshal(brut, &c); err != nil {
		return nil, fmt.Errorf("catalogue illisible : %w", err)
	}
	if len(c.Outils) == 0 {
		return nil, fmt.Errorf("catalogue vide")
	}
	vus := map[string]bool{}
	for _, o := range c.Outils {
		if o.ID == "" || o.Nom == "" || o.Programme == "" || o.Version == "" {
			return nil, fmt.Errorf("catalogue : outil incomplet (%q)", o.ID)
		}
		if strings.TrimSpace(o.Editeur) == "" || strings.TrimSpace(o.EnClair) == "" {
			return nil, fmt.Errorf("catalogue : éditeur ou résumé de licence manquant pour %q", o.ID)
		}
		if vus[o.ID] {
			return nil, fmt.Errorf("catalogue : identifiant en double %q", o.ID)
		}
		vus[o.ID] = true
		if len(o.SHA256) != 64 || strings.ToLower(o.SHA256) != o.SHA256 {
			return nil, fmt.Errorf("catalogue : empreinte invalide pour %q", o.ID)
		}
		if !strings.HasPrefix(o.Adresse, "https://") {
			return nil, fmt.Errorf("catalogue : adresse non sûre pour %q", o.ID)
		}
		if (o.Dossier == "") == (o.Emplacement == "") {
			return nil, fmt.Errorf("catalogue : dossier manquant pour %q", o.ID)
		}
	}
	return c.Outils, nil
}

// CheminNormal : l'emplacement de l'éditeur, variables remplacées, ou "".
func (o Outil) CheminNormal() string {
	chemin := o.Emplacement
	for _, variable := range []string{"APPDATA", "USERPROFILE"} {
		if !strings.Contains(chemin, "%"+variable+"%") {
			continue
		}
		valeur := os.Getenv(variable)
		if valeur == "" {
			return ""
		}
		chemin = strings.ReplaceAll(chemin, "%"+variable+"%", valeur)
	}
	if chemin == "" {
		return ""
	}
	return filepath.FromSlash(strings.ReplaceAll(chemin, `\`, "/"))
}

// licences : textes officiels complets, un fichier par outil.
//
//go:embed licences/*.txt
var licences embed.FS

// Trouver renvoie l'outil d'identifiant id.
func Trouver(catalogue []Outil, id string) (Outil, bool) {
	for _, o := range catalogue {
		if o.ID == id {
			return o, true
		}
	}
	return Outil{}, false
}

// TexteLicence : le contenu de LICENCE.txt copié à côté de chaque outil
// installé, et la base de la page « Licences » de l'appli.
func TexteLicence(o Outil) string {
	var b strings.Builder
	fmt.Fprintf(&b, "%s %s\n", o.Nom, o.Version)
	fmt.Fprintf(&b, "Licence : %s\n", o.Licence)
	fmt.Fprintf(&b, "Téléchargé chez l'éditeur : %s\n", o.Adresse)
	fmt.Fprintf(&b, "Empreinte SHA-256 du fichier de l'éditeur : %s\n", o.SHA256)
	if o.Source != "" {
		fmt.Fprintf(&b, "Code source : %s\n", o.Source)
	}
	b.WriteString("\nCe programme est distribué par son éditeur sous la licence ci-dessus.\n")
	b.WriteString("MarexGen-Tools l'installe tel quel, sans le modifier.\n")
	if texte, err := licences.ReadFile("licences/" + o.ID + ".txt"); err == nil {
		b.WriteString("\n----------------------------------------\n\n")
		b.Write(texte)
	}
	return b.String()
}

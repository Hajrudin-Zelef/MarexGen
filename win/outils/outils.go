// Package outils : où sont les outils externes (lot 19-2), côté Go.
//
// Miroir de src/outils.py : l'état partagé
// %LOCALAPPDATA%\MarexGen\outils.json est lu comme une donnée non sûre
// (chemin absolu, fichier existant, programme attendu — sinon ignoré,
// fichier abîmé ignoré aussi). Lecture seule : rien n'est créé, modifié
// ni lancé ici. L'ordre de recherche reste : façon actuelle d'abord
// (LookPath), puis l'état partagé, puis C:\Outils\<Dossier>, puis
// %LOCALAPPDATA%\Programs\Outils\<Dossier>. Hex n'a pas de dossier
// Outils : son emplacement normal seulement.
package outils

import (
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

// Outil : un outil externe connu, dans l'ordre d'affichage.
type Outil struct {
	ID        string
	Nom       string
	Usage     string
	Programme string
	Dossier   string // "" = emplacement normal seulement (Hex)
	// Normal : variable puis chemin, place choisie par l'éditeur (Hex et
	// Browse, qui s'y mettent à jour seuls).
	Normal []string
}

// Outils : les 9 outils, même ordre et mêmes phrases que src/outils.py.
var Outils = []Outil{
	{ID: "hex", Nom: "Hex", Usage: "écrire ce que tu dis au micro", Programme: "hex.com", Normal: []string{"APPDATA", "hex", "bin", "hex.com"}},
	{ID: "browse", Nom: "Browse", Usage: "agir dans ton navigateur", Programme: "browse.exe", Dossier: "Browse", Normal: []string{"USERPROFILE", ".local", "bin", "browse.exe"}},
	{ID: "vlc", Nom: "VLC", Usage: "lire les vidéos et la musique", Programme: "vlc.exe", Dossier: "vlc"},
	{ID: "filee", Nom: "Filee", Usage: "convertir les fichiers", Programme: "Filee.exe", Dossier: "Filee"},
	{ID: "ffmpeg", Nom: "ffmpeg", Usage: "convertir les vidéos et le son", Programme: "ffmpeg.exe", Dossier: "ffmpeg"},
	{ID: "mpc-hc", Nom: "MPC-HC", Usage: "lire les vidéos", Programme: "mpc-hc64.exe", Dossier: "MPC-HC"},
	{ID: "wordcraft", Nom: "Wordcraft", Usage: "écrire des documents", Programme: "wordcraft.exe", Dossier: "Wordcraft"},
	{ID: "gridcraft", Nom: "Gridcraft", Usage: "faire des tableaux", Programme: "gridcraft.exe", Dossier: "Gridcraft"},
	{ID: "pdfcraft", Nom: "Pdfcraft", Usage: "travailler les PDF", Programme: "pdfcraft.exe", Dossier: "Pdfcraft"},
}

// EtatOutil : une ligne de la page Paramètres > Outils.
type EtatOutil struct {
	ID     string `json:"id"`
	Nom    string `json:"nom"`
	Usage  string `json:"usage"`
	Pret   bool   `json:"pret"`
	Etat   string `json:"etat"`
	Chemin string `json:"chemin"`
}

const baseOutilsDefaut = `C:\Outils`

func parID(id string) (Outil, bool) {
	for _, o := range Outils {
		if o.ID == id {
			return o, true
		}
	}
	return Outil{}, false
}

func localAppData() string {
	if base := strings.TrimSpace(os.Getenv("LOCALAPPDATA")); base != "" {
		return base
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return ""
	}
	return filepath.Join(home, "AppData", "Local")
}

// valide : chemin venu de l'état partagé (donnée non sûre).
func valide(o Outil, chemin string) string {
	chemin = strings.TrimSpace(chemin)
	if chemin == "" || strings.ContainsAny(chemin, "\"\n\r") {
		return ""
	}
	if strings.HasPrefix(chemin, `\\`) || strings.HasPrefix(chemin, "//") {
		return "" // jamais un partage réseau
	}
	if !filepath.IsAbs(chemin) && !estAbsoluWindows(chemin) {
		return ""
	}
	base := chemin
	if i := strings.LastIndexAny(base, `/\`); i >= 0 {
		base = base[i+1:]
	}
	if !strings.EqualFold(base, o.Programme) {
		return ""
	}
	if info, err := os.Stat(chemin); err != nil || info.IsDir() {
		return ""
	}
	return chemin
}

func estAbsoluWindows(chemin string) bool {
	return len(chemin) >= 3 && chemin[1] == ':' &&
		(chemin[2] == '\\' || chemin[2] == '/') &&
		((chemin[0] >= 'a' && chemin[0] <= 'z') ||
			(chemin[0] >= 'A' && chemin[0] <= 'Z'))
}

type etatPartage struct {
	Tools  string `json:"tools"`
	Outils map[string]struct {
		Chemin string `json:"chemin"`
	} `json:"outils"`
}

func lireEtat(local string) etatPartage {
	var etat etatPartage
	if local == "" {
		return etat
	}
	brut, err := os.ReadFile(filepath.Join(local, "MarexGen", "outils.json"))
	if err != nil || len(brut) > 65536 || json.Unmarshal(brut, &etat) != nil {
		return etatPartage{} // absent ou abîmé : ignoré
	}
	return etat
}

func cheminDepuisEtatDans(id, local string) string {
	o, ok := parID(id)
	if !ok {
		return ""
	}
	entree, ok := lireEtat(local).Outils[id]
	if !ok {
		return ""
	}
	return valide(o, entree.Chemin)
}

// CheminDepuisEtat : chemin validé de l'état partagé, ou "".
func CheminDepuisEtat(id string) string {
	return cheminDepuisEtatDans(id, localAppData())
}

// CheminTools : MarexGen-Tools.exe, noté par lui-même à son ouverture, ou "".
func CheminTools() string {
	return valide(Outil{Programme: "MarexGen-Tools.exe"}, lireEtat(localAppData()).Tools)
}

func cheminNormal(o Outil) string {
	if len(o.Normal) == 0 {
		return ""
	}
	base := strings.TrimSpace(os.Getenv(o.Normal[0]))
	if base == "" {
		return ""
	}
	chemin := filepath.Join(append([]string{base}, o.Normal[1:]...)...)
	if info, err := os.Stat(chemin); err != nil || info.IsDir() {
		return ""
	}
	return chemin
}

// CompleterPath ajoute au PATH de ce processus (et de ce qu'il lance), à la
// fin, les dossiers de Browse et de Hex : « browse … » et « hex … » restent
// les mêmes commandes partout. Le PATH de Windows n'est pas touché.
func CompleterPath() {
	for _, id := range []string{"browse", "hex"} {
		if _, err := exec.LookPath(id); err == nil {
			continue
		}
		if chemin := Chemin(id); chemin != "" {
			os.Setenv("PATH", strings.TrimRight(os.Getenv("PATH"), string(os.PathListSeparator))+
				string(os.PathListSeparator)+filepath.Dir(chemin))
		}
	}
}

// nomsActuels : la façon actuelle, côté Go (PATH). VLC/MPC passent par
// media.py pour le registre et Program Files (app_media.go délègue) ;
// ici le PATH suffit en repli de la page Outils.
func nomsActuels(o Outil) []string {
	switch o.ID {
	case "filee":
		return []string{"filee-cli.exe", "filee.exe", "filee-cli", "filee"}
	case "mpc-hc":
		return []string{"mpc-hc64", "mpc-hc"}
	default:
		return []string{o.ID}
	}
}

func cheminDans(id string, lookPath func(string) (string, error),
	local, base string) string {
	o, ok := parID(id)
	if !ok {
		return ""
	}
	if lookPath != nil {
		for _, nom := range nomsActuels(o) {
			if trouve, err := lookPath(nom); err == nil && trouve != "" {
				return trouve
			}
		}
	}
	if chemin := cheminDepuisEtatDans(id, local); chemin != "" {
		return chemin
	}
	if chemin := cheminNormal(o); chemin != "" {
		return chemin
	}
	if o.Dossier == "" {
		return "" // Hex : emplacement normal seulement
	}
	for _, racine := range []string{base,
		filepath.Join(local, "Programs", "Outils")} {
		if racine == "" {
			continue
		}
		for _, sous := range []string{"", "bin"} { // bin : ffmpeg
			candidat := filepath.Join(racine, o.Dossier, sous, o.Programme)
			if info, err := os.Stat(candidat); err == nil && !info.IsDir() {
				return candidat
			}
		}
	}
	return ""
}

// Chemin : chemin du programme de l'outil, ou "" s'il manque.
func Chemin(id string) string {
	return cheminDans(id, exec.LookPath, localAppData(), baseOutilsDefaut)
}

// Etat : les 9 outils, Prêt ou Manque (page Paramètres > Outils).
func Etat() []EtatOutil {
	resultat := make([]EtatOutil, 0, len(Outils))
	for _, o := range Outils {
		chemin := Chemin(o.ID)
		etat := "Manque"
		if chemin != "" {
			etat = "Prêt"
		}
		resultat = append(resultat, EtatOutil{
			ID: o.ID, Nom: o.Nom, Usage: o.Usage,
			Pret: chemin != "", Etat: etat, Chemin: chemin,
		})
	}
	return resultat
}

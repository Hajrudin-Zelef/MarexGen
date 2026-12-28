package main

import (
	"os"
	"path/filepath"
	"testing"

	"marexgen/win/outils"
)

// Lot 19-2 : page Outils — état des 9 outils, ouverture de
// MarexGen-Tools résolue côté Go (nom fermé), message si absent.
func TestOutilsEtatEtOuvrirTools(t *testing.T) {
	app := &App{}
	app.etatOutilsFn = func() []outils.EtatOutil {
		return []outils.EtatOutil{
			{ID: "vlc", Nom: "VLC", Usage: "lire les vidéos et la musique",
				Pret: true, Etat: "Prêt", Chemin: `C:\Outils\vlc\vlc.exe`},
			{ID: "hex", Nom: "Hex", Usage: "écrire ce que tu dis au micro",
				Pret: false, Etat: "Manque"},
		}
	}
	rep := app.OutilsEtat()
	if len(rep.Outils) != 2 || rep.Outils[0].Etat != "Prêt" ||
		rep.Outils[1].Etat != "Manque" {
		t.Fatalf("OutilsEtat = %+v", rep)
	}

	// Absent partout : phrase exacte, rien de lancé.
	app.dossiersToolsFn = func() []string { return []string{t.TempDir()} }
	lance := ""
	app.lancerToolsFn = func(c string) error { lance = c; return nil }
	r := app.OuvrirMarexGenTools()
	if r.Erreur != "Demande le fichier MarexGen-Tools à la personne "+
		"qui t'a donné MarexGen." || lance != "" {
		t.Fatalf("absent : %+v, lancé %q", r, lance)
	}

	// À côté de l'exe (premier dossier) : lancé par son chemin complet.
	dossier := t.TempDir()
	tools := filepath.Join(dossier, "MarexGen-Tools.exe")
	if err := os.WriteFile(tools, []byte("faux"), 0o755); err != nil {
		t.Fatal(err)
	}
	app.dossiersToolsFn = func() []string { return []string{dossier} }
	r = app.OuvrirMarexGenTools()
	if r.Erreur != "" || lance != tools {
		t.Fatalf("présent : %+v, lancé %q", r, lance)
	}
}

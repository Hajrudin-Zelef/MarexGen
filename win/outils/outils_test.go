package outils

import (
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func poser(t *testing.T, chemin string) string {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(chemin, []byte("faux"), 0o755); err != nil {
		t.Fatal(err)
	}
	return chemin
}

func ecrireEtat(t *testing.T, local, contenu string) {
	t.Helper()
	dossier := filepath.Join(local, "MarexGen")
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dossier, "outils.json"),
		[]byte(contenu), 0o600); err != nil {
		t.Fatal(err)
	}
}

func aucunLookPath(string) (string, error) { return "", errors.New("absent") }

func TestOrdreRecherche(t *testing.T) {
	local := t.TempDir()
	base := t.TempDir()
	programmes := poser(t, filepath.Join(local, "Programs", "Outils", "vlc", "vlc.exe"))
	if got := cheminDans("vlc", aucunLookPath, local, base); got != programmes {
		t.Fatalf("Programs\\Outils : %q", got)
	}
	coutils := poser(t, filepath.Join(base, "vlc", "vlc.exe"))
	if got := cheminDans("vlc", aucunLookPath, local, base); got != coutils {
		t.Fatalf("C:\\Outils avant Programs : %q", got)
	}
	etat := poser(t, filepath.Join(t.TempDir(), "vlc.exe"))
	ecrireEtat(t, local, `{"outils":{"vlc":{"chemin":`+
		`"`+etat+`","version":"1","origine":"tools","date":"2026-12-28T00:00:00Z"}}}`)
	if got := cheminDans("vlc", aucunLookPath, local, base); got != etat {
		t.Fatalf("état partagé avant dossiers : %q", got)
	}
	// Façon actuelle (PATH) prioritaire sur tout, comme avant.
	actuel := func(string) (string, error) { return "/usr/bin/vlc", nil }
	if got := cheminDans("vlc", actuel, local, base); got != "/usr/bin/vlc" {
		t.Fatalf("PATH prioritaire : %q", got)
	}
}

func TestEtatAbimeEtPiegeIgnores(t *testing.T) {
	local := t.TempDir()
	base := t.TempDir()
	vrai := poser(t, filepath.Join(t.TempDir(), "browse.exe"))
	autre := poser(t, filepath.Join(t.TempDir(), "autre.exe"))
	for _, contenu := range []string{
		"pas du json",
		`[]`,
		`{"outils":[]}`,
		`{"outils":{"browse":{"chemin":"browse.exe"}}}`,
		`{"outils":{"browse":{"chemin":"` + autre + `"}}}`,
		`{"outils":{"browse":{"chemin":"` + vrai + `.absent"}}}`,
		`{"outils":{"browse":{"chemin":"\\\\serveur\\partage\\browse.exe"}}}`,
	} {
		ecrireEtat(t, local, contenu)
		if got := cheminDans("browse", aucunLookPath, local, base); got != "" {
			t.Fatalf("état piégé accepté %s → %q", contenu, got)
		}
	}
	ecrireEtat(t, local, `{"outils":{"browse":{"chemin":"`+vrai+`"}}}`)
	if got := cheminDans("browse", aucunLookPath, local, base); got != vrai {
		t.Fatalf("état valide refusé : %q", got)
	}
}

func TestHexEmplacementNormalSeulement(t *testing.T) {
	local := t.TempDir()
	base := t.TempDir()
	poser(t, filepath.Join(base, "Hex", "hex.com"))
	poser(t, filepath.Join(local, "Programs", "Outils", "Hex", "hex.com"))
	if got := cheminDans("hex", aucunLookPath, local, base); got != "" {
		t.Fatalf("hex dans un dossier Outils accepté : %q", got)
	}
	etat := poser(t, filepath.Join(t.TempDir(), "hex.com"))
	ecrireEtat(t, local, `{"outils":{"hex":{"chemin":"`+etat+`"}}}`)
	if got := cheminDans("hex", aucunLookPath, local, base); got != etat {
		t.Fatalf("hex depuis l'état : %q", got)
	}
}

func TestNeufOutils(t *testing.T) {
	if len(Outils) != 9 {
		t.Fatalf("%d outils, 9 attendus", len(Outils))
	}
	ids := map[string]bool{}
	for _, o := range Outils {
		if ids[o.ID] || o.Nom == "" || o.Usage == "" || o.Programme == "" {
			t.Fatalf("outil incomplet ou en double : %+v", o)
		}
		ids[o.ID] = true
	}
}

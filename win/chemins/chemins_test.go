package chemins

import (
	"os"
	"path/filepath"
	"runtime"
	"testing"
)

// RED Task 1 : le dossier data vit dans AppData, sauf fallback dev (coffre ou
// data/ à côté de l'exe — usage actuel à ne pas casser).

func TestChoisirDossierDataCreeAppData(t *testing.T) {
	exe := t.TempDir() // dossier exe vide : pas de fallback dev
	app := t.TempDir() // faux AppData
	got := ChoisirDossierData(exe, app)
	voulu := filepath.Join(app, "MarexGen")
	if got != voulu {
		t.Fatalf("dossier data = %q, voulu %q", got, voulu)
	}
}

func TestChoisirDossierDataFallbackDev(t *testing.T) {
	exe := t.TempDir()
	if err := os.WriteFile(filepath.Join(exe, "coffre.enc"), []byte("x"), 0o600); err != nil {
		t.Fatal(err)
	}
	got := ChoisirDossierData(exe, t.TempDir())
	if got != exe {
		t.Fatalf("fallback dev attendu (%q), obtenu %q", exe, got)
	}
}

func TestChoisirDossierDataCheminAvecEspace(t *testing.T) {
	base := t.TempDir()
	exe := filepath.Join(base, "SAV MEDIATEC", "MarexGen")
	if err := os.MkdirAll(exe, 0o755); err != nil {
		t.Fatal(err)
	}
	app := filepath.Join(base, "App Data")
	got := ChoisirDossierData(exe, app)
	voulu := filepath.Join(app, "MarexGen")
	if got != voulu {
		t.Fatalf("dossier data = %q, voulu %q", got, voulu)
	}
}

func TestEstBundleVraiAvecPontACote(t *testing.T) {
	exe := t.TempDir()
	if err := os.MkdirAll(filepath.Join(exe, "src"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(exe, "src", "bridge.py"), []byte("#"), 0o644); err != nil {
		t.Fatal(err)
	}
	if !EstBundle(exe) {
		t.Fatal("bundle attendu avec src/bridge.py à côté de l'exe")
	}
}

func TestEstBundleFauxSansPont(t *testing.T) {
	if EstBundle(t.TempDir()) {
		t.Fatal("pas de bundle sans src/bridge.py")
	}
}

func TestDossierExeExiste(t *testing.T) {
	st, err := os.Stat(DossierExe())
	if err != nil || !st.IsDir() {
		t.Fatalf("DossierExe() = %q, pas un dossier existant", DossierExe())
	}
}

func TestDossierDataCreeDir(t *testing.T) {
	faux := t.TempDir()
	if runtime.GOOS == "windows" {
		t.Setenv("APPDATA", faux)
	} else {
		t.Setenv("XDG_CONFIG_HOME", faux)
	}
	got, err := DossierData()
	if err != nil {
		t.Fatal(err)
	}
	// L'exe de test vit dans un dossier de build sans coffre.enc ni data/ :
	// pas de fallback dev, le dossier AppData doit être CRÉÉ.
	if st, err := os.Stat(got); err != nil || !st.IsDir() {
		t.Fatalf("DossierData() = %q, dossier non créé", got)
	}
}

// Lot 14i : exe lancé par l'icône (répertoire courant = win/build/bin).
func TestTrouverRacine(t *testing.T) {
	racine := filepath.Join(t.TempDir(), "SAV MEDIATEC", "MarexGen")
	bin := filepath.Join(racine, "win", "build", "bin")
	for _, d := range []string{bin, filepath.Join(racine, "src")} {
		if err := os.MkdirAll(d, 0o755); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.WriteFile(filepath.Join(racine, "src", "bridge.py"), nil, 0o600); err != nil {
		t.Fatal(err)
	}
	ailleurs := t.TempDir()
	if got := TrouverRacine(bin, bin); got != racine {
		t.Fatalf("depuis win/build/bin = %q, voulu %q", got, racine)
	}
	if got := TrouverRacine(ailleurs, bin); got != racine {
		t.Fatalf("depuis un autre dossier = %q, voulu %q", got, racine)
	}
	if got := TrouverRacine(racine, bin); got != "." {
		t.Fatalf("depuis la racine = %q, voulu .", got)
	}
	if got := TrouverRacine(ailleurs, ailleurs); got != "." {
		t.Fatalf("introuvable = %q, voulu .", got)
	}
}

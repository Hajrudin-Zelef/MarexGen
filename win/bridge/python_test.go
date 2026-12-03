package bridge

import (
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
)

// RED (verte) : trouverPython ne doit pas se contenter de LookPath — le shim
// python3 du Windows Store existe mais ne s'exécute pas (code 9009). Seul un
// candidat qui S'EXÉCUTE gagne, dans l'ordre : venv, python3, python.

// Un faux python3 menteur (présent mais inutilisable) est sauté au profit du
// suivant — même quand LookPath le trouve en premier.
func TestChoisirPythonIgnoreLeShimMenteur(t *testing.T) {
	menteur := filepath.Join(t.TempDir(), "python3-ment")
	bon := filepath.Join(t.TempDir(), "python-bon")
	cheminer := func(nom string) (string, error) {
		switch nom {
		case "python3":
			return menteur, nil
		case "python":
			return bon, nil
		}
		return "", errors.New("absent")
	}
	estValide := func(chemin string) bool { return chemin == bon }

	choix := choisirPython(cheminer, estValide, []string{"python3", "python"})
	if choix != bon {
		t.Fatalf("choix = %q, veux le python exécutable", choix)
	}
}

// L'ordre venv → python3 → python est conservé : le premier exécutable gagne.
func TestChoisirPythonPrefereLePremierExecutable(t *testing.T) {
	premier := filepath.Join(t.TempDir(), "premier")
	second := filepath.Join(t.TempDir(), "second")
	cheminer := func(nom string) (string, error) {
		if nom == "python3" {
			return premier, nil
		}
		if nom == "python" {
			return second, nil
		}
		return "", errors.New("absent")
	}
	estValide := func(string) bool { return true }

	if choix := choisirPython(cheminer, estValide, []string{"venv", "python3", "python"}); choix != premier {
		t.Fatalf("choix = %q, veux le premier", choix)
	}
}

// pythonValide exécute VRAIMENT le candidat : un binaire helper compilé ici
// (sortie via FAUX_CODE) prouve le probing, pas la simple existence.
func TestPythonValideExecuteLeCandidat(t *testing.T) {
	if _, err := exec.LookPath("go"); err != nil {
		t.Skip("chaîne go indisponible : probing non vérifiable ici")
	}
	dir := t.TempDir()
	src := "package main\nimport \"os\"\nfunc main(){if os.Getenv(\"FAUX_CODE\")!=\"0\"{os.Exit(1)}}\n"
	if err := os.WriteFile(filepath.Join(dir, "faux.go"), []byte(src), 0o600); err != nil {
		t.Fatal(err)
	}
	binaire := filepath.Join(dir, "fauxpython")
	if os.Getenv("GOOS") == "windows" || filepath.Separator == '\\' {
		binaire += ".exe"
	}
	compile := exec.Command("go", "build", "-o", binaire, "faux.go")
	compile.Dir = dir
	if sortie, err := compile.CombinedOutput(); err != nil {
		t.Fatalf("compilation du faux python : %v\n%s", err, sortie)
	}

	t.Setenv("FAUX_CODE", "1")
	if pythonValide(binaire) {
		t.Fatal("exit 1 : invalide attendu (shim façon Store)")
	}
	t.Setenv("FAUX_CODE", "0")
	if !pythonValide(binaire) {
		t.Fatal("exit 0 : valide attendu")
	}
	if pythonValide(filepath.Join(dir, "absent")) {
		t.Fatal("binaire absent : invalide attendu")
	}
}

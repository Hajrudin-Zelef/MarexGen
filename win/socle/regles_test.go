package socle

import (
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"testing"
)

// Règle 5 d'ARCHITECTURE.md : une goroutine sans filet ferme toute l'app.
// Les exceptions sont là parce qu'elles ne peuvent pas paniquer, ou qu'elles
// ont leur propre filet.
func TestChaqueTacheDeFondAUnFilet(t *testing.T) {
	lancement := regexp.MustCompile(`^\s*go (func\(|[\w.]+\()`)
	filet := regexp.MustCompile(`socle\.(Rattraper|Proteger)\(|sansPanique|SansPanique`)
	// Une goroutine qui porte ce commentaire explique pourquoi elle s'en passe.
	dispense := "sans filet :"
	fichiers, _ := filepath.Glob("../*.go")
	sous, _ := filepath.Glob("../*/*.go")
	for _, chemin := range append(fichiers, sous...) {
		if strings.HasSuffix(chemin, "_test.go") {
			continue
		}
		brut, err := os.ReadFile(chemin)
		if err != nil {
			t.Fatal(err)
		}
		lignes := strings.Split(string(brut), "\n")
		for i, ligne := range lignes {
			if !lancement.MatchString(ligne) {
				continue
			}
			bloc := strings.Join(lignes[max(0, i-2):min(len(lignes), i+5)], "\n")
			if !filet.MatchString(bloc) && !strings.Contains(bloc, dispense) {
				t.Errorf("%s:%d : goroutine sans filet : %s", chemin, i+1, strings.TrimSpace(ligne))
			}
		}
	}
}

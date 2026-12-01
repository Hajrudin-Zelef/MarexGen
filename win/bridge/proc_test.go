package bridge

import "testing"

// RED : NouveauPont doit découper cmdPython en argv et fixer le répertoire de
// travail (cmd.Dir) — sans mot de passe ni guillemets dans la commande.
func TestNouveauPontDecoupeCommande(t *testing.T) {
	p := NouveauPont("python src/bridge.py", "/racine/projet")
	if len(p.argv) != 2 || p.argv[0] != "python" || p.argv[1] != "src/bridge.py" {
		t.Fatalf("argv = %v, veux [python src/bridge.py]", p.argv)
	}
	if p.dir != "/racine/projet" {
		t.Fatalf("dir = %q, veux /racine/projet", p.dir)
	}
}

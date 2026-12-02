package partage

import (
	"errors"
	"strings"
	"testing"
)

// RED Tunnel-1 : le partage repose sur le binaire `opentunnel` — détecté en
// PATH, jamais supposé présent (pas de binaire Windows à ce jour).

func fauxExecuter(sortie string, err error, journal *[][]string) func(string, ...string) ([]byte, error) {
	return func(nom string, args ...string) ([]byte, error) {
		*journal = append(*journal, append([]string{nom}, args...))
		return []byte(sortie), err
	}
}

func TestDisponibleAbsent(t *testing.T) {
	tu := &Tunnel{Chercher: func(string) (string, error) { return "", errors.New("absent") }}
	if tu.Disponible() {
		t.Fatal("sans binaire opentunnel, Disponible doit être faux")
	}
}

func TestDisponiblePresent(t *testing.T) {
	tu := &Tunnel{Chercher: func(string) (string, error) { return "/usr/bin/opentunnel", nil }}
	if !tu.Disponible() {
		t.Fatal("binaire en PATH : Disponible doit être vrai")
	}
}

func TestPartagerParseURL(t *testing.T) {
	var journal [][]string
	tu := &Tunnel{
		Chercher: func(string) (string, error) { return "opentunnel", nil },
		Executer: fauxExecuter("Added route 3e9b1c07a4d25f86 → 127.0.0.1:8080\nhttps://3e9b1c07a4d25f86.f7a2mx4kq9vn.opentunnel.xyz\n", nil, &journal),
	}
	url, err := tu.Partager("127.0.0.1:8080", "marexgen")
	if err != nil {
		t.Fatalf("route add réussie : %v", err)
	}
	if url != "https://3e9b1c07a4d25f86.f7a2mx4kq9vn.opentunnel.xyz" {
		t.Fatalf("URL non extraite : %q", url)
	}
	if len(journal) != 1 || strings.Join(journal[0], " ") != "opentunnel route add 127.0.0.1:8080 --name marexgen" {
		t.Fatalf("commande inattendue : %v", journal)
	}
}

func TestPartagerErreurPropagee(t *testing.T) {
	var journal [][]string
	tu := &Tunnel{
		Chercher: func(string) (string, error) { return "opentunnel", nil },
		Executer: fauxExecuter("tunnel en panne", errors.New("exit 1"), &journal),
	}
	if _, err := tu.Partager("127.0.0.1:8080", "marexgen"); err == nil {
		t.Fatal("échec de route add : erreur attendue")
	}
}

func TestRetirerRoute(t *testing.T) {
	var journal [][]string
	tu := &Tunnel{
		Chercher: func(string) (string, error) { return "opentunnel", nil },
		Executer: fauxExecuter("removed\n", nil, &journal),
	}
	if err := tu.Retirer("marexgen"); err != nil {
		t.Fatalf("retrait : %v", err)
	}
	if len(journal) != 1 || strings.Join(journal[0], " ") != "opentunnel route remove marexgen" {
		t.Fatalf("commande inattendue : %v", journal)
	}
}

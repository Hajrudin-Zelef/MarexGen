package partage

import (
	"io"
	"net/http"
	"strings"
	"testing"
)

// RED Tunnel-1 : le téléphone parle à un mini-serveur local — loopback seul,
// token Bearer par partage, message relayé à la conversation (le pont).

func serveurDeTest(t *testing.T, repondre func(string) (string, error)) (*Serveur, string) {
	t.Helper()
	s := NouveauServeur(repondre)
	adresse, err := s.Demarrer()
	if err != nil {
		t.Fatalf("démarrage : %v", err)
	}
	t.Cleanup(func() { s.Arreter() })
	if !strings.HasPrefix(adresse, "127.0.0.1:") {
		t.Fatalf("écoute non loopback : %q", adresse)
	}
	return s, "http://" + adresse
}

func poster(t *testing.T, url, jeton, corps string) (int, string) {
	t.Helper()
	req, err := http.NewRequest("POST", url+"/message", strings.NewReader(corps))
	if err != nil {
		t.Fatal(err)
	}
	if jeton != "" {
		req.Header.Set("Authorization", "Bearer "+jeton)
	}
	rep, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer rep.Body.Close()
	lu, _ := io.ReadAll(rep.Body)
	return rep.StatusCode, string(lu)
}

func TestSansJeton401(t *testing.T) {
	appele := false
	_, base := serveurDeTest(t, func(s string) (string, error) { appele = true; return "x", nil })
	if code, _ := poster(t, base, "", `{"texte":"salut"}`); code != http.StatusUnauthorized {
		t.Fatalf("sans token : 401 attendu, eu %d", code)
	}
	if appele {
		t.Fatal("sans token, la conversation ne doit pas être appelée")
	}
}

func TestMauvaisJeton401(t *testing.T) {
	s, base := serveurDeTest(t, func(s string) (string, error) { return "x", nil })
	if code, _ := poster(t, base, "faux", `{"texte":"salut"}`); code != http.StatusUnauthorized {
		t.Fatalf("mauvais token : 401 attendu, eu %d", code)
	}
	_ = s
}

func TestTexteVide400(t *testing.T) {
	appele := false
	s, base := serveurDeTest(t, func(st string) (string, error) { appele = true; return "x", nil })
	if code, _ := poster(t, base, s.Jeton(), `{"texte":"  "}`); code != http.StatusBadRequest {
		t.Fatalf("texte vide : 400 attendu, eu %d", code)
	}
	if appele {
		t.Fatal("texte vide : conversation non appelée")
	}
}

func TestMessageRelaye(t *testing.T) {
	var recu string
	s, base := serveurDeTest(t, func(st string) (string, error) { recu = st; return "réponse de SAM", nil })
	code, corps := poster(t, base, s.Jeton(), `{"texte":"bonjour"}`)
	if code != http.StatusOK {
		t.Fatalf("200 attendu, eu %d (%s)", code, corps)
	}
	if recu != "bonjour" {
		t.Fatalf("texte non relayé : %q", recu)
	}
	if !strings.Contains(corps, "réponse de SAM") {
		t.Fatalf("réponse absente du corps : %s", corps)
	}
}

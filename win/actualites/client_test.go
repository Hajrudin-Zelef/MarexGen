package actualites

import (
	"context"
	"errors"
	"net"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"
	"time"
)

// clientTest : autorise uniquement 127.0.0.1 (le faux serveur local),
// tout le reste du filtre reste actif.
func clientTest() *clientSur {
	c := nouveauClientSur()
	c.ipAutoriseeTest = func(ip net.IP) bool {
		return ip.IsLoopback()
	}
	return c
}

func TestIPRefusee(t *testing.T) {
	refusees := []string{
		"127.0.0.1", "10.0.0.5", "172.16.0.1", "172.31.255.1", "192.168.1.1",
		"169.254.1.1", "::1", "fc00::1", "fd12::1", "fe80::1", "0.0.0.0",
		"100.64.0.1", "224.0.0.1", "255.255.255.255", "192.0.2.1",
		"::ffff:192.168.0.1",
	}
	for _, adresse := range refusees {
		if !ipRefusee(net.ParseIP(adresse)) {
			t.Errorf("%s devrait être refusée", adresse)
		}
	}
	acceptees := []string{"8.8.8.8", "1.1.1.1", "172.32.0.1", "2606:4700:4700::1111"}
	for _, adresse := range acceptees {
		if ipRefusee(net.ParseIP(adresse)) {
			t.Errorf("%s devrait être acceptée", adresse)
		}
	}
}

func TestAdressePriveeDirecteRefusee(t *testing.T) {
	c := nouveauClientSur() // production : aucun passe-droit
	for _, adresse := range []string{
		"http://127.0.0.1:8080/feed", "https://192.168.1.1/feed",
		"https://localhost/feed", "https://[::1]/feed",
		"ftp://exemple.fr/feed", "https://user:pass@exemple.fr/feed",
	} {
		_, err := c.obtenir(context.Background(), adresse, nil, 1024, false)
		if err == nil {
			t.Errorf("%s acceptée, veux un refus", adresse)
		}
	}
}

func TestDNSVersIPPriveeRefuse(t *testing.T) {
	c := nouveauClientSur()
	compose := false
	c.resolveur = func(_ context.Context, hote string) ([]net.IP, error) {
		return []net.IP{net.ParseIP("93.184.216.34"), net.ParseIP("10.0.0.7")}, nil
	}
	c.composeur = func(_ context.Context, _, _ string) (net.Conn, error) {
		compose = true
		return nil, errors.New("ne doit pas composer")
	}
	_, err := c.obtenir(context.Background(), "https://exemple.fr/feed", nil, 1024, false)
	if err == nil || !strings.Contains(err.Error(), "refus") {
		t.Fatalf("DNS mixte public/privé : err = %v", err)
	}
	if compose {
		t.Fatal("composition tentée malgré l'IP privée")
	}
}

func TestRedirectionVersIPPriveeRefusee(t *testing.T) {
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, "http://192.168.1.1/admin", http.StatusFound)
	}))
	defer serveur.Close()
	c := clientTest() // 127.0.0.1 autorisé, pas 192.168.1.1
	_, err := c.obtenir(context.Background(), serveur.URL+"/feed", nil, 1024, false)
	if err == nil {
		t.Fatal("redirection vers IP privée acceptée")
	}
}

func TestRedirectionsBorneesEtDowngradeRefuse(t *testing.T) {
	boucle := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, "/feed", http.StatusFound)
	}))
	defer boucle.Close()
	c := clientTest()
	_, err := c.obtenir(context.Background(), boucle.URL+"/feed", nil, 1024, false)
	if err == nil || !strings.Contains(err.Error(), "redirections") {
		t.Fatalf("boucle de redirections : err = %v", err)
	}
	// https → http refusé, http → https accepté (validation seule).
	if err := validerURL(mustURL(t, "http://exemple.fr/"), false); err == nil {
		t.Fatal("downgrade https→http accepté")
	}
	if err := validerURL(mustURL(t, "https://exemple.fr/"), false); err != nil {
		t.Fatalf("https refusé : %v", err)
	}
}

func mustURL(t *testing.T, adresse string) *url.URL {
	t.Helper()
	u, err := url.Parse(adresse)
	if err != nil {
		t.Fatal(err)
	}
	return u
}

func TestCorpsTropGrosEtTronque(t *testing.T) {
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write(make([]byte, 10000))
	}))
	defer serveur.Close()
	c := clientTest()
	if _, err := c.obtenir(context.Background(), serveur.URL, nil, 1000, false); err == nil {
		t.Fatal("corps trop gros accepté")
	}
	rep, err := c.obtenir(context.Background(), serveur.URL, nil, 1000, true)
	if err != nil || len(rep.Corps) != 1000 {
		t.Fatalf("tronqué : %v, %d octets", err, len(rep.Corps))
	}
}

func TestDelaiDepasse(t *testing.T) {
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-time.After(2 * time.Second):
		case <-r.Context().Done():
			return
		}
		_, _ = w.Write([]byte("trop tard"))
	}))
	defer serveur.Close()
	c := clientTest()
	ctx, annuler := context.WithTimeout(context.Background(), 150*time.Millisecond)
	defer annuler()
	debut := time.Now()
	_, err := c.obtenir(ctx, serveur.URL, nil, 1024, false)
	if err == nil {
		t.Fatal("flux lent accepté")
	}
	if time.Since(debut) > time.Second {
		t.Fatal("le délai n'a pas coupé la requête")
	}
}

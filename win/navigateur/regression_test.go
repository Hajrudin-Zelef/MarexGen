package navigateur

import (
	"encoding/base64"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
	"time"

	"context"
	"errors"
)

func TestCommandeCoupeeEnPetitsMorceaux(t *testing.T) {
	c := nouvelleConfig(t)
	c.poserTabs(tabsJSON(ongletJSON("42", false, c.t0.Add(time.Second), "https://sam.test", "SAM")))
	g := c.gestionnaire()
	g.DebutTour()
	for _, m := range []string{"```bash\nbro", "ws", "e na", "vig", "ate https://sam.test"} {
		g.Texte(m)
	}
	attendre(t, "start", func() bool { return c.exec.aCommande("recording 42 start") })
	for _, m := range []string{"\nbrow", "se h", "ando", "ff \"Connexion\" 42\n"} {
		g.Texte(m)
	}
	if c.col.dernierEtat() != "pause" {
		t.Fatalf("handoff coupé non détecté : %q", c.col.dernierEtat())
	}
	g.FinTour("fin")
	if !g.Attendre(time.Second) {
		t.Fatal("goroutine restante")
	}
}

func TestCommandeEnListePython(t *testing.T) {
	occ := commandesBrowse(`subprocess.run(["browse", "navigate", url]) ; browse.exe click e12`)
	if len(occ) != 2 || occ[0].cmd != "navigate" || occ[1].cmd != "click" {
		t.Fatalf("occurrences = %+v", occ)
	}
}

func TestListeOngletsLigneParLigneJamaisEligible(t *testing.T) {
	c := nouvelleConfig(t)
	g := c.gestionnaire()
	g.DebutTour()
	for _, l := range []string{"{\n", "  \"tabs\": [\n", "    {\n", "      \"tab\": 99,\n", "      \"url\": \"https://perso.test\"\n"} {
		g.Sortie(l)
	}
	if g.etat().ids["99"] {
		t.Fatal("onglet prêté rendu éligible par la liste des onglets")
	}
	g.Texte("browse navigate https://sam.test\n")
	g.Sortie(`{"tab": 42}`)
	if !g.etat().ids["42"] {
		t.Fatal("id rendu par navigate non retenu")
	}
	g.FinTour("fin")
	g.Attendre(time.Second)
}

func TestSansOngletPasDeBoucleSerree(t *testing.T) {
	c := nouvelleConfig(t)
	g := c.gestionnaire()
	g.opts.IntervalleVerif = time.Hour
	g.DebutTour()
	g.Texte("browse status\n")
	time.Sleep(80 * time.Millisecond)
	if n := c.exec.nbCommande("tabs"); n != 1 {
		t.Fatalf("%d appels de browse tabs sans onglet, attendu 1", n)
	}
	g.FinTour("fin")
	g.Attendre(time.Second)
}

func TestImageTardiveApresFinIgnoree(t *testing.T) {
	c := nouvelleConfig(t)
	g := c.gestionnaire()
	g.DebutTour()
	g.mu.Lock()
	s := g.creerSessionLocked()
	g.mu.Unlock()
	g.FinTour("fin")
	g.emettreActif(s, Evenement{Etat: "actif", Image: "x"})
	if c.col.dernierEtat() != "fin" {
		t.Fatalf("image après la fin : %q", c.col.dernierEtat())
	}
}

// Arrêt pendant `recording start` : l'enregistrement a pris effet → annulé.
func TestArretPendantStartAnnuleQuandMeme(t *testing.T) {
	c := nouvelleConfig(t)
	demarre := make(chan struct{})
	c.exec.executer = func(ctx context.Context, args []string) (string, error) {
		if args[0] == "tabs" {
			return tabsJSON(ongletJSON("42", false, c.t0.Add(time.Second), "https://sam.test", "SAM")), nil
		}
		if args[0] == "recording" && args[2] == "start" {
			creerPartiel(t, c.temp, "test-uuid", jpegA)
			close(demarre)
			<-ctx.Done() // jamais de réponse : délai dépassé
			return "", ctx.Err()
		}
		return "", nil
	}
	g := c.gestionnaire()
	g.DebutTour()
	g.Texte("browse navigate https://sam.test\n")
	<-demarre
	g.Arreter("arrêt")
	if !g.Attendre(2 * time.Second) {
		t.Fatal("goroutine restante")
	}
	if !c.exec.aCommande("recording 42 cancel") {
		t.Fatalf("enregistrement oublié : %v", c.exec.liste())
	}
	if e, _ := os.ReadDir(c.temp); len(e) != 0 {
		t.Fatalf("fichiers restants : %v", e)
	}
}

func TestCancelRateReessayeUneFois(t *testing.T) {
	c := nouvelleConfig(t)
	c.exec.executer = func(_ context.Context, _ []string) (string, error) { return "", errors.New("raté") }
	g := c.gestionnaire()
	s := &Session{g: g, opts: g.opts, ctx: context.Background(), enregistrement: true}
	s.annulerEnregistrement("42")
	if n := c.exec.nbCommande("recording 42 cancel"); n != 2 {
		t.Fatalf("%d cancel, attendu 2", n)
	}
}

func TestImageDeScreenshotToutesFormes(t *testing.T) {
	dir := t.TempDir()
	jpeg := []byte{0xFF, 0xD8, 0xFF, 0xE0, 1, 2, 3, 0xFF, 0xD9}
	b64 := base64.StdEncoding.EncodeToString(jpeg)
	fichier := filepath.Join(dir, "capture.jpg")
	if err := os.WriteFile(fichier, jpeg, 0o600); err != nil {
		t.Fatal(err)
	}
	chemin, _ := json.Marshal(map[string]any{"path": fichier, "tab": 42})
	for nom, sortie := range map[string]string{
		"brut": string(jpeg), "base64": b64,
		"json base64": `{"tab":42,"data":"` + b64 + `"}`,
		"data url":    `{"image":"data:image/jpeg;base64,` + b64 + `"}`,
		"fichier":     string(chemin),
	} {
		if got := imageDeScreenshot(sortie, dir); string(got) != string(jpeg) {
			t.Errorf("%s : %v", nom, got)
		}
	}
	if _, err := os.Stat(fichier); !os.IsNotExist(err) {
		t.Error("image laissée sur le disque")
	}
	hors := filepath.Join(t.TempDir(), "perso.jpg")
	_ = os.WriteFile(hors, jpeg, 0o600)
	if imageDeScreenshot(hors, dir) == nil {
		t.Error("fichier hors dossier temporaire non lu")
	}
	if _, err := os.Stat(hors); err != nil {
		t.Error("fichier hors dossier temporaire supprimé")
	}
	if imageDeScreenshot(`{"ok":true}`, dir) != nil {
		t.Error("réponse sans image acceptée")
	}
}

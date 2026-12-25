package navigateur

import (
	"encoding/base64"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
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
	occ := commandesBrowse(`subprocess.run(["browse", "navigate", url]) ; browse.exe click e12`, false)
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
	fichier2 := filepath.Join(dir, "autre image.jpeg")
	if err := os.WriteFile(fichier2, jpeg, 0o600); err != nil {
		t.Fatal(err)
	}
	chemin, _ := json.Marshal(map[string]any{"path": fichier, "tab": 42})
	for nom, sortie := range map[string]string{
		"brut": string(jpeg), "base64": b64,
		"json base64": `{"tab":42,"data":"` + b64 + `"}`,
		"data url":    `{"image":"data:image/jpeg;base64,` + b64 + `"}`,
		"fichier":     string(chemin),
		"phrase":      "Saved to " + fichier2 + "\n",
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

// Code réellement écrit par SAM (essai Windows du 24/12) : une fonction Python.
const fonctionSAM = "```python\nimport subprocess\ndef b(*args):\n    r = subprocess.run([\"browse\", *args], capture_output=True)\n    return r.stdout\n"

func TestFonctionPythonDeSAM(t *testing.T) {
	c := nouvelleConfig(t)
	c.poserTabs(tabsJSON(ongletJSON("42", false, c.t0.Add(time.Second), "https://sam.test", "SAM")))
	g := c.gestionnaire()
	g.DebutTour()
	g.Texte(fonctionSAM + "print(b(\"navigate\", \"https://sam.test\"))\n```")
	attendre(t, "start", func() bool { return c.exec.aCommande("recording 42 start") })
	g.Texte(fonctionSAM + "b(\"snapshot\", \"--tab\", \"291858038\")\n```")
	if !g.etat().ids["291858038"] {
		t.Fatal("id passé en argument séparé non retenu")
	}
	g.Texte(fonctionSAM + "b(\"recording\", \"42\", \"start\")\n```")
	if !g.etat().repliForce {
		t.Fatal("enregistrement de SAM non détecté")
	}
	g.FinTour("fin")
	g.Attendre(time.Second)
}

func TestMotsCourantsSansBrowseIgnores(t *testing.T) {
	c := nouvelleConfig(t)
	g := c.gestionnaire()
	g.DebutTour()
	g.Texte("```python\nx.get(\"click\"); y = [\"press\"]\n```")
	if c.exec.aCommande("tabs") || g.session != nil {
		t.Fatal("capture lancée sans browse")
	}
}

func TestPauseTenueJusquauBlocSuivant(t *testing.T) {
	for _, morceau := range []int{1000, 7} {
		c := nouvelleConfig(t)
		g := c.gestionnaire()
		g.DebutTour()
		envoyer := func(s string) {
			for len(s) > 0 {
				n := min(morceau, len(s))
				g.Texte(s[:n])
				s = s[n:]
			}
		}
		envoyer(fonctionSAM + "b(\"handoff\", \"Connecte-toi\", \"42\")\nprint(b(\"snapshot\", \"--tab\", \"42\"))\n")
		if !g.etat().pause {
			t.Fatalf("morceaux de %d : pause levée dans le même bloc", morceau)
		}
		envoyer("```\n")
		if !g.etat().pause {
			t.Fatal("pause levée avant la commande suivante")
		}
		envoyer(fonctionSAM + "b(\"handoff\", \"Le code\", \"42\")\nb(\"snapshot\")\n```\n")
		if !g.etat().pause {
			t.Fatal("second handoff : pause levée trop tôt")
		}
		envoyer("```bash\nbrowse snapshot --tab 42\n```")
		if g.etat().pause {
			t.Fatal("pause jamais levée")
		}
		g.FinTour("fin")
		g.Attendre(time.Second)
	}
}

func TestHandoffDansUnScriptExecute(t *testing.T) {
	c := nouvelleConfig(t)
	g := c.gestionnaire()
	g.DebutTour()
	g.Texte("```bash\nbrowse execute --tab 42 --code 'await handoff(\"Connecte-toi\")'\n")
	if !g.etat().pause {
		t.Fatal("handoff dans execute non détecté")
	}
	g.FinTour("fin")
	g.Attendre(time.Second)
}

// Forme réelle de browse 0.5.2 : image écrite dans le fichier de --output.
func TestRepliLitLeFichierPuisLeSupprime(t *testing.T) {
	c := nouvelleConfig(t)
	c.exec.executer = func(_ context.Context, args []string) (string, error) {
		switch args[0] {
		case "tabs":
			return tabsJSON(ongletJSON("42", false, c.t0.Add(time.Second), "https://sam.test", "SAM")), nil
		case "recording":
			return "", errors.New("already recording")
		case "screenshot":
			return "ok", os.WriteFile(args[len(args)-1], jpegA, 0o600)
		}
		return "", nil
	}
	g := c.gestionnaire()
	g.DebutTour()
	g.Texte("browse navigate https://sam.test\n")
	attendre(t, "image du repli", func() bool {
		for _, ev := range c.col.evenements() {
			if ev.Image != "" {
				return true
			}
		}
		return false
	})
	g.FinTour("fin")
	if !g.Attendre(time.Second) {
		t.Fatal("goroutine restante")
	}
	if e, _ := os.ReadDir(c.temp); len(e) != 0 {
		t.Fatalf("images restantes : %v", e)
	}
	if c.exec.aCommande("cancel") {
		t.Fatal("enregistrement de SAM annulé")
	}
}

// Essai Windows du 24/12 : page immobile pendant que SAM réfléchit, l'app
// passait en secours (7 images en tout) alors que la vidéo marchait.
func TestPageImmobileResteEnVideo(t *testing.T) {
	c := nouvelleConfig(t)
	c.exec.executer = func(_ context.Context, args []string) (string, error) {
		switch args[0] {
		case "tabs":
			return tabsJSON(ongletJSON("42", false, c.t0.Add(time.Second), "https://sam.test", "SAM")), nil
		case "recording":
			if args[2] == "start" {
				creerPartiel(t, c.temp, "test-uuid", jpegA)
			}
		}
		return "", nil
	}
	g := c.gestionnaire() // secours après 80 ms sans aucune image
	g.opts.DelaiImageFigee = 250 * time.Millisecond
	g.DebutTour()
	g.Texte("browse navigate https://sam.test\n")
	attendre(t, "start", func() bool { return c.exec.aCommande("recording 42 start") })
	time.Sleep(180 * time.Millisecond)
	if c.exec.aCommande("screenshot") || c.exec.nbCommande("recording 42 start") != 1 {
		t.Fatalf("page immobile prise pour une panne : %v", c.exec.liste())
	}
	attendre(t, "relance après un long silence", func() bool { return c.exec.nbCommande("recording 42 start") >= 2 })
	if c.exec.aCommande("screenshot") {
		t.Fatal("secours au lieu d'une relance")
	}
	g.FinTour("fin")
	if !g.Attendre(time.Second) {
		t.Fatal("goroutine restante")
	}
}

func TestSecoursRevientEnVideo(t *testing.T) {
	c := nouvelleConfig(t)
	essais := 0
	c.exec.executer = func(_ context.Context, args []string) (string, error) {
		switch args[0] {
		case "tabs":
			return tabsJSON(ongletJSON("42", false, c.t0.Add(time.Second), "https://sam.test", "SAM")), nil
		case "recording":
			if args[2] == "start" {
				essais++
				if essais == 1 {
					return "", errors.New("onglet occupé : https://sam.test")
				}
				creerPartiel(t, c.temp, "test-uuid", jpegA)
			}
		case "screenshot":
			return string(jpegB), nil
		}
		return "", nil
	}
	g := c.gestionnaire()
	g.opts.DelaiRetourVideo = 60 * time.Millisecond
	g.DebutTour()
	g.Texte("browse navigate https://sam.test\n")
	attendre(t, "secours", func() bool { return c.exec.aCommande("screenshot 42") })
	attendre(t, "retour vidéo", func() bool { return c.exec.nbCommande("recording 42 start") == 2 })
	time.Sleep(40 * time.Millisecond)
	g.FinTour("fin")
	if !g.Attendre(time.Second) {
		t.Fatal("goroutine restante")
	}
	bilan := strings.Join(c.col.journaux(), "")
	if !strings.Contains(bilan, "démarrage refusé") || !strings.Contains(bilan, "mode video") || strings.Contains(bilan, "sam.test") {
		t.Fatalf("bilan = %q", bilan)
	}
}

// Lot 14k-ter : sites.py ouvre lui-même la page ; l'écran en direct doit suivre.
func TestSitesOuvrirCompteCommeNavigate(t *testing.T) {
	for _, code := range []string{
		`subprocess.run([py, r'C:\M\src\sites.py', 'ouvrir', 'github'])`,
		`python "C:\M\src\sites.py" ouvrir github`,
	} {
		occ := commandesBrowse(code, false)
		if len(occ) != 1 || occ[0].cmd != "navigate" {
			t.Fatalf("%s : %+v", code, occ)
		}
	}
	if occ := commandesBrowse(`[py, 'sites.py', 'youtube', 'gaou']`, false); len(occ) != 0 {
		t.Fatalf("youtube n'ouvre pas le navigateur : %+v", occ)
	}
}

package navigateur

import (
	"context"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"testing"
	"time"
)

// ── doublures ────────────────────────────────────────────────────────────────

type fauxExecuteur struct {
	mu       sync.Mutex
	appels   [][]string
	surAppel func(args []string, ctx context.Context)
	executer func(ctx context.Context, args []string) (string, error)
}

func (f *fauxExecuteur) Executer(ctx context.Context, args ...string) (string, error) {
	copie := append([]string(nil), args...)
	f.mu.Lock()
	f.appels = append(f.appels, copie)
	sur := f.surAppel
	ex := f.executer
	f.mu.Unlock()
	if sur != nil {
		sur(copie, ctx)
	}
	if ex != nil {
		return ex(ctx, copie)
	}
	return "", nil
}

func (f *fauxExecuteur) liste() [][]string {
	f.mu.Lock()
	defer f.mu.Unlock()
	out := make([][]string, len(f.appels))
	copy(out, f.appels)
	return out
}

func (f *fauxExecuteur) nbCommande(debut string) int {
	n := 0
	for _, a := range f.liste() {
		if len(a) > 0 && strings.Join(a, " ") != "" && strings.HasPrefix(strings.Join(a, " "), debut) {
			n++
		}
	}
	return n
}

func (f *fauxExecuteur) aCommande(contient string) bool {
	for _, a := range f.liste() {
		if strings.Contains(strings.Join(a, " "), contient) {
			return true
		}
	}
	return false
}

type collecteur struct {
	mu   sync.Mutex
	evs  []Evenement
	logs []string
}

func (c *collecteur) emit(ev Evenement) {
	c.mu.Lock()
	c.evs = append(c.evs, ev)
	c.mu.Unlock()
}
func (c *collecteur) journal(l string) {
	c.mu.Lock()
	c.logs = append(c.logs, l)
	c.mu.Unlock()
}
func (c *collecteur) evenements() []Evenement {
	c.mu.Lock()
	defer c.mu.Unlock()
	return append([]Evenement(nil), c.evs...)
}
func (c *collecteur) journaux() []string {
	c.mu.Lock()
	defer c.mu.Unlock()
	return append([]string(nil), c.logs...)
}
func (c *collecteur) dernierEtat() string {
	evs := c.evenements()
	if len(evs) == 0 {
		return ""
	}
	return evs[len(evs)-1].Etat
}

func attendre(t *testing.T, quoi string, cond func() bool) {
	t.Helper()
	fin := time.Now().Add(2 * time.Second)
	for time.Now().Before(fin) {
		if cond() {
			return
		}
		time.Sleep(2 * time.Millisecond)
	}
	t.Fatalf("délai dépassé : %s", quoi)
}

func tabsJSON(onglets ...string) string {
	return `{"tabs":[` + strings.Join(onglets, ",") + `]}`
}

func ongletJSON(tab string, lent bool, lastUsed time.Time, url, titre string) string {
	return fmt.Sprintf(`{"tab":%s,"url":%q,"title":%q,"lent":%t,"lastUsed":%q,"busy":false,"browser":"chrome-this-computer","window":1}`,
		tab, url, titre, lent, lastUsed.UTC().Format("2006-01-02T15:04:05.000Z"))
}

type configTest struct {
	exec      *fauxExecuteur
	col       *collecteur
	temp      string
	t0        time.Time
	opts      Options
	mu        sync.Mutex
	tabs      string
	tabsErr   error
	actif     bool
	dispo     bool
	supprimer func(string) error
}

func nouvelleConfig(t *testing.T) *configTest {
	t.Helper()
	c := &configTest{
		exec:  &fauxExecuteur{},
		col:   &collecteur{},
		temp:  t.TempDir(),
		t0:    time.Now().UTC().Truncate(time.Millisecond),
		actif: true,
		dispo: true,
	}
	c.tabs = tabsJSON()
	return c
}

func (c *configTest) gestionnaire() *Gestionnaire {
	c.opts = Options{
		Executeur:            c.exec,
		Disponible:           func() bool { return c.dispo },
		Actif:                func() bool { return c.actif },
		DossierTemp:          c.temp,
		Emettre:              c.col.emit,
		Journal:              c.col.journal,
		Maintenant:           func() time.Time { return c.t0 },
		DelaiCommande:        300 * time.Millisecond,
		DelaiDemarrage:       300 * time.Millisecond,
		IntervalleVerif:      15 * time.Millisecond,
		IntervalleLecture:    4 * time.Millisecond,
		IntervalleScreenshot: 4 * time.Millisecond,
		DelaiSansImage:       80 * time.Millisecond,
		DureeRotation:        5 * time.Second,
		UUID:                 func() string { return "test-uuid" },
		SupprimerFichier:     c.supprimer,
	}
	// tabs dynamiques + réponses par défaut (ne pas écraser un exécuteur de test déjà posé)
	if c.exec.executer == nil {
		c.exec.executer = func(ctx context.Context, args []string) (string, error) {
			if len(args) == 0 {
				return "", errors.New("args vide")
			}
			switch args[0] {
			case "tabs":
				c.mu.Lock()
				t, err := c.tabs, c.tabsErr
				c.mu.Unlock()
				return t, err
			case "recording":
				if len(args) >= 2 && args[1] == "cancel" {
					return "", nil
				}
				return "", nil
			case "screenshot":
				return string(append(append([]byte{}, jpegA...), jpegB...)), nil
			}
			return "", nil
		}
	}
	return NouveauGestionnaire(c.opts)
}

func (c *configTest) poserTabs(s string) {
	c.mu.Lock()
	c.tabs = s
	c.mu.Unlock()
}

func TestGestionnaireOngletRecentSansMontrerOngletPersonnel(t *testing.T) {
	c := nouvelleConfig(t)
	c.poserTabs(tabsJSON(
		ongletJSON("42", false, c.t0.Add(5*time.Second), "https://sam.test/page", "Page SAM"),
		ongletJSON("99", true, c.t0.Add(10*time.Second), "https://prive.test/secret", "Perso"),
	))
	g := c.gestionnaire()
	g.DebutTour()
	g.Texte("```bash\nbrowse navigate \"https://sam.test/page\"\n```")
	attendre(t, "start sur onglet 42", func() bool { return c.exec.aCommande("recording 42 start") })
	if c.exec.aCommande("recording 99") || c.exec.aCommande("screenshot 99") {
		t.Fatalf("l'onglet personnel 99 a été utilisé : %v", c.exec.liste())
	}
	if !c.exec.aCommande("--frameRate 10") || !c.exec.aCommande("--quality 50") {
		t.Fatalf("paramètres vidéo manquants : %v", c.exec.liste())
	}
	if !c.exec.aCommande("mxlive-") {
		t.Fatalf("chemin mxlive- manquant : %v", c.exec.liste())
	}
	g.FinTour("fin de tour")
	if !g.Attendre(500 * time.Millisecond) {
		t.Fatal("goroutine non terminée")
	}
	if !c.exec.aCommande("recording 42 cancel") {
		t.Fatalf("cancel manquant en fin de tour : %v", c.exec.liste())
	}
}

func TestGestionnaireLentIDSamEtChangementOnglet(t *testing.T) {
	c := nouvelleConfig(t)
	c.poserTabs(tabsJSON(
		ongletJSON("99", true, c.t0.Add(10*time.Second), "https://perso.test", "Perso"),
	))
	g := c.gestionnaire()
	g.DebutTour()
	g.Texte("```bash\nbrowse navigate \"https://site.test\"\n```")
	time.Sleep(40 * time.Millisecond)
	if c.exec.aCommande("recording 99") || c.exec.aCommande("recording ") {
		t.Fatalf("capture lancée sans id connu : %v", c.exec.liste())
	}
	// SAM mentionne l'onglet 99 : il devient éligible (lent=true, id connu)
	g.Texte("```bash\nbrowse snapshot --tab 99\n```")
	attendre(t, "start 99 après id connu", func() bool { return c.exec.aCommande("recording 99 start") })

	// nouvel onglet non lent utilisé plus tard → la capture suit
	c.poserTabs(tabsJSON(
		ongletJSON("99", true, c.t0.Add(10*time.Second), "https://perso.test", "Perso"),
		ongletJSON("43", false, c.t0.Add(30*time.Second), "https://site.test/2", "Page 2"),
	))
	attendre(t, "cancel 99 puis start 43", func() bool {
		return c.exec.aCommande("recording 99 cancel") && c.exec.aCommande("recording 43 start")
	})
	g.FinTour("fin de tour")
	if !g.Attendre(500 * time.Millisecond) {
		t.Fatal("goroutine non terminée")
	}
}

func creerPartiel(t *testing.T, dir, uuid string, data []byte) string {
	t.Helper()
	// le chemin passé à browse est <dir>/mxlive-<uuid>.mkv ; le partial réel
	// est <dir>/.mxlive-<uuid>.mkv.partial-<n>-<hex>.mkv
	nom := ".mxlive-" + uuid + ".mkv.partial-1-abc.mkv"
	chemin := filepath.Join(dir, nom)
	if err := os.WriteFile(chemin, data, 0o600); err != nil {
		t.Fatalf("écriture partial : %v", err)
	}
	return chemin
}

func TestGestionnairePauseHandoffEtReprise(t *testing.T) {
	c := nouvelleConfig(t)
	c.poserTabs(tabsJSON(ongletJSON("42", false, c.t0.Add(5*time.Second), "https://sam.test", "SAM")))
	c.exec.executer = func(ctx context.Context, args []string) (string, error) {
		if len(args) == 0 {
			return "", nil
		}
		switch args[0] {
		case "tabs":
			return tabsJSON(ongletJSON("42", false, c.t0.Add(5*time.Second), "https://sam.test", "SAM")), nil
		case "recording":
			if len(args) >= 3 && args[2] == "start" {
				creerPartiel(t, c.temp, "test-uuid", jpegA)
			}
			return "", nil
		case "screenshot":
			return string(jpegA), nil
		}
		return "", nil
	}
	g := c.gestionnaire()
	g.DebutTour()
	g.Texte("```bash\nbrowse navigate \"https://sam.test\"\n```")
	attendre(t, "première image", func() bool {
		for _, ev := range c.col.evenements() {
			if ev.Image != "" {
				return true
			}
		}
		return false
	})
	g.Texte("```bash\nbrowse handoff \"Connexion\" 42\n```")
	evs := c.col.evenements()
	var pause *Evenement
	for i := range evs {
		if evs[i].Etat == "pause" {
			pause = &evs[i]
		}
	}
	if pause == nil || pause.Message != "Pause : à toi de jouer dans Chrome" || pause.Image != "" {
		t.Fatalf("événement pause = %+v (evs=%+v)", pause, evs)
	}
	attendre(t, "cancel de notre enregistrement à la pause", func() bool {
		return c.exec.aCommande("recording 42 cancel")
	})
	avantReprise := len(c.exec.liste())
	time.Sleep(50 * time.Millisecond)
	if len(c.exec.liste()) != avantReprise {
		t.Fatalf("commandes pendant la pause : %v", c.exec.liste()[avantReprise:])
	}
	g.Texte("```bash\nbrowse snapshot --tab 42\n```")
	attendre(t, "reprise (nouveau start)", func() bool {
		return c.exec.nbCommande("recording 42 start") >= 2
	})
	g.FinTour("fin de tour")
	if !g.Attendre(500 * time.Millisecond) {
		t.Fatal("goroutine non terminée")
	}
}

func TestGestionnaireRepliSansImage(t *testing.T) {
	c := nouvelleConfig(t)
	c.poserTabs(tabsJSON(ongletJSON("42", false, c.t0.Add(5*time.Second), "https://sam.test", "SAM")))
	c.exec.executer = func(ctx context.Context, args []string) (string, error) {
		if len(args) == 0 {
			return "", nil
		}
		switch args[0] {
		case "tabs":
			return tabsJSON(ongletJSON("42", false, c.t0.Add(5*time.Second), "https://sam.test", "SAM")), nil
		case "recording":
			return "", nil // aucun fichier → pas d'image
		case "screenshot":
			return string(jpegB), nil
		}
		return "", nil
	}
	g := c.gestionnaire()
	g.DebutTour()
	g.Texte("```bash\nbrowse navigate \"https://sam.test\"\n```")
	attendre(t, "repli screenshot", func() bool { return c.exec.aCommande("screenshot 42") })
	attendre(t, "image du repli", func() bool {
		for _, ev := range c.col.evenements() {
			if strings.HasPrefix(ev.Image, "data:image/jpeg;base64,") {
				return true
			}
		}
		return false
	})
	g.FinTour("fin de tour")
	if !g.Attendre(500 * time.Millisecond) {
		t.Fatal("goroutine non terminée")
	}
	// journal : une ligne, mode repli, pas d'adresse ni de titre
	logs := strings.Join(c.col.journaux(), "\n")
	if !strings.Contains(logs, "repli") || strings.Contains(logs, "https://") || strings.Contains(logs, "SAM") {
		t.Fatalf("journal = %q", logs)
	}
}

func TestGestionnaireSAMRecordingJamaisAnnule(t *testing.T) {
	t.Run("notre enregistrement annulé puis repli", func(t *testing.T) {
		c := nouvelleConfig(t)
		tabs := tabsJSON(ongletJSON("42", false, c.t0.Add(5*time.Second), "https://sam.test", "SAM"))
		c.exec.executer = func(ctx context.Context, args []string) (string, error) {
			if len(args) == 0 {
				return "", nil
			}
			switch args[0] {
			case "tabs":
				return tabs, nil
			case "recording":
				return "", nil
			case "screenshot":
				return string(jpegA), nil
			}
			return "", nil
		}
		g := c.gestionnaire()
		g.DebutTour()
		g.Texte("```bash\nbrowse navigate \"https://sam.test\"\n```")
		attendre(t, "notre start", func() bool { return c.exec.aCommande("recording 42 start") })
		g.Texte("```bash\nbrowse recording 42 start --path sam.mkv\n```")
		attendre(t, "repli après browse recording de SAM", func() bool {
			return c.exec.aCommande("screenshot 42")
		})
		g.FinTour("fin de tour")
		if !g.Attendre(500 * time.Millisecond) {
			t.Fatal("goroutine non terminée")
		}
		if n := c.exec.nbCommande("recording 42 cancel"); n != 1 {
			t.Fatalf("cancel = %d, veux 1 (notre enregistrement seulement) : %v", n, c.exec.liste())
		}
	})

	t.Run("enregistrement de SAM déjà en cours : aucun cancel", func(t *testing.T) {
		c := nouvelleConfig(t)
		tabs := tabsJSON(ongletJSON("42", false, c.t0.Add(5*time.Second), "https://sam.test", "SAM"))
		c.exec.executer = func(ctx context.Context, args []string) (string, error) {
			if len(args) == 0 {
				return "", nil
			}
			switch args[0] {
			case "tabs":
				return tabs, nil
			case "recording":
				if len(args) >= 3 && args[2] == "start" {
					return "", errors.New("recording déjà en cours sur cet onglet")
				}
				return "", nil
			case "screenshot":
				return string(jpegA), nil
			}
			return "", nil
		}
		g := c.gestionnaire()
		g.DebutTour()
		g.Texte("```bash\nbrowse navigate \"https://sam.test\"\n```")
		attendre(t, "repli screenshot", func() bool { return c.exec.aCommande("screenshot 42") })
		g.FinTour("fin de tour")
		if !g.Attendre(500 * time.Millisecond) {
			t.Fatal("goroutine non terminée")
		}
		if n := c.exec.nbCommande("recording 42 cancel"); n != 0 {
			t.Fatalf("cancel = %d, veux 0 (enregistrement de SAM jamais annulé) : %v", n, c.exec.liste())
		}
	})
}

func TestGestionnaireRotationEtTroisEchecs(t *testing.T) {
	t.Run("trois échecs coupent l'écran", func(t *testing.T) {
		c := nouvelleConfig(t)
		tabs := tabsJSON(ongletJSON("42", false, c.t0.Add(5*time.Second), "https://sam.test", "SAM"))
		c.exec.executer = func(ctx context.Context, args []string) (string, error) {
			if len(args) == 0 {
				return "", nil
			}
			switch args[0] {
			case "tabs":
				return tabs, nil
			case "recording":
				return "", nil
			case "screenshot":
				return "", errors.New("échec")
			}
			return "", nil
		}
		g := c.gestionnaire()
		g.DebutTour()
		g.Texte("```bash\nbrowse navigate \"https://sam.test\"\n```")
		attendre(t, "fin après 3 échecs", func() bool {
			return c.exec.nbCommande("screenshot 42") >= 3 && c.col.dernierEtat() == "fin"
		})
		attendre(t, "arrêt goroutine", func() bool { return g.Attendre(500 * time.Millisecond) })
		n := c.exec.nbCommande("screenshot 42")
		time.Sleep(30 * time.Millisecond)
		if c.exec.nbCommande("screenshot 42") != n {
			t.Fatalf("nouveaux essais après coupure : %v", c.exec.liste())
		}
		if logs := strings.Join(c.col.journaux(), "\n"); !strings.Contains(logs, "3 échecs") {
			t.Fatalf("journal sans cause 3 échecs : %q", logs)
		}
	})
}

func gAvecOptions(c *configTest, modif func(*Options)) *Gestionnaire {
	// c.opts est renseigné par gestionnaire() ; construire une base si besoin.
	if c.opts.Executeur == nil {
		_ = c.gestionnaire()
	}
	o := c.opts
	modif(&o)
	g := NouveauGestionnaire(o)
	c.opts = o
	return g
}

func TestGestionnaireRotationReelle(t *testing.T) {
	c := nouvelleConfig(t)
	tabs := tabsJSON(ongletJSON("42", false, c.t0.Add(5*time.Second), "https://sam.test", "SAM"))
	var mu sync.Mutex
	n := 0
	c.exec.executer = func(ctx context.Context, args []string) (string, error) {
		if len(args) == 0 {
			return "", nil
		}
		switch args[0] {
		case "tabs":
			return tabs, nil
		case "recording":
			if len(args) >= 3 && args[2] == "start" {
				mu.Lock()
				n++
				idx := n
				mu.Unlock()
				// lire --path pour créer le partial correspondant
				var chemin string
				for i := 0; i < len(args); i++ {
					if args[i] == "--path" && i+1 < len(args) {
						chemin = args[i+1]
					}
				}
				base := filepath.Base(chemin)
				part := filepath.Join(c.temp, "."+base+".partial-1-abc.mkv")
				if err := os.WriteFile(part, jpegA, 0o600); err != nil {
					t.Errorf("partial %d : %v", idx, err)
				}
			}
			return "", nil
		}
		return "", nil
	}
	u := 0
	var umu sync.Mutex
	g := gAvecOptions(c, func(o *Options) {
		o.DureeRotation = 40 * time.Millisecond
		o.UUID = func() string {
			umu.Lock()
			defer umu.Unlock()
			u++
			return fmt.Sprintf("u%d", u)
		}
	})
	g.DebutTour()
	g.Texte("```bash\nbrowse navigate \"https://sam.test\"\n```")
	attendre(t, "deux starts après rotation", func() bool {
		return c.exec.nbCommande("recording 42 start") >= 2
	})
	attendre(t, "cancel de rotation", func() bool {
		return c.exec.nbCommande("recording 42 cancel") >= 1
	})
	g.FinTour("fin de tour")
	if !g.Attendre(500 * time.Millisecond) {
		t.Fatal("goroutine non terminée")
	}
}

func TestGestionnaireArretPrioritaireEtNettoyage(t *testing.T) {
	t.Run("arrêt pendant un enregistrement actif : cancel en arrière-plan", func(t *testing.T) {
		c := nouvelleConfig(t)
		tabs := tabsJSON(ongletJSON("42", false, c.t0.Add(5*time.Second), "https://sam.test", "SAM"))
		bloque := make(chan struct{})
		c.exec.executer = func(ctx context.Context, args []string) (string, error) {
			if len(args) == 0 {
				return "", nil
			}
			switch args[0] {
			case "tabs":
				return tabs, nil
			case "recording":
				if len(args) >= 3 && args[2] == "cancel" {
					<-bloque // cancel lent : l'arrêt ne doit pas l'attendre
				}
				return "", nil
			}
			return "", nil
		}
		g := c.gestionnaire()
		g.DebutTour()
		g.Texte("```bash\nbrowse navigate \"https://sam.test\"\n```")
		attendre(t, "start vidéo", func() bool { return c.exec.aCommande("recording 42 start") })
		debut := time.Now()
		g.Arreter("arrêt")
		duree := time.Since(debut)
		if duree > 100*time.Millisecond {
			t.Fatalf("Arreter a attendu %v (doit être immédiat)", duree)
		}
		if c.col.dernierEtat() != "fin" {
			t.Fatalf("dernier état = %q, veux fin immédiat", c.col.dernierEtat())
		}
		if g.Attendre(40 * time.Millisecond) {
			t.Fatal("goroutine terminée avant la libération du cancel ?")
		}
		close(bloque)
		if !g.Attendre(500 * time.Millisecond) {
			t.Fatal("goroutine non terminée après libération du cancel")
		}
		if !c.exec.aCommande("recording 42 cancel") {
			t.Fatalf("cancel manquant : %v", c.exec.liste())
		}
	})

	t.Run("arrêt interrompt une commande browse lente (screenshot)", func(t *testing.T) {
		c := nouvelleConfig(t)
		tabs := tabsJSON(ongletJSON("42", false, c.t0.Add(5*time.Second), "https://sam.test", "SAM"))
		annule := make(chan struct{})
		var vu sync.Once
		c.exec.executer = func(ctx context.Context, args []string) (string, error) {
			if len(args) == 0 {
				return "", nil
			}
			switch args[0] {
			case "tabs":
				return tabs, nil
			case "recording":
				if len(args) >= 3 && args[2] == "start" {
					return "", errors.New("déjà en cours") // repli direct, pas de cancel
				}
				return "", nil
			case "screenshot":
				vu.Do(func() { close(annule) })
				<-ctx.Done()
				return "", ctx.Err()
			}
			return "", nil
		}
		g := c.gestionnaire()
		g.DebutTour()
		g.Texte("```bash\nbrowse navigate \"https://sam.test\"\n```")
		<-annule
		debut := time.Now()
		g.Arreter("arrêt")
		if d := time.Since(debut); d > 100*time.Millisecond {
			t.Fatalf("Arreter a attendu %v", d)
		}
		if c.col.dernierEtat() != "fin" {
			t.Fatalf("dernier état = %q, veux fin", c.col.dernierEtat())
		}
		if !g.Attendre(500 * time.Millisecond) {
			t.Fatal("goroutine non terminée après annulation de la commande")
		}
	})
}

func TestGestionnaireVingtToursSansFuite(t *testing.T) {
	c := nouvelleConfig(t)
	tabs := tabsJSON(ongletJSON("42", false, c.t0.Add(5*time.Second), "https://sam.test", "SAM"))
	c.exec.executer = func(ctx context.Context, args []string) (string, error) {
		if len(args) == 0 {
			return "", nil
		}
		if args[0] == "tabs" {
			return tabs, nil
		}
		return "", nil
	}
	base := runtime.NumGoroutine()
	g := c.gestionnaire()
	for i := 1; i <= 20; i++ {
		g.DebutTour()
		g.Texte("```bash\nbrowse navigate \"https://sam.test\"\n```")
		attendre(t, fmt.Sprintf("start tour %d", i), func() bool {
			return c.exec.nbCommande("recording 42 start") >= i
		})
		g.FinTour("fin de tour")
		if !g.Attendre(time.Second) {
			t.Fatalf("tour %d : goroutine non terminée", i)
		}
	}
	// laisser le temps aux dernières goroutines système du runtime de sortir
	time.Sleep(30 * time.Millisecond)
	apres := runtime.NumGoroutine()
	if apres > base+2 {
		t.Fatalf("fuite de goroutines : avant %d, après %d", base, apres)
	}
	if n := c.exec.nbCommande("recording 42 cancel"); n != 20 {
		t.Fatalf("cancels = %d, veux 20", n)
	}
}

func TestGestionnaireBrowseAbsentReglageEteintEtReponseIllisible(t *testing.T) {
	t.Run("browse absent", func(t *testing.T) {
		c := nouvelleConfig(t)
		c.dispo = false
		g := c.gestionnaire()
		g.DebutTour()
		g.Texte("```bash\nbrowse navigate \"https://x.test\"\n```")
		time.Sleep(30 * time.Millisecond)
		if len(c.exec.liste()) != 0 || len(c.col.evenements()) != 0 {
			t.Fatalf("activité inattendue : cmd=%v ev=%v", c.exec.liste(), c.col.evenements())
		}
		g.FinTour("fin")
	})
	t.Run("réglage éteint", func(t *testing.T) {
		c := nouvelleConfig(t)
		c.actif = false
		c.poserTabs(tabsJSON(ongletJSON("42", false, c.t0.Add(5*time.Second), "https://sam.test", "SAM")))
		g := c.gestionnaire()
		g.DebutTour()
		g.Texte("```bash\nbrowse navigate \"https://sam.test\"\n```")
		time.Sleep(30 * time.Millisecond)
		if len(c.exec.liste()) != 0 || len(c.col.evenements()) != 0 {
			t.Fatalf("activité malgré réglage éteint : cmd=%v ev=%v", c.exec.liste(), c.col.evenements())
		}
		g.FinTour("fin")
	})
	t.Run("réponse illisible", func(t *testing.T) {
		c := nouvelleConfig(t)
		c.tabsErr = errors.New("format changé")
		g := c.gestionnaire()
		g.DebutTour()
		g.Texte("```bash\nbrowse navigate \"https://sam.test\"\n```")
		time.Sleep(60 * time.Millisecond)
		if c.exec.aCommande("recording ") {
			t.Fatalf("enregistrement lancé malgré réponse illisible : %v", c.exec.liste())
		}
		for _, ev := range c.col.evenements() {
			if ev.Image != "" {
				t.Fatalf("image émise malgré réponse illisible : %+v", ev)
			}
		}
		g.FinTour("fin")
	})
}

func TestNettoyageAuDemarrage(t *testing.T) {
	c := nouvelleConfig(t)
	c.exec.executer = func(ctx context.Context, args []string) (string, error) {
		if len(args) > 0 && args[0] == "tabs" {
			return tabsJSON(ongletJSON("42", false, c.t0, "https://x.test", "X")), nil
		}
		return "", nil
	}
	ordinaire := filepath.Join(c.temp, "mxlive-abc.mkv")
	partiel := filepath.Join(c.temp, ".mxlive-abc.mkv.partial-1-ab.mkv")
	autre := filepath.Join(c.temp, "autre.txt")
	for _, p := range []string{ordinaire, partiel, autre} {
		if err := os.WriteFile(p, []byte("x"), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	var ordre []string
	var mu sync.Mutex
	c.exec.surAppel = func(args []string, _ context.Context) {
		if len(args) > 0 && args[0] == "recording" {
			mu.Lock()
			ordre = append(ordre, "cancel")
			mu.Unlock()
		}
	}
	verrou = true
	defer func() { verrou = false }()
	c.supprimer = func(p string) error {
		mu.Lock()
		ordre = append(ordre, "remove:"+filepath.Base(p))
		v := verrou && strings.Contains(filepath.Base(p), "partial")
		mu.Unlock()
		if v {
			return errors.New("fichier verrouillé")
		}
		return os.Remove(p)
	}
	g := c.gestionnaire()
	// 1er lancement : cancel avant remove, fichier verrouillé ignoré
	g.NettoyerAuDemarrage()
	mu.Lock()
	vus := append([]string(nil), ordre...)
	mu.Unlock()
	if len(vus) < 2 || vus[0] != "cancel" {
		t.Fatalf("ordre = %v, veux cancel avant remove", vus)
	}
	if _, err := os.Stat(ordinaire); !os.IsNotExist(err) {
		t.Fatalf("mxlive-abc.mkv non supprimé (err=%v)", err)
	}
	if _, err := os.Stat(autre); err != nil {
		t.Fatalf("autre.txt supprimé ! err=%v", err)
	}
	if _, err := os.Stat(partiel); err != nil {
		t.Fatalf("partial verrouillé devrait rester : %v", err)
	}
	// 2e lancement : le fichier resté est réessayé et supprimé
	verrou = false
	g.NettoyerAuDemarrage()
	if _, err := os.Stat(partiel); !os.IsNotExist(err) {
		t.Fatalf("partial non réessayé au lancement suivant (err=%v)", err)
	}
	if c.exec.nbCommande("recording 42 cancel") < 2 {
		t.Fatalf("cancel pas rejoué : %v", c.exec.liste())
	}
}

var verrou bool

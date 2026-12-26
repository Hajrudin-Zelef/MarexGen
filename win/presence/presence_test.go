package presence

// Tests du moteur de présence (lot 16C) : horloge fausse, catalogue
// factice injecté, aucune sonde réelle, aucun internet.

import (
	"errors"
	"os"
	"path/filepath"
	"sync"
	"testing"
	"time"
)

type horlogeFausse struct {
	mu sync.Mutex
	t  time.Time
}

func (h *horlogeFausse) maintenant() time.Time {
	h.mu.Lock()
	defer h.mu.Unlock()
	return h.t
}

func (h *horlogeFausse) avancer(d time.Duration) {
	h.mu.Lock()
	h.t = h.t.Add(d)
	h.mu.Unlock()
}

func catalogueTest() []MessageEcrit {
	return []MessageEcrit{
		{ID: "a-gen-1", Sorte: SorteAstuce, Texte: "Astuce générale 1"},
		{ID: "a-win-1", Sorte: SorteAstuce, Categorie: CategorieWindows, Texte: "Astuce Windows 1"},
		{ID: "a-win-2", Sorte: SorteAstuce, Categorie: CategorieWindows, Texte: "Astuce Windows 2"},
		{ID: "a-off-1", Sorte: SorteAstuce, Categorie: CategorieOffice, Texte: "Astuce Office 1"},
		{ID: "a-nav-1", Sorte: SorteAstuce, Categorie: CategorieNavigateur, Texte: "Astuce navigateur 1"},
		{ID: "a-mgx-1", Sorte: SorteAstuce, Categorie: CategorieMarexGen, Texte: "Astuce MarexGen 1"},
		{ID: "be-1", Sorte: SorteBienEtre, Texte: "Bien-être 1"},
		{ID: "be-2", Sorte: SorteBienEtre, Texte: "Bien-être 2"},
		{ID: "pv-1", Sorte: SorteProverbe, Texte: "Proverbe 1", Origine: "Origine 1"},
		{ID: "pv-2", Sorte: SorteProverbe, Texte: "Proverbe 2", Origine: "Origine 2"},
	}
}

type banc struct {
	moteur   *Moteur
	horloge  *horlogeFausse
	dossier  string
	affiches []Message
	notifies []Message
	deps     *Dependances
}

// nouveauBanc : moteur prêt à montrer (10 h du matin, aucun
// silence), catalogue factice, un article d'info.
func nouveauBanc(t *testing.T) *banc {
	t.Helper()
	b := &banc{
		horloge: &horlogeFausse{t: time.Date(2026, 12, 26, 10, 0, 0, 0, time.Local)},
		dossier: t.TempDir(),
	}
	deps := Dependances{
		Maintenant: b.horloge.maintenant,
		Messages:   catalogueTest,
		Articles: func() []ArticleInfo {
			return []ArticleInfo{{
				ID: "art-1", Titre: "Titre info", Texte: "Texte info",
				Source: "Source info", Image: "http://127.0.0.1/image",
				Sujet: "tech", Lien: "https://exemple.invalid/article",
			}}
		},
		Afficher:      func(msg Message) { b.affiches = append(b.affiches, msg) },
		Notifier:      func(msg Message) bool { b.notifies = append(b.notifies, msg); return true },
		FenetreCachee: func() bool { return false },
		Deverrouille:  func() bool { return true },
		PleinEcran:    func() (bool, error) { return false, nil },
		MicroCamera:   func() (bool, error) { return false, nil },
		Inactivite:    func() (time.Duration, error) { return 0, nil },
		AppliOuverte:  func() (string, error) { return "", errors.New("inconnue") },
		AlerteRecente: func() bool { return false },
		SamActif:      func() bool { return false },
	}
	b.deps = &deps
	b.moteur = NouveauMoteur(b.dossier, deps)
	return b
}

// cycle : avance d'un créneau (fréquence par défaut 10 min) et
// fait un passage.
func (b *banc) cycle() bool {
	b.horloge.avancer(10 * time.Minute)
	return b.moteur.Verifier()
}

func (b *banc) dernierAffiche(t *testing.T) Message {
	t.Helper()
	if len(b.affiches) == 0 {
		t.Fatal("aucun message affiché")
	}
	return b.affiches[len(b.affiches)-1]
}

func TestAlternanceQuatreSortes(t *testing.T) {
	b := nouveauBanc(t)
	attendues := []Sorte{SorteAstuce, SorteBienEtre, SorteProverbe, SorteInfo, SorteAstuce}
	for i, sorte := range attendues {
		if !b.cycle() {
			t.Fatalf("cycle %d : rien montré", i)
		}
		if got := b.dernierAffiche(t).Sorte; got != sorte {
			t.Fatalf("cycle %d : sorte %q, veux %q", i, got, sorte)
		}
	}
	// Info : champs transmis, id préfixé.
	info := b.affiches[3]
	if info.ID != "info:art-1" || info.Titre != "Titre info" ||
		info.Source != "Source info" || info.Sujet != "tech" ||
		info.Lien == "" || info.Image == "" {
		t.Fatalf("info mal transmise : %+v", info)
	}
	// Proverbe : origine transmise.
	if b.affiches[2].Origine != "Origine 1" {
		t.Fatalf("origine proverbe : %+v", b.affiches[2])
	}
	// Jamais deux fois le même id dans la séquence.
	vus := map[string]bool{}
	for _, msg := range b.affiches {
		if vus[msg.ID] {
			t.Fatalf("message répété : %s", msg.ID)
		}
		vus[msg.ID] = true
	}
}

func TestAlternanceSortesDesactiveesEtInfoVide(t *testing.T) {
	b := nouveauBanc(t)
	r := b.moteur.Reglages()
	r.Astuce, r.BienEtre = false, false
	b.moteur.DefinirReglages(r)
	for i, sorte := range []Sorte{SorteProverbe, SorteInfo, SorteProverbe, SorteInfo} {
		if !b.cycle() || b.dernierAffiche(t).Sorte != sorte {
			t.Fatalf("cycle %d : %+v", i, b.affiches)
		}
	}

	// Info sans article : sorte sautée dans le même créneau.
	b2 := nouveauBanc(t)
	b2.deps.Articles = func() []ArticleInfo { return nil }
	b2.moteur = NouveauMoteur(b2.dossier, *b2.deps)
	for i, sorte := range []Sorte{SorteAstuce, SorteBienEtre, SorteProverbe, SorteAstuce} {
		if !b2.cycle() || b2.dernierAffiche(t).Sorte != sorte {
			t.Fatalf("info vide, cycle %d : %+v", i, b2.affiches)
		}
	}
}

func TestPasDeMessageAvantLeCreneau(t *testing.T) {
	b := nouveauBanc(t)
	b.horloge.avancer(9 * time.Minute)
	if b.moteur.Verifier() {
		t.Fatal("message avant le créneau")
	}
	b.horloge.avancer(time.Minute)
	if !b.moteur.Verifier() {
		t.Fatal("rien au créneau")
	}
	// Pas de rafale : un second passage immédiat ne montre rien.
	if b.moteur.Verifier() {
		t.Fatal("rafale après le créneau")
	}
}

func TestNonRepetitionApresRedemarrage(t *testing.T) {
	b := nouveauBanc(t)
	r := b.moteur.Reglages()
	r.BienEtre, r.Proverbe, r.Info = false, false, false
	b.moteur.DefinirReglages(r)
	if !b.cycle() {
		t.Fatal("premier message absent")
	}
	premier := b.dernierAffiche(t).ID
	if _, err := os.Stat(filepath.Join(b.dossier, "etat.json")); err != nil {
		t.Fatalf("etat.json absent : %v", err)
	}
	// Redémarrage : nouveau moteur, même dossier.
	b.moteur = NouveauMoteur(b.dossier, *b.deps)
	if !b.cycle() {
		t.Fatal("message après redémarrage absent")
	}
	if b.dernierAffiche(t).ID == premier {
		t.Fatalf("répétition après redémarrage : %s", premier)
	}
	// Réglages relus : seule l'astuce est active.
	if r := b.moteur.Reglages(); r.BienEtre || r.Proverbe || r.Info || !r.Astuce {
		t.Fatalf("réglages relus : %+v", r)
	}
}

func TestEpuisementPlusAncienRepris(t *testing.T) {
	b := nouveauBanc(t)
	b.deps.Messages = func() []MessageEcrit {
		return []MessageEcrit{
			{ID: "x-1", Sorte: SorteAstuce, Texte: "Un"},
			{ID: "x-2", Sorte: SorteAstuce, Texte: "Deux"},
		}
	}
	b.moteur = NouveauMoteur(b.dossier, *b.deps)
	r := b.moteur.Reglages()
	r.BienEtre, r.Proverbe, r.Info = false, false, false
	b.moteur.DefinirReglages(r)
	for i, id := range []string{"x-1", "x-2", "x-1", "x-2", "x-1"} {
		if !b.cycle() || b.dernierAffiche(t).ID != id {
			t.Fatalf("cycle %d : %+v, veux %s", i, b.affiches, id)
		}
	}
}

func TestPasInteresseJamaisRepropose(t *testing.T) {
	b := nouveauBanc(t)
	b.deps.Messages = func() []MessageEcrit {
		return []MessageEcrit{
			{ID: "x-1", Sorte: SorteAstuce, Texte: "Un"},
			{ID: "x-2", Sorte: SorteAstuce, Texte: "Deux"},
		}
	}
	b.moteur = NouveauMoteur(b.dossier, *b.deps)
	r := b.moteur.Reglages()
	r.BienEtre, r.Proverbe, r.Info = false, false, false
	b.moteur.DefinirReglages(r)
	if !b.cycle() || b.dernierAffiche(t).ID != "x-1" {
		t.Fatalf("premier : %+v", b.affiches)
	}
	b.moteur.PasInteresse("x-1")
	// Même après épuisement et redémarrage, x-1 ne revient pas.
	b.moteur = NouveauMoteur(b.dossier, *b.deps)
	for i := 0; i < 3; i++ {
		if !b.cycle() || b.dernierAffiche(t).ID != "x-2" {
			t.Fatalf("cycle %d après refus : %+v", i, b.affiches)
		}
	}
	// Tout refusé : rien, sans erreur.
	b.moteur.PasInteresse("x-2")
	if b.cycle() {
		t.Fatal("message alors que tout est refusé")
	}
}

func TestSilences(t *testing.T) {
	errSonde := errors.New("illisible")
	cas := []struct {
		nom   string
		muter func(b *banc)
		lever func(b *banc)
	}{
		{"plein écran", func(b *banc) {
			b.moteur.deps.PleinEcran = func() (bool, error) { return true, nil }
		}, func(b *banc) {
			b.moteur.deps.PleinEcran = func() (bool, error) { return false, nil }
		}},
		{"plein écran illisible", func(b *banc) {
			b.moteur.deps.PleinEcran = func() (bool, error) { return false, errSonde }
		}, func(b *banc) {
			b.moteur.deps.PleinEcran = func() (bool, error) { return false, nil }
		}},
		{"micro ou caméra", func(b *banc) {
			b.moteur.deps.MicroCamera = func() (bool, error) { return true, nil }
		}, func(b *banc) {
			b.moteur.deps.MicroCamera = func() (bool, error) { return false, nil }
		}},
		{"micro illisible", func(b *banc) {
			b.moteur.deps.MicroCamera = func() (bool, error) { return false, errSonde }
		}, func(b *banc) {
			b.moteur.deps.MicroCamera = func() (bool, error) { return false, nil }
		}},
		{"inactivité 5 min", func(b *banc) {
			b.moteur.deps.Inactivite = func() (time.Duration, error) { return 5 * time.Minute, nil }
		}, func(b *banc) {
			b.moteur.deps.Inactivite = func() (time.Duration, error) { return time.Minute, nil }
		}},
		{"inactivité illisible", func(b *banc) {
			b.moteur.deps.Inactivite = func() (time.Duration, error) { return 0, errSonde }
		}, func(b *banc) {
			b.moteur.deps.Inactivite = func() (time.Duration, error) { return 0, nil }
		}},
		{"coffre verrouillé", func(b *banc) {
			b.moteur.deps.Deverrouille = func() bool { return false }
		}, func(b *banc) {
			b.moteur.deps.Deverrouille = func() bool { return true }
		}},
		{"SAM occupé (écran)", func(b *banc) {
			b.moteur.DefinirSamActif(true)
		}, func(b *banc) {
			b.moteur.DefinirSamActif(false)
		}},
		{"SAM occupé (tour Go)", func(b *banc) {
			b.moteur.deps.SamActif = func() bool { return true }
		}, func(b *banc) {
			b.moteur.deps.SamActif = func() bool { return false }
		}},
		{"alerte récente", func(b *banc) {
			b.moteur.deps.AlerteRecente = func() bool { return true }
		}, func(b *banc) {
			b.moteur.deps.AlerteRecente = func() bool { return false }
		}},
		{"désactivée", func(b *banc) {
			r := b.moteur.Reglages()
			r.Active = false
			b.moteur.DefinirReglages(r)
		}, func(b *banc) {
			r := b.moteur.Reglages()
			r.Active = true
			b.moteur.DefinirReglages(r)
		}},
	}
	for _, c := range cas {
		t.Run(c.nom, func(t *testing.T) {
			b := nouveauBanc(t)
			c.muter(b)
			if b.cycle() {
				t.Fatalf("message malgré le silence %q", c.nom)
			}
			c.lever(b)
			// Pas de rattrapage immédiat : le créneau sauté est perdu.
			if b.moteur.Verifier() {
				t.Fatal("rattrapage en rafale après le silence")
			}
			if !b.cycle() {
				t.Fatal("rien au créneau suivant la levée du silence")
			}
		})
	}
}

func TestSilenceDemarrageEtVeille(t *testing.T) {
	b := nouveauBanc(t)
	// Créneau forcé pendant le silence de démarrage (3 min).
	b.horloge.avancer(time.Minute)
	b.moteur.mu.Lock()
	b.moteur.prochain = b.horloge.maintenant()
	b.moteur.mu.Unlock()
	if b.moteur.Verifier() {
		t.Fatal("message pendant le silence de démarrage")
	}
	if !b.cycle() {
		t.Fatal("rien après le silence de démarrage")
	}
	// Sortie de veille : silence de 3 minutes.
	b.moteur.noterVeille()
	b.moteur.mu.Lock()
	b.moteur.prochain = b.horloge.maintenant()
	b.moteur.mu.Unlock()
	if b.moteur.Verifier() {
		t.Fatal("message juste après la veille")
	}
	if !b.cycle() {
		t.Fatal("rien après le silence de veille")
	}
}

func TestSamActifExpire(t *testing.T) {
	b := nouveauBanc(t)
	b.moteur.DefinirSamActif(true)
	if b.cycle() {
		t.Fatal("message pendant que SAM est actif")
	}
	// Sans renouvellement, l'état expire (10 min) : au créneau
	// suivant, la présence reparle.
	if !b.cycle() {
		t.Fatal("SAM actif jamais expiré")
	}
}

func TestNuitBornes(t *testing.T) {
	heure := func(h, min int) time.Time {
		return time.Date(2026, 12, 26, h, min, 0, 0, time.Local)
	}
	r := ReglagesDefaut() // 22 → 7
	for _, c := range []struct {
		t    time.Time
		nuit bool
	}{
		{heure(21, 59), false}, {heure(22, 0), true},
		{heure(23, 59), true}, {heure(0, 0), true},
		{heure(6, 59), true}, {heure(7, 0), false},
		{heure(12, 0), false},
	} {
		if got := r.enNuit(c.t); got != c.nuit {
			t.Fatalf("enNuit(%s) = %v, veux %v", c.t.Format("15:04"), got, c.nuit)
		}
	}
	// Fenêtre dans la même journée, et nuit désactivée.
	r.NuitDebut, r.NuitFin = 1, 5
	if !r.enNuit(heure(1, 0)) || !r.enNuit(heure(4, 59)) ||
		r.enNuit(heure(5, 0)) || r.enNuit(heure(0, 59)) {
		t.Fatal("nuit 1 h → 5 h mal bornée")
	}
	r.NuitDebut, r.NuitFin = 22, 22
	if r.enNuit(heure(22, 0)) || r.enNuit(heure(3, 0)) {
		t.Fatal("début == fin doit désactiver la nuit")
	}
	// Cycle de nuit : silence, puis reprise le matin sans rafale.
	b := nouveauBanc(t)
	b.horloge.t = heure(23, 0)
	b.moteur = NouveauMoteur(b.dossier, *b.deps)
	if b.cycle() {
		t.Fatal("message la nuit")
	}
	b.horloge.t = heure(7, 0).AddDate(0, 0, 1)
	b.moteur.mu.Lock()
	b.moteur.prochain = b.horloge.maintenant()
	b.moteur.silenceJusqua = time.Time{}
	b.moteur.mu.Unlock()
	if !b.moteur.Verifier() {
		t.Fatal("rien au matin")
	}
}

func TestReglagesDefautsPartielCorrompu(t *testing.T) {
	b := nouveauBanc(t)
	if r := b.moteur.Reglages(); r != ReglagesDefaut() {
		t.Fatalf("défauts sans fichier : %+v", r)
	}
	// Fichier partiel : champs absents = défauts, 0 est une heure.
	dossier := t.TempDir()
	partiel := `{"reglages":{"active":false,"nuitDebut":0,"frequenceMinutes":30}}`
	if err := os.WriteFile(filepath.Join(dossier, "etat.json"), []byte(partiel), 0o644); err != nil {
		t.Fatal(err)
	}
	m := NouveauMoteur(dossier, *b.deps)
	r := m.Reglages()
	if r.Active || r.NuitDebut != 0 || r.FrequenceMinutes != 30 ||
		r.NuitFin != 7 || !r.Astuce || !r.Info {
		t.Fatalf("fichier partiel : %+v", r)
	}
	// Fichier corrompu : défauts, original écarté.
	dossier2 := t.TempDir()
	if err := os.WriteFile(filepath.Join(dossier2, "etat.json"), []byte("{pas du json"), 0o644); err != nil {
		t.Fatal(err)
	}
	m2 := NouveauMoteur(dossier2, *b.deps)
	if r := m2.Reglages(); r != ReglagesDefaut() {
		t.Fatalf("fichier corrompu : %+v", r)
	}
	if _, err := os.Stat(filepath.Join(dossier2, "etat.json.corrompu")); err != nil {
		t.Fatalf("fichier corrompu non écarté : %v", err)
	}
}

func TestDefinirReglagesBornesEtPausePreservee(t *testing.T) {
	b := nouveauBanc(t)
	r := b.moteur.Pause("1h")
	if r.PauseJusqua == "" {
		t.Fatal("pause 1h sans échéance")
	}
	// L'écran renvoie des réglages avec une pause périmée : ignorée.
	entree := ReglagesDefaut()
	entree.FrequenceMinutes = 15
	entree.NuitDebut = 24
	entree.NuitFin = -1
	entree.PauseJusqua = ""
	got := b.moteur.DefinirReglages(entree)
	if got.FrequenceMinutes != 30 || got.NuitDebut != 22 || got.NuitFin != 7 {
		t.Fatalf("bornes : %+v", got)
	}
	if got.PauseJusqua != r.PauseJusqua {
		t.Fatalf("pause écrasée par DefinirReglages : %+v", got)
	}
	for entree, veux := range map[int]int{5: 10, 10: 10, 29: 30, 31: 60, 600: 60} {
		e := ReglagesDefaut()
		e.FrequenceMinutes = entree
		if got := b.moteur.DefinirReglages(e).FrequenceMinutes; got != veux {
			t.Fatalf("fréquence %d → %d, veux %d", entree, got, veux)
		}
	}
}

func TestPauseModes(t *testing.T) {
	b := nouveauBanc(t)
	depart := b.horloge.maintenant()
	r := b.moteur.Pause("1h")
	fin, err := time.Parse(time.RFC3339, r.PauseJusqua)
	if err != nil || !fin.Equal(depart.Add(time.Hour)) {
		t.Fatalf("pause 1h : %q", r.PauseJusqua)
	}
	if b.cycle() {
		t.Fatal("message en pause")
	}
	// Après la pause, le créneau suivant parle (pas de rafale).
	b.horloge.avancer(time.Hour)
	if !b.cycle() {
		t.Fatal("rien après la pause d'une heure")
	}
	if r := b.moteur.Reglages(); r.PauseJusqua != "" {
		t.Fatalf("pause expirée encore affichée : %+v", r)
	}
	// Demain : lendemain à l'heure de fin de nuit (7 h).
	r = b.moteur.Pause("demain")
	fin, err = time.Parse(time.RFC3339, r.PauseJusqua)
	maintenant := b.horloge.maintenant()
	veut := time.Date(maintenant.Year(), maintenant.Month(), maintenant.Day()+1,
		7, 0, 0, 0, maintenant.Location())
	if err != nil || !fin.Equal(veut) {
		t.Fatalf("pause demain : %q, veux %s", r.PauseJusqua, veut.Format(time.RFC3339))
	}
	// Reprendre : pause effacée, pas de message immédiat.
	r = b.moteur.Pause("reprendre")
	if r.PauseJusqua != "" {
		t.Fatalf("reprendre : %+v", r)
	}
	if b.moteur.Verifier() {
		t.Fatal("message immédiat à la reprise")
	}
	if !b.cycle() {
		t.Fatal("rien au créneau après reprise")
	}
	// Mode inconnu : rien ne change.
	if r := b.moteur.Pause("nimporte"); r.PauseJusqua != "" {
		t.Fatalf("mode inconnu : %+v", r)
	}
}

func TestPrioriteAppliOuverte(t *testing.T) {
	cas := []struct {
		processus string
		id        string
	}{
		{"WINWORD.EXE", "a-off-1"},
		{"chrome.exe", "a-nav-1"},
		{"MarexGen.exe", "a-mgx-1"},
		{"explorer.exe", "a-win-1"},
		{"application-inconnue.exe", "a-gen-1"}, // rotation
	}
	for _, c := range cas {
		b := nouveauBanc(t)
		processus := c.processus
		b.deps.AppliOuverte = func() (string, error) { return processus, nil }
		b.moteur = NouveauMoteur(b.dossier, *b.deps)
		if !b.cycle() || b.dernierAffiche(t).ID != c.id {
			t.Fatalf("%s : %+v, veux %s", c.processus, b.affiches, c.id)
		}
	}
	// Non-répétition avant catégorie : l'astuce Office déjà vue ne
	// revient pas tant qu'une autre astuce n'a jamais été vue.
	b := nouveauBanc(t)
	b.deps.AppliOuverte = func() (string, error) { return "WINWORD.EXE", nil }
	b.moteur = NouveauMoteur(b.dossier, *b.deps)
	r := b.moteur.Reglages()
	r.BienEtre, r.Proverbe, r.Info = false, false, false
	b.moteur.DefinirReglages(r)
	if !b.cycle() || b.dernierAffiche(t).ID != "a-off-1" {
		t.Fatalf("office d'abord : %+v", b.affiches)
	}
	if !b.cycle() || b.dernierAffiche(t).ID == "a-off-1" {
		t.Fatalf("répétition office avant épuisement : %+v", b.affiches)
	}
}

func TestCategoriePourProcessus(t *testing.T) {
	for processus, veux := range map[string]string{
		"chrome.exe": CategorieNavigateur,
		`C:\Program Files\Google\Chrome\Application\chrome.exe`: CategorieNavigateur,
		"EXCEL.EXE":          CategorieOffice,
		"soffice.bin":        "",
		"MarexGen.exe":       CategorieMarexGen,
		"SystemSettings.exe": CategorieWindows,
		"":                   "",
		"outil-maison.exe":   "",
	} {
		if got := CategoriePourProcessus(processus); got != veux {
			t.Fatalf("CategoriePourProcessus(%q) = %q, veux %q", processus, got, veux)
		}
	}
}

func TestNotificationSansEmpilement(t *testing.T) {
	b := nouveauBanc(t)
	b.deps.FenetreCachee = func() bool { return true }
	b.moteur = NouveauMoteur(b.dossier, *b.deps)
	if !b.cycle() || len(b.notifies) != 1 || len(b.affiches) != 0 {
		t.Fatalf("première bulle : notifies=%+v affiches=%+v", b.notifies, b.affiches)
	}
	// Cycle rapproché forcé : pas de seconde bulle (délai minimal),
	// et le message sauté n'est pas marqué vu.
	b.horloge.avancer(time.Minute)
	b.moteur.mu.Lock()
	b.moteur.prochain = b.horloge.maintenant()
	b.moteur.mu.Unlock()
	if b.moteur.Verifier() || len(b.notifies) != 1 {
		t.Fatal("bulle empilée sur la précédente")
	}
	// Bulle fermée : la suivante peut partir au créneau forcé.
	b.moteur.Fermer(b.notifies[0].ID)
	b.moteur.mu.Lock()
	b.moteur.prochain = b.horloge.maintenant()
	b.moteur.mu.Unlock()
	if !b.moteur.Verifier() || len(b.notifies) != 2 {
		t.Fatal("bulle refusée après fermeture de la précédente")
	}
	if b.notifies[1].ID == b.notifies[0].ID {
		t.Fatal("même message notifié deux fois")
	}
}

func TestNotificationRefuseeNonVue(t *testing.T) {
	b := nouveauBanc(t)
	b.deps.FenetreCachee = func() bool { return true }
	part := false
	b.deps.Notifier = func(msg Message) bool {
		if part {
			b.notifies = append(b.notifies, msg)
		}
		return part
	}
	b.moteur = NouveauMoteur(b.dossier, *b.deps)
	if b.cycle() {
		t.Fatal("bulle comptée partie alors que Windows l'a refusée")
	}
	part = true
	if !b.cycle() || len(b.notifies) != 1 {
		t.Fatal("message perdu après refus de bulle")
	}
	// Le même message revient (il n'avait pas été vu).
	if b.notifies[0].ID != "a-gen-1" {
		t.Fatalf("message reproposé : %s", b.notifies[0].ID)
	}
}

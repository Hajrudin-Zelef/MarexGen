package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

// Modes de fenêtre : runtime fenêtre factice qui enregistre les appels.

type fenetreFactice struct {
	taille        [2]int
	position      [2]int
	tailleMin     [2]int
	devant        bool
	maximisee     bool
	maximisations int
	zone          [4]int
	echelle       float64
	opacite       int
	reduite       bool
	normale       [2]int // sa place avant d'être réduite
}

func (f *fenetreFactice) Taille() (int, int)        { return f.taille[0], f.taille[1] }
func (f *fenetreFactice) Position() (int, int)      { return f.position[0], f.position[1] }
func (f *fenetreFactice) DefinirTaille(l, h int)    { f.taille = [2]int{l, h} }
func (f *fenetreFactice) DefinirPosition(x, y int)  { f.position = [2]int{x, y} }
func (f *fenetreFactice) DefinirTailleMin(l, h int) { f.tailleMin = [2]int{l, h} }
func (f *fenetreFactice) ToujoursDevant(d bool)     { f.devant = d }
func (f *fenetreFactice) Maximisee() bool           { return f.maximisee }
func (f *fenetreFactice) Maximiser() {
	f.maximisee = true
	f.maximisations++
}
func (f *fenetreFactice) DeMaximiser()          { f.maximisee = false }
func (f *fenetreFactice) Reduite() (bool, bool) { return f.reduite, false }
func (f *fenetreFactice) Derouler() {
	if f.reduite {
		f.reduite, f.position = false, f.normale
	}
}
func (f *fenetreFactice) Opacite(p int) { f.opacite = p }
func (f *fenetreFactice) Echelle() float64 {
	if f.echelle == 0 {
		return 1
	}
	return f.echelle
}
func (f *fenetreFactice) ZoneTravail() (int, int, int, int, bool) {
	return f.zone[0], f.zone[1], f.zone[2], f.zone[3], true
}

func appCompact(t *testing.T) (*App, *fenetreFactice, *emetteurFactice) {
	t.Helper()
	app, _, _, emi := nouvelleAppDeTest(t)
	rt := &fenetreFactice{
		taille:   [2]int{1200, 800},
		position: [2]int{100, 50},
		zone:     [4]int{0, 0, 1920, 1040}, // 1080 - barre des tâches
		opacite:  100,
	}
	app.fenetreRuntime = rt
	app.dossierFenetre = t.TempDir()
	return app, rt, emi
}

func TestCompactPanneauLateralParDefaut(t *testing.T) {
	app, rt, _ := appCompact(t)
	app.BasculerCompact(true)
	if rt.taille != [2]int{420, 1040 - 24} || rt.tailleMin != [2]int{320, 300} || !rt.devant {
		t.Fatalf("compact : taille %v min %v devant %v", rt.taille, rt.tailleMin, rt.devant)
	}
	if rt.position != [2]int{1920 - 420 - 12, 12} {
		t.Fatalf("position = %v, attendu collé à droite, en haut de la zone", rt.position)
	}
	if app.fenetre.modeActuel() != modeCompact {
		t.Fatal("mode compact non posé")
	}
}

func TestCompactPanneauLateralDPI(t *testing.T) {
	app, rt, _ := appCompact(t)
	rt.echelle = 1.5
	rt.zone = [4]int{0, 0, 2880, 1560} // 1920×1080 à 150 %, physique
	app.BasculerCompact(true)
	// Marge 12 → 18 physiques ; hauteur logique (1560-36)/1,5 = 1016.
	if rt.taille != [2]int{420, 1016} {
		t.Fatalf("taille à 150 %% = %v", rt.taille)
	}
	if rt.position != [2]int{2880 - 630 - 18, 18} {
		t.Fatalf("position à 150 %% = %v", rt.position)
	}
}

func TestCompactAllerRetourEtMemoire(t *testing.T) {
	app, rt, _ := appCompact(t)
	app.BasculerCompact(true)
	// Redimensionné et déplacé à la souris.
	rt.position = [2]int{500, 100}
	rt.taille = [2]int{360, 600}
	app.BasculerCompact(false)
	if rt.taille != [2]int{1200, 800} || rt.position != [2]int{100, 50} || rt.devant || rt.tailleMin != [2]int{0, 0} {
		t.Fatalf("restauration : taille %v position %v devant %v min %v", rt.taille, rt.position, rt.devant, rt.tailleMin)
	}
	brut, err := os.ReadFile(filepath.Join(app.dossierFenetre, "fenetre.json"))
	if err != nil {
		t.Fatalf("fenetre.json non écrit : %v", err)
	}
	var f fichierFenetre
	if err := json.Unmarshal(brut, &f); err != nil || f.X != 500 || f.L != 360 || f.H != 600 {
		t.Fatalf("fenetre.json = %s (%v)", brut, err)
	}
	// Relu par une nouvelle app (redémarrage) : même géométrie.
	app2, rt2, _ := appCompact(t)
	app2.dossierFenetre = app.dossierFenetre
	app2.chargerFenetre()
	app2.BasculerCompact(true)
	if rt2.position != [2]int{500, 100} || rt2.taille != [2]int{360, 600} {
		t.Fatalf("géométrie relue : position %v taille %v", rt2.position, rt2.taille)
	}
}

func TestCompactAncienFichierPositionSeule(t *testing.T) {
	app, rt, _ := appCompact(t)
	os.WriteFile(filepath.Join(app.dossierFenetre, "fenetre.json"), []byte(`{"x":10,"y":10}`), 0o600)
	app.chargerFenetre()
	app.BasculerCompact(true)
	if rt.taille != [2]int{420, 1016} {
		t.Fatalf("ancien fichier sans taille → défaut attendu, obtenu %v", rt.taille)
	}
}

func TestCompactMemoireHorsEcran(t *testing.T) {
	app, rt, _ := appCompact(t)
	app.geoCompacte = &geometrieCompacte{X: 5000, Y: 5000, L: 400, H: 600}
	app.BasculerCompact(true)
	if rt.position != [2]int{1920 - 420 - 12, 12} {
		t.Fatalf("position = %v, attendu défaut", rt.position)
	}
}

func TestCompactRetourMaximise(t *testing.T) {
	app, rt, _ := appCompact(t)
	rt.maximisee = true
	app.BasculerCompact(true)
	if rt.maximisee {
		t.Fatal("la fenêtre agrandie doit être dés-agrandie avant SetSize")
	}
	app.BasculerCompact(false)
	if rt.maximisations != 1 || !rt.maximisee {
		t.Fatalf("maximisations = %d, attendu 1", rt.maximisations)
	}
}

func TestMiniEtRetourCompact(t *testing.T) {
	app, rt, emi := appCompact(t)
	app.BasculerCompact(true)
	rt.position = [2]int{700, 40}
	rt.taille = [2]int{400, 700}
	app.DefinirMode(modeMini)
	if rt.taille != [2]int{300, 56} || rt.tailleMin != [2]int{0, 0} || !rt.devant || rt.opacite != 100 {
		t.Fatalf("mini : taille %v min %v devant %v opacité %d", rt.taille, rt.tailleMin, rt.devant, rt.opacite)
	}
	if rt.position != [2]int{1920 - 300 - 12, 1040 - 56 - 12} {
		t.Fatalf("mini position = %v", rt.position)
	}
	app.DefinirMode(modeCompact)
	if rt.position != [2]int{700, 40} || rt.taille != [2]int{400, 700} {
		t.Fatalf("retour compact : position %v taille %v", rt.position, rt.taille)
	}
	// Mini → complet : la taille complète d'avant le compact revient.
	app.DefinirMode(modeMini)
	app.DefinirMode(modeComplet)
	if rt.taille != [2]int{1200, 800} || rt.position != [2]int{100, 50} {
		t.Fatalf("mini → complet : taille %v position %v", rt.taille, rt.position)
	}
	if !emi.aEmis("fenetre:mode") {
		t.Fatal("événement fenetre:mode non émis")
	}
	app.DefinirMode("nimporte") // ignoré
	if app.fenetre.modeActuel() != modeComplet {
		t.Fatal("mode inconnu accepté")
	}
}

func TestOpacite(t *testing.T) {
	app, rt, _ := appCompact(t)
	app.DefinirOpacite(60) // en complet : mémorisée, pas appliquée
	if rt.opacite != 100 {
		t.Fatalf("opacité appliquée en complet : %d", rt.opacite)
	}
	app.BasculerCompact(true)
	if rt.opacite != 60 {
		t.Fatalf("compact : opacité %d, attendu 60", rt.opacite)
	}
	app.DefinirOpacite(10) // bornée à 30
	if rt.opacite != 30 || app.Opacite() != 30 {
		t.Fatalf("opacité bornée : %d / %d", rt.opacite, app.Opacite())
	}
	app.BasculerCompact(false)
	if rt.opacite != 100 {
		t.Fatalf("retour complet : opacité %d, attendu 100", rt.opacite)
	}
	app2, _, _ := appCompact(t)
	app2.dossierFenetre = app.dossierFenetre
	app2.chargerFenetre()
	if app2.Opacite() != 30 {
		t.Fatalf("opacité relue = %d, attendu 30", app2.Opacite())
	}
}

func TestBasculesConcurrentes(t *testing.T) {
	app, rt, _ := appCompact(t)
	fini := make(chan struct{})
	modes := []string{modeCompact, modeMini, modeCompact, modeMini}
	for i := 0; i < 16; i++ {
		m := modes[i%len(modes)]
		go func() { app.DefinirMode(m); fini <- struct{}{} }()
	}
	for i := 0; i < 16; i++ {
		<-fini
	}
	app.DefinirMode(modeComplet)
	if rt.taille != [2]int{1200, 800} {
		t.Fatalf("taille complète écrasée par une bascule concurrente : %v", rt.taille)
	}
}

func TestTourDebutCacheAfficheCompact(t *testing.T) {
	app, _, _ := appCompact(t)
	appele := 0
	app.surAfficherCompact = func() { appele++ }
	app.fenetre.definirCache(true)
	app.distribuer(map[string]any{"name": "tour_debut"})
	if appele != 1 {
		t.Fatalf("surAfficherCompact = %d appels, attendu 1", appele)
	}
	app.fenetre.definirCache(false)
	app.distribuer(map[string]any{"name": "tour_debut"})
	if appele != 1 {
		t.Fatalf("surAfficherCompact = %d appels fenêtre visible, attendu 1", appele)
	}
}

func TestPasDeBulleCompactOuMiniVisible(t *testing.T) {
	app, _, _ := appCompact(t)
	notif := &notifieurFactice{}
	app.notifieur = notif
	for _, m := range []string{modeCompact, modeMini} {
		app.DefinirMode(m)
		app.distribuer(map[string]any{"name": "tour_debut"})
		app.distribuer(map[string]any{"name": "texte_delta", "texte": "Réponse"})
		app.distribuer(map[string]any{"name": "tour_fin"})
		app.distribuer(map[string]any{"name": "autorisation_demandee"})
	}
	// Seul l'accord en barre mini en montre une : la barre n'a pas ses boutons.
	if notif.nb() != 1 || notif.bulles[0][0] != titreAccord {
		t.Fatalf("bulles = %v en compact/mini visible", notif.bulles)
	}
	app.fenetre.definirCache(true)
	app.distribuer(map[string]any{"name": "tour_fin"})
	if notif.nb() != 2 {
		t.Fatalf("bulles = %d caché, attendu 2", notif.nb())
	}
}

func TestCacherFenetreMemeCallback(t *testing.T) {
	app, _, _ := appCompact(t)
	appele := 0
	app.surCacher = func() { appele++ }
	app.CacherFenetre()
	if appele != 1 {
		t.Fatalf("surCacher = %d appels, attendu 1", appele)
	}
}

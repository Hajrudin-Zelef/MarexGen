package main

import (
	"os"
	"path/filepath"
	"testing"
)

// Mode compact : runtime fenêtre factice qui enregistre les appels.

type fenetreFactice struct {
	taille        [2]int
	position      [2]int
	tailleMin     [2]int
	devant        bool
	maximisee     bool
	maximisations int
	zone          [4]int
	echelle       float64
}

func (f *fenetreFactice) Taille() (int, int)   { return f.taille[0], f.taille[1] }
func (f *fenetreFactice) Position() (int, int) { return f.position[0], f.position[1] }
func (f *fenetreFactice) DefinirTaille(l, h int) {
	f.taille = [2]int{l, h}
}
func (f *fenetreFactice) DefinirPosition(x, y int) {
	f.position = [2]int{x, y}
}
func (f *fenetreFactice) DefinirTailleMin(l, h int) { f.tailleMin = [2]int{l, h} }
func (f *fenetreFactice) ToujoursDevant(d bool)     { f.devant = d }
func (f *fenetreFactice) Maximisee() bool           { return f.maximisee }
func (f *fenetreFactice) Maximiser() {
	f.maximisee = true
	f.maximisations++
}
func (f *fenetreFactice) DeMaximiser() { f.maximisee = false }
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
	}
	app.fenetreRuntime = rt
	app.dossierFenetre = t.TempDir()
	return app, rt, emi
}

func TestBasculerCompactAllerRetour(t *testing.T) {
	app, rt, emi := appCompact(t)
	app.BasculerCompact(true)
	if rt.taille != [2]int{380, 180} || rt.tailleMin != [2]int{300, 140} || !rt.devant {
		t.Fatalf("compact : taille %v min %v devant %v", rt.taille, rt.tailleMin, rt.devant)
	}
	// Coin bas-droit de la zone de travail, marge 12.
	if rt.position != [2]int{1920 - 380 - 12, 1040 - 180 - 12} {
		t.Fatalf("position compacte = %v, attendu coin bas-droit", rt.position)
	}
	if !app.fenetre.estCompact() {
		t.Fatal("état compact non posé")
	}
	// Déplacement libre, puis retour : restauration exacte + position sauvée.
	rt.position = [2]int{500, 600}
	app.BasculerCompact(false)
	if rt.taille != [2]int{1200, 800} || rt.position != [2]int{100, 50} {
		t.Fatalf("restauration : taille %v position %v", rt.taille, rt.position)
	}
	if rt.devant || rt.tailleMin != [2]int{0, 0} {
		t.Fatalf("retour : devant %v min %v", rt.devant, rt.tailleMin)
	}
	if _, err := os.Stat(filepath.Join(app.dossierFenetre, "fenetre.json")); err != nil {
		t.Fatalf("fenetre.json non écrit : %v", err)
	}
	// Ré-entrée en compact : position mémorisée retrouvée.
	app.BasculerCompact(true)
	if rt.position != [2]int{500, 600} {
		t.Fatalf("position retrouvée = %v, attendu [500 600]", rt.position)
	}
	_ = emi
}

func TestCompactPositionHorsEcran(t *testing.T) {
	app, rt, _ := appCompact(t)
	app.positionCompacte = &[2]int{5000, 5000} // écran débranché depuis
	app.BasculerCompact(true)
	if rt.position != [2]int{1920 - 380 - 12, 1040 - 180 - 12} {
		t.Fatalf("position = %v, attendu coin bas-droit", rt.position)
	}
}

func TestCompactRetourMaximise(t *testing.T) {
	app, rt, _ := appCompact(t)
	rt.maximisee = true
	app.BasculerCompact(true)
	if rt.maximisee {
		t.Fatal("compact : la fenêtre agrandie doit être dés-agrandie avant SetSize")
	}
	app.BasculerCompact(false)
	if rt.maximisations != 1 || !rt.maximisee {
		t.Fatalf("maximisations = %d, attendu 1 (remettre agrandie)", rt.maximisations)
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

func TestPasDeBulleCompactVisible(t *testing.T) {
	app, _, _ := appCompact(t)
	notif := &notifieurFactice{}
	app.notifieur = notif
	app.BasculerCompact(true) // visible, sans focus signalé
	app.distribuer(map[string]any{"name": "tour_debut"})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "Réponse"})
	app.distribuer(map[string]any{"name": "tour_fin"})
	app.distribuer(map[string]any{"name": "autorisation_demandee"})
	if notif.nb() != 0 {
		t.Fatalf("bulles = %d en compact visible, attendu 0", notif.nb())
	}
	// Compact mais caché (Réduire) : les bulles reviennent.
	app.fenetre.definirCache(true)
	app.distribuer(map[string]any{"name": "tour_fin"})
	if notif.nb() != 1 {
		t.Fatalf("bulles = %d en compact caché, attendu 1", notif.nb())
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

func TestCompactEchelleDPI(t *testing.T) {
	app, rt, _ := appCompact(t)
	rt.echelle = 1.5
	rt.zone = [4]int{0, 0, 2880, 1560} // 1920×1080 à 150 %, physique
	app.BasculerCompact(true)
	// 380×180 logiques = 570×270 physiques, marge 18.
	if rt.position != [2]int{2880 - 570 - 18, 1560 - 270 - 18} {
		t.Fatalf("position à 150 %% = %v", rt.position)
	}
}

func TestBasculerCompactConcurrent(t *testing.T) {
	app, rt, _ := appCompact(t)
	fini := make(chan struct{})
	for i := 0; i < 8; i++ {
		go func() { app.BasculerCompact(true); fini <- struct{}{} }()
	}
	for i := 0; i < 8; i++ {
		<-fini
	}
	app.BasculerCompact(false)
	if rt.taille != [2]int{1200, 800} {
		t.Fatalf("taille complète écrasée par une bascule concurrente : %v", rt.taille)
	}
}

package main

import (
	"testing"
	"time"
)

// Barre mini décidée côté Go : sonde factice + horloge maîtrisée.

type sondeFactice struct {
	utilise, ok bool
}

func (s *sondeFactice) Utilise() (bool, bool) { return s.utilise, s.ok }

func appInactivite(t *testing.T) (*App, *sondeFactice, time.Time) {
	t.Helper()
	app, _, _ := appCompact(t)
	sonde := &sondeFactice{ok: true}
	app.sondeUsage = sonde
	app.BasculerCompact(true)
	return app, sonde, time.Date(2026, 12, 23, 9, 0, 0, 0, time.UTC)
}

func avancer(app *App, debut time.Time, secondes int) bool {
	passe := false
	for s := 0; s <= secondes; s++ {
		if app.verifierInactivite(debut.Add(time.Duration(s) * time.Second)) {
			passe = true
		}
	}
	return passe
}

// Le cas du test de Koffi : panneau ouvert, souris ailleurs, plus rien —
// même si la fenêtre garde le focus Windows (ce qui bloquait l'ancienne règle).
func TestMiniApres20sSansUsage(t *testing.T) {
	app, _, t0 := appInactivite(t)
	if avancer(app, t0, 19) || app.fenetre.modeActuel() != modeCompact {
		t.Fatal("mini avant 20 s")
	}
	if !app.verifierInactivite(t0.Add(20*time.Second)) || app.fenetre.modeActuel() != modeMini {
		t.Fatalf("pas de mini après 20 s (mode %s)", app.fenetre.modeActuel())
	}
}

func TestMiniUsageRemetAZero(t *testing.T) {
	app, sonde, t0 := appInactivite(t)
	avancer(app, t0, 15)
	sonde.utilise = true // souris passée sur le panneau à t0+16
	app.verifierInactivite(t0.Add(16 * time.Second))
	sonde.utilise = false
	if avancer(app, t0.Add(17*time.Second), 18) { // jusqu'à t0+35 : 19 s depuis l'usage
		t.Fatal("mini alors que le panneau a servi il y a moins de 20 s")
	}
	if !app.verifierInactivite(t0.Add(36 * time.Second)) {
		t.Fatal("pas de mini 20 s après le dernier usage")
	}
}

func TestMiniPasPendantUnTour(t *testing.T) {
	app, _, t0 := appInactivite(t)
	app.verifierInactivite(t0)
	app.inactivite.tour(true, t0)
	if avancer(app, t0, 120) {
		t.Fatal("mini pendant un tour")
	}
	app.inactivite.tour(false, t0.Add(121*time.Second))
	if avancer(app, t0.Add(121*time.Second), 19) {
		t.Fatal("mini moins de 20 s après la fin du tour")
	}
	if !app.verifierInactivite(t0.Add(141 * time.Second)) {
		t.Fatal("pas de mini 20 s après la fin du tour")
	}
}

func TestMiniTourSansFinNeBloquePasToujours(t *testing.T) {
	app, _, t0 := appInactivite(t)
	app.verifierInactivite(t0)
	app.inactivite.tour(true, t0) // tour_fin jamais reçu (pont tombé)
	fin := t0.Add(tourMaxBlocage)
	if app.verifierInactivite(fin.Add(-time.Second)) {
		t.Fatal("mini pendant le blocage")
	}
	if !app.verifierInactivite(fin.Add(delaiMini)) {
		t.Fatal("un tour sans fin bloque la barre mini pour toujours")
	}
}

func TestMiniSondeInconnueOuAbsente(t *testing.T) {
	app, sonde, t0 := appInactivite(t)
	sonde.ok = false
	if avancer(app, t0, 60) {
		t.Fatal("mini alors que l'usage est inconnu")
	}
	app.sondeUsage = nil
	if avancer(app, t0.Add(61*time.Second), 60) {
		t.Fatal("mini sans sonde")
	}
}

func TestMiniSeulementDepuisCompactVisible(t *testing.T) {
	app, _, t0 := appInactivite(t)
	app.fenetre.definirCache(true)
	if avancer(app, t0, 60) {
		t.Fatal("mini d'une fenêtre cachée")
	}
	app.fenetre.definirCache(false)
	app.BasculerCompact(false)
	if avancer(app, t0.Add(61*time.Second), 60) || app.fenetre.modeActuel() != modeComplet {
		t.Fatal("mini depuis la fenêtre complète")
	}
	// Retour en compact : le délai repart de zéro.
	app.BasculerCompact(true)
	t1 := t0.Add(200 * time.Second)
	if avancer(app, t1, 19) {
		t.Fatal("délai non remis à zéro au retour en compact")
	}
	if !app.verifierInactivite(t1.Add(20 * time.Second)) {
		t.Fatal("pas de mini après retour en compact")
	}
}

func TestMiniTourDebutFinViaEvenements(t *testing.T) {
	app, _, _ := appInactivite(t)
	app.noterEvenementFenetre("tour_debut", map[string]any{})
	if app.inactivite.tourDepuis.IsZero() {
		t.Fatal("tour_debut non noté")
	}
	app.noterEvenementFenetre("tour_fin", map[string]any{})
	if !app.inactivite.tourDepuis.IsZero() {
		t.Fatal("tour_fin non noté")
	}
}

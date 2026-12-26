package main

// Lot 16E, partie B : bindings Gardien — coffre verrouillé, rien
// lancé sur identifiant inconnu, état sans listes nulles.

import (
	"context"
	"sync"
	"testing"

	"marexgen/win/gardien"
)

func appGardienTest(t *testing.T) (*App, *int) {
	t.Helper()
	app, _, _, _ := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()
	app.motDePasse = "test"
	executions := 0
	var mu sync.Mutex
	gardienMu.Lock()
	moteurGardien = nil
	lecteurGardien = nil
	executeurGardien = func(ctx context.Context, cmd gardien.Commande) (gardien.ResultatExec, error) {
		mu.Lock()
		executions++
		mu.Unlock()
		return gardien.ResultatExec{Code: 0}, nil
	}
	gardienMu.Unlock()
	t.Cleanup(func() {
		gardienMu.Lock()
		moteurGardien = nil
		executeurGardien = nil
		gardienMu.Unlock()
	})
	return app, &executions
}

func TestGardienBindingsCoffreEtInconnus(t *testing.T) {
	app, executions := appGardienTest(t)
	// Sans lecteur (hors Windows) : pas pu vérifier, listes non nulles.
	etat := app.GardienEtat()
	if etat.Verrouille || etat.Pannes == nil || etat.Inconnus == nil ||
		etat.DernieresReparations == nil {
		t.Fatalf("état %+v", etat)
	}
	if r := app.GardienAppliquer("panne-inconnue", "wifi-service"); r.Resultat != gardien.ResultatRienFait {
		t.Fatalf("appliquer inconnu : %q", r.Resultat)
	}
	if r := app.GardienAppliquer("x", "reparation-inconnue"); r.Resultat != gardien.ResultatRienFait {
		t.Fatalf("réparation inconnue : %q", r.Resultat)
	}
	if r := app.GardienAnnuler("panne-inconnue"); r.Resultat != gardien.ResultatRienFait {
		t.Fatalf("annuler inconnu : %q", r.Resultat)
	}
	if r := app.GardienPanne("panne-inconnue"); r.Trouvee {
		t.Fatal("panne inconnue trouvée")
	}
	if *executions != 0 {
		t.Fatalf("exécutions %d", *executions)
	}
	// Coffre verrouillé : rien d'affiché, rien de lancé.
	app.motDePasse = ""
	if etat := app.GardienEtat(); !etat.Verrouille || len(etat.Pannes) != 0 {
		t.Fatalf("état verrouillé %+v", etat)
	}
	if r := app.GardienAppliquer("wifi-service-arrete", "wifi-service"); r.Resultat != gardien.ResultatRienFait {
		t.Fatalf("appliquer verrouillé : %q", r.Resultat)
	}
	if r := app.GardienChercher(); !r.Verrouille {
		t.Fatalf("chercher verrouillé : %+v", r)
	}
	if *executions != 0 {
		t.Fatalf("exécutions verrouillé %d", *executions)
	}
}

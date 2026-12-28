package main

import (
	"encoding/json"
	"os"
	"strings"
	"testing"
	"time"
)

func appSouris(t *testing.T) (*App, *fenetreFactice, *pontFactice, func(map[string]any)) {
	t.Helper()
	app, rt, _ := appCompact(t)
	app.dossierApp = t.TempDir()
	app.fenetre.definirCache(true)
	app.surCacher = func() { app.fenetre.definirCache(true) }
	app.souris = nouveauSuiviSouris(app, func() {})
	if err := os.MkdirAll(app.souris.dossier, 0o755); err != nil {
		t.Fatal(err)
	}
	n := 0
	return app, rt, app.pont.(*pontFactice), func(e map[string]any) {
		n++
		e["fin"] = float64(time.Now().Unix() + 180)
		brut, _ := json.Marshal(e)
		f := app.souris.fichier("souris.json")
		if err := os.WriteFile(f, brut, 0o600); err != nil {
			t.Fatal(err)
		}
		date := time.Now().Add(time.Duration(n) * time.Second)
		_ = os.Chtimes(f, date, date)
		app.souris.battre(time.Now())
	}
}

func ordreLu(t *testing.T, app *App) ordreSouris {
	t.Helper()
	var o ordreSouris
	brut, err := os.ReadFile(app.souris.fichier("souris-ordre.json"))
	if err != nil || json.Unmarshal(brut, &o) != nil {
		t.Fatalf("ordre illisible : %v", err)
	}
	return o
}

func TestSourisCarteSOuvreSePousseEtRendLaFenetre(t *testing.T) {
	app, rt, _, etat := appSouris(t)
	etat(map[string]any{"prise": "a", "actif": true, "etape": "Je regarde"})
	if app.fenetre.modeActuel() != modeGuide || app.fenetre.estCache() || !rt.devant {
		t.Fatal("la carte devait s'ouvrir")
	}
	droite := rt.position
	etat(map[string]any{"prise": "a", "actif": true, "etape": "Je clique", "cible": []int{droite[0] + 50, droite[1] + 50}})
	if rt.position[0] >= droite[0] {
		t.Fatal("la carte couvre la cible")
	}
	etat(map[string]any{"prise": "a", "actif": false, "etape": "C'est prêt"})
	app.souris.battre(time.Now())
	if app.fenetre.modeActuel() != modeGuide {
		t.Fatal("le résultat doit rester lisible")
	}
	app.souris.battre(time.Now().Add(resteApresFin + time.Second))
	if app.fenetre.modeActuel() != modeComplet || !app.fenetre.estCache() || rt.taille != [2]int{1200, 800} {
		t.Fatalf("fenêtre pas rendue : %s %v", app.fenetre.modeActuel(), rt.taille)
	}
}

func TestSourisMessagePauseEtStop(t *testing.T) {
	app, _, pont, etat := appSouris(t)
	etat(map[string]any{"prise": "a", "actif": true, "etape": "x"})
	app.SourisPause(true)
	if !ordreLu(t, app).Pause {
		t.Fatal("pause non transmise")
	}
	app.SourisMessage("plutôt l'autre")
	if o := ordreLu(t, app); o.Pause || o.Message != "plutôt l'autre" || o.Numero != 1 || o.Prise != "a" {
		t.Fatalf("ordre : %+v", o)
	}
	app.SourisStop()
	if o := ordreLu(t, app); !o.Stop || app.souris.etat.Actif || derniereCommande(t, pont)["name"] != "stop" {
		t.Fatalf("stop : %+v", o)
	}
	etat(map[string]any{"prise": "a", "actif": true, "etape": "en retard"})
	if app.souris.etat.Actif {
		t.Fatal("une prise arrêtée ne revient pas")
	}
}

func TestSourisMessageNonLuPartEnFinDeTour(t *testing.T) {
	app, _, pont, etat := appSouris(t)
	etat(map[string]any{"prise": "a", "actif": true, "etape": "x"})
	app.SourisMessage("et après ?")
	app.distribuer(map[string]any{"name": "tour_fin"})
	if ordreLu(t, app).Stop || app.souris.etat.Actif {
		t.Fatal("la carte se ferme, l'accord reste")
	}
	for i := 0; i < 100 && nombreCommandes(pont) == 0; i++ {
		time.Sleep(5 * time.Millisecond)
	}
	if texte, _ := derniereCommande(t, pont)["texte"].(string); !strings.Contains(texte, "et après ?") {
		t.Fatal("message perdu")
	}
}

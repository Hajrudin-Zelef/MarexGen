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

func TestSourisPrevientQuandCEstFini(t *testing.T) {
	app, _, _, etat := appSouris(t)
	notif := &notifieurFactice{}
	app.notifieur = notif
	etat(map[string]any{"prise": "a", "actif": true, "etape": "J'écris le texte"})
	etat(map[string]any{"prise": "a", "actif": false, "etape": "Le proverbe est écrit"})
	app.distribuer(map[string]any{"name": "tour_fin"})
	if notif.nb() != 1 || notif.bulles[0] != [2]string{titreSourisFinie, "Le proverbe est écrit"} {
		t.Fatalf("bulle de fin : %q", notif.bulles)
	}
	if app.fenetre.modeActuel() == modeGuide {
		t.Fatal("la carte couvre la notification")
	}
	// Tour suivant sans souris : rien de plus à dire sur la souris.
	app.distribuer(map[string]any{"name": "tour_fin"})
	if notif.nb() != 2 || notif.bulles[1][0] == titreSourisFinie {
		t.Fatalf("tour suivant : %q", notif.bulles)
	}
	// Arrêté par lui : il le sait déjà.
	etat(map[string]any{"prise": "b", "actif": true, "etape": "x"})
	app.SourisStop()
	if _, prevenir := app.souris.finDeTour(); prevenir {
		t.Fatal("notification après Stop")
	}
}

// Réduite pendant que SAM travaille : elle doit revenir à l'écran, à sa place.
func TestSourisFenetreReduiteRevient(t *testing.T) {
	app, rt, _, etat := appSouris(t)
	rt.reduite, rt.normale, rt.position = true, [2]int{100, 50}, [2]int{-32000, -32000}
	etat(map[string]any{"prise": "a", "actif": true, "etape": "J'écris"})
	etat(map[string]any{"prise": "a", "actif": false, "etape": "C'est écrit"})
	app.souris.battre(time.Now().Add(resteApresFin + time.Second))
	if app.fenetre.modeActuel() != modeComplet || app.fenetre.estCache() || rt.position != [2]int{100, 50} {
		t.Fatalf("fenêtre perdue : %s cache=%v %v", app.fenetre.modeActuel(), app.fenetre.estCache(), rt.position)
	}
}

func TestRamenerFenetreHorsEcran(t *testing.T) {
	app, rt, _ := appCompact(t)
	app.ramener()
	if rt.position != [2]int{100, 50} {
		t.Fatal("une fenêtre visible ne bouge pas")
	}
	rt.position, rt.taille = [2]int{-32000, -32000}, [2]int{160, 28}
	app.ramener()
	if rt.position != [2]int{360, 120} || rt.taille != [2]int{1200, 800} {
		t.Fatalf("toujours perdue : %v %v", rt.position, rt.taille)
	}
}

package pcplan

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func planValide(id, typ string, maintenant time.Time, delta time.Duration) Plan {
	return Plan{ID: id, Type: typ,
		Quand: maintenant.Add(delta).UTC().Format(time.RFC3339),
		Cree:  maintenant.UTC().Format(time.RFC3339)}
}

func ecrirePlans(t *testing.T, dossier string, plans any) {
	t.Helper()
	brut, _ := json.Marshal(plans)
	if err := os.MkdirAll(filepath.Join(dossier, "pc"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dossier, "pc", "plans.json"), brut, 0o644); err != nil {
		t.Fatal(err)
	}
}

func TestValidationListeFermeeEtChamps(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	ok := []Plan{
		planValide("0123456789abcdef", "arret", now, 2*time.Minute),
		planValide("fedcba9876543210", "redemarrage", now, 24*time.Hour),
		planValide("aaaaaaaaaaaaaaaa", "wifi_on", now, 5*time.Minute),
		planValide("bbbbbbbbbbbbbbbb", "bluetooth_on", now, 5*time.Minute),
	}
	for _, p := range ok {
		if _, err := ValiderPlan(p, now); err != nil {
			t.Fatalf("plan valide refusé %+v : %v", p, err)
		}
	}
	mauvais := []Plan{
		planValide("0123456789abcdef", "commande", now, 5*time.Minute),
		planValide("0123456789abcdef", "arret", now, 119*time.Second),
		planValide("0123456789abcdef", "arret", now, 24*time.Hour+time.Second),
		planValide("pas-hex", "arret", now, 5*time.Minute),
		{ID: "0123456789abcdef", Type: "arret", Quand: "demain", Cree: now.Format(time.RFC3339)},
	}
	for _, p := range mauvais {
		if _, err := ValiderPlan(p, now); err == nil {
			t.Fatalf("plan invalide accepté %+v", p)
		}
	}
	brut, _ := json.Marshal([]map[string]any{{"id": "0123456789abcdef", "type": "arret", "quand": "", "cree": "", "chemin": "x"}})
	if _, err := decoderStrict(brut); err == nil {
		t.Fatal("champ inconnu accepté")
	}
}

func TestAckBulleImpossibleEtAnnulation(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	dossier := t.TempDir()
	ecrirePlans(t, dossier, []Plan{planValide("0123456789abcdef", "arret", now, 10*time.Minute)})
	var recues []string
	s := Nouveau(dossier, func(titre, corps, args string) bool { recues = append(recues, args); return true }, nil)
	s.Maintenant = func() time.Time { return now }
	s.premier = true
	s.Tick()
	if len(recues) != 1 || recues[0] != "pc-annuler:0123456789abcdef" {
		t.Fatalf("bulle acceptation : %v", recues)
	}
	acc := s.accuses()
	if _, ok := acc["0123456789abcdef"]; !ok {
		t.Fatal("accusé manquant")
	}
	if !s.Annuler("0123456789abcdef") {
		t.Fatal("annulation refusée")
	}
	if len(s.lirePlans()) != 0 {
		t.Fatal("plan non retiré")
	}
	// Bulle impossible : pas d'ack, plan retiré.
	ecrirePlans(t, dossier, []Plan{planValide("1123456789abcdef", "arret", now, 10*time.Minute)})
	s2 := Nouveau(dossier, func(string, string, string) bool { return false }, nil)
	s2.Maintenant = func() time.Time { return now }
	s2.premier = true
	s2.Tick()
	if len(s2.accuses()) != 0 || len(s2.lirePlans()) != 0 {
		t.Fatal("bulle impossible : le plan doit être refusé")
	}
	// Un seul arrêt/redémarrage à la fois (côté pc.py aussi) : refus d'un mélange invalide.
	ecrirePlans(t, dossier, []Plan{planValide("2123456789abcdef", "arret", now, 10*time.Minute)})
	s3 := Nouveau(dossier, func(string, string, string) bool { return true }, nil)
	s3.Maintenant = func() time.Time { return now }
	s3.premier = true
	s3.Tick()
	if len(s3.accuses()) != 1 {
		t.Fatal("ack attendu")
	}
}

func TestDemarrageAnnuleArretsEtRattrapeRetourRadio(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	dossier := t.TempDir()
	plans := []Plan{
		planValide("0123456789abcdef", "arret", now.Add(-time.Minute), 10*time.Minute),
		planValide("1123456789abcdef", "redemarrage", now, 20*time.Minute),
		planValide("2123456789abcdef", "wifi_on", now, -time.Minute),       // en retard : exécuté
		planValide("3123456789abcdef", "bluetooth_on", now, 5*time.Minute), // futur : gardé
	}
	ecrirePlans(t, dossier, plans)
	var executes []string
	s := Nouveau(dossier, func(_, _, _ string) bool { return true }, func(p Plan) error {
		executes = append(executes, p.Type)
		return nil
	})
	s.Maintenant = func() time.Time { return now }
	s.Tick()
	if len(executes) != 1 || executes[0] != "wifi_on" {
		t.Fatalf("exécutés au démarrage : %v", executes)
	}
	restants := s.lirePlans()
	if len(restants) != 1 || restants[0].Type != "bluetooth_on" {
		t.Fatalf("plans restants : %+v", restants)
	}
}

func TestBulleUneMinuteAvantPuisExecution(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	dossier := t.TempDir()
	ecrirePlans(t, dossier, []Plan{planValide("0123456789abcdef", "arret", now, 10*time.Minute)})
	var titres []string
	var executes []string
	s := Nouveau(dossier, func(t, corps, _ string) bool { titres = append(titres, t+" "+corps); return true }, func(p Plan) error {
		executes = append(executes, p.Type)
		return nil
	})
	courant := now
	s.Maintenant = func() time.Time { return courant }
	s.premier = true
	s.Tick() // acceptation
	courant = now.Add(9*time.Minute + 30*time.Second)
	s.Tick()
	if len(titres) != 2 || !strings.Contains(titres[1], "Dans 1 minute") {
		t.Fatalf("bulles : %v", titres)
	}
	if len(executes) != 0 {
		t.Fatalf("exécuté trop tôt : %v", executes)
	}
	courant = now.Add(10 * time.Minute)
	s.Tick()
	if len(executes) != 1 || executes[0] != "arret" {
		t.Fatalf("exécution attendue : %v", executes)
	}
	if len(s.accuses()) != 0 {
		t.Fatal("accusé du plan fini à effacer")
	}
}

func TestPlanInvalideDansFichierRefuse(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	dossier := t.TempDir()
	ecrirePlans(t, dossier, []map[string]any{{"id": "0123456789abcdef", "type": "shutdown", "quand": now.Format(time.RFC3339), "cree": now.Format(time.RFC3339)}})
	var recues []string
	s := Nouveau(dossier, func(_, _, args string) bool { recues = append(recues, args); return true }, nil)
	s.Maintenant = func() time.Time { return now }
	s.Tick()
	if len(recues) != 0 || len(s.lirePlans()) != 0 {
		t.Fatal("plan invalide doit être refusé et retiré")
	}
}

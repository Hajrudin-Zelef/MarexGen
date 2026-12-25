package pcplan

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"sync"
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
	var mu sync.Mutex
	s := Nouveau(dossier, func(_, _, _ string) bool { return true }, func(p Plan) error {
		mu.Lock()
		executes = append(executes, p.Type)
		mu.Unlock()
		return nil
	})
	s.Maintenant = func() time.Time { return now }
	s.DelaiRadio = 0
	s.Tick()
	attendre(t, func() bool { return len(s.lirePlans()) == 1 })
	mu.Lock()
	exec := append([]string(nil), executes...)
	mu.Unlock()
	if len(exec) != 1 || exec[0] != "wifi_on" {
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
	if len(executes) != 0 {
		t.Fatalf("exécuté avant 1 min pleine depuis la bulle : %v", executes)
	}
	courant = now.Add(10*time.Minute + 31*time.Second)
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

func attendre(t *testing.T, condition func() bool) {
	t.Helper()
	limite := time.Now().Add(2 * time.Second)
	for time.Now().Before(limite) {
		if condition() {
			return
		}
		time.Sleep(5 * time.Millisecond)
	}
	t.Fatal("condition non atteinte")
}

func TestPoint3ArretDejaDuDepuis30sAttendUneMinutePleine(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	dossier := t.TempDir()
	plan := Plan{ID: "0123456789abcdef", Type: "arret",
		Quand: now.Add(-30 * time.Second).UTC().Format(time.RFC3339),
		Cree:  now.Add(-10 * time.Minute).UTC().Format(time.RFC3339)}
	ecrirePlans(t, dossier, []Plan{plan})
	var titres []string
	var executes []string
	s := Nouveau(dossier, func(titre, corps, _ string) bool { titres = append(titres, titre+" "+corps); return true }, func(p Plan) error {
		executes = append(executes, p.Type)
		return nil
	})
	courant := now
	s.Maintenant = func() time.Time { return courant }
	s.premier = true
	s.Tick()
	if len(executes) != 0 {
		t.Fatalf("exécuté immédiatement : %v", executes)
	}
	if len(titres) < 2 {
		t.Fatalf("bulles acceptation + avertissement attendues : %v", titres)
	}
	courant = now.Add(59 * time.Second)
	s.Tick()
	if len(executes) != 0 {
		t.Fatalf("exécuté avant 1 min pleine : %v", executes)
	}
	courant = now.Add(61 * time.Second)
	s.Tick()
	if len(executes) != 1 || executes[0] != "arret" {
		t.Fatalf("exécution attendue après 1 min : %v", executes)
	}
}

func TestPoint3Retard3MinAnnuleSansExecuter(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	dossier := t.TempDir()
	plan := Plan{ID: "0123456789abcdef", Type: "arret",
		Quand: now.Add(-3 * time.Minute).UTC().Format(time.RFC3339),
		Cree:  now.Add(-10 * time.Minute).UTC().Format(time.RFC3339)}
	ecrirePlans(t, dossier, []Plan{plan})
	var titres []string
	var executes []string
	s := Nouveau(dossier, func(titre, corps, _ string) bool { titres = append(titres, titre+" "+corps); return true }, func(p Plan) error {
		executes = append(executes, p.Type)
		return nil
	})
	s.Maintenant = func() time.Time { return now }
	s.premier = true
	s.Tick()
	if len(executes) != 0 {
		t.Fatalf("plan en retard exécuté : %v", executes)
	}
	if len(s.lirePlans()) != 0 {
		t.Fatalf("plan en retard conservé : %+v", s.lirePlans())
	}
	trouve := false
	for _, x := range titres {
		if strings.Contains(x, "dépassée de plus de 2 min") {
			trouve = true
		}
	}
	if !trouve {
		t.Fatalf("bulle de retard attendue : %v", titres)
	}
}

func TestPoint3CreeForgeAncienDonneUneMinutePleine(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	dossier := t.TempDir()
	plan := Plan{ID: "0123456789abcdef", Type: "redemarrage",
		Quand: now.Add(-time.Minute).UTC().Format(time.RFC3339),
		Cree:  now.Add(-23 * time.Hour).UTC().Format(time.RFC3339)}
	ecrirePlans(t, dossier, []Plan{plan})
	var executes []string
	s := Nouveau(dossier, func(string, string, string) bool { return true }, func(p Plan) error {
		executes = append(executes, p.Type)
		return nil
	})
	courant := now
	s.Maintenant = func() time.Time { return courant }
	s.premier = true
	s.Tick()
	if len(executes) != 0 {
		t.Fatal("exécuté immédiatement avec un cree forgé")
	}
	courant = now.Add(59 * time.Second)
	s.Tick()
	if len(executes) != 0 {
		t.Fatal("exécuté avant la minute pleine")
	}
	courant = now.Add(61 * time.Second)
	s.Tick()
	if len(executes) != 1 {
		t.Fatalf("exécution attendue : %v", executes)
	}
}

func TestPoint3DeuxiemeArretRefuse(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	dossier := t.TempDir()
	plans := []Plan{
		planValide("0123456789abcdef", "arret", now, 10*time.Minute),
		planValide("1123456789abcdef", "redemarrage", now, 11*time.Minute),
	}
	ecrirePlans(t, dossier, plans)
	var bulles []string
	s := Nouveau(dossier, func(titre, corps, _ string) bool { bulles = append(bulles, titre+" "+corps); return true }, nil)
	s.Maintenant = func() time.Time { return now }
	s.premier = true
	s.Tick()
	restants := s.lirePlans()
	if len(restants) != 1 || restants[0].ID != "0123456789abcdef" {
		t.Fatalf("un seul arrêt doit rester : %+v", restants)
	}
	trouve := false
	for _, b := range bulles {
		if strings.Contains(b, "2e arrêt refusé") {
			trouve = true
		}
	}
	if !trouve {
		t.Fatalf("bulle « 2e arrêt refusé » attendue : %v", bulles)
	}
}

func TestPoint3VerrouEtPasDeReecritureSansChangement(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	dossier := t.TempDir()
	ecrirePlans(t, dossier, []Plan{planValide("0123456789abcdef", "arret", now, 10*time.Minute)})
	s := Nouveau(dossier, func(string, string, string) bool { return true }, nil)
	s.Maintenant = func() time.Time { return now }
	s.premier = true
	s.Tick() // acceptation + normalisation du JSON
	chemin := filepath.Join(dossier, "pc", "plans.json")
	avant, err := os.Stat(chemin)
	if err != nil {
		t.Fatal(err)
	}
	// Verrou tenu par un autre processus : Tick saute, ne réécrit rien.
	if err := os.WriteFile(chemin+".lock", []byte("autre"), 0o644); err != nil {
		t.Fatal(err)
	}
	s.Tick()
	verrou, _ := os.Stat(chemin + ".lock")
	if verrou == nil {
		t.Fatal("le verrou ne doit pas être supprimé par un Tick qui n'a pas la main")
	}
	_ = os.Remove(chemin + ".lock")
	_ = verrou
	for i := 0; i < 10; i++ {
		time.Sleep(3 * time.Millisecond)
		s.Tick()
	}
	apres, err := os.Stat(chemin)
	if err != nil {
		t.Fatal(err)
	}
	if !apres.ModTime().Equal(avant.ModTime()) {
		t.Fatalf("plans.json réécrit sans changement : %v -> %v", avant.ModTime(), apres.ModTime())
	}
}

func TestPoint3PlanAjouteParAutreProcessusConserve(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	dossier := t.TempDir()
	ecrirePlans(t, dossier, []Plan{planValide("0123456789abcdef", "arret", now, 10*time.Minute)})
	s := Nouveau(dossier, func(string, string, string) bool { return true }, nil)
	s.Maintenant = func() time.Time { return now }
	s.premier = true
	s.Tick()
	chemin := filepath.Join(dossier, "pc", "plans.json")
	brut, _ := os.ReadFile(chemin)
	var plans []Plan
	_ = json.Unmarshal(brut, &plans)
	plans = append(plans, planValide("2123456789abcdef", "wifi_on", now, 20*time.Minute))
	nouveau, _ := json.MarshalIndent(plans, "", " ")
	if err := os.WriteFile(chemin, nouveau, 0o644); err != nil {
		t.Fatal(err)
	}
	s.Tick()
	restants := s.lirePlans()
	trouve := false
	for _, p := range restants {
		if p.ID == "2123456789abcdef" {
			trouve = true
		}
	}
	if !trouve {
		t.Fatalf("plan ajouté entre deux ticks perdu : %+v", restants)
	}
}

func TestPoint3RadioSansBulleEchoueRelanceEtGardeLePlan(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	dossier := t.TempDir()
	plan := Plan{ID: "0123456789abcdef", Type: "wifi_on",
		Quand: now.Add(-time.Minute).UTC().Format(time.RFC3339),
		Cree:  now.Add(-5 * time.Minute).UTC().Format(time.RFC3339)}
	ecrirePlans(t, dossier, []Plan{plan})
	tentatives := 0
	var bulles []string
	var mu sync.Mutex
	s := Nouveau(dossier, func(titre, corps, _ string) bool {
		mu.Lock()
		defer mu.Unlock()
		if strings.Contains(corps, "accepté") {
			t.Fatal("le retour radio ne doit dépendre d'aucune bulle d'acceptation")
		}
		bulles = append(bulles, titre+" "+corps)
		return false // le notifieur échoue : le retour doit quand même avoir lieu
	}, func(p Plan) error {
		mu.Lock()
		tentatives++
		mu.Unlock()
		return os.ErrInvalid
	})
	s.Maintenant = func() time.Time { return now }
	s.DelaiRadio = 0
	s.Tick()
	attendre(t, func() bool {
		mu.Lock()
		defer mu.Unlock()
		return len(s.accuses()) == 1 && len(bulles) == 1
	})
	if len(s.lirePlans()) != 1 {
		t.Fatal("plan radio retiré avant réussite relue")
	}
	mu.Lock()
	tent := tentatives
	bul := append([]string(nil), bulles...)
	mu.Unlock()
	if tent != 3 {
		t.Fatalf("essais = %d, attendu 3", tent)
	}
	if !strings.Contains(bul[0], "nouvel essai dans 1 min") {
		t.Fatalf("bulle d'échec : %v", bul)
	}
	s.mu.Lock()
	prochain := s.prochainEssai[plan.ID]
	s.mu.Unlock()
	if prochain.IsZero() {
		t.Fatal("prochain essai non programmé")
	}
}

func TestPoint3RadioNotifieurQuiEchoueReussitQuandMeme(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	dossier := t.TempDir()
	plan := Plan{ID: "0123456789abcdef", Type: "bluetooth_on",
		Quand: now.Add(-time.Minute).UTC().Format(time.RFC3339),
		Cree:  now.Add(-5 * time.Minute).UTC().Format(time.RFC3339)}
	ecrirePlans(t, dossier, []Plan{plan})
	s := Nouveau(dossier, func(string, string, string) bool { return false }, func(p Plan) error { return nil })
	s.Maintenant = func() time.Time { return now }
	s.DelaiRadio = 0
	s.Tick()
	attendre(t, func() bool { return len(s.lirePlans()) == 0 })
	if len(s.accuses()) != 0 {
		t.Fatal("accusé radio non nettoyé après réussite")
	}
}

func TestPoint3RadioFutureAckImmediatEtPasDeBulle(t *testing.T) {
	now := time.Date(2026, 12, 25, 12, 0, 0, 0, time.UTC)
	dossier := t.TempDir()
	ecrirePlans(t, dossier, []Plan{planValide("0123456789abcdef", "wifi_on", now, 5*time.Minute)})
	bulles := 0
	s := Nouveau(dossier, func(string, string, string) bool { bulles++; return true }, nil)
	s.Maintenant = func() time.Time { return now }
	s.premier = true
	s.Tick()
	if len(s.accuses()) != 1 {
		t.Fatalf("accusé radio immédiat attendu : %v", s.accuses())
	}
	if bulles != 0 {
		t.Fatalf("bulle inutile pour un retour radio futur : %d", bulles)
	}
	if len(s.lirePlans()) != 1 {
		t.Fatal("plan radio futur retiré")
	}
}

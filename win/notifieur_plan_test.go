package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"

	toast "git.sr.ht/~jackmordaunt/go-toast/v2"
)

func TestActionAnnulerPlanEstForeground(t *testing.T) {
	a := actionAnnulerPlan("pc-annuler:0123456789abcdef")
	if a.Type != toast.Foreground {
		t.Fatalf("type d'action = %q, attendu %q (jamais protocol)", a.Type, toast.Foreground)
	}
	if a.Type == toast.Protocol || a.Content != "Annuler" || a.Arguments != "pc-annuler:0123456789abcdef" {
		t.Fatalf("action invalide : %+v", a)
	}
}

func TestActionBulleAnnuleLePlanEtPrevient(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	notif := &notifieurFactice{}
	app.notifieur = notif
	stop := make(chan struct{})
	close(stop)
	app.demarrerPlansPC(stop)

	dossier := filepath.Join(app.dossierApp, "pc")
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		t.Fatal(err)
	}
	plans := []map[string]any{{
		"id": "0123456789abcdef", "type": "arret",
		"quand": "2026-12-25T12:10:00Z", "cree": "2026-12-25T12:00:00Z",
	}}
	brut, _ := json.Marshal(plans)
	if err := os.WriteFile(filepath.Join(dossier, "plans.json"), brut, 0o644); err != nil {
		t.Fatal(err)
	}
	if !app.ActionBulle("pc-annuler:0123456789abcdef") {
		t.Fatal("ActionBulle aurait dû annuler le plan")
	}
	restants, _ := os.ReadFile(filepath.Join(dossier, "plans.json"))
	var liste []map[string]any
	_ = json.Unmarshal(restants, &liste)
	if len(liste) != 0 {
		t.Fatalf("plan encore présent après Annuler : %v", liste)
	}
	if notif.nb() != 1 || notif.bulles[0][1] != "Arrêt annulé" {
		t.Fatalf("bulle après annulation = %v, attendu « Arrêt annulé »", notif.bulles)
	}
}

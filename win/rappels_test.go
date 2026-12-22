package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"testing"
	"time"
)

type emissions struct {
	mu  sync.Mutex
	nom []string
}

func (e *emissions) emettre(nom string, _ ...any) {
	e.mu.Lock()
	e.nom = append(e.nom, nom)
	e.mu.Unlock()
}

func ecrireRappels(t *testing.T, dossier string, rappels []rappelFichier) {
	t.Helper()
	brut, _ := json.Marshal(rappels)
	if err := os.WriteFile(filepath.Join(dossier, "rappels.json"), brut, 0o644); err != nil {
		t.Fatal(err)
	}
}

func TestRappelsDusManquesEtFaits(t *testing.T) {
	dossier := t.TempDir()
	debut := time.Date(2026, 12, 22, 14, 0, 0, 0, time.UTC)
	horloge := debut
	notif := &notifieurFactice{}
	em := &emissions{}
	s := nouveauSurveillantRappels(dossier, notif.Notifier, em.emettre)
	s.debut = debut
	s.maintenant = func() time.Time { return horloge }
	ecrireRappels(t, dossier, []rappelFichier{
		{ID: "m1", Quand: "2026-12-22T09:00:00+00:00", Texte: "Réunion manquée"},
		{ID: "m2", Quand: "2026-12-21T18:00:00Z", Texte: "Hier soir"},
		{ID: "d1", Quand: "2026-12-22T14:10:00+00:00", Texte: "Appeler Awa"},
		{ID: "f1", Quand: "2026-12-23T08:00:00+00:00", Texte: "Demain"},
		{ID: "x", Quand: "pas une date", Texte: "ignoré"},
	})
	premiers := s.verifier()
	if len(premiers) != 2 || notif.nb() != 1 || notif.bulles[0][0] != "2 rappels manqués" {
		t.Fatalf("démarrage : %+v / bulles %v", premiers, notif.bulles)
	}
	manques := s.prendreManques()
	if len(manques) != 2 || !manques[0].Manque || len(s.prendreManques()) != 0 {
		t.Fatalf("manqués : %+v", manques)
	}
	horloge = debut.Add(11 * time.Minute)
	dus := s.verifier()
	if len(dus) != 1 || dus[0].ID != "d1" || dus[0].Manque || notif.bulles[1][1] != "Appeler Awa" {
		t.Fatalf("dû : %+v / %v", dus, notif.bulles)
	}
	if len(s.verifier()) != 0 || notif.nb() != 2 {
		t.Fatal("jamais deux bulles pour le même rappel")
	}
	// Faits persistés : un redémarrage ne ré-affiche rien.
	brut, _ := os.ReadFile(filepath.Join(dossier, "rappels-faits.json"))
	var faits []string
	json.Unmarshal(brut, &faits)
	sort.Strings(faits)
	if strings.Join(faits, ",") != "d1,m1,m2" {
		t.Fatalf("faits = %v", faits)
	}
	s2 := nouveauSurveillantRappels(dossier, notif.Notifier, nil)
	s2.debut, s2.maintenant = horloge, func() time.Time { return horloge }
	if len(s2.verifier()) != 0 {
		t.Fatal("redémarrage : rien à ré-afficher")
	}
	// Rappel supprimé de rappels.json : oublié des faits.
	ecrireRappels(t, dossier, []rappelFichier{{ID: "f1", Quand: "2026-12-23T08:00:00+00:00", Texte: "Demain"}})
	s2.verifier()
	brut, _ = os.ReadFile(filepath.Join(dossier, "rappels-faits.json"))
	if string(brut) != "[]" {
		t.Fatalf("faits non élagués : %s", brut)
	}
	em.mu.Lock()
	defer em.mu.Unlock()
	if len(em.nom) != 2 || em.nom[0] != "rappels:du" {
		t.Fatalf("émissions : %v", em.nom)
	}
}

func TestRappelsFichierAbsentOuAbime(t *testing.T) {
	dossier := t.TempDir()
	s := nouveauSurveillantRappels(dossier, nil, nil)
	if got := s.verifier(); got != nil {
		t.Fatalf("absent : %+v", got)
	}
	os.WriteFile(filepath.Join(dossier, "rappels.json"), []byte("{abîmé"), 0o644)
	if got := s.verifier(); got != nil {
		t.Fatalf("abîmé : %+v", got)
	}
	if _, err := os.Stat(filepath.Join(dossier, "rappels.json")); err != nil {
		t.Fatal("Go ne touche jamais rappels.json")
	}
}

func TestRappelsBindings(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	if m := app.RappelsManques(); m == nil || len(m) != 0 {
		t.Fatalf("sans surveillant : %+v", m)
	}
	app.AjouterRappel("2026-12-23T15:00", "Appeler")
	if cmd := pont.dernier(); cmd["name"] != "rappel_ajouter" || cmd["quand"] != "2026-12-23T15:00" || cmd["texte"] != "Appeler" {
		t.Fatalf("ajout : %v", cmd)
	}
	app.SupprimerRappel("r1")
	if cmd := pont.dernier(); cmd["name"] != "rappel_supprimer" || cmd["rappel"] != "r1" {
		t.Fatalf("suppression : %v", cmd)
	}
	app.ListerRappels()
	if cmd := pont.dernier(); cmd["name"] != "rappels_lister" {
		t.Fatalf("liste : %v", cmd)
	}
}

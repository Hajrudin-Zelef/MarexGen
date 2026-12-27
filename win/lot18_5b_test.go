package main

// Lot 18-5 B : suivi des contrats — mêmes données que
// tests/test_lot18_5b.py (fixture commune), mêmes dates et alertes.

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"testing"
	"time"
)

func TestLot185BCommunPythonGo(t *testing.T) {
	brut, err := os.ReadFile(filepath.Join("..", "tests",
		"lot18_5b_commun.json"))
	if err != nil {
		t.Fatal(err)
	}
	var commun struct {
		Maintenant string           `json:"maintenant"`
		Elements   []map[string]any `json:"elements"`
		Documents  []struct {
			Chemin  string         `json:"chemin"`
			Contenu map[string]any `json:"contenu"`
		} `json:"documents"`
		SuiviContrats map[string]any `json:"suivi_contrats"`
		Attendu       []struct {
			Source   string `json:"source"`
			Titre    string `json:"titre"`
			Debut    string `json:"debut"`
			EnRetard bool   `json:"en_retard"`
			Jours    []int  `json:"jours"`
		} `json:"attendu"`
	}
	if json.Unmarshal(brut, &commun) != nil {
		t.Fatal("fixture illisible")
	}
	dossier := t.TempDir()
	ecrireAgenda(t, dossier, commun.Elements)
	for _, document := range commun.Documents {
		chemin := filepath.Join(dossier, filepath.FromSlash(document.Chemin))
		if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
			t.Fatal(err)
		}
		contenu, _ := json.Marshal(document.Contenu)
		if err := os.WriteFile(chemin, contenu, 0o644); err != nil {
			t.Fatal(err)
		}
	}
	suivi, _ := json.Marshal(commun.SuiviContrats)
	if err := os.WriteFile(filepath.Join(dossier, "documents",
		"suivi-contrats.json"), suivi, 0o644); err != nil {
		t.Fatal(err)
	}
	maintenant, err := time.Parse(time.RFC3339, commun.Maintenant)
	if err != nil {
		t.Fatal(err)
	}
	s := nouveauSurveillantRappels(dossier, nil, nil)
	s.maintenant = func() time.Time { return maintenant }
	reglages := lireReglagesAlertes(dossier)
	var obtenu []string
	for _, auto := range s.calculerAlertesAuto(maintenant, reglages) {
		if !strings.HasPrefix(auto.Source, "contrat-") {
			continue
		}
		var jours []string
		for _, spec := range auto.specs {
			jours = append(jours, fmt.Sprint(*spec.Jours))
		}
		obtenu = append(obtenu, fmt.Sprintf("%s|%s|%s|%v|%s",
			auto.Source, auto.Titre, auto.Occurrence, auto.EnRetard,
			strings.Join(jours, ",")))
	}
	var attendu []string
	for _, a := range commun.Attendu {
		var jours []string
		for _, j := range a.Jours {
			jours = append(jours, fmt.Sprint(j))
		}
		attendu = append(attendu, fmt.Sprintf("%s|%s|%s|%v|%s",
			a.Source, a.Titre, a.Debut, a.EnRetard,
			strings.Join(jours, ",")))
	}
	sort.Strings(obtenu)
	sort.Strings(attendu)
	if len(obtenu) != len(attendu) {
		t.Fatalf("dates de contrat : %v, attendu %v", obtenu, attendu)
	}
	for i := range attendu {
		if obtenu[i] != attendu[i] {
			t.Fatalf("dates de contrat : %v, attendu %v", obtenu, attendu)
		}
	}
}

func TestLot185BPremierLancementPasseesSilencieuses(t *testing.T) {
	dossier := t.TempDir()
	ecrireAgenda(t, dossier, nil)
	chemin := filepath.Join(dossier, "documents", "contrats-maintenance",
		"2026", "cmt.json")
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		t.Fatal(err)
	}
	contenu := `{"type":"contrat_maintenance","numero":"CMT-EX-1",` +
		`"numero_base":"CMT-EX-1","version_doc":1,` +
		`"cree_le":"2026-01-01T09:00:00","donnees":{` +
		`"client":{"nom":"Client exemple"},"etat_contrat":"signe",` +
		`"debut":"2026-01-05","duree_mois":12,"duree_max_mois":36,` +
		`"preavis_mois":3,"visites_par_an":0,` +
		`"echeances":[{"id":"e1","date":"2026-12-20","montant":1000}]}}`
	if err := os.WriteFile(chemin, []byte(contenu), 0o644); err != nil {
		t.Fatal(err)
	}
	notif := &notifieurFactice{}
	s := nouveauSurveillantRappels(dossier, notif.Notifier, nil)
	horloge := time.Date(2026, 12, 27, 10, 0, 0, 0, time.UTC)
	s.maintenant = func() time.Time { return horloge }
	// Premier lancement : l'échéance déjà passée ne sonne pas.
	if alertes := s.verifierAgenda(); len(alertes) != 0 {
		t.Fatalf("premier lancement, aucune alerte passée : %+v", alertes)
	}
	if notif.nb() != 0 {
		t.Fatalf("aucune notification attendue : %d", notif.nb())
	}
}

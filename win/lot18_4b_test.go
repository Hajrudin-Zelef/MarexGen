package main

// Lot 18-4 B : une semaine sur deux, journée entière sans heure
// inventée, documents à faire et rapport de la semaine — mêmes données
// que tests/test_lot18_4b.py (fixture commune), même résultat.

import (
	"encoding/json"
	"os"
	"path/filepath"
	"sort"
	"testing"
	"time"
)

func TestLot184BCommunPythonGo(t *testing.T) {
	brut, err := os.ReadFile(filepath.Join("..", "tests",
		"lot18_4b_commun.json"))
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
		Suivi       map[string]any `json:"suivi"`
		AttenduAuto []struct {
			ID       string `json:"id"`
			Titre    string `json:"titre"`
			Debut    string `json:"debut"`
			EnRetard bool   `json:"en_retard"`
		} `json:"attendu_auto"`
		AttenduOccurrences map[string][]string `json:"attendu_occurrences"`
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
	if err := os.MkdirAll(filepath.Join(dossier, "suivi"), 0o755); err != nil {
		t.Fatal(err)
	}
	suivi, _ := json.Marshal(commun.Suivi)
	if err := os.WriteFile(filepath.Join(dossier, "suivi", "suivi.json"),
		suivi, 0o644); err != nil {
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
		if auto.Source != "document" && auto.Source != "rapport-semaine" {
			continue
		}
		enRetard := "false"
		if auto.EnRetard {
			enRetard = "true"
		}
		obtenu = append(obtenu, auto.ElementID+"|"+auto.Titre+"|"+
			auto.Occurrence+"|"+enRetard)
	}
	var attendu []string
	for _, a := range commun.AttenduAuto {
		enRetard := "false"
		if a.EnRetard {
			enRetard = "true"
		}
		attendu = append(attendu, a.ID+"|"+a.Titre+"|"+a.Debut+"|"+enRetard)
	}
	sort.Strings(obtenu)
	sort.Strings(attendu)
	if len(obtenu) != len(attendu) {
		t.Fatalf("échéances auto : %v, attendu %v", obtenu, attendu)
	}
	for i := range attendu {
		if obtenu[i] != attendu[i] {
			t.Fatalf("échéances auto : %v, attendu %v", obtenu, attendu)
		}
	}
	// Une semaine sur deux, passage d'année : mêmes dates que Python.
	ancre := time.Date(2026, 12, 26, 9, 0, 0, 0, maintenant.Location())
	var dates []string
	for k := 0; k < 3; k++ {
		dates = append(dates,
			occurrenceAgenda(ancre, k, "semaine", 2).Format("2006-01-02"))
	}
	attendues := commun.AttenduOccurrences["e3"]
	for i := range attendues {
		if dates[i] != attendues[i] {
			t.Fatalf("occurrences : %v, attendu %v", dates, attendues)
		}
	}
}

func TestLot184BJourneeEntiereSansHeureInventee(t *testing.T) {
	dossier := t.TempDir()
	// Journée entière demain, rappel veille + 60 minutes avant : seule
	// la veille sonne, jamais « 60 minutes avant 9 h » inventé.
	element := elementTest("e1", "Journée chantier", "2027-01-05")
	element["journee_entiere"] = true
	element["rappels"] = []map[string]any{
		{"genre": "veille", "heure": "18:00"}, {"minutes": 60}}
	ecrireAgenda(t, dossier, []map[string]any{element})
	notif := &notifieurFactice{}
	s := nouveauSurveillantRappels(dossier, notif.Notifier, nil)
	horloge := time.Date(2027, 1, 4, 18, 0, 0, 0, time.UTC)
	s.maintenant = func() time.Time { return horloge }
	alertes := s.verifierAgenda()
	if len(alertes) != 1 {
		t.Fatalf("veille seulement attendue : %+v", alertes)
	}
	// Le lendemain à 8 h : toujours rien (pas d'heure inventée).
	horloge = time.Date(2027, 1, 5, 8, 0, 0, 0, time.UTC)
	if alertes := s.verifierAgenda(); len(alertes) != 0 {
		t.Fatalf("aucune alerte à heure inventée : %+v", alertes)
	}
}

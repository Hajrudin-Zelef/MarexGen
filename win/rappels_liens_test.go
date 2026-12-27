package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func dossierLiensTest(t *testing.T, etat string) string {
	t.Helper()
	dossier := t.TempDir()
	_ = os.MkdirAll(filepath.Join(dossier, "actualites"), 0o755)
	if etat != "" {
		_ = os.WriteFile(filepath.Join(dossier, "actualites", "etat-liens.json"),
			[]byte(etat), 0o644)
	}
	return dossier
}

func TestRappelLiensRienAEnvoyer(t *testing.T) {
	s := &surveillantRappels{dossier: dossierLiensTest(t,
		`{"jours":{"2027-01-04":[{"envoye":true}]}}`)}
	maintenant := time.Date(2027, 1, 5, 17, 0, 0, 0, time.Local)
	if alertes := s.alertesLiens(maintenant); len(alertes) != 0 {
		t.Fatalf("rien à envoyer = aucun rappel, reçu %v", alertes)
	}
}

func TestRappelLiensTexteEtHeure(t *testing.T) {
	s := &surveillantRappels{dossier: dossierLiensTest(t,
		`{"jours":{"2027-01-03":[{"envoye":false},{"envoye":false}],"2027-01-04":[{"envoye":false}],"2027-01-05":[{"envoye":false},{"envoye":true}]}}`)}
	maintenant := time.Date(2027, 1, 5, 17, 0, 0, 0, time.Local)
	alertes := s.alertesLiens(maintenant)
	var aujourdhui *AlerteAgenda
	for i := range alertes {
		if alertes[i].Occurrence == "2027-01-05" {
			aujourdhui = &alertes[i]
		}
	}
	if aujourdhui == nil {
		t.Fatalf("alerte du jour absente : %v", alertes)
	}
	if aujourdhui.Titre != "3 jours de liens à envoyer (4 articles)" {
		t.Fatalf("texte = %q", aujourdhui.Titre)
	}
	if aujourdhui.quand.Hour() != 18 || aujourdhui.quand.Minute() != 0 {
		t.Fatalf("heure = %v", aujourdhui.quand)
	}
	// Téléphone : comptes seulement, même avec les titres activés.
	if message := messageAlerte(*aujourdhui, maintenant, true); message != aujourdhui.Titre {
		t.Fatalf("message téléphone = %q", message)
	}
}

func TestRappelLiensManqueDitOuverture(t *testing.T) {
	// PC éteint à 18 h, rouvert le lendemain matin : l'alerte d'hier
	// est calculée (manquée, dite une fois), pas disparue.
	s := &surveillantRappels{dossier: dossierLiensTest(t,
		`{"jours":{"2027-01-04":[{"envoye":false}]}}`)}
	maintenant := time.Date(2027, 1, 5, 8, 0, 0, 0, time.Local)
	trouvee := false
	for _, a := range s.alertesLiens(maintenant) {
		if a.Occurrence == "2027-01-04" && a.quand.Before(maintenant) {
			trouvee = true
		}
	}
	if !trouvee {
		t.Fatal("rappel manqué d'hier absent du calcul")
	}
}

func TestRappelLiensEteint(t *testing.T) {
	dossier := dossierLiensTest(t, `{"jours":{"2027-01-04":[{"envoye":false}]}}`)
	_ = os.WriteFile(filepath.Join(dossier, "actualites", "lecture-reglages.json"),
		[]byte(`{"rappelSoir":false,"rappelHeure":"19:30"}`), 0o644)
	s := &surveillantRappels{dossier: dossier}
	maintenant := time.Date(2027, 1, 5, 17, 0, 0, 0, time.Local)
	if alertes := s.alertesLiens(maintenant); len(alertes) != 0 {
		t.Fatalf("interrupteur éteint = aucun rappel, reçu %v", alertes)
	}
}

func TestDecouperNumerote(t *testing.T) {
	parties := decouperNumerote("[[1]]\nBonjour le monde [2]\n\n[[2]]\nDeuxième bloc", 2)
	if len(parties) != 2 || parties[0] != "Bonjour le monde [2]" ||
		!strings.Contains(parties[1], "Deuxième") {
		t.Fatalf("parties = %v", parties)
	}
	if decouperNumerote("sans numéros", 2) != nil {
		t.Fatal("texte sans numéros accepté")
	}
}

func TestRappelLiensPasDeFauxOubli(t *testing.T) {
	// Tout était envoyé hier ; premier article ouvert ce matin à 9 h :
	// pas de rappel « manqué » d'hier 18 h.
	s := &surveillantRappels{dossier: dossierLiensTest(t,
		`{"jours":{"2027-01-05":[{"envoye":false,"ouvert":"2027-01-05 09:00"}]}}`)}
	for _, heure := range []int{9, 20} {
		maintenant := time.Date(2027, 1, 5, heure, 5, 0, 0, time.Local)
		for _, a := range s.alertesLiens(maintenant) {
			if a.quand.Before(maintenant) && (heure == 9 || a.Occurrence != "2027-01-05") {
				t.Fatalf("faux oubli à %d h : %s", heure, a.Occurrence)
			}
		}
	}
}

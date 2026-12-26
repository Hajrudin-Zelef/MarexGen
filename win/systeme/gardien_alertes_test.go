package systeme

// Lot 16E, partie B : cases Gardien par domaine (ancien fichier =
// activées), alerte Gardien sans doublon 16B, cible de clic.

import (
	"os"
	"path/filepath"
	"testing"
)

func TestReglagesGardienAncienFichierActivees(t *testing.T) {
	dossier := t.TempDir()
	// Ancien fichier de réglages, sans les cases Gardien.
	ancien := `{"toutCouper":false,"aucunAntivirus":true,"pareFeuCoupe":false}`
	if err := os.WriteFile(filepath.Join(dossier, "reglages-alertes-sante.json"),
		[]byte(ancien), 0o644); err != nil {
		t.Fatal(err)
	}
	c := NouveauCollecteur(nil, dossier, nil)
	r := c.ReglagesAlertes()
	if !r.GardienWifi || !r.GardienImprimante || !r.GardienPilote ||
		!r.GardienSon || !r.GardienPlantage {
		t.Fatalf("cases Gardien non activées sur ancien fichier : %+v", r)
	}
	if r.PareFeuCoupe {
		t.Fatal("case explicitement fausse redevenue vraie")
	}
	// Défauts sans fichier : activées aussi.
	c2 := NouveauCollecteur(nil, t.TempDir(), nil)
	if r2 := c2.ReglagesAlertes(); !r2.GardienWifi || !r2.GardienPlantage {
		t.Fatalf("défauts Gardien : %+v", r2)
	}
}

func TestAlerterGardienSansDoublon16B(t *testing.T) {
	var bulles []string
	c := NouveauCollecteur(nil, t.TempDir(), func(titre, corps string) {
		bulles = append(bulles, "simple:"+titre)
	})
	c.NotifierCible = func(titre, corps, cible string) {
		bulles = append(bulles, cible+":"+titre)
	}
	// Le 16B a déjà alerté le service d'impression : pas de 2e bulle.
	c.alerter("sante-imprimante-service", "Mon PC : service arrêté", "x")
	if c.AlerterGardien("gardien:imprimante-service-arrete",
		"sante-imprimante-service", "Gardien : impression", "x",
		"gardien:imprimante-service-arrete") {
		t.Fatal("doublon 16B → Gardien")
	}
	// Le Gardien alerte le premier : le 16B ne ré-alerte pas.
	if !c.AlerterGardien("gardien:imprimante-travail-bloque",
		"sante-impression-bloquee", "Gardien : travail bloqué", "x",
		"gardien:imprimante-travail-bloque") {
		t.Fatal("alerte Gardien refusée à tort")
	}
	if c.alerter("sante-impression-bloquee", "Mon PC : travail bloqué", "x") {
		t.Fatal("doublon Gardien → 16B")
	}
	// Une par cause et par jour, cible de clic transmise.
	if c.AlerterGardien("gardien:imprimante-travail-bloque",
		"sante-impression-bloquee", "Gardien : travail bloqué", "x",
		"gardien:imprimante-travail-bloque") {
		t.Fatal("seconde bulle le même jour")
	}
	// Famille appareil : le 16B a alerté un appareil, le Gardien se tait.
	c.alerter("sante-appareil:peripherique de test", "Mon PC : appareil", "x")
	if c.AlerterGardien("gardien:pilote-appareil", "sante-appareil:",
		"Gardien : pilote", "x", "gardien:pilote-appareil") {
		t.Fatal("doublon appareil 16B → Gardien")
	}
	// Après un redémarrage : le fait dit par le Gardien n'est pas redit,
	// et un fait daté est consommé une seule fois.
	c2 := NouveauCollecteur(nil, c.dossier, nil)
	if c2.alerter("sante-impression-bloquee", "Mon PC : travail bloqué", "x") {
		t.Fatal("doublon après redémarrage")
	}
	if !c2.dejaDitParGardien("sante-impression-bloquee") || c2.dejaDitParGardien("sante-impression-bloquee") {
		t.Fatal("fait du Gardien : dit une fois attendu")
	}
	attendues := []string{
		"simple:Mon PC : service arrêté",
		"gardien:imprimante-travail-bloque:Gardien : travail bloqué",
		"simple:Mon PC : appareil",
	}
	if len(bulles) != len(attendues) {
		t.Fatalf("bulles %v", bulles)
	}
	for i := range attendues {
		if bulles[i] != attendues[i] {
			t.Fatalf("bulle %d : %q, attendue %q", i, bulles[i], attendues[i])
		}
	}
}

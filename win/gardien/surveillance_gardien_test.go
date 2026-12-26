package gardien

import (
	"testing"
	"time"
)

func releveService(nom string, etat EtatServiceLeger) ReleveLeger {
	return ReleveLeger{
		Services:  map[string]EtatServiceLeger{nom: etat},
		Connexion: ConnexionPresente,
	}
}

func TestSurveillanceConfirmationDeuxControles(t *testing.T) {
	depart := time.Date(2026, 1, 5, 10, 0, 0, 0, time.UTC)
	s := nouveauSurveillant(depart)
	// Un seul contrôle en panne : rien.
	if d := s.observer(releveService("WlanSvc", ServiceArrete), depart, false); len(d) != 0 {
		t.Fatalf("1er contrôle : %v", d)
	}
	// Deuxième : diagnostic du domaine, une seule fois.
	if d := s.observer(releveService("WlanSvc", ServiceArrete), depart.Add(2*time.Minute), false); len(d) != 1 || d[0] != "wifi" {
		t.Fatalf("2e contrôle : %v", d)
	}
	if d := s.observer(releveService("WlanSvc", ServiceArrete), depart.Add(4*time.Minute), false); len(d) != 0 {
		t.Fatalf("3e contrôle (déjà signalé) : %v", d)
	}
	// Retour en cours, puis panne à nouveau : re-signalé après 2.
	// Panne finie : diagnostic refait, pour effacer la panne de l'écran.
	if d := s.observer(releveService("WlanSvc", ServiceEnCours), depart.Add(6*time.Minute), false); len(d) != 1 || d[0] != "wifi" {
		t.Fatalf("panne finie : %v", d)
	}
	s.observer(releveService("WlanSvc", ServiceArrete), depart.Add(8*time.Minute), false)
	if d := s.observer(releveService("WlanSvc", ServiceArrete), depart.Add(10*time.Minute), false); len(d) != 1 {
		t.Fatalf("nouvelle panne : %v", d)
	}
	// Inconnu : casse la confirmation, n'est pas une panne.
	s2 := nouveauSurveillant(depart)
	s2.observer(releveService("Spooler", ServiceArrete), depart, false)
	s2.observer(releveService("Spooler", ServiceInconnu), depart.Add(2*time.Minute), false)
	if d := s2.observer(releveService("Spooler", ServiceArrete), depart.Add(4*time.Minute), false); len(d) != 0 {
		t.Fatalf("inconnu entre deux pannes : %v", d)
	}
	// Connexion absente confirmée → domaine wifi.
	s3 := nouveauSurveillant(depart)
	absente := ReleveLeger{Services: map[string]EtatServiceLeger{}, Connexion: ConnexionAbsente}
	s3.observer(absente, depart, false)
	if d := s3.observer(absente, depart.Add(2*time.Minute), false); len(d) != 1 || d[0] != "wifi" {
		t.Fatalf("connexion absente : %v", d)
	}
}

func TestSurveillanceVeilleEtSilence(t *testing.T) {
	depart := time.Date(2026, 1, 5, 10, 0, 0, 0, time.UTC)
	s := nouveauSurveillant(depart)
	// Silence 3 min après le démarrage.
	if s.peutAlerter(depart.Add(2 * time.Minute)) {
		t.Fatal("alerte autorisée avant 3 min")
	}
	if !s.peutAlerter(depart.Add(3 * time.Minute)) {
		t.Fatal("alerte toujours interdite après 3 min")
	}
	s.observer(releveService("WlanSvc", ServiceArrete), depart.Add(4*time.Minute), false)
	// Sortie de veille.
	apresVeille := depart.Add(64 * time.Minute)
	s.observer(releveService("WlanSvc", ServiceArrete), apresVeille, true)
	if s.peutAlerter(apresVeille.Add(time.Minute)) {
		t.Fatal("alerte autorisée juste après la veille")
	}
	if !s.peutAlerter(apresVeille.Add(3 * time.Minute)) {
		t.Fatal("silence de veille trop long")
	}
	// Confirmations refaites après la veille : le contrôle de sortie
	// de veille compte pour 1, pas pour 2.
	if d := s.observer(releveService("WlanSvc", ServiceEnCours), apresVeille.Add(2*time.Minute), false); len(d) != 0 {
		t.Fatalf("après veille : %v", d)
	}
}

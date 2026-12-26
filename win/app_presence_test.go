package main

// Lot 16C, backend : bindings Présence — défauts, persistance,
// coffre verrouillé, pause, événement « presence:message » et
// bulle silencieuse fenêtre cachée.

import (
	"testing"
	"time"

	"marexgen/win/presence"
)

func appPresenceTest(t *testing.T) (*App, *emetteurFactice) {
	t.Helper()
	app, _, _, emi := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()
	app.motDePasse = "test"
	return app, emi
}

func TestPresenceBindingsReglagesEtCoffre(t *testing.T) {
	app, _ := appPresenceTest(t)
	if r := app.PresenceReglages(); r != presence.ReglagesDefaut() {
		t.Fatalf("défauts : %+v", r)
	}
	r := presence.ReglagesDefaut()
	r.FrequenceMinutes = 30
	r.Proverbe = false
	if got := app.PresenceDefinirReglages(r); got.FrequenceMinutes != 30 || got.Proverbe {
		t.Fatalf("définir : %+v", got)
	}
	// Persistés : une autre app sur le même dossier les relit.
	app2, _ := appPresenceTest(t)
	app2.dossierApp = app.dossierApp
	if got := app2.PresenceReglages(); got.FrequenceMinutes != 30 || got.Proverbe {
		t.Fatalf("réglages relus : %+v", got)
	}
	// Pause 1h puis reprise.
	if got := app.PresencePause("1h"); got.PauseJusqua == "" {
		t.Fatalf("pause 1h : %+v", got)
	}
	if got := app.PresencePause("reprendre"); got.PauseJusqua != "" {
		t.Fatalf("reprendre : %+v", got)
	}
	// Coffre verrouillé : aucune écriture, lecture inchangée.
	app.motDePasse = ""
	r.FrequenceMinutes = 60
	if got := app.PresenceDefinirReglages(r); got.FrequenceMinutes != 30 {
		t.Fatalf("définir verrouillé : %+v", got)
	}
	if got := app.PresencePause("1h"); got.PauseJusqua != "" {
		t.Fatalf("pause verrouillée : %+v", got)
	}
	app.PresencePasInteresse("a-gen-1") // sans effet, sans panique
	app.PresenceFermer("a-gen-1")
	app.PresenceEtatSam(true)
	app.PresenceEtatSam(false)
}

// notifieurSilencieuxFactice : bulle silencieuse comptée.
type notifieurSilencieuxFactice struct {
	bulles []struct{ titre, corps, cible string }
}

func (n *notifieurSilencieuxFactice) Notifier(titre, corps string) {}
func (n *notifieurSilencieuxFactice) NotifierSilencieux(titre, corps, cible string) bool {
	n.bulles = append(n.bulles, struct{ titre, corps, cible string }{titre, corps, cible})
	return true
}

func TestPresenceEvenementEtBulle(t *testing.T) {
	app, emi := appPresenceTest(t)
	maintenant := time.Date(2026, 12, 26, 10, 0, 0, 0, time.Local)
	cachee := false
	app.moteurPresence = presence.NouveauMoteur(t.TempDir(), presence.Dependances{
		Maintenant: func() time.Time { return maintenant },
		Messages: func() []presence.MessageEcrit {
			return []presence.MessageEcrit{
				{ID: "a-1", Sorte: presence.SorteAstuce, Texte: "Astuce de test"},
				{ID: "a-2", Sorte: presence.SorteAstuce, Texte: "Autre astuce"},
			}
		},
		Afficher:      app.afficherPresence,
		Notifier:      app.notifierPresence,
		FenetreCachee: func() bool { return cachee },
		Deverrouille:  func() bool { return true },
		PleinEcran:    func() (bool, error) { return false, nil },
		MicroCamera:   func() (bool, error) { return false, nil },
		Inactivite:    func() (time.Duration, error) { return 0, nil },
	})
	// Seule l'astuce, pour un enchaînement déterministe.
	r := presence.ReglagesDefaut()
	r.BienEtre, r.Proverbe, r.Info = false, false, false
	app.PresenceDefinirReglages(r)

	maintenant = maintenant.Add(10 * time.Minute)
	if !app.moteurPresence.Verifier() {
		t.Fatal("rien montré fenêtre visible")
	}
	if !emi.aEmis("presence:message") {
		t.Fatalf("événement absent, émis : %v", emi.noms)
	}
	emi.mu.Lock()
	payload := emi.payloads[len(emi.payloads)-1][0]
	emi.mu.Unlock()
	msg, ok := payload.(presence.Message)
	if !ok || msg.ID != "a-1" || msg.Sorte != presence.SorteAstuce || msg.Texte == "" {
		t.Fatalf("charge utile : %#v", payload)
	}

	// Fenêtre cachée : bulle silencieuse avec cible presence:<id>.
	notifieur := &notifieurSilencieuxFactice{}
	app.notifieur = notifieur
	cachee = true
	maintenant = maintenant.Add(10 * time.Minute)
	if !app.moteurPresence.Verifier() {
		t.Fatal("rien notifié fenêtre cachée")
	}
	if len(notifieur.bulles) != 1 || notifieur.bulles[0].cible != "presence:a-2" {
		t.Fatalf("bulles : %+v", notifieur.bulles)
	}
}

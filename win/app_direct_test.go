package main

import (
	"context"
	"fmt"
	"strings"
	"sync"
	"testing"
	"time"

	"marexgen/win/navigateur"
)

type execDirectTest struct {
	mu     sync.Mutex
	appels [][]string
	tabs   string
}

func (e *execDirectTest) Executer(_ context.Context, args ...string) (string, error) {
	e.mu.Lock()
	e.appels = append(e.appels, append([]string(nil), args...))
	e.mu.Unlock()
	if len(args) > 0 && args[0] == "tabs" {
		return e.tabs, nil
	}
	return "", nil
}

func (e *execDirectTest) aCommande(contient string) bool {
	e.mu.Lock()
	defer e.mu.Unlock()
	for _, a := range e.appels {
		if strings.Contains(strings.Join(a, " "), contient) {
			return true
		}
	}
	return false
}

func installerDirect(t *testing.T, app *App, ex *execDirectTest, dureeSansImage time.Duration) *execDirectTest {
	t.Helper()
	t0 := time.Now().UTC()
	ex.tabs = fmt.Sprintf(`{"tabs":[{"tab":42,"url":"https://sam.test/page","title":"Page SAM","lent":false,"lastUsed":%q,"busy":false,"browser":"chrome-this-computer","window":1}]}`,
		t0.Add(5*time.Second).Format("2006-01-02T15:04:05.000Z"))
	app.directActif.Store(true)
	app.direct = navigateur.NouveauGestionnaire(navigateur.Options{
		Executeur:            ex,
		Disponible:           func() bool { return true },
		Actif:                func() bool { return app.directActif.Load() },
		DossierTemp:          t.TempDir(),
		Emettre:              app.emettreDirect,
		Maintenant:           func() time.Time { return t0 },
		UUID:                 func() string { return "app-test" },
		DelaiCommande:        300 * time.Millisecond,
		IntervalleVerif:      15 * time.Millisecond,
		IntervalleLecture:    5 * time.Millisecond,
		IntervalleScreenshot: 5 * time.Millisecond,
		IntervalleMinImage:   5 * time.Millisecond,
		DelaiSansImage:       dureeSansImage,
		DureeRotation:        5 * time.Second,
	})
	return ex
}

func (e *emetteurFactice) payloadDe(nom string) map[string]any {
	e.mu.Lock()
	defer e.mu.Unlock()
	for i := len(e.noms) - 1; i >= 0; i-- {
		if e.noms[i] == nom && len(e.payloads[i]) > 0 {
			if m, ok := e.payloads[i][0].(map[string]any); ok {
				return m
			}
		}
	}
	return nil
}

func TestDirectTexteEtFinTourEmettentEtAnnulent(t *testing.T) {
	app, pont, _, emi := nouvelleAppDeTest(t)
	ex := &execDirectTest{}
	installerDirect(t, app, ex, 2*time.Second)

	pont.events <- map[string]any{"name": "tour_debut"}
	pont.events <- map[string]any{"name": "texte_delta", "texte": "```bash\nbrowse navigate \"https://sam.test/page\"\n```"}

	deadline := time.Now().Add(time.Second)
	for time.Now().Before(deadline) && !ex.aCommande("recording 42 start") {
		time.Sleep(2 * time.Millisecond)
	}
	if !ex.aCommande("recording 42 start") {
		t.Fatalf("enregistrement non lancé : %v", ex.appels)
	}
	deadline = time.Now().Add(time.Second)
	for time.Now().Before(deadline) && emi.payloadDe("pont:navigateur_direct") == nil {
		time.Sleep(2 * time.Millisecond)
	}
	ev := emi.payloadDe("pont:navigateur_direct")
	if ev == nil || ev["domaine"] != "sam.test" || ev["titre"] != "Page SAM" {
		t.Fatalf("événement direct = %v", ev)
	}

	pont.events <- map[string]any{"name": "tour_fin", "meta": map[string]any{"repondu": true}}
	deadline = time.Now().Add(time.Second)
	for time.Now().Before(deadline) && !ex.aCommande("recording 42 cancel") {
		time.Sleep(2 * time.Millisecond)
	}
	if !ex.aCommande("recording 42 cancel") {
		t.Fatalf("cancel non lancé à tour_fin : %v", ex.appels)
	}
	if app.direct.Attendre(time.Second) != true {
		t.Fatal("goroutine direct non terminée")
	}
}

func TestDirectArreterEmetFinImmediatement(t *testing.T) {
	app, pont, _, emi := nouvelleAppDeTest(t)
	ex := &execDirectTest{}
	installerDirect(t, app, ex, 2*time.Second)
	pont.events <- map[string]any{"name": "tour_debut"}
	pont.events <- map[string]any{"name": "texte_delta", "texte": "```bash\nbrowse navigate \"https://sam.test/page\"\n```"}
	deadline := time.Now().Add(time.Second)
	for time.Now().Before(deadline) && !ex.aCommande("recording 42 start") {
		time.Sleep(2 * time.Millisecond)
	}
	d := time.Now()
	app.Arreter()
	if time.Since(d) > 100*time.Millisecond {
		t.Fatalf("Arreter a attendu %v", time.Since(d))
	}
	ev := emi.payloadDe("pont:navigateur_direct")
	if ev == nil || ev["etat"] != "fin" {
		t.Fatalf("dernier événement direct = %v, veux fin immédiat", ev)
	}
	app.direct.Attendre(time.Second)
	if !ex.aCommande("recording 42 cancel") {
		t.Fatalf("cancel manquant après Arrêter : %v", ex.appels)
	}
}

func TestDirectReglageEteintEtMasquer(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	ex := &execDirectTest{}
	installerDirect(t, app, ex, 2*time.Second)

	// réglage éteint via ParametresEcrire : plus aucun enregistrement
	res := make(chan Reponse, 1)
	go func() { res <- app.ParametresEcrire("navigateur_direct", false) }()
	cmd := pont.attendreCommande(t)
	if cmd["name"] != "settings_set" || cmd["cle"] != "navigateur_direct" {
		t.Fatalf("commande = %v", cmd)
	}
	pont.repondre("ok", map[string]any{"parametres": map[string]any{"navigateur_direct": false}})
	<-res
	if app.directActif.Load() {
		t.Fatal("directActif devrait être false après réglage éteint")
	}
	pont.events <- map[string]any{"name": "tour_debut"}
	pont.events <- map[string]any{"name": "texte_delta", "texte": "```bash\nbrowse navigate \"https://sam.test/page\"\n```"}
	time.Sleep(50 * time.Millisecond)
	if ex.aCommande("recording 42") {
		t.Fatalf("enregistrement lancé malgré réglage éteint : %v", ex.appels)
	}

	// réactivé puis Masquer : capture arrêtée, aucun nouvel enregistrement
	avant := pont.compte()
	res = make(chan Reponse, 1)
	go func() { res <- app.ParametresEcrire("navigateur_direct", true) }()
	deadlineCmd := time.Now().Add(time.Second)
	for time.Now().Before(deadlineCmd) && pont.compte() == avant {
		time.Sleep(2 * time.Millisecond)
	}
	if pont.compte() == avant {
		t.Fatal("ParametresEcrire(true) non envoyé")
	}
	pont.repondre("ok", map[string]any{"parametres": map[string]any{"navigateur_direct": true}})
	<-res
	pont.events <- map[string]any{"name": "tour_debut"}
	pont.events <- map[string]any{"name": "texte_delta", "texte": "```bash\nbrowse navigate \"https://sam.test/page\"\n```"}
	deadline := time.Now().Add(time.Second)
	for time.Now().Before(deadline) && !ex.aCommande("recording 42 start") {
		time.Sleep(2 * time.Millisecond)
	}
	if !ex.aCommande("recording 42 start") {
		t.Fatalf("start attendu après réactivation : %v", ex.appels)
	}
	app.MasquerDirect()
	if app.direct.Attendre(time.Second) != true {
		t.Fatal("goroutine non terminée après Masquer")
	}
	if !ex.aCommande("recording 42 cancel") {
		t.Fatalf("cancel manquant après Masquer : %v", ex.appels)
	}
}

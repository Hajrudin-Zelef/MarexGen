package main

import (
	"testing"
	"time"
)

// Détection d'un pont gelé (lot robustesse) : délais injectés courts.

func appPingDeTest(t *testing.T) (*App, *pontFactice) {
	t.Helper()
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.delaiPing = 10 * time.Millisecond
	app.delaiReponsePing = 20 * time.Millisecond
	app.seuilEvenementRecent = 0 // aucun événement « récent » par défaut
	return app, pont
}

func attendreCondition(t *testing.T, quoi string, cond func() bool) {
	t.Helper()
	limite := time.After(2 * time.Second)
	for !cond() {
		select {
		case <-limite:
			t.Fatalf("condition jamais vraie en 2 s : %s", quoi)
		default:
			time.Sleep(2 * time.Millisecond)
		}
	}
}

func nbPings(pont *pontFactice) int {
	pont.mu.Lock()
	defer pont.mu.Unlock()
	n := 0
	for _, cmd := range pont.envoyees {
		if cmd["name"] == "ping" {
			n++
		}
	}
	return n
}

func TestPingTroisSansReponsePontTue(t *testing.T) {
	app, pont := appPingDeTest(t)
	app.demarrerPing()

	attendreCondition(t, "pont tué après 3 pings sans réponse", func() bool {
		return pont.nbTues() >= 1
	})
	if nbPings(pont) < 3 {
		t.Fatalf("pings envoyés = %d, veux au moins 3 avant de tuer", nbPings(pont))
	}
}

func TestPingReponseRemetCompteurAZero(t *testing.T) {
	app, pont := appPingDeTest(t)
	// Échec, échec, réponse, échec, échec, réponse… : jamais 3 d'affilée.
	n := 0
	pont.surEnvoyer = func(cmd map[string]any) {
		if cmd["name"] != "ping" {
			return
		}
		n++
		if n%3 == 0 {
			pont.events <- map[string]any{"name": "ok", "id": cmd["id"]}
		}
	}
	app.demarrerPing()

	attendreCondition(t, "au moins 7 pings envoyés", func() bool {
		return nbPings(pont) >= 7
	})
	if pont.nbTues() != 0 {
		t.Fatalf("pont tué %d fois alors qu'une réponse remet le compteur à 0", pont.nbTues())
	}
}

func TestPingEvenementsRecentsPasTue(t *testing.T) {
	app, pont := appPingDeTest(t)
	app.seuilEvenementRecent = 10 * time.Second
	// Le pont parle (tour en cours) mais ne répond pas aux pings.
	pont.events <- map[string]any{"name": "texte_delta", "texte": "en cours…"}
	app.demarrerPing()

	attendreCondition(t, "au moins 5 pings sans réponse", func() bool {
		return nbPings(pont) >= 5
	})
	if pont.nbTues() != 0 {
		t.Fatal("pont tué alors qu'il a émis un événement récent : un pont qui parle n'est pas gelé")
	}
}

func TestPasDePingPendantAuthenticate(t *testing.T) {
	app, pont := appPingDeTest(t)
	app.mu.Lock()
	app.authEnCours = 1
	app.mu.Unlock()
	app.demarrerPing()

	time.Sleep(120 * time.Millisecond)
	if nbPings(pont) != 0 {
		t.Fatalf("%d pings envoyés pendant un authenticate en attente", nbPings(pont))
	}
	app.mu.Lock()
	app.authEnCours = 0
	app.mu.Unlock()
	attendreCondition(t, "pings repris après l'authenticate", func() bool {
		return nbPings(pont) >= 1
	})
}

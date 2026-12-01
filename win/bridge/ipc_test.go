package bridge

import (
	"bytes"
	"testing"
	"time"
)

// pontEcho : pont factice branché sur un processus sh qui renvoie chaque ligne
// reçue telle quelle (écho JSON Lines) — suffisant pour tester le fil IPC.
func pontEcho(t *testing.T) *Pont {
	t.Helper()
	return nouveauPont(
		[]string{"sh", "-c", `while IFS= read -r ligne; do printf '%s\n' "$ligne"; done`},
		t.TempDir(),
		&bytes.Buffer{},
	)
}

func attendreEvenement(t *testing.T, ev <-chan map[string]any) map[string]any {
	t.Helper()
	select {
	case e := <-ev:
		return e
	case <-time.After(2 * time.Second):
		t.Fatal("aucun événement reçu en 2 s")
		return nil
	}
}

func verifierEvenementAucun(t *testing.T, ev <-chan map[string]any) {
	t.Helper()
	select {
	case e := <-ev:
		t.Fatalf("événement inattendu : %v", e)
	case <-time.After(150 * time.Millisecond):
	}
}

// RED : Envoyer doit poser un id de corrélation automatique (compteur 1, 2, …).
func TestEnvoyerAssigneIds(t *testing.T) {
	p := pontEcho(t)
	if err := p.Demarrer(); err != nil {
		t.Fatalf("démarrage : %v", err)
	}
	defer p.Arreter()

	// Après le détour JSON (écho sh), les nombres arrivent en float64.
	idDe := func(e map[string]any) int { return int(e["id"].(float64)) }

	p.Envoyer(map[string]any{"name": "auth", "mdp": "x"})
	e := attendreEvenement(t, p.Evenements())
	if e["name"] != "auth" {
		t.Fatalf("name = %v, veux auth", e["name"])
	}
	if id := idDe(e); id != 1 {
		t.Fatalf("id = %d, veux 1 (compteur automatique)", id)
	}

	p.Envoyer(map[string]any{"name": "envoi", "texte": "coucou"})
	e = attendreEvenement(t, p.Evenements())
	if id := idDe(e); id != 2 {
		t.Fatalf("id = %d, veux 2 (compteur incrémenté)", id)
	}
}

// RED : si l'appelant pose déjà un id, Envoyer ne l'écrase pas et le compteur
// n'est pas consommé.
func TestEnvoyerConserveIdFourni(t *testing.T) {
	p := pontEcho(t)
	if err := p.Demarrer(); err != nil {
		t.Fatalf("démarrage : %v", err)
	}
	defer p.Arreter()

	p.Envoyer(map[string]any{"name": "stop", "id": 42})
	e := attendreEvenement(t, p.Evenements())
	if id := int(e["id"].(float64)); id != 42 {
		t.Fatalf("id = %d, veux 42 (id fourni conservé)", id)
	}

	p.Envoyer(map[string]any{"name": "envoi"})
	e = attendreEvenement(t, p.Evenements())
	if id := int(e["id"].(float64)); id != 1 {
		t.Fatalf("id = %d, veux 1 (compteur non consommé par l'id fourni)", id)
	}
}

// RED : une ligne non JSON (ou sans "name" string) doit être ignorée par le
// lecteur, pas faire planter la goroutine ni polluer le canal.
func TestEvenementsIgnoreLignesInvalides(t *testing.T) {
	p := nouveauPont(
		[]string{"sh", "-c", `printf 'pas du json\n{"sans_nom": 1}\n{"name": "ok"}\n'`},
		t.TempDir(),
		&bytes.Buffer{},
	)
	if err := p.Demarrer(); err != nil {
		t.Fatalf("démarrage : %v", err)
	}
	defer p.Arreter()

	e := attendreEvenement(t, p.Evenements())
	if e["name"] != "ok" {
		t.Fatalf("name = %v, veux ok (seule ligne valide)", e["name"])
	}
	verifierEvenementAucun(t, p.Evenements())
}

// RED : Envoyer sans processus démarré ne doit ni paniquer ni bloquer.
func TestEnvoyerSansProcessusNePaniquePas(t *testing.T) {
	p := nouveauPont([]string{"sh", "-c", "true"}, t.TempDir(), &bytes.Buffer{})
	p.Envoyer(map[string]any{"name": "auth"})
}

// RED : Demarrer doit renvoyer une erreur claire si la commande n'existe pas.
func TestDemarrerCommandeInexistante(t *testing.T) {
	p := nouveauPont([]string{"commande-inexistante-marexgen-xyz"}, t.TempDir(), &bytes.Buffer{})
	if err := p.Demarrer(); err == nil {
		t.Fatal("Demarrer aurait dû échouer pour une commande inexistante")
	}
}

// RED : Arreter doit terminer le processus (Attendre se débloque) et être
// idempotent.
func TestArreterTermineLeProcessus(t *testing.T) {
	p := pontEcho(t)
	if err := p.Demarrer(); err != nil {
		t.Fatalf("démarrage : %v", err)
	}

	p.Envoyer(map[string]any{"name": "auth"})
	attendreEvenement(t, p.Evenements())

	p.Arreter()
	_ = p.Attendre() // se débloque dès que le processus est mort
	p.Arreter()      // deuxième appel : sans effet, pas de panique
}

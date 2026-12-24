package main

import (
	"testing"
	"time"
)

// Task 4 portable : premier lancement — création du coffre via le pont.

// CreerCoffre envoie coffre_creer {password, app_password, cles} et attend
// la réponse corrélée (comme Authentifier, sans retenir le mot de passe :
// l'écran enchaîne avec Authentifier).
func TestCreerCoffreEnvoieCommandeEtRetourneOk(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)

	resultat := make(chan Reponse, 1)
	go func() {
		resultat <- app.CreerCoffre("secret-coffre", "secret-app",
			map[string]string{"deepseek_api_key": "sk-test"})
	}()

	cmd := pont.attendreCommande(t)
	if cmd["name"] != "coffre_creer" {
		t.Fatalf("commande = %v, veux coffre_creer", cmd["name"])
	}
	if cmd["password"] != "secret-coffre" || cmd["app_password"] != "secret-app" {
		t.Fatalf("mots de passe absents de la commande : %v", cmd)
	}
	cles, _ := cmd["cles"].(map[string]string)
	if cles["deepseek_api_key"] != "sk-test" {
		t.Fatalf("clés absentes de la commande : %v", cmd)
	}
	pont.events <- map[string]any{"name": "ok", "id": cmd["id"]}

	select {
	case r := <-resultat:
		if r.Nom != "ok" {
			t.Fatalf("Reponse = %+v, veux ok", r)
		}
	case <-time.After(time.Second):
		t.Fatal("CreerCoffre bloqué malgré la réponse ok")
	}
}

// Refus du pont (coffre existant) : l'erreur remonte telle quelle, sans
// mot de passe retenu (rien à retenir : la création a échoué).
func TestCreerCoffreErreurRemontee(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)

	resultat := make(chan Reponse, 1)
	go func() { resultat <- app.CreerCoffre("s", "a", nil) }()

	cmd := pont.attendreCommande(t)
	pont.events <- map[string]any{"name": "erreur", "id": cmd["id"], "message": "un coffre existe déjà"}

	select {
	case r := <-resultat:
		if r.Nom != "erreur" || r.Message != "un coffre existe déjà" {
			t.Fatalf("Reponse = %+v, veux l'erreur du pont", r)
		}
	case <-time.After(time.Second):
		t.Fatal("CreerCoffre bloqué malgré la réponse erreur")
	}
	if app.SessionRetenue() {
		t.Fatal("mot de passe retenu après un refus de création, veux rien")
	}
}

// Timeout : pas de spinner infini sur l'écran de création.
func TestCreerCoffreTimeout(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.delaiAppel = 50 * time.Millisecond
	app.essaisAuth = 1

	depuis := time.Now()
	r := app.CreerCoffre("s", "a", nil)
	if r.Nom != "erreur" || r.Message == "" {
		t.Fatalf("Reponse = %+v, veux erreur avec message", r)
	}
	if d := time.Since(depuis); d > time.Second {
		t.Fatalf("CreerCoffre a mis %v, veux ~delaiAppel", d)
	}
}

// CoffreExiste : requête corrélée coffre_statut pour le routage premier
// lancement. Pont muet ou en erreur → erreur, jamais « pas de coffre » (lot 14i).
func TestCoffreExiste(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)

	interroger := func(reponse map[string]any) (bool, error) {
		avant := pont.compte()
		type resultat struct {
			existe bool
			err    error
		}
		fini := make(chan resultat, 1)
		go func() {
			existe, err := app.CoffreExiste()
			fini <- resultat{existe, err}
		}()
		// Attendre une commande NOUVELLE (dernier() seul relit la précédente,
		// dont le destinataire est parti — réponse perdue et faux timeout).
		limite := time.After(2 * time.Second)
		for pont.compte() <= avant {
			select {
			case <-limite:
				t.Fatal("aucune commande envoyée")
			default:
				time.Sleep(time.Millisecond)
			}
		}
		cmd := pont.dernier()
		if cmd["name"] != "coffre_statut" {
			t.Fatalf("commande = %v, veux coffre_statut", cmd["name"])
		}
		rep := map[string]any{"name": "ok", "id": cmd["id"]}
		for k, v := range reponse {
			rep[k] = v
		}
		pont.events <- rep
		select {
		case r := <-fini:
			return r.existe, r.err
		case <-time.After(2 * time.Second):
			t.Fatal("CoffreExiste bloqué")
			return false, nil
		}
	}

	if existe, err := interroger(map[string]any{"configure": true}); !existe || err != nil {
		t.Fatal("CoffreExiste = false avec configure:true, veux true")
	}
	if existe, err := interroger(map[string]any{"configure": false}); existe || err != nil {
		t.Fatal("CoffreExiste = true avec configure:false, veux false")
	}
	if _, err := interroger(map[string]any{"name": "erreur"}); err == nil {
		t.Fatal("CoffreExiste sans erreur sur réponse erreur : l'app redemanderait les clés")
	}
}

func TestCoffreExisteTimeout(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.delaiAppel = 50 * time.Millisecond
	app.essaisAuth = 1 // une seule tentative : le test mesure UN délai
	if _, err := app.CoffreExiste(); err == nil {
		t.Fatal("CoffreExiste sans erreur alors que le pont est muet : l'app redemanderait les clés")
	}
}

// Le pont est lent à démarrer (même cause que TestAuthentifierRetentePendantLe
// Demarrage, constaté réel > 10 s) : CoffreExiste doit RETENTER au lieu de
// trancher « pas de coffre » au premier délai dépassé.
func TestCoffreExisteRetentePendantLeDemarrage(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.delaiAppel = 40 * time.Millisecond
	app.essaisAuth = 3
	app.delaiEntreEssais = 5 * time.Millisecond

	avant := pont.compte()
	fini := make(chan bool, 1)
	go func() {
		existe, err := app.CoffreExiste()
		fini <- existe && err == nil
	}()

	// Laisser la 1ʳᵉ tentative expirer SANS répondre (démarrage lent) : une
	// 2ᵉ interrogation doit partir avec son propre id de corrélation.
	limite := time.After(2 * time.Second)
	for pont.compte() < avant+2 {
		select {
		case <-limite:
			t.Fatal("aucune 2ᵉ interrogation après le 1ᵉʳ délai (pas de réessai)")
			return
		default:
			time.Sleep(time.Millisecond)
		}
	}
	cmd2 := pont.dernier()
	if cmd2["name"] != "coffre_statut" {
		t.Fatalf("commande = %v, veux coffre_statut", cmd2["name"])
	}
	// La map de la tentative n'est plus jamais mutée après son envoi
	// (copie par tentative) : lecture sans course possible.
	pont.events <- map[string]any{"name": "ok", "id": cmd2["id"], "configure": true}

	select {
	case v := <-fini:
		if !v {
			t.Fatal("CoffreExiste = false malgré la réponse du pont, veux true")
		}
	case <-time.After(2 * time.Second):
		t.Fatal("CoffreExiste bloqué malgré la reprise du pont")
	}
}

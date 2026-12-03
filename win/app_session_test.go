package main

import "testing"

// RED : après un rechargement de l'interface (WindowReload), l'app ne doit pas
// renvoyer au Login si le pont est toujours authentifié (mot de passe retenu
// côté Go, jamais exposé) — ni perdre la session active.

// SessionRetenue : le pont est-il encore authentifié côté Go ?
func TestSessionRetenueSuitLeMotDePasse(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	if app.SessionRetenue() {
		t.Fatal("sans authentification, SessionRetenue doit être faux")
	}
	app.motDePasse = "secret-retenu"
	if !app.SessionRetenue() {
		t.Fatal("mot de passe retenu : SessionRetenue doit être vrai")
	}
	app.Deconnecter()
	if app.SessionRetenue() {
		t.Fatal("après Deconnecter, SessionRetenue doit être faux")
	}
}

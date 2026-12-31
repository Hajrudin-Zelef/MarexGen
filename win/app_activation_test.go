package main

// Lot 19-1 : relais Go de l'activation — préparer (dialogue, écriture
// 0600, code seul en retour), choisir (chemin gardé côté Go), premier
// lancement (clés DPAPI sans exposition au front), ordre des clés avant
// authenticate. Faux pont comme app_portable_test.go, aucune vraie clé.

import (
	"encoding/base64"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

const fausseCleActivation = "fausse-cle-activation-0000wxyz"

// commandesDepuis : copie des commandes envoyées à partir de l'indice
// avant (le pont factice enregistre tout, dans l'ordre).
func commandesDepuis(pont *pontFactice, avant int) []map[string]any {
	pont.mu.Lock()
	defer pont.mu.Unlock()
	if avant > len(pont.envoyees) {
		return nil
	}
	return append([]map[string]any{}, pont.envoyees[avant:]...)
}

// attendreCommandes : attend au moins n commandes depuis avant, ou échoue.
func attendreCommandes(t *testing.T, pont *pontFactice, avant, n int) []map[string]any {
	t.Helper()
	limite := time.After(2 * time.Second)
	for {
		if cmds := commandesDepuis(pont, avant); len(cmds) >= n {
			return cmds
		}
		select {
		case <-limite:
			t.Fatalf("commandes depuis %d = %v, veux au moins %d", avant,
				commandesDepuis(pont, avant), n)
		default:
			time.Sleep(time.Millisecond)
		}
	}
}

func nomsCommandes(cmds []map[string]any) []string {
	noms := make([]string, len(cmds))
	for i, cmd := range cmds {
		noms[i], _ = cmd["name"].(string)
	}
	return noms
}

// sansSecret : ni le retour front ni les émissions pont:* ne portent le
// secret (clé ou contenu) — le relais direct est filtré (distribuer).
func sansSecret(t *testing.T, emi *emetteurFactice, secret string, retours ...map[string]any) {
	t.Helper()
	for _, rep := range retours {
		brut, _ := json.Marshal(rep)
		if strings.Contains(string(brut), secret) {
			t.Fatalf("secret dans un retour front : %s", brut)
		}
	}
	if emi == nil {
		return
	}
	emi.mu.Lock()
	defer emi.mu.Unlock()
	for _, payload := range emi.payloads {
		brut, _ := json.Marshal(payload)
		if strings.Contains(string(brut), secret) {
			t.Fatalf("secret dans une émission front : %s", brut)
		}
	}
}

func TestActivationPreparerEcritFichierEtRendCode(t *testing.T) {
	app, pont, _, emi := nouvelleAppDeTest(t)
	dest := filepath.Join(t.TempDir(), "Activation-Léa.marexgen")
	var propose string
	app.dialogueEnregistrement = func(nom string) (string, error) {
		propose = nom
		return dest, nil
	}

	resultat := make(chan map[string]any, 1)
	go func() {
		resultat <- app.ActivationPreparer("Léa / Martin", "deepseek",
			fausseCleActivation, "tavily", "fausse-cle-recherche-1234", "", "")
	}()

	cmd := pont.attendreCommande(t)
	if propose != "Activation-Léa - Martin.marexgen" {
		t.Fatalf("nom proposé = %q, veux assaini sans séparateur", propose)
	}
	if cmd["name"] != "activation_creer" || cmd["nom"] != "Léa / Martin" ||
		cmd["fournisseur"] != "deepseek" || cmd["cle"] != fausseCleActivation ||
		cmd["moteur_recherche"] != "tavily" ||
		cmd["cle_recherche"] != "fausse-cle-recherche-1234" {
		t.Fatalf("commande activation_creer incomplète : %v", cmd)
	}
	contenu := []byte("contenu-chiffre-factice")
	pont.events <- map[string]any{"name": "ok", "id": cmd["id"],
		"code":    "ABCD-EFGH-IJKL",
		"contenu": base64.StdEncoding.EncodeToString(contenu)}

	select {
	case rep := <-resultat:
		if rep["code"] != "ABCD-EFGH-IJKL" || rep["fichier"] != "Activation-Léa.marexgen" {
			t.Fatalf("retour = %v, veux code + nom de fichier", rep)
		}
		sansSecret(t, emi, fausseCleActivation, rep)
		sansSecret(t, emi, base64.StdEncoding.EncodeToString(contenu), rep)
	case <-time.After(2 * time.Second):
		t.Fatal("ActivationPreparer bloqué malgré la réponse ok")
	}
	ecrit, err := os.ReadFile(dest)
	if err != nil || string(ecrit) != string(contenu) {
		t.Fatalf("fichier écrit = %q, %v ; veux le contenu décodé", ecrit, err)
	}
	if info, _ := os.Stat(dest); runtime.GOOS != "windows" && info.Mode().Perm() != 0o600 {
		t.Fatalf("permissions = %o, veux 600", info.Mode().Perm())
	}
}

func TestActivationPreparerAnnuleNeDemandeRienAuPont(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.dialogueEnregistrement = func(string) (string, error) { return "", nil }

	rep := app.ActivationPreparer("Léa", "deepseek", fausseCleActivation, "", "", "", "")
	if rep["erreur"] != "enregistrement annulé" {
		t.Fatalf("retour = %v, veux enregistrement annulé", rep)
	}
	if pont.compte() != 0 {
		t.Fatalf("commandes = %v, veux aucune après annulation", commandesDepuis(pont, 0))
	}
}

func TestActivationPreparerErreurPontSansFichierNiCle(t *testing.T) {
	app, pont, _, emi := nouvelleAppDeTest(t)
	dest := filepath.Join(t.TempDir(), "Activation-Léa.marexgen")
	app.dialogueEnregistrement = func(string) (string, error) { return dest, nil }

	resultat := make(chan map[string]any, 1)
	go func() {
		resultat <- app.ActivationPreparer("Léa", "deepseek", fausseCleActivation, "", "", "", "")
	}()
	cmd := pont.attendreCommande(t)
	// Même si le pont répétait la clé dans son message, elle est masquée.
	pont.events <- map[string]any{"name": "erreur", "id": cmd["id"],
		"message": "clé refusée : " + fausseCleActivation}

	select {
	case rep := <-resultat:
		if rep["erreur"] == nil {
			t.Fatalf("retour = %v, veux une erreur", rep)
		}
		sansSecret(t, emi, fausseCleActivation, rep)
	case <-time.After(2 * time.Second):
		t.Fatal("ActivationPreparer bloqué malgré la réponse erreur")
	}
	if _, err := os.Stat(dest); !os.IsNotExist(err) {
		t.Fatal("fichier écrit malgré l'erreur du pont")
	}
}

func TestActivationChoisirNomAnnuleErreur(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)

	app.dialogueDocument = func(titre string) (string, error) {
		if titre != "Fichier d'activation" {
			t.Errorf("titre dialogue = %q", titre)
		}
		return filepath.Join("quelque", "part", "Activation-Léa.marexgen"), nil
	}
	if rep := app.ActivationChoisir(); rep["nom"] != "Activation-Léa.marexgen" {
		t.Fatalf("retour = %v, veux le nom seul (jamais le chemin)", rep)
	}

	app.dialogueDocument = func(string) (string, error) { return "", nil }
	if rep := app.ActivationChoisir(); rep["annule"] != true {
		t.Fatalf("retour = %v, veux annule", rep)
	}

	app.dialogueDocument = func(string) (string, error) {
		return "", errors.New("fenêtre pas encore prête")
	}
	if rep := app.ActivationChoisir(); rep["erreur"] == nil {
		t.Fatalf("retour = %v, veux une erreur", rep)
	}
}

func TestPremierLancementActivationStockeDPAPISansExposer(t *testing.T) {
	app, pont, _, emi := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()
	contenu := []byte("activation-chiffree-factice")
	chemin := filepath.Join(t.TempDir(), "Activation-Léa.marexgen")
	if err := os.WriteFile(chemin, contenu, 0o600); err != nil {
		t.Fatal(err)
	}
	app.dialogueDocument = func(string) (string, error) { return chemin, nil }
	if rep := app.ActivationChoisir(); rep["nom"] != "Activation-Léa.marexgen" {
		t.Fatalf("choix = %v", rep)
	}

	resultat := make(chan map[string]any, 1)
	go func() { resultat <- app.PremierLancementActivation("mot-de-passe-choisi", "ABCD-EFGH-IJKL", "") }()

	cmd := pont.attendreCommande(t)
	if cmd["name"] != "premier_lancement" || cmd["password"] != "mot-de-passe-choisi" ||
		cmd["mode"] != "activation" || cmd["code"] != "ABCD-EFGH-IJKL" ||
		cmd["contenu"] != base64.StdEncoding.EncodeToString(contenu) {
		t.Fatalf("commande premier_lancement incomplète : %v", cmd)
	}
	pont.events <- map[string]any{"name": "ok", "id": cmd["id"],
		"fournisseur": "openrouter", "hote": "hote.exemple",
		"cle_appli":        fausseCleActivation,
		"moteur_recherche": "tavily", "cle_recherche": "fausse-cle-recherche-1234"}

	select {
	case rep := <-resultat:
		if rep["nom"] != "ok" || rep["fournisseur"] != "openrouter" {
			t.Fatalf("retour = %v, veux ok/openrouter", rep)
		}
		sansSecret(t, emi, fausseCleActivation, rep)
		sansSecret(t, emi, "fausse-cle-recherche-1234", rep)
	case <-time.After(2 * time.Second):
		t.Fatal("PremierLancementActivation bloqué malgré la réponse ok")
	}
	if cle, hote := app.lireCleEtHote("openrouter"); cle != fausseCleActivation || hote != "hote.exemple" {
		t.Fatal("clé d'appli non rangée en DPAPI (ou hôte perdu)")
	}
	if app.lireCleMoteur("tavily") != "fausse-cle-recherche-1234" {
		t.Fatal("clé de recherche non rangée en DPAPI")
	}
	// Fichier consommé : sans nouveau choix, plus rien ne part.
	avant := pont.compte()
	if rep := app.PremierLancementActivation("mot-de-passe-choisi", "ABCD-EFGH-IJKL", ""); rep["nom"] != "erreur" {
		t.Fatalf("second lancement sans choix = %v, veux erreur", rep)
	}
	if pont.compte() != avant {
		t.Fatal("commande envoyée sans fichier choisi")
	}
}

func TestPremierLancementCleEtErreurPont(t *testing.T) {
	app, pont, _, emi := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()

	resultat := make(chan map[string]any, 1)
	go func() {
		resultat <- app.PremierLancementCle("mot-de-passe-choisi", "deepseek", fausseCleActivation, "")
	}()
	cmd := pont.attendreCommande(t)
	if cmd["name"] != "premier_lancement" || cmd["mode"] != "cle" ||
		cmd["fournisseur"] != "deepseek" || cmd["cle"] != fausseCleActivation ||
		cmd["password"] != "mot-de-passe-choisi" {
		t.Fatalf("commande mode cle incomplète : %v", cmd)
	}
	// Fournisseur à clé de coffre : pas de cle_appli, rien à ranger en DPAPI.
	pont.events <- map[string]any{"name": "ok", "id": cmd["id"], "fournisseur": "deepseek"}
	select {
	case rep := <-resultat:
		if rep["nom"] != "ok" || rep["fournisseur"] != "deepseek" {
			t.Fatalf("retour = %v, veux ok/deepseek", rep)
		}
		sansSecret(t, emi, fausseCleActivation, rep)
	case <-time.After(2 * time.Second):
		t.Fatal("PremierLancementCle bloqué malgré la réponse ok")
	}
	if app.lireCleFournisseur("deepseek") != "" {
		t.Fatal("clé de coffre rangée en DPAPI par erreur")
	}

	// Erreur du pont : message remonté, rien d'enregistré.
	go func() {
		resultat <- app.PremierLancementCle("mot-de-passe-choisi", "openrouter", fausseCleActivation, "")
	}()
	cmds := attendreCommandes(t, pont, 1, 1)
	pont.events <- map[string]any{"name": "erreur", "id": cmds[0]["id"],
		"message": "code faux ou fichier abîmé"}
	select {
	case rep := <-resultat:
		if rep["nom"] != "erreur" || rep["message"] != "code faux ou fichier abîmé" {
			t.Fatalf("retour = %v, veux l'erreur du pont", rep)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("PremierLancementCle bloqué malgré la réponse erreur")
	}
	if app.lireCleFournisseur("openrouter") != "" {
		t.Fatal("clé rangée malgré l'erreur du pont")
	}
}

func TestPremierLancementActivationSansFichierOuTropGros(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)

	if rep := app.PremierLancementActivation("mdp", "ABCD", ""); rep["nom"] != "erreur" {
		t.Fatalf("sans fichier = %v, veux erreur", rep)
	}
	chemin := filepath.Join(t.TempDir(), "gros.marexgen")
	if err := os.WriteFile(chemin, make([]byte, tailleMaxActivation+1), 0o600); err != nil {
		t.Fatal(err)
	}
	app.dialogueDocument = func(string) (string, error) { return chemin, nil }
	app.ActivationChoisir()
	if rep := app.PremierLancementActivation("mdp", "ABCD", ""); rep["nom"] != "erreur" {
		t.Fatalf("fichier trop gros = %v, veux erreur", rep)
	}
	if pont.compte() != 0 {
		t.Fatalf("commandes = %v, veux aucune", commandesDepuis(pont, 0))
	}
}

// Ordre lot 19-1 : les clés d'appli partent AVANT authenticate (coffre
// neuf à clé côté appli), et sont renvoyées après auth_ok (idempotent).
func TestAuthentifierClesAvantAuthenticate(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()
	app.FournisseurCleEnregistrer("openrouter", fausseCleActivation, "hote.exemple")
	app.MoteurEnregistrer("tavily", "fausse-cle-recherche-1234")
	avant := pont.compte() // les transmissions d'enregistrement sont passées

	resultat := make(chan Reponse, 1)
	go func() { resultat <- app.Authentifier("mot-de-passe") }()

	cmds := attendreCommandes(t, pont, avant, 3)
	if noms := nomsCommandes(cmds[:3]); noms[0] != "fournisseurs_cles" ||
		noms[1] != "recherche_cles" || noms[2] != "authenticate" {
		t.Fatalf("ordre = %v, veux fournisseurs_cles, recherche_cles, authenticate", noms)
	}
	pont.events <- map[string]any{"name": "auth_ok", "id": cmds[2]["id"]}
	select {
	case rep := <-resultat:
		if rep.Nom != "auth_ok" {
			t.Fatalf("Reponse = %+v, veux auth_ok", rep)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("Authentifier bloqué malgré auth_ok")
	}
	// Renvoi après auth_ok conservé.
	cmds = attendreCommandes(t, pont, avant, 5)
	if noms := nomsCommandes(cmds[3:5]); noms[0] != "recherche_cles" ||
		noms[1] != "fournisseurs_cles" {
		t.Fatalf("renvoi après auth_ok = %v", noms)
	}
}

// Même ordre à la re-authentification après crash du pont.
func TestReAuthClesAvantAuthenticate(t *testing.T) {
	app, pont, surv, _ := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()
	app.delaiReprise = 2 * time.Millisecond
	app.delaiAppel = 5 * time.Second
	app.FournisseurCleEnregistrer("openrouter", fausseCleActivation, "hote.exemple")

	avant := pont.compte()
	resultat := make(chan Reponse, 1)
	go func() { resultat <- app.Authentifier("mot-de-passe") }()
	cmds := attendreCommandes(t, pont, avant, 2) // fournisseurs_cles, authenticate
	pont.events <- map[string]any{"name": "auth_ok", "id": cmds[1]["id"]}
	if rep := <-resultat; rep.Nom != "auth_ok" {
		t.Fatalf("Reponse = %+v, veux auth_ok", rep)
	}
	avant = pont.compte() // renvoi après auth_ok inclus

	surv.crashes <- 1
	cmds = attendreCommandes(t, pont, avant, 2)
	if noms := nomsCommandes(cmds[:2]); noms[0] != "fournisseurs_cles" ||
		noms[1] != "authenticate" {
		t.Fatalf("ordre reprise = %v, veux fournisseurs_cles, authenticate", noms)
	}
	pont.events <- map[string]any{"name": "auth_ok", "id": cmds[1]["id"]}
	// Renvoi après l'auth_ok de reprise, puis plus rien.
	attendreCommandes(t, pont, avant, 3)
	time.Sleep(20 * app.delaiReprise)
	if n := pont.compte(); n != avant+3 {
		t.Fatalf("commandes reprise = %d, veux %d", n, avant+3)
	}
}

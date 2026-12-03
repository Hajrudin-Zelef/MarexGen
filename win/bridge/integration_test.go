//go:build integration

package bridge

import (
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"
)

// Fil complet app Go ↔ pont Python RÉEL (Task 11) : Go lance
// “venv/bin/python tests/pont_integration.py“ — la boucle authentique du pont
// (protocole JSON Lines, patches, store de sessions disque, crypto Fernet du
// coffre) avec un faux moteur injecté côté Python (open-interpreter/litellm
// absents de cette machine) — et vérifie le contrat de la conception à travers
// les vraies pipes stdin/stdout :
//
//  1. authenticate (coffre de test) → auth_ok (et auth_erreur si faux mot de passe) ;
//  2. send "dis bonjour" → tour_fin avec méta, via les vraies pipes ;
//  3. sessions : round-trip dans le store disque RÉEL (créer → lister → ouvrir) ;
//  4. kill du processus → le superviseur relance → session_chargee arrive avec
//     le MÊME titre (Review Focus 2/5) et le transcript (rejeu) ;
//  5. list_models → ok {modeles} à travers le fil.
//  6. settings_get / settings_set → persistance réelle (chaîne, booléen, clé inconnue).
//
// Déterministe, sans réseau (faux moteur, slots à fenêtre pré-posée, coffre de
// test généré avec agent_chat.gen_key + Fernet — setup_coffre.py est
// interactif, écart documenté dans le rapport de task).
//
// Run : go test -tags integration ./...   (depuis win/)
const titreRelance = "Review Focus 2/5"

func TestIntegrationPontReel(t *testing.T) {
	racine := racineDepot(t)
	python := trouverPython(t, racine)

	tmp := t.TempDir()
	coffre := filepath.Join(tmp, "coffre.enc")
	sessions := filepath.Join(tmp, "sessions")
	memoires := filepath.Join(tmp, "memoires")
	const motDePasse = "ponte-integ-2026"

	genererCoffre(t, python, racine, coffre, motDePasse)

	wrapper := filepath.Join(racine, "tests", "pont_integration.py")
	p := nouveauPont([]string{python, wrapper}, tmp, os.Stderr)
	// UTF-8 forcé sur le stdout Python (peut tomber sur une codepage locale
	// quand il est une pipe, surtout sous Windows) + chemins du harnais.
	p.DefinirEnv(
		"PYTHONIOENCODING=utf-8",
		"PONT_COFFRE="+coffre,
		"PONT_SESSIONS="+sessions,
		"PONT_MEMOIRES="+memoires)

	sup := nouveauSuperviseur(p)
	sup.delai = func(int) time.Duration { return 100 * time.Millisecond }
	t.Cleanup(sup.Arreter) // arrêt volontaire : tue le pont courant, sans crash compté

	sup.Demarrer()
	integAttendreDemarrage(t, p) // stdin du pont existant (sinon Envoyer perd la commande)
	evs := integCollecteur(p)

	// ── (1) auth : faux mot de passe → auth_erreur (Fernet réel, InvalidToken
	// levé dans le vrai processus), bon mot de passe → auth_ok ──
	cmdFaux := map[string]any{"name": "authenticate", "password": "mauvais"}
	p.Envoyer(cmdFaux)
	if rep := integReponse(t, evs, integIdDe(cmdFaux), "auth_erreur", "auth_erreur"); rep["name"] != "auth_erreur" {
		t.Fatalf("auth (faux mot de passe) = %v, veux auth_erreur", rep)
	}

	cmdAuth := map[string]any{"name": "authenticate", "password": motDePasse}
	p.Envoyer(cmdAuth)
	if rep := integReponse(t, evs, integIdDe(cmdAuth), "auth_ok", "auth_ok"); rep["name"] != "auth_ok" {
		t.Fatalf("auth = %v, veux auth_ok", rep)
	}

	// ── (2) tour réel : send → ok, puis tour_fin avec méta (via les pipes) ──
	cmdSend := map[string]any{"name": "send", "texte": "dis bonjour"}
	p.Envoyer(cmdSend)
	if rep := integReponse(t, evs, integIdDe(cmdSend), "ok", "réponse send"); rep["name"] != "ok" {
		t.Fatalf("send = %v, veux ok", rep)
	}
	fin := integAttendre(t, evs, 15*time.Second, "tour_fin", func(ev map[string]any) bool {
		return ev["name"] == "tour_fin"
	})
	meta, ok := fin["meta"].(map[string]any)
	if !ok || meta["repondu"] != true {
		t.Fatalf("tour_fin = %v, veux une méta avec repondu=true", fin)
	}

	// ── (3) sessions : round-trip dans le store disque RÉEL ──
	// Le checkpoint (§7.7) est écrit APRÈS l'émission de tour_fin : poller
	// list_sessions jusqu'à ce que la session apparaisse (l'app réelle fait
	// de même — la liste est rafraîchie à la réception des événements).
	var sid, titre string
	echeance := time.Now().Add(5 * time.Second)
	for {
		cmdList := map[string]any{"name": "list_sessions"}
		p.Envoyer(cmdList)
		repList := integReponse(t, evs, integIdDe(cmdList), "ok", "réponse list_sessions")
		brutes, _ := repList["sessions"].([]any)
		if len(brutes) >= 1 {
			entree, _ := brutes[0].(map[string]any)
			sid, _ = entree["id"].(string)
			titre, _ = entree["titre"].(string)
			break
		}
		if time.Now().After(echeance) {
			t.Fatalf("list_sessions toujours vide après tour : %v", repList)
		}
		time.Sleep(10 * time.Millisecond)
	}
	if sid == "" {
		t.Fatalf("entrée de session sans id")
	}
	if titre != "dis bonjour" {
		t.Fatalf("titre = %v, veux 'dis bonjour' (titrage automatique)", titre)
	}

	cmdOpen := map[string]any{"name": "open_session", "session": sid}
	p.Envoyer(cmdOpen)
	// session_chargee est émise par activer_session, AVANT la réponse ok de
	// open_session : l'attendre d'abord (sinon elle est consommée comme
	// non-concordante pendant l'attente de la réponse).
	chargee := integAttendre(t, evs, 5*time.Second, "session_chargee (open)",
		func(ev map[string]any) bool {
			return ev["name"] == "session_chargee" && ev["titre"] == "dis bonjour"
		})
	if rep := integReponse(t, evs, integIdDe(cmdOpen), "ok", "réponse open_session"); rep["name"] != "ok" {
		t.Fatalf("open_session = %v, veux ok", rep)
	}
	verifierTranscript(t, chargee)

	// Titre discriminant pour la relance : le renommage est persisté sur disque.
	cmdRenom := map[string]any{"name": "rename_session", "session": sid, "titre": titreRelance}
	p.Envoyer(cmdRenom)
	if rep := integReponse(t, evs, integIdDe(cmdRenom), "ok", "réponse rename_session"); rep["name"] != "ok" {
		t.Fatalf("rename_session = %v, veux ok", rep)
	}

	// ── (4) kill du processus → relance par le superviseur → session_chargee
	// avec le MÊME titre et le transcript (rejeu de la conversation) ──
	p.mu.Lock()
	processus := p.cmd
	p.mu.Unlock()
	if processus == nil || processus.Process == nil {
		t.Fatal("processus du pont introuvable")
	}
	if err := processus.Process.Kill(); err != nil {
		t.Fatalf("kill du pont : %v", err)
	}

	chargee2 := integAttendre(t, evs, 15*time.Second, "session_chargee après relance",
		func(ev map[string]any) bool {
			return ev["name"] == "session_chargee" && ev["titre"] == titreRelance
		})
	verifierTranscript(t, chargee2)

	// L'authentification repart de zéro dans le nouveau processus (état Python).
	cmdAuth2 := map[string]any{"name": "authenticate", "password": motDePasse}
	p.Envoyer(cmdAuth2)
	if rep := integReponse(t, evs, integIdDe(cmdAuth2), "auth_ok", "auth_ok après relance"); rep["name"] != "auth_ok" {
		t.Fatalf("auth après relance = %v, veux auth_ok", rep)
	}

	// ── (5) list_models à travers le fil ──
	cmdModeles := map[string]any{"name": "list_models"}
	p.Envoyer(cmdModeles)
	repModeles := integReponse(t, evs, integIdDe(cmdModeles), "ok", "réponse list_models")
	modeles, _ := repModeles["modeles"].([]any)
	if len(modeles) == 0 {
		t.Fatalf("list_models = %v, veux une liste non vide", repModeles)
	}
	premier, _ := modeles[0].(map[string]any)
	if premier["label"] != "integ-mini" || premier["prioritaire"] != true {
		t.Fatalf("modeles[0] = %v, veux integ-mini prioritaire (index 0)", premier)
	}

	// ── (6) paramètres à travers le fil : chaîne, booléen, persistance ──
	cmdGet := map[string]any{"name": "settings_get"}
	p.Envoyer(cmdGet)
	repGet := integReponse(t, evs, integIdDe(cmdGet), "ok", "réponse settings_get")
	params, _ := repGet["parametres"].(map[string]any)
	if params == nil || params["theme"] != "clair" || params["web_defaut"] != true {
		t.Fatalf("settings_get = %v, veux défauts (clair/web=true)", repGet)
	}

	cmdSet := map[string]any{"name": "settings_set", "cle": "theme", "valeur": "sombre"}
	p.Envoyer(cmdSet)
	repSet := integReponse(t, evs, integIdDe(cmdSet), "ok", "réponse settings_set")
	params, _ = repSet["parametres"].(map[string]any)
	if params == nil || params["theme"] != "sombre" {
		t.Fatalf("settings_set theme = %v, veux sombre", repSet)
	}
	cmdSetBool := map[string]any{"name": "settings_set", "cle": "web_defaut", "valeur": false}
	p.Envoyer(cmdSetBool)
	repBool := integReponse(t, evs, integIdDe(cmdSetBool), "ok", "réponse settings_set bool")
	params, _ = repBool["parametres"].(map[string]any)
	if params == nil || params["web_defaut"] != false {
		t.Fatalf("settings_set web_defaut = %v, veux false (booléen JSON)", repBool)
	}

	// clé inconnue → erreur corrélée (jamais une écriture silencieuse)
	cmdBad := map[string]any{"name": "settings_set", "cle": "pirate", "valeur": 1}
	p.Envoyer(cmdBad)
	if rep := integReponse(t, evs, integIdDe(cmdBad), "erreur", "réponse settings_set invalide"); rep["name"] != "erreur" {
		t.Fatalf("settings_set clé inconnue = %v, veux erreur", rep)
	}
}

// ── infrastructure du fil (test) ─────────────────────────────────────────────

// racineDepot : racine du dépôt (deux niveaux au-dessus de win/bridge),
// vérifiée par la présence d'agent_chat.py.
func racineDepot(t *testing.T) string {
	t.Helper()
	dir, err := os.Getwd()
	if err != nil {
		t.Fatal(err)
	}
	racine := filepath.Clean(filepath.Join(dir, "..", ".."))
	if _, err := os.Stat(filepath.Join(racine, "agent_chat.py")); err != nil {
		t.Fatalf("racine du dépôt introuvable depuis %s : %v", dir, err)
	}
	return racine
}

// trouverPython : venv du dépôt d'abord, python du système en repli — mais
// seul un candidat qui S'EXÉCUTE vraiment (pas le shim du Windows Store).
func trouverPython(t *testing.T, racine string) string {
	t.Helper()
	if python := choisirPython(exec.LookPath, pythonValide, candidatsPython(racine)); python != "" {
		return python
	}
	t.Fatal("python introuvable (venv du dépôt ni python3 ni python exécutables)")
	return ""
}

func fichierExiste(chemin string) bool {
	_, err := os.Stat(chemin)
	return err == nil
}

// genererCoffre : coffre de test chiffré avec le MÊME schéma que le vrai
// (agent_chat.gen_key(password) + Fernet). Écart au brief : généré directement
// ici au lieu de setup_coffre.py, qui est interactif (mot de passe au getpass).
func genererCoffre(t *testing.T, python, racine, chemin, motDePasse string) {
	t.Helper()
	script := `import json, sys
from cryptography.fernet import Fernet
import agent_chat
secrets = json.dumps({"deepseek_api_key": "sk-integration"}).encode("utf-8")
open(sys.argv[1], "wb").write(Fernet(agent_chat.gen_key(sys.argv[2])).encrypt(secrets))
`
	cmd := exec.Command(python, "-c", script, chemin, motDePasse)
	cmd.Dir = racine
	if sortie, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("génération du coffre de test : %v\n%s", err, sortie)
	}
	if !fichierExiste(chemin) {
		t.Fatal("le coffre de test n'a pas été écrit")
	}
}

// integCollecteur : lit Evenements() en continu (le lecteur du pont bloque
// sinon — backpressure) et republie sur un canal bufferisé pour les attentes.
func integCollecteur(p *Pont) <-chan map[string]any {
	evs := make(chan map[string]any, 1024)
	go func() {
		for ev := range p.Evenements() {
			evs <- ev
		}
	}()
	return evs
}

// integAttendreDemarrage : attend que le superviseur ait lancé le pont
// (stdin existant) — Envoyer sans processus en cours perd silencieusement la
// commande ; l'app réelle démarre le pont à l'ouverture, bien avant la première
// commande de l'UI, le test doit respecter le même séquencement.
func integAttendreDemarrage(t *testing.T, p *Pont) {
	t.Helper()
	echeance := time.Now().Add(5 * time.Second)
	for {
		p.mu.Lock()
		pret := p.stdin != nil
		p.mu.Unlock()
		if pret {
			return
		}
		if time.Now().After(echeance) {
			t.Fatal("pont jamais démarré par le superviseur")
		}
		time.Sleep(5 * time.Millisecond)
	}
}

// integAttendre : premier événement vérifiant predicat (les non-concordants
// sont consommés), sinon échec au délai.
func integAttendre(t *testing.T, evs <-chan map[string]any, delai time.Duration,
	message string, predicat func(map[string]any) bool) map[string]any {
	t.Helper()
	echeance := time.After(delai)
	for {
		select {
		case ev := <-evs:
			if predicat(ev) {
				return ev
			}
		case <-echeance:
			t.Fatalf("timeout : %s", message)
		}
	}
}

// integReponse : événement portant l'id de corrélation et le nom attendu.
func integReponse(t *testing.T, evs <-chan map[string]any, cid int,
	nom, message string) map[string]any {
	t.Helper()
	return integAttendre(t, evs, 10*time.Second, message, func(ev map[string]any) bool {
		id, ok := entierDe(ev)
		return ok && id == cid && ev["name"] == nom
	})
}

// idDe : l'id posé par Envoyer sur la commande (le map est muté en place).
func integIdDe(cmd map[string]any) int {
	id, _ := cmd["id"].(int)
	return id
}

// entierDe : l'id d'un message JSON (float64 décodé, int en Go).
func entierDe(ev map[string]any) (int, bool) {
	switch v := ev["id"].(type) {
	case float64:
		return int(v), true
	case int:
		return v, true
	default:
		return 0, false
	}
}

// verifierTranscript : session_chargee porte le transcript rejouable —
// l'échange user/assistant du tour, avec les contenus (rejeu, spec §7.2).
func verifierTranscript(t *testing.T, ev map[string]any) {
	t.Helper()
	messages, ok := ev["messages"].([]any)
	if !ok || len(messages) != 2 {
		t.Fatalf("session_chargee %v : veux 2 entrées de transcript, got %v", ev["titre"], messages)
	}
	veu := []struct{ role, content string }{
		{"user", "dis bonjour"},
		{"assistant", "réponse à dis bonjour"},
	}
	for i, v := range veu {
		m, _ := messages[i].(map[string]any)
		if m["role"] != v.role || m["content"] != v.content {
			t.Fatalf("transcript[%d] = %v, veux {%s %s}", i, m, v.role, v.content)
		}
	}
}

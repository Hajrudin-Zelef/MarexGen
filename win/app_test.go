package main

import (
	"errors"
	"os"
	"reflect"
	"strings"
	"sync"
	"testing"
	"time"
)

// ── doublures ────────────────────────────────────────────────────────────────

// pontFactice : ConnexionPont de test — enregistre les commandes envoyées et
// fournit un canal d'événements injectable (jamais fermé : comme bridge.Pont).
type pontFactice struct {
	mu       sync.Mutex
	envoyees []map[string]any
	events   chan map[string]any
	// surEnvoyer : crochet appelé SYNCHRONIQUEMENT dans Envoyer (après
	// enregistrement) — simule un pont qui répond immédiatement.
	surEnvoyer func(cmd map[string]any)
	tues       int // appels à Tuer (détection pont gelé)
}

func nouveauPontFactice() *pontFactice {
	return &pontFactice{events: make(chan map[string]any, 16)}
}

func (p *pontFactice) Envoyer(cmd map[string]any) {
	p.mu.Lock()
	p.envoyees = append(p.envoyees, cmd)
	p.mu.Unlock()
	if p.surEnvoyer != nil {
		p.surEnvoyer(cmd)
	}
}

func (p *pontFactice) Evenements() <-chan map[string]any { return p.events }

func (p *pontFactice) Tuer() {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.tues++
}

func (p *pontFactice) nbTues() int {
	p.mu.Lock()
	defer p.mu.Unlock()
	return p.tues
}

func (p *pontFactice) dernier() map[string]any {
	p.mu.Lock()
	defer p.mu.Unlock()
	if len(p.envoyees) == 0 {
		return nil
	}
	return p.envoyees[len(p.envoyees)-1]
}

// compte : nombre de commandes envoyées (sentinelle « rien de neuf »).
func (p *pontFactice) compte() int {
	p.mu.Lock()
	defer p.mu.Unlock()
	return len(p.envoyees)
}

// attendreCommande : bloque jusqu'à ce qu'une commande soit partie (les
// méthodes de l'App envoient depuis la goroutine de l'appelant).
func (p *pontFactice) attendreCommande(t *testing.T) map[string]any {
	t.Helper()
	deadline := time.After(time.Second)
	for {
		if cmd := p.dernier(); cmd != nil {
			return cmd
		}
		select {
		case <-deadline:
			t.Fatal("aucune commande envoyée en 1 s")
		default:
			time.Sleep(time.Millisecond)
		}
	}
}

// repondre : le pont « répond » à la dernière commande envoyée.
func (p *pontFactice) repondre(nom string, champs map[string]any) {
	cmd := p.dernier()
	rep := map[string]any{"name": nom, "id": cmd["id"]}
	for k, v := range champs {
		rep[k] = v
	}
	p.events <- rep
}

// surveillantFactice : SurveillantPont de test.
type surveillantFactice struct {
	crashes  chan int
	etat     string
	relances int
}

func (s *surveillantFactice) Crashes() <-chan int { return s.crashes }
func (s *surveillantFactice) Etat() string        { return s.etat }

// Relancer mime bridge.Superviseur.Relancer : sans effet hors état épuisé.
func (s *surveillantFactice) Relancer() bool {
	if s.etat != "epuise" {
		return false
	}
	s.etat = "actif"
	s.relances++
	return true
}

// emetteurFactice : EmetteurEvenements de test — enregistre les émissions et
// ferme pret à la première (pour attendre la fin d'un relais direct).
type emetteurFactice struct {
	mu       sync.Mutex
	noms     []string
	payloads [][]any
	pret     chan struct{}
	presOnce sync.Once
}

func (e *emetteurFactice) Emit(nom string, donnees ...any) {
	e.mu.Lock()
	e.noms = append(e.noms, nom)
	e.payloads = append(e.payloads, donnees)
	e.mu.Unlock()
	e.presOnce.Do(func() { close(e.pret) })
}

func (e *emetteurFactice) aEmis(nom string) bool {
	e.mu.Lock()
	defer e.mu.Unlock()
	for _, n := range e.noms {
		if n == nom {
			return true
		}
	}
	return false
}

// nouvelleAppDeTest : app prête, relais démarré, délai d'appel court pour les
// tests qui répondent réellement (250 ms : marge de la boucle d'attente).
func nouvelleAppDeTest(t *testing.T) (*App, *pontFactice, *surveillantFactice, *emetteurFactice) {
	t.Helper()
	pont := nouveauPontFactice()
	surv := &surveillantFactice{crashes: make(chan int, 8), etat: "actif"}
	emi := &emetteurFactice{pret: make(chan struct{})}
	app := NouvelleApp(pont, surv, emi)
	app.delaiAppel = 250 * time.Millisecond
	app.Demarrer()
	t.Cleanup(app.Fermer)
	return app, pont, surv, emi
}

// ── Authentifier ─────────────────────────────────────────────────────────────

// Le pont répond auth_ok/auth_erreur ; Authentifier filtre par id de
// corrélation : un auth_ok portant un AUTRE id (ou sans id) ne compte pas.
// Relais direct : le frontend reçoit quand même pont:auth_ok.
func TestAuthentifierCorreleParId(t *testing.T) {
	app, pont, _, emi := nouvelleAppDeTest(t)

	resultat := make(chan Reponse, 1)
	go func() { resultat <- app.Authentifier("secret") }()

	cmd := pont.attendreCommande(t)
	if cmd["name"] != "authenticate" || cmd["password"] != "secret" {
		t.Fatalf("cmd = %v, veux authenticate/password", cmd)
	}
	idAttendu, ok := cmd["id"].(int)
	if !ok {
		t.Fatalf("cmd id = %v (%T), veux un int de corrélation", cmd["id"], cmd["id"])
	}

	// Réponses leurres : autre id (réponse d'une autre commande), puis sans id.
	pont.events <- map[string]any{"name": "auth_ok", "id": float64(idAttendu + 1)}
	pont.events <- map[string]any{"name": "auth_ok"}
	pont.repondre("auth_ok", nil)

	select {
	case r := <-resultat:
		if r.Nom != "auth_ok" {
			t.Fatalf("Nom = %q, veux auth_ok (id non filtré ?)", r.Nom)
		}
	case <-time.After(time.Second):
		t.Fatal("Authentifier bloqué : le filtre par id de corrélation ne passe pas")
	}
	if !emi.aEmis("pont:auth_ok") {
		t.Fatalf("émissions = %v, veux pont:auth_ok (relais direct)", emi.noms)
	}
	// Exactement UNE commande authenticate partie (le pont ne doit pas
	// re-déchiffrer le coffre ni répondre en double).
	if n := pont.compte(); n != 1 {
		t.Fatalf("commandes envoyées = %d, veux exactement 1", n)
	}
}

// appeler doit enregistrer le destinataire corrélé AVANT l'envoi et n'envoyer
// la commande qu'UNE fois : un pont qui répond immédiatement (dans Envoyer)
// ne doit jamais perdre la corrélation, et le pont ne doit pas exécuter la
// commande en double (authenticate = re-déchiffrement du coffre + réponse
// pont:auth_ok dupliquée au frontend).
func TestAppelerUneSeuleCommandeEtCorrelationImmediate(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)

	var envoyes int
	destManquant := false
	pont.surEnvoyer = func(cmd map[string]any) {
		envoyes++
		id := cmd["id"].(int)
		app.mu.Lock()
		_, ok := app.enAttente[id]
		app.mu.Unlock()
		if !ok {
			destManquant = true
		}
		// Le pont « exécute » la commande et répond immédiatement, dans Envoyer.
		app.distribuer(map[string]any{"name": "auth_ok", "id": id})
	}

	rep := app.Authentifier("secret")
	if rep.Nom != "auth_ok" {
		t.Fatalf("Reponse = %+v, veux auth_ok (corrélation perdue : réponse avant enregistrement)", rep)
	}
	if envoyes != 1 {
		t.Fatalf("commandes envoyées = %d, veux exactement 1 (double envoi IPC)", envoyes)
	}
	if destManquant {
		t.Fatal("destinataire non enregistré au moment de l'envoi (réponse peut être perdue)")
	}
}

func TestAuthentifierRenvoieAuthErreur(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)

	resultat := make(chan Reponse, 1)
	go func() { resultat <- app.Authentifier("faux") }()

	pont.attendreCommande(t)
	pont.repondre("auth_erreur", map[string]any{"message": "Mot de passe incorrect"})

	select {
	case r := <-resultat:
		if r.Nom != "auth_erreur" || r.Message != "Mot de passe incorrect" {
			t.Fatalf("Reponse = %+v, veux auth_erreur/Mot de passe incorrect", r)
		}
	case <-time.After(time.Second):
		t.Fatal("Authentifier bloqué sans réponse auth_erreur")
	}
}

// Timeout 10 s en production (50 ms en test) si le pont ne répond pas — mort
// ou commande perdue : l'UI doit avoir un retour, pas un spinner infini.
func TestAuthentifierTimeout(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.delaiAppel = 50 * time.Millisecond
	app.essaisAuth = 1 // une seule tentative : le test mesure UN délai

	depuis := time.Now()
	r := app.Authentifier("secret")
	if r.Nom != "erreur" || r.Message == "" {
		t.Fatalf("Reponse = %+v, veux erreur avec message", r)
	}
	if d := time.Since(depuis); d > time.Second {
		t.Fatalf("Authentifier a mis %v, veux ~delaiAppel", d)
	}
}

// Le pont est lent à démarrer (imports lourds, antivirus — constaté réel sur
// Windows) : Authentifier doit RETENTER pendant la fenêtre au lieu d'échouer
// au premier délai, et finir auth_ok dès que le pont répond.
func TestAuthentifierRetentePendantLeDemarrage(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.delaiAppel = 40 * time.Millisecond
	app.essaisAuth = 3
	app.delaiEntreEssais = 5 * time.Millisecond

	resultat := make(chan Reponse, 1)
	go func() { resultat <- app.Authentifier("secret") }()

	// le pont répond au 2ᵉ authenticate (simule un démarrage lent)
	for n := 1; n <= 2; n++ {
		cmd := pont.attendreCommande(t)
		if n == 2 {
			pont.events <- map[string]any{"name": "auth_ok", "id": cmd["id"]}
		}
	}

	select {
	case r := <-resultat:
		if r.Nom != "auth_ok" {
			t.Fatalf("Reponse = %+v, veux auth_ok après tentative", r)
		}
	case <-time.After(time.Second):
		t.Fatal("Authentifier bloqué malgré la reprise du pont")
	}
}

// Déconnexion : le mot de passe retenu (§7.6) est oublié — un crash après
// déconnexion ne re-authentifie PAS automatiquement (le propriétaire devra
// se reconnecter), et l'action est locale (aucune commande envoyée au pont).
func TestDeconnecterOublieLeMotDePasse(t *testing.T) {
	app, pont, surv, _ := nouvelleAppDeTest(t)
	app.delaiReprise = 2 * time.Millisecond
	app.delaiAppel = 5 * time.Second

	authentifierDirectement(t, app, pont, "secret")
	nAuth := pont.compte()
	app.Deconnecter()

	if n := pont.compte(); n != nAuth {
		t.Fatalf("Deconnecter a envoyé une commande au pont (%d → %d), veux aucune", nAuth, n)
	}

	surv.crashes <- 1 // crash simulé → relance : sans mot de passe, rien ne part

	deadline := time.After(300 * time.Millisecond)
	for {
		if n := pont.compte(); n > nAuth {
			t.Fatalf("re-authentification après déconnexion (%d commandes), veux rien", n)
		}
		select {
		case <-deadline:
			return // rien envoyé : conforme
		default:
			time.Sleep(time.Millisecond)
		}
	}
}

// ── re-authentification automatique après crash (§7.6) ──────────────────────

// authentifierDirectement : passe auth_ok sans passer par la goroutine de
// résultat (l'App retiendra le mot de passe pour la reprise).
func authentifierDirectement(t *testing.T, app *App, pont *pontFactice, mdp string) {
	t.Helper()
	resultat := make(chan Reponse, 1)
	go func() { resultat <- app.Authentifier(mdp) }()
	cmd := pont.attendreCommande(t)
	pont.events <- map[string]any{"name": "auth_ok", "id": cmd["id"]}
	select {
	case r := <-resultat:
		if r.Nom != "auth_ok" {
			t.Fatalf("Reponse = %+v, veux auth_ok", r)
		}
	case <-time.After(time.Second):
		t.Fatal("Authentifier bloqué")
	}
}

// Crash + relance : le pont relancé repart non authentifié — l'App doit
// ré-émettre authenticate avec le mot de passe retenu, via le canal IPC (le
// mot de passe ne part jamais en argv ni en log). L'auth_ok de la reprise est
// relayé au frontend (relais direct) : l'utilisateur n'a rien à faire.
func TestReAuthAutomatiqueApresCrash(t *testing.T) {
	app, pont, surv, emi := nouvelleAppDeTest(t)
	app.delaiReprise = 2 * time.Millisecond
	app.delaiAppel = 5 * time.Second // la réponse de reprise ne doit pas expirer

	authentifierDirectement(t, app, pont, "secret")
	nAuth := pont.compte()

	surv.crashes <- 1 // crash simulé → le superviseur relance le pont

	// la re-authentification part automatiquement, avec le bon mot de passe
	var reAuth map[string]any
	echeance := time.After(time.Second)
	for {
		pont.mu.Lock()
		n := len(pont.envoyees)
		if n > nAuth {
			reAuth = pont.envoyees[n-1]
		}
		pont.mu.Unlock()
		if reAuth != nil {
			break
		}
		select {
		case <-echeance:
			t.Fatal("aucune re-authentification automatique après crash")
		default:
			time.Sleep(time.Millisecond)
		}
	}
	if reAuth["name"] != "authenticate" || reAuth["password"] != "secret" {
		t.Fatalf("cmd de reprise = %v, veux authenticate/password", reAuth)
	}

	// le pont relancé répond auth_ok → relais direct au frontend
	nEmissions := func(nom string) int {
		emi.mu.Lock()
		defer emi.mu.Unlock()
		c := 0
		for _, n := range emi.noms {
			if n == nom {
				c++
			}
		}
		return c
	}
	pont.repondre("auth_ok", nil)
	echeance2 := time.After(time.Second)
	for nEmissions("pont:auth_ok") < 2 {
		select {
		case <-echeance2:
			t.Fatalf("émissions pont:auth_ok = %d, veux 2 (initiale + reprise)", nEmissions("pont:auth_ok"))
		default:
			time.Sleep(time.Millisecond)
		}
	}

	// la boucle de reprise est terminée (réponse reçue) : aucune commande
	// authenticate supplémentaire ne doit partir
	time.Sleep(10 * app.delaiReprise)
	if n := pont.compte(); n != nAuth+1 {
		t.Fatalf("commandes envoyées = %d, veux exactement %d (re-auth en double ?)", n, nAuth+1)
	}
}

// Crash sans authentification préalable (l'utilisateur est sur Login) : rien à
// ré-injecter — aucune commande authenticate automatique (choix documenté).
func TestReAuthApresCrashSansMotDePasseRien(t *testing.T) {
	app, pont, surv, _ := nouvelleAppDeTest(t)
	app.delaiReprise = time.Millisecond

	surv.crashes <- 1
	time.Sleep(20 * app.delaiReprise)
	if n := pont.compte(); n != 0 {
		t.Fatalf("commandes envoyées = %d, veux 0 (re-auth sans mot de passe retenu ?)", n)
	}
}

// Crashes rapprochés : une seule boucle de re-authentification en vol — le
// pont relancé ne reçoit pas une rafale d'authenticate.
func TestReAuthUneSeuleBouclePourCrashesRapproches(t *testing.T) {
	app, pont, surv, _ := nouvelleAppDeTest(t)
	app.delaiReprise = 2 * time.Millisecond
	app.delaiAppel = 5 * time.Second

	authentifierDirectement(t, app, pont, "secret")
	nAuth := pont.compte()

	surv.crashes <- 1
	surv.crashes <- 2
	surv.crashes <- 3

	// attendre la première re-auth puis laisser la boucle se terminer (réponse)
	echeance := time.After(time.Second)
	for pont.compte() <= nAuth {
		select {
		case <-echeance:
			t.Fatal("aucune re-authentification après les crashes")
		default:
			time.Sleep(time.Millisecond)
		}
	}
	pont.repondre("auth_ok", nil)
	// Quiescence plutôt que sleep fixe : le verdict attend que plus aucune
	// commande ne parte pendant 10 intervalles d'affilée — robuste sous charge
	// (un sleep fixe flanche quand l'ordonnanceur retarde la boucle), et un
	// vrai redémarrage intempestif finit par faire échouer l'assertion finale.
	stable, reference := 0, -1
	for i := 0; i < 200 && stable < 10; i++ {
		time.Sleep(app.delaiReprise)
		if n := pont.compte(); n == reference {
			stable++
		} else {
			reference, stable = n, 0
		}
	}
	if got := pont.compte(); got != nAuth+1 {
		t.Fatalf("commandes envoyées = %d, veux %d (boucles de reprise concurrentes ?)", got, nAuth+1)
	}
}

// ── méthodes à envoi sec ─────────────────────────────────────────────────────

func TestMethodesEnvoiSec(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)

	app.EnvoyerMessage("bonjour SAM")
	cmd := pont.attendreCommande(t)
	if cmd["name"] != "send" || cmd["texte"] != "bonjour SAM" {
		t.Fatalf("EnvoyerMessage : cmd = %v, veux send/texte", cmd)
	}
	id1 := cmd["id"]

	cas := []struct {
		nom   string
		appel func()
		veut  map[string]any
	}{
		{"Arreter", app.Arreter, map[string]any{"name": "stop"}},
		{"Continuer", func() { app.Continuer(false) }, map[string]any{"name": "continue", "valeur": false}},
		{"NouvelleSession", app.NouvelleSession, map[string]any{"name": "new_session"}},
		{"OuvrirSession", func() { app.OuvrirSession("abc") }, map[string]any{"name": "open_session", "session": "abc"}},
		{"RenommerSession", func() { app.RenommerSession("abc", "titre neuf") },
			map[string]any{"name": "rename_session", "session": "abc", "titre": "titre neuf"}},
		{"SupprimerSession", func() { app.SupprimerSession("abc") },
			map[string]any{"name": "delete_session", "session": "abc"}},
		{"Memoriser", func() { app.Memoriser("aime le café") },
			map[string]any{"name": "memory_add", "texte": "aime le café"}},
		{"ListerMemoire", app.ListerMemoire, map[string]any{"name": "memory_list"}},
		{"ContexteInfo", app.ContexteInfo, map[string]any{"name": "context_info"}},
		{"Compacter", app.Compacter, map[string]any{"name": "compact"}},
		{"ListerModeles", app.ListerModeles, map[string]any{"name": "list_models"}},
		{"ListerCompetences", app.ListerCompetences, map[string]any{"name": "skills_list"}},
		{"ListerDepenses", app.ListerDepenses, map[string]any{"name": "depenses"}},
		{"ListerNavigateurs", app.ListerNavigateurs, map[string]any{"name": "navigateurs"}},
		{"BrowseStatut", app.BrowseStatut, map[string]any{"name": "browse_statut"}},
		{"CompterMemos", func() { app.CompterMemos("abc") },
			map[string]any{"name": "memory_count", "session": "abc"}}, {"CoffreStatut", app.CoffreStatut, map[string]any{"name": "coffre_statut"}},
		{"Autoriser", func() { app.Autoriser(true, false, true, false) },
			map[string]any{"name": "autorisation_reponse", "autoriser": true,
				"session": false, "elever": true}},
		{"ChoisirModele", func() { app.ChoisirModele(2) }, map[string]any{"name": "set_model", "index": 2}},
		// Lot 9 : tâches + résumé du matin.
		{"ListerTaches", app.ListerTaches, map[string]any{"name": "taches_lister"}},
		{"AjouterTache", func() { app.AjouterTache("Relancer Awa") },
			map[string]any{"name": "tache_ajouter", "texte": "Relancer Awa"}},
		{"BasculerTache", func() { app.BasculerTache("t1") }, map[string]any{"name": "tache_basculer", "tache": "t1"}},
		{"SupprimerTache", func() { app.SupprimerTache("t1") }, map[string]any{"name": "tache_supprimer", "tache": "t1"}},
		{"LancerResumeMatin", app.LancerResumeMatin, map[string]any{"name": "resume_matin_lancer"}},
		{"LireResume", func() { app.LireResume("r1") },
			map[string]any{"name": "resume_lire", "session": "r1"}},
		// Lot 11 : corpus.
		{"CorpusStatut", app.CorpusStatut, map[string]any{"name": "corpus_statut"}},
		{"CorpusReindexer", app.CorpusReindexer, map[string]any{"name": "corpus_reindexer"}},
		{"CorpusChercher", func() { app.CorpusChercher("toner", "technique") },
			map[string]any{"name": "corpus_chercher", "question": "toner", "dossier": "technique"}},
	}
	for _, c := range cas {
		c.appel()
		cmd := pont.dernier()
		for k, v := range c.veut {
			if !reflect.DeepEqual(cmd[k], v) {
				t.Errorf("%s : cmd = %v, veux %v", c.nom, cmd, c.veut)
			}
		}
		if _, porte := cmd["id"]; !porte {
			t.Errorf("%s : pas d'id de corrélation", c.nom)
		}
	}

	// Ids de corrélation distincts d'une commande à l'autre.
	if id2 := pont.dernier()["id"]; id1 == id2 {
		t.Fatalf("ids de corrélation identiques (%v) sur deux commandes", id1)
	}
}

func TestOublierEnvoieNumero(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.Oublier("3")
	if cmd := pont.attendreCommande(t); cmd["name"] != "memory_delete" || cmd["numero"] != 3 {
		t.Fatalf("Oublier : cmd = %v, veux memory_delete/numero=3", cmd)
	}
	nAvant := pont.compte()
	app.Oublier("abc")
	if nAvant != pont.compte() {
		t.Fatal("Oublier(\"abc\") : la commande a été envoyée quand même")
	}
}

// Fermer ne doit jamais hang, même appelé avant tout Demarrer (OnShutdown sans
// OnStartup, double fermeture…).
func TestFermerSansDemarrerNeBloquePas(t *testing.T) {
	pont := nouveauPontFactice()
	surv := &surveillantFactice{crashes: make(chan int, 1)}
	emi := &emetteurFactice{pret: make(chan struct{})}
	app := NouvelleApp(pont, surv, emi)

	termine := make(chan struct{})
	go func() { app.Fermer(); close(termine) }()
	select {
	case <-termine:
	case <-time.After(time.Second):
		t.Fatal("Fermer bloqué alors que le relais n'a jamais été démarré")
	}
}

// ── ListerSessions (réponse corrélée, parsing) ───────────────────────────────

func TestListerSessionsParseLaReponse(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)

	resultat := make(chan []SessionInfo, 1)
	go func() { resultat <- app.ListerSessions() }()

	cmd := pont.attendreCommande(t)
	if cmd["name"] != "list_sessions" {
		t.Fatalf("cmd = %v, veux list_sessions", cmd)
	}
	pont.repondre("ok", map[string]any{"sessions": []any{
		map[string]any{"id": "a1", "titre": "TestSessions", "modifié": "2026-12-01T10:00:00"},
		map[string]any{"id": "b2", "titre": "", "modifié": "2026-12-01T09:00:00"},
	}})

	select {
	case s := <-resultat:
		veu := []SessionInfo{
			{ID: "a1", Titre: "TestSessions", Modifie: "2026-12-01T10:00:00"},
			{ID: "b2", Titre: "", Modifie: "2026-12-01T09:00:00"},
		}
		if !reflect.DeepEqual(s, veu) {
			t.Fatalf("ListerSessions = %+v, veux %+v", s, veu)
		}
	case <-time.After(time.Second):
		t.Fatal("ListerSessions bloqué sans réponse")
	}
}

func TestListerSessionsTimeoutRenvoieVide(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.delaiAppel = 50 * time.Millisecond
	s := app.ListerSessions()
	// Jamais nil : Wails sérialiserait null côté JS (mineure portée en Task 10).
	if s == nil || len(s) != 0 {
		t.Fatalf("ListerSessions timeout = %v, veux [] non-nil", s)
	}
}

// ── relais d'événements ──────────────────────────────────────────────────────

// Tout événement IPC est réémis tel quel vers le frontend, nommé pont: + nom,
// en relais direct (pas de bufferisation).
func TestRelaisEvenementsPrefixePont(t *testing.T) {
	_, pont, _, emi := nouvelleAppDeTest(t)

	ev := map[string]any{"name": "texte_delta", "texte": "Sa"}
	pont.events <- ev
	select {
	case <-emi.pret:
	case <-time.After(time.Second):
		t.Fatal("aucune émission en 1 s")
	}
	emi.mu.Lock()
	nom, payload := emi.noms[0], emi.payloads[0]
	emi.mu.Unlock()
	if nom != "pont:texte_delta" {
		t.Fatalf("émission = %q, veux pont:texte_delta", nom)
	}
	if len(payload) != 1 || !reflect.DeepEqual(payload[0], ev) {
		t.Fatalf("payload = %v, veux l'événement IPC tel quel", payload)
	}
}

// Crash du superviseur → pont:crash {tentative} vers le frontend ; le 5e
// crash coïncide avec l'état epuise (échec définitif, plus rien n'arrivera
// jamais) — le relais reste alors seulement sur le signal d'arrêt de l'app.
func TestRelaisCrashes(t *testing.T) {
	_, _, surv, emi := nouvelleAppDeTest(t)

	surv.crashes <- 5
	select {
	case <-emi.pret:
	case <-time.After(time.Second):
		t.Fatal("aucune émission pont:crash en 1 s")
	}
	emi.mu.Lock()
	var dernier map[string]any
	for i, n := range emi.noms {
		if n == "pont:crash" {
			dernier = emi.payloads[i][0].(map[string]any)
		}
	}
	emi.mu.Unlock()
	if dernier == nil || dernier["tentative"] != 5 {
		t.Fatalf("payload pont:crash = %v, veux tentative=5", dernier)
	}
}

// Contrat de fermeture : Pont.Evenements() n'est jamais fermé par bridge — le
// relais doit donc se terminer sur le signal d'arrêt de l'app, même si le
// canal d'événements reste ouvert pour toujours.
func TestFermerTermineLeRelaisSansFermerLeCanal(t *testing.T) {
	pont := nouveauPontFactice()
	surv := &surveillantFactice{crashes: make(chan int, 1)}
	emi := &emetteurFactice{pret: make(chan struct{})}
	app := NouvelleApp(pont, surv, emi)
	app.Demarrer()

	termine := make(chan struct{})
	go func() { app.Fermer(); close(termine) }()

	select {
	case <-termine:
	case <-time.After(time.Second):
		t.Fatal("Fermer bloqué : le relais attend un canal d'événements jamais fermé")
	}
}

// TestParametresDefautAuto : lot 19-5, Auto au départ.
func TestParametresDefautAuto(t *testing.T) {
	if got := parametresDefaut().Permission; got != "auto" {
		t.Fatalf("parametresDefaut().Permission = %q, veux auto", got)
	}
}

func TestParametresLireParseLaReponse(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)

	resultat := make(chan *Parametres, 1)
	go func() { resultat <- app.ParametresLire() }()

	cmd := pont.attendreCommande(t)
	if cmd["name"] != "settings_get" {
		t.Fatalf("cmd = %v, veux settings_get", cmd)
	}
	pont.repondre("ok", map[string]any{"parametres": map[string]any{
		"theme":              "sombre",
		"palette":            "violet",
		"modele_prioritaire": "a-mini",
		"web_defaut":         false,
		"mode_agent":         "chat",
		"permission":         "lecture",
		"skills_actifs":      []any{"code-review", "tdd-workflow"},
		"resume_matin":       false,
		"corpus_dossier":     `C:\Users\SAV MEDIATEC\Documents`,
	}})

	select {
	case lu := <-resultat:
		if lu == nil {
			t.Fatal("ParametresLire = nil, veux l'objet parsé")
		}
		p := *lu
		veu := Parametres{
			Theme: "sombre", Palette: "violet", ModelePrioritaire: "a-mini",
			WebDefaut: false, ModeAgent: "chat", Permission: "lecture",
			SkillsActifs: []string{"code-review", "tdd-workflow"},
			ResumeMatin:  false, CorpusDossier: `C:\Users\SAV MEDIATEC\Documents`,
			ExecutionsMax: 150, DureeMaxTour: 7200, LignesApercu: 3, RechercheSpontanee: true,
			ClasseurActif: true, CollectesActives: true,
			NavigateurDirect: true, PageSansFenetre: true, VoixVitesse: 1.0, VoixContinuer: true, Raisonnement: map[string]bool{}, OfficeFichierOuvert: "demander",
			Agents: map[string]any{},
		}
		if !reflect.DeepEqual(p, veu) {
			t.Fatalf("ParametresLire = %+v, veux %+v", p, veu)
		}
	case <-time.After(time.Second):
		t.Fatal("ParametresLire bloqué sans réponse")
	}
}

// Lot 19-51 : changements agents dans les paramètres, textes
// d'origine/limites/monnaies à côté dans settings_get.
func TestParametresLireAgents(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)

	resultat := make(chan *Parametres, 1)
	go func() { resultat <- app.ParametresLire() }()

	pont.attendreCommande(t)
	pont.repondre("ok", map[string]any{
		"parametres": map[string]any{
			"agents": map[string]any{"monnaie": "EUR"},
		},
		"agents_defauts":  map[string]any{"actifs": true},
		"agents_limites":  map[string]any{"mots_max": float64(2000)},
		"agents_monnaies": []any{"XOF", "EUR"},
	})

	select {
	case lu := <-resultat:
		if lu == nil {
			t.Fatal("ParametresLire = nil")
		}
		if lu.Agents["monnaie"] != "EUR" ||
			lu.AgentsDefauts["actifs"] != true ||
			len(lu.AgentsMonnaies) != 2 ||
			lu.AgentsMonnaies[0] != "XOF" {
			t.Fatalf("agents mal lus : %+v", *lu)
		}
	case <-time.After(time.Second):
		t.Fatal("ParametresLire bloqué sans réponse")
	}
}

func TestParametresLireTimeoutRendNil(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.delaiAppel = 50 * time.Millisecond

	p := app.ParametresLire()

	if p != nil {
		t.Fatalf("ParametresLire timeout = %+v, veux nil (pas de faux défauts)", p)
	}
}

func TestParametresLireErreurDuPontRendNil(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)

	resultat := make(chan *Parametres, 1)
	go func() { resultat <- app.ParametresLire() }()

	pont.attendreCommande(t)
	pont.repondre("erreur", map[string]any{"message": "non authentifié"})

	select {
	case p := <-resultat:
		if p != nil {
			t.Fatalf("ParametresLire erreur = %+v, veux nil", p)
		}
	case <-time.After(time.Second):
		t.Fatal("ParametresLire bloqué sans réponse")
	}
}

func TestParametresEcrireEnvoieCleEtValeur(t *testing.T) {
	cas := []struct {
		nom    string
		cle    string
		valeur any
	}{
		{"chaîne", "theme", "sombre"},
		{"booléen", "web_defaut", false},
		{"liste", "skills_actifs", []string{"code-review"}},
		// chemin réel Wails : un tableau JS arrive en []any (pas []string)
		{"liste any (Wails)", "skills_actifs", []any{"code-review"}},
	}
	for _, c := range cas {
		t.Run(c.nom, func(t *testing.T) {
			app, pont, _, _ := nouvelleAppDeTest(t)

			resultat := make(chan Reponse, 1)
			go func() { resultat <- app.ParametresEcrire(c.cle, c.valeur) }()

			cmd := pont.attendreCommande(t)
			if cmd["name"] != "settings_set" || cmd["cle"] != c.cle {
				t.Fatalf("cmd = %v, veux settings_set/%s", cmd, c.cle)
			}
			if !reflect.DeepEqual(cmd["valeur"], c.valeur) {
				t.Fatalf("valeur envoyée = %v (%T), veux %v (%T)",
					cmd["valeur"], cmd["valeur"], c.valeur, c.valeur)
			}
			pont.repondre("ok", map[string]any{"parametres": map[string]any{"theme": "clair"}})

			select {
			case r := <-resultat:
				if r.Nom != "ok" {
					t.Fatalf("Reponse = %+v, veux ok", r)
				}
			case <-time.After(time.Second):
				t.Fatal("ParametresEcrire bloqué sans réponse")
			}
		})
	}
}

func TestParametresEcrireErreurDuPont(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)

	resultat := make(chan Reponse, 1)
	go func() { resultat <- app.ParametresEcrire("pirate", 1) }()

	pont.attendreCommande(t)
	pont.repondre("erreur", map[string]any{"message": "clé inconnue"})

	select {
	case r := <-resultat:
		if r.Nom != "erreur" || r.Message != "clé inconnue" {
			t.Fatalf("Reponse = %+v, veux erreur/clé inconnue", r)
		}
	case <-time.After(time.Second):
		t.Fatal("ParametresEcrire bloqué sans réponse")
	}
}

func TestParametresEcrireTimeoutRendErreur(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.delaiAppel = 50 * time.Millisecond

	r := app.ParametresEcrire("theme", "sombre")

	if r.Nom != "erreur" || r.Message == "" {
		t.Fatalf("Reponse = %+v, veux erreur avec message", r)
	}
}

// Lot stabilité : RelancerPont (bouton « Relancer l'agent ») relance le
// superviseur épuisé et ré-authentifie le nouveau pont ; sans effet quand
// la supervision est déjà active.
func TestRelancerPontDepuisEpuise(t *testing.T) {
	app, pont, surv, _ := nouvelleAppDeTest(t)
	app.delaiReprise = 10 * time.Millisecond
	app.mu.Lock()
	app.motDePasse = "secret" // session déjà authentifiée avant l'épuisement
	app.mu.Unlock()

	// Actif : sans effet, aucune commande ne part.
	app.RelancerPont()
	if surv.relances != 0 {
		t.Fatalf("relances = %d, veux 0 (supervision active)", surv.relances)
	}
	if n := pont.compte(); n != 0 {
		t.Fatalf("commandes = %d, veux 0 (RelancerPont sans effet)", n)
	}

	// Épuisé : relance + ré-authentification automatique du nouveau pont.
	surv.etat = "epuise"
	app.RelancerPont()
	if surv.relances != 1 {
		t.Fatalf("relances = %d, veux 1", surv.relances)
	}
	cmd := pont.attendreCommande(t)
	if cmd["name"] != "authenticate" || cmd["password"] != "secret" {
		t.Fatalf("cmd = %v, veux authenticate/secret (ré-auth après relance)", cmd)
	}
	// Répondre pour clore la boucle de reprise proprement.
	pont.repondre("auth_ok", nil)
}

func TestChoisirDossierCorpus(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	if r := app.ChoisirDossierCorpus(); r.Erreur == "" {
		t.Fatal("sans dialogue : erreur attendue")
	}
	app.dialogueDossier = func() (string, error) { return `D:\Docs`, nil }
	if r := app.ChoisirDossierCorpus(); r.Valeur != `D:\Docs` || r.Erreur != "" {
		t.Fatalf("choix : %+v", r)
	}
	app.dialogueDossier = func() (string, error) { return "", nil }
	if r := app.ChoisirDossierCorpus(); r.Valeur != "" || r.Erreur != "" {
		t.Fatalf("annulé : %+v", r)
	}
	app.dialogueDossier = func() (string, error) { return "", errors.New("boum") }
	if r := app.ChoisirDossierCorpus(); !strings.Contains(r.Erreur, "boum") {
		t.Fatalf("erreur : %+v", r)
	}
}

func TestParametresResumeMatinParDefaut(t *testing.T) {
	if p := parametresDepuis(map[string]any{}); !p.ResumeMatin || p.CorpusDossier != "" {
		t.Fatalf("défauts : %+v", p)
	}
}

// Lot 11b : bouton « Ouvrir le dossier » via l'interface injectable.
func TestOuvrirDossierCorpus(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	var ouvert string
	app.ouvrirExplorateur = func(chemin string) error {
		ouvert = chemin
		return nil
	}
	dossier := t.TempDir()
	if r := app.OuvrirDossierCorpus(dossier); r.Erreur != "" || ouvert != dossier {
		t.Fatalf("OuvrirDossierCorpus = %+v, ouvert = %q", r, ouvert)
	}
	if r := app.OuvrirDossierCorpus(dossier + "/inexistant"); r.Erreur == "" {
		t.Fatal("chemin inexistant accepté")
	}
	fichier := dossier + "/doc.txt"
	if err := os.WriteFile(fichier, []byte("x"), 0o600); err != nil {
		t.Fatal(err)
	}
	if r := app.OuvrirDossierCorpus(fichier); r.Erreur == "" {
		t.Fatal("fichier accepté comme dossier")
	}
}

// Lot 11c : OuvrirLien — https/http seulement, le reste ignoré.
func TestOuvrirLien(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	var ouverts []string
	app.ouvrirLien = func(url string) { ouverts = append(ouverts, url) }
	app.OuvrirLien("https://mediatec-ci.com/produit")
	app.OuvrirLien("http://exemple.com")
	app.OuvrirLien("javascript:alert(1)")
	app.OuvrirLien("file:///C:/Windows")
	app.OuvrirLien("data:text/html,x")
	if len(ouverts) != 2 || ouverts[0] != "https://mediatec-ci.com/produit" {
		t.Fatalf("ouverts = %v", ouverts)
	}
}

// Lot 19-51 : bindings agents vers le pont, non_lus des sessions,
// catégories de licence (arrêter toujours permis).
func TestCommandesAgents(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.AgentsArreter("g1")
	if cmd := pont.attendreCommande(t); cmd["name"] != "agents_arreter" || cmd["groupe_id"] != "g1" {
		t.Fatalf("agents_arreter : %v", cmd)
	}
	app.AgentsRepondreMaintenant("g1")
	if cmd := pont.attendreCommande(t); cmd["name"] != "agents_repondre_maintenant" {
		t.Fatalf("agents_repondre_maintenant : %v", cmd)
	}
	app.FenetreEtat(true, "chat", "s1")
	if cmd := pont.attendreCommande(t); cmd["name"] != "fenetre_etat" ||
		cmd["premier_plan"] != true || cmd["page"] != "chat" || cmd["discussion"] != "s1" {
		t.Fatalf("fenetre_etat : %v", cmd)
	}
	app.DiscussionLue("s1")
	if cmd := pont.attendreCommande(t); cmd["name"] != "discussion_lue" || cmd["session"] != "s1" {
		t.Fatalf("discussion_lue : %v", cmd)
	}
	app.AgentsEtat("s1")
	if cmd := pont.attendreCommande(t); cmd["name"] != "agents_etat" || cmd["session"] != "s1" {
		t.Fatalf("agents_etat : %v", cmd)
	}
	for nom, attendu := range map[string]string{
		"agents_arreter":             "toujours",
		"agents_repondre_maintenant": "toujours",
		"fenetre_etat":               "toujours",
		"discussion_lue":             "toujours",
		"agents_etat":                "lecture",
	} {
		if categorie := categorieCommandePont(nom); categorie != attendu {
			t.Fatalf("%s : catégorie %s, attendue %s", nom, categorie, attendu)
		}
	}
}

func TestListerSessionsNonLus(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	go func() {
		pont.attendreCommande(t)
		pont.repondre("ok", map[string]any{"sessions": []any{
			map[string]any{"id": "s1", "titre": "Une", "modifié": "2027-01-02", "non_lus": float64(3)},
			map[string]any{"id": "s2", "titre": "Deux", "modifié": "2027-01-01"},
		}})
	}()
	sessions := app.ListerSessions()
	if len(sessions) != 2 || sessions[0].NonLus != 3 || sessions[1].NonLus != 0 {
		t.Fatalf("non_lus des sessions : %+v", sessions)
	}
}

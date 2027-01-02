package main

import (
	"context"
	"errors"
	"fmt"
	"log"
	"net/http"
	"os"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"marexgen/win/actualites"
	"marexgen/win/dictee"
	"marexgen/win/fichiers"
	"marexgen/win/navigateur"
	"marexgen/win/outils"
	"marexgen/win/partage"
	"marexgen/win/presence"
	"marexgen/win/socle"
	"marexgen/win/systeme"
)

// App : couche Wails de MarexGen — bindings exposés au frontend (Task 8+) et
// relais direct des événements du pont. Aucune logique UI : l'app traduit des
// appels de binding en commandes IPC (src/bridge.py) et réémet les messages du
// pont sous forme d'événements Wails préfixés « pont: ».
//
// Contrat de fermeture (ruling Task 6) : bridge.Pont ne ferme JAMAIS son canal
// Evenements(). Le goroutine relais (Demarrer) select donc sur Evenements(),
// Crashes() du surveillant ET le canal de fin de l'app (fermé par Fermer, via
// OnShutdown Wails) — aucune goroutine ne bloque pour toujours.

// ConnexionPont : contrat réduit de *bridge.Pont tel que l'App le consomme —
// extrait pour testabilité (faux pont dans les tests, *bridge.Pont en prod).
type ConnexionPont interface {
	Envoyer(cmd map[string]any)
	Evenements() <-chan map[string]any
	Tuer() // tue le processus du pont (pont gelé) : le superviseur relance
}

// SurveillantPont : contrat réduit de *bridge.Superviseur — l'App consomme les
// crashes (relais pont:crash), l'état et la relance manuelle (lot stabilité).
type SurveillantPont interface {
	Crashes() <-chan int
	Etat() string
	Relancer() bool
}

// EmetteurEvenements : sortie d'événements vers le frontend. En prod, une
// enveloppe de runtime.EventsEmit (Wails) ; les tests injectent un double.
type EmetteurEvenements interface {
	Emit(nom string, donnees ...any)
}

// delaiAppelDefaut : délai d'attente d'une réponse corrélée (authentification,
// listes). Au-delà : pont mort ou commande perdue (Envoyer sans pont est
// silencieux) — l'appelant reçoit une réponse d'erreur, jamais un hang.
const delaiAppelDefaut = 10 * time.Second

// delaiRepriseDefaut : intervalle entre deux tentatives de re-authentification
// après crash (§7.6) — le superviseur relance le pont après un backoff 1 s →
// 4 s, la boucle repart donc régulièrement jusqu'à ce que le nouveau pont
// réponde (l'écriture stdin le précède : elle est bufferisée par la pipe).
const delaiRepriseDefaut = time.Second

// Détection d'un pont gelé (lot robustesse) : ping toutes les 30 s après le
// premier auth_ok, réponse attendue 15 s, 3 échecs d'affilée → relance —
// sauf si le pont a émis un événement dans les 90 dernières secondes (un
// pont qui parle n'est pas gelé, même en plein tour).
const (
	delaiPingDefaut         = 30 * time.Second
	delaiReponsePingDefaut  = 15 * time.Second
	seuilEvenementRecentDef = 90 * time.Second
	echecsPingMax           = 3
)

// essaisRepriseDefaut : plafond de tentatives de re-authentification (~30 s).
// Au-delà : abandon silencieux — le pont est peut-être mort pour de bon
// (surveillant épuisé) ; l'utilisateur peut toujours se reconnecter via Login.
const essaisRepriseDefaut = 30

// App, voir la doc du type ci-dessus.
type App struct {
	web    rechercheWeb  // lot 19-42 : DuckDuckGo dans Actualités
	rapide *pythonRapide // lot 19-44 : Python gardé en mémoire ; nil : non

	pont        ConnexionPont
	surveillant SurveillantPont
	emetteur    EmetteurEvenements

	delaiAppel time.Duration // réponse attendue (injectable : tests)

	compteur intID // ids de corrélation posés par l'App

	delaiReprise  time.Duration // intervalle re-authentification après crash (injectable : tests)
	essaisReprise int           // plafond de tentatives (injectable : tests)

	essaisAuth       int           // tentatives d'Authentifier pendant le démarrage du pont (injectable : tests)
	delaiEntreEssais time.Duration // pause entre ces tentatives (injectable : tests)

	mu            sync.Mutex                  // protège enAttente, motDePasse et reAuthEnCours
	enAttente     map[int]chan map[string]any // id → destinataire de la réponse
	motDePasse    string                      // §7.6 : mot de passe validé (auth_ok), jamais argv ni log
	reAuthEnCours bool                        // une seule boucle de re-authentification à la fois

	// Détection d'un pont gelé (délais injectables : tests).
	delaiPing            time.Duration
	delaiReponsePing     time.Duration
	seuilEvenementRecent time.Duration
	pingDemarre          bool      // une seule goroutine ping, après le premier auth_ok
	authEnCours          int       // authenticate en attente de réponse : pas de ping
	dernierEvenement     time.Time // dernier message émis par le pont (distribuer)

	// Icône de notification (fenetre.go) : état caché/focus, bulles,
	// accumulateur de 1re ligne de réponse, infobulle de l'icône.
	fenetre       *etatFenetre
	notifieur     Notifieur
	actionBulle   func(args string) bool // lot 16d : bouton Annuler des plans PC
	surTour       func(enCours bool)     // posé par main : infobulle de l'icône
	ligneReponse  string                 // 1re ligne en cours d'accumulation (protégée par mu)
	ligneComplete bool
	reponseBulle  strings.Builder // réponse à un message écrit dans une bulle
	toursBulle    map[int]bool    // ses tours en attente
	accordNumero  int             // demande d'accord en attente
	accordOuvert  bool
	souris        *suiviSouris // SAM tient la souris (nil hors Windows/tests)

	// Mode compact (compact.go).
	basculeMu          sync.Mutex     // sérialise BasculerCompact
	fenetreRuntime     FenetreRuntime // posé par main (tests : double)
	dossierFenetre     string         // dossier de données : fenetre.json
	surCacher          func()         // même cacher() que l'icône (main)
	surAfficherCompact func()         // bascule auto tour_debut + caché (main)
	tailleComplete     [2]int         // protégées par mu
	positionComplete   [2]int
	maximiseComplete   bool
	geoCompacte        *geometrieCompacte
	opacite            int             // 30..100 %, mode compact
	sondeUsage         SondeUsage      // barre mini (inactivite.go) ; nil = jamais seule
	inactivite         suiviInactivite // dernier usage du compact, tour en cours

	partageMu      sync.Mutex       // protège tout le bloc partage (app_partage.go)
	tunnelPartage  tunnelPartage    // binaire opentunnel (défaut : partage.NouveauTunnel)
	serveurPartage *partage.Serveur // HTTP loopback actif ou nil
	urlPartage     string
	jetonPartage   string
	tourTel        *attenteTour // tour demandé par le téléphone, nil hors tour
	delaiTour      time.Duration

	// Lots 8 à 12 : dossier absolu des données (systeme/, captures/,
	// rappels.json, raccourci.json) — voir dossierDonneesApp (main.go).
	dossierApp string

	// Lot 10 : presse-papiers et sélecteur de fichiers (injectables : tests).
	lirePressePapiers lecteurPressePapiers
	dialogueFichiers  func() ([]string, error)
	// Lot 14j-1 : registre de fichiers par identifiant et dialogues/actions.
	regFichiers            *fichiers.Registre
	dialogueEnregistrement func(nom string) (string, error)
	ouvrirAvecFichier      func(chemin string) error
	afficherFichier        func(chemin string) error
	// Lot 14k : serveur média local, outil Python media.py (VLC/MPC).
	mediaMu         sync.Mutex
	srvMedia        *fichiers.ServeurMedia
	pythonMedia     string
	scriptMedia     string
	dirMedia        string   // répertoire de travail du pont (chemins relatifs)
	envMedia        []string // même dossier de données que le pont (vlc.json partagé)
	lancerVlcMedia  func(chemin string) Resultat
	vlcDisponibleFn func() bool
	// Lot 19-2 : page Paramètres > Outils (app_outils.go), injectables.
	etatOutilsFn    func() []outils.EtatOutil
	dossiersToolsFn func() []string
	lancerToolsFn   func(chemin string) error
	vlcDispoCalcule bool
	vlcDispoValeur  bool
	dialogueDossier func() (string, error) // lot 11 : dossier du corpus
	// Lot 18-1 : documents professionnels (app_documents.go).
	dialogueDocument func(titre string) (string, error)
	// Lot 19-1 : fichier d'activation choisi (app_activation.go), chemin
	// gardé côté Go, jamais rendu au front. Protégé par mu.
	cheminActivation string
	// Lot 19-1 : clés d'activation connues de Go, à masquer dans tout
	// message du pont réémis au front (RAM seulement, comme motDePasse).
	// Protégé par mu.
	secretsMasques []string
	// Lot 19-3 : licence (app_licence.go). Posée par main en
	// production ; les tests injectent chemins, clé publique, numéro.
	licenceActive       bool
	licenceChemin       string
	licenceDateChemin   string
	licenceClePublique  []byte
	licenceNumeroPC     string
	licenceMaintenantFn func() time.Time
	vendeurChemin       string
	// Lot 19-4 : mise à jour (app_mise_a_jour.go). Posée par main ;
	// les tests injectent dossiers, clé publique, serveur, place.
	majMu                    sync.Mutex
	majDemarre               bool
	majManifeste             *manifesteMAJ
	majPrete                 bool
	majTelechargementEnCours bool
	majAnnulerTelechargement func()
	majAppliquerApres        bool
	majRecu                  int64
	majAttenteSAM            bool
	majIgnoreEcartee         bool
	majMessage               string
	majErreur                string
	majFenetrePrete          bool
	majFenetrePreteCanal     chan struct{}
	majTourEnCours           atomic.Bool
	majDossierLocalForce     string
	majDossierExeForce       string
	majURLBaseForce          string
	majClientForce           *http.Client
	majClePubliqueForce      []byte
	majVersionForce          string
	majExeCourantForce       string
	majMaintenantFn          func() time.Time
	majEspaceLibreFn         func(string) (int64, error)
	majSamEnCoursFn          func() bool
	majQuitterFn             func()
	majLancerApplicateurFn   func(copie string, args []string) error
	originauxTableur         sync.Map // identifiant → fichier Excel du PC ouvert
	cleDocumentsOnce         sync.Once
	cleDocuments             string // voir clePourDocuments
	executerDocumentsFn      func(stdin []byte, args ...string) (map[string]any, error)
	executerTableurFn        func(stdin []byte, args ...string) (map[string]any, error) // lot 18-2 B
	executerOfficeFn         func() (map[string]any, error)                             // lot 18-3 A
	executerOfficeCommandeFn func(string, []byte) (map[string]any, error)               // lot 18-3 B
	ouvrirExplorateur        func(string) error                                         // lot 11b : injectable (tests)
	ouvrirLien               func(string)                                               // lot 11c : navigateur par défaut (injectable)
	ouvrirParametresVocaux   func(string) error                                         // lot 14l : ms-settings:speech (injectable)

	// Lot 12 : raccourci global et rappels.
	raccourci             RaccourciGlobal
	surRaccourci          func() // afficher/cacher le panneau compact (main)
	raccourciParler       RaccourciGlobal
	surParler             func() // « Parler à SAM » (main)
	surParlerTermine      func(cacheAvant bool, modeAvant string)
	raccourciParlerActif  string
	erreurRaccourciParler string
	raccourciMu           sync.Mutex // sérialise DefinirRaccourci
	raccourciActif        string     // protégés par mu
	erreurRaccourci       string
	rappels               *surveillantRappels

	dicteeMoteur  moteurDictee // binaire hex (défaut : dictee.NouveauDictee)
	dossierVocaux string       // vocaux reçus (défaut : data/vocaux)

	// Lot 14c : navigateur de SAM en direct dans le chat (Go côté app).
	direct      *navigateur.Gestionnaire
	directActif atomic.Bool

	// Lot 17 : actualités (moteur créé à la demande, app_actualites.go).
	actualitesMu     sync.Mutex
	moteurActualites *actualites.Moteur
	stopActualites   chan struct{}
	traductionsMu    sync.Mutex
	traductionsStop  map[string]chan struct{}

	// Lot 16A : « Mon PC » — le collecteur système du lot 8, posé par
	// main sous Windows (app_monpc.go) ; ouvrirPageWindows injectable
	// (tests), adresse toujours fixe côté Go.
	monPCMu           sync.Mutex
	collecteurSysteme *systeme.Collecteur
	ouvrirPageWindows func(string) error

	// Lot 16C : « Présence de SAM » (moteur créé à la demande,
	// app_presence.go).
	presenceMu     sync.Mutex
	moteurPresence *presence.Moteur

	// Lot 19-6 : modules au choix (app_modules.go). Chemins et dev
	// injectables (tests) ; posés par main en production.
	modulesMu              sync.Mutex
	modulesCheminListe     string
	modulesCheminChoix     string
	modulesDossierExe      string
	modulesDossierChromium string
	modulesDevForce        *bool
	fondDemarreurs         map[string]func() func()
	fondEnCours            map[string]func()
	fondMu                 sync.Mutex
	chromiumEnCours        bool
	chromiumPourcent       int
	chromiumErreur         string
	chromiumAnnulerFn      func()
	chromiumCommandeFn     func(ctx context.Context, dossier string, ligne func(string)) error

	ferme      chan struct{} // fermé par Fermer : fin du relais
	fermeOnce  sync.Once
	finRelais  chan struct{} // fermé à la mort du goroutine relais
	demarreRel bool
}

// intID : compteur d'ids de corrélation, incrémenté atomiquement.
type intID struct {
	mu sync.Mutex
	n  int
}

func (a *intID) suivant() int {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.n++
	return a.n
}

// Reponse : retour synchrone d'Authentifier — nom de réponse du pont
// (« auth_ok »/« auth_erreur », ou « erreur » locale en cas de délai) et
// message d'erreur éventuel (champ message du pont).
type Reponse struct {
	Nom     string `json:"nom"`
	Message string `json:"message,omitempty"`
}

// SessionInfo : entrée de la liste des sessions (champs exacts de
// Sessions.lister(), src/bridge_sessions.py).
type SessionInfo struct {
	ID      string `json:"id"`
	Titre   string `json:"titre"`
	Modifie string `json:"modifié"`
	// Lot 19-29 : les résumés du matin ont leur propre liste.
	Resume  bool `json:"resume"`
	Discute bool `json:"discute"`
	// Lot 19-51 : réponses complètes non lues (pastille dans la liste).
	NonLus int `json:"non_lus"`
}

// Parametres : miroir exact de l'objet settings de src/bridge_settings.py.
// Champs à clés plates (accent inclus) ; SkillsActifs jamais nil (Wails
// sérialiserait null côté JS).
type Parametres struct {
	Theme             string          `json:"theme"`
	Palette           string          `json:"palette"`
	ModelePrioritaire string          `json:"modele_prioritaire"`
	WebDefaut         bool            `json:"web_defaut"`
	ModeAgent         string          `json:"mode_agent"`
	Permission        string          `json:"permission"`
	SkillsActifs      []string        `json:"skills_actifs"`
	ResumeMatin       bool            `json:"resume_matin"`
	CorpusDossier     string          `json:"corpus_dossier"`
	ExecutionsMax     int             `json:"executions_max"`
	DureeMaxTour      int             `json:"duree_max_tour"`
	LignesApercu      int             `json:"lignes_apercu"`
	NavigateurDirect  bool            `json:"navigateur_direct"`
	PageSansFenetre   bool            `json:"page_sans_fenetre"`
	VoixNom           string          `json:"voix_nom"`
	VoixVitesse       float64         `json:"voix_vitesse"`
	VoixAuto          bool            `json:"voix_auto"`
	VoixContinuer     bool            `json:"voix_continuer"`
	CollectesActives  bool            `json:"collectes_actives"`
	MetaOuverte       bool            `json:"meta_ouverte"`
	Raisonnement      map[string]bool `json:"raisonnement"`
	// Lot 18-3 B : fichier ouvert dans Office + Filee (Réglages > Documents).
	OfficeFichierOuvert string `json:"office_fichier_ouvert"`
	FileeDossier        string `json:"filee_dossier"`
	FileeConfirme       string `json:"filee_confirme"`
	// Lot 19-5 : recherche spontanée + passage unique Plan -> Auto.
	RechercheSpontanee bool `json:"recherche_spontanee"`
	// Lot 19-20 : SAM prend des notes dans le classeur (défaut oui).
	ClasseurActif       bool `json:"classeur_actif"`
	PermissionMigration bool `json:"permission_migration,omitempty"`
	// Lot 19-51 : agents de SAM. Agents ne garde que les changements
	// de l'utilisateur ({} = les 10 agents d'origine) ; les textes
	// d'origine, limites et monnaies arrivent à côté dans
	// settings_get, pour le volet « Agents ».
	Agents         map[string]any `json:"agents"`
	AgentsDefauts  map[string]any `json:"agents_defauts,omitempty"`
	AgentsLimites  map[string]any `json:"agents_limites,omitempty"`
	AgentsMonnaies []string       `json:"agents_monnaies,omitempty"`
}

// parametresDefaut : mêmes valeurs que parametres_defaut() du pont — utilisées
// si le pont ne répond pas (l'UI reste utilisable, jamais un null).
func parametresDefaut() Parametres {
	return Parametres{
		Theme: "clair", Palette: "bleu", WebDefaut: true,
		ModeAgent: "agent", Permission: "auto", SkillsActifs: []string{},
		ResumeMatin: true, ExecutionsMax: 150, DureeMaxTour: 7200, LignesApercu: 3, RechercheSpontanee: true,
		ClasseurActif:    true,
		CollectesActives: true,
		NavigateurDirect: true, PageSansFenetre: true, VoixVitesse: 1.0, VoixContinuer: true, Raisonnement: map[string]bool{}, OfficeFichierOuvert: "demander",
		Agents: map[string]any{},
	}
}

// NouvelleApp prépare l'app : bindings, relais non démarré.
func NouvelleApp(pont ConnexionPont, surveillant SurveillantPont, emetteur EmetteurEvenements) *App {
	app := &App{
		pont:        pont,
		surveillant: surveillant,
		emetteur:    emetteur,
		delaiAppel:  delaiAppelDefaut,
		enAttente:   map[int]chan map[string]any{},
		ferme:       make(chan struct{}),
		finRelais:   make(chan struct{}),

		tunnelPartage: partage.NouveauTunnel(),
		dicteeMoteur:  dictee.NouveauDictee(),

		delaiReprise:  delaiRepriseDefaut,
		essaisReprise: essaisRepriseDefaut,

		essaisAuth:       6,
		delaiEntreEssais: time.Second,

		fenetre:   &etatFenetre{},
		opacite:   100,
		notifieur: nouveauNotifieur(),

		delaiPing:            delaiPingDefaut,
		delaiReponsePing:     delaiReponsePingDefaut,
		seuilEvenementRecent: seuilEvenementRecentDef,
	}
	app.regFichiers = fichiers.NouveauRegistre()
	app.directActif.Store(true)
	app.direct = navigateur.NouveauGestionnaire(navigateur.Options{
		Emettre: app.emettreDirect,
		Actif:   func() bool { return app.directActif.Load() && !app.fenetre.estCache() },
	})
	return app
}

// Demarrer lance le goroutine relais : lecture unique de Evenements() — chaque
// message est réémis tel quel vers le frontend sous « pont: » + nom (relais
// direct, sans bufferisation), puis distribué au destinataire corrélé par id
// s'il y en a un. Les crashes du surveillant partent en « pont:crash »
// {tentative} ; le 5e crash coïncide avec l'état epuise (plus rien n'arrivera
// jamais — le relais reste alors suspendu au seul signal de fermeture).
// Idempotent.
func (a *App) Demarrer() {
	a.mu.Lock()
	if a.demarreRel {
		a.mu.Unlock()
		return
	}
	a.demarreRel = true
	a.mu.Unlock()
	a.assurerDossiersDocuments() // lot 18-1 : data/documents/… au démarrage
	go socle.Proteger("relais de SAM", a.relais)
}

// relais : boucle de lecture unique (voir Demarrer). Sort sur Fermer ; le canal
// Evenements() n'est jamais fermé par bridge (contrat documenté en tête).
func (a *App) relais() {
	defer close(a.finRelais)
	var crashes <-chan int
	if a.surveillant != nil {
		crashes = a.surveillant.Crashes()
	}
	for {
		select {
		case ev := <-a.pont.Evenements():
			socle.Proteger("message de SAM", func() { a.distribuer(ev) })
		case tentative := <-crashes:
			a.suspendreDirect("pont mort")
			// etat porte "epuise" au 5e échec rapproché : le frontend
			// affiche alors le bouton « Relancer l'agent » (lot stabilité).
			etat := ""
			if a.surveillant != nil {
				etat = a.surveillant.Etat()
			}
			a.majTourEnCours.Store(false) // plus de tour_fin à attendre
			a.emetteur.Emit("pont:crash", map[string]any{"tentative": tentative, "etat": etat})
			a.reauthentifierSiPossible()
		case <-a.ferme:
			return
		}
	}
}

// distribuer : réémission frontend + livraison corrélée (canal bufferisé de 1,
// envoi non bloquant — un appelant déjà en timeout ne retient pas le relais).
func (a *App) distribuer(ev map[string]any) {
	a.mu.Lock()
	a.dernierEvenement = time.Now()
	a.mu.Unlock()
	nom, _ := ev["name"].(string)
	// Lot 14j-2 : enregistrer les chemins montrés par SAM AVANT de relayer
	// tour_fin/session_chargee au frontend (DecrireFichiers les voit déjà vus).
	a.observerFichiers(nom, ev)
	// Lot 19-1 : les clés rendues à Go seul au premier lancement (et le
	// contenu d'activation) ne sont jamais réémis au front ; le message
	// d'origine part intact au destinataire corrélé ci-dessous.
	a.emetteur.Emit("pont:"+nom, a.copiePourFront(ev))
	a.nourrirTourTelephone(nom, ev)
	a.noterEvenementFenetre(nom, ev)
	a.observerDirect(nom, ev)
	if id, ok := idDeCorrelation(ev); ok {
		a.mu.Lock()
		dest := a.enAttente[id]
		a.mu.Unlock()
		if dest != nil {
			select {
			case dest <- ev:
			default:
			}
		}
	}
}

// idDeCorrelation : l'id d'une réponse — float64 en provenance du JSON décodé
// (bridge.Pont), int pour des messages construits en Go (tests).
func idDeCorrelation(ev map[string]any) (int, bool) {
	switch v := ev["id"].(type) {
	case float64:
		return int(v), true
	case int:
		return v, true
	default:
		return 0, false
	}
}

// reauthentifierSiPossible : §7.6 (choix (a) validé par le propriétaire) — le
// mot de passe validé (auth_ok) est gardé en mémoire par l'App et ré-injecté
// au pont relancé UNIQUEMENT via le canal IPC (jamais en argv, jamais loggué :
// Review Focus). Sans mot de passe stocké — crash avant toute authentification
// réussie — rien à ré-injecter : l'utilisateur est alors sur Login (Chat n'est
// monté qu'après auth_ok) et se reconnecte lui-même ; choix documenté : pas de
// retour forcé à Login, un événement supplémentaire n'aurait aucun destinataire.
//
// Une seule boucle à la fois (crashes rapprochés) ; le nouveau pont n'existe
// peut-être pas encore (backoff du superviseur ≤ 4 s) — chaque tentative part
// à intervalle delaiReprise et attend une réponse courte : une écriture sans
// réponse (pont pas encore relancé, Envoyer silencieux) → nouvelle tentative.
// auth_ok comme auth_erreur terminent la boucle : la réponse est relayée au
// frontend par le relais direct (distribuer) dans tous les cas.
func (a *App) reauthentifierSiPossible() {
	a.mu.Lock()
	mdp := a.motDePasse
	if mdp != "" && !a.reAuthEnCours {
		a.reAuthEnCours = true
	} else {
		mdp = ""
	}
	a.mu.Unlock()
	if mdp == "" {
		return
	}
	go func() {
		defer socle.Rattraper("reconnexion de SAM")
		defer func() {
			a.mu.Lock()
			a.reAuthEnCours = false
			a.mu.Unlock()
		}()
		for essai := 0; essai < a.essaisReprise; essai++ {
			select {
			case <-a.ferme:
				return
			default:
			}
			time.Sleep(a.delaiReprise)
			// Lot 19-1 : clés d'appli AVANT authenticate (coffre neuf
			// dont la clé est côté appli) — à chaque tentative, un envoi
			// vers un pont pas encore relancé est silencieusement perdu.
			a.FournisseursCles()
			a.RechercheCles()
			cmd := map[string]any{"name": "authenticate", "password": mdp}
			if rep := a.appelerAuth(cmd, a.delaiReprise); rep != nil {
				// Lot 14b : pont relancé = environnement vierge, renvoyer les clés.
				if nom, _ := rep["name"].(string); nom == "auth_ok" {
					a.RechercheCles()
					a.FournisseursCles() // lot 15 : clés fournisseurs d'appli
				}
				return
			}
		}
	}()
}

// Fermer arrête le relais (contrat de fermeture, voir en tête d'App). Bloque
// jusqu'à la mort du goroutine — sans effet de hang si le relais n'a jamais
// été démarré. Idempotent.
func (a *App) Fermer() {
	a.mu.Lock()
	demarre := a.demarreRel
	a.mu.Unlock()
	if a.direct != nil {
		a.direct.Arreter("fermeture")
		a.direct.Attendre(6 * time.Second)
	}
	a.arreterActualites()
	a.monPCMu.Lock()
	collecteur := a.collecteurSysteme
	a.monPCMu.Unlock()
	if collecteur != nil {
		collecteur.FermerSante() // lot 16A : arrête les relevés « Mon PC »
	}
	a.mediaMu.Lock()
	srvMedia := a.srvMedia
	a.mediaMu.Unlock()
	if srvMedia != nil {
		_ = srvMedia.Arreter()
	}
	a.fermeOnce.Do(func() { close(a.ferme) })
	if demarre {
		<-a.finRelais
	}
}

// appeler pose l'id de corrélation, enregistre le destinataire AVANT l'envoi
// (une réponse immédiate du pont ne peut pas être perdue), puis envoie la
// commande EXACTEMENT une fois — et attend la première réponse portant ce id
// (tout nom) — délai delaiAppel. Retour nil si délai dépassé. Les méthodes à
// réponse connaissent la sémantique du nom (ok / erreur / auth_ok /
// auth_erreur) ; les événements purs du pont ne portent pas d'id et ne
// peuvent donc pas intercepter une réponse.
func (a *App) appeler(cmd map[string]any) map[string]any {
	return a.appelerAvecDelai(cmd, a.delaiAppel)
}

// appelerAvecDelai : variante à délai injecté — la re-authentification après
// crash attend court (le pont n'existe peut-être pas encore), les appels
// utilisateurs gardent delaiAppel.
func (a *App) appelerAvecDelai(cmd map[string]any, delai time.Duration) map[string]any {
	// Lot 19-3 : refus licence côté Go, avant le pont.
	if nom, _ := cmd["name"].(string); nom != "" {
		if refus := a.refusLicence(categorieCommandePont(nom)); refus != "" {
			return map[string]any{"name": "erreur", "message": refus,
				"licence": a.verdictLicenceActuel().Etat}
		}
	}
	id := a.poserID(cmd)
	dest := make(chan map[string]any, 1)
	a.mu.Lock()
	a.enAttente[id] = dest
	a.mu.Unlock()
	defer func() {
		a.mu.Lock()
		delete(a.enAttente, id)
		a.mu.Unlock()
	}()

	a.pont.Envoyer(cmd)
	select {
	case ev := <-dest:
		return ev
	case <-time.After(delai):
		return nil
	}
}

// appelerAuth : appelerAvecDelai pour un authenticate — compté dans
// authEnCours pour que la goroutine ping ne pinge pas pendant qu'une
// authentification attend sa réponse (le lecteur du pont y est occupé,
// p. ex. import d'Open Interpreter en cours : un ping sans réponse n'y
// prouverait rien).
func (a *App) appelerAuth(cmd map[string]any, delai time.Duration) map[string]any {
	a.mu.Lock()
	a.authEnCours++
	a.mu.Unlock()
	defer func() {
		a.mu.Lock()
		a.authEnCours--
		a.mu.Unlock()
	}()
	return a.appelerAvecDelai(cmd, delai)
}

// demarrerPing lance l'unique goroutine de détection d'un pont gelé, après
// le premier auth_ok. Idempotent ; s'arrête sur Fermer.
func (a *App) demarrerPing() {
	a.mu.Lock()
	if a.pingDemarre {
		a.mu.Unlock()
		return
	}
	a.pingDemarre = true
	a.mu.Unlock()
	go socle.Proteger("surveillance de SAM", a.bouclePing)
}

// bouclePing : ping toutes les delaiPing, réponse attendue delaiReponsePing.
// echecsPingMax échecs d'affilée → log + tuer le processus du pont (via le
// Pont, pas le Superviseur) : le superviseur le voit mourir, le relance et
// l'app se ré-authentifie comme après un crash. Une réponse remet le
// compteur à 0. Jamais de relance si le pont a émis un événement dans les
// seuilEvenementRecent dernières secondes : un pont qui parle n'est pas gelé.
func (a *App) bouclePing() {
	echecs := 0
	ticker := time.NewTicker(a.delaiPing)
	defer ticker.Stop()
	for {
		select {
		case <-a.ferme:
			return
		case <-ticker.C:
		}
		a.mu.Lock()
		authEnCours := a.authEnCours
		a.mu.Unlock()
		if authEnCours > 0 {
			continue // pas de ping pendant un authenticate en attente
		}
		if rep := a.appelerAvecDelai(map[string]any{"name": "ping"}, a.delaiReponsePing); rep != nil {
			echecs = 0
			continue
		}
		echecs++
		if echecs < echecsPingMax {
			continue
		}
		a.mu.Lock()
		recent := time.Since(a.dernierEvenement) < a.seuilEvenementRecent
		a.mu.Unlock()
		if recent {
			continue // le pont parle : pas gelé, on réévaluera au prochain ping
		}
		log.Printf("pont gelé, relance (%d pings sans réponse)", echecs)
		a.pont.Tuer()
		echecs = 0
	}
}

// envoyer : tout envoi à envoi sec passe ici — un id de corrélation unique est
// posé par l'App pour TOUTES les commandes (à réponse comme à envoi sec).
// poserID : pose l'id sans envoyer (appeler s'en sert pour enregistrer le
// destinataire avant l'envoi). Ne jamais laisser bridge.Pont poser les siens :
// son compteur (1, 2, …) entrerait en collision avec les ids de corrélation de
// l'App et une réponse pourrait être livrée à un appelant en attente qui n'est
// pas le sien.
func (a *App) poserID(cmd map[string]any) int {
	id := a.compteur.suivant()
	cmd["id"] = id
	return id
}

func (a *App) envoyer(cmd map[string]any) int {
	id := a.poserID(cmd)
	// Lot 19-3 : refus licence côté Go, avant le pont ; l'écran
	// reçoit l'erreur comme une réponse du pont.
	if nom, _ := cmd["name"].(string); nom != "" {
		if refus := a.refusLicence(categorieCommandePont(nom)); refus != "" {
			if a.emetteur != nil {
				a.emetteur.Emit("pont:erreur", map[string]any{
					"name": "erreur", "id": id, "message": refus,
					"licence": a.verdictLicenceActuel().Etat})
			}
			return id
		}
	}
	a.pont.Envoyer(cmd)
	return id
}

// Authentifier envoie authenticate et attend auth_ok/auth_erreur. Le premier
// démarrage du pont est LENT (imports open-interpreter + litellm, scan
// antivirus Windows — constaté sur la machine du propriétaire : > 10 s) :
// plutôt qu'un échec brutal à delaiAppel, on retente pendant essaisAuth ×
// (delaiAppel + delaiEntreEssais) — ~60 s en production. Chaque tentative
// ré-émet authenticate (le pont est idempotent, réponse dupliquée bénine —
// revue finale). Délai réellement dépassé : Reponse d'erreur locale explicite.
// §7.6 : un auth_ok est retenu — le mot de passe passe dans le champ privé de
// l'App pour être ré-injecté au pont relancé après crash (reauthentifierSiPossible).
// reessayer : Authentifier, CreerCoffre et CoffreExiste partagent la fenêtre
// de démarrage lent du pont (essaisAuth × delaiAppel) — le premier appel a
// lieu avant que les imports Python soient chargés. Première réponse non-nulle
// gagnante, nil si le pont n'a jamais répondu. Chaque tentative a sa PROPRE
// copie de la commande (id de corrélation indépendant) : réutiliser la même
// map écraserait l'id pendant qu'un lecteur la tient encore (data race), et
// une réponse tardive d'une vieille tentative ne doit pas satisfaire la
// suivante.
func (a *App) reessayer(cmd map[string]any) map[string]any {
	return a.reessayerAvec(cmd, nil)
}

// reessayerAvec : reessayer, avec avant() appelé avant CHAQUE tentative
// (lot 19-1 : les clés d'appli doivent précéder authenticate, et un envoi
// vers un pont pas encore levé est silencieusement perdu — d'où la
// répétition à chaque tentative, idempotente côté pont).
func (a *App) reessayerAvec(cmd map[string]any, avant func()) map[string]any {
	for essai := 0; essai < a.essaisAuth; essai++ {
		if avant != nil {
			avant()
		}
		tentative := make(map[string]any, len(cmd)+1)
		for k, v := range cmd {
			tentative[k] = v
		}
		if rep := a.appelerAuth(tentative, a.delaiAppel); rep != nil {
			return rep
		}
		if essai < a.essaisAuth-1 {
			select {
			case <-a.ferme:
				break
			default:
			}
			time.Sleep(a.delaiEntreEssais)
		}
	}
	return nil
}

func (a *App) Authentifier(motDePasse string) Reponse {
	// Lot 19-1 : clés d'appli (fournisseurs + recherche) AVANT
	// authenticate — un coffre neuf dont la clé est côté appli
	// ne peut construire son moteur que si le pont
	// les a déjà en RAM. Le mot de passe reste exigé par le pont : les
	// clés seules ne déverrouillent rien. Renvoi après auth_ok ci-dessous
	// conservé (idempotent).
	rep := a.reessayerAvec(map[string]any{"name": "authenticate", "password": motDePasse},
		func() {
			a.FournisseursCles()
			a.RechercheCles()
		})
	if rep == nil {
		return Reponse{
			Nom:     "erreur",
			Message: "le pont ne répond pas encore (démarrage en cours ?)" + " — " + fmt.Sprintf("%d tentatives sans réponse. Vérifie python et les dépendances (Docs publics/INSTALLATION.md).", a.essaisAuth),
		}
	}
	nom, _ := rep["name"].(string)
	message, _ := rep["message"].(string)
	if nom == "auth_ok" {
		a.mu.Lock()
		a.motDePasse = motDePasse
		a.mu.Unlock()
		a.demarrerPing()
		a.RechercheCles()
		a.FournisseursCles() // lot 15 : clés fournisseurs d'appli (RAM pont)
	}
	return Reponse{Nom: nom, Message: message}
}

// SessionRetenue : le pont est-il encore authentifié côté Go ? Utilisé au
// démarrage du frontend après un rechargement (WindowReload) : le processus Go
// survit au reload, donc un mot de passe retenu signifie une session toujours
// valide — sans jamais exposer le mot de passe (booléen seul).
func (a *App) SessionRetenue() bool {
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.motDePasse != ""
}

// Deconnecter oublie le mot de passe retenu (§7.6) : la re-authentification
// automatique après crash ne re-ouvrira pas la session sans le propriétaire.
// Le pont reste authentifié jusqu'à son prochain redémarrage — déconnexion
// volontaire ≠ purge du pont (choix documenté). Action locale, aucun IPC.
func (a *App) Deconnecter() {
	a.mu.Lock()
	a.motDePasse = ""
	a.mu.Unlock()
}

// ── conversation ─────────────────────────────────────────────────────────────

// EnvoyerMessage envoie un message de tour (la réponse du pont — ok/file/erreur
// et les événements du tour — arrive en pont:* pour le frontend).
func (a *App) EnvoyerMessage(texte string) {
	a.envoyer(map[string]any{"name": "send", "texte": texte})
}

// EnvoyerMessageVocal : même chemin qu'un message tapé, consigne vocale
// pour ce tour seulement côté pont (lot 14n).
func (a *App) EnvoyerMessageVocal(texte string) {
	a.envoyer(map[string]any{"name": "send", "texte": texte, "vocal": true})
}

// Arreter interrompt le tour en cours (commande stop du pont).
func (a *App) Arreter() {
	a.souris.arreter()
	a.envoyer(map[string]any{"name": "stop"})
	if a.direct != nil {
		a.direct.Arreter("arrêt")
	}
}

// Lot 19-51 : agents de SAM. Boutons du bloc et signalement de la
// fenêtre pour les messages non lus. Arrêter (et répondre
// maintenant) est toujours permis, licence finie comprise :
// catégories dans app_licence.go, vérifiées par envoyer.
func (a *App) AgentsRepondreMaintenant(groupeID string) {
	a.envoyer(map[string]any{"name": "agents_repondre_maintenant", "groupe_id": groupeID})
}

func (a *App) AgentsArreter(groupeID string) {
	a.envoyer(map[string]any{"name": "agents_arreter", "groupe_id": groupeID})
}

func (a *App) AgentsEtat(session string) {
	a.envoyer(map[string]any{"name": "agents_etat", "session": session})
}

// FenetreEtat : l'écran signale fenêtre au premier plan, page
// affichée (« chat » ou autre) et discussion ouverte.
func (a *App) FenetreEtat(premierPlan bool, page, discussion string) {
	a.envoyer(map[string]any{"name": "fenetre_etat",
		"premier_plan": premierPlan, "page": page, "discussion": discussion})
}

func (a *App) DiscussionLue(session string) {
	a.envoyer(map[string]any{"name": "discussion_lue", "session": session})
}

// Godmode (lot 11h) : vérifié par le pont, jamais par le modèle.
func (a *App) GodmodeDefinir(password, passwordCoffre, ancien string) {
	a.envoyer(map[string]any{"name": "godmode_definir", "password": password,
		"password_coffre": passwordCoffre, "ancien": ancien})
}
func (a *App) GodmodeDeverrouiller(password string) {
	a.envoyer(map[string]any{"name": "godmode_deverrouiller", "password": password})
}
func (a *App) GodmodeVerrouiller() {
	a.envoyer(map[string]any{"name": "godmode_verrouiller"})
}
func (a *App) GodmodeStatut() {
	a.envoyer(map[string]any{"name": "godmode_statut"})
}

// RelancerPont relance manuellement le pont depuis l'état épuisé du
// superviseur (bouton « Relancer l'agent », lot stabilité) puis ré-authentifie
// le nouveau pont comme après un crash. Sans effet si la supervision est
// déjà active.
func (a *App) RelancerPont() {
	if a.surveillant != nil && a.surveillant.Relancer() {
		a.reauthentifierSiPossible()
	}
}

// Continuer répond à la proposition de suite (pont:suite_proposee).
func (a *App) Continuer(valeur bool) {
	a.envoyer(map[string]any{"name": "continue", "valeur": valeur})
}

// ── sessions ─────────────────────────────────────────────────────────────────

// NouvelleSession démarre une session vierge (régénère SESSION_OPENCODE).
func (a *App) NouvelleSession() {
	a.envoyer(map[string]any{"name": "new_session"})
}

// ListerSessions renvoie les sessions (la plus récente d'abord) ; [] en cas de
// délai — la réponse pont:erreur éventuelle reste visible au frontend.
// Jamais nil : Wails sérialiserait null côté JS (mineure portée en Task 10).
func (a *App) ListerSessions() []SessionInfo {
	rep := a.appeler(map[string]any{"name": "list_sessions"})
	if rep == nil {
		return []SessionInfo{}
	}
	brutes, _ := rep["sessions"].([]any)
	sessions := make([]SessionInfo, 0, len(brutes))
	for _, b := range brutes {
		d, _ := b.(map[string]any)
		if d == nil {
			continue
		}
		id, _ := d["id"].(string)
		if id == "" {
			continue
		}
		titre, _ := d["titre"].(string)
		modifie, _ := d["modifié"].(string)
		resume, _ := d["resume"].(bool)
		discute, _ := d["discute"].(bool)
		nonLus, _ := d["non_lus"].(float64)
		if nonLus < 0 {
			nonLus = 0
		}
		sessions = append(sessions, SessionInfo{ID: id, Titre: titre, Modifie: modifie,
			Resume: resume, Discute: discute, NonLus: int(nonLus)})
	}
	return sessions
}

// OuvrirSession charge une session existante (pont:session_chargee à suivre).
func (a *App) OuvrirSession(id string) {
	a.envoyer(map[string]any{"name": "open_session", "session": id})
}

// NoterReponse (lot 14m) : pouce haut/bas sur une réponse (1, -1 ou 0).
func (a *App) NoterReponse(reponse string, valeur int) Reponse {
	rep := a.appeler(map[string]any{"name": "reaction", "reponse": reponse, "valeur": valeur})
	if rep == nil {
		return Reponse{Nom: "erreur", Message: "le pont ne répond pas"}
	}
	nom, _ := rep["name"].(string)
	message, _ := rep["message"].(string)
	return Reponse{Nom: nom, Message: message}
}

// RenommerSession change le titre d'une session.
func (a *App) RenommerSession(id, titre string) {
	a.envoyer(map[string]any{"name": "rename_session", "session": id, "titre": titre})
}

// SupprimerSession supprime une session (si c'était l'active, le pont en
// prépare une vierge).
func (a *App) SupprimerSession(id string) {
	a.envoyer(map[string]any{"name": "delete_session", "session": id})
}

// ── mémoire / contexte / modèles ─────────────────────────────────────────────

// ListerMemoire demande la liste des mémos ; la réponse pont:ok {items}
// (corrélée par id) arrive en relais direct au frontend.
func (a *App) ListerMemoire() {
	a.envoyer(map[string]any{"name": "memory_list"})
}

// Memoriser ajoute un mémo (réponse pont:ok {ajoute}).
func (a *App) Memoriser(texte string) {
	a.envoyer(map[string]any{"name": "memory_add", "texte": texte})
}

// Oublier supprime le mémo n (1-based). n non numérique : commande non envoyée
// (le champ numero du protocole est un int) — pas de réponse d'erreur en
// retour, l'UI valide le n saisi (comme l'invite /oublier du CLI).
func (a *App) Oublier(n string) {
	numero, err := strconv.Atoi(n)
	if err != nil {
		return
	}
	a.envoyer(map[string]any{"name": "memory_delete", "numero": numero})
}

// ContexteInfo demande l'état du contexte (réponse pont:ok {utilise, fenetre,
// pourcentage, modele, plafond, seuil, tokens_systeme}).
func (a *App) ContexteInfo() {
	a.envoyer(map[string]any{"name": "context_info"})
}

// Compacter force le compactage du contexte (réponse pont:ok {compacte}).
func (a *App) Compacter() {
	a.envoyer(map[string]any{"name": "compact"})
}

// ListerModeles demande la liste des modèles (commande list_models du pont,
// Task 5-fix2) : réponse pont:ok {modeles: [{label, fournisseur, prioritaire}]}
// corrélée par id, lecture pure (set_model est la seule commande qui
// réordonne). Sans authentification, la réponse est pont:erreur — signalée au
// frontend par le relais.
func (a *App) ListerModeles() {
	a.envoyer(map[string]any{"name": "list_models"})
}

// ChoisirModele passe le slot index en priorité (sémantique /modeles du CLI ;
// réponse pont:ok {modele}).
func (a *App) ChoisirModele(index int) {
	a.envoyer(map[string]any{"name": "set_model", "index": index})
}

// SessionReglages : instructions et longueur des réponses pour la discussion
// ouverte seulement (réponse pont:ok {reglages_session}, valeurs validées).
func (a *App) SessionReglages(reglages map[string]any) {
	a.envoyer(map[string]any{"name": "session_reglages", "reglages": reglages})
}

// ListerCompetences demande la liste réelle des skills (commande skills_list,
// réponse pont:ok {competences: [{nom, description}]}).
func (a *App) ListerCompetences() {
	a.envoyer(map[string]any{"name": "skills_list"})
}

// ListerDepenses demande le suivi local des coûts (commande depenses, lot 3 ;
// réponse pont:ok {total, session}).
func (a *App) ListerDepenses() {
	a.envoyer(map[string]any{"name": "depenses"})
}

// CoffreStatut demande si le coffre est configuré (commande coffre_statut,
// lot 3 ; réponse pont:ok {configure} — jamais les clés).
func (a *App) CoffreStatut() {
	a.envoyer(map[string]any{"name": "coffre_statut"})
}

// CreerCoffre envoie coffre_creer {password, app_password, cles} (premier
// lancement portable, Task 4) avec la même fenêtre de démarrage lent
// qu'Authentifier. Le mot de passe N'EST PAS retenu : l'écran enchaîne avec
// Authentifier (chemin éprouvé, §7.6).
func (a *App) CreerCoffre(motDePasse, motDePasseApp string, cles map[string]string) Reponse {
	rep := a.reessayer(map[string]any{
		"name": "coffre_creer", "password": motDePasse,
		"app_password": motDePasseApp, "cles": cles,
	})
	if rep == nil {
		return Reponse{
			Nom:     "erreur",
			Message: fmt.Sprintf("le pont ne répond pas encore (démarrage en cours ?) — %d tentatives sans réponse.", a.essaisAuth),
		}
	}
	nom, _ := rep["name"].(string)
	message, _ := rep["message"].(string)
	return Reponse{Nom: nom, Message: message}
}

// CoffreExiste : le coffre est-il configuré ? Requête corrélée coffre_statut
// pour le routage premier lancement — avec la même fenêtre de démarrage lent
// que Authentifier/CreerCoffre (un tir unique trancherait « pas de coffre » à
// tort quand le pont met > delaiAppel à se lever, constaté réel > 10 s).
// Pont muet ou en erreur → erreur, jamais « pas de coffre » : sinon l'app
// redemande les clés API et le mot de passe alors que le coffre est intact.
func (a *App) CoffreExiste() (bool, error) {
	rep := a.reessayer(map[string]any{"name": "coffre_statut"})
	if rep == nil {
		return false, errors.New("pont injoignable : coffre non vérifié")
	}
	configure, connu := rep["configure"].(bool)
	if nom, _ := rep["name"].(string); nom != "ok" || !connu {
		return false, errors.New("statut du coffre indisponible")
	}
	return configure, nil
}

// ListerNavigateurs demande les navigateurs lançables (commande navigateurs,
// lot 3 ; réponse pont:ok {navigateurs: [...]} — chromium toujours présent).
func (a *App) ListerNavigateurs() {
	a.envoyer(map[string]any{"name": "navigateurs"})
}

// BrowseStatut demande l'état du vrai navigateur (commande browse_statut,
// phase 2 ; réponse pont:ok {installe, relais, navigateurs} — binaire `browse`
// présent ? relais 127.0.0.1:19988 joignable ? extension appairée ?).
func (a *App) BrowseStatut() {
	a.envoyer(map[string]any{"name": "browse_statut"})
}

// CompterMemos demande le nombre de souvenirs d'une session (commande
// memory_count, garde-fou suppression ; réponse pont:ok {session, nombre}).
func (a *App) CompterMemos(id string) {
	a.envoyer(map[string]any{"name": "memory_count", "session": id})
}

// Autoriser répond au volet de confirmation d'écriture (lot 2, §4bis) :
// autorisation_reponse {autoriser, session, elever} — elever=true demande en
// plus le passage en Écriture/Agent. Envoi sec, la reprise du tour arrive en
// pont:tour_fin (ou pont:ligne_propre « refusée » puis tour_fin).
func (a *App) Autoriser(autoriser, session, elever, reporter bool) {
	a.fermerAccord()
	a.envoyer(map[string]any{
		"name":      "autorisation_reponse",
		"autoriser": autoriser, "session": session, "elever": elever,
		"reporter": reporter,
	})
}

// ReprendreEtape relance une étape mise de côté (lot 19-5).
func (a *App) ReprendreEtape(id string) {
	a.envoyer(map[string]any{"name": "reprendre_etape", "id": id})
}

// RechercheSpontaneeRefuser retire une carte et son sujet (lot 19-5).
func (a *App) RechercheSpontaneeRefuser(id string) {
	a.envoyer(map[string]any{"name": "recherche_spontanee_refuser", "id": id})
}

// ── tâches + résumé du matin (lot 9) ─────────────────────────────────────────
// Envois secs : la liste à jour revient en pont:ok {taches}.

// ListerTaches demande la liste des tâches.
func (a *App) ListerTaches() {
	a.envoyer(map[string]any{"name": "taches_lister"})
}

// AjouterTache ajoute une tâche (clic de l'utilisateur, jamais l'agent seul).
func (a *App) AjouterTache(texte string) {
	a.envoyer(map[string]any{"name": "tache_ajouter", "texte": texte})
}

// BasculerTache coche/décoche une tâche.
func (a *App) BasculerTache(id string) {
	a.envoyer(map[string]any{"name": "tache_basculer", "tache": id})
}

// SupprimerTache retire une tâche.
func (a *App) SupprimerTache(id string) {
	a.envoyer(map[string]any{"name": "tache_supprimer", "tache": id})
}

// LancerResumeMatin : bouton « Faire le résumé maintenant » (ignore
// l'heure et le « déjà fait aujourd'hui »).
func (a *App) LancerResumeMatin() {
	a.envoyer(map[string]any{"name": "resume_matin_lancer"})
}

// LireResume : lecture seule d'un résumé du matin (page Résumés du matin).
// La réponse arrive en pont:ok {resume_page}, sans changer la session active.
func (a *App) LireResume(id string) {
	a.envoyer(map[string]any{"name": "resume_lire", "session": id})
}

// ── corpus de documents (lot 11) ─────────────────────────────────────────────
// Envois secs : réponses en pont:ok {corpus} / {corpus_resultats}, fin
// d'indexation en pont:corpus_indexe.

// CorpusStatut demande l'état de l'index.
func (a *App) CorpusStatut() {
	a.envoyer(map[string]any{"name": "corpus_statut"})
}

// CorpusIndexer : indexation incrémentale après écriture/retrait d'un
// article lu (ne relit pas tout le corpus).
func (a *App) CorpusIndexer() {
	a.envoyer(map[string]any{"name": "corpus_indexer"})
}

// CorpusReindexer relit tout le dossier (bouton Réindexer).
func (a *App) CorpusReindexer() {
	a.envoyer(map[string]any{"name": "corpus_reindexer"})
}

// CorpusChercher : zone « Tester une recherche » du volet. dossier = nom de
// sous-dossier ("" = Tous).
func (a *App) CorpusChercher(question string, dossier string) {
	a.envoyer(map[string]any{"name": "corpus_chercher", "question": question, "dossier": dossier})
}

// OuvrirDossierCorpus : bouton « Ouvrir le dossier » — explorer.exe sur le
// chemin actif, vérifié (existe et c'est un dossier), sans shell.
func (a *App) OuvrirDossierCorpus(chemin string) Resultat {
	info, err := os.Stat(chemin)
	if err != nil || !info.IsDir() {
		return Resultat{Erreur: "dossier introuvable : " + chemin}
	}
	ouvrir := a.ouvrirExplorateur
	if ouvrir == nil {
		ouvrir = ouvrirExplorateurPlateforme
	}
	if err := ouvrir(chemin); err != nil {
		return Resultat{Erreur: "ouverture du dossier : " + err.Error()}
	}
	return Resultat{Valeur: chemin}
}

// ChoisirDossierCorpus ouvre le sélecteur de dossier Windows et rend le
// chemin choisi ("" si annulé). L'écran l'enregistre ensuite (settings_set).
func (a *App) ChoisirDossierCorpus() Resultat {
	if a.dialogueDossier == nil {
		return Resultat{Erreur: "sélecteur de dossier indisponible"}
	}
	dossier, err := a.dialogueDossier()
	if err != nil {
		return Resultat{Erreur: "sélecteur de dossier : " + err.Error()}
	}
	return Resultat{Valeur: dossier}
}

// Cache des recherches (lot 14) : statut et vidage passent par le pont
// (dossier connu de lui seul) ; le choix de dossier réutilise le sélecteur.
func (a *App) CacheStatut() {
	a.envoyer(map[string]any{"name": "cache_statut"})
}
func (a *App) CacheVider() {
	a.envoyer(map[string]any{"name": "cache_vider"})
}

// OuvrirLien : lien cliqué (markdown des réponses, cartes sources) →
// navigateur par défaut, jamais dans la WebView (elle quitterait MarexGen).
// Schémas acceptés : https et http ; tout le reste est ignoré.
func (a *App) OuvrirLien(url string) {
	if !strings.HasPrefix(url, "https://") && !strings.HasPrefix(url, "http://") {
		return
	}
	if a.ouvrirLien != nil {
		a.ouvrirLien(url)
	}
}

// Resultat : valeur texte ou erreur (bindings à retour simple).
type Resultat struct {
	Valeur string `json:"valeur,omitempty"`
	Erreur string `json:"erreur,omitempty"`
}

// ── paramètres (settings_get / settings_set) ─────────────────────────────────

// ParametresLire lit les paramètres persistés (réponse corrélée
// pont:ok {parametres}). nil si le pont ne répond pas ou répond erreur :
// l'UI garde alors son amorçage local au lieu de traiter des défauts
// fabriqués comme une vérité.
func (a *App) ParametresLire() *Parametres {
	rep := a.appeler(map[string]any{"name": "settings_get"})
	if rep == nil {
		return nil
	}
	if nom, _ := rep["name"].(string); nom != "ok" {
		return nil
	}
	p := parametresDepuis(rep["parametres"])
	// Lot 19-51 : textes d'origine des agents, à côté des paramètres.
	if brut, ok := rep["agents_defauts"].(map[string]any); ok {
		p.AgentsDefauts = brut
	}
	if brut, ok := rep["agents_limites"].(map[string]any); ok {
		p.AgentsLimites = brut
	}
	if brut, ok := rep["agents_monnaies"].([]any); ok {
		for _, item := range brut {
			if nom, ok := item.(string); ok && nom != "" {
				p.AgentsMonnaies = append(p.AgentsMonnaies, nom)
			}
		}
	}
	a.definirDirectActif(p.NavigateurDirect)
	return &p
}

// parametresDepuis : conversion tolérante de la carte JSON du pont (types
// absents ou inattendus → défauts champ par champ).
func parametresDepuis(brut any) Parametres {
	p := parametresDefaut()
	d, _ := brut.(map[string]any)
	if d == nil {
		return p
	}
	if v, ok := d["theme"].(string); ok && v != "" {
		p.Theme = v
	}
	if v, ok := d["palette"].(string); ok && v != "" {
		p.Palette = v
	}
	if v, ok := d["modele_prioritaire"].(string); ok {
		p.ModelePrioritaire = v
	}
	if v, ok := d["web_defaut"].(bool); ok {
		p.WebDefaut = v
	}
	if v, ok := d["mode_agent"].(string); ok && v != "" {
		p.ModeAgent = v
	}
	if v, ok := d["permission"].(string); ok && v != "" {
		p.Permission = v
	}
	if v, ok := d["corpus_dossier"].(string); ok {
		p.CorpusDossier = v
	}
	if v, ok := d["resume_matin"].(bool); ok {
		p.ResumeMatin = v
	}
	if v, ok := d["recherche_spontanee"].(bool); ok {
		p.RechercheSpontanee = v
	}
	if v, ok := d["classeur_actif"].(bool); ok {
		p.ClasseurActif = v
	}
	if v, ok := d["permission_migration"].(bool); ok {
		p.PermissionMigration = v
	}
	if v, ok := d["executions_max"].(float64); ok && v > 0 {
		p.ExecutionsMax = int(v)
	}
	if v, ok := d["duree_max_tour"].(float64); ok && v > 0 {
		p.DureeMaxTour = int(v)
	}
	if v, ok := d["lignes_apercu"].(float64); ok && v > 0 {
		p.LignesApercu = int(v)
	}
	if v, ok := d["navigateur_direct"].(bool); ok {
		p.NavigateurDirect = v
	}
	if v, ok := d["page_sans_fenetre"].(bool); ok {
		p.PageSansFenetre = v
	}
	if v, ok := d["voix_nom"].(string); ok {
		p.VoixNom = v
	}
	switch v := d["voix_vitesse"].(type) {
	case float64:
		p.VoixVitesse = v
	case int:
		p.VoixVitesse = float64(v)
	}
	if v, ok := d["voix_auto"].(bool); ok {
		p.VoixAuto = v
	}
	if v, ok := d["voix_continuer"].(bool); ok {
		p.VoixContinuer = v
	}
	if v, ok := d["collectes_actives"].(bool); ok {
		p.CollectesActives = v
	}
	if v, ok := d["meta_ouverte"].(bool); ok {
		p.MetaOuverte = v
	}
	if v, ok := d["office_fichier_ouvert"].(string); ok &&
		(v == "demander" || v == "visible" || v == "copie") {
		p.OfficeFichierOuvert = v
	}
	if v, ok := d["filee_dossier"].(string); ok {
		p.FileeDossier = v
	}
	if v, ok := d["filee_confirme"].(string); ok {
		p.FileeConfirme = v
	}
	if brut, ok := d["raisonnement"].(map[string]any); ok {
		m := map[string]bool{}
		for k, v := range brut {
			if b, ok := v.(bool); ok {
				m[k] = b
			}
		}
		p.Raisonnement = m
	}
	if brut, ok := d["skills_actifs"].([]any); ok {
		skills := make([]string, 0, len(brut))
		for _, item := range brut {
			if nom, ok := item.(string); ok && nom != "" {
				skills = append(skills, nom)
			}
		}
		p.SkillsActifs = skills
	}
	if brut, ok := d["agents"].(map[string]any); ok {
		p.Agents = brut
	}
	return p
}

// ParametresEcrire envoie settings_set {cle, valeur} (valeur JSON quelconque :
// booléen, chaîne, liste) et attend la réponse validée du pont.
func (a *App) ParametresEcrire(cle string, valeur any) Reponse {
	rep := a.appeler(map[string]any{"name": "settings_set", "cle": cle, "valeur": valeur})
	if rep == nil {
		return Reponse{Nom: "erreur", Message: "le pont ne répond pas"}
	}
	nom, _ := rep["name"].(string)
	message, _ := rep["message"].(string)
	if nom == "ok" && cle == "navigateur_direct" {
		if v, ok := rep["parametres"].(map[string]any); ok {
			if b, ok := v["navigateur_direct"].(bool); ok {
				a.definirDirectActif(b)
			} else if b, ok := valeur.(bool); ok {
				a.definirDirectActif(b)
			}
		} else if b, ok := valeur.(bool); ok {
			a.definirDirectActif(b)
		}
	}
	return Reponse{Nom: nom, Message: message}
}

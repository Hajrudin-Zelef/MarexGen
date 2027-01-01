package navigateur

import (
	"context"
	"crypto/rand"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"marexgen/win/socle"
)

const (
	defDelaiCommande        = 5 * time.Second
	defIntervalleVerif      = 2 * time.Second
	defIntervalleLecture    = 50 * time.Millisecond
	defIntervalleScreenshot = 200 * time.Millisecond
	defIntervalleMinImage   = 200 * time.Millisecond
	defDelaiSansImage       = 3 * time.Second
	defDureeRotation        = 60 * time.Second
	defDelaiDemarrage       = 10 * time.Second
	defDelaiImageFigee      = 15 * time.Second
	defDelaiRetourVideo     = 10 * time.Second
	delaiRechercheFichier   = 500 * time.Millisecond
	retoursVideoMax         = 3
	messagePause            = "Pause : à toi de jouer dans Chrome"
)

// Gestionnaire : état du navigateur direct pour un tour (côté app Go).
// Toutes les commandes browse de l'app sont exécutées par la goroutine de la
// session courante (une seule à la fois) ; la lecture des événements du pont
// ne fait que mettre à jour l'état et réveiller la goroutine — elle n'attend
// jamais l'écran.
type Gestionnaire struct {
	opts Options

	mu        sync.Mutex
	tourActif bool
	suspendu  bool
	debutTour time.Time
	ids       map[string]bool
	pause     bool
	pausePos  int
	// blocPauseClos : le bloc de code du handoff est terminé
	blocPauseClos bool
	// vuBrowse : SAM a déjà cité browse (sa fonction Python reste définie)
	vuBrowse    bool
	repliForce  bool
	vuRecording bool
	ecranCoupe  bool
	session     *Session
	pos         int
	queue       string
	queueSortie string
	sortieListe bool // sortie de `browse tabs` en cours : ids ignorés

	enCours atomic.Int32
	cmdMu   sync.Mutex // une seule commande browse de l'app à la fois
}

func NouveauGestionnaire(opts Options) *Gestionnaire {
	if opts.Executeur == nil {
		opts.Executeur = &executeurCLI{chemin: "browse"}
	}
	if opts.Disponible == nil {
		opts.Disponible = func() bool {
			_, err := execLookPath("browse")
			return err == nil
		}
	}
	if opts.Actif == nil {
		opts.Actif = func() bool { return true }
	}
	if opts.DossierTemp == "" {
		opts.DossierTemp = os.TempDir()
	}
	if opts.Maintenant == nil {
		opts.Maintenant = time.Now
	}
	if opts.UUID == nil {
		opts.UUID = nouvelUUID
	}
	if opts.SupprimerFichier == nil {
		opts.SupprimerFichier = os.Remove
	}
	if opts.DelaiCommande <= 0 {
		opts.DelaiCommande = defDelaiCommande
	}
	if opts.IntervalleVerif <= 0 {
		opts.IntervalleVerif = defIntervalleVerif
	}
	if opts.IntervalleLecture <= 0 {
		opts.IntervalleLecture = defIntervalleLecture
	}
	if opts.IntervalleScreenshot <= 0 {
		opts.IntervalleScreenshot = defIntervalleScreenshot
	}
	if opts.IntervalleMinImage <= 0 {
		opts.IntervalleMinImage = defIntervalleMinImage
	}
	if opts.DelaiSansImage <= 0 {
		opts.DelaiSansImage = defDelaiSansImage
	}
	if opts.DureeRotation <= 0 {
		opts.DureeRotation = defDureeRotation
	}
	if opts.DelaiDemarrage <= 0 {
		opts.DelaiDemarrage = defDelaiDemarrage
	}
	if opts.DelaiImageFigee <= 0 {
		opts.DelaiImageFigee = defDelaiImageFigee
	}
	if opts.DelaiRetourVideo <= 0 {
		opts.DelaiRetourVideo = defDelaiRetourVideo
	}
	return &Gestionnaire{opts: opts, ids: map[string]bool{}}
}

func execLookPath(nom string) (string, error) {
	return execLookPathPlateforme(nom)
}

func nouvelUUID() string {
	var b [16]byte
	if _, err := rand.Read(b[:]); err != nil {
		return fmt.Sprintf("%d", time.Now().UnixNano())
	}
	return hex.EncodeToString(b[:])
}

func (g *Gestionnaire) executer(ctx context.Context, args ...string) (string, error) {
	g.cmdMu.Lock()
	defer g.cmdMu.Unlock()
	return g.opts.Executeur.Executer(ctx, args...)
}

func (g *Gestionnaire) emettre(ev Evenement) {
	if g.opts.Emettre != nil {
		g.opts.Emettre(ev)
	}
}

// emettreActif : émission d'une image/état actif sous verrou, sauf si la pause
// handoff a été posée entre-temps (la dernière image doit rester effacée).
// Session remplacée ou terminée : rien ne part (jamais d'image après « fin »).
func (g *Gestionnaire) emettreActif(s *Session, ev Evenement) {
	g.mu.Lock()
	defer g.mu.Unlock()
	if g.pause || !g.tourActif || g.session != s {
		return
	}
	if g.opts.Emettre != nil {
		g.opts.Emettre(ev)
	}
}

func (g *Gestionnaire) journal(ligne string) {
	if g.opts.Journal != nil {
		g.opts.Journal(ligne)
	}
}

// DefinirJournal remplace la destination du bilan par tour (pont.log en prod).
func (g *Gestionnaire) DefinirJournal(f func(string)) {
	g.mu.Lock()
	g.opts.Journal = f
	g.mu.Unlock()
}

// DebutTour : nouveau tour — oublie l'état du précédent (ids connus, pause,
// repli, coupure) et remet le début du tour à maintenant.
func (g *Gestionnaire) DebutTour() {
	g.mu.Lock()
	g.tourActif = true
	g.suspendu = false
	g.debutTour = g.opts.Maintenant()
	g.ids = map[string]bool{}
	g.pause = false
	g.pausePos = -1
	g.blocPauseClos = false
	g.repliForce = false
	g.vuRecording = false
	g.ecranCoupe = false
	g.pos = 0
	g.queue = ""
	g.queueSortie = ""
	g.sortieListe = false
	g.mu.Unlock()
}

// blocClosApres : le bloc de code se ferme-t-il après `pos` dans ce texte ? Si
// oui, `pos` avance jusqu'à cette fermeture.
func blocClosApres(texte string, base int, pos *int) bool {
	debut := max(*pos-base, 0)
	i := strings.Index(texte[debut:], "```")
	if i < 0 {
		return false
	}
	*pos = base + debut + i
	return true
}

func derniersOctets(s string, n int) string {
	if len(s) <= n {
		return s
	}
	return s[len(s)-n:]
}

// Texte : observe le flux de texte de SAM (texte_delta, code compris). Détecte
// la première étape browse, les ids --tab, « browse handoff » (pause avant
// exécution) et « browse recording » (priorité à l'enregistrement de SAM).
// Non bloquant : aucune commande browse n'est lancée ici.
func (g *Gestionnaire) Texte(texte string) {
	if texte == "" {
		return
	}
	g.mu.Lock()
	if !g.tourActif || g.suspendu || g.opts.Actif == nil || !g.opts.Actif() {
		g.mu.Unlock()
		return
	}
	base := g.pos - len(g.queue)
	combine := g.queue + texte
	g.pos += len(texte)
	// Queue du texte CUMULÉ : une commande coupée en trois morceaux ou plus
	// (flux par petits bouts) doit rester reconnaissable.
	g.queue = derniersOctets(combine, 128)

	if !g.vuBrowse && reMotBrowse.MatchString(combine) {
		g.vuBrowse = true // gardé d'un tour à l'autre, comme la fonction de SAM
	}
	// La pause ne se lève qu'au bloc de code SUIVANT : dans le même bloc, la
	// commande d'après est écrite avant que l'utilisateur ait fini.
	if g.pause && !g.blocPauseClos {
		g.blocPauseClos = blocClosApres(combine, base, &g.pausePos)
	}

	for id := range IDsDepuisCode(combine) {
		g.ids[id] = true
	}

	nouveaux := make([]occurrenceBrowse, 0, 4)
	for _, occ := range commandesBrowse(combine, g.vuBrowse) {
		debutAbs := base + occ.pos
		// déjà traitée si elle finit entièrement dans l'ancienne queue
		if base+occ.fin > g.pos-len(texte) {
			nouveaux = append(nouveaux, occurrenceBrowse{pos: debutAbs, cmd: occ.cmd})
		}
	}

	if len(nouveaux) > 0 {
		g.sortieListe = false // nouvelle commande : sa sortie peut porter un id
		g.queueSortie = ""
	}

	startDetected := false
	pauseTriggered := false
	repliTriggered := false
	for _, occ := range nouveaux {
		startDetected = true
		if occ.cmd == "handoff" {
			// Aussi pour un second handoff pendant la pause : elle repart de là.
			pauseTriggered = pauseTriggered || !g.pause
			g.pause = true
			g.pausePos = occ.pos
			g.blocPauseClos = blocClosApres(combine, base, &g.pausePos)
			continue
		}
		if occ.cmd == "recording" && !g.vuRecording {
			g.vuRecording = true
			g.repliForce = true
			repliTriggered = true
		}
		if g.pause && g.blocPauseClos && occ.pos > g.pausePos {
			g.pause = false
		}
	}

	startNeeded := startDetected && g.session == nil && !g.ecranCoupe && !g.suspendu &&
		g.opts.Disponible != nil && g.opts.Disponible()
	// Si pauseTriggered et startNeeded, la session démarre déjà en pause.
	// Enregistrement de SAM seul dans un texte sans commande reconnue ? la
	// regex browse couvre recording, donc startDetected est vrai.
	var session *Session
	if startNeeded {
		session = g.creerSessionLocked()
	} else {
		session = g.session
	}
	if pauseTriggered {
		// Effacement immédiat de la dernière image, sous verrou : aucun actif
		// ne peut s'émettre après la pause.
		if g.opts.Emettre != nil {
			g.opts.Emettre(Evenement{Etat: "pause", Message: messagePause})
		}
	}
	g.mu.Unlock()

	if startNeeded && session != nil {
		go socle.Proteger("navigateur en direct", session.derouler)
	}
	if pauseTriggered && session != nil {
		session.interrompreCommande()
		session.reveiller()
	}
	if repliTriggered && session != nil {
		session.interrompreCommande()
		session.reveiller()
	}
	if !startNeeded && startDetected && session != nil {
		session.reveiller() // onglet peut-être changé : vérifier sans attendre 2 s
	}
}

// Sortie : observe les sorties de commandes de SAM (exec_output / ligne) pour
// les ids rendus par browse navigate (« tab »: <id>).
func (g *Gestionnaire) Sortie(texte string) {
	if texte == "" {
		return
	}
	g.mu.Lock()
	if !g.tourActif {
		g.mu.Unlock()
		return
	}
	combine := g.queueSortie + texte
	g.queueSortie = derniersOctets(combine, 256)
	// La liste des onglets arrive souvent ligne par ligne : tout ce qui suit
	// `"tabs"` est ignoré jusqu'à la prochaine commande browse, sinon des
	// onglets prêtés par l'utilisateur deviendraient éligibles.
	if strings.Contains(combine, `"tabs"`) {
		g.sortieListe = true
	}
	if g.sortieListe {
		g.mu.Unlock()
		return
	}
	ajout := false
	for id := range IDsDepuisSortie(combine) {
		if !g.ids[id] {
			g.ids[id] = true
			ajout = true
		}
	}
	session := g.session
	g.mu.Unlock()
	if ajout && session != nil {
		session.reveiller()
	}
}

// FinTour : fin normale du tour — arrête la capture (cancel) et efface l'écran.
func (g *Gestionnaire) FinTour(cause string) {
	g.arreterSession(cause, false)
	g.mu.Lock()
	g.tourActif = false
	g.mu.Unlock()
}

// Arreter : bouton Arrêter — l'écran disparaît immédiatement, l'annulation de
// l'enregistrement et l'arrêt de la commande en cours se font en arrière-plan
// (jamais d'attente du verrou ni de la capture lente).
func (g *Gestionnaire) Arreter(cause string) {
	g.arreterSession(cause, true)
}

// Masquer : bloc Masquer (pour ce tour) — capture arrêtée pour le reste du tour.
func (g *Gestionnaire) Masquer() {
	g.arreterSession("masqué", true)
}

// Suspendre : fenêtre cachée ou fermeture — capture arrêtée.
func (g *Gestionnaire) Suspendre(cause string) {
	g.arreterSession(cause, true)
}

func (g *Gestionnaire) arreterSession(cause string, empecherReprise bool) {
	g.mu.Lock()
	session := g.session
	g.session = nil
	if empecherReprise {
		g.suspendu = true
	}
	tourActif := g.tourActif
	g.mu.Unlock()
	if session != nil {
		session.arreter(cause)
		g.emettre(Evenement{Etat: "fin"})
		return
	}
	if empecherReprise && tourActif {
		g.emettre(Evenement{Etat: "fin"})
	}
}

func (g *Gestionnaire) creerSessionLocked() *Session {
	ctx, cancel := context.WithCancel(context.Background())
	s := &Session{
		g:         g,
		opts:      g.opts,
		ctx:       ctx,
		cancel:    cancel,
		reveil:    make(chan struct{}, 1),
		debutTour: g.debutTour,
		debut:     time.Now(),
	}
	g.session = s
	g.enCours.Add(1)
	return s
}

func (g *Gestionnaire) finSession(s *Session, coupe bool) {
	g.mu.Lock()
	if g.session == s {
		g.session = nil
	}
	if coupe {
		g.ecranCoupe = true
	}
	g.mu.Unlock()
	g.enCours.Add(-1)
}

// Attendre : attend la fin de toutes les goroutines de capture (test).
func (g *Gestionnaire) Attendre(delai time.Duration) bool {
	fin := time.Now().Add(delai)
	for time.Now().Before(fin) {
		if g.enCours.Load() == 0 {
			return true
		}
		time.Sleep(time.Millisecond)
	}
	return g.enCours.Load() == 0
}

// ETAT DE CAPTURE (lu par la goroutine de session)
type etatCapture struct {
	ids        map[string]bool
	pause      bool
	repliForce bool
}

func (g *Gestionnaire) etat() etatCapture {
	g.mu.Lock()
	defer g.mu.Unlock()
	ids := make(map[string]bool, len(g.ids))
	for k, v := range g.ids {
		ids[k] = v
	}
	return etatCapture{ids: ids, pause: g.pause, repliForce: g.repliForce}
}

// NettoyerAuDemarrage : après un plantage, arrête l'enregistrement mxlive-*
// resté actif (browse recording <tab> cancel sur chaque onglet listé) PUIS
// supprime uniquement les fichiers mxlive-* / .mxlive-* du dossier temp.
// Fichier verrouillé = ignoré sans erreur, réessayé au lancement suivant.
func (g *Gestionnaire) NettoyerAuDemarrage() {
	dir := g.opts.DossierTemp
	entrees, err := os.ReadDir(dir)
	if err != nil {
		return
	}
	var restes []string
	for _, e := range entrees {
		if e.IsDir() {
			continue
		}
		nom := e.Name()
		if estFichierMxlive(nom) {
			restes = append(restes, filepath.Join(dir, nom))
		}
	}
	if len(restes) == 0 {
		return
	}
	// 1. arrêter un enregistrement resté actif avant toute suppression
	if g.opts.Disponible == nil || g.opts.Disponible() {
		ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
		sortie, err := g.executer(ctx, "tabs")
		cancel()
		if err == nil {
			if onglets, e := LireOnglets(sortie); e == nil {
				for _, o := range onglets {
					cctx, ccancel := context.WithTimeout(context.Background(), 2*time.Second)
					_, _ = g.executer(cctx, "recording", o.Tab, "cancel")
					ccancel()
				}
			}
		}
	}
	// 2. supprimer (fichier verrouillé → ignoré, retenté au lancement suivant)
	for _, chemin := range restes {
		_ = g.opts.SupprimerFichier(chemin)
	}
}

func estFichierMxlive(nom string) bool {
	return strings.HasPrefix(nom, "mxlive-") || strings.HasPrefix(nom, ".mxlive-")
}

// ── session de capture (une par tour) ────────────────────────────────────────

type Session struct {
	g         *Gestionnaire
	opts      Options
	ctx       context.Context
	cancel    context.CancelFunc
	reveil    chan struct{}
	debutTour time.Time
	debut     time.Time

	mu        sync.Mutex
	arrete    bool
	cause     string
	cmdCancel context.CancelFunc
	cmdMu     sync.Mutex

	// état possédé par la goroutine derouler
	onglet         *Onglet
	mode           string // "", "video", "repli"
	enregistrement bool
	chemin         string
	base           string
	partial        string
	offset         int64
	extracteur     ExtracteurJPEG
	pendant        []byte
	dernierEnvoi   time.Time
	derniereImage  time.Time
	premiereImage  time.Time
	debutOnglet    time.Time // premier onglet suivi (mesure du délai)
	imagesVideo    int
	imagesSecours  int
	causeSecours   string // jamais d'adresse, de titre ni de message brut
}

func (s *Session) reveiller() {
	select {
	case s.reveil <- struct{}{}:
	default:
	}
}

func (s *Session) arreter(cause string) {
	s.mu.Lock()
	if !s.arrete {
		s.arrete = true
		s.cause = cause
	}
	s.mu.Unlock()
	s.cancel()
}

func (s *Session) causeLue() string {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.cause
}

func (s *Session) interrompreCommande() {
	s.cmdMu.Lock()
	cancel := s.cmdCancel
	s.cmdMu.Unlock()
	if cancel != nil {
		cancel()
	}
}

func (s *Session) commande(args ...string) (string, error) {
	ctx, cancel := context.WithTimeout(s.ctx, s.opts.DelaiCommande)
	s.cmdMu.Lock()
	s.cmdCancel = cancel
	s.cmdMu.Unlock()
	defer func() {
		s.cmdMu.Lock()
		if s.cmdCancel != nil {
			s.cmdCancel = nil
		}
		s.cmdMu.Unlock()
		cancel()
	}()
	return s.g.executer(ctx, args...)
}

func (s *Session) commandeFond(args ...string) error {
	return s.commandeDelai(s.opts.DelaiCommande, args...)
}

func (s *Session) commandeDelai(delai time.Duration, args ...string) error {
	ctx, cancel := context.WithTimeout(context.Background(), delai)
	defer cancel()
	_, err := s.g.executer(ctx, args...)
	return err
}

func (s *Session) emettre(ev Evenement) {
	if s.ctx.Err() != nil {
		return
	}
	if ev.Etat == "actif" {
		s.g.emettreActif(s, ev)
		return
	}
	s.g.emettre(ev)
}

func (s *Session) dataURL(img []byte) string {
	return "data:image/jpeg;base64," + base64.StdEncoding.EncodeToString(img)
}

func (s *Session) imagesEnAttente() {
	if len(s.pendant) == 0 || s.onglet == nil {
		return
	}
	if s.g.etat().pause {
		s.pendant = nil
		return
	}
	if time.Since(s.dernierEnvoi) < s.opts.IntervalleMinImage {
		return
	}
	if s.premiereImage.IsZero() {
		s.premiereImage = time.Now()
	}
	if s.mode == "repli" {
		s.imagesSecours++
	} else {
		s.imagesVideo++
	}
	s.dernierEnvoi = time.Now()
	img := s.pendant
	s.pendant = nil
	s.emettre(Evenement{
		Etat:    "actif",
		Titre:   s.onglet.Nom(),
		Domaine: DomaineDe(s.onglet.URL),
		Image:   s.dataURL(img),
	})
}

func (s *Session) proposerImage(img []byte) {
	if len(img) == 0 {
		return
	}
	// Une seule image en attente : la nouvelle remplace l'ancienne.
	s.pendant = append(s.pendant[:0], img...)
	s.derniereImage = time.Now()
	s.imagesEnAttente()
}

// demarrerEnregistrement et annulerEnregistrement ne sont jamais interrompus
// en vol (délai max seulement) : un `start` coupé laisserait un enregistrement
// actif dans Chrome sans que l'app le sache.
func (s *Session) demarrerEnregistrement(tab string) error {
	err := s.commandeDelai(s.opts.DelaiDemarrage, "recording", tab, "start", "--path", s.chemin,
		"--frameRate", "10", "--quality", "50")
	if err != nil {
		// Notre fichier existe : `start` a pris effet malgré l'erreur (délai
		// dépassé). Sinon c'est l'enregistrement de SAM : ne pas y toucher.
		if part, perr := s.trouverPartiel(); perr != nil || part == "" {
			return err
		}
	}
	s.enregistrement = true
	return nil
}

// annulerEnregistrement : cancel de NOTRE enregistrement uniquement.
func (s *Session) annulerEnregistrement(tab string) {
	if !s.enregistrement {
		return
	}
	s.enregistrement = false
	if s.commandeFond("recording", tab, "cancel") != nil {
		_ = s.commandeFond("recording", tab, "cancel") // un seul nouvel essai
	}
	s.nettoyerFichier()
}

func (s *Session) nettoyerFichier() {
	if s.chemin != "" {
		_ = os.Remove(s.chemin)
	}
	if s.base != "" {
		prefix := "." + s.base + ".partial-"
		if entrees, err := os.ReadDir(s.opts.DossierTemp); err == nil {
			for _, e := range entrees {
				if !e.IsDir() && strings.HasPrefix(e.Name(), prefix) {
					_ = os.Remove(filepath.Join(s.opts.DossierTemp, e.Name()))
				}
			}
		}
	}
}

func (s *Session) derouler() {
	coupe := false
	cause := ""
	defer func() {
		if cause == "" {
			cause = s.causeLue()
		}
		if cause == "" {
			cause = "fin"
		}
		// cancel garanti à la fin, même après annulation du contexte.
		if s.enregistrement && s.onglet != nil {
			s.annulerEnregistrement(s.onglet.Tab)
		}
		modeLog := s.mode
		if modeLog == "" {
			modeLog = "aucun"
		}
		delai := "-"
		if !s.premiereImage.IsZero() {
			delai = fmt.Sprintf("%d ms après l'onglet (%d ms en tout)",
				s.premiereImage.Sub(s.debutOnglet).Milliseconds(),
				s.premiereImage.Sub(s.debut).Milliseconds())
		}
		secours := ""
		if s.causeSecours != "" {
			secours = " · secours : " + s.causeSecours
		}
		s.g.journal(fmt.Sprintf("navigateur direct : 1re image %s · %d images vidéo, %d secours en %d s · mode %s%s · arrêt %s",
			delai, s.imagesVideo, s.imagesSecours, int(time.Since(s.debut).Seconds()), modeLog, secours, cause))
		s.g.finSession(s, coupe)
	}()

	fin := func(c string, ecranCoupe bool) {
		cause = c
		coupe = ecranCoupe
		if ecranCoupe {
			s.emettre(Evenement{Etat: "fin"})
		}
	}

	// vérifier pause/état à chaque tick
	ticker := time.NewTicker(s.opts.IntervalleLecture)
	defer ticker.Stop()

	var onglet *Onglet
	var derniereVerif time.Time
	verifier := true
	var debutVideo, dernieresDonnees, debutSecours time.Time
	var imageRecue bool // au moins une image depuis ce `recording start`
	var retoursVideo int
	secours := func(raison string) {
		s.mode = "repli"
		s.causeSecours = raison
		s.pendant = nil
		s.extracteur = ExtracteurJPEG{}
		s.partial = ""
		s.offset = 0
		debutSecours = time.Now()
	}
	var dernierEssaiScreenshot time.Time
	var echecsTabs int
	var echecsScreenshot int

	for {
		if s.ctx.Err() != nil {
			cause = s.causeLue()
			if cause == "" {
				cause = "arrêt"
			}
			return
		}
		etat := s.g.etat()

		if etat.pause {
			if s.enregistrement && onglet != nil {
				s.annulerEnregistrement(onglet.Tab)
			}
			s.onglet = nil
			s.mode = ""
			s.pendant = nil
			s.extracteur = ExtracteurJPEG{}
			s.chemin = ""
			s.base = ""
			s.partial = ""
			s.offset = 0
			onglet = nil
			verifier = true
			echecsTabs = 0
			echecsScreenshot = 0
			select {
			case <-s.ctx.Done():
				cause = s.causeLue()
				if cause == "" {
					cause = "arrêt"
				}
				return
			case <-s.reveil:
			case <-ticker.C:
			}
			continue
		}

		// Sans onglet : même rythme de 2 s (jamais de boucle serrée de
		// processus), mais vérification immédiate dès que SAM agit.
		if verifier || time.Since(derniereVerif) >= s.opts.IntervalleVerif {
			verifier = false
			sortie, err := s.commande("tabs")
			if s.ctx.Err() != nil {
				cause = s.causeLue()
				if cause == "" {
					cause = "arrêt"
				}
				return
			}
			var choix *Onglet
			if err != nil {
				echecsTabs++
				if echecsTabs >= 3 {
					fin("tabs illisible", true)
					return
				}
			} else {
				onglets, perr := LireOnglets(sortie)
				if perr != nil {
					echecsTabs++
					if echecsTabs >= 3 {
						fin("réponse illisible", true)
						return
					}
				} else {
					echecsTabs = 0
					var courant *Onglet
					if onglet != nil {
						c := *onglet
						courant = &c
					}
					choix = ChoisirOnglet(onglets, etat.ids, s.debutTour, courant)
				}
			}
			derniereVerif = time.Now()
			if choix == nil {
				if onglet != nil {
					s.annulerEnregistrement(onglet.Tab)
					onglet = nil
					s.onglet = nil
					s.mode = ""
					s.pendant = nil
					s.emettre(Evenement{Etat: "fin"})
				}
			} else if onglet == nil || choix.Tab != onglet.Tab {
				if onglet != nil {
					s.annulerEnregistrement(onglet.Tab)
				}
				onglet = choix
				s.onglet = choix
				if s.debutOnglet.IsZero() {
					s.debutOnglet = time.Now()
				}
				s.mode = ""
				s.pendant = nil
				s.extracteur = ExtracteurJPEG{}
				s.chemin = ""
				s.base = ""
				s.partial = ""
				s.offset = 0
				// en-tête (sans image) : titre + domaine de la page suivie
				s.emettre(Evenement{
					Etat:    "actif",
					Titre:   choix.Nom(),
					Domaine: DomaineDe(choix.URL),
					Image:   "",
				})
			} else {
				// même onglet : rafraîchir titre/domaine
				onglet = choix
				s.onglet = choix
			}
		}

		if s.ctx.Err() != nil {
			cause = s.causeLue()
			if cause == "" {
				cause = "arrêt"
			}
			return
		}
		if s.g.etat().pause {
			continue
		}
		if onglet == nil {
			select {
			case <-s.ctx.Done():
				cause = s.causeLue()
				if cause == "" {
					cause = "arrêt"
				}
				return
			case <-s.reveil:
				verifier = true
			case <-ticker.C:
			}
			continue
		}

		// Priorité : SAM contient « browse recording » → annuler NOTRE
		// enregistrement puis repli (jamais celui de SAM).
		if etat.repliForce && s.mode == "video" {
			s.annulerEnregistrement(onglet.Tab)
			s.mode = ""
			s.pendant = nil
		}

		if s.mode == "" {
			if etat.repliForce {
				secours("SAM enregistre")
			} else {
				uuid := s.opts.UUID()
				if uuid == "" {
					uuid = nouvelUUID()
				}
				s.chemin = filepath.Join(s.opts.DossierTemp, "mxlive-"+uuid+".mkv")
				s.base = filepath.Base(s.chemin)
				err := s.demarrerEnregistrement(onglet.Tab)
				if s.ctx.Err() != nil {
					cause = s.causeLue()
					if cause == "" {
						cause = "arrêt"
					}
					return
				}
				if err != nil {
					// Déjà un enregistrement (celui de SAM) ou échec : repli
					// sans jamais annuler l'enregistrement en cours.
					if errors.Is(err, context.DeadlineExceeded) {
						secours("démarrage trop long")
					} else {
						secours("démarrage refusé")
					}
				} else {
					s.mode = "video"
					imageRecue = false
					debutVideo = time.Now()
					s.derniereImage = time.Now()
					s.extracteur = ExtracteurJPEG{}
					s.partial = ""
					s.offset = 0
				}
			}
		}

		if s.g.etat().pause {
			continue
		}
		if s.mode == "video" {
			if time.Since(debutVideo) >= s.opts.DureeRotation {
				s.annulerEnregistrement(onglet.Tab)
				s.mode = ""
				s.pendant = nil
				continue
			}
			// %TEMP% peut contenir des milliers de fichiers : on ne le relit
			// que sans fichier connu ou si celui-ci ne grossit plus.
			part := s.partial
			if part == "" || time.Since(dernieresDonnees) >= delaiRechercheFichier {
				dernieresDonnees = time.Now()
				if trouve, err := s.trouverPartiel(); err == nil {
					part = trouve
				}
			}
			if part != "" {
				if part != s.partial {
					s.partial = part
					s.offset = 0
					s.extracteur = ExtracteurJPEG{}
				}
				donnees, n, lerr := lireDepuis(part, s.offset)
				if lerr == nil && n > 0 {
					s.offset += int64(n)
					dernieresDonnees = time.Now()
					if img := s.extracteur.Ajouter(donnees); img != nil {
						imageRecue = true
						s.proposerImage(img)
					}
				}
			}
			s.imagesEnAttente()
			// Une page immobile n'envoie plus d'image : ce n'est pas une panne,
			// la vidéo reste. Le secours est pour une vidéo jamais partie.
			if imageRecue && time.Since(s.derniereImage) >= s.opts.DelaiImageFigee {
				s.annulerEnregistrement(onglet.Tab)
				s.mode = ""
				continue
			}
			if !imageRecue && time.Since(s.derniereImage) >= s.opts.DelaiSansImage {
				s.annulerEnregistrement(onglet.Tab)
				secours("aucune image")
				echecsScreenshot = 0
				dernierEssaiScreenshot = time.Time{}
				continue
			}
		} else if s.mode == "repli" {
			s.imagesEnAttente()
			if !etat.repliForce && retoursVideo < retoursVideoMax && time.Since(debutSecours) >= s.opts.DelaiRetourVideo {
				retoursVideo++
				s.mode = ""
				continue
			}
			if time.Since(dernierEssaiScreenshot) >= s.opts.IntervalleScreenshot {
				dernierEssaiScreenshot = time.Now()
				// browse écrit l'image dans un fichier (--output) : le nôtre,
				// lu puis supprimé aussitôt.
				image := filepath.Join(s.opts.DossierTemp, "mxlive-"+nouvelUUID()+".jpg")
				sortie, err := s.commande("screenshot", onglet.Tab, "--format", "jpeg",
					"--quality", "50", "--output", image)
				octets, errLecture := os.ReadFile(image)
				_ = os.Remove(image)
				if s.ctx.Err() != nil {
					cause = s.causeLue()
					if cause == "" {
						cause = "arrêt"
					}
					return
				}
				if s.g.etat().pause {
					continue
				}
				var img []byte
				if errLecture == nil {
					var ex ExtracteurJPEG
					img = ex.Ajouter(octets)
				}
				if err == nil && img == nil {
					img = imageDeScreenshot(sortie, s.opts.DossierTemp)
				}
				if err != nil || len(img) == 0 {
					echecsScreenshot++
					if echecsScreenshot >= 3 {
						fin("3 échecs", true)
						return
					}
				} else {
					echecsScreenshot = 0
					s.proposerImage(img)
				}
			}
		}

		select {
		case <-s.ctx.Done():
			cause = s.causeLue()
			if cause == "" {
				cause = "arrêt"
			}
			return
		case <-s.reveil:
			verifier = true
		case <-ticker.C:
		}
	}
}

func (s *Session) trouverPartiel() (string, error) {
	entrees, err := os.ReadDir(s.opts.DossierTemp)
	if err != nil {
		return "", err
	}
	prefix := "." + s.base + ".partial-"
	var choisi string
	var choisiMod time.Time
	for _, e := range entrees {
		if e.IsDir() {
			continue
		}
		nom := e.Name()
		if strings.HasPrefix(nom, prefix) {
			mod := time.Time{}
			if inf, err := e.Info(); err == nil {
				mod = inf.ModTime()
			}
			if choisi == "" || mod.After(choisiMod) || (mod.Equal(choisiMod) && nom > choisi) {
				choisi = nom
				choisiMod = mod
			}
		}
	}
	if choisi == "" {
		if _, err := os.Stat(filepath.Join(s.opts.DossierTemp, s.base)); err == nil {
			return filepath.Join(s.opts.DossierTemp, s.base), nil
		}
		return "", errors.New("fichier partiel introuvable")
	}
	return filepath.Join(s.opts.DossierTemp, choisi), nil
}

func lireDepuis(chemin string, offset int64) ([]byte, int, error) {
	f, err := ouvrirPartage(chemin)
	if err != nil {
		return nil, 0, err
	}
	defer f.Close()
	if _, err := f.Seek(offset, io.SeekStart); err != nil {
		return nil, 0, err
	}
	donnees, err := io.ReadAll(f)
	if err != nil {
		return nil, 0, err
	}
	return donnees, len(donnees), nil
}

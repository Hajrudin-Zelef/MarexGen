package actualites

// Moteur des actualités (lot 17) : relevé des flux (6 en parallèle,
// 10 s par flux, 5 Mo, ETag/If-Modified-Since, nouvel essai espacé
// 10/30/60 min), dédoublonnage, rétention 7/30 jours, images en cache
// disque (100 Mo, plus anciennes effacées), logos des sites (30 jours),
// persistance atomique dans <données>/actualites/.
//
// Le moteur ne connaît ni l'interface ni le coffre : l'app lui donne deux
// sondes (deverrouille, fenetreCachee) et un émetteur d'événements.

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"marexgen/win/fichiers"
	"marexgen/win/socle"
	"marexgen/win/systeme"
)

const (
	fluxParalleles    = 6
	delaiFlux         = 10 * time.Second
	tailleFluxMax     = 5 << 20 // 5 Mo
	articlesParFlux   = 40
	tailleImageMax    = 3 << 20   // 3 Mo
	taillePageOgMax   = 2 << 20   // 2 Mo lus au plus
	cacheImagesMax    = 100 << 20 // 100 Mo
	tailleLogoMax     = 200 << 10 // 200 Ko
	intervalleVisible = 10 * time.Minute
	intervalleCachee  = 30 * time.Minute
	actualiserMin     = 30 * time.Second // bouton Actualiser : 1 fois / 30 s
	prefetchImages    = 80               // images des articles les plus récents
)

// fichierEtat : tout l'état persisté (actualites/etat.json).
type fichierEtat struct {
	Actif    bool            `json:"actif"`
	Sources  []Source        `json:"sources"`
	Articles []Article       `json:"articles"`
	Ouverts  map[string]bool `json:"ouverts,omitempty"`
	Masques  map[string]bool `json:"masques,omitempty"`
	// DatesSansDate : date de première vue des articles sans date, par
	// adresse normalisée, tant qu'ils restent dans leur flux
	// (correction 15).
	DatesSansDate map[string]dateSansDate `json:"datesSansDate,omitempty"`
	Nouveautes    int                     `json:"nouveautes"`
	DernierReleve time.Time               `json:"dernierReleve,omitempty"`
}

type dateSansDate struct {
	Date      time.Time `json:"date"`
	DernierVu time.Time `json:"dernierVu"`
	SourceID  string    `json:"sourceId"`
}

// Moteur : voir l'en-tête du fichier. Zéro valeur inutilisable :
// NouveauMoteur.
type Moteur struct {
	dossier string // <données>/actualites
	client  *clientSur
	emettre func(nom string, donnees ...any)
	// Sondes posées par l'app (nil = toujours vrai / jamais cachée).
	Deverrouille  func() bool
	FenetreCachee func() bool
	maintenant    func() time.Time
	// delaiParDefaut : délai de relevé quand la source n'a pas le sien
	// (0 = delaiFlux). Point d'injection interne pour les tests du
	// délai allongé (Tonernews, 25 s) sans attendre 25 s.
	delaiParDefaut time.Duration

	// Correction v3-1 : contexte annulable du moteur, utilisé par les
	// flux, images, pages et logos. Fermer() l'annule : quitter l'app
	// n'attend plus la fin des téléchargements.
	ctx        context.Context
	annulerCtx context.CancelFunc
	ferme      atomic.Bool

	mu      sync.Mutex
	etat    fichierEtat
	charge  bool
	enCours bool
	// Correction v3-2 : relevé demandé pendant un autre — il part
	// juste après, au lieu d'être perdu.
	releveEnAttente bool
	releveForcerAtt bool
	ecritureFinale  bool // écriture d'état de Fermer (la dernière)
	dernierManuel   time.Time
	imagesEnCours   map[string]chan struct{} // singleflight par article/logo
	// Correction 4 : tous les flux en échec (hors ligne) → réessai
	// dans 2 min, sans avancer DernierReleve ni compter d'échec.
	reessaiHorsLigne time.Time
	// Correction 5 : préchargement images/logos séparé du relevé,
	// un seul à la fois (un second demandé part ensuite).
	prefetchEnCours   bool
	prefetchEnAttente bool
	// Correction 6 : écritures différées de l'état (images/logos),
	// groupées — une toutes les 5 s au plus, une à la fermeture.
	sauveSale     bool
	sauveMinuteur *time.Timer
	delaiSauve    time.Duration
	ecrituresEtat int // compteur (tests de la correction 6)
	// Correction 14 : travaux de fond attendables (fermeture, tests).
	// Correction 3 : index de dédoublonnage gardé entre deux integrer
	// (invalidé quand des articles sont retirés : purger, décoche…).
	indexParCle   map[string]int
	indexParMot   map[string][]int
	indexTaille   int
	indexInvalide bool
	travauxMu     sync.Mutex
	travauxCond   *sync.Cond
	travaux       int
}

// NouveauMoteur : dossier = <données>/actualites (créé au besoin).
func NouveauMoteur(dossier string, emettre func(nom string, donnees ...any)) *Moteur {
	ctx, annuler := context.WithCancel(context.Background())
	m := &Moteur{
		ctx:           ctx,
		annulerCtx:    annuler,
		dossier:       dossier,
		client:        nouveauClientSur(),
		emettre:       emettre,
		maintenant:    time.Now,
		imagesEnCours: map[string]chan struct{}{},
		delaiSauve:    5 * time.Second,
	}
	m.travauxCond = sync.NewCond(&m.travauxMu)
	return m
}

// lancerTravail : goroutine de fond comptée (correction 14) —
// AttendreTravaux/Fermer ne reviennent qu'une fois tout fini.
func (m *Moteur) lancerTravail(travail func()) {
	if m.ferme.Load() {
		return
	}
	m.debutTravail()
	go func() {
		defer socle.Rattraper("actualités")
		defer m.finTravail()
		travail()
	}()
}

// debutTravail/finTravail : compteur des travaux de fond, y compris
// ceux lancés en synchrone par un binding (image d'une carte visible,
// ajout de source) — Fermer les attend, borné à 2 s.
func (m *Moteur) debutTravail() {
	m.travauxMu.Lock()
	m.travaux++
	m.travauxMu.Unlock()
}

func (m *Moteur) finTravail() {
	m.travauxMu.Lock()
	m.travaux--
	m.travauxCond.Broadcast()
	m.travauxMu.Unlock()
}

// contexteLie : contexte du moteur lié à celui de l'appelant —
// l'annulation de l'un ou de l'autre arrête le téléchargement
// (correction v3-1, y compris ActualitesImage).
func (m *Moteur) contexteLie(parent context.Context) (context.Context, context.CancelFunc) {
	ctx, annuler := context.WithCancel(m.ctx)
	if parent != nil {
		arreter := context.AfterFunc(parent, annuler)
		return ctx, func() {
			arreter()
			annuler()
		}
	}
	return ctx, annuler
}

func (m *Moteur) annule() bool {
	return m.ctx.Err() != nil
}

// AttendreTravaux : attend la fin des relevés et préchargements en
// cours (correction 14). La boucle Demarrer compte aussi : arrêter
// son canal stop d'abord.
func (m *Moteur) AttendreTravaux() {
	m.travauxMu.Lock()
	for m.travaux > 0 {
		m.travauxCond.Wait()
	}
	m.travauxMu.Unlock()
}

// Fermer (correction v3-1) : annule le contexte du moteur — flux,
// images, pages et logos s'arrêtent — attend 2 s au plus, puis écrit
// l'état. Après Fermer, plus aucun travail ni aucune écriture.
func (m *Moteur) Fermer() {
	if !m.ferme.CompareAndSwap(false, true) {
		return
	}
	m.annulerCtx()
	fini := make(chan struct{})
	go func() {
		defer socle.Rattraper("fin des actualités")
		m.AttendreTravaux()
		close(fini)
	}()
	select {
	case <-fini:
	case <-time.After(2 * time.Second):
	}
	m.mu.Lock()
	m.releveEnAttente = false
	m.enCours = false
	if m.sauveMinuteur != nil {
		m.sauveMinuteur.Stop()
		m.sauveMinuteur = nil
	}
	if m.sauveSale {
		m.ecritureFinale = true
		m.sauver()
		m.ecritureFinale = false
	}
	m.mu.Unlock()
}

func idSource(adresse string) string {
	somme := sha256.Sum256([]byte(strings.ToLower(strings.TrimSpace(adresse))))
	return "s-" + hex.EncodeToString(somme[:8])
}

func idArticle(adresse string) string {
	somme := sha256.Sum256([]byte(cleURL(adresse)))
	return "a-" + hex.EncodeToString(somme[:12])
}

// cleURL : adresse normalisée pour le dédoublonnage — sans utm_* ni
// fragment, hôte en minuscules, slash final retiré.
func cleURL(adresse string) string {
	u, err := url.Parse(strings.TrimSpace(adresse))
	if err != nil || u.Host == "" {
		return strings.ToLower(strings.TrimSpace(adresse))
	}
	u.Scheme = strings.ToLower(u.Scheme)
	u.Host = strings.ToLower(u.Host)
	u.Fragment = ""
	u.RawFragment = ""
	q := u.Query()
	for cle := range q {
		if strings.HasPrefix(strings.ToLower(cle), "utm_") {
			q.Del(cle)
		}
	}
	u.RawQuery = q.Encode()
	if len(u.Path) > 1 {
		u.Path = strings.TrimSuffix(u.Path, "/")
	}
	return u.String()
}

// ── persistance ─────────────────────────────────────────────────────────────

// charger : lu une fois, sous verrou. Fichier absent/illisible → état
// d'origine (interrupteur allumé, 57 sources) ; un fichier illisible est
// mis de côté (.illisible) plutôt qu'écrasé en silence.
func (m *Moteur) charger() {
	if m.charge {
		return
	}
	m.charge = true
	m.etat = fichierEtat{
		Actif:         true,
		Sources:       sourcesOrigine(),
		Ouverts:       map[string]bool{},
		Masques:       map[string]bool{},
		DatesSansDate: map[string]dateSansDate{},
	}
	chemin := filepath.Join(m.dossier, "etat.json")
	brut, err := os.ReadFile(chemin)
	if err != nil {
		return
	}
	var lu fichierEtat
	if err := json.Unmarshal(brut, &lu); err != nil || len(lu.Sources) == 0 {
		_ = os.Rename(chemin, chemin+".illisible")
		log.Printf("actualites : etat.json illisible, mis de côté")
		return
	}
	m.etat = lu
	if m.etat.Ouverts == nil {
		m.etat.Ouverts = map[string]bool{}
	}
	if m.etat.Masques == nil {
		m.etat.Masques = map[string]bool{}
	}
	if m.etat.DatesSansDate == nil {
		m.etat.DatesSansDate = map[string]dateSansDate{}
	}
	m.fusionnerSourcesOrigine()
}

// fusionnerSourcesOrigine : migration de la liste enregistrée vers la
// liste d'origine du programme (lot 17-bis). Les nouvelles sources
// d'origine arrivent toutes seules (actives, comme à la première
// installation). Une source d'origine déjà enregistrée garde sa case
// cochée ou non et son état de relevé ; si son adresse a changé
// (reconnue par son ancienne adresse connue ou par son nom), elle prend
// la nouvelle adresse, son ETag / Last-Modified et son état de panne
// sont effacés (ils appartiennent à l'ancienne adresse) et ses articles suivent le
// nouvel identifiant — l'ancienne ne reste pas en double. Les champs
// d'identité (nom, sujet, EN, lecteur, délai) sont rafraîchis depuis
// l'origine ; les sources ajoutées à la main ne sont pas touchées,
// sauf doublon exact d'une source d'origine.
func (m *Moteur) fusionnerSourcesOrigine() {
	origines := sourcesOrigine()
	parID := map[string]int{}       // identifiant d'origine → indice
	parAncienne := map[string]int{} // ancienne adresse → indice
	parNom := map[string]int{}      // nom d'origine → indice
	for i, o := range origines {
		parID[o.ID] = i
		if _, pris := parNom[o.Nom]; !pris { // actualités avant catalogue
			parNom[o.Nom] = i
		}
		for _, ancienne := range anciennesAdresses[o.URL] {
			parAncienne[ancienne] = i
		}
	}
	// origineDe : indice de la source d'origine correspondant à une
	// source enregistrée, -1 si aucune (source manuelle ou retirée de
	// la liste d'origine : gardée telle quelle).
	origineDe := func(s Source) int {
		if i, ok := parID[s.ID]; ok {
			return i
		}
		if s.Manuel {
			return -1
		}
		if i, ok := parAncienne[s.URL]; ok {
			return i
		}
		if i, ok := parNom[s.Nom]; ok {
			return i
		}
		return -1
	}
	prises := make([]bool, len(origines))
	// Décision par source enregistrée : indice d'origine à fusionner,
	// -1 = gardée telle quelle, -2 = doublon retiré. Les sources
	// d'origine réclament leur place avant les manuelles : un doublon
	// ajouté à la main ne vole pas la case de la source d'origine.
	decisions := make([]int, len(m.etat.Sources))
	for passe := 0; passe < 2; passe++ {
		for j, s := range m.etat.Sources {
			if (passe == 0) == s.Manuel {
				continue
			}
			i := origineDe(s)
			switch {
			case i >= 0 && s.Manuel && !prises[i] && origines[i].Sujet == SujetBlogs:
				// Flux déjà ajouté à la main : son sujet et sa case
				// restent, le catalogue ne le propose pas en double.
				prises[i] = true
				decisions[j] = -1
			case i < 0:
				decisions[j] = -1
			case prises[i]:
				decisions[j] = -2
			default:
				prises[i] = true
				decisions[j] = i
			}
		}
	}
	remap := map[string]string{} // ancien identifiant → nouveau
	gardees := make([]Source, 0, len(m.etat.Sources)+len(origines))
	for j, s := range m.etat.Sources {
		switch decisions[j] {
		case -1:
			gardees = append(gardees, s)
		case -2:
			// Doublon (ancienne adresse restée à côté de la nouvelle,
			// ou même adresse ajoutée à la main) : retiré, ses
			// articles passent à la source d'origine.
			if origine := origines[origineDe(s)]; s.ID != origine.ID {
				remap[s.ID] = origine.ID
			}
		default:
			origine := origines[decisions[j]]
			if s.URL != origine.URL {
				s.ETag = ""
				s.Modifie = ""
				// Les échecs de l'ancienne adresse ne doivent pas
				// retarder la nouvelle (jusqu'à 60 min d'attente).
				s.Echecs = 0
				s.ProchainEssai = time.Time{}
				s.EnPanne = false
				s.RaisonPanne = ""
			}
			if s.ID != origine.ID {
				remap[s.ID] = origine.ID
			}
			s.ID = origine.ID
			s.Nom = origine.Nom
			s.URL = origine.URL
			s.Sujet = origine.Sujet
			s.SousSujet = origine.SousSujet
			s.Blog = origine.Blog
			s.EN = origine.EN
			s.Lecteur = origine.Lecteur
			s.delai = origine.delai
			s.Manuel = false
			gardees = append(gardees, s)
		}
	}
	for i, origine := range origines {
		if !prises[i] {
			gardees = append(gardees, origine)
		}
	}
	m.etat.Sources = gardees
	if len(remap) > 0 {
		for i := range m.etat.Articles {
			if nouveau, ok := remap[m.etat.Articles[i].SourceID]; ok {
				m.etat.Articles[i].SourceID = nouveau
			}
		}
		for cle, d := range m.etat.DatesSansDate {
			if nouveau, ok := remap[d.SourceID]; ok {
				d.SourceID = nouveau
				m.etat.DatesSansDate[cle] = d
			}
		}
		m.indexInvalide = true
	}
}

// sauver : écriture atomique immédiate, sous verrou (ouvert, masqué,
// réglages, relevé). Annule une écriture différée en attente.
func (m *Moteur) sauver() {
	if m.ferme.Load() && !m.ecritureFinale {
		return // après Fermer : plus aucune écriture (v3-1)
	}
	m.sauveSale = false
	if m.sauveMinuteur != nil {
		m.sauveMinuteur.Stop()
		m.sauveMinuteur = nil
	}
	m.ecrituresEtat++
	brut, err := json.Marshal(m.etat)
	if err != nil {
		log.Printf("actualites : encodage de l'état : %v", err)
		return
	}
	if err := systeme.EcrireAtomique(filepath.Join(m.dossier, "etat.json"), brut); err != nil {
		log.Printf("actualites : écriture de l'état : %v", err)
	}
}

// sauverDifferee : écriture groupée pour les images et logos
// (correction 6) — une toutes les 5 s au plus, et une à la fermeture
// (Fermer). Sous verrou.
func (m *Moteur) sauverDifferee() {
	if m.ferme.Load() {
		// Marqué sale quand même : si Fermer n'a pas encore écrit,
		// son écriture finale emportera ce changement ; sinon rien
		// ne part (v3-1).
		m.sauveSale = true
		return
	}
	m.sauveSale = true
	if m.sauveMinuteur != nil {
		return
	}
	delai := m.delaiSauve
	if delai <= 0 {
		delai = 5 * time.Second
	}
	m.sauveMinuteur = time.AfterFunc(delai, func() {
		m.mu.Lock()
		m.sauveMinuteur = nil
		if m.sauveSale && !m.ferme.Load() {
			m.sauver()
		}
		m.mu.Unlock()
	})
}

func (m *Moteur) deverrouille() bool {
	return m.Deverrouille == nil || m.Deverrouille()
}

func (m *Moteur) fenetreCachee() bool {
	return m.FenetreCachee != nil && m.FenetreCachee()
}

func (m *Moteur) notifierMaj() {
	if m.emettre != nil {
		m.emettre("actualites:maj", map[string]any{})
	}
}

// ── état servi à l'écran ────────────────────────────────────────────────────

// Etat : articles visibles (source active, non masqués), triés du plus
// récent au plus ancien. Coffre verrouillé : ni relevé, ni affichage.
func (m *Moteur) Etat() Etat {
	if !m.deverrouille() {
		return Etat{Verrouille: true, Articles: []Article{}, Sources: []Source{}}
	}
	// Lecture des fichiers avant le verrou : l'écran n'attend pas.
	reglages := m.ReglagesLecture()
	m.mu.Lock()
	defer m.mu.Unlock()
	m.charger()
	actives := map[string]bool{}
	for _, s := range m.etat.Sources {
		actives[s.ID] = s.Actif
	}
	articles := make([]Article, 0, len(m.etat.Articles))
	for _, a := range m.etat.Articles {
		if !actives[a.SourceID] || m.etat.Masques[a.ID] {
			continue
		}
		a.Ouvert = m.etat.Ouverts[a.ID]
		if a.ImageFichier != "" && !m.imageExiste(a.ImageFichier) {
			a.ImageFichier = ""
			a.ImageType = ""
		}
		articles = append(articles, a)
	}
	sort.SliceStable(articles, func(i, j int) bool {
		return articles[i].Date.After(articles[j].Date)
	})
	sources := make([]Source, len(m.etat.Sources))
	copy(sources, m.etat.Sources)
	return Etat{
		ReglagesLecture: &reglages,
		Actif:           m.etat.Actif,
		Articles:        articles,
		Sources:         sources,
		Nouveautes:      m.etat.Nouveautes,
		DernierReleve:   m.etat.DernierReleve,
		EnCours:         m.enCours,
	}
}

func (m *Moteur) imageExiste(nom string) bool {
	st, err := os.Stat(filepath.Join(m.dossier, "images", filepath.Base(nom)))
	return err == nil && st.Mode().IsRegular()
}

// CheminImage : chemin absolu d'une image du cache (nom de base seul).
func (m *Moteur) CheminImage(nom string) string {
	return filepath.Join(m.dossier, "images", filepath.Base(nom))
}

// MarquerVues : ouverture de l'écran → pastille remise à zéro.
func (m *Moteur) MarquerVues() {
	if m.ferme.Load() {
		return
	}
	m.mu.Lock()
	m.charger()
	if m.etat.Nouveautes != 0 {
		m.etat.Nouveautes = 0
		m.sauver()
	}
	m.mu.Unlock()
}

// MarquerOuvert : clic sur une carte (titre grisé ensuite, persisté).
// Rend l'adresse de l'article, "" si inconnu.
func (m *Moteur) MarquerOuvert(id string) string {
	if m.ferme.Load() {
		return ""
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	m.charger()
	for _, a := range m.etat.Articles {
		if a.ID == id {
			if !m.etat.Ouverts[id] {
				m.etat.Ouverts[id] = true
				m.sauver()
			}
			return a.URL
		}
	}
	return ""
}

// Masquer : « Pas intéressé » (et son Annuler). Rien d'autre n'est déduit.
func (m *Moteur) Masquer(id string, masque bool) {
	if m.ferme.Load() {
		return
	}
	m.mu.Lock()
	m.charger()
	if masque {
		m.etat.Masques[id] = true
	} else {
		delete(m.etat.Masques, id)
	}
	m.sauver()
	m.mu.Unlock()
}

// ── réglages ────────────────────────────────────────────────────────────────

// DefinirActif : interrupteur général. Allumé → relevé immédiat.
func (m *Moteur) DefinirActif(actif bool) {
	if m.ferme.Load() {
		return
	}
	m.mu.Lock()
	m.charger()
	m.etat.Actif = actif
	m.sauver()
	m.mu.Unlock()
	m.notifierMaj()
	if actif {
		m.ReleverAsync(true)
	}
}

// DefinirSourceActif : case d'une source dans les paramètres.
// Décochée (correction 7) : ses articles sont retirés et son ETag /
// Last-Modified effacés (la recocher la remplit aussitôt). Si un de
// ses articles était « aussi sur » une source encore cochée, l'ETag /
// Last-Modified de cette source sont aussi effacés et un relevé part :
// l'article reste visible sous son nom.
func (m *Moteur) DefinirSourceActif(id string, actif bool) {
	if m.ferme.Load() {
		return
	}
	m.mu.Lock()
	m.charger()
	nom := ""
	for i := range m.etat.Sources {
		if m.etat.Sources[i].ID == id {
			m.etat.Sources[i].Actif = actif
			nom = m.etat.Sources[i].Nom
			if actif {
				m.etat.Sources[i].ProchainEssai = time.Time{}
			} else {
				m.etat.Sources[i].ETag = ""
				m.etat.Sources[i].Modifie = ""
			}
		}
	}
	relever := actif
	if !actif && nom != "" {
		aussiSur := map[string]bool{}
		gardees := m.etat.Articles[:0]
		for _, a := range m.etat.Articles {
			if a.SourceID == id {
				for _, autre := range a.AussiSur {
					aussiSur[autre] = true
				}
				continue
			}
			// Le nom décoché sort des « aussi sur » des autres cartes.
			if len(a.AussiSur) > 0 {
				// Nouvelle tranche (v3-4) : a.AussiSur[:0] modifierait
				// le tableau partagé avec l'état déjà envoyé à l'écran.
				var reste []string
				for _, autre := range a.AussiSur {
					if autre != nom {
						reste = append(reste, autre)
					}
				}
				a.AussiSur = reste
			}
			gardees = append(gardees, a)
		}
		m.etat.Articles = gardees
		m.indexInvalide = true
		for cle, d := range m.etat.DatesSansDate {
			if d.SourceID == id {
				delete(m.etat.DatesSansDate, cle)
			}
		}
		for i := range m.etat.Sources {
			if m.etat.Sources[i].Actif && aussiSur[m.etat.Sources[i].Nom] {
				m.etat.Sources[i].ETag = ""
				m.etat.Sources[i].Modifie = ""
				relever = true
			}
		}
	}
	m.sauver()
	m.mu.Unlock()
	m.notifierMaj()
	if relever {
		m.ReleverAsync(true)
	}
}

// RetirerSource : seulement les flux ajoutés à la main.
func (m *Moteur) RetirerSource(id string) error {
	if m.ferme.Load() {
		return errors.New("application en cours de fermeture")
	}
	m.mu.Lock()
	m.charger()
	gardees := m.etat.Sources[:0]
	retiree := false
	for _, s := range m.etat.Sources {
		if s.ID == id {
			if !s.Manuel {
				m.mu.Unlock()
				return errors.New("cette source fait partie de la liste d'origine : décoche-la plutôt")
			}
			retiree = true
			continue
		}
		gardees = append(gardees, s)
	}
	if !retiree {
		m.mu.Unlock()
		return errors.New("source inconnue")
	}
	m.etat.Sources = gardees
	articles := m.etat.Articles[:0]
	for _, a := range m.etat.Articles {
		if a.SourceID != id {
			articles = append(articles, a)
		}
	}
	m.etat.Articles = articles
	m.indexInvalide = true
	m.sauver()
	m.mu.Unlock()
	m.notifierMaj()
	return nil
}

// ReinitialiserSources : « Remettre la liste d'origine » — flux manuels
// retirés, cases d'origine recochées, articles des flux manuels retirés.
func (m *Moteur) ReinitialiserSources() {
	if m.ferme.Load() {
		return
	}
	m.mu.Lock()
	m.charger()
	manuelles := map[string]bool{}
	for _, s := range m.etat.Sources {
		if s.Manuel {
			manuelles[s.ID] = true
		}
	}
	// État de relevé (ETag, panne…) des sources d'origine conservé.
	etats := map[string]Source{}
	for _, s := range m.etat.Sources {
		etats[s.ID] = s
	}
	sources := sourcesOrigine()
	for i := range sources {
		if ancien, ok := etats[sources[i].ID]; ok {
			sources[i].ETag = ancien.ETag
			sources[i].Modifie = ancien.Modifie
			sources[i].DernierSucces = ancien.DernierSucces
			sources[i].DernierArticle = ancien.DernierArticle
			sources[i].LogoFichier = ancien.LogoFichier
			sources[i].LogoType = ancien.LogoType
			sources[i].LogoDate = ancien.LogoDate
		}
	}
	m.etat.Sources = sources
	articles := m.etat.Articles[:0]
	for _, a := range m.etat.Articles {
		if !manuelles[a.SourceID] {
			articles = append(articles, a)
		}
	}
	m.etat.Articles = articles
	m.indexInvalide = true
	m.sauver()
	m.mu.Unlock()
	m.notifierMaj()
	m.ReleverAsync(true)
}

// AjouterSource : adresse + sujet, testée avant d'être gardée — le flux
// est relevé tout de suite ; échec ou aucun article lisible = refusé.
func (m *Moteur) AjouterSource(ctx context.Context, adresse, categorie string) error {
	if m.ferme.Load() {
		return errors.New("application en cours de fermeture")
	}
	ctx, annuler := m.contexteLie(ctx)
	defer annuler()
	m.debutTravail()
	defer m.finTravail()
	if !m.deverrouille() {
		return errors.New("coffre verrouillé")
	}
	adresse = strings.TrimSpace(adresse)
	sujet, sous := categorie, ""
	if parent := sujetDuSous(categorie); parent != "" {
		sujet, sous = parent, categorie
	}
	if sujet == SujetBlogs {
		sous = CategorieGeneral
	}
	if Libelles[sujet] == "" || (sous != "" && sujet != SujetBlogs && sujetDuSous(sous) != sujet) {
		return errors.New("sujet inconnu")
	}
	u, err := url.Parse(adresse)
	if err != nil || u.Host == "" {
		return errors.New("adresse illisible")
	}
	if err := m.client.validerURL(u, strings.EqualFold(u.Scheme, "http")); err != nil {
		return errors.New("adresse refusée (locale ou privée)")
	}
	id := idSource(adresse)
	m.mu.Lock()
	m.charger()
	for _, s := range m.etat.Sources {
		if s.ID == id {
			m.mu.Unlock()
			return errors.New("cette source est déjà dans la liste")
		}
	}
	m.mu.Unlock()

	source := Source{
		ID: id, Nom: nomDepuisHote(u.Hostname()), URL: adresse,
		Sujet: sujet, SousSujet: sous, Manuel: true, Actif: true,
		Blog: sujet == SujetBlogs,
	}
	articles, titreFlux, etag, modifie, err := m.releverFlux(ctx, source)
	if err != nil {
		return fmt.Errorf("flux injoignable ou illisible : %s", messageErreurFlux(err))
	}
	if len(articles) == 0 {
		return errors.New("aucun article lisible dans ce flux")
	}
	if titreFlux != "" {
		source.Nom = titreFlux
	}
	if m.annule() {
		return errors.New("application en cours de fermeture")
	}
	source.ETag = etag
	source.Modifie = modifie
	source.DernierSucces = m.maintenant()

	m.mu.Lock()
	m.charger()
	for _, s := range m.etat.Sources {
		if s.ID == id {
			m.mu.Unlock()
			return errors.New("cette source est déjà dans la liste")
		}
	}
	m.etat.Sources = append(m.etat.Sources, source)
	m.integrer(source, articles)
	m.purger()
	m.sauver()
	m.mu.Unlock()
	m.notifierMaj()
	m.lancerPrefetch()
	return nil
}

func nomDepuisHote(hote string) string {
	hote = strings.TrimPrefix(strings.ToLower(hote), "www.")
	if i := strings.LastIndex(hote, "."); i > 0 {
		hote = hote[:i]
	}
	if hote == "" {
		return "Source"
	}
	return strings.ToUpper(hote[:1]) + hote[1:]
}

func messageErreurFlux(err error) string {
	if errors.Is(err, errAdresseRefusee) {
		return "adresse locale ou privée refusée"
	}
	if errors.Is(err, context.DeadlineExceeded) {
		return "délai dépassé (10 s)"
	}
	return err.Error()
}

// ── relevé ──────────────────────────────────────────────────────────────────

// Demarrer : boucle de relevé — au déverrouillage (transition verrouillé →
// déverrouillé), puis toutes les 10 min (30 si fenêtre cachée). Rien si
// l'interrupteur est éteint ou le coffre verrouillé.
func (m *Moteur) Demarrer(stop <-chan struct{}) {
	m.lancerTravail(func() {
		etaitDeverrouille := false
		ticker := time.NewTicker(20 * time.Second)
		defer ticker.Stop()
		for {
			deverrouille := m.deverrouille()
			if deverrouille {
				m.mu.Lock()
				m.charger()
				actif := m.etat.Actif
				dernier := m.etat.DernierReleve
				m.mu.Unlock()
				intervalle := intervalleVisible
				if m.fenetreCachee() {
					intervalle = intervalleCachee
				}
				du := dernier.IsZero() || m.maintenant().Sub(dernier) >= intervalle
				// Correction 4 : hors ligne, réessai 2 min plus tard —
				// pas à chaque tour de boucle.
				m.mu.Lock()
				if m.maintenant().Before(m.reessaiHorsLigne) {
					du = false
				}
				m.mu.Unlock()
				// Déverrouillage : premier relevé tout de suite, sauf s'il
				// vient d'avoir lieu (reverrouillage éclair).
				if !etaitDeverrouille && m.maintenant().Sub(dernier) >= 2*time.Minute {
					du = true
				}
				if actif && du {
					m.ReleverAsync(false)
				}
			}
			etaitDeverrouille = deverrouille
			select {
			case <-stop:
				return
			case <-m.ctx.Done():
				return
			case <-ticker.C:
			}
		}
	})
}

// Actualiser : bouton de l'écran, au plus une fois par 30 s.
// Rend vrai si un relevé part.
func (m *Moteur) Actualiser() bool {
	m.mu.Lock()
	m.charger()
	actif := m.etat.Actif
	maintenant := m.maintenant()
	if !actif || !m.deverrouille() || maintenant.Sub(m.dernierManuel) < actualiserMin {
		m.mu.Unlock()
		return false
	}
	m.dernierManuel = maintenant
	m.mu.Unlock()
	return m.ReleverAsync(true)
}

// ReleverAsync : lance un relevé en arrière-plan si aucun n'est en cours.
// forcer = ignorer l'espacement des flux en panne (bouton, ajout, réglage).
func (m *Moteur) ReleverAsync(forcer bool) bool {
	m.mu.Lock()
	m.charger()
	if m.ferme.Load() || !m.etat.Actif || !m.deverrouille() {
		m.mu.Unlock()
		return false
	}
	if m.enCours {
		// Correction v3-2 : demandé pendant un autre relevé, il part
		// juste après au lieu d'être perdu. Lot 17-bis : seulement
		// pour une demande forcée — la demande automatique de la
		// boucle (20 s) pendant un relevé long est ignorée, pas
		// rejouée pour rien juste après.
		if !forcer {
			m.mu.Unlock()
			return false
		}
		m.releveEnAttente = true
		m.releveForcerAtt = true
		m.mu.Unlock()
		return true
	}
	m.enCours = true
	m.mu.Unlock()
	m.lancerTravail(func() {
		for {
			m.relever(forcer)
			m.mu.Lock()
			if m.releveEnAttente && !m.ferme.Load() {
				forcer = m.releveForcerAtt
				m.releveEnAttente = false
				m.releveForcerAtt = false
				m.mu.Unlock()
				continue
			}
			m.releveEnAttente = false
			m.releveForcerAtt = false
			// Correction 5 : enCours s'arrête dès la fin des flux ; le
			// préchargement images/logos continue à part.
			m.enCours = false
			m.mu.Unlock()
			break
		}
		if !m.ferme.Load() {
			m.notifierMaj()
			m.lancerPrefetch()
		}
	})
	return true
}

// relever : un passage complet. Un flux en panne ne bloque jamais les
// autres (6 en parallèle, délai par flux).
func (m *Moteur) relever(forcer bool) {
	maintenant := m.maintenant()
	m.mu.Lock()
	m.charger()
	var aRelever []Source
	for _, s := range m.etat.Sources {
		if !s.Actif {
			continue
		}
		if !forcer && !s.ProchainEssai.IsZero() && maintenant.Before(s.ProchainEssai) {
			continue // flux en panne : nouvel essai espacé
		}
		aRelever = append(aRelever, s)
	}
	premierReleve := len(m.etat.Articles) == 0
	m.mu.Unlock()

	type resultat struct {
		source   Source
		articles []articleBrut
		etag     string
		modifie  string
		nonModif bool
		err      error
	}
	resultats := make(chan resultat, len(aRelever))
	semaphore := make(chan struct{}, fluxParalleles)
	var groupe sync.WaitGroup
	for _, source := range aRelever {
		groupe.Add(1)
		go func(source Source) {
			defer socle.Rattraper("relevé d'un site")
			defer groupe.Done()
			semaphore <- struct{}{}
			defer func() { <-semaphore }()
			ctx, annuler := context.WithTimeout(m.ctx, m.delaiSource(source))
			defer annuler()
			articles, _, etag, modifie, err := m.releverFlux(ctx, source)
			resultats <- resultat{
				source: source, articles: articles, etag: etag,
				modifie: modifie, nonModif: errors.Is(err, errNonModifie), err: err,
			}
		}(source)
	}
	groupe.Wait()
	close(resultats)
	if m.annule() {
		return // annulation (Fermer) : ni échec, ni intégration (v3-1)
	}
	var tous []resultat
	for r := range resultats {
		tous = append(tous, r)
	}
	// Correction 4 : TOUS les flux en échec = hors ligne probable. On
	// ne change pas DernierReleve, on ne compte aucun échec (pas
	// d'espacement 10/30/60), réessai 2 min plus tard.
	if len(tous) > 0 {
		tousEnEchec := true
		for _, r := range tous {
			if r.err == nil || r.nonModif {
				tousEnEchec = false
				break
			}
		}
		if tousEnEchec {
			m.mu.Lock()
			m.reessaiHorsLigne = maintenant.Add(2 * time.Minute)
			m.mu.Unlock()
			return
		}
	}

	m.mu.Lock()
	m.charger()
	m.reessaiHorsLigne = time.Time{}
	nouveaux := 0
	// Correction v3-3 : DatesSansDate n'est nettoyé que pour une
	// source dont le flux a vraiment été relu (200), pas sur 304.
	sourcesRelues := map[string]bool{}
	for _, r := range tous {
		index := -1
		for i := range m.etat.Sources {
			if m.etat.Sources[i].ID == r.source.ID {
				index = i
				break
			}
		}
		if index < 0 {
			continue // source retirée pendant le relevé
		}
		source := &m.etat.Sources[index]
		if !source.Actif {
			continue // décochée pendant le relevé : résultat ignoré (v3-2)
		}
		if r.err != nil && !r.nonModif {
			source.Echecs++
			source.EnPanne = true
			source.RaisonPanne = raisonPanne(r.err)
			espacement := []time.Duration{10 * time.Minute, 30 * time.Minute, 60 * time.Minute}
			pas := source.Echecs - 1
			if pas >= len(espacement) {
				pas = len(espacement) - 1
			}
			source.ProchainEssai = maintenant.Add(espacement[pas])
			continue
		}
		source.Echecs = 0
		source.EnPanne = false
		source.RaisonPanne = ""
		source.ProchainEssai = time.Time{}
		source.DernierSucces = maintenant
		if !r.nonModif {
			// Sur 304, ne pas remettre un ETag / Last-Modified effacé
			// entre-temps (v3-2) : releverFlux rend l'ancien.
			if r.etag != "" {
				source.ETag = r.etag
			}
			if r.modifie != "" {
				source.Modifie = r.modifie
			}
			sourcesRelues[source.ID] = true
			nouveaux += m.integrer(*source, r.articles)
		}
	}
	// Correction 15 : une date de première vue ne survit que tant que
	// l'article reste dans son flux (source relevée avec succès et
	// article non revu ce passage = oubliée).
	for cle, d := range m.etat.DatesSansDate {
		if sourcesRelues[d.SourceID] && d.DernierVu.Before(maintenant) {
			delete(m.etat.DatesSansDate, cle)
		}
	}
	if len(tous) > 0 {
		m.etat.DernierReleve = maintenant
	}
	// Premier relevé : la pastille ne crie pas 99+ pour l'installation.
	if !premierReleve && nouveaux > 0 {
		m.etat.Nouveautes += nouveaux
		if m.etat.Nouveautes > 999 {
			m.etat.Nouveautes = 999
		}
	}
	m.purger()
	m.sauver()
	m.mu.Unlock()
}

var errNonModifie = errors.New("flux non modifié (304)")

// delaiSource : délai de relevé d'une source — le sien si elle en a un
// (Tonernews : 25 s), sinon le délai normal.
func (m *Moteur) delaiSource(source Source) time.Duration {
	if source.delai > 0 {
		return source.delai
	}
	if m.delaiParDefaut > 0 {
		return m.delaiParDefaut
	}
	return delaiFlux
}

// erreurStatut : le site a répondu autre chose que 200/304. Le code
// sert de raison de panne courte (« 403 »).
type erreurStatut struct{ code int }

func (e erreurStatut) Error() string { return fmt.Sprintf("le site répond %d", e.code) }

// erreurIllisible : corps reçu mais illisible (flux cassé, JSON cassé,
// page changée, zéro article lu). Le message reste celui de l'erreur
// d'origine (ajout de source) ; le type sert à la raison de panne.
type erreurIllisible struct{ err error }

func (e erreurIllisible) Error() string { return e.err.Error() }
func (e erreurIllisible) Unwrap() error { return e.err }

// raisonPanne : raison courte d'un échec de relevé, affichée à côté de
// « ne répond pas » dans les paramètres (lot 17-bis).
func raisonPanne(err error) string {
	var statut erreurStatut
	var illisible erreurIllisible
	var reseau net.Error
	switch {
	case errors.Is(err, errAdresseRefusee):
		return "adresse refusée"
	case errors.Is(err, context.DeadlineExceeded),
		errors.As(err, &reseau) && reseau.Timeout():
		return "délai dépassé"
	case errors.As(err, &statut):
		return strconv.Itoa(statut.code)
	case errors.Is(err, errReponseTropGrosse):
		return "flux trop gros"
	case errors.Is(err, errTropDeRedirections):
		return "trop de redirections"
	case errors.As(err, &illisible):
		return "flux illisible"
	default:
		return "injoignable"
	}
}

// releverFlux : un flux — GET conditionnel, borne 5 Mo, lecture (flux
// RSS/Atom ou lecteur spécial, lot 17-bis), filtre du contenu interdit,
// tri par date, 40 plus récents. La borne de taille est la même pour
// les lecteurs spéciaux, page HTML comprise.
func (m *Moteur) releverFlux(ctx context.Context, source Source) ([]articleBrut, string, string, string, error) {
	entetes := map[string]string{}
	if source.ETag != "" {
		entetes["If-None-Match"] = source.ETag
	}
	if source.Modifie != "" {
		entetes["If-Modified-Since"] = source.Modifie
	}
	switch source.Lecteur {
	case lecteurHuggingFacePapers:
		entetes["Accept"] = "application/json"
	case lecteurArtificialAnalysis:
		entetes["Accept"] = "text/html, */*;q=0.5"
	}
	rep, err := m.client.obtenir(ctx, source.URL, entetes, tailleFluxMax, false)
	if err != nil {
		return nil, "", "", "", err
	}
	if rep.Statut == http.StatusNotModified {
		return nil, "", source.ETag, source.Modifie, errNonModifie
	}
	if rep.Statut != http.StatusOK {
		return nil, "", "", "", erreurStatut{code: rep.Statut}
	}
	charset := charsetDepuisType(rep.Entetes.Get("Content-Type"))
	var articles []articleBrut
	titreFlux := ""
	switch source.Lecteur {
	case lecteurHuggingFacePapers:
		articles, err = lirePapiersHF(rep.Corps, charset, rep.URLFinale)
	case lecteurArtificialAnalysis:
		articles, err = lireArticlesAA(rep.Corps, charset, rep.URLFinale)
	default:
		articles, titreFlux, err = lireFlux(rep.Corps, charset, rep.URLFinale)
	}
	if err != nil {
		return nil, "", "", "", erreurIllisible{err: err}
	}
	maintenant := m.maintenant()
	gardees := articles[:0]
	for _, a := range articles {
		// Filtre du contenu interdit : titre, description, adresse —
		// article retiré, sans message.
		if fichiers.EstContenuInterdit(a.titre) ||
			fichiers.EstContenuInterdit(a.description) ||
			fichiers.EstContenuInterdit(a.lien) {
			continue
		}
		if a.date.IsZero() {
			// Sans date : heure du premier relevé, gardée par adresse
			// tant que l'article reste dans le flux (correction 15,
			// appliquée dans integrer).
			a.sansDate = true
			a.date = maintenant
		}
		if a.date.After(maintenant) {
			a.date = maintenant // date future = maintenant
		}
		gardees = append(gardees, a)
	}
	sort.SliceStable(gardees, func(i, j int) bool { return gardees[i].date.After(gardees[j].date) })
	if len(gardees) > articlesParFlux {
		gardees = gardees[:articlesParFlux]
	}
	return gardees, titreFlux, rep.Entetes.Get("ETag"), rep.Entetes.Get("Last-Modified"), nil
}

// limiteRetention : 7 jours, 30 pour Sécurité/IA/Copieurs.
func limiteRetention(sujet, sous string) time.Duration {
	if sujet == SujetBlogs {
		return retentionBlogs
	}
	if retentionLongue(sujet, sous) {
		return 30 * 24 * time.Hour
	}
	return 7 * 24 * time.Hour
}

// preparerTitre : mots et nombres du titre, calculés une seule fois
// par article (correction 3).
func preparerTitre(a *Article) {
	if a.titreCalcule {
		return
	}
	a.titreCalcule = true
	a.titreCache = normaliserTitre(a.Titre)
	a.motsCache, a.nombresCache = motsEtNombres(a.titreCache)
	if a.cleCache == "" {
		a.cleCache = cleURL(a.URL)
	}
}

// motsEtNombres : mots distincts du titre normalisé et nombres qu'il
// contient (multiset trié, comparé tel quel — correction 2).
func motsEtNombres(titreNormalise string) ([]string, string) {
	vus := map[string]bool{}
	var mots, nombres []string
	for _, mot := range strings.Fields(titreNormalise) {
		if !vus[mot] {
			vus[mot] = true
			mots = append(mots, mot)
		}
		nombre := true
		for _, r := range mot {
			if r < '0' || r > '9' {
				nombre = false
				break
			}
		}
		if nombre {
			nombres = append(nombres, mot)
		}
	}
	sort.Strings(nombres)
	return mots, strings.Join(nombres, " ")
}

// integrer : fusionne les articles d'une source dans l'état (sous
// verrou), dédoublonne, rend le nombre de vraiment nouveaux.
func (m *Moteur) integrer(source Source, bruts []articleBrut) int {
	maintenant := m.maintenant()
	if m.etat.DatesSansDate == nil {
		m.etat.DatesSansDate = map[string]dateSansDate{}
	}
	limite := limiteRetention(source.Sujet, source.SousSujet)
	// Index gardé d'un integrer à l'autre (correction 3) : seuls les
	// articles pas encore indexés y entrent.
	if m.indexInvalide || m.indexParCle == nil || len(m.etat.Articles) < m.indexTaille {
		m.indexParCle = map[string]int{}
		m.indexParMot = map[string][]int{}
		m.indexTaille = 0
		m.indexInvalide = false
	}
	indexer := func(i int) {
		a := &m.etat.Articles[i]
		preparerTitre(a)
		m.indexParCle[a.cleCache] = i
		for _, mot := range a.motsCache {
			m.indexParMot[mot] = append(m.indexParMot[mot], i)
		}
	}
	for i := m.indexTaille; i < len(m.etat.Articles); i++ {
		indexer(i)
	}
	m.indexTaille = len(m.etat.Articles)
	parCle, parMot := m.indexParCle, m.indexParMot
	nouveaux := 0
	dernierArticle := source.DernierArticle
	for _, brut := range bruts {
		if brut.sansDate {
			// Correction 15 : date de première vue gardée par adresse
			// tant que l'article reste dans son flux.
			cle := cleURL(brut.lien)
			if d, ok := m.etat.DatesSansDate[cle]; ok {
				brut.date = d.Date
				d.DernierVu = maintenant
				d.SourceID = source.ID
				m.etat.DatesSansDate[cle] = d
			} else {
				m.etat.DatesSansDate[cle] = dateSansDate{
					Date: brut.date, DernierVu: maintenant, SourceID: source.ID,
				}
			}
		}
		if brut.date.After(dernierArticle) {
			dernierArticle = brut.date
		}
		// Correction 1 : plus vieux que la rétention = écarté AVANT
		// d'être compté nouveau (sinon la pastille gonfle à chaque
		// relevé, purger retirant ce qu'integrer vient de compter).
		if maintenant.Sub(brut.date) > limite {
			continue
		}
		if index, ok := parCle[cleURL(brut.lien)]; ok {
			m.fusionner(index, source, brut)
			continue
		}
		if index := m.chercherTitreSemblable(source, brut, parMot); index >= 0 {
			m.fusionner(index, source, brut)
			continue
		}
		article := Article{
			ID:               idArticle(brut.lien),
			Titre:            brut.titre,
			Description:      brut.description,
			URL:              brut.lien,
			SourceID:         source.ID,
			Source:           source.Nom,
			Sujet:            source.Sujet,
			SousSujet:        source.SousSujet,
			Date:             brut.date,
			EN:               source.EN,
			Auteur:           brut.auteur,
			ContenuFlux:      brut.contenu,
			ImagesCandidates: brut.images,
			PremierVu:        maintenant,
		}
		m.etat.Articles = append(m.etat.Articles, article)
		indexer(len(m.etat.Articles) - 1)
		m.indexTaille = len(m.etat.Articles)
		nouveaux++
	}
	for i := range m.etat.Sources {
		if m.etat.Sources[i].ID == source.ID && dernierArticle.After(m.etat.Sources[i].DernierArticle) {
			m.etat.Sources[i].DernierArticle = dernierArticle
		}
	}
	return nouveaux
}

// fusionner : doublon — une seule carte, « aussi sur : … », image
// complétée si la carte n'en avait pas.
func (m *Moteur) fusionner(index int, source Source, brut articleBrut) {
	article := &m.etat.Articles[index]
	if article.Sujet == SujetBlogs && source.Sujet != SujetBlogs {
		// Vu d'abord dans un blog du catalogue, puis dans une source
		// d'actualités : il doit apparaître dans « Tout » aussi.
		reste := []string{article.Source}
		for _, nom := range article.AussiSur {
			if nom != source.Nom && nom != article.Source {
				reste = append(reste, nom)
			}
		}
		article.AussiSur = reste
		article.SourceID, article.Source = source.ID, source.Nom
		article.Sujet, article.SousSujet, article.EN = source.Sujet, source.SousSujet, source.EN
	}
	if article.Source != source.Nom {
		deja := false
		for _, nom := range article.AussiSur {
			if nom == source.Nom {
				deja = true
			}
		}
		if !deja {
			article.AussiSur = append(article.AussiSur, source.Nom)
		}
	}
	if len(article.ImagesCandidates) == 0 && len(brut.images) > 0 {
		article.ImagesCandidates = brut.images
	}
	if article.Auteur == "" {
		article.Auteur = brut.auteur
	}
	if len(brut.contenu) > len(article.ContenuFlux) {
		article.ContenuFlux = brut.contenu
	}
}

// chercherTitreSemblable (correction 2) : même source = doublon par
// adresse seulement, jamais par titre. Sources différentes : 90 % de
// mots communs rapportés au titre le PLUS LONG, mêmes nombres dans
// les deux titres, publiés à moins de 72 h.
func (m *Moteur) chercherTitreSemblable(source Source, brut articleBrut, parMot map[string][]int) int {
	cible := normaliserTitre(brut.titre)
	if cible == "" {
		return -1
	}
	mots, nombres := motsEtNombres(cible)
	// Filtre (correction 3) : partager 90 % du titre le plus long
	// impose de partager au moins un des mots les plus rares de la
	// cible (en manquer plus de 10 % est impossible). On ne regarde
	// que les articles portant un de ces mots.
	rares := append([]string{}, mots...)
	sort.Slice(rares, func(i, j int) bool {
		return len(parMot[rares[i]]) < len(parMot[rares[j]])
	})
	ensemble := map[string]bool{}
	for _, mot := range mots {
		ensemble[mot] = true
	}
	candidats := map[int]bool{}
	for _, mot := range rares[:len(rares)/10+1] {
		for _, i := range parMot[mot] {
			candidats[i] = true
		}
	}
	meilleur, meilleurScore := -1, 0
	for i := range candidats {
		a := &m.etat.Articles[i]
		if a.SourceID == source.ID {
			continue // même source : adresse seulement
		}
		if (a.Sujet == SujetBlogs) != (source.Sujet == SujetBlogs) {
			continue // blogs et actualités : deux listes à part
		}
		if a.Date.Sub(brut.date) > 72*time.Hour || brut.date.Sub(a.Date) > 72*time.Hour {
			continue
		}
		if a.nombresCache != nombres {
			continue // les nombres doivent être les mêmes
		}
		plusLong := len(mots)
		if len(a.motsCache) > plusLong {
			plusLong = len(a.motsCache)
		}
		if plusLong < 4 && a.titreCache != cible {
			continue // titre court : l'égalité stricte seule compte
		}
		nb := 0
		for _, mot := range a.motsCache {
			if ensemble[mot] {
				nb++
			}
		}
		if nb*10 < plusLong*9 {
			continue // moins de 90 % du titre le plus long
		}
		if nb > meilleurScore {
			meilleur, meilleurScore = i, nb
		}
	}
	return meilleur
}

var accentsTitre = strings.NewReplacer(
	"à", "a", "â", "a", "ä", "a", "á", "a", "ã", "a", "ç", "c",
	"é", "e", "è", "e", "ê", "e", "ë", "e", "î", "i", "ï", "i", "í", "i",
	"ô", "o", "ö", "o", "ó", "o", "õ", "o", "ù", "u", "û", "u", "ü", "u", "ú", "u",
	"ÿ", "y", "ñ", "n", "œ", "oe", "æ", "ae",
)

var reNonAlphanum = regexp.MustCompile(`[^a-z0-9]+`)

func normaliserTitre(titre string) string {
	t := accentsTitre.Replace(strings.ToLower(titre))
	return strings.TrimSpace(reNonAlphanum.ReplaceAllString(t, " "))
}

// purger : rétention 7 jours (30 pour Sécurité, IA, Copieurs), 40
// articles au plus par source, ouverts/masqués oubliés avec l'article.
// Sous verrou.
func (m *Moteur) purger() {
	m.indexInvalide = true
	maintenant := m.maintenant()
	parSource := map[string][]int{}
	gardees := m.etat.Articles[:0]
	for _, a := range m.etat.Articles {
		limite := limiteRetention(a.Sujet, a.SousSujet)
		if maintenant.Sub(a.Date) > limite {
			continue
		}
		parSource[a.SourceID] = append(parSource[a.SourceID], len(gardees))
		gardees = append(gardees, a)
	}
	// 40 par source : les plus récents.
	trop := map[int]bool{}
	for _, indices := range parSource {
		if len(indices) <= articlesParFlux {
			continue
		}
		sort.Slice(indices, func(i, j int) bool {
			return gardees[indices[i]].Date.After(gardees[indices[j]].Date)
		})
		for _, index := range indices[articlesParFlux:] {
			trop[index] = true
		}
	}
	finales := gardees[:0]
	restantes := map[string]bool{}
	for i, a := range gardees {
		if trop[i] {
			continue
		}
		restantes[a.ID] = true
		finales = append(finales, a)
	}
	m.etat.Articles = finales
	for id := range m.etat.Ouverts {
		if !restantes[id] {
			delete(m.etat.Ouverts, id)
		}
	}
	for id := range m.etat.Masques {
		if !restantes[id] {
			delete(m.etat.Masques, id)
		}
	}
}

package systeme

// Lot 16A, partie A : moteur « Mon PC » du collecteur existant (pas de
// 2e collecteur). Rythmes : sécurité et plantages 1 h, disque et
// batterie 6 h, mises à jour et applications 12 h, place 7 jours ou
// sur demande. Premier relevé 2 min après le démarrage. Rien en plein
// écran, rien sur batterie sous 20 % (relevé automatique seulement :
// « Vérifier maintenant » est le geste explicite de l'utilisateur).
// Coffre verrouillé = pas de relevé, même garde que les actualités.
// Une section en échec n'empêche pas les autres et l'état dit
// pourquoi, en français. Alertes : même canal que le lot 8 (bulles,
// une par cause et par jour, alertes.jsonl), réglages persistés côté
// Go. Au premier relevé, les faits anciens s'affichent sans alerte.

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"log"
	"os"
	"path/filepath"
	"runtime/debug"
	"slices"
	"sort"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"marexgen/win/socle"
)

// interneSante : mémoire entre relevés, jamais montrée à l'écran
// (<données>/systeme/sante-interne.json). Aucune donnée personnelle :
// dates et titres de mises à jour seulement.
type interneSante struct {
	PremierReleveFait bool                 `json:"premierReleveFait"`
	RedemarrageDepuis time.Time            `json:"redemarrageDepuis,omitempty"`
	MajSecuriteVues   map[string]time.Time `json:"majSecuriteVues,omitempty"`
	// Signatures déjà alertées pour les événements (un écran bleu
	// ancien ne doit pas sonner tous les jours) : date du dernier
	// événement alerté, par cause.
	// PlantagesInitialise : signatures des faits présents au 1er
	// relevé COMPLET des plantages (applis et système lus),
	// enregistrées sans alerter. Tant que c'est faux, aucune
	// alerte d'événement ne part.
	PlantagesInitialise bool              `json:"plantagesInitialise,omitempty"`
	EcranBleuAlerte     string            `json:"ecranBleuAlerte,omitempty"`
	ArretsAlerte        string            `json:"arretsAlerte,omitempty"`
	ApplisAlerte        map[string]string `json:"applisAlerte,omitempty"`
	// Lot 16B : essai rapide winget unique après un premier délai de 3 min ;
	// signatures des appareils en erreur (pour « nouvel appareil ») ;
	// conseils ignorés 30 jours ; bulle du bilan déjà montrée (date du lundi).
	ApplisReessaiRapide     bool                     `json:"applisReessaiRapide,omitempty"`
	AppareilsInitialise     bool                     `json:"appareilsInitialise,omitempty"`
	AppareilsAlerte         map[string]string        `json:"appareilsAlerte,omitempty"`
	ConseilsIgnores         map[string]conseilIgnore `json:"conseilsIgnores,omitempty"`
	DerniereBulleBilan      string                   `json:"derniereBulleBilan,omitempty"`
	ImprimantesInitialiseLe time.Time                `json:"imprimantesInitialiseLe,omitempty"`
}

// racinePlace : un poste de place à mesurer (chemin réel, jamais
// écrit dans l'état : seuls Cle/Nom relatifs y figurent).
type racinePlace struct {
	cle, nom, chemin string
	nettoyable       bool
	note             string
	top              bool // AppData\Local : 10 plus gros dossiers
}

// champsSante : état du moteur, greffé sur le Collecteur existant.
type champsSante struct {
	// Sondes posées par l'app (nil = toujours déverrouillé).
	Deverrouille func() bool
	// Emettre : événement vers l'écran (« monpc:maj », niveau seul ;
	// l'écran relit l'état par le binding, gardé par le coffre).
	Emettre func(nom string, donnees ...any)
	// NotifierCible : bulle avec cible de clic (ex. « monpc ») ; nil = notifier.
	NotifierCible func(titre, corps, cible string)

	// Cache du bilan de la semaine (5 min), calculé hors du verrou santeMu.
	bilanMu      sync.Mutex
	bilanCache   BilanSemaine
	bilanCacheLe time.Time
	bilanCacheOK bool

	delaiPremierSante time.Duration
	intervalleSante   time.Duration

	santeMu        sync.Mutex
	etatSante      EtatSante
	etatCharge     bool
	interne        interneSante
	interneCharge  bool
	reglages       ReglagesAlertesSante
	reglagesCharge bool
	dernierManuel  time.Time
	aRelire        []string // sections à relire après une réparation du Gardien

	enCoursSante atomic.Bool
	ctxSante     context.Context
	annulerSante context.CancelFunc
	travauxSante sync.WaitGroup
	fermeSante   atomic.Bool

	// placeRacines : injectable (tests) ; nil = dossiers Windows.
	placeRacines func() []racinePlace
	// delaisSante : délais maximaux par section (tests) ; nil = ceux
	// de sectionsSante.
	delaisSante map[string]time.Duration
}

func (c *Collecteur) initSante() {
	if c.ctxSante == nil {
		c.ctxSante, c.annulerSante = context.WithCancel(context.Background())
	}
	if c.delaiPremierSante == 0 {
		c.delaiPremierSante = DelaiPremierReleveSante
	}
	if c.intervalleSante == 0 {
		c.intervalleSante = time.Minute
	}
}

func (c *Collecteur) sourceSante() SourceSante {
	if c.source == nil {
		return nil
	}
	if s, ok := c.source.(SourceSante); ok {
		return s
	}
	return nil
}

func (c *Collecteur) deverrouilleSante() bool {
	return c.Deverrouille == nil || c.Deverrouille()
}

// boucleSante : lancée par Demarrer, arrêtée par stop (fermeture de
// l'app) qui annule aussi le contexte des relevés en cours.
func (c *Collecteur) boucleSante(stop <-chan struct{}) {
	c.initSante()
	select {
	case <-stop:
		c.annulerSante()
		return
	case <-time.After(c.delaiPremierSante):
	}
	for {
		c.sansPanique("santé", func() {
			c.verifierBilanSemaine()
			if dues := c.sectionsDues(); len(dues) > 0 && c.peutReleverAuto() {
				c.lancerReleve(dues, false)
			}
		})
		select {
		case <-stop:
			c.annulerSante()
			return
		case <-time.After(c.intervalleSante):
		}
	}
}

// FermerSante : annule les relevés en cours (scripts PowerShell et
// parcours de place s'arrêtent), attend 2 s au plus. Appelé par
// App.Fermer, comme les actualités.
func (c *Collecteur) FermerSante() {
	if !c.fermeSante.CompareAndSwap(false, true) {
		return
	}
	c.initSante()
	c.annulerSante()
	fini := make(chan struct{})
	go func() {
		defer socle.Rattraper("fin des relevés")
		c.travauxSante.Wait()
		close(fini)
	}()
	select {
	case <-fini:
	case <-time.After(2 * time.Second):
	}
}

// peutReleverAuto : gardes du relevé automatique. Coffre verrouillé,
// plein écran, batterie sous 20 % hors secteur : on reporte (le
// prochain passage réessaiera). Batterie illisible ou plein écran
// inconnu : on relève.
func (c *Collecteur) peutReleverAuto() bool {
	if !c.deverrouilleSante() {
		return false
	}
	src := c.sourceSante()
	if src == nil {
		return false
	}
	if plein, err := src.PleinEcran(); err == nil && plein {
		return false
	}
	if pourcent, surSecteur, lisible := src.BatterieCharge(); lisible && !surSecteur && pourcent < 20 {
		return false
	}
	return true
}

// PleinEcran (lot 16E) : réutilise la détection 16A pour le Gardien
// (alerte en attente pendant un plein écran). Erreur = inconnu.
func (c *Collecteur) PleinEcran() (bool, error) {
	src := c.sourceSante()
	if src == nil {
		return false, errors.New("source santé absente")
	}
	return src.PleinEcran()
}

// PeutReleverAuto (lot 16E) : mêmes conditions que les relevés 16A pour
// les diagnostics d'arrière-plan du Gardien.
func (c *Collecteur) PeutReleverAuto() bool { return c.peutReleverAuto() }

// sectionsDues : sections dont le rythme est écoulé (jamais relevées =
// dues, place comprise : premier relevé complet, en arrière-plan).
// Une section en échec est réessayée après 1 h, pas après son rythme
// complet (7 jours pour la place).
func (c *Collecteur) sectionsDues() []string {
	etat := c.EtatSante()
	maintenant := c.maintenant()
	var dues []string
	for _, s := range sectionsSante {
		b := etat.baseDe(s.cle)
		switch {
		case b == nil || (b.ReleveLe.IsZero() && b.EssaiLe.IsZero()):
			dues = append(dues, s.cle)
		case b.Erreur != "":
			dernierEssai := b.EssaiLe
			if dernierEssai.IsZero() {
				dernierEssai = b.ReleveLe
			}
			if s.cle == CleApplis {
				c.santeMu.Lock()
				c.chargerInterneVerrouille()
				rapide := c.interne.ApplisReessaiRapide
				c.santeMu.Unlock()
				if rapide {
					if maintenant.Sub(dernierEssai) >= 5*time.Minute {
						dues = append(dues, s.cle)
					}
					continue
				}
			}
			if maintenant.Sub(dernierEssai) >= time.Hour {
				dues = append(dues, s.cle)
			}
		case b.ReleveLe.IsZero() || maintenant.Sub(b.ReleveLe) >= s.rythme:
			dues = append(dues, s.cle)
		}
	}
	return dues
}

// VerifierMaintenant : bouton « Vérifier maintenant » — force toutes
// les sections, place comprise. Anti-spam : un relevé à la fois, et
// au plus un départ manuel par minute. Vrai si un relevé part.
// Coffre verrouillé : rien ne part.
func (c *Collecteur) VerifierMaintenant() bool {
	if !c.deverrouilleSante() || c.fermeSante.Load() {
		return false
	}
	c.santeMu.Lock()
	if !c.dernierManuel.IsZero() && c.maintenant().Sub(c.dernierManuel) < antiSpamVerifier {
		c.santeMu.Unlock()
		return false
	}
	c.santeMu.Unlock()
	cles := make([]string, 0, len(sectionsSante))
	for _, s := range sectionsSante {
		cles = append(cles, s.cle)
	}
	if !c.lancerReleve(cles, true) {
		return false
	}
	c.santeMu.Lock()
	c.dernierManuel = c.maintenant()
	c.santeMu.Unlock()
	return true
}

// RelireSections : relit tout de suite les sections touchées par une
// réparation du Gardien, sans attendre leur rythme ni compter comme un
// « Vérifier maintenant ». Un relevé tourne déjà : elles sont relues
// juste après lui. Avant le premier relevé complet, rien à relire.
func (c *Collecteur) RelireSections(cles ...string) {
	if len(cles) == 0 || !c.deverrouilleSante() || c.fermeSante.Load() ||
		!c.chargerInterne().PremierReleveFait {
		return
	}
	c.santeMu.Lock()
	for _, cle := range cles {
		if !slices.Contains(c.aRelire, cle) {
			c.aRelire = append(c.aRelire, cle)
		}
	}
	c.santeMu.Unlock()
	c.relireEnAttente()
}

// relireEnAttente : la liste n'est vidée que par le relevé qui part. Si
// un autre tourne, il repasse ici à sa fin : aucune demande perdue.
func (c *Collecteur) relireEnAttente() {
	c.santeMu.Lock()
	reste := len(c.aRelire) > 0
	c.santeMu.Unlock()
	if reste && c.deverrouilleSante() {
		c.lancerReleve(nil, false)
	}
}

// lancerReleve : relevé en arrière-plan, un seul à la fois.
func (c *Collecteur) lancerReleve(cles []string, manuel bool) bool {
	c.initSante()
	if c.fermeSante.Load() || !c.enCoursSante.CompareAndSwap(false, true) {
		return false
	}
	c.travauxSante.Add(1)
	go func() {
		defer socle.Rattraper("relevé du PC")
		defer c.travauxSante.Done()
		defer c.relireEnAttente()
		defer c.enCoursSante.Store(false)
		c.santeMu.Lock()
		for _, cle := range c.aRelire {
			if !slices.Contains(cles, cle) {
				cles = append(cles, cle)
			}
		}
		c.aRelire = nil
		c.santeMu.Unlock()
		c.sansPanique("santé", func() { c.releverSections(cles) })
		if c.Emettre != nil {
			c.Emettre("monpc:maj", c.EtatSante().Niveau)
		}
	}()
	return true
}

// releverSections : synchrone (tests, et corps du relevé de fond).
// Chaque section a son délai maximal ; un échec est noté dans l'état
// avec sa raison en français et n'empêche pas les suivantes.
// Fermeture pendant un relevé : on s'arrête sans marquer d'erreur.
func (c *Collecteur) releverSections(cles []string) {
	c.initSante()
	premier := !c.chargerInterne().PremierReleveFait
	for _, cle := range cles {
		if c.ctxSante.Err() != nil {
			return
		}
		c.releverSection(cle)
	}
	if premier && c.ctxSante.Err() == nil {
		c.santeMu.Lock()
		c.interne.PremierReleveFait = true
		c.sauverInterne()
		c.santeMu.Unlock()
		// Faits anciens affichés, sans alerte : rien à évaluer.
		return
	}
	c.evaluerAlertesSante()
}

func (c *Collecteur) releverSection(cle string) {
	var delai time.Duration
	for _, s := range sectionsSante {
		if s.cle == cle {
			delai = s.delaiMax
		}
	}
	if d, ok := c.delaisSante[cle]; ok {
		delai = d
	}
	ctx, annuler := context.WithTimeout(c.ctxSante, delai)
	defer annuler()
	maintenant := c.maintenant()
	essaiRapideWinget := false
	if cle == CleApplis {
		c.santeMu.Lock()
		c.chargerInterneVerrouille()
		if c.interne.ApplisReessaiRapide {
			essaiRapideWinget = true
			c.interne.ApplisReessaiRapide = false
			c.sauverInterne()
		}
		c.santeMu.Unlock()
	}
	err := c.lireSectionSure(ctx, cle, maintenant)
	if c.ctxSante.Err() != nil {
		return // fermeture : pas une erreur de section
	}
	if err != nil {
		raison := raisonSection(err, delai)
		log.Printf("santé du PC : section %s : %v", cle, err)
		if cle == CleApplis && errors.Is(err, context.DeadlineExceeded) && !essaiRapideWinget {
			c.santeMu.Lock()
			c.chargerInterneVerrouille()
			c.interne.ApplisReessaiRapide = true
			c.sauverInterne()
			c.santeMu.Unlock()
		}
		c.santeMu.Lock()
		c.chargerEtat()
		if b := c.etatSante.baseDe(cle); b != nil {
			ancien := b.Niveau
			releveAvant := b.ReleveLe
			b.Niveau = "inconnu"
			b.Erreur = raison
			b.Phrase = "Je n'ai pas pu lire cette partie."
			// Dernier essai ≠ dernier relevé réussi : ReleveLe
			// garde l'heure du dernier succès (la page l'affiche),
			// EssaiLe date cet échec (réessai après 1 h). Le
			// détail précédent, place comprise, reste affiché.
			b.EssaiLe = maintenant
			b.Present = true
			c.noterChangement(cle, ancien, releveAvant, maintenant)
		}
		c.etatSante.calculerGeneral()
		c.sauverEtat()
		c.santeMu.Unlock()
		if c.Emettre != nil {
			c.Emettre("monpc:maj", c.EtatSante().Niveau)
		}
		return
	}
	if c.Emettre != nil {
		c.Emettre("monpc:maj", c.EtatSante().Niveau)
	}
}

// lireSectionSure : une panique dans une section devient une erreur de
// cette section ; les suivantes sont lues quand même. Le détail va au
// journal local, l'écran garde une raison en français.
func (c *Collecteur) lireSectionSure(ctx context.Context, cle string, maintenant time.Time) (err error) {
	defer func() {
		if r := recover(); r != nil {
			log.Printf("santé du PC : section %s : panique récupérée : %v\n%s", cle, r, debug.Stack())
			err = errors.New("erreur interne pendant la lecture")
		}
	}()
	return c.lireSection(ctx, cle, maintenant)
}

// lireSection : lit et range une section. Erreur = section illisible.
func (c *Collecteur) lireSection(ctx context.Context, cle string, maintenant time.Time) error {
	if cle == ClePlace {
		sec, err := c.mesurerPlace(ctx)
		if err != nil {
			return err
		}
		c.rangerSection(cle, maintenant, func(e *EtatSante) {
			base := e.Place.BaseSection
			e.Place = sec
			e.Place.BaseSection = fusionBase(base, sec.BaseSection, maintenant)
		})
		return nil
	}
	src := c.sourceSante()
	if src == nil {
		return errors.New("lecture du PC indisponible hors Windows")
	}
	switch cle {
	case CleMaj:
		brut, err := src.MajWindows(ctx)
		if err != nil {
			return err
		}
		c.santeMu.Lock()
		c.chargerInterneVerrouille()
		premiereVue := c.interne.MajSecuriteVues
		c.santeMu.Unlock()
		sec, enAttente, err := analyserMaj(brut, maintenant, premiereVue)
		if err != nil {
			return err
		}
		c.santeMu.Lock()
		c.chargerInterneVerrouille()
		if c.interne.MajSecuriteVues == nil {
			c.interne.MajSecuriteVues = map[string]time.Time{}
		}
		for _, item := range sec.Securite {
			if _, ok := c.interne.MajSecuriteVues[item.Titre]; !ok {
				depuis := item.Date
				if depuis.IsZero() {
					depuis = maintenant
				}
				c.interne.MajSecuriteVues[item.Titre] = depuis
			}
		}
		// Purge des titres disparus (installés) : la mémoire ne
		// garde que ce qui est encore en attente.
		encore := map[string]bool{}
		for _, item := range sec.Securite {
			encore[item.Titre] = true
		}
		for titre := range c.interne.MajSecuriteVues {
			if !encore[titre] {
				delete(c.interne.MajSecuriteVues, titre)
			}
		}
		if enAttente {
			if c.interne.RedemarrageDepuis.IsZero() {
				c.interne.RedemarrageDepuis = maintenant
			}
		} else {
			c.interne.RedemarrageDepuis = time.Time{}
		}
		sec.RedemarrageDepuis = c.interne.RedemarrageDepuis
		sec.RedemarrageJours = joursDepuis(sec.RedemarrageDepuis, maintenant)
		c.sauverInterne()
		c.santeMu.Unlock()
		phraseMaj(&sec)
		c.rangerSection(cle, maintenant, func(e *EtatSante) {
			base := e.Maj.BaseSection
			e.Maj = sec
			e.Maj.BaseSection = fusionBase(base, sec.BaseSection, maintenant)
		})
	case CleApplis:
		brut, err := src.ApplisWinget(ctx)
		if errors.Is(err, ErrWingetAbsent) {
			sec := SectionApplis{Etat: "winget-absent", Prioritaires: []AppliMaj{}, Autres: []AppliMaj{}}
			sec.Niveau = "inconnu"
			sec.Phrase = "winget est absent de ce PC, je ne peux pas vérifier les applications."
			sec.Erreur = "winget (le gestionnaire d'applications de Windows) n'est pas installé."
			c.rangerSection(cle, maintenant, func(e *EtatSante) {
				base := e.Applis.BaseSection
				e.Applis = sec
				e.Applis.BaseSection = fusionBase(base, sec.BaseSection, maintenant)
			})
			return nil
		}
		if err != nil {
			return err
		}
		sec, err := analyserApplis(brut)
		if err != nil {
			return err
		}
		c.rangerSection(cle, maintenant, func(e *EtatSante) {
			base := e.Applis.BaseSection
			e.Applis = sec
			e.Applis.BaseSection = fusionBase(base, sec.BaseSection, maintenant)
		})
	case CleSecurite:
		brut, err := src.Securite(ctx)
		if err != nil {
			return err
		}
		sec, err := analyserSecurite(brut, maintenant)
		if err != nil {
			return err
		}
		c.rangerSection(cle, maintenant, func(e *EtatSante) {
			base := e.Securite.BaseSection
			e.Securite = sec
			e.Securite.BaseSection = fusionBase(base, sec.BaseSection, maintenant)
		})
	case CleDisque:
		brut, err := src.DisquesPhysiques(ctx)
		if err != nil {
			return err
		}
		sec, err := analyserDisques(brut)
		if err != nil {
			return err
		}
		c.rangerSection(cle, maintenant, func(e *EtatSante) {
			base := e.Disque.BaseSection
			e.Disque = sec
			e.Disque.BaseSection = fusionBase(base, sec.BaseSection, maintenant)
		})
	case CleBatterie:
		brut, err := src.Batterie(ctx)
		if err != nil {
			return err
		}
		sec, err := analyserBatterie(brut)
		if err != nil {
			return err
		}
		c.rangerSection(cle, maintenant, func(e *EtatSante) {
			base := e.Batterie.BaseSection
			e.Batterie = sec
			e.Batterie.BaseSection = fusionBase(base, sec.BaseSection, maintenant)
		})
	case ClePlantages:
		brut, err := src.Plantages(ctx)
		if err != nil {
			return err
		}
		sec, err := analyserPlantages(brut, maintenant)
		if err != nil {
			return err
		}
		c.initialiserSignaturesPlantages(sec)
		c.rangerSection(cle, maintenant, func(e *EtatSante) {
			base := e.Plantages.BaseSection
			e.Plantages = sec
			e.Plantages.BaseSection = fusionBase(base, sec.BaseSection, maintenant)
		})
	case CleReseau:
		brut, err := src.Reseau(ctx)
		if err != nil {
			return err
		}
		sec, err := analyserReseau(brut, maintenant)
		if err != nil {
			return err
		}
		c.rangerSection(cle, maintenant, func(e *EtatSante) {
			base := e.Reseau.BaseSection
			e.Reseau = sec
			e.Reseau.BaseSection = fusionBase(base, sec.BaseSection, maintenant)
		})
	case CleImprimantes:
		brut, err := src.Imprimantes(ctx)
		if err != nil {
			return err
		}
		sec, err := analyserImprimantes(brut, maintenant)
		if err != nil {
			return err
		}
		c.santeMu.Lock()
		c.chargerInterneVerrouille()
		if c.interne.ImprimantesInitialiseLe.IsZero() {
			c.interne.ImprimantesInitialiseLe = maintenant
			c.sauverInterne()
		}
		c.santeMu.Unlock()
		c.rangerSection(cle, maintenant, func(e *EtatSante) {
			base := e.Imprimantes.BaseSection
			e.Imprimantes = sec
			e.Imprimantes.BaseSection = fusionBase(base, sec.BaseSection, maintenant)
		})
	case CleAppareils:
		brut, err := src.Appareils(ctx)
		if err != nil {
			return err
		}
		sec, err := analyserAppareils(brut)
		if err != nil {
			return err
		}
		c.initialiserSignaturesAppareils(sec)
		c.rangerSection(cle, maintenant, func(e *EtatSante) {
			base := e.Appareils.BaseSection
			e.Appareils = sec
			e.Appareils.BaseSection = fusionBase(base, sec.BaseSection, maintenant)
		})
	default:
		return fmt.Errorf("section inconnue %q", cle)
	}
	return nil
}

// initialiserSignaturesPlantages : à la fin du 1er relevé COMPLET
// des plantages (les deux lectures, applis et système, réussies),
// enregistrer les signatures présentes sans alerter : ensuite, seul
// un événement plus récent alerte. Si la section échoue ou si une
// partie du journal est illisible au 1er relevé, l'initialisation
// attend le premier relevé complet — sinon les vieux faits de la
// partie illisible alerteraient au relevé suivant.
func (c *Collecteur) initialiserSignaturesPlantages(sec SectionPlantages) {
	if sec.ApplisIllisible || sec.SystemeIllisible {
		return
	}
	c.santeMu.Lock()
	defer c.santeMu.Unlock()
	c.chargerInterneVerrouille()
	if c.interne.PlantagesInitialise {
		return
	}
	c.interne.PlantagesInitialise = true
	for _, a := range sec.Arrets {
		if a.EcranBleu {
			c.interne.EcranBleuAlerte = a.Date.Format(time.RFC3339)
			break
		}
	}
	if len(sec.Arrets) > 0 {
		c.interne.ArretsAlerte = sec.Arrets[0].Date.Format(time.RFC3339)
	}
	if c.interne.ApplisAlerte == nil {
		c.interne.ApplisAlerte = map[string]string{}
	}
	for _, a := range sec.Applis {
		c.interne.ApplisAlerte[a.Nom] = a.DerniereDate.Format(time.RFC3339)
	}
	c.sauverInterne()
}

// initialiserSignaturesAppareils : au premier relevé complet des appareils,
// enregistrer les erreurs présentes sans alerter ; ensuite seules les
// nouvelles erreurs ou un code changé alertent. Un appareil revenu à la
// normale sort de la mémoire (une nouvelle panne alertera).
func (c *Collecteur) initialiserSignaturesAppareils(sec SectionAppareils) {
	c.santeMu.Lock()
	defer c.santeMu.Unlock()
	c.chargerInterneVerrouille()
	if !c.interne.AppareilsInitialise {
		c.interne.AppareilsInitialise = true
		c.interne.AppareilsAlerte = map[string]string{}
		for _, a := range sec.Appareils {
			if !a.Information {
				c.interne.AppareilsAlerte[a.Nom] = fmt.Sprintf("%d:%s", a.Code, a.Nom)
			}
		}
		c.sauverInterne()
		return
	}
	if c.interne.AppareilsAlerte == nil {
		c.interne.AppareilsAlerte = map[string]string{}
	}
	presents := map[string]bool{}
	for _, a := range sec.Appareils {
		if !a.Information {
			presents[a.Nom] = true
		}
	}
	change := false
	for nom := range c.interne.AppareilsAlerte {
		if !presents[nom] {
			delete(c.interne.AppareilsAlerte, nom)
			change = true
		}
	}
	if change {
		c.sauverInterne()
	}
}

// fusionBase : garde cle/nom, prend niveau/phrase/erreur/present du
// nouveau relevé, date le relevé.
func fusionBase(ancienne, nouvelle BaseSection, maintenant time.Time) BaseSection {
	nouvelle.Cle = ancienne.Cle
	nouvelle.Nom = ancienne.Nom
	nouvelle.ReleveLe = maintenant
	nouvelle.EssaiLe = maintenant
	if nouvelle.Niveau == "" {
		nouvelle.Niveau = "inconnu"
	}
	// Present : vrai par défaut ; seule la batterie absente le met à
	// faux explicitement (niveau "absent").
	nouvelle.Present = nouvelle.Niveau != "absent"
	return nouvelle
}

// rangerSection : range le résultat, note le changement d'état,
// recalcule l'ensemble et écrit sante.json.
func (c *Collecteur) rangerSection(cle string, maintenant time.Time, ranger func(*EtatSante)) {
	c.santeMu.Lock()
	defer c.santeMu.Unlock()
	c.chargerEtat()
	ancien, releveAvant := "", time.Time{}
	if b := c.etatSante.baseDe(cle); b != nil {
		ancien, releveAvant = b.Niveau, b.ReleveLe
	}
	ranger(&c.etatSante)
	c.noterChangement(cle, ancien, releveAvant, maintenant)
	c.etatSante.calculerGeneral()
	c.sauverEtat()
}

// noterChangement : historique 30 jours, changements de niveau
// seulement. Le tout premier relevé d'une section (jamais relevée)
// n'est pas un « changement ». Appelé sous santeMu.
func (c *Collecteur) noterChangement(cle, ancien string, releveAvant, maintenant time.Time) {
	b := c.etatSante.baseDe(cle)
	if b == nil || releveAvant.IsZero() || ancien == "" || ancien == b.Niveau {
		c.purgerHistorique(maintenant)
		return
	}
	c.etatSante.Historique = append(c.etatSante.Historique, ChangementEtat{
		Date: maintenant, Section: cle, De: ancien, A: b.Niveau, Phrase: b.Phrase,
	})
	c.purgerHistorique(maintenant)
}

func (c *Collecteur) purgerHistorique(maintenant time.Time) {
	limite := maintenant.AddDate(0, 0, -30)
	garde := c.etatSante.Historique[:0]
	for _, h := range c.etatSante.Historique {
		if !h.Date.Before(limite) {
			garde = append(garde, h)
		}
	}
	if len(garde) > 200 {
		garde = garde[len(garde)-200:]
	}
	c.etatSante.Historique = garde
}

// raisonSection : raison d'échec en français, sans chemin ni nom
// d'utilisateur (le détail technique reste dans le journal local).
func dureeDelaiLisible(d time.Duration) string {
	if d >= time.Minute {
		total := int((d + 30*time.Second) / time.Minute)
		return pluriel(total, "minute", "minutes")
	}
	if d >= time.Second {
		total := int((d + 500*time.Millisecond) / time.Second)
		return pluriel(total, "seconde", "secondes")
	}
	if d >= time.Millisecond {
		total := int((d + 500*time.Microsecond) / time.Millisecond)
		return pluriel(total, "milliseconde", "millisecondes")
	}
	return "un instant"
}

func raisonSection(err error, delai time.Duration) string {
	switch {
	case errors.Is(err, context.DeadlineExceeded):
		return fmt.Sprintf("Délai dépassé (%s) : Windows n'a pas répondu à temps pour cette partie.",
			dureeDelaiLisible(delai))
	case errors.Is(err, context.Canceled):
		return "Relevé interrompu."
	default:
		return "Lecture impossible : " + propre(err.Error()) + "."
	}
}

// ── état, réglages, mémoire : fichiers ───────────────────────────────────────

func (c *Collecteur) cheminSante() string {
	return filepath.Join(c.dossier, "sante.json")
}

// EtatSante : photographie pour l'écran (dernier relevé connu, lu du
// disque au premier appel : la page s'affiche sans attendre).
func (c *Collecteur) EtatSante() EtatSante {
	c.santeMu.Lock()
	c.chargerEtat()
	// Copie profonde (JSON) : l'appelant sérialise hors verrou
	// pendant qu'un relevé range ses résultats.
	brut, _ := json.Marshal(c.etatSante)
	var etat EtatSante
	if err := json.Unmarshal(brut, &etat); err != nil {
		etat = etatSanteInitial()
	}
	etat.EnCours = c.enCoursSante.Load()
	etat.Verrouille = false
	reglages := c.chargerReglages()
	etat.Reglages = &reglages
	etat.calculerGeneral()
	maintenant := c.maintenant()
	c.chargerInterneVerrouille()
	etat.Conseils = calculerConseils(etat, c.interne.ConseilsIgnores, maintenant)
	c.santeMu.Unlock()
	// Le bilan (lecture des 7 fichiers d'activité) est calculé hors verrou
	// et gardé 5 min.
	etat.Bilan = c.bilanSemaineCache(etat, maintenant)
	return etat
}

func (c *Collecteur) bilanSemaineCache(etat EtatSante, maintenant time.Time) *BilanSemaine {
	c.bilanMu.Lock()
	defer c.bilanMu.Unlock()
	if c.bilanCacheOK && !maintenant.Before(c.bilanCacheLe) &&
		maintenant.Sub(c.bilanCacheLe) < 5*time.Minute {
		copie := c.bilanCache
		return &copie
	}
	b := construireBilan(c.dossier, etat, maintenant)
	c.bilanCache = b
	c.bilanCacheLe = maintenant
	c.bilanCacheOK = true
	copie := b
	return &copie
}

// chargerEtat : une fois, sous santeMu. Fichier absent/illisible =
// état initial inconnu (jamais vert fabriqué).
func (c *Collecteur) chargerEtat() {
	if c.etatCharge {
		return
	}
	c.etatCharge = true
	c.etatSante = etatSanteInitial()
	brut, err := os.ReadFile(c.cheminSante())
	if err != nil {
		return
	}
	var etat EtatSante
	if err := json.Unmarshal(brut, &etat); err != nil {
		log.Printf("santé du PC : sante.json illisible (%v) : relevé refait", err)
		return
	}
	// Complète les champs absents d'un fichier plus ancien.
	initial := etatSanteInitial()
	for _, s := range sectionsSante {
		b, ref := etat.baseDe(s.cle), initial.baseDe(s.cle)
		if b.Cle == "" {
			*b = *ref
		}
	}
	if etat.Historique == nil {
		etat.Historique = []ChangementEtat{}
	}
	etat.Reglages = nil
	etat.Conseils = nil
	etat.Bilan = nil
	if etat.Imprimantes.Imprimantes == nil {
		etat.Imprimantes.Imprimantes = []Imprimante{}
	}
	if etat.Imprimantes.Virtuelles == nil {
		etat.Imprimantes.Virtuelles = []Imprimante{}
	}
	if etat.Appareils.Appareils == nil {
		etat.Appareils.Appareils = []AppareilErreur{}
	}
	etat.EnCours = false
	etat.Verrouille = false
	c.etatSante = etat
	c.etatSante.calculerGeneral()
}

// sauverEtat : sante.json atomique, sous santeMu. Ni réglages ni
// drapeaux d'écran dans le fichier.
func (c *Collecteur) sauverEtat() {
	etat := c.etatSante
	etat.Reglages = nil
	etat.Conseils = nil
	etat.Bilan = nil
	etat.EnCours = false
	etat.Verrouille = false
	etat.calculerGeneral()
	brut, err := json.MarshalIndent(etat, "", " ")
	if err != nil {
		log.Printf("santé du PC : encodage : %v", err)
		return
	}
	if err := EcrireAtomique(c.cheminSante(), brut); err != nil {
		log.Printf("santé du PC : sante.json : %v", err)
	}
}

func (c *Collecteur) chargerInterne() interneSante {
	c.santeMu.Lock()
	defer c.santeMu.Unlock()
	return c.chargerInterneVerrouille()
}

// chargerInterneVerrouille : sous santeMu.
func (c *Collecteur) chargerInterneVerrouille() interneSante {
	if !c.interneCharge {
		c.interneCharge = true
		if brut, err := os.ReadFile(filepath.Join(c.dossier, "sante-interne.json")); err == nil {
			if err := json.Unmarshal(brut, &c.interne); err != nil {
				log.Printf("santé du PC : sante-interne.json illisible (%v)", err)
				c.interne = interneSante{}
			}
		}
	}
	return c.interne
}

// sauverInterne : sous santeMu.
func (c *Collecteur) sauverInterne() {
	if brut, err := json.MarshalIndent(c.interne, "", " "); err == nil {
		if err := EcrireAtomique(filepath.Join(c.dossier, "sante-interne.json"), brut); err != nil {
			log.Printf("santé du PC : sante-interne.json : %v", err)
		}
	}
}

// ReglagesAlertes : réglages courants (défauts si fichier absent).
func (c *Collecteur) ReglagesAlertes() ReglagesAlertesSante {
	c.santeMu.Lock()
	defer c.santeMu.Unlock()
	return c.chargerReglages()
}

// chargerReglages : sous santeMu. Le fichier est relu à chaque appel
// d'écran seulement via le cache ; DefinirReglagesAlertes le met à
// jour.
func (c *Collecteur) chargerReglages() ReglagesAlertesSante {
	if !c.reglagesCharge {
		c.reglagesCharge = true
		c.reglages = reglagesAlertesDefaut()
		if brut, err := os.ReadFile(filepath.Join(c.dossier, "reglages-alertes-sante.json")); err == nil {
			// Désérialisé par-dessus les défauts : une case absente
			// garde son défaut (active), une case fausse reste fausse.
			if err := json.Unmarshal(brut, &c.reglages); err != nil {
				log.Printf("santé du PC : réglages d'alertes illisibles (%v) : défauts", err)
				c.reglages = reglagesAlertesDefaut()
			}
		}
	}
	return c.reglages
}

// DefinirReglagesAlertes : persiste les réglages (Paramètres > Mon
// PC) et rend l'état courant.
func (c *Collecteur) DefinirReglagesAlertes(r ReglagesAlertesSante) ReglagesAlertesSante {
	c.santeMu.Lock()
	defer c.santeMu.Unlock()
	c.reglagesCharge = true
	c.reglages = r
	if brut, err := json.MarshalIndent(r, "", " "); err == nil {
		if err := EcrireAtomique(filepath.Join(c.dossier, "reglages-alertes-sante.json"), brut); err != nil {
			log.Printf("santé du PC : réglages d'alertes : %v", err)
		}
	}
	return c.reglages
}

// IgnorerConseil : masque un conseil 30 jours (sauf gravité en hausse) et
// rend l'état à jour. Le moteur persiste la décision dans sante-interne.json.
func (c *Collecteur) IgnorerConseil(id string) EtatSante {
	etat := c.EtatSante()
	grav := 0
	trouve := false
	for _, co := range etat.Conseils {
		if co.ID == id {
			grav = co.Gravite
			trouve = true
			break
		}
	}
	if trouve {
		c.santeMu.Lock()
		c.chargerInterneVerrouille()
		if c.interne.ConseilsIgnores == nil {
			c.interne.ConseilsIgnores = map[string]conseilIgnore{}
		}
		c.interne.ConseilsIgnores[id] = conseilIgnore{Date: c.maintenant(), Gravite: grav}
		c.sauverInterne()
		c.santeMu.Unlock()
	}
	return c.EtatSante()
}

// verifierBilanSemaine : une bulle par semaine, le lundi, à la première
// ouverture (coffre déverrouillé, réglage actif). Cible de clic « monpc ».
func (c *Collecteur) verifierBilanSemaine() {
	if !c.deverrouilleSante() || c.fermeSante.Load() {
		return
	}
	reglages := c.ReglagesAlertes()
	if reglages.ToutCouper || !reglages.BilanSemaineBulle {
		return
	}
	maintenant := c.maintenant()
	if maintenant.Weekday() != time.Monday || maintenant.Hour() < 8 {
		return
	}
	if src := c.sourceSante(); src != nil {
		if plein, err := src.PleinEcran(); err == nil && plein {
			return
		}
	}
	cle := maintenant.Format("2006-01-02")
	c.santeMu.Lock()
	c.chargerInterneVerrouille()
	if c.interne.DerniereBulleBilan == cle {
		c.santeMu.Unlock()
		return
	}
	c.interne.DerniereBulleBilan = cle
	c.sauverInterne()
	c.santeMu.Unlock()
	titre := "Mon PC — bilan de la semaine"
	corps := "Ton bilan de la semaine est prêt dans Mon PC."
	if c.NotifierCible != nil {
		c.NotifierCible(titre, corps, "monpc")
	} else if c.notifier != nil {
		c.notifier(titre, corps)
	}
}

// ── alertes « Mon PC » (lot 8 : une par cause et par jour) ───────────────────

func (c *Collecteur) evaluerAlertesSante() {
	reglages := c.ReglagesAlertes()
	if reglages.ToutCouper {
		return
	}
	etat := c.EtatSante()
	maintenant := c.maintenant()

	if reglages.AucunAntivirus && aucunAntivirusActif(etat.Securite) &&
		!etat.Securite.AntivirusIllisible &&
		etat.Securite.ReleveLe != (time.Time{}) && etat.Securite.Erreur == "" {
		c.alerter("sante-aucun-antivirus", "Mon PC : aucun antivirus actif",
			"Aucun antivirus actif : ce PC n'est pas protégé.")
	}
	if reglages.PareFeuCoupe && pareFeuCoupe(etat.Securite) &&
		!etat.Securite.PareFeuIllisible && etat.Securite.Erreur == "" {
		c.alerter("sante-parefeu-coupe", "Mon PC : pare-feu coupé",
			"Un profil du pare-feu Windows est coupé.")
	}
	if reglages.DisqueNonSain && etat.Disque.Niveau == "rouge" {
		c.alerter("sante-disque", "Mon PC : disque non sain", etat.Disque.Phrase)
	}
	if reglages.RedemarrageEnAttente && etat.Maj.RedemarrageEnAttente &&
		etat.Maj.RedemarrageJours >= 3 {
		c.alerter("sante-redemarrage", "Mon PC : redémarrage en attente",
			fmt.Sprintf("Windows attend un redémarrage depuis %s.",
				pluriel(etat.Maj.RedemarrageJours, "jour", "jours")))
	}
	if reglages.MajSecurite {
		for _, item := range etat.Maj.Securite {
			if item.DepuisJours >= 7 {
				c.alerter("sante-maj-securite", "Mon PC : mise à jour de sécurité en attente",
					fmt.Sprintf("Une mise à jour de sécurité attend depuis %s : %s",
						pluriel(item.DepuisJours, "jour", "jours"), item.Titre))
				break
			}
		}
	}

	// Événements : signature = date du dernier événement, pour ne pas
	// resonner chaque jour pour un fait ancien. La limite d'une par
	// jour et par cause (alerter) s'applique en plus.
	c.santeMu.Lock()
	c.chargerInterneVerrouille()
	interne := c.interne
	c.santeMu.Unlock()
	sauver := false
	// Pas encore de relevé complet des plantages : les faits
	// affichés n'ont pas de signatures de référence, rien n'alerte.
	// Relevé partiel (une partie du journal illisible) : les
	// alertes de plantage ne s'évaluent que sur un relevé complet.
	if interne.PlantagesInitialise &&
		!etat.Plantages.ApplisIllisible && !etat.Plantages.SystemeIllisible {
		if reglages.EcranBleu {
			for _, a := range etat.Plantages.Arrets {
				if a.EcranBleu {
					signature := a.Date.Format(time.RFC3339)
					if interne.EcranBleuAlerte != signature {
						// Signature enregistrée seulement si l'alerte
						// est vraiment partie (pas bloquée par la
						// limite d'une par jour).
						if c.dejaDitParGardien("sante-ecran-bleu") || c.alerter("sante-ecran-bleu", "Mon PC : écran bleu",
							"Windows a planté avec un écran bleu le "+
								a.Date.Format("02/01 à 15:04")+".") {
							interne.EcranBleuAlerte = signature
							sauver = true
						}
					}
					break // arrets triés du plus récent au plus ancien
				}
			}
		}
		if reglages.ArretsBrutaux && etat.Plantages.Arrets7Jours >= 3 && len(etat.Plantages.Arrets) > 0 {
			signature := etat.Plantages.Arrets[0].Date.Format(time.RFC3339)
			if interne.ArretsAlerte != signature {
				if c.alerter("sante-arrets-brutaux", "Mon PC : arrêts brutaux répétés",
					fmt.Sprintf("%d arrêts brutaux en 7 jours.", etat.Plantages.Arrets7Jours)) {
					interne.ArretsAlerte = signature
					sauver = true
				}
			}
		}
		if reglages.AppliPlantee {
			if interne.ApplisAlerte == nil {
				interne.ApplisAlerte = map[string]string{}
			}
			for _, a := range etat.Plantages.Applis {
				if a.Nombre7Jours >= 5 {
					signature := a.DerniereDate.Format(time.RFC3339)
					if interne.ApplisAlerte[a.Nom] != signature {
						if c.alerter("sante-appli-plantee:"+strings.ToLower(a.Nom),
							"Mon PC : application qui plante souvent",
							fmt.Sprintf("%s a planté %d fois en 7 jours.", a.Nom, a.Nombre7Jours)) {
							interne.ApplisAlerte[a.Nom] = signature
							sauver = true
						}
					}
				}
			}
		}
	}
	// Lot 16B : alertes imprimantes et appareils (mêmes règles : une par
	// cause et par jour ; rien sur les faits du premier relevé global).
	imprimantesReleveApresInit := !interne.ImprimantesInitialiseLe.IsZero() &&
		etat.Imprimantes.ReleveLe.After(interne.ImprimantesInitialiseLe)
	if reglages.ImprimanteService && etat.Imprimantes.ServiceImprimerieArrete &&
		etat.Imprimantes.Erreur == "" && imprimantesReleveApresInit {
		c.alerter("sante-imprimante-service", "Mon PC : service d'impression arrêté",
			"Le service d'impression est arrêté : Windows ne peut pas imprimer.")
	}
	if reglages.TravailImpressionBloque && etat.Imprimantes.TravailBloque &&
		etat.Imprimantes.Erreur == "" && imprimantesReleveApresInit {
		c.alerter("sante-impression-bloquee", "Mon PC : travail d'impression bloqué",
			"Un travail d'impression est bloqué depuis plus de 15 min.")
	}
	if reglages.AppareilEnErreur && interne.AppareilsInitialise && etat.Appareils.Erreur == "" {
		if interne.AppareilsAlerte == nil {
			interne.AppareilsAlerte = map[string]string{}
		}
		for _, a := range etat.Appareils.Appareils {
			if a.Information {
				continue
			}
			signature := fmt.Sprintf("%d:%s", a.Code, a.Nom)
			if interne.AppareilsAlerte[a.Nom] != signature {
				if c.dejaDitParGardien("sante-appareil:"+strings.ToLower(a.Nom)) || c.alerter("sante-appareil:"+strings.ToLower(a.Nom),
					"Mon PC : appareil en erreur",
					fmt.Sprintf("%s est en erreur (code %d).", a.Nom, a.Code)) {
					interne.AppareilsAlerte[a.Nom] = signature
					sauver = true
				}
			}
		}
	}
	_ = maintenant
	if sauver {
		c.santeMu.Lock()
		c.interne.EcranBleuAlerte = interne.EcranBleuAlerte
		c.interne.ArretsAlerte = interne.ArretsAlerte
		c.interne.ApplisAlerte = interne.ApplisAlerte
		c.interne.AppareilsAlerte = interne.AppareilsAlerte
		c.sauverInterne()
		c.santeMu.Unlock()
	}
}

func aucunAntivirusActif(sec SectionSecurite) bool {
	for _, av := range sec.Antivirus {
		if av.Actif {
			return false
		}
	}
	return true
}

func pareFeuCoupe(sec SectionSecurite) bool {
	for _, p := range sec.PareFeu {
		if !p.Actif {
			return true
		}
	}
	return false
}

// ── 7. Place occupée (Go, arrière-plan, annulable) ───────────────────────────

func racinesPlaceWindows() []racinePlace {
	systeme := os.Getenv("SystemDrive")
	if systeme == "" {
		systeme = "C:"
	}
	racine := systeme + `\`
	var liste []racinePlace
	if temp := os.TempDir(); temp != "" {
		liste = append(liste, racinePlace{cle: "temp", nom: "Fichiers temporaires", chemin: temp,
			nettoyable: true, note: "par Paramètres > Stockage"})
	}
	liste = append(liste, racinePlace{cle: "corbeille", nom: "Corbeille",
		chemin: filepath.Join(racine, "$Recycle.Bin"), nettoyable: true,
		note: "par Paramètres > Stockage"})
	if profil := os.Getenv("USERPROFILE"); profil != "" {
		liste = append(liste, racinePlace{cle: "telechargements", nom: "Téléchargements",
			chemin: filepath.Join(profil, "Downloads"),
			note:   "à trier à la main"})
	}
	if local := os.Getenv("LOCALAPPDATA"); local != "" {
		liste = append(liste, racinePlace{cle: "appdata-local", nom: "AppData\\Local",
			chemin: local, top: true,
			note: "à trier : ne pas supprimer à la main, passer par les applications"})
	}
	liste = append(liste,
		racinePlace{cle: "windows-old", nom: "Windows.old",
			chemin: filepath.Join(racine, "Windows.old"), nettoyable: true,
			note: "ancienne version de Windows, par Paramètres > Stockage"},
		racinePlace{cle: "cache-maj", nom: "Cache des mises à jour",
			chemin:     filepath.Join(os.Getenv("SystemRoot"), "SoftwareDistribution", "Download"),
			nettoyable: true, note: "par Paramètres > Stockage"},
	)
	return liste
}

// mesurerPlace : tailles des postes, sans suivre liens ni jonctions,
// annulable par le contexte (fermeture, délai). Mesuré 91,5 s sur le
// PC cible : arrière-plan et priorité du processus inchangée, mais
// un seul relevé à la fois et lecture seule.
func (c *Collecteur) mesurerPlace(ctx context.Context) (SectionPlace, error) {
	racinesFn := c.placeRacines
	if racinesFn == nil {
		racinesFn = racinesPlaceWindows
	}
	racines := racinesFn()
	if len(racines) == 0 {
		return SectionPlace{}, errors.New("dossiers Windows introuvables")
	}
	sec := SectionPlace{Elements: []ElementPlace{}, AppDataTop: []DossierPlace{}}
	var tailleTemp, tailleAppData int64
	tempDansAppData := false
	for _, r := range racines {
		element := ElementPlace{Cle: r.cle, Nom: r.nom,
			NettoyableSansRisque: r.nettoyable, Note: r.note}
		info, err := os.Lstat(r.chemin)
		if err != nil || !info.IsDir() {
			element.Absent = true
			sec.Elements = append(sec.Elements, element)
			continue
		}
		if r.top {
			top, total, partiel, err := topDossiers(ctx, r.chemin, 10)
			if err != nil {
				return SectionPlace{}, err
			}
			sec.AppDataTop = top
			element.TailleOctets = total
			element.Partiel = partiel
			tailleAppData = total
		} else {
			taille, partiel, err := tailleDossier(ctx, r.chemin)
			if err != nil {
				return SectionPlace{}, err
			}
			element.TailleOctets = taille
			element.Partiel = partiel
			if r.cle == "temp" {
				tailleTemp = taille
			}
		}
		sec.Elements = append(sec.Elements, element)
	}
	// Temp vit souvent dans AppData\Local : ne pas le compter deux
	// fois dans les totaux.
	for _, r := range racines {
		if r.cle == "temp" {
			for _, autre := range racines {
				if autre.top && strings.HasPrefix(
					strings.ToLower(filepath.Clean(r.chemin)),
					strings.ToLower(filepath.Clean(autre.chemin))+string(filepath.Separator)) {
					tempDansAppData = true
				}
			}
		}
	}
	for _, e := range sec.Elements {
		if e.Absent {
			continue
		}
		if e.NettoyableSansRisque {
			sec.TotalNettoyableOctets += e.TailleOctets
		} else {
			sec.TotalATrierOctets += e.TailleOctets
		}
	}
	if tempDansAppData && tailleAppData >= tailleTemp {
		sec.TotalATrierOctets -= tailleTemp
		if sec.TotalATrierOctets < 0 {
			sec.TotalATrierOctets = 0
		}
	}
	sec.Niveau = "vert"
	sec.Phrase = fmt.Sprintf("%s nettoyables sans risque par l'outil de Windows, %s à trier.",
		tailleLisible(sec.TotalNettoyableOctets), tailleLisible(sec.TotalATrierOctets))
	return sec, nil
}

func tailleLisible(octets int64) string {
	switch {
	case octets >= 1<<30:
		return nombre(float64(octets)/(1<<30)) + " Go"
	case octets >= 1<<20:
		return nombre(float64(octets)/(1<<20)) + " Mo"
	case octets >= 1<<10:
		return nombre(float64(octets)/(1<<10)) + " Ko"
	default:
		return fmt.Sprintf("%d octets", octets)
	}
}

// tailleDossier : somme des fichiers, sans suivre liens symboliques
// ni jonctions. Partiel = une partie illisible (droits, fichiers
// disparus pendant le parcours) : la taille est un minimum.
func tailleDossier(ctx context.Context, chemin string) (int64, bool, error) {
	var total int64
	partiel := false
	compteur := 0
	err := filepath.WalkDir(chemin, func(p string, d fs.DirEntry, err error) error {
		compteur++
		if compteur%512 == 0 {
			if err := ctx.Err(); err != nil {
				return err
			}
		}
		if err != nil {
			partiel = true
			if d != nil && d.IsDir() {
				return filepath.SkipDir
			}
			return nil
		}
		if p != chemin && estLienOuJonction(d) {
			if d.IsDir() {
				return filepath.SkipDir
			}
			return nil // lien : pas compté, pas suivi
		}
		if d.Type().IsRegular() {
			if info, err := d.Info(); err == nil {
				total += info.Size()
			} else {
				partiel = true
			}
		}
		return nil
	})
	if err != nil {
		if ctx.Err() != nil {
			return 0, partiel, ctx.Err()
		}
		partiel = true
	}
	return total, partiel, nil
}

// topDossiers : les n plus gros sous-dossiers directs + total du
// dossier (fichiers directs compris). Noms relatifs seulement.
func topDossiers(ctx context.Context, chemin string, n int) ([]DossierPlace, int64, bool, error) {
	entrees, err := os.ReadDir(chemin)
	if err != nil {
		return nil, 0, true, nil
	}
	var total int64
	partiel := false
	var dossiers []DossierPlace
	for _, e := range entrees {
		if err := ctx.Err(); err != nil {
			return nil, 0, partiel, err
		}
		if estLienOuJonction(e) {
			continue
		}
		if e.IsDir() {
			taille, p, err := tailleDossier(ctx, filepath.Join(chemin, e.Name()))
			if err != nil {
				return nil, 0, partiel, err
			}
			partiel = partiel || p
			total += taille
			dossiers = append(dossiers, DossierPlace{Nom: propre(e.Name()), TailleOctets: taille})
		} else if e.Type().IsRegular() {
			if info, err := e.Info(); err == nil {
				total += info.Size()
			} else {
				partiel = true
			}
		}
	}
	sort.SliceStable(dossiers, func(i, j int) bool { return dossiers[i].TailleOctets > dossiers[j].TailleOctets })
	if len(dossiers) > n {
		dossiers = dossiers[:n]
	}
	if dossiers == nil {
		dossiers = []DossierPlace{}
	}
	return dossiers, total, partiel, nil
}

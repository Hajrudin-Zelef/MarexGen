// Package presence (lot 16C) : « Présence de SAM » — de petits
// messages de temps en temps (astuce, bien-être, proverbe, info),
// en alternance, jamais deux fois le même avant épuisement du
// catalogue, et seulement quand le moment s'y prête : plein écran,
// micro ou caméra utilisés, inactivité, nuit, pause, coffre
// verrouillé, SAM occupé ou alerte récente = silence, et le message
// sauté n'est jamais rattrapé en rafale (le prochain créneau repart
// de maintenant).
//
// Le catalogue écrit vit dans messages.go (MessagesEcrits) ; les
// infos viennent des articles déjà chargés par win/actualites,
// fournis par l'app (aucune requête web ici). État persisté dans
// <données>/presence/etat.json (écriture atomique) : réglages, vus
// avec dates, refusés (« pas intéressé »), dernière sorte montrée.
package presence

import (
	"log"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"marexgen/win/socle"
)

// Reglages : préférences de la présence, miroir exact du contrat
// écran. NuitDebut/NuitFin sont des heures locales entières
// (22 et 7 par défaut) ; égales = pas de nuit. PauseJusqua est une
// date RFC3339, ou "" hors pause ; elle ne se règle que par Pause,
// jamais par DefinirReglages (un écran qui renvoie un état périmé
// ne doit ni créer ni annuler une pause).
type Reglages struct {
	Active           bool   `json:"active"`
	FrequenceMinutes int    `json:"frequenceMinutes"`
	NuitDebut        int    `json:"nuitDebut"`
	NuitFin          int    `json:"nuitFin"`
	Astuce           bool   `json:"astuce"`
	BienEtre         bool   `json:"bienEtre"`
	Proverbe         bool   `json:"proverbe"`
	Info             bool   `json:"info"`
	PauseJusqua      string `json:"pauseJusqua"`
}

// ReglagesDefaut : présence active, toutes les 10 minutes, nuit
// 22 h → 7 h, toutes les sortes.
func ReglagesDefaut() Reglages {
	return Reglages{
		Active: true, FrequenceMinutes: 10,
		NuitDebut: 22, NuitFin: 7,
		Astuce: true, BienEtre: true, Proverbe: true, Info: true,
	}
}

// normaliser : bornes du contrat. Fréquence ramenée aux trois
// rythmes proposés (10/30/60), heures de nuit ramenées à 0..23
// (valeur hors bornes = défaut de cette borne).
func (r Reglages) normaliser() Reglages {
	switch {
	case r.FrequenceMinutes <= 10:
		r.FrequenceMinutes = 10
	case r.FrequenceMinutes <= 30:
		r.FrequenceMinutes = 30
	default:
		r.FrequenceMinutes = 60
	}
	if r.NuitDebut < 0 || r.NuitDebut > 23 {
		r.NuitDebut = 22
	}
	if r.NuitFin < 0 || r.NuitFin > 23 {
		r.NuitFin = 7
	}
	return r
}

func (r Reglages) sorteActive(s Sorte) bool {
	switch s {
	case SorteAstuce:
		return r.Astuce
	case SorteBienEtre:
		return r.BienEtre
	case SorteProverbe:
		return r.Proverbe
	case SorteInfo:
		return r.Info
	}
	return false
}

// enPause : pause encore en cours à l'instant donné.
func (r Reglages) enPause(maintenant time.Time) bool {
	if r.PauseJusqua == "" {
		return false
	}
	fin, err := time.Parse(time.RFC3339, r.PauseJusqua)
	return err == nil && maintenant.Before(fin)
}

// enNuit : heure locale dans la fenêtre de nuit. Début inclus, fin
// exclue (22 h 00 = nuit, 7 h 00 = jour). Début == fin : pas de nuit.
func (r Reglages) enNuit(maintenant time.Time) bool {
	if r.NuitDebut == r.NuitFin {
		return false
	}
	h := maintenant.Hour()
	if r.NuitDebut < r.NuitFin {
		return h >= r.NuitDebut && h < r.NuitFin
	}
	return h >= r.NuitDebut || h < r.NuitFin
}

// EnSilence : heures de silence (nuit ou pause) — mêmes heures pour
// les alertes de l'agenda (lot 18-4 A), sauf rendez-vous important.
func (r Reglages) EnSilence(maintenant time.Time) bool {
	return r.enNuit(maintenant) || r.enPause(maintenant)
}

// Message : charge utile de l'événement « presence:message »
// (fenêtre visible) et contenu de la bulle Windows (fenêtre
// cachée). Source/Image/Sujet/Lien ne servent qu'aux infos,
// Origine surtout aux proverbes.
type Message struct {
	ID      string `json:"id"`
	Sorte   Sorte  `json:"sorte"`
	Titre   string `json:"titre"`
	Texte   string `json:"texte"`
	Source  string `json:"source,omitempty"`
	Image   string `json:"image,omitempty"`
	Sujet   string `json:"sujet,omitempty"`
	Lien    string `json:"lien,omitempty"`
	Origine string `json:"origine,omitempty"`
}

// ArticleInfo : un article déjà chargé (win/actualites), prêt à
// montrer. Image est une adresse locale (serveur média de l'app),
// jamais une adresse distante. L'app fournit les articles du plus
// récent au plus ancien.
type ArticleInfo struct {
	ID     string
	Titre  string
	Texte  string
	Source string
	Image  string
	Sujet  string
	Lien   string
}

// Dependances : tout est injectable (tests sans Windows, sans
// internet, horloge fausse). Une sonde de silence qui rend une
// erreur vaut silence : état impossible à lire = rien.
type Dependances struct {
	Maintenant func() time.Time
	// Messages : catalogue écrit (nil = MessagesEcrits).
	Messages func() []MessageEcrit
	// Articles : infos déjà chargées (nil ou vide = sorte info sautée).
	Articles func() []ArticleInfo
	// Afficher : fenêtre visible → événement « presence:message ».
	Afficher func(Message)
	// Notifier : fenêtre cachée → bulle Windows silencieuse.
	// Faux = pas partie (le message n'est pas marqué vu).
	Notifier func(Message) bool
	// FenetreCachee : choisit Afficher ou Notifier. Nil = visible.
	FenetreCachee func() bool
	// Deverrouille : coffre ouvert ? Nil = toujours déverrouillé.
	Deverrouille func() bool
	// PleinEcran : plein écran / présentation (collecteur système).
	PleinEcran func() (bool, error)
	// MicroCamera : micro ou caméra en cours d'utilisation.
	MicroCamera func() (bool, error)
	// Inactivite : durée depuis la dernière saisie clavier/souris.
	Inactivite func() (time.Duration, error)
	// AppliOuverte : nom du processus au premier plan (jamais le
	// titre de la fenêtre). Erreur = pas de priorité de catégorie,
	// pas un silence : l'astuce suit alors la rotation.
	AppliOuverte func() (string, error)
	// AlerteRecente : alerte Gardien/rappel récente ou en cours.
	AlerteRecente func() bool
	// SamActif : signaux Go (tour en cours) ; l'état remonté par
	// l'écran passe par DefinirSamActif, les deux se cumulent.
	SamActif func() bool
	// IntervallePas : pas de la boucle (défaut 30 s, tests).
	IntervallePas time.Duration
}

const (
	// Silence après le démarrage et après une sortie de veille.
	silenceDemarrage = 3 * time.Minute
	// Inactivité au-delà de laquelle on ne dérange plus.
	inactiviteMax = 5 * time.Minute
	// Délai minimal entre deux bulles Windows de présence : go-toast
	// n'a ni tag ni groupe, une bulle ne peut pas en remplacer une
	// autre ; une seule en attente par construction, et jamais deux
	// à moins de ce délai (la fréquence minimale est de 10 min,
	// ceci ne sert qu'en cas de cycles rapprochés).
	delaiMiniNotification = 5 * time.Minute
	// L'état « SAM actif » remonté par l'écran expire sans
	// renouvellement : un écran fermé en pleine réponse ne doit
	// pas taire la présence pour toujours.
	expirationSamActif = 10 * time.Minute
	// Marge de détection de veille, comme le Gardien : l'attente
	// réelle dépasse le pas prévu de plus de cette marge.
	margeVeille = 90 * time.Second
)

// Moteur : présence de SAM, sûr en concurrence.
type Moteur struct {
	dossier string // <données>/presence
	deps    Dependances

	mu            sync.Mutex
	etat          etatDisque
	etatCharge    bool
	etatIllisible bool // fichier présent mais illisible et non écarté : silence
	prochain      time.Time
	silenceJusqua time.Time
	demarre       bool
	// Bulle Windows en attente (une seule, voir delaiMiniNotification).
	notifID string
	notifLe time.Time

	samActif   atomic.Bool
	samActifLe atomic.Int64 // UnixNano du dernier DefinirSamActif(true)
}

// NouveauMoteur : dossier = <données>/presence (créé au besoin).
func NouveauMoteur(dossier string, deps Dependances) *Moteur {
	if deps.Maintenant == nil {
		deps.Maintenant = time.Now
	}
	if deps.Messages == nil {
		deps.Messages = func() []MessageEcrit { return MessagesEcrits }
	}
	if deps.IntervallePas <= 0 {
		deps.IntervallePas = 30 * time.Second
	}
	m := &Moteur{dossier: dossier, deps: deps}
	maintenant := m.maintenant()
	m.mu.Lock()
	m.chargerVerrouille()
	m.prochain = maintenant.Add(m.frequenceVerrouille())
	m.silenceJusqua = maintenant.Add(silenceDemarrage)
	m.mu.Unlock()
	return m
}

func (m *Moteur) maintenant() time.Time { return m.deps.Maintenant() }

// frequenceVerrouille : rythme en vigueur (m.mu tenu).
func (m *Moteur) frequenceVerrouille() time.Duration {
	return time.Duration(m.etat.Reglages.FrequenceMinutes) * time.Minute
}

// Demarrer : boucle de pas (30 s). Arrêt par stop. Le premier
// message part au plus tôt après le silence de démarrage et un
// créneau complet : rien ne surgit à l'ouverture.
func (m *Moteur) Demarrer(stop <-chan struct{}) {
	m.mu.Lock()
	if m.demarre {
		m.mu.Unlock()
		return
	}
	m.demarre = true
	maintenant := m.maintenant()
	m.silenceJusqua = maintenant.Add(silenceDemarrage)
	m.prochain = maintenant.Add(m.frequenceVerrouille())
	m.mu.Unlock()
	go func() {
		defer socle.Rattraper("présence")
		ticker := time.NewTicker(m.deps.IntervallePas)
		defer ticker.Stop()
		finPrecedente := time.Now().Round(0) // heure murale, comme le Gardien
		for {
			select {
			case <-stop:
				return
			case <-ticker.C:
			}
			// Veille : sous Windows l'horloge monotone avance aussi
			// pendant la veille ; on compare l'attente réelle au pas.
			veille := time.Now().Round(0).Sub(finPrecedente) > m.deps.IntervallePas+margeVeille
			func() {
				defer func() {
					if r := recover(); r != nil {
						log.Printf("présence : panique récupérée : %v", r)
					}
				}()
				if veille {
					m.noterVeille()
				}
				m.Verifier()
			}()
			finPrecedente = time.Now().Round(0)
		}
	}()
}

// noterVeille : sortie de veille — silence de 3 minutes, et le
// créneau éventuellement passé pendant la veille sera sauté par
// Verifier (jamais rattrapé).
func (m *Moteur) noterVeille() {
	m.mu.Lock()
	m.silenceJusqua = m.maintenant().Add(silenceDemarrage)
	m.mu.Unlock()
}

// Reglages : préférences en vigueur (pause expirée nettoyée).
func (m *Moteur) Reglages() Reglages {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.chargerVerrouille()
	m.nettoyerPauseVerrouille(m.maintenant())
	return m.etat.Reglages
}

// DefinirReglages : persiste les préférences de l'écran et rend
// celles en vigueur. PauseJusqua de l'entrée est ignorée (voir
// Reglages). Un changement de fréquence ou une réactivation
// repart de maintenant : pas de message immédiat en rafale.
func (m *Moteur) DefinirReglages(r Reglages) Reglages {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.chargerVerrouille()
	maintenant := m.maintenant()
	m.nettoyerPauseVerrouille(maintenant)
	avant := m.etat.Reglages
	r.PauseJusqua = avant.PauseJusqua
	r = r.normaliser()
	m.etat.Reglages = r
	if r.Active && (!avant.Active || r.FrequenceMinutes != avant.FrequenceMinutes) {
		m.prochain = maintenant.Add(m.frequenceVerrouille())
	}
	m.sauverVerrouille()
	return r
}

// Pause : "1h" (une heure), "demain" (lendemain à l'heure de fin
// de nuit), "reprendre" (fin de pause, prochain créneau repart de
// maintenant). Mode inconnu : rien ne change.
func (m *Moteur) Pause(mode string) Reglages {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.chargerVerrouille()
	maintenant := m.maintenant()
	m.nettoyerPauseVerrouille(maintenant)
	switch mode {
	case "1h":
		m.etat.Reglages.PauseJusqua = maintenant.Add(time.Hour).Format(time.RFC3339)
	case "demain":
		demain := time.Date(maintenant.Year(), maintenant.Month(), maintenant.Day()+1,
			m.etat.Reglages.NuitFin, 0, 0, 0, maintenant.Location())
		m.etat.Reglages.PauseJusqua = demain.Format(time.RFC3339)
	case "reprendre":
		m.etat.Reglages.PauseJusqua = ""
		m.prochain = maintenant.Add(m.frequenceVerrouille())
	default:
		return m.etat.Reglages
	}
	m.sauverVerrouille()
	return m.etat.Reglages
}

// Fermer : l'écran a fermé la bulle (ou la bulle Windows a été
// acquittée) : elle n'est plus « en attente ».
func (m *Moteur) Fermer(id string) {
	m.mu.Lock()
	defer m.mu.Unlock()
	if m.notifID == id {
		m.notifID = ""
		m.notifLe = time.Time{}
	}
}

// PasInteresse : ferme et ne repropose plus jamais ce message
// (même après épuisement du catalogue, même après redémarrage).
func (m *Moteur) PasInteresse(id string) {
	id = strings.TrimSpace(id)
	if id == "" {
		return
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	m.chargerVerrouille()
	if m.etat.Refuses == nil {
		m.etat.Refuses = map[string]time.Time{}
	}
	m.etat.Refuses[id] = m.maintenant()
	if m.notifID == id {
		m.notifID = ""
		m.notifLe = time.Time{}
	}
	m.sauverVerrouille()
}

// DefinirSamActif : état remonté par l'écran (SAM répond, écoute
// ou parle). Expire après expirationSamActif sans renouvellement.
func (m *Moteur) DefinirSamActif(actif bool) {
	m.samActif.Store(actif)
	if actif {
		m.samActifLe.Store(m.maintenant().UnixNano())
	}
}

func (m *Moteur) samOccupe(maintenant time.Time) bool {
	if m.deps.SamActif != nil && m.deps.SamActif() {
		return true
	}
	if !m.samActif.Load() {
		return false
	}
	depuis := time.Unix(0, m.samActifLe.Load())
	return maintenant.Sub(depuis) <= expirationSamActif
}

// nettoyerPauseVerrouille : une pause expirée disparaît des
// réglages rendus à l'écran (m.mu tenu, pas de sauvegarde ici :
// le prochain enregistrement l'écrira).
func (m *Moteur) nettoyerPauseVerrouille(maintenant time.Time) {
	if m.etat.Reglages.PauseJusqua != "" && !m.etat.Reglages.enPause(maintenant) {
		m.etat.Reglages.PauseJusqua = ""
	}
}

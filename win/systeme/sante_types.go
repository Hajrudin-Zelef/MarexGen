package systeme

// Lot 16A, partie A : « Mon PC » — santé du PC en LECTURE SEULE.
//
// Rien ici n'installe, ne met à jour, ne supprime ni ne répare, et rien
// ne demande de droits d'administrateur. Les sections sont lues par des
// scripts PowerShell fixes embarqués (sante_scripts.go) ou, pour la
// place, par un parcours de dossiers en Go. L'état est écrit dans
// <données>/systeme/sante.json (écriture atomique), sans numéro de
// série, sans nom d'utilisateur et sans chemin personnel complet : ce
// fichier est une donnée que l'agent peut lire, jamais une consigne.
//
// Niveaux d'une section (et de l'état général) : "vert", "orange",
// "rouge", "inconnu" (section illisible ou pas encore relevée — jamais
// « tout va bien » dans ce cas) et "absent" (section sans objet, ex.
// pas de batterie : present=false, l'écran la masque).

import (
	"context"
	"errors"
	"fmt"
	"time"
)

// Clés des sections, dans l'ordre d'affichage par défaut. L'écran trie
// rouges d'abord, puis orange, à partir du niveau de chaque section.
const (
	CleMaj         = "maj"
	CleApplis      = "applis"
	CleSecurite    = "securite"
	CleDisque      = "disque"
	CleBatterie    = "batterie"
	ClePlantages   = "plantages"
	CleReseau      = "reseau"
	CleImprimantes = "imprimantes"
	CleAppareils   = "appareils"
	ClePlace       = "place"
)

var sectionsSante = []struct {
	cle, nom string
	rythme   time.Duration
	delaiMax time.Duration
}{
	{CleMaj, "Mises à jour Windows", 12 * time.Hour, 120 * time.Second},
	{CleApplis, "Applications", 12 * time.Hour, 3 * time.Minute},
	{CleSecurite, "Sécurité", time.Hour, 60 * time.Second},
	{CleDisque, "Disque", 6 * time.Hour, 60 * time.Second},
	{CleBatterie, "Batterie", 6 * time.Hour, 90 * time.Second},
	{ClePlantages, "Plantages", time.Hour, 120 * time.Second},
	{CleReseau, "Réseau", time.Hour, 45 * time.Second},
	{CleImprimantes, "Imprimantes", time.Hour, 45 * time.Second},
	{CleAppareils, "Appareils", 12 * time.Hour, 60 * time.Second},
	{ClePlace, "Place occupée", 7 * 24 * time.Hour, 10 * time.Minute},
}

// DelaiPremierReleveSante : premier relevé 2 min après le démarrage
// (laisse l'app et la connexion se faire d'abord).
const DelaiPremierReleveSante = 2 * time.Minute

// antiSpamVerifier : « Vérifier maintenant » au plus une fois par minute.
const antiSpamVerifier = time.Minute

// ErrWingetAbsent : winget n'est pas sur ce PC (dit à l'écran, pas une
// erreur générique). La source Windows le rend tel quel.
var ErrWingetAbsent = errors.New("winget absent")

// SourceSante : lectures « Mon PC ». Chaque méthode rend la sortie
// brute (JSON du script fixe, texte de winget) ; l'interprétation est
// en Go commun (sante_parse.go), testée avec les sorties réelles du PC
// cible. Une méthode en échec n'empêche jamais les autres sections.
type SourceSante interface {
	MajWindows(ctx context.Context) ([]byte, error)
	ApplisWinget(ctx context.Context) ([]byte, error)
	Securite(ctx context.Context) ([]byte, error)
	DisquesPhysiques(ctx context.Context) ([]byte, error)
	Batterie(ctx context.Context) ([]byte, error)
	Plantages(ctx context.Context) ([]byte, error)
	Reseau(ctx context.Context) ([]byte, error)
	Imprimantes(ctx context.Context) ([]byte, error)
	Appareils(ctx context.Context) ([]byte, error)
	// PleinEcran : vrai si une appli plein écran / présentation est au
	// premier plan (relevé automatique reporté). Erreur = inconnu, on
	// relève quand même.
	PleinEcran() (bool, error)
	// BatterieCharge : charge actuelle ; lisible=false si pas de
	// batterie ou état inconnu (on relève quand même).
	BatterieCharge() (pourcent int, surSecteur bool, lisible bool)
}

// BaseSection : champs communs d'une section, aplatis dans le JSON.
type BaseSection struct {
	Cle     string `json:"cle"`
	Nom     string `json:"nom"`
	Niveau  string `json:"niveau"` // vert|orange|rouge|inconnu|absent
	Phrase  string `json:"phrase"`
	Present bool   `json:"present"`
	// ReleveLe : dernier relevé RÉUSSI seulement. EssaiLe : dernier
	// essai, réussi ou non (réessai d'une section en échec après 1 h).
	ReleveLe time.Time `json:"releveLe,omitempty"`
	EssaiLe  time.Time `json:"essaiLe,omitempty"`
	// Avertissement : lecture partielle (une partie illisible, le
	// reste montré) — distinct de Erreur (section non lue).
	Avertissement string `json:"avertissement,omitempty"`
	// Erreur : raison en français si la section n'a pas pu être lue
	// (niveau "inconnu"). Le détail précédent, s'il existe, est gardé
	// mais l'écran doit montrer l'erreur, pas le vieux détail comme
	// s'il était frais.
	Erreur string `json:"erreur,omitempty"`
}

// MajItem : une mise à jour Windows en attente.
type MajItem struct {
	Titre       string    `json:"titre"`
	Date        time.Time `json:"date,omitempty"` // LastDeploymentChangeTime si lisible
	DepuisJours int       `json:"depuisJours,omitempty"`
	Severite    string    `json:"severite,omitempty"`
	KB          []string  `json:"kb,omitempty"`
}

// SectionMaj : mises à jour Windows séparées sécurité / autres /
// pilotes facultatifs. Les pilotes ne donnent ni orange ni alerte.
type SectionMaj struct {
	BaseSection
	Securite []MajItem `json:"securite"`
	Autres   []MajItem `json:"autres"`
	Pilotes  []MajItem `json:"pilotes"`
	// Redémarrage demandé par Windows (clés RebootRequired /
	// RebootPending, lecture seule) et depuis quand on le voit.
	RedemarrageEnAttente bool      `json:"redemarrageEnAttente"`
	RedemarrageDepuis    time.Time `json:"redemarrageDepuis,omitempty"`
	RedemarrageJours     int       `json:"redemarrageJours,omitempty"`
}

// AppliMaj : une application que winget peut mettre à jour.
type AppliMaj struct {
	Nom        string `json:"nom"`
	ID         string `json:"id"`
	Version    string `json:"version"`
	Disponible string `json:"disponible"`
	Source     string `json:"source,omitempty"`
}

// SectionApplis : winget upgrade (lecture seule). Etat : "ok",
// "accord-demande" (winget veut l'acceptation de ses conditions, qu'on
// ne donne jamais à la place de l'utilisateur), "winget-absent".
type SectionApplis struct {
	BaseSection
	Etat         string     `json:"etat"`
	Total        int        `json:"total"`
	Prioritaires []AppliMaj `json:"prioritaires"` // « à faire en premier »
	Autres       []AppliMaj `json:"autres"`       // repliées à l'écran
}

// Antivirus : un produit vu dans SecurityCenter2.
type Antivirus struct {
	Nom   string `json:"nom"`
	Actif bool   `json:"actif"`
}

// ProfilPareFeu : un profil du pare-feu Windows (ActiveStore).
type ProfilPareFeu struct {
	Nom   string `json:"nom"`
	Actif bool   `json:"actif"`
}

// SectionSecurite : antivirus + pare-feu + âge des signatures Defender.
type SectionSecurite struct {
	BaseSection
	Antivirus          []Antivirus     `json:"antivirus"`
	PareFeu            []ProfilPareFeu `json:"pareFeu"`
	SignaturesDate     time.Time       `json:"signaturesDate,omitempty"`
	SignaturesAgeJours int             `json:"signaturesAgeJours,omitempty"`
	// Lectures illisibles : « illisible » n'est pas « rien » (ni
	// rouge ni alerte sur une lecture qui a échoué).
	AntivirusIllisible bool `json:"antivirusIllisible,omitempty"`
	PareFeuIllisible   bool `json:"pareFeuIllisible,omitempty"`
}

// DisquePhysique : un disque vu par Get-PhysicalDisk, sans numéro de
// série. Usure nil + UsureNote si Windows refuse la lecture sans
// administrateur (ce n'est pas une erreur de section).
type DisquePhysique struct {
	Nom          string `json:"nom"`
	Media        string `json:"media,omitempty"`
	Etat         string `json:"etat"` // Healthy|Warning|Unhealthy|autre brut
	TailleOctets int64  `json:"tailleOctets,omitempty"`
	Usure        *int   `json:"usure,omitempty"` // % d'usure si lisible
	UsureNote    string `json:"usureNote,omitempty"`
}

// SectionDisque : état des disques physiques.
type SectionDisque struct {
	BaseSection
	Disques []DisquePhysique `json:"disques"`
}

// SectionBatterie : capacité pleine actuelle contre capacité
// d'origine. Present=false si pas de batterie. Origine 0 =
// « capacité d'origine inconnue » (niveau inconnu).
type SectionBatterie struct {
	BaseSection
	CapaciteActuelleMWh int  `json:"capaciteActuelleMwh,omitempty"`
	CapaciteOrigineMWh  int  `json:"capaciteOrigineMwh,omitempty"`
	SantePourcent       *int `json:"santePourcent,omitempty"`
}

// AppliPlantee : plantages d'une application sur 30 jours, regroupés.
type AppliPlantee struct {
	Nom          string    `json:"nom"`
	Nombre       int       `json:"nombre"` // 30 jours
	Nombre7Jours int       `json:"nombre7Jours"`
	DerniereDate time.Time `json:"derniereDate"`
	Module       string    `json:"module,omitempty"` // module en cause, nom seul
	Code         string    `json:"code,omitempty"`   // ex. 0xc0000005
	PhraseCode   string    `json:"phraseCode,omitempty"`
}

// ArretBrutal : un arrêt brutal constaté (6008 et/ou 41 du même
// démarrage = un seul). Date = heure de l'arrêt donnée par 6008 si
// lisible, sinon heure du redémarrage constaté (Approximative).
type ArretBrutal struct {
	Date          time.Time `json:"date"`
	Approximative bool      `json:"approximative,omitempty"`
	EcranBleu     bool      `json:"ecranBleu,omitempty"`
}

// SectionPlantages : plantages d'applis et arrêts brutaux, 30 jours.
// Constat dit ce qui est vu ; CausesPossibles sont présentées comme
// telles, jamais comme un diagnostic.
type SectionPlantages struct {
	BaseSection
	Applis        []AppliPlantee `json:"applis"`
	Arrets        []ArretBrutal  `json:"arrets"`
	Arrets30Jours int            `json:"arrets30Jours"`
	Arrets7Jours  int            `json:"arrets7Jours"`
	EcransBleus   int            `json:"ecransBleus"`
	// ApplisIllisible / SystemeIllisible : une des deux lectures du
	// journal a échoué, le relevé est partiel. Persistés : les
	// alertes de plantage ne s'évaluent que sur un relevé complet.
	ApplisIllisible  bool     `json:"applisIllisible,omitempty"`
	SystemeIllisible bool     `json:"systemeIllisible,omitempty"`
	Constat          string   `json:"constat,omitempty"`
	CausesPossibles  []string `json:"causesPossibles,omitempty"`
}

// CarteReseau : carte active seulement (type, débit, signal, bande, canal).
// Jamais de nom de Wi-Fi, d'adresse IP ni de MAC.
type CarteReseau struct {
	Type           string `json:"type"` // "wifi" | "cable"
	DebitMbps      *int   `json:"debitMbps,omitempty"`
	SignalPourcent *int   `json:"signalPourcent,omitempty"`
	Bande          string `json:"bande,omitempty"`
	Canal          *int   `json:"canal,omitempty"`
}

// SectionReseau : réseau (toutes les heures). Les mesures de ping sont des
// moyennes/maximaux sur 4 essais ; DNS et HTTPS sont testés séparément.
type SectionReseau struct {
	BaseSection
	Carte                 *CarteReseau `json:"carte,omitempty"`
	LocalisationRefusee   bool         `json:"localisationRefusee,omitempty"`
	BoxMs                 *float64     `json:"boxMs,omitempty"`
	BoxMaxMs              *float64     `json:"boxMaxMs,omitempty"`
	InternetMs            *float64     `json:"internetMs,omitempty"`
	InternetMaxMs         *float64     `json:"internetMaxMs,omitempty"`
	DnsOk                 bool         `json:"dnsOk"`
	DnsMs                 *float64     `json:"dnsMs,omitempty"`
	HttpsOk               bool         `json:"httpsOk"`
	MesureBloquee         bool         `json:"mesureBloquee,omitempty"`
	Deconnexions7Jours    int          `json:"deconnexions7Jours"`
	DeconnexionsIllisible bool         `json:"deconnexionsIllisible,omitempty"`
	Probleme              string       `json:"probleme,omitempty"` // "wifi"|"cable"|"connexion"|"dns"|"internet"
	SansInternet          bool         `json:"sansInternet,omitempty"`
	AucuneConnexion       bool         `json:"aucuneConnexion,omitempty"`
}

// TravailImpression : âge d'un travail en attente (jamais son titre).
type Imprimante struct {
	Nom                      string `json:"nom"`
	Virtuelle                bool   `json:"virtuelle"`
	ParDefaut                bool   `json:"parDefaut"`
	Reseau                   bool   `json:"reseau,omitempty"`
	PortTeste                bool   `json:"portTeste,omitempty"`
	PortRepond               *bool  `json:"portRepond,omitempty"`
	Erreur                   string `json:"erreur,omitempty"`
	TravauxEnAttente         int    `json:"travauxEnAttente"`
	TravailPlusAncienMinutes int    `json:"travailPlusAncienMinutes,omitempty"`
}

// SectionImprimantes : service d'impression, imprimantes réelles et virtuelles.
type SectionImprimantes struct {
	BaseSection
	ServiceImprimerieEtat   string       `json:"serviceEtat"` // "en cours" | "arrêté" | "inconnu"
	ServiceImprimerieArrete bool         `json:"serviceArrete,omitempty"`
	ParDefaut               string       `json:"parDefaut,omitempty"`
	Imprimantes             []Imprimante `json:"imprimantes"`
	Virtuelles              []Imprimante `json:"virtuelles"`
	TravailBloque           bool         `json:"travailBloque,omitempty"`
	TravauxIllisible        bool         `json:"travauxIllisible,omitempty"`
}

// AppareilErreur : appareil dont ConfigManagerErrorCode != 0 (45 ignoré,
// 22 en simple information).
type AppareilErreur struct {
	Nom         string `json:"nom"`
	Code        int    `json:"code"`
	Phrase      string `json:"phrase"`
	Information bool   `json:"information,omitempty"`
}

// SectionAppareils : appareils en erreur (toutes les 12 h, orange au plus).
type SectionAppareils struct {
	BaseSection
	Appareils []AppareilErreur `json:"appareils"`
}

// Conseil : conseil écrit dans le code (jamais par le modèle), tiré d'une
// section lue. Action = "page" (ClePage) ou "sam" (Question).
type Conseil struct {
	ID       string `json:"id"`
	Phrase   string `json:"phrase"`
	Raison   string `json:"raison"`
	Action   string `json:"action"`
	ClePage  string `json:"clePage,omitempty"`
	Question string `json:"question,omitempty"`
	Gravite  int    `json:"gravite"`
}

type conseilIgnore struct {
	Date    time.Time `json:"date"`
	Gravite int       `json:"gravite"`
}

// BilanSemaine : bilan local des 7 derniers jours (noms d'applications
// seulement, jamais les titres de fenêtres).
type JourUsage struct {
	Date    string `json:"date"`
	Minutes int    `json:"minutes"`
	Releve  bool   `json:"releve"`
}

type AppliUsage struct {
	Nom     string `json:"nom"`
	Minutes int    `json:"minutes"`
}

type BilanSemaine struct {
	Debut         string       `json:"debut"`
	Fin           string       `json:"fin"`
	Jours         []JourUsage  `json:"jours"`
	Applications  []AppliUsage `json:"applications"`
	ArretsBrutaux int          `json:"arretsBrutaux"`
	Plantages     int          `json:"plantages"`
	Ameliorations []string     `json:"ameliorations"`
	Degradations  []string     `json:"degradations"`
	JoursDonnees  int          `json:"joursDonnees"`
	Avertissement string       `json:"avertissement,omitempty"`
}

// ElementPlace : un poste de place occupée. Nom relatif seulement,
// jamais de chemin personnel complet.
type ElementPlace struct {
	Cle                  string `json:"cle"`
	Nom                  string `json:"nom"`
	TailleOctets         int64  `json:"tailleOctets"`
	Absent               bool   `json:"absent,omitempty"`
	Partiel              bool   `json:"partiel,omitempty"` // une partie illisible
	NettoyableSansRisque bool   `json:"nettoyableSansRisque"`
	Note                 string `json:"note,omitempty"`
}

// DossierPlace : un des 10 plus gros dossiers d'AppData\Local (nom
// relatif seulement).
type DossierPlace struct {
	Nom          string `json:"nom"`
	TailleOctets int64  `json:"tailleOctets"`
}

// SectionPlace : place occupée, dernier résultat et sa date
// (ReleveLe). Nettoyable = par l'outil de Windows (Paramètres >
// Stockage) ; le reste est « à trier » à la main. Rien n'est supprimé
// par MarexGen.
type SectionPlace struct {
	BaseSection
	Elements              []ElementPlace `json:"elements"`
	AppDataTop            []DossierPlace `json:"appDataTop"`
	TotalNettoyableOctets int64          `json:"totalNettoyableOctets"`
	TotalATrierOctets     int64          `json:"totalATrierOctets"`
}

// ChangementEtat : une ligne d'historique (30 jours, changements de
// niveau seulement, purge automatique).
type ChangementEtat struct {
	Date    time.Time `json:"date"`
	Section string    `json:"section"`
	De      string    `json:"de"`
	A       string    `json:"a"`
	Phrase  string    `json:"phrase"`
}

// ReglagesAlertesSante : une case par alerte « Mon PC », plus tout
// couper. Persistés côté Go dans
// <données>/systeme/reglages-alertes-sante.json (le moteur doit les
// lire pont arrêté). Défaut : toutes les alertes actives.
type ReglagesAlertesSante struct {
	ToutCouper              bool `json:"toutCouper"`
	AucunAntivirus          bool `json:"aucunAntivirus"`
	PareFeuCoupe            bool `json:"pareFeuCoupe"`
	DisqueNonSain           bool `json:"disqueNonSain"`
	EcranBleu               bool `json:"ecranBleu"`
	ArretsBrutaux           bool `json:"arretsBrutaux"`           // 3 en 7 jours
	RedemarrageEnAttente    bool `json:"redemarrageEnAttente"`    // depuis 3 jours
	MajSecurite             bool `json:"majSecurite"`             // depuis 7 jours
	AppliPlantee            bool `json:"appliPlantee"`            // 5 fois en 7 jours
	ImprimanteService       bool `json:"imprimanteService"`       // service d'impression arrêté
	TravailImpressionBloque bool `json:"travailImpressionBloque"` // travail bloqué > 15 min
	AppareilEnErreur        bool `json:"appareilEnErreur"`        // nouvel appareil en erreur
	BilanSemaineBulle       bool `json:"bilanSemaineBulle"`       // bulle du lundi
	// Lot 16E (Gardien) : une case par domaine, activées par défaut.
	// Un ancien fichier sans ces clés les donne activées (chargement
	// par-dessus les défauts, chargerReglages). ToutCouper coupe
	// aussi le Gardien.
	GardienWifi       bool `json:"gardienWifi"`
	GardienImprimante bool `json:"gardienImprimante"`
	GardienPilote     bool `json:"gardienPilote"`
	GardienSon        bool `json:"gardienSon"`
	GardienPlantage   bool `json:"gardienPlantage"`
}

func reglagesAlertesDefaut() ReglagesAlertesSante {
	return ReglagesAlertesSante{
		AucunAntivirus: true, PareFeuCoupe: true, DisqueNonSain: true,
		EcranBleu: true, ArretsBrutaux: true, RedemarrageEnAttente: true,
		MajSecurite: true, AppliPlantee: true, ImprimanteService: true,
		TravailImpressionBloque: true, AppareilEnErreur: true, BilanSemaineBulle: true,
		GardienWifi: true, GardienImprimante: true, GardienPilote: true,
		GardienSon: true, GardienPlantage: true,
	}
}

// EtatSante : photographie complète « Mon PC » (sante.json et binding
// MonPCEtat). Sections = résumé triable ; le détail typé est dans les
// champs par section (même niveau/phrase que le résumé).
type EtatSante struct {
	Version    int           `json:"version"`
	ReleveLe   time.Time     `json:"releveLe,omitempty"` // dernier relevé, toutes sections
	Niveau     string        `json:"niveau"`             // vert|orange|rouge|inconnu
	Phrase     string        `json:"phrase"`
	EnCours    bool          `json:"enCours,omitempty"`
	Verrouille bool          `json:"verrouille,omitempty"` // DTO seulement, jamais persisté vrai
	Sections   []BaseSection `json:"sections"`

	Maj         SectionMaj         `json:"maj"`
	Applis      SectionApplis      `json:"applis"`
	Securite    SectionSecurite    `json:"securite"`
	Disque      SectionDisque      `json:"disque"`
	Batterie    SectionBatterie    `json:"batterie"`
	Plantages   SectionPlantages   `json:"plantages"`
	Reseau      SectionReseau      `json:"reseau"`
	Imprimantes SectionImprimantes `json:"imprimantes"`
	Appareils   SectionAppareils   `json:"appareils"`
	Place       SectionPlace       `json:"place"`

	Historique []ChangementEtat      `json:"historique"`
	Reglages   *ReglagesAlertesSante `json:"reglages,omitempty"` // DTO seulement
	Conseils   []Conseil             `json:"conseils,omitempty"` // DTO seulement
	Bilan      *BilanSemaine         `json:"bilan,omitempty"`    // DTO seulement
}

// etatSanteInitial : avant tout relevé, tout est inconnu (jamais vert).
func etatSanteInitial() EtatSante {
	e := EtatSante{Version: 1, Niveau: "inconnu", Phrase: "Pas encore de relevé.",
		Historique: []ChangementEtat{}}
	for _, s := range sectionsSante {
		base := BaseSection{Cle: s.cle, Nom: s.nom, Niveau: "inconnu",
			Phrase: "Pas encore relevé.", Present: true}
		switch s.cle {
		case CleMaj:
			e.Maj = SectionMaj{BaseSection: base, Securite: []MajItem{}, Autres: []MajItem{}, Pilotes: []MajItem{}}
		case CleApplis:
			e.Applis = SectionApplis{BaseSection: base, Etat: "ok", Prioritaires: []AppliMaj{}, Autres: []AppliMaj{}}
		case CleSecurite:
			e.Securite = SectionSecurite{BaseSection: base, Antivirus: []Antivirus{}, PareFeu: []ProfilPareFeu{}}
		case CleDisque:
			e.Disque = SectionDisque{BaseSection: base, Disques: []DisquePhysique{}}
		case CleBatterie:
			e.Batterie = SectionBatterie{BaseSection: base}
		case ClePlantages:
			e.Plantages = SectionPlantages{BaseSection: base, Applis: []AppliPlantee{}, Arrets: []ArretBrutal{}}
		case CleReseau:
			e.Reseau = SectionReseau{BaseSection: base}
		case CleImprimantes:
			e.Imprimantes = SectionImprimantes{BaseSection: base, Imprimantes: []Imprimante{}, Virtuelles: []Imprimante{}}
		case CleAppareils:
			e.Appareils = SectionAppareils{BaseSection: base, Appareils: []AppareilErreur{}}
		case ClePlace:
			e.Place = SectionPlace{BaseSection: base, Elements: []ElementPlace{}, AppDataTop: []DossierPlace{}}
		}
	}
	e.synchroniserResume()
	return e
}

// baseDe : résumé d'une section (pointeur vers le champ typé).
func (e *EtatSante) baseDe(cle string) *BaseSection {
	switch cle {
	case CleMaj:
		return &e.Maj.BaseSection
	case CleApplis:
		return &e.Applis.BaseSection
	case CleSecurite:
		return &e.Securite.BaseSection
	case CleDisque:
		return &e.Disque.BaseSection
	case CleBatterie:
		return &e.Batterie.BaseSection
	case ClePlantages:
		return &e.Plantages.BaseSection
	case CleReseau:
		return &e.Reseau.BaseSection
	case CleImprimantes:
		return &e.Imprimantes.BaseSection
	case CleAppareils:
		return &e.Appareils.BaseSection
	case ClePlace:
		return &e.Place.BaseSection
	}
	return nil
}

// synchroniserResume : reconstruit Sections depuis les champs typés,
// dans l'ordre fixe (l'écran trie).
func (e *EtatSante) synchroniserResume() {
	e.Sections = make([]BaseSection, 0, len(sectionsSante))
	for _, s := range sectionsSante {
		if b := e.baseDe(s.cle); b != nil {
			e.Sections = append(e.Sections, *b)
		}
	}
}

// calculerGeneral : niveau et phrase d'ensemble. Rouge > orange >
// inconnu > vert ; « tout va bien » seulement si tout est lu et vert.
func (e *EtatSante) calculerGeneral() {
	var rouges, oranges, inconnues []string
	dernier := time.Time{}
	for _, s := range sectionsSante {
		b := e.baseDe(s.cle)
		if b == nil || !b.Present {
			continue
		}
		if b.ReleveLe.After(dernier) {
			dernier = b.ReleveLe
		}
		switch b.Niveau {
		case "rouge":
			rouges = append(rouges, b.Nom)
		case "orange":
			oranges = append(oranges, b.Nom)
		case "inconnu":
			inconnues = append(inconnues, b.Nom)
		}
	}
	e.ReleveLe = dernier
	switch {
	case len(rouges) > 0:
		e.Niveau = "rouge"
		if len(rouges) == 1 {
			e.Phrase = "Un point demande ton attention tout de suite : " + joindreFr(rouges) + "."
		} else {
			e.Phrase = fmt.Sprintf("%d points demandent ton attention tout de suite : %s.",
				len(rouges), joindreFr(rouges))
		}
	case len(oranges) > 0:
		e.Niveau = "orange"
		if len(oranges) == 1 {
			e.Phrase = "Un point à regarder : " + joindreFr(oranges) + "."
		} else {
			e.Phrase = fmt.Sprintf("%d points à regarder : %s.", len(oranges), joindreFr(oranges))
		}
		if len(inconnues) > 0 {
			e.Phrase += " Et je n'ai pas pu tout vérifier (" + joindreFr(inconnues) + ")."
		}
	case len(inconnues) > 0:
		e.Niveau = "inconnu"
		if dernier.IsZero() {
			e.Phrase = "Pas encore de relevé."
		} else {
			e.Phrase = "Je n'ai pas pu tout vérifier : " + joindreFr(inconnues) + "."
		}
	default:
		e.Niveau = "vert"
		e.Phrase = "Tout va bien d'après le dernier relevé."
	}
	e.synchroniserResume()
}

func joindreFr(noms []string) string {
	switch len(noms) {
	case 0:
		return ""
	case 1:
		return noms[0]
	default:
		out := ""
		for i, n := range noms {
			if i == len(noms)-1 {
				out += " et " + n
			} else if i > 0 {
				out += ", " + n
			} else {
				out = n
			}
		}
		return out
	}
}

package gardien

// Lot 16E, partie A : modèle du Gardien du PC, catalogue fermé des
// réparations et diagnostics en lecture seule.
//
// Règle absolue du lot : rien n'est changé sur le PC sans un clic de
// l'utilisateur sur « Appliquer ». Ce fichier et les diag_*.go ne
// font que lire : aucun diagnostic ne lance de réparation, aucun
// n'appelle l'IA, tout marche sans internet et avec le pont Python
// arrêté. Une lecture ratée se dit « pas pu vérifier » : jamais
// « tout va bien », jamais une panne.
//
// Jamais de nom de Wi-Fi, d'adresse IP, de MAC, de titre de document
// imprimé ni de chemin personnel dans les pannes, les preuves ou les
// journaux : les scripts de lecture ne les rendent même pas à Go
// quand c'est possible, et l'analyse ne recopie jamais ces champs.

import "time"

// Domaines de diagnostic. « maj » n'est pas un domaine de panne :
// c'est la lecture de la pause des mises à jour Windows (section 7
// du brief), acceptée par Diagnostiquer et rendue dans
// ResultatDiagnostic.PauseMaj.
const (
	DomaineWifi       = "wifi"
	DomaineImprimante = "imprimante"
	DomainePilote     = "pilote"
	DomaineSon        = "son"
	DomainePlantage   = "plantage"
	DomaineMaj        = "maj"
)

// ReparationInfo : une réparation du catalogue fermé (catalogue.go).
// L'écran envoie seulement l'identifiant de la panne et celui de la
// réparation ; Go retrouve la cible dans son dernier diagnostic.
// L'écran n'envoie jamais de commande, de nom de service ni
// d'identifiant d'appareil.
type ReparationInfo struct {
	ID          string `json:"id"`
	Description string `json:"description"`
	// DureeSecondes : durée estimée, dite avant le clic.
	DureeSecondes int `json:"dureeSecondes"`
	// Admin : Windows demandera les droits d'administrateur.
	Admin bool `json:"admin"`
	// AdminSelonWindows : selon la configuration du PC, Windows peut
	// demander les droits (imprimantes). Admin vaut alors faux.
	AdminSelonWindows bool `json:"adminSelonWindows,omitempty"`
	// Redemarrage : un redémarrage du PC est nécessaire ensuite.
	// Aucune réparation du catalogue ne l'exige.
	Redemarrage bool `json:"redemarrage"`
	// RetourArriere : « oui », « non », « sans-objet » ou
	// « point-restauration ».
	RetourArriere string `json:"retourArriere"`
	// Confirmation : deuxième confirmation exigée avant d'appliquer
	// (action irréversible seulement).
	Confirmation bool `json:"confirmation"`
}

// Cible : ce que la réparation doit toucher, retrouvé par Go dans
// son dernier diagnostic. Interne au paquet, jamais sérialisée,
// jamais envoyée à l'écran (elle peut contenir un identifiant
// d'appareil ou un nom d'imprimante).
type Cible struct {
	// Genre : nature de la cible, libre pour la partie B
	// (« carte-wifi », « service », « imprimante », « appareil »,
	// « son », « box »…).
	Genre string
	// InstanceID : identifiant PnP de l'appareil ou de la carte.
	InstanceID string
	// Classe : classe PnP de l'appareil (« Net », « MEDIA », « USB »…).
	Classe string
	// Service : nom du service Windows (« WlanSvc », « Spooler »…).
	Service string
	// Imprimante : nom de l'imprimante visée.
	Imprimante string
	// Port : port de l'imprimante, si utile (jamais affiché).
	Port string
	// NomCarte : nom de la carte réseau (« Wi-Fi », « Ethernet »…)
	// pour Enable/Disable-NetAdapter.
	NomCarte string
	// TravailID : numéro du travail d'impression bloqué.
	TravailID int
	// PilotePresent : un fichier de pilote est présent dans Windows
	// (condition de la réinstallation d'une carte réseau).
	PilotePresent bool
	// AncienEtat : état avant réparation, pour le retour en arrière
	// (ex. {"etat":"pause"}, {"volume":"0","muet":"oui"},
	// {"defaut":"<ancienne imprimante par défaut>"}).
	AncienEtat map[string]string
}

// Panne : un problème trouvé par le diagnostic, avec sa cause
// probable, sa preuve datée et sa solution. Reparation est nil
// quand il n'y a rien à réparer sur le PC (box, opérateur, écran
// bleu…) : seulement des vérifications à faire et, parfois, une page
// Windows à ouvrir (clé de la liste fixe de Mon PC).
type Panne struct {
	// ID : identifiant stable et déterministe (ex. « wifi-service-arrete »).
	// Quand il dépend d'un appareil ou d'une imprimante, il porte un
	// hash court, jamais l'identifiant brut.
	ID string `json:"id"`
	// Domaine : wifi, imprimante, pilote, son ou plantage.
	Domaine string `json:"domaine"`
	// Gravite : rouge, orange ou info. Info = à montrer sur demande,
	// sans alerte (son muet, par exemple).
	Gravite string `json:"gravite"`
	Titre   string `json:"titre"`
	// Cause : cause probable, en français simple.
	Cause string `json:"cause"`
	// Certitude : « sûre » ou « probable ».
	Certitude string `json:"certitude"`
	// Preuve : ce qui a été lu, avec la date du relevé. Aucune donnée
	// personnelle.
	Preuve string `json:"preuve"`
	// Solution : ce qu'il faut faire, en français simple.
	Solution string `json:"solution"`
	// PageWindows : clé de la liste fixe des pages Windows de Mon PC
	// (« reseau », « imprimantes », « windows-update »…), ou vide.
	PageWindows string `json:"pageWindows,omitempty"`
	// Reparation : réparation proposée du catalogue, ou nil.
	Reparation *ReparationInfo `json:"reparation,omitempty"`

	cible Cible
	// signature : identité du fait, pour ne pas redire chaque jour un
	// fait déjà dit (écran bleu d'il y a trois semaines, appareil en
	// erreur depuis des mois). Vide = état présent qui mérite un rappel
	// quotidien (service arrêté, pas d'internet).
	signature string
	// fait16B : cause « Mon PC » du même fait, ou vide.
	fait16B string
}

// CibleInterne : la cible retrouvée par Go pour la réparation.
// Jamais sérialisée, jamais montrée à l'écran.
func (p Panne) CibleInterne() Cible {
	return p.cible
}

// PauseMaj : pause des mises à jour Windows, lue en lecture seule
// (jamais d'écriture de registre : le bouton de l'écran ouvre la
// page Windows Update, où Windows limite lui-même à 35 jours).
type PauseMaj struct {
	// Connue : la lecture a réussi. Faux = pas pu vérifier.
	Connue bool `json:"connue"`
	// Active : une pause est en cours.
	Active bool `json:"active"`
	// Fin : date de fin de la pause, si active.
	Fin time.Time `json:"fin,omitzero"`
	// GereEntreprise : des réglages d'entreprise (stratégies) sont
	// présents ; la pause dépend alors de l'entreprise.
	GereEntreprise bool `json:"gereEntreprise,omitempty"`
	// Phrase : résumé en français simple, prêt à afficher.
	Phrase string `json:"phrase,omitempty"`
}

// SortieDomaine : sorties brutes d'un domaine, rendues par le
// Lecteur. Principal est l'objet JSON complet rendu par le script
// fixe du domaine (événements de plantage inclus, en XML brut dans
// le tableau « evenements » : lus par nom de champ côté Go, jamais
// par le texte affiché, qui change avec la langue du PC).
type SortieDomaine struct {
	Principal string
	// Minidumps : domaine plantage seulement, rempli par le lecteur
	// réel (lecture du dossier des fichiers de plantage et de
	// l'en-tête du plus récent). Nil = pas vérifié, on n'en parle pas.
	Minidumps *InfosMinidumps
}

// InfosMinidumps : ce que le lecteur a pu lire des fichiers de
// plantage (C:\Windows\Minidump). Aucun nom de fichier, aucun chemin
// ne sort d'ici.
type InfosMinidumps struct {
	// Lisible : Windows a laissé lire le dossier. Faux = fichiers
	// protégés par Windows (cas normal sans droits d'administrateur).
	Lisible bool
	// Nombre : fichiers de plantage présents.
	Nombre int
	// PlusRecent : date du fichier le plus récent, si lisible.
	PlusRecent time.Time
	// EnteteLue : l'en-tête 64 bits du plus récent a été lu
	// (signature PAGEDU64 vérifiée, lecture bornée).
	EnteteLue bool
	// CodeEcranBleu et Parametres : lus dans l'en-tête, si EnteteLue.
	CodeEcranBleu uint32
	Parametres    [4]uint64
}

// Lecteur : source des lectures brutes, un domaine à la fois. Le
// lecteur réel Windows est dans diag_source_windows.go (scripts
// PowerShell fixes, lecture seule) ; les tests injectent un faux
// lecteur avec des sorties réalistes. Une erreur = pas pu vérifier.
type Lecteur interface {
	Lire(domaine string) (SortieDomaine, error)
}

// ResultatDiagnostic : pannes trouvées (plus graves d'abord),
// domaines pas pu vérifier (libellés en français, ex. « Wi-Fi : pas
// pu vérifier ») et pause des mises à jour si le domaine « maj » a
// été demandé. Pannes et Inconnus ne sont jamais nil.
type ResultatDiagnostic struct {
	Pannes   []Panne
	Inconnus []string
	PauseMaj PauseMaj
}

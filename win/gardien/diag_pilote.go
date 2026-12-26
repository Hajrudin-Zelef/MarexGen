package gardien

// Lot 16E, partie A : diagnostic des pilotes, lecture seule.
// Appareils dont ConfigManagerErrorCode n'est pas 0 : code traduit,
// classe, version et date du pilote. Un appareil désactivé
// volontairement (22) ou débranché (45) n'est pas une panne.
//
// Sécurité (section 4 du brief) : aucune réparation de pilote pour
// les classes disque, volume, contrôleur de stockage, système,
// processeur, clavier, souris, écran, chiffrement et sécurité —
// conseil et page Windows seulement. Une classe inconnue non plus :
// on ne redémarre pas ce qu'on ne connaît pas. Réinstallation
// refusée pour la carte réseau si aucun fichier de pilote n'est
// présent dans Windows (le redémarrage de l'appareil reste possible).

import (
	"encoding/json"
	"fmt"
	"strings"
	"time"
)

// appareilDiagBrut : un appareil en erreur lu par le script.
type appareilDiagBrut struct {
	Nom           string `json:"nom"`
	InstanceID    string `json:"instanceId"`
	Classe        string `json:"classe"`
	ClassGuid     string `json:"classGuid"`
	Code          int    `json:"code"`
	PiloteVersion string `json:"piloteVersion"`
	PiloteDate    string `json:"piloteDate"`
	PilotePresent bool   `json:"pilotePresent"`
}

type pilotesBrut struct {
	Appareils listeJSON[appareilDiagBrut] `json:"appareils"`
	Erreur    bool                        `json:"erreur"`
}

// phraseCodeAppareilDiag : traduction française des codes
// ConfigManagerErrorCode courants (mêmes phrases que le lot 16B,
// complétées ; systeme est privé, donc table propre au Gardien).
func phraseCodeAppareilDiag(code int) string {
	switch code {
	case 1:
		return "Windows ne parvient pas à configurer cet appareil."
	case 3:
		return "Le pilote de cet appareil est peut-être abîmé, ou le PC manque de mémoire."
	case 10:
		return "Cet appareil ne peut pas démarrer."
	case 12:
		return "Cet appareil ne trouve pas assez de ressources libres pour fonctionner."
	case 14:
		return "Cet appareil ne peut pas fonctionner correctement avant un redémarrage du PC."
	case 16:
		return "Windows ne peut pas identifier toutes les ressources de cet appareil."
	case 18:
		return "Il faut réinstaller les pilotes de cet appareil."
	case 19:
		return "Windows ne peut pas démarrer cet appareil : ses informations de configuration sont abîmées."
	case 21:
		return "Windows est en train de retirer cet appareil."
	case 22:
		return "Cet appareil est désactivé."
	case 24:
		return "Cet appareil est absent ou ne fonctionne pas correctement."
	case 28:
		return "Les pilotes de cet appareil ne sont pas installés."
	case 29:
		return "Cet appareil est désactivé car son micrologiciel ne lui a pas donné les ressources nécessaires."
	case 31:
		return "Windows ne parvient pas à charger les pilotes de cet appareil."
	case 32:
		return "Un pilote ou un service de cet appareil est désactivé."
	case 33:
		return "Windows ne peut pas déterminer les ressources nécessaires à cet appareil."
	case 34:
		return "Windows ne peut pas déterminer les réglages de cet appareil."
	case 35:
		return "Le micrologiciel du PC ne donne pas assez d'informations pour configurer cet appareil."
	case 36:
		return "Cet appareil demande une interruption PCI mais il est réglé en interruption ISA."
	case 37:
		return "Windows ne peut pas initialiser le pilote de cet appareil."
	case 38:
		return "Windows ne peut pas charger le pilote car une ancienne version est encore en mémoire."
	case 39:
		return "Windows ne peut pas charger le pilote : il est peut-être abîmé ou absent."
	case 40:
		return "Windows ne peut pas accéder à cet appareil : ses informations de service sont absentes ou illisibles."
	case 41:
		return "Windows a chargé le pilote mais ne trouve pas l'appareil."
	case 42:
		return "Windows ne peut pas charger le pilote car un appareil identique est déjà présent."
	case 43:
		return "Windows a arrêté cet appareil à cause d'un problème signalé par lui."
	case 44:
		return "Une application ou un service a arrêté cet appareil."
	case 45:
		return "Cet appareil n'est pas connecté actuellement."
	case 46:
		return "Windows ne peut pas accéder à cet appareil car le système est en train de s'arrêter."
	case 47:
		return "Windows ne peut pas utiliser cet appareil car il est préparé pour un retrait en toute sécurité."
	case 48:
		return "Le logiciel de cet appareil est bloqué car il pose des problèmes connus avec Windows."
	case 49:
		return "Windows ne peut pas démarrer de nouveaux appareils car la ruche système est trop grande."
	case 50:
		return "Windows ne peut pas appliquer toutes les propriétés de cet appareil."
	case 51:
		return "Cet appareil attend qu'un autre appareil démarre."
	case 52:
		return "Windows ne peut pas vérifier la signature du pilote de cet appareil."
	case 53:
		return "Cet appareil est réservé au débogage du noyau."
	case 54:
		return "Cet appareil est en cours de réinitialisation."
	default:
		return fmt.Sprintf("Code Windows %d.", code)
	}
}

// classesRefuseesGuid : classes refusées pour les réparations de
// pilote, par ClassGuid (stable quelle que soit la langue du PC).
// Écran couvre Monitor et Display (carte graphique) : redémarrer
// l'affichage peut laisser un écran noir, on ne le propose pas.
var classesRefuseesGuid = map[string]string{
	"{4d36e967-e325-11ce-bfc1-08002be10318}": "disque",
	"{71a27cdd-812a-11d0-bec7-08002be10318}": "volume",
	"{53f5630d-b6bf-11d0-94f2-00a0c91efb8b}": "volume",
	"{4d36e97b-e325-11ce-bfc1-08002be10318}": "contrôleur de stockage",
	"{4d36e96a-e325-11ce-bfc1-08002be10318}": "contrôleur de stockage",
	"{6d807884-7d21-11cf-801c-08002be10318}": "stockage",
	"{4d36e980-e325-11ce-bfc1-08002be10318}": "stockage",
	"{4d36e97d-e325-11ce-bfc1-08002be10318}": "système",
	"{50127dc3-0f36-415e-a6cc-4cb3be910b65}": "processeur",
	"{4d36e96b-e325-11ce-bfc1-08002be10318}": "clavier",
	"{4d36e96f-e325-11ce-bfc1-08002be10318}": "souris",
	"{745a17a0-74d3-11d0-b6fe-00a0c915fb57}": "clavier ou souris",
	"{4d36e96e-e325-11ce-bfc1-08002be10318}": "écran",
	"{4d36e968-e325-11ce-bfc1-08002be10318}": "écran",
	"{53d29ef7-377c-4d14-864b-eb3a85769359}": "sécurité",
	"{50dd5230-ba8a-11d1-bf5d-0000f805f530}": "sécurité",
}

// classesRefuseesNom : mêmes classes par nom PnP (canonique anglais),
// en secours si le ClassGuid est absent ou inconnu.
var classesRefuseesNom = map[string]string{
	"diskdrive":       "disque",
	"volume":          "volume",
	"volumesnapshot":  "volume",
	"scsiadapter":     "contrôleur de stockage",
	"hdc":             "contrôleur de stockage",
	"tapedrive":       "stockage",
	"floppydisk":      "stockage",
	"system":          "système",
	"processor":       "processeur",
	"keyboard":        "clavier",
	"mouse":           "souris",
	"hidclass":        "clavier ou souris",
	"monitor":         "écran",
	"display":         "écran",
	"securitydevices": "sécurité",
	"biometric":       "sécurité",
	"smartcardreader": "sécurité",
	"smartcard":       "sécurité",
	"firmware":        "système",
	"computer":        "système",
}

// classeRefusee : libellé français de la classe refusée, ou vide si
// la réparation de pilote est autorisée pour cette classe. Classe
// inconnue (ni nom ni GUID) : refusée aussi, par prudence.
func classeRefusee(classe, classGuid string) string {
	if libelle, ok := classesRefuseesGuid[strings.ToLower(strings.TrimSpace(classGuid))]; ok {
		return libelle
	}
	if libelle, ok := classesRefuseesNom[strings.ToLower(strings.TrimSpace(classe))]; ok {
		return libelle
	}
	if strings.TrimSpace(classe) == "" && strings.TrimSpace(classGuid) == "" {
		return "inconnue"
	}
	return ""
}

// maxAppareilsDiag : boucle bornée, quel que soit ce que rend le script.
const maxAppareilsDiag = 50

func analyserPilotes(principal string, maintenant time.Time) ([]Panne, bool, error) {
	var brut pilotesBrut
	if err := json.Unmarshal([]byte(principal), &brut); err != nil {
		return nil, false, fmt.Errorf("réponse pilotes illisible")
	}
	if brut.Erreur {
		return nil, false, fmt.Errorf("lecture des appareils en échec")
	}
	var pannes []Panne
	for i, a := range brut.Appareils {
		if i >= maxAppareilsDiag {
			break
		}
		if a.Code == 0 || a.Code == 22 || a.Code == 45 {
			continue // aucun problème, désactivé volontaire, débranché
		}
		pannes = append(pannes, pannePilote(a, maintenant))
	}
	return pannes, false, nil
}

// codesReinstaller : codes pour lesquels redémarrer l'appareil ne suffit
// pas (pilote absent, abîmé ou mal enregistré).
var codesReinstaller = map[int]bool{
	18: true, 19: true, 28: true, 31: true, 37: true, 39: true, 40: true,
}

// pannePilote : une panne par appareil en erreur. Réparation selon
// la classe et le code : redémarrer l'appareil en général, réinstaller
// pour codesReinstaller si le fichier de pilote est présent dans
// Windows. Jamais pour une classe refusée, jamais de réinstallation en
// classe USB (un contrôleur couperait clavier et souris).
func pannePilote(a appareilDiagBrut, maintenant time.Time) Panne {
	nom := textePropre(a.Nom)
	if nom == "" {
		nom = "Appareil sans nom"
	}
	classe := textePropre(a.Classe)
	gravite := "orange"
	if a.Code == 24 {
		gravite = "info" // appareil absent : souvent un reste, sans alerte
	}
	preuve := fmt.Sprintf("Windows signale le code %d pour « %s »", a.Code, nom)
	if classe != "" {
		preuve += fmt.Sprintf(" (classe %s)", classe)
	}
	if version := texteBorne(a.PiloteVersion); version != "" {
		preuve += fmt.Sprintf(", pilote version %s", version)
		if date := dateLue(a.PiloteDate); !date.IsZero() {
			preuve += fmt.Sprintf(" du %s", dateEnFrancais(date))
		}
	} else {
		preuve += ", aucun pilote installé lu"
	}

	cible := Cible{
		Genre: "appareil", InstanceID: a.InstanceID, Classe: classe,
		PilotePresent: a.PilotePresent,
	}
	panne := Panne{
		ID: "pilote-" + hashCourt(a.InstanceID+"|"+nom), Domaine: DomainePilote,
		Gravite:   gravite,
		Titre:     fmt.Sprintf("« %s » est en erreur", nom),
		Cause:     phraseCodeAppareilDiag(a.Code),
		Certitude: "sûre",
		Preuve:    preuveDatee(preuve, maintenant),
		signature: fmt.Sprintf("code-%d", a.Code),
		fait16B:   "sante-appareil:" + strings.ToLower(strings.TrimSpace(a.Nom)),
	}

	refusee := classeRefusee(a.Classe, a.ClassGuid)
	switch {
	case refusee != "":
		panne.Solution = fmt.Sprintf("MarexGen ne touche pas aux appareils de cette classe (%s) : "+
			"chercher un pilote à jour par Windows Update, ou demander de l'aide avant de "+
			"modifier cet appareil dans le Gestionnaire de périphériques.", refusee)
		panne.PageWindows = "windows-update"
		if strings.EqualFold(classe, "Net") {
			panne.PageWindows = "reseau"
		}
		return nouvellePanne(panne, "", cible)
	case a.Code == 28 && !a.PilotePresent:
		// Pilote absent et aucun fichier de pilote dans Windows :
		// réinstallation refusée (carte réseau comprise), et
		// redémarrer ne sert à rien sans pilote.
		panne.Solution = "Aucun fichier de pilote pour cet appareil n'est présent dans Windows : " +
			"MarexGen ne peut pas le réinstaller. Chercher le pilote par Windows Update ou " +
			"sur le site du fabricant."
		panne.PageWindows = "windows-update"
		if strings.EqualFold(classe, "Net") {
			panne.PageWindows = "reseau"
		}
		return nouvellePanne(panne, "", cible)
	case codesReinstaller[a.Code] && a.PilotePresent && !strings.EqualFold(classe, "USB"):
		panne.Solution = "Réinstaller le pilote de l'appareil. Un point de restauration est " +
			"vérifié d'abord, et Windows demandera les droits d'administrateur."
		return nouvellePanne(panne, "pilote-reinstaller", cible)
	default:
		panne.Solution = "Redémarrer l'appareil. Un point de restauration est vérifié d'abord, " +
			"et Windows demandera les droits d'administrateur."
		return nouvellePanne(panne, "pilote-redemarrer", cible)
	}
}

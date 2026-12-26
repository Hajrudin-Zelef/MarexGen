package gardien

// Lot 16E, partie A : diagnostic imprimantes, lecture seule.
// Service Spooler arrêté, travail bloqué, imprimante en pause ou
// « hors connexion », port réseau muet, imprimante par défaut
// virtuelle, papier, encre ou bourrage si Windows le dit.
//
// Le titre du document imprimé n'est jamais lu par le script, donc
// jamais affiché. L'adresse de l'imprimante réseau ne sort pas du
// script : il teste le port lui-même et ne rend qu'un oui/non.
// Les états sont lus en codes numériques (PrinterState,
// DetectedErrorState, StatusMask), jamais en texte localisé.

import (
	"encoding/json"
	"fmt"
	"strings"
	"time"
)

// travailDiagBrut : un travail d'impression, sans titre de document.
type travailDiagBrut struct {
	Imprimante   string `json:"imprimante"`
	ID           int    `json:"id"`
	Soumis       string `json:"soumis"`
	StatutMasque int    `json:"statutMasque"`
}

// imprimanteDiagBrute : une imprimante lue par le script (même forme
// de base que le lot 16B, complétée par PrinterState et le test de
// port fait dans le script).
type imprimanteDiagBrute struct {
	Nom                string `json:"nom"`
	Port               string `json:"port"`
	Pilote             string `json:"pilote"`
	ParDefaut          bool   `json:"parDefaut"`
	PrinterStatus      int    `json:"printerStatus"`
	DetectedErrorState int    `json:"detectedErrorState"`
	EtatImprimante     int    `json:"etatImprimante"` // PrinterState, drapeaux
	WorkOffline        bool   `json:"workOffline"`
	Reseau             bool   `json:"reseau"`
	PortTeste          bool   `json:"portTeste"`
	PortRepond         *bool  `json:"portRepond"`
}

type imprimantesDiagBrut struct {
	Service struct {
		Nom  string `json:"nom"`
		Etat string `json:"etat"`
	} `json:"service"`
	Imprimantes   listeJSON[imprimanteDiagBrute] `json:"imprimantes"`
	Travaux       listeJSON[travailDiagBrut]     `json:"travaux"`
	Erreur        bool                           `json:"erreur"`
	TravauxErreur bool                           `json:"travauxErreur"`
}

// Drapeaux PrinterState (Win32_Printer) et StatusMask
// (Win32_PrintJob), valeurs Microsoft.
const (
	etatImprimantePause     = 0x00000001
	etatImprimanteHorsLigne = 0x00000080

	masqueTravailPause        = 0x0001
	masqueTravailErreur       = 0x0002
	masqueTravailHorsLigne    = 0x0020
	masqueTravailImprime      = 0x0080
	masqueTravailSupprime     = 0x0100
	masqueTravailBloque       = 0x0200
	masqueTravailIntervention = 0x0400
)

// ageTravailBloqueMinutes : même seuil que le lot 16B.
const ageTravailBloqueMinutes = 15

// maxImprimantesDiag : boucle bornée.
const maxImprimantesDiag = 50

func analyserImprimantesDiag(principal string, maintenant time.Time) ([]Panne, bool, error) {
	var brut imprimantesDiagBrut
	if err := json.Unmarshal([]byte(principal), &brut); err != nil {
		return nil, false, fmt.Errorf("réponse imprimantes illisible")
	}
	arrete, connu := serviceArrete(brut.Service.Etat)
	if brut.Erreur && !arrete {
		return nil, false, fmt.Errorf("lecture des imprimantes en échec")
	}
	if arrete {
		// Spooler arrêté : c'est la cause première, les autres états
		// d'imprimante ne sont pas fiables tant qu'il est arrêté.
		return []Panne{nouvellePanne(Panne{
			ID: "imprimante-spooler", Domaine: DomaineImprimante, Gravite: "rouge",
			Titre:     "Le service d'impression est arrêté",
			Cause:     "Le service d'impression de Windows (Spooler) est arrêté : Windows ne peut pas imprimer.",
			Certitude: "sûre",
			Preuve:    preuveDatee("Le service Spooler est lu à l'état arrêté", maintenant),
			Solution: "Démarrer le service d'impression. Windows demandera les droits " +
				"d'administrateur.",
			PageWindows: "imprimantes",
		}, "imprimante-spooler", Cible{Genre: "service", Service: "Spooler"})}, false, nil
	}
	if !connu && len(brut.Imprimantes) == 0 {
		return nil, false, fmt.Errorf("état du service d'impression illisible")
	}

	partiel := brut.TravauxErreur
	var pannes []Panne
	var defautVirtuelle *imprimanteDiagBrute
	var vraieImprimante *imprimanteDiagBrute
	for i := range brut.Imprimantes {
		if i >= maxImprimantesDiag {
			break
		}
		p := &brut.Imprimantes[i]
		if textePropre(p.Nom) == "" {
			continue
		}
		if estImprimanteVirtuelleDiag(*p) {
			if p.ParDefaut {
				defautVirtuelle = p
			}
		} else if vraieImprimante == nil {
			vraieImprimante = p
		}
		pannes = append(pannes, pannesImprimante(*p, brut.Travaux, maintenant)...)
	}

	// Imprimante par défaut virtuelle alors qu'une vraie existe :
	// les impressions partent en PDF ou ailleurs sans le dire.
	if defautVirtuelle != nil && vraieImprimante != nil {
		nomVirtuelle := textePropre(defautVirtuelle.Nom)
		nomVraie := textePropre(vraieImprimante.Nom)
		pannes = append(pannes, nouvellePanne(Panne{
			ID: "imprimante-defaut-virtuelle", Domaine: DomaineImprimante, Gravite: "orange",
			Titre: "L'imprimante par défaut est virtuelle",
			Cause: fmt.Sprintf("L'imprimante par défaut est « %s », qui n'imprime pas sur papier, "+
				"alors qu'une vraie imprimante existe (« %s »).", nomVirtuelle, nomVraie),
			Certitude: "sûre",
			Preuve: preuveDatee(fmt.Sprintf("Windows lit « %s » comme imprimante par défaut", nomVirtuelle),
				maintenant),
			Solution:    fmt.Sprintf("Choisir « %s » comme imprimante par défaut.", nomVraie),
			PageWindows: "imprimantes",
		}, "imprimante-defaut", Cible{
			Genre: "imprimante", Imprimante: vraieImprimante.Nom,
			AncienEtat: map[string]string{"defaut": defautVirtuelle.Nom},
		}))
	}
	// Une seule bulle tant que le fait dure, pas une par jour.
	for i := range pannes {
		pannes[i].signature = signaturePresente
	}
	return pannes, partiel, nil
}

// pannesImprimante : pannes d'une imprimante, dans l'ordre travail
// bloqué, pause, port muet / hors ligne, papier-encre-bourrage. Le
// travail n'est « bloqué » que si l'imprimante est prête : quand elle est
// éteinte, en pause ou sans papier, la vraie cause est ailleurs, et
// proposer de supprimer le document le ferait perdre pour rien.
func pannesImprimante(p imprimanteDiagBrute, travaux listeJSON[travailDiagBrut], maintenant time.Time) []Panne {
	nom := textePropre(p.Nom)
	hash := hashCourt(p.Nom)
	cible := Cible{Genre: "imprimante", Imprimante: p.Nom, Port: p.Port}
	var pannes []Panne

	enPause := p.EtatImprimante&etatImprimantePause != 0
	horsLigne := p.WorkOffline || p.PrinterStatus == 7 || p.DetectedErrorState == 9 ||
		p.EtatImprimante&etatImprimanteHorsLigne != 0
	portMuet := p.Reseau && p.PortTeste && p.PortRepond != nil && !*p.PortRepond
	pasPrete := enPause || horsLigne || portMuet
	switch p.DetectedErrorState {
	case 4, 6, 7, 8, 11: // papier, encre, capot, bourrage, bac plein
		pasPrete = true
	}
	enAttente := 0

	// Travail bloqué : trop vieux, ou en erreur selon Windows.
	var bloques []travailDiagBrut
	plusAncienMinutes := 0
	for _, t := range travaux {
		if !strings.EqualFold(strings.TrimSpace(t.Imprimante), strings.TrimSpace(p.Nom)) ||
			t.StatutMasque&(masqueTravailImprime|masqueTravailSupprime) != 0 {
			continue // autre imprimante, ou document gardé après impression
		}
		enAttente++
		age := 0
		if soumis := dateLue(t.Soumis); !soumis.IsZero() {
			age = int(maintenant.Sub(soumis).Minutes())
			if age < 0 {
				age = 0
			}
		}
		enErreur := t.StatutMasque&(masqueTravailErreur|masqueTravailBloque|
			masqueTravailIntervention|masqueTravailHorsLigne) != 0
		if age >= ageTravailBloqueMinutes || enErreur {
			bloques = append(bloques, t)
			if age > plusAncienMinutes {
				plusAncienMinutes = age
			}
		}
	}
	if len(bloques) > 0 && !pasPrete {
		// Le plus ancien travail bloqué est la cible de la suppression.
		cibleTravail := cible
		cibleTravail.TravailID = bloques[0].ID
		for _, t := range bloques {
			if dateLue(t.Soumis).Before(dateLue(bloques[0].Soumis)) {
				cibleTravail.TravailID = t.ID
			}
		}
		reparation := "imprimante-supprimer-travail"
		solution := "Supprimer le travail bloqué. Le document ne sera pas imprimé et " +
			"on ne peut pas revenir en arrière."
		if len(bloques) >= 2 {
			reparation = "imprimante-vider-file"
			solution = "Vider la file d'impression. Les documents en attente sur TOUTES les " +
				"imprimantes ne seront pas imprimés et on ne peut pas revenir en arrière."
		}
		preuve := fmt.Sprintf("%s en attente sur « %s »", plurielDiag(len(bloques),
			"travail bloqué", "travaux bloqués"), nom)
		if plusAncienMinutes > 0 {
			preuve += fmt.Sprintf(", le plus ancien depuis %d minutes", plusAncienMinutes)
		}
		pannes = append(pannes, nouvellePanne(Panne{
			ID: "imprimante-travail-bloque-" + hash, Domaine: DomaineImprimante, Gravite: "orange",
			Titre:       fmt.Sprintf("Un travail d'impression est bloqué sur « %s »", nom),
			Cause:       "Un travail d'impression n'avance plus et bloque la file.",
			Certitude:   "probable",
			Preuve:      preuveDatee(preuve, maintenant),
			Solution:    solution,
			PageWindows: "imprimantes",
		}, reparation, cibleTravail))
	}

	// Une imprimante éteinte n'est pas une panne tant que rien n'attend.
	graviteAbsente := "info"
	if enAttente > 0 {
		graviteAbsente = "orange"
	}

	if enPause {
		ciblePause := cible
		ciblePause.AncienEtat = map[string]string{"etat": "pause"}
		pannes = append(pannes, nouvellePanne(Panne{
			ID: "imprimante-en-pause-" + hash, Domaine: DomaineImprimante, Gravite: "orange",
			Titre:       fmt.Sprintf("« %s » est en pause", nom),
			Cause:       "L'impression est en pause dans Windows : les travaux attendent sans partir.",
			Certitude:   "sûre",
			Preuve:      preuveDatee(fmt.Sprintf("Windows lit « %s » à l'état en pause", nom), maintenant),
			Solution:    "Reprendre l'impression.",
			PageWindows: "imprimantes",
		}, "imprimante-reprendre", ciblePause))
	}

	if portMuet {
		// Cause plus précise que « hors connexion » : l'imprimante
		// réseau ne répond pas du tout.
		pannes = append(pannes, nouvellePanne(Panne{
			ID: "imprimante-port-muet-" + hash, Domaine: DomaineImprimante, Gravite: graviteAbsente,
			Titre:     fmt.Sprintf("« %s » ne répond pas sur le réseau", nom),
			Cause:     "L'imprimante réseau ne répond pas : elle est peut-être éteinte, débranchée ou sur un autre réseau.",
			Certitude: "probable",
			Preuve: preuveDatee(fmt.Sprintf("Le port réseau de « %s » n'a pas répondu au test", nom),
				maintenant),
			Solution: "Vérifier que l'imprimante est allumée et reliée au même réseau que le PC " +
				"(câble ou Wi-Fi), puis réessayer.",
			PageWindows: "imprimantes",
		}, "", cible))
	} else if horsLigne && !enPause {
		cibleHorsLigne := cible
		cibleHorsLigne.AncienEtat = map[string]string{"etat": "hors-ligne"}
		pannes = append(pannes, nouvellePanne(Panne{
			ID: "imprimante-hors-ligne-" + hash, Domaine: DomaineImprimante, Gravite: graviteAbsente,
			Titre:     fmt.Sprintf("« %s » est hors connexion", nom),
			Cause:     "Windows a mis l'imprimante « hors connexion » : les travaux ne partent pas.",
			Certitude: "sûre",
			Preuve:    preuveDatee(fmt.Sprintf("Windows lit « %s » hors connexion", nom), maintenant),
			Solution: "Remettre l'imprimante en ligne. Si elle reste hors connexion, vérifier " +
				"qu'elle est allumée et branchée.",
			PageWindows: "imprimantes",
		}, "imprimante-reprendre", cibleHorsLigne))
	}

	// Papier, encre, bourrage : seulement si Windows le dit.
	if panne, ok := panneEtatImprimante(p, nom, hash, cible, maintenant); ok {
		pannes = append(pannes, panne)
	}
	return pannes
}

// panneEtatImprimante : DetectedErrorState traduit, sans réparation
// (c'est à l'utilisateur de mettre du papier ou de retirer la feuille).
func panneEtatImprimante(p imprimanteDiagBrute, nom, hash string, cible Cible, maintenant time.Time) (Panne, bool) {
	var id, titre, cause, solution, gravite string
	switch p.DetectedErrorState {
	case 3:
		id, gravite = "imprimante-papier-bientot-vide-", "info"
		titre = fmt.Sprintf("« %s » va bientôt manquer de papier", nom)
		cause = "Windows signale que le papier est bientôt vide."
		solution = "Prévoir du papier dans le bac."
	case 4:
		id, gravite = "imprimante-plus-de-papier-", "orange"
		titre = fmt.Sprintf("« %s » n'a plus de papier", nom)
		cause = "Windows signale qu'il n'y a plus de papier."
		solution = "Mettre du papier dans le bac, puis relancer l'impression."
	case 5:
		id, gravite = "imprimante-encre-bientot-vide-", "info"
		titre = fmt.Sprintf("« %s » va bientôt manquer d'encre ou de toner", nom)
		cause = "Windows signale que l'encre ou le toner est bientôt vide."
		solution = "Prévoir une cartouche de rechange."
	case 6:
		id, gravite = "imprimante-plus-dencre-", "orange"
		titre = fmt.Sprintf("« %s » n'a plus d'encre ou de toner", nom)
		cause = "Windows signale qu'il n'y a plus d'encre ou de toner."
		solution = "Remplacer la cartouche, puis relancer l'impression."
	case 7:
		id, gravite = "imprimante-capot-ouvert-", "orange"
		titre = fmt.Sprintf("Le capot de « %s » est ouvert", nom)
		cause = "Windows signale que le capot de l'imprimante est ouvert."
		solution = "Refermer le capot de l'imprimante."
	case 8:
		id, gravite = "imprimante-bourrage-", "orange"
		titre = fmt.Sprintf("Bourrage papier sur « %s »", nom)
		cause = "Windows signale un bourrage papier."
		solution = "Retirer doucement la feuille coincée en suivant les indications de " +
			"l'imprimante, puis relancer l'impression."
	case 11:
		id, gravite = "imprimante-bac-plein-", "orange"
		titre = fmt.Sprintf("Le bac de sortie de « %s » est plein", nom)
		cause = "Windows signale que le bac de sortie est plein."
		solution = "Retirer les feuilles du bac de sortie."
	default:
		return Panne{}, false
	}
	return nouvellePanne(Panne{
		ID: id + hash, Domaine: DomaineImprimante, Gravite: gravite,
		Titre:     titre,
		Cause:     cause,
		Certitude: "probable",
		Preuve: preuveDatee(fmt.Sprintf("Windows signale cet état pour « %s » (code d'état %d)",
			nom, p.DetectedErrorState), maintenant),
		Solution:    solution,
		PageWindows: "imprimantes",
	}, "", cible), true
}

// estImprimanteVirtuelleDiag : imprimante qui n'imprime pas sur
// papier, reconnue par son port et son pilote (mêmes motifs que le
// lot 16B, réécrits ici car systeme est privé).
func estImprimanteVirtuelleDiag(p imprimanteDiagBrute) bool {
	port := strings.ToLower(strings.TrimSpace(p.Port))
	pilote := strings.ToLower(strings.TrimSpace(p.Pilote))
	nom := strings.ToLower(strings.TrimSpace(p.Nom))
	if strings.HasPrefix(port, "portprompt") || strings.HasPrefix(port, "xpsport") ||
		strings.HasPrefix(port, "nul:") || strings.HasPrefix(port, "file:") ||
		strings.Contains(port, "nitropdf") || strings.Contains(port, "anydesk") ||
		strings.Contains(port, "onenote") || strings.Contains(port, "pdf") ||
		strings.Contains(port, "document converter") {
		return true
	}
	for _, motif := range []string{
		"pdf", "onenote", "anydesk", "universal document converter",
		"xps document writer", "microsoft print to pdf", "print to pdf",
		"fax", "nitro", "cute pdf", "cutepdf", "virtual printer",
	} {
		if strings.Contains(pilote, motif) {
			return true
		}
	}
	if port == "" || strings.HasPrefix(port, "wsd") || strings.HasPrefix(port, "usb") ||
		strings.HasPrefix(port, "lpt") || strings.HasPrefix(port, "com") ||
		strings.HasPrefix(port, "ip_") || strings.HasPrefix(port, "network") {
		for _, motif := range []string{"pdf", "onenote", "anydesk", "universal document converter"} {
			if strings.Contains(nom, motif) {
				return true
			}
		}
	}
	return false
}

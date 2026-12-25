package systeme

// Lot 16B : section Imprimantes (toutes les heures). Lecture seule ; le port
// et l'adresse d'une imprimante ne sont jamais recopiés dans l'état.

import (
	"encoding/json"
	"fmt"
	"sort"
	"strings"
	"time"
)

type travailBrut struct {
	Nom    string `json:"nom,omitempty"`
	Soumis string `json:"soumis"`
}

type imprimanteBrute struct {
	Nom                string        `json:"nom"`
	Port               string        `json:"port"`
	Pilote             string        `json:"pilote"`
	ParDefaut          bool          `json:"parDefaut"`
	PrinterStatus      int           `json:"printerStatus"`
	DetectedErrorState int           `json:"detectedErrorState"`
	WorkOffline        bool          `json:"workOffline"`
	Jobs               []travailBrut `json:"jobs"`
	Reseau             bool          `json:"reseau"`
	PortTeste          bool          `json:"portTeste"`
	PortRepond         *bool         `json:"portRepond"`
	Hote               string        `json:"hote,omitempty"`
	PortNum            int           `json:"portNum,omitempty"`
}

type imprimantesBrut struct {
	Service struct {
		Nom  string `json:"nom"`
		Etat string `json:"etat"`
	} `json:"service"`
	Imprimantes   []imprimanteBrute `json:"imprimantes"`
	Travaux       []travailBrut     `json:"travaux"`
	Erreur        bool              `json:"erreur"`
	TravauxErreur bool              `json:"travauxErreur"`
}

// normaliserNomTravail : Win32_PrintJob.Name vaut « Nom imprimante, 12 » ;
// retirer le numéro après la DERNIÈRE virgule.
func normaliserNomTravail(nom string) string {
	nom = strings.TrimSpace(nom)
	if i := strings.LastIndex(nom, ","); i >= 0 {
		nom = strings.TrimSpace(nom[:i])
	}
	return nom
}

func estImprimanteVirtuelle(p imprimanteBrute) bool {
	port := strings.ToLower(strings.TrimSpace(p.Port))
	pilote := strings.ToLower(strings.TrimSpace(p.Pilote))
	nom := strings.ToLower(strings.TrimSpace(p.Nom))
	// Ports et pilotes reconnus : c'est la base demandée (pas le nom seul).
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
	// Repli sur les noms connus seulement si port/pilote ne tranchent pas.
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

func analyserImprimantes(brut []byte, maintenant time.Time) (SectionImprimantes, error) {
	var sortie imprimantesBrut
	if err := json.Unmarshal(brut, &sortie); err != nil {
		return SectionImprimantes{}, fmt.Errorf("réponse imprimantes illisible")
	}
	sec := SectionImprimantes{Imprimantes: []Imprimante{}, Virtuelles: []Imprimante{}}
	etatService := strings.ToLower(strings.TrimSpace(sortie.Service.Etat))
	switch etatService {
	case "running", "en cours", "started":
		sec.ServiceImprimerieEtat = "en cours"
	case "stopped", "arrêté", "arrete", "arrêtée", "arretee":
		sec.ServiceImprimerieEtat = "arrêté"
		sec.ServiceImprimerieArrete = true
	default:
		sec.ServiceImprimerieEtat = "inconnu"
	}
	if sortie.Erreur {
		if !sec.ServiceImprimerieArrete {
			return SectionImprimantes{}, fmt.Errorf("lecture des imprimantes en échec")
		}
		sec.Avertissement = "Liste des imprimantes illisible : le service d'impression est arrêté."
	}
	if sortie.TravauxErreur {
		sec.TravauxIllisible = true
		sec.Avertissement = fusionAvertissement(sec.Avertissement,
			"Lecture des travaux d'impression impossible : leur âge n'est pas vérifié.")
	}
	for _, p := range sortie.Imprimantes {
		nom := propre(p.Nom)
		if nom == "" {
			continue
		}
		im := Imprimante{Nom: nom, ParDefaut: p.ParDefaut, Virtuelle: estImprimanteVirtuelle(p)}
		if im.Virtuelle {
			// Une imprimante virtuelle n'est jamais testée sur le réseau.
			im.Reseau = false
		} else {
			im.Reseau = p.Reseau
			im.PortTeste = p.PortTeste
			if p.PortRepond != nil {
				v := *p.PortRepond
				im.PortRepond = &v
			}
		}
		var erreurs []string
		if p.WorkOffline {
			erreurs = append(erreurs, "hors ligne")
		}
		if msg := phraseErreurImprimante(p.DetectedErrorState); msg != "" {
			erreurs = append(erreurs, msg)
		}
		im.Erreur = strings.Join(erreurs, ", ")
		// Travaux : bloc par imprimante (compatibilité) + bloc global
		// Win32_PrintJob (nom brut « Imprimante, 12 »).
		dateTravaux := make([]time.Time, 0, len(p.Jobs))
		for _, j := range p.Jobs {
			if j.Nom == "" || strings.EqualFold(normaliserNomTravail(j.Nom), nom) {
				dateTravaux = append(dateTravaux, dateISO(j.Soumis))
			}
		}
		for _, j := range sortie.Travaux {
			if strings.EqualFold(normaliserNomTravail(j.Nom), nom) {
				dateTravaux = append(dateTravaux, dateISO(j.Soumis))
			}
		}
		im.TravauxEnAttente = len(dateTravaux)
		for _, t := range dateTravaux {
			if t.IsZero() {
				continue
			}
			age := int(maintenant.Sub(t).Minutes())
			if age < 0 {
				age = 0
			}
			if age > im.TravailPlusAncienMinutes {
				im.TravailPlusAncienMinutes = age
			}
		}
		if p.ParDefaut {
			sec.ParDefaut = nom
		}
		if im.TravauxEnAttente > 0 && im.TravailPlusAncienMinutes > 15 {
			sec.TravailBloque = true
		}
		if im.Virtuelle {
			sec.Virtuelles = append(sec.Virtuelles, im)
		} else {
			sec.Imprimantes = append(sec.Imprimantes, im)
		}
	}
	// Tri : par défaut d'abord puis nom, pour un affichage stable.
	parDefautPuisNom := func(liste []Imprimante) {
		sort.SliceStable(liste, func(i, j int) bool {
			if liste[i].ParDefaut != liste[j].ParDefaut {
				return liste[i].ParDefaut
			}
			return strings.ToLower(liste[i].Nom) < strings.ToLower(liste[j].Nom)
		})
	}
	parDefautPuisNom(sec.Imprimantes)
	parDefautPuisNom(sec.Virtuelles)

	erreurSignalee := false
	for _, im := range append(append([]Imprimante{}, sec.Imprimantes...), sec.Virtuelles...) {
		if im.Erreur != "" {
			erreurSignalee = true
		}
	}
	switch {
	case sec.ServiceImprimerieArrete:
		sec.Niveau = "rouge"
		sec.Phrase = "Le service d'impression est arrêté : Windows ne peut pas imprimer."
	case sec.TravailBloque:
		sec.Niveau = "orange"
		var bloques []string
		for _, im := range append(append([]Imprimante{}, sec.Imprimantes...), sec.Virtuelles...) {
			if im.TravauxEnAttente > 0 && im.TravailPlusAncienMinutes > 15 {
				bloques = append(bloques, fmt.Sprintf("%s (depuis %d min)", im.Nom, im.TravailPlusAncienMinutes))
			}
		}
		sec.Phrase = "Un travail d'impression est bloqué depuis plus de 15 min : " + strings.Join(bloques, ", ") + "."
	case erreurSignalee:
		sec.Niveau = "orange"
		sec.Phrase = "Windows signale une erreur sur une imprimante."
	case sec.ServiceImprimerieEtat == "inconnu":
		sec.Niveau = "inconnu"
		sec.Phrase = "Je n'ai pas pu lire l'état du service d'impression."
	default:
		sec.Niveau = "vert"
		// Windows dit souvent « prête » pour une imprimante éteinte : ne
		// jamais promettre qu'elle fonctionne.
		sec.Phrase = "Windows ne signale pas d'erreur sur les imprimantes."
	}
	return sec, nil
}

func phraseErreurImprimante(code int) string {
	switch code {
	case 0, 2:
		return ""
	case 1:
		return "erreur signalée"
	case 3:
		return "papier bientôt vide"
	case 4:
		return "plus de papier"
	case 5:
		return "toner bientôt vide"
	case 6:
		return "plus de toner"
	case 7:
		return "capot ouvert"
	case 8:
		return "bourrage papier"
	case 9:
		return "hors ligne"
	case 10:
		return "service demandé"
	case 11:
		return "bac de sortie plein"
	default:
		return fmt.Sprintf("erreur signalée (code %d)", code)
	}
}

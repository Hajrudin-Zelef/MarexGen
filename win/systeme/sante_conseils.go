package systeme

// Lot 16B : conseils écrits dans le code (aucun appel au modèle), tirés
// seulement des sections réellement lues. Ignorer = 30 jours, sauf si la
// gravité augmente.

import (
	"fmt"
	"sort"
	"time"
)

const dureeIgnoreConseil = 30 * 24 * time.Hour

func sectionLue(b BaseSection) bool {
	return b.Present && b.Niveau != "absent" && b.Erreur == "" && !b.ReleveLe.IsZero()
}

func calculerConseils(etat EtatSante, ignores map[string]conseilIgnore, maintenant time.Time) []Conseil {
	var liste []Conseil
	ajouter := func(c Conseil) { liste = append(liste, c) }

	// Batterie sous 50 % ET arrêts brutaux : cause possible, pas certaine.
	if sectionLue(etat.Batterie.BaseSection) && sectionLue(etat.Plantages.BaseSection) &&
		etat.Batterie.Present && etat.Batterie.SantePourcent != nil &&
		*etat.Batterie.SantePourcent < 50 && etat.Plantages.Arrets7Jours > 0 {
		sante := *etat.Batterie.SantePourcent
		grav := 2
		if sante < 30 || etat.Plantages.Arrets7Jours >= 3 {
			grav = 3
		}
		ajouter(Conseil{
			ID:     "batterie-arrets",
			Phrase: "Fais contrôler la batterie et son connecteur.",
			Raison: fmt.Sprintf("Cause possible, pas certaine : batterie à %d %% et %s en 7 jours.",
				sante, pluriel(etat.Plantages.Arrets7Jours, "arrêt brutal", "arrêts brutaux")),
			Action:   "sam",
			Question: "Ma batterie est sous 50 % et le PC a eu des arrêts brutaux : que vérifier ?",
			Gravite:  grav,
		})
	}

	// Applications exposées à mettre à jour.
	if sectionLue(etat.Applis.BaseSection) && len(etat.Applis.Prioritaires) > 0 {
		ajouter(Conseil{
			ID:     "applis-exposees",
			Phrase: "Mets à jour tes applications exposées.",
			Raison: fmt.Sprintf("%s exposée%s à mettre à jour.",
				pluriel(len(etat.Applis.Prioritaires), "application", "applications"),
				map[bool]string{true: "", false: "s"}[len(etat.Applis.Prioritaires) == 1]),
			Action:  "page",
			ClePage: "applications",
			Gravite: 2,
		})
	}

	// Imprimante par défaut virtuelle alors qu'une vraie existe.
	if sectionLue(etat.Imprimantes.BaseSection) && len(etat.Imprimantes.Imprimantes) > 0 {
		defautVirtuelle := false
		for _, v := range etat.Imprimantes.Virtuelles {
			if v.ParDefaut {
				defautVirtuelle = true
				break
			}
		}
		if defautVirtuelle {
			ajouter(Conseil{
				ID:      "imprimante-virtuelle",
				Phrase:  "Choisis une vraie imprimante par défaut.",
				Raison:  "L'imprimante par défaut est virtuelle alors qu'une vraie imprimante existe.",
				Action:  "page",
				ClePage: "imprimantes",
				Gravite: 2,
			})
		}
	}

	// Internet lent alors que le Wi-Fi (ou le câble) est bon.
	if sectionLue(etat.Reseau.BaseSection) && etat.Reseau.InternetMs != nil {
		estCable := etat.Reseau.Carte != nil && normaliserTypeCarte(etat.Reseau.Carte.Type) == "cable"
		boxOk := etat.Reseau.BoxMs != nil && *etat.Reseau.BoxMs <= 50
		signalOk := estCable || etat.Reseau.Carte == nil || etat.Reseau.Carte.SignalPourcent == nil ||
			*etat.Reseau.Carte.SignalPourcent >= 40
		if *etat.Reseau.InternetMs > 300 && boxOk && signalOk {
			phrase := "Internet lent alors que ton Wi-Fi est bon."
			raison := "La box répond vite et le signal est bon : la connexion est en cause."
			if estCable {
				phrase = "Internet lent alors que ta connexion par câble est bonne."
				raison = "La box répond vite : la connexion est en cause."
			}
			ajouter(Conseil{
				ID:      "internet-lent",
				Phrase:  phrase,
				Raison:  raison,
				Action:  "page",
				ClePage: "reseau",
				Gravite: 2,
			})
		}
	}

	// Windows.old à retirer.
	if sectionLue(etat.Place.BaseSection) {
		for _, e := range etat.Place.Elements {
			if e.Cle == "windows-old" && !e.Absent && e.TailleOctets > 0 {
				ajouter(Conseil{
					ID:      "windows-old",
					Phrase:  "Retire Windows.old.",
					Raison:  "Ancienne version de Windows : " + tailleLisible(e.TailleOctets) + " récupérables.",
					Action:  "page",
					ClePage: "stockage",
					Gravite: 1,
				})
				break
			}
		}
	}

	// Filtre des conseils ignorés (30 jours, sauf gravité en hausse).
	filtres := make([]Conseil, 0, len(liste))
	for _, c := range liste {
		if ig, ok := ignores[c.ID]; ok && !ig.Date.IsZero() {
			age := maintenant.Sub(ig.Date)
			if age >= 0 && age < dureeIgnoreConseil && c.Gravite <= ig.Gravite {
				continue
			}
		}
		filtres = append(filtres, c)
	}
	sort.SliceStable(filtres, func(i, j int) bool {
		return filtres[i].Gravite > filtres[j].Gravite
	})
	if len(filtres) > 3 {
		filtres = filtres[:3]
	}
	if filtres == nil {
		filtres = []Conseil{}
	}
	return filtres
}

package gardien

// Lot 16E, partie A : diagnostic du son, lecture seule. Services
// Audiosrv et AudioEndpointBuilder, aucune sortie active, son muet
// ou volume à 0, pilote audio en erreur.
//
// Muet et volume à 0 : gravité info, à montrer sur demande, sans
// alerte, car c'est souvent voulu (la surveillance n'alerte pas sur
// les pannes info). La lecture du muet et du volume se fait dans le
// script fixe (interface audio de Windows), sans le pont Python :
// seul l'enlèvement du muet passe par pc.py, côté réparation.

import (
	"encoding/json"
	"fmt"
	"strings"
	"time"
)

// appareilSonBrut : une carte son lue par le script.
type appareilSonBrut struct {
	Nom        string `json:"nom"`
	Code       int    `json:"code"`
	InstanceID string `json:"instanceId"`
}

type sonBrut struct {
	ServiceAudio   string                     `json:"serviceAudio"`
	ServicePoints  string                     `json:"servicePoints"`
	SortiesActives *int                       `json:"sortiesActives"`
	Appareils      listeJSON[appareilSonBrut] `json:"appareils"`
	Muet           *bool                      `json:"muet"`
	Volume         *int                       `json:"volume"` // 0 à 100, null si illisible
	Erreur         bool                       `json:"erreur"`
}

func analyserSon(principal string, maintenant time.Time) ([]Panne, bool, error) {
	var brut sonBrut
	if err := json.Unmarshal([]byte(principal), &brut); err != nil {
		return nil, false, fmt.Errorf("réponse son illisible")
	}
	if brut.Erreur {
		return nil, false, fmt.Errorf("lecture du son en échec")
	}

	// Services arrêtés : cause première, le reste n'est pas fiable.
	audioArrete, audioConnu := serviceArrete(brut.ServiceAudio)
	pointsArrete, pointsConnu := serviceArrete(brut.ServicePoints)
	if (audioConnu && audioArrete) || (pointsConnu && pointsArrete) {
		var arretes []string
		ancien := map[string]string{}
		if audioConnu && audioArrete {
			arretes = append(arretes, "le service audio de Windows (Audiosrv)")
			ancien["Audiosrv"] = "arrêté"
		}
		if pointsConnu && pointsArrete {
			arretes = append(arretes, "le service des sorties audio (AudioEndpointBuilder)")
			ancien["AudioEndpointBuilder"] = "arrêté"
		}
		preuve := "Service arrêté lu dans Windows : "
		for i, a := range arretes {
			if i > 0 {
				preuve += " et "
			}
			preuve += a
		}
		return []Panne{nouvellePanne(Panne{
			ID: "son-services-arretes", Domaine: DomaineSon, Gravite: "rouge",
			Titre:     "Les services du son sont arrêtés",
			Cause:     "Un service du son de Windows est arrêté : le PC ne peut pas jouer de son.",
			Certitude: "sûre",
			Preuve:    preuveDatee(preuve, maintenant),
			Solution: "Redémarrer les services du son. Windows demandera les droits " +
				"d'administrateur.",
		}, "son-services", Cible{
			Genre: "service", Service: "Audiosrv", AncienEtat: ancien,
		})}, false, nil
	}
	if !audioConnu && !pointsConnu && brut.SortiesActives == nil && len(brut.Appareils) == 0 {
		return nil, false, fmt.Errorf("lecture du son incomplète")
	}

	var pannes []Panne

	// Pilote audio en erreur (22 désactivé volontaire et 45 débranché
	// ne sont pas des pannes).
	for i, a := range brut.Appareils {
		if i >= 10 {
			break
		}
		if a.Code == 0 || a.Code == 22 || a.Code == 45 {
			continue
		}
		nom := textePropre(a.Nom)
		if nom == "" {
			nom = "Carte son"
		}
		pannes = append(pannes, nouvellePanne(Panne{
			ID:      "son-pilote-erreur-" + hashCourt(a.InstanceID+"|"+nom),
			Domaine: DomaineSon, Gravite: "orange",
			Titre: fmt.Sprintf("Le pilote son « %s » est en erreur", nom),
			Cause: fmt.Sprintf("Windows signale une erreur sur la carte son (code %d : %s)",
				a.Code, phraseCodeAppareilDiag(a.Code)),
			Certitude: "sûre",
			Preuve: preuveDatee(fmt.Sprintf("Le code d'erreur de « %s » lu dans Windows est %d",
				nom, a.Code), maintenant),
			Solution: "Redémarrer l'appareil son. Un point de restauration est vérifié " +
				"d'abord, et Windows demandera les droits d'administrateur.",
		}, "pilote-redemarrer", Cible{
			Genre: "appareil", InstanceID: a.InstanceID, Classe: "MEDIA",
		}))
		pannes[len(pannes)-1].signature = fmt.Sprintf("code-%d", a.Code)
		pannes[len(pannes)-1].fait16B = "sante-appareil:" + strings.ToLower(strings.TrimSpace(a.Nom))
	}

	// Aucune sortie active (et pas déjà expliqué par un pilote en erreur).
	if brut.SortiesActives != nil && *brut.SortiesActives == 0 && len(pannes) == 0 {
		pannes = append(pannes, nouvellePanne(Panne{
			ID: "son-aucune-sortie", Domaine: DomaineSon, Gravite: "orange",
			Titre:     "Aucune sortie son active",
			Cause:     "Windows ne voit aucune sortie son active (haut-parleurs, casque…).",
			Certitude: "probable",
			Preuve:    preuveDatee("Aucune sortie son active n'a été lue dans Windows", maintenant),
			Solution: "Brancher des haut-parleurs ou un casque, puis choisir la sortie dans " +
				"les réglages son de Windows. Vérifier aussi que la sortie n'est pas désactivée.",
		}, "", Cible{Genre: "son"}))
		pannes[len(pannes)-1].signature = signaturePresente
		return pannes, false, nil
	}

	// Muet ou volume à 0 : info, sans alerte. Seulement si une sortie
	// existe ; muet/volume illisibles (null) ne donnent aucune panne.
	sortiePresente := brut.SortiesActives == nil || *brut.SortiesActives > 0
	muet := brut.Muet != nil && *brut.Muet
	volumeZero := brut.Volume != nil && *brut.Volume == 0
	if sortiePresente && (muet || volumeZero) {
		titre := "Le son est muet"
		cause := "Le son du PC est coupé (muet)."
		preuve := "Windows lit la sortie son à l'état muet"
		ancien := map[string]string{"muet": "oui"}
		if brut.Volume != nil {
			ancien["volume"] = fmt.Sprintf("%d", *brut.Volume)
		}
		if !muet && volumeZero {
			titre = "Le volume est à 0"
			cause = "Le volume du PC est à 0."
			preuve = "Windows lit le volume de la sortie son à 0"
			ancien = map[string]string{"muet": "non", "volume": "0"}
		}
		pannes = append(pannes, nouvellePanne(Panne{
			ID: "son-muet", Domaine: DomaineSon, Gravite: "info",
			Titre:     titre,
			Cause:     cause + " C'est souvent voulu : aucune alerte pour cela.",
			Certitude: "sûre",
			Preuve:    preuveDatee(preuve, maintenant),
			Solution:  "Enlever le muet et remettre le volume à 30.",
		}, "son-muet-volume", Cible{Genre: "son", AncienEtat: ancien}))
	}
	return pannes, false, nil
}

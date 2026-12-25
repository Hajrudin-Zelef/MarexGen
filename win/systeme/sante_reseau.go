package systeme

// Lot 16B : section Réseau (toutes les heures). Toute la lecture est locale,
// en lecture seule ; le nom du Wi-Fi, les adresses IP et les MAC ne sortent
// jamais de ce fichier (ils sont ignorés au parsing).

import (
	"encoding/json"
	"fmt"
	"math"
	"strings"
	"time"
)

type carteReseauBrute struct {
	Nom            string `json:"nom"`
	Type           string `json:"type"`
	Connecte       *bool  `json:"connecte"`
	DebitMbps      *int   `json:"debitMbps"`
	SignalPourcent *int   `json:"signalPourcent"`
	Bande          string `json:"bande"`
	Canal          *int   `json:"canal"`
	// Champs volontairement ignorés (jamais recopiés dans l'état).
	SSID       string `json:"ssid"`
	AdresseIP  string `json:"adresseIp"`
	MAC        string `json:"mac"`
	Passerelle string `json:"passerelle"`
}

type reseauBrut struct {
	Cartes              []carteReseauBrute `json:"cartes"`
	Carte               *carteReseauBrute  `json:"carte"`
	LocalisationRefusee bool               `json:"localisationRefusee"`
	BoxMs               *float64           `json:"boxMs"`
	BoxMaxMs            *float64           `json:"boxMaxMs"`
	InternetMs          *float64           `json:"internetMs"`
	InternetMaxMs       *float64           `json:"internetMaxMs"`
	DnsOk               bool               `json:"dnsOk"`
	DnsMs               *float64           `json:"dnsMs"`
	HttpsOk             bool               `json:"httpsOk"`
	PingBloque          bool               `json:"pingBloque"`
	Deconnexions        []string           `json:"deconnexions"`
	Veilles             []string           `json:"veilles"`
}

func copieInt(v *int) *int {
	if v == nil {
		return nil
	}
	x := *v
	return &x
}

func copieFloat(v *float64) *float64 {
	if v == nil {
		return nil
	}
	x := *v
	return &x
}

// analyserReseau : interprète la sortie fixe de la source (WLAN API + mesures
// PowerShell). Une carte déconnectée est ignorée. Le ping bloqué avec DNS et
// HTTPS OK n'est jamais « Internet coupé ».
func analyserReseau(brut []byte, maintenant time.Time) (SectionReseau, error) {
	var sortie reseauBrut
	if err := json.Unmarshal(brut, &sortie); err != nil {
		return SectionReseau{}, fmt.Errorf("réponse réseau illisible")
	}
	sec := SectionReseau{
		LocalisationRefusee: sortie.LocalisationRefusee,
		BoxMs:               copieFloat(sortie.BoxMs),
		BoxMaxMs:            copieFloat(sortie.BoxMaxMs),
		InternetMs:          copieFloat(sortie.InternetMs),
		InternetMaxMs:       copieFloat(sortie.InternetMaxMs),
		DnsOk:               sortie.DnsOk,
		DnsMs:               copieFloat(sortie.DnsMs),
		HttpsOk:             sortie.HttpsOk,
	}
	// Carte active : la première connectée (Wi-Fi prioritaire si plusieurs).
	cartes := sortie.Cartes
	if len(cartes) == 0 && sortie.Carte != nil {
		cartes = []carteReseauBrute{*sortie.Carte}
	}
	var choisie *carteReseauBrute
	for i := range cartes {
		c := &cartes[i]
		connecte := c.Connecte == nil || *c.Connecte
		if !connecte {
			continue
		}
		if choisie == nil || (normaliserTypeCarte(c.Type) == "wifi" && normaliserTypeCarte(choisie.Type) != "wifi") {
			choisie = c
		}
	}
	if choisie != nil {
		typ := normaliserTypeCarte(choisie.Type)
		if typ == "" && (choisie.SignalPourcent != nil || choisie.Bande != "" || choisie.Canal != nil) {
			typ = "wifi"
		}
		if typ == "" {
			typ = "cable"
		}
		sec.Carte = &CarteReseau{
			Type:           typ,
			DebitMbps:      copieInt(choisie.DebitMbps),
			SignalPourcent: copieInt(choisie.SignalPourcent),
			Bande:          propre(choisie.Bande),
			Canal:          copieInt(choisie.Canal),
		}
	}
	if sec.LocalisationRefusee {
		sec.Avertissement = "Localisation désactivée : le Wi-Fi n'a pas pu être lu."
	}
	// Déconnexions 8003 sur 7 jours, sans celles à moins de 2 min d'une
	// veille ou d'un arrêt.
	limite := maintenant.Add(-7 * 24 * time.Hour)
	var veilles []time.Time
	for _, s := range sortie.Veilles {
		if t := dateISO(s); !t.IsZero() {
			veilles = append(veilles, t)
		}
	}
	for _, s := range sortie.Deconnexions {
		t := dateISO(s)
		if t.IsZero() || t.Before(limite) {
			continue
		}
		proche := false
		for _, v := range veilles {
			if math.Abs(t.Sub(v).Minutes()) < 2 {
				proche = true
				break
			}
		}
		if !proche {
			sec.Deconnexions7Jours++
		}
	}
	sec.BaseSection.Avertissement = fusionAvertissement(sec.BaseSection.Avertissement, "")

	pingBloque := sortie.PingBloque || (sortie.BoxMs == nil && sortie.InternetMs == nil)
	if pingBloque {
		if sortie.DnsOk && sortie.HttpsOk {
			sec.MesureBloquee = true
		} else if !sortie.LocalisationRefusee || (sortie.BoxMs == nil && !sortie.DnsOk && !sortie.HttpsOk) {
			sec.AucuneConnexion = true
		}
	}
	if !sortie.DnsOk && !sortie.HttpsOk && !sortie.PingBloque &&
		sortie.BoxMs == nil && sortie.InternetMs == nil && sec.Carte == nil {
		sec.AucuneConnexion = true
	}
	if sec.InternetMs == nil && !sortie.DnsOk && !sortie.HttpsOk {
		sec.AucuneConnexion = true
	}

	if sec.AucuneConnexion {
		sec.Niveau = "rouge"
		sec.Phrase = "Aucune connexion réseau."
		return sec, nil
	}
	if sec.MesureBloquee {
		sec.Niveau = "vert"
		sec.Phrase = "Mesure bloquée par ce réseau : le ping ne répond pas, mais DNS et HTTPS fonctionnent."
		if sec.Deconnexions7Jours >= 10 {
			sec.Niveau = "orange"
			sec.Phrase += fmt.Sprintf(" Wi-Fi instable : %d déconnexions en 7 jours.", sec.Deconnexions7Jours)
		}
		return sec, nil
	}

	lentInternet := sec.InternetMs != nil && *sec.InternetMs > 300
	boxLente := sec.BoxMs != nil && *sec.BoxMs > 50
	signalFaible := sec.Carte != nil && sec.Carte.SignalPourcent != nil && *sec.Carte.SignalPourcent < 40
	instable := sec.Deconnexions7Jours >= 10

	switch {
	case boxLente || signalFaible:
		sec.Probleme = "wifi"
	case lentInternet:
		sec.Probleme = "connexion"
	}
	if boxLente || signalFaible || lentInternet || instable {
		sec.Niveau = "orange"
	} else {
		sec.Niveau = "vert"
	}

	var morceaux []string
	switch {
	case sec.Probleme == "connexion":
		phrase := "Internet est lent, ton Wi-Fi est bon : la connexion est en cause"
		if sec.InternetMs != nil {
			phrase += fmt.Sprintf(" (%s ms de moyenne, max %s ms", nombre(*sec.InternetMs), nombre(valFloat(sec.InternetMaxMs)))
			if sec.BoxMs != nil {
				phrase += fmt.Sprintf(" contre %s ms pour la box", nombre(*sec.BoxMs))
			}
			phrase += ")"
		}
		morceaux = append(morceaux, phrase)
	case sec.Probleme == "wifi":
		var raisons []string
		if signalFaible {
			raisons = append(raisons, fmt.Sprintf("signal faible (%d %%)", *sec.Carte.SignalPourcent))
		}
		if boxLente {
			raisons = append(raisons, fmt.Sprintf("la box répond lentement (%s ms)", nombre(*sec.BoxMs)))
		}
		morceaux = append(morceaux, "Le Wi-Fi est en cause : "+strings.Join(raisons, " et "))
	default:
		if sec.Carte != nil && sec.Carte.Type == "wifi" {
			morceaux = append(morceaux, "Wi-Fi connecté, connexion correcte")
		} else if sec.Carte != nil {
			morceaux = append(morceaux, "Connexion par câble correcte")
		} else {
			morceaux = append(morceaux, "Connexion correcte")
		}
	}
	if instable && sec.Niveau == "orange" && sec.Probleme != "connexion" && sec.Probleme != "wifi" {
		morceaux = append(morceaux, fmt.Sprintf("Wi-Fi instable : %d déconnexions en 7 jours", sec.Deconnexions7Jours))
	}
	sec.Phrase = majuscule(strings.Join(morceaux, " ; ")) + "."
	if len(morceaux) == 0 {
		sec.Phrase = "Connexion correcte."
	}
	return sec, nil
}

func valFloat(v *float64) float64 {
	if v == nil {
		return 0
	}
	return *v
}

func normaliserTypeCarte(t string) string {
	switch strings.ToLower(strings.TrimSpace(t)) {
	case "wifi", "wi-fi", "wlan":
		return "wifi"
	case "cable", "câble", "ethernet", "ethernet/802.3", "802.3":
		return "cable"
	default:
		return ""
	}
}

func fusionAvertissement(a, b string) string {
	if a == "" {
		return b
	}
	if b == "" {
		return a
	}
	return a + " " + b
}

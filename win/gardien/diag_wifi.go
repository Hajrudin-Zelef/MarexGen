package gardien

// Lot 16E, partie A : diagnostic Wi-Fi et réseau, lecture seule.
// Ordre strict du brief, on s'arrête à la première cause trouvée :
// aucune carte, carte désactivée, pilote en erreur, service WlanSvc
// arrêté, radio coupée, non connecté, pas d'adresse valable
// (169.254), box muette, DNS en panne, internet coupé alors que la
// box répond.
//
// Un PC relié par câble n'a pas de « panne Wi-Fi » : les causes
// propres au Wi-Fi sont sautées, seuls les contrôles de la connexion
// (adresse, box, DNS, internet) restent, car ils valent aussi pour
// le câble. Quand la panne vient de la box ou de l'opérateur, aucune
// réparation du PC n'est proposée.
//
// Le nom du Wi-Fi, les adresses IP et les MAC ne sortent jamais du
// script de lecture : il ne rend que des états et des oui/non.

import (
	"encoding/json"
	"fmt"
	"strings"
	"time"
)

// carteDiagBrute : une carte réseau physique lue par le script.
type carteDiagBrute struct {
	Genre      string `json:"genre"` // wifi, cable, autre
	Etat       string `json:"etat"`  // Up, Disconnected, Disabled, Not Present…
	Admin      string `json:"admin"` // Up, Down
	CodeErreur int    `json:"codeErreur"`
	InstanceID string `json:"instanceId"`
	Nom        string `json:"nom"`
}

// wifiBrut : sortie du script fixe du domaine wifi.
type wifiBrut struct {
	ServiceWlan    string                    `json:"serviceWlan"`
	Cartes         listeJSON[carteDiagBrute] `json:"cartes"`
	Radio          *string                   `json:"radio"` // On, Off, Disabled, Inconnu, null
	AdresseValable bool                      `json:"adresseValable"`
	AdresseApipa   bool                      `json:"adresseApipa"`
	Passerelle     bool                      `json:"passerellePresente"`
	MesuresFaites  bool                      `json:"mesuresFaites"`
	BoxRepond      *bool                     `json:"boxRepond"`
	InternetRepond bool                      `json:"internetRepond"`
	DnsOk          bool                      `json:"dnsOk"`
	HttpsOk        bool                      `json:"httpsOk"`
	Erreur         bool                      `json:"erreur"`
}

// rangCarteWifi : meilleure carte Wi-Fi d'abord (connectée, puis
// présente, puis désactivée).
func rangCarteWifi(c carteDiagBrute) int {
	switch {
	case strings.EqualFold(c.Etat, "Up"):
		return 0
	case strings.EqualFold(c.Etat, "Disconnected"):
		return 1
	case strings.EqualFold(c.Etat, "Disabled"):
		return 3
	default:
		return 2
	}
}

func analyserWifi(principal string, maintenant time.Time) ([]Panne, bool, error) {
	var brut wifiBrut
	if err := json.Unmarshal([]byte(principal), &brut); err != nil {
		return nil, false, fmt.Errorf("réponse Wi-Fi illisible")
	}
	if brut.Erreur {
		return nil, false, fmt.Errorf("lecture Wi-Fi en échec")
	}

	var wifi *carteDiagBrute
	cableConnecte := false
	cablePresent := false
	for i := range brut.Cartes {
		c := &brut.Cartes[i]
		switch c.Genre {
		case "wifi":
			if wifi == nil || rangCarteWifi(*c) < rangCarteWifi(*wifi) {
				wifi = c
			}
		case "cable":
			cablePresent = true
			if strings.EqualFold(c.Etat, "Up") {
				cableConnecte = true
			}
		}
	}
	wifiConnecte := wifi != nil && strings.EqualFold(wifi.Etat, "Up")

	// Causes propres au Wi-Fi, dans l'ordre strict, seulement si le
	// PC n'est relié ni par Wi-Fi ni par câble.
	if !wifiConnecte && !cableConnecte {
		if panne, trouvee := causeWifi(brut, wifi, cablePresent, maintenant); trouvee {
			// Souvent voulu (mode avion, PC emporté) : une seule bulle
			// tant que cela dure. Un service arrêté, lui, est rappelé.
			if panne.ID != "wifi-service-arrete" {
				panne.signature = signaturePresente
			}
			return []Panne{panne}, false, nil
		}
	}

	// Connexion présente (Wi-Fi ou câble) : adresse, box, DNS,
	// internet, dans cet ordre.
	if panne, trouvee := causeConnexion(brut, wifi, cableConnecte && !wifiConnecte, maintenant); trouvee {
		return []Panne{panne}, false, nil
	}
	return nil, false, nil
}

// causeWifi : première cause Wi-Fi trouvée, dans l'ordre du brief.
func causeWifi(brut wifiBrut, wifi *carteDiagBrute, cablePresent bool, maintenant time.Time) (Panne, bool) {
	// 1. Aucune carte Wi-Fi.
	if wifi == nil {
		cause := "Aucune carte Wi-Fi n'est détectée sur ce PC."
		if cablePresent {
			cause = "Aucune carte Wi-Fi n'est détectée et le câble réseau n'est pas branché."
		}
		return nouvellePanne(Panne{
			ID: "wifi-aucune-carte", Domaine: DomaineWifi, Gravite: "orange",
			Titre:     "Pas de connexion réseau",
			Cause:     cause,
			Certitude: "sûre",
			Preuve:    preuveDatee("Windows ne voit aucune carte Wi-Fi et aucune connexion par câble", maintenant),
			Solution: "Brancher un câble réseau, ou vérifier dans le Gestionnaire de " +
				"périphériques si la carte Wi-Fi est présente. Si le PC n'a pas de " +
				"carte Wi-Fi, il faut un adaptateur Wi-Fi USB.",
			PageWindows: "reseau",
		}, "", Cible{Genre: "carte-wifi"}), true
	}

	cible := Cible{
		Genre: "carte-wifi", InstanceID: wifi.InstanceID, Classe: "Net",
		NomCarte: wifi.Nom,
	}

	// 2. Carte désactivée.
	if strings.EqualFold(wifi.Etat, "Disabled") || strings.EqualFold(wifi.Admin, "Down") {
		return nouvellePanne(Panne{
			ID: "wifi-carte-desactivee", Domaine: DomaineWifi, Gravite: "rouge",
			Titre:       "La carte Wi-Fi est désactivée",
			Cause:       "La carte Wi-Fi est désactivée dans Windows, donc aucun réseau Wi-Fi ne peut être joint.",
			Certitude:   "sûre",
			Preuve:      preuveDatee("Windows voit la carte Wi-Fi à l'état désactivé", maintenant),
			Solution:    "Activer la carte Wi-Fi. Windows demandera les droits d'administrateur.",
			PageWindows: "reseau",
		}, "wifi-activer-carte", cible), true
	}

	// 3. Pilote en erreur (22 désactivé volontaire et 45 débranché ne
	// sont pas des pannes ; le cas désactivé est déjà traité ci-dessus).
	if wifi.CodeErreur != 0 && wifi.CodeErreur != 22 && wifi.CodeErreur != 45 {
		return nouvellePanne(Panne{
			ID: "wifi-pilote-erreur", Domaine: DomaineWifi, Gravite: "rouge",
			Titre: "Le pilote de la carte Wi-Fi est en erreur",
			Cause: fmt.Sprintf("Windows signale une erreur sur la carte Wi-Fi (code %d : %s)",
				wifi.CodeErreur, strings.TrimSuffix(phraseCodeAppareilDiag(wifi.CodeErreur), ".")),
			Certitude: "sûre",
			Preuve: preuveDatee(fmt.Sprintf("Le code d'erreur de la carte Wi-Fi lu dans Windows est %d",
				wifi.CodeErreur), maintenant),
			Solution: "Redémarrer la carte Wi-Fi. Si l'erreur reste, mettre son pilote " +
				"à jour par Windows Update.",
			PageWindows: "reseau",
		}, "wifi-redemarrer-carte", cible), true
	}

	// 4. Service WlanSvc arrêté.
	if arrete, connu := serviceArrete(brut.ServiceWlan); connu && arrete {
		cibleService := cible
		cibleService.Genre = "service"
		cibleService.Service = "WlanSvc"
		return nouvellePanne(Panne{
			ID: "wifi-service-arrete", Domaine: DomaineWifi, Gravite: "rouge",
			Titre:       "Le service Wi-Fi de Windows est arrêté",
			Cause:       "Le service qui gère le Wi-Fi (WlanSvc) est arrêté, donc Windows ne peut pas se connecter.",
			Certitude:   "sûre",
			Preuve:      preuveDatee("Le service WlanSvc est lu à l'état arrêté", maintenant),
			Solution:    "Démarrer le service Wi-Fi de Windows. Windows demandera les droits d'administrateur.",
			PageWindows: "reseau",
		}, "wifi-service", cibleService), true
	}

	// 5. Radio coupée (mode avion ou interrupteur Wi-Fi).
	if brut.Radio != nil && (strings.EqualFold(*brut.Radio, "Off") ||
		strings.EqualFold(*brut.Radio, "Disabled")) {
		return nouvellePanne(Panne{
			ID: "wifi-radio-coupee", Domaine: DomaineWifi, Gravite: "rouge",
			Titre:       "La radio Wi-Fi est coupée",
			Cause:       "La radio Wi-Fi est éteinte, comme en mode avion : le PC ne peut voir aucun réseau.",
			Certitude:   "sûre",
			Preuve:      preuveDatee("Windows lit la radio Wi-Fi à l'état éteint", maintenant),
			Solution:    "Rallumer la radio Wi-Fi. Vérifier aussi que le mode avion est désactivé.",
			PageWindows: "reseau",
		}, "wifi-radio", cible), true
	}

	// 6. Non connecté à un réseau.
	certitude := "sûre"
	preuve := "La carte Wi-Fi est active mais reliée à aucun réseau"
	if brut.Radio == nil || strings.EqualFold(*brut.Radio, "Inconnu") {
		certitude = "probable"
		preuve = "La carte Wi-Fi est active mais reliée à aucun réseau, et l'état de la radio n'a pas pu être lu"
	}
	return nouvellePanne(Panne{
		ID: "wifi-non-connecte", Domaine: DomaineWifi, Gravite: "orange",
		Titre:     "Le PC n'est relié à aucun réseau Wi-Fi",
		Cause:     "La carte Wi-Fi marche, mais le PC n'est connecté à aucun réseau.",
		Certitude: certitude,
		Preuve:    preuveDatee(preuve, maintenant),
		Solution: "Choisir un réseau Wi-Fi dans les réglages Windows et s'y connecter. " +
			"Si le réseau habituel n'apparaît pas, vérifier que la box est allumée.",
		PageWindows: "reseau",
	}, "", cible), true
}

// causeConnexion : adresse, box, DNS, internet, dans cet ordre, pour
// une connexion présente (Wi-Fi ou câble). Box et opérateur : aucune
// réparation du PC.
func causeConnexion(brut wifiBrut, wifi *carteDiagBrute, parCable bool, maintenant time.Time) (Panne, bool) {
	cible := Cible{Genre: "carte-wifi", Classe: "Net"}
	if wifi != nil {
		cible.InstanceID = wifi.InstanceID
		cible.NomCarte = wifi.Nom
	}
	lien := "Wi-Fi"
	if parCable {
		lien = "câble"
		cible.Genre = "carte-cable"
	}

	// 7. Pas d'adresse valable (adresse automatique 169.254 ou pas de
	// passerelle : la box n'a pas donné d'adresse complète).
	if !brut.AdresseValable || !brut.Passerelle {
		preuve := "La connexion est présente mais Windows n'a pas d'adresse réseau valable"
		if brut.AdresseApipa {
			preuve = "Windows s'est donné une adresse automatique en 169.254, faute de réponse de la box"
		} else if brut.AdresseValable && !brut.Passerelle {
			preuve = "Windows a une adresse mais aucune passerelle : la box n'a pas donné d'adresse complète"
		}
		reparation := "wifi-redemarrer-carte"
		solution := "Redémarrer la carte Wi-Fi. Si cela ne suffit pas, redémarrer la box " +
			"(la débrancher 30 secondes) : c'est elle qui donne les adresses."
		if parCable {
			reparation = ""
			solution = "Redémarrer la box (la débrancher 30 secondes) : c'est elle qui donne " +
				"les adresses. Vérifier aussi le câble entre le PC et la box."
		}
		return nouvellePanne(Panne{
			ID: "wifi-adresse-invalide", Domaine: DomaineWifi, Gravite: "rouge",
			Titre:       "Pas d'adresse réseau valable",
			Cause:       "Le PC est relié par " + lien + ", mais la box ne lui a pas donné d'adresse valable.",
			Certitude:   "probable",
			Preuve:      preuveDatee(preuve, maintenant),
			Solution:    solution,
			PageWindows: "reseau",
		}, reparation, cible), true
	}

	if !brut.MesuresFaites {
		// Adresse valable mais mesures non faites : on ne conclut pas
		// sur la box ni sur internet.
		return Panne{}, false
	}
	boxRepond := brut.BoxRepond != nil && *brut.BoxRepond
	// Le ping peut être bloqué par le réseau : si les noms se
	// résolvent ou si HTTPS répond, la connexion marche.
	if brut.DnsOk && brut.HttpsOk {
		return Panne{}, false
	}

	// 8. Box muette : elle ne répond pas et rien ne passe.
	if brut.BoxRepond != nil && !boxRepond && !brut.InternetRepond && !brut.DnsOk && !brut.HttpsOk {
		return nouvellePanne(Panne{
			ID: "wifi-box-muette", Domaine: DomaineWifi, Gravite: "rouge",
			Titre:     "La box ne répond pas",
			Cause:     "Le PC est relié par " + lien + ", mais la box ne répond pas : la panne vient de la box, pas du PC.",
			Certitude: "probable",
			Preuve: preuveDatee("La box n'a répondu à aucune mesure, et ni les noms de sites ni internet ne passent",
				maintenant),
			Solution: "Vérifier les voyants de la box, la redémarrer (la débrancher 30 secondes) " +
				"et vérifier son câble. Si elle reste muette, contacter l'opérateur.",
			PageWindows: "reseau",
		}, "", Cible{Genre: "box"}), true
	}

	// 9. DNS en panne : internet répond par adresse, mais les noms de
	// sites ne se résolvent pas.
	if !brut.DnsOk && (brut.InternetRepond || brut.HttpsOk) {
		return nouvellePanne(Panne{
			ID: "wifi-dns", Domaine: DomaineWifi, Gravite: "orange",
			Titre:     "Les noms de sites ne se résolvent pas (DNS)",
			Cause:     "La connexion marche, mais la résolution des noms de sites (DNS) est en panne.",
			Certitude: "probable",
			Preuve: preuveDatee("Internet répond par adresse, mais aucun nom de site n'a pu être résolu",
				maintenant),
			Solution: "Vider le cache DNS du PC. Si cela ne suffit pas, redémarrer la box : " +
				"elle fournit le DNS.",
			PageWindows: "reseau",
		}, "wifi-vider-dns", Cible{Genre: "dns"}), true
	}

	// 10. Internet coupé alors que la box répond : opérateur, pas de
	// réparation du PC.
	if boxRepond && !brut.InternetRepond && !brut.HttpsOk {
		return nouvellePanne(Panne{
			ID: "wifi-internet-coupe", Domaine: DomaineWifi, Gravite: "rouge",
			Titre:     "Internet est coupé, la box répond",
			Cause:     "La box répond au PC, mais internet ne répond pas : la panne vient de la box ou de l'opérateur, pas du PC.",
			Certitude: "probable",
			Preuve: preuveDatee("La box répond aux mesures, mais internet et les sites ne répondent pas",
				maintenant),
			Solution: "Vérifier les voyants de la box et la redémarrer (la débrancher 30 secondes). " +
				"Si internet reste coupé, contacter l'opérateur.",
			PageWindows: "reseau",
		}, "", Cible{Genre: "box"}), true
	}

	return Panne{}, false
}

package gardien

// Lot 16E, partie A : tests du diagnostic Wi-Fi. Ordre strict des
// causes, câble sans panne Wi-Fi, box/opérateur sans réparation du
// PC. Sorties réalistes en français et en anglais.

import (
	"strings"
	"testing"
)

func panneWifiDiag(t *testing.T, sortie string) (Panne, bool) {
	t.Helper()
	lecteur := lecteurFauxDiag{sorties: map[string]SortieDomaine{
		DomaineWifi: {Principal: sortie}}}
	resultat := Diagnostiquer(lecteur, []string{DomaineWifi}, maintenantDiag)
	if len(resultat.Inconnus) != 0 {
		t.Fatalf("inconnus inattendus : %v (sortie %s)", resultat.Inconnus, sortie)
	}
	if len(resultat.Pannes) == 0 {
		return Panne{}, false
	}
	if len(resultat.Pannes) != 1 {
		t.Fatalf("une seule cause Wi-Fi attendue, %d pannes : %+v", len(resultat.Pannes), resultat.Pannes)
	}
	return resultat.Pannes[0], true
}

const carteWifiDeconnecteeDiag = `{"genre":"wifi","etat":"Disconnected","admin":"Up",
	"codeErreur":0,"instanceId":"PCI\\VEN_0000&DEV_0001","nom":"Wi-Fi"}`

func TestDiagWifiOrdreDesCauses(t *testing.T) {
	cas := []struct {
		nom        string
		sortie     string
		id         string
		reparation string // vide = aucune réparation du PC
	}{
		{
			"aucune carte",
			`{"serviceWlan":"Running","cartes":[],"radio":null,"erreur":false}`,
			"wifi-aucune-carte", "",
		},
		{
			"carte désactivée avant service arrêté",
			`{"serviceWlan":"Stopped","cartes":[{"genre":"wifi","etat":"Disabled","admin":"Down",
				"codeErreur":22,"instanceId":"X","nom":"Wi-Fi"}],"radio":"Off","erreur":false}`,
			"wifi-carte-desactivee", "wifi-activer-carte",
		},
		{
			"pilote en erreur avant service arrêté",
			`{"serviceWlan":"Stopped","cartes":[{"genre":"wifi","etat":"Disconnected","admin":"Up",
				"codeErreur":43,"instanceId":"X","nom":"Wi-Fi"}],"radio":"Off","erreur":false}`,
			"wifi-pilote-erreur", "wifi-redemarrer-carte",
		},
		{
			"service arrêté avant radio coupée",
			`{"serviceWlan":"Stopped","cartes":[` + carteWifiDeconnecteeDiag + `],
				"radio":"Off","erreur":false}`,
			"wifi-service-arrete", "wifi-service",
		},
		{
			"service arrêté en français",
			`{"serviceWlan":"Arrêté","cartes":[` + carteWifiDeconnecteeDiag + `],
				"radio":"On","erreur":false}`,
			"wifi-service-arrete", "wifi-service",
		},
		{
			"radio coupée",
			`{"serviceWlan":"Running","cartes":[` + carteWifiDeconnecteeDiag + `],
				"radio":"Off","erreur":false}`,
			"wifi-radio-coupee", "wifi-radio",
		},
		{
			"non connecté",
			`{"serviceWlan":"Running","cartes":[` + carteWifiDeconnecteeDiag + `],
				"radio":"On","erreur":false}`,
			"wifi-non-connecte", "",
		},
		{
			"adresse 169.254",
			`{"serviceWlan":"Running","cartes":[{"genre":"wifi","etat":"Up","admin":"Up",
				"codeErreur":0,"instanceId":"X","nom":"Wi-Fi"}],"radio":"On",
				"adresseValable":false,"adresseApipa":true,"passerellePresente":false,
				"mesuresFaites":false,"erreur":false}`,
			"wifi-adresse-invalide", "wifi-redemarrer-carte",
		},
		{
			"box muette, pas de réparation du PC",
			`{"serviceWlan":"Running","cartes":[{"genre":"wifi","etat":"Up","admin":"Up",
				"codeErreur":0,"instanceId":"X","nom":"Wi-Fi"}],"radio":"On",
				"adresseValable":true,"passerellePresente":true,"mesuresFaites":true,
				"boxRepond":false,"internetRepond":false,"dnsOk":false,"httpsOk":false,
				"erreur":false}`,
			"wifi-box-muette", "",
		},
		{
			"DNS en panne, internet répond par adresse",
			`{"serviceWlan":"Running","cartes":[{"genre":"wifi","etat":"Up","admin":"Up",
				"codeErreur":0,"instanceId":"X","nom":"Wi-Fi"}],"radio":"On",
				"adresseValable":true,"passerellePresente":true,"mesuresFaites":true,
				"boxRepond":true,"internetRepond":true,"dnsOk":false,"httpsOk":true,
				"erreur":false}`,
			"wifi-dns", "wifi-vider-dns",
		},
		{
			"internet coupé, box répond, pas de réparation du PC",
			`{"serviceWlan":"Running","cartes":[{"genre":"wifi","etat":"Up","admin":"Up",
				"codeErreur":0,"instanceId":"X","nom":"Wi-Fi"}],"radio":"On",
				"adresseValable":true,"passerellePresente":true,"mesuresFaites":true,
				"boxRepond":true,"internetRepond":false,"dnsOk":false,"httpsOk":false,
				"erreur":false}`,
			"wifi-internet-coupe", "",
		},
	}
	for _, c := range cas {
		panne, trouvee := panneWifiDiag(t, c.sortie)
		if !trouvee {
			t.Errorf("%s : aucune panne, attendu %s", c.nom, c.id)
			continue
		}
		if panne.ID != c.id {
			t.Errorf("%s : id = %q, attendu %q", c.nom, panne.ID, c.id)
		}
		if c.reparation == "" && panne.Reparation != nil {
			t.Errorf("%s : réparation %q proposée à tort", c.nom, panne.Reparation.ID)
		}
		if c.reparation != "" && (panne.Reparation == nil || panne.Reparation.ID != c.reparation) {
			t.Errorf("%s : réparation = %+v, attendu %s", c.nom, panne.Reparation, c.reparation)
		}
		if !strings.Contains(panne.Preuve, "26 décembre 2026") {
			t.Errorf("%s : preuve sans date : %q", c.nom, panne.Preuve)
		}
		if panne.Certitude != "sûre" && panne.Certitude != "probable" {
			t.Errorf("%s : certitude = %q", c.nom, panne.Certitude)
		}
	}
}

func TestDiagWifiCableSansPanneWifi(t *testing.T) {
	// Câble connecté et tout marche, Wi-Fi désactivé : aucune panne.
	panne, trouvee := panneWifiDiag(t, `{"serviceWlan":"Stopped","cartes":[
		{"genre":"wifi","etat":"Disabled","admin":"Down","codeErreur":22,"instanceId":"X","nom":"Wi-Fi"},
		{"genre":"cable","etat":"Up","admin":"Up","codeErreur":0,"instanceId":"Y","nom":"Ethernet"}],
		"radio":"Off","adresseValable":true,"passerellePresente":true,"mesuresFaites":true,
		"boxRepond":true,"internetRepond":true,"dnsOk":true,"httpsOk":true,"erreur":false}`)
	if trouvee {
		t.Fatalf("câble connecté : panne Wi-Fi à tort : %+v", panne)
	}
	// Câble connecté mais box muette : panne de connexion, sans
	// réparation du PC et sans accuser le Wi-Fi.
	panne, trouvee = panneWifiDiag(t, `{"serviceWlan":"Running","cartes":[
		{"genre":"cable","etat":"Up","admin":"Up","codeErreur":0,"instanceId":"Y","nom":"Ethernet"}],
		"radio":null,"adresseValable":true,"passerellePresente":true,"mesuresFaites":true,
		"boxRepond":false,"internetRepond":false,"dnsOk":false,"httpsOk":false,"erreur":false}`)
	if !trouvee || panne.ID != "wifi-box-muette" || panne.Reparation != nil {
		t.Fatalf("câble + box muette : %+v", panne)
	}
	if strings.Contains(panne.Titre, "Wi-Fi") {
		t.Errorf("titre câble sans Wi-Fi : %q", panne.Titre)
	}
}

func TestDiagWifiToutVaBienEtPingBloque(t *testing.T) {
	// Tout marche.
	if _, trouvee := panneWifiDiag(t, `{"serviceWlan":"Running","cartes":[
		{"genre":"wifi","etat":"Up","admin":"Up","codeErreur":0,"instanceId":"X","nom":"Wi-Fi"}],
		"radio":"On","adresseValable":true,"passerellePresente":true,"mesuresFaites":true,
		"boxRepond":true,"internetRepond":true,"dnsOk":true,"httpsOk":true,"erreur":false}`); trouvee {
		t.Error("connexion correcte : aucune panne attendue")
	}
	// Ping bloqué par le réseau mais DNS et HTTPS OK : pas une panne.
	if _, trouvee := panneWifiDiag(t, `{"serviceWlan":"Running","cartes":[
		{"genre":"wifi","etat":"Up","admin":"Up","codeErreur":0,"instanceId":"X","nom":"Wi-Fi"}],
		"radio":"On","adresseValable":true,"passerellePresente":true,"mesuresFaites":true,
		"boxRepond":false,"internetRepond":false,"dnsOk":true,"httpsOk":true,"erreur":false}`); trouvee {
		t.Error("ping bloqué avec DNS/HTTPS OK : aucune panne attendue")
	}
}

func TestDiagWifiObjetSeulEtAccents(t *testing.T) {
	// Cartes en objet seul au lieu d'une liste, nom avec accents.
	panne, trouvee := panneWifiDiag(t, `{"serviceWlan":"Running","cartes":
		{"genre":"wifi","etat":"Disconnected","admin":"Up","codeErreur":0,
		 "instanceId":"X","nom":"Wi-Fi café"},"radio":"On","erreur":false}`)
	if !trouvee || panne.ID != "wifi-non-connecte" {
		t.Fatalf("objet seul : %+v", panne)
	}
	// Lecture en échec déclarée par le script : pas pu vérifier.
	lecteur := lecteurFauxDiag{sorties: map[string]SortieDomaine{
		DomaineWifi: {Principal: `{"serviceWlan":"Inconnu","cartes":[],"erreur":true}`}}}
	resultat := Diagnostiquer(lecteur, []string{DomaineWifi}, maintenantDiag)
	if len(resultat.Pannes) != 0 || len(resultat.Inconnus) != 1 {
		t.Fatalf("erreur déclarée : %+v", resultat)
	}
}

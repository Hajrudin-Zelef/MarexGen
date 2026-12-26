package gardien

// Lot 16E, partie A : tests du diagnostic pilotes. Codes 22/45 pas
// des pannes, classes refusées sans réparation, carte réseau sans
// pilote présent : réinstallation refusée.

import (
	"fmt"
	"strings"
	"testing"
)

func pannesPiloteDiag(t *testing.T, sortie string) []Panne {
	t.Helper()
	lecteur := lecteurFauxDiag{sorties: map[string]SortieDomaine{
		DomainePilote: {Principal: sortie}}}
	resultat := Diagnostiquer(lecteur, []string{DomainePilote}, maintenantDiag)
	if len(resultat.Inconnus) != 0 {
		t.Fatalf("inconnus inattendus : %v", resultat.Inconnus)
	}
	return resultat.Pannes
}

func TestDiagPiloteCodes22Et45PasDesPannes(t *testing.T) {
	pannes := pannesPiloteDiag(t, `{"appareils":[
		{"nom":"Appareil désactivé","instanceId":"USB\\VID_0000&PID_0001","classe":"USB",
		 "classGuid":"{36fc9e60-c465-11cf-8056-444553540000}","code":22,
		 "piloteVersion":"1.0","piloteDate":"2025-01-01T00:00:00+01:00","pilotePresent":true},
		{"nom":"Appareil débranché","instanceId":"USB\\VID_0000&PID_0002","classe":"USB",
		 "classGuid":"{36fc9e60-c465-11cf-8056-444553540000}","code":45,
		 "piloteVersion":"1.0","piloteDate":"2025-01-01T00:00:00+01:00","pilotePresent":true},
		{"nom":"Appareil sain","instanceId":"USB\\VID_0000&PID_0003","classe":"USB",
		 "classGuid":"{36fc9e60-c465-11cf-8056-444553540000}","code":0,
		 "piloteVersion":"1.0","piloteDate":"2025-01-01T00:00:00+01:00","pilotePresent":true}],
		"erreur":false}`)
	if len(pannes) != 0 {
		t.Fatalf("22/45/0 ne sont pas des pannes : %+v", pannes)
	}
}

func TestDiagPiloteRedemarrerEtReinstaller(t *testing.T) {
	// Code 43, classe USB : redémarrer l'appareil, preuve avec
	// classe, version et date du pilote, identifiant haché.
	pannes := pannesPiloteDiag(t, `{"appareils":[
		{"nom":"Adaptateur Bluetooth café","instanceId":"USB\\VID_0000&PID_0009","classe":"Bluetooth",
		 "classGuid":"{e0cbf06c-cd8b-4647-bb8a-263b43f0f974}","code":43,
		 "piloteVersion":"10.0.1.2","piloteDate":"2025-06-15T00:00:00+02:00","pilotePresent":true}],
		"erreur":false}`)
	if len(pannes) != 1 || pannes[0].Reparation == nil ||
		pannes[0].Reparation.ID != "pilote-redemarrer" {
		t.Fatalf("code 43 : %+v", pannes)
	}
	if !strings.HasPrefix(pannes[0].ID, "pilote-") || len(pannes[0].ID) != len("pilote-")+8 {
		t.Errorf("id haché attendu : %q", pannes[0].ID)
	}
	if strings.Contains(pannes[0].Preuve, "VID_0000") {
		t.Errorf("instance brute dans la preuve : %q", pannes[0].Preuve)
	}
	for _, attendu := range []string{"code 43", "Bluetooth", "10.0.1.2", "15 juin 2025"} {
		if !strings.Contains(pannes[0].Preuve, attendu) {
			t.Errorf("preuve sans %q : %q", attendu, pannes[0].Preuve)
		}
	}
	if pannes[0].CibleInterne().InstanceID != "USB\\VID_0000&PID_0009" {
		t.Errorf("cible instance : %+v", pannes[0].CibleInterne())
	}

	// Code 28 avec pilote présent dans Windows : réinstaller.
	pannes = pannesPiloteDiag(t, `{"appareils":[
		{"nom":"Webcam exemple","instanceId":"USB\\VID_0000&PID_0010","classe":"Camera",
		 "classGuid":"{ca3e7ab9-b4c3-4ae6-8251-579ef933890f}","code":28,
		 "piloteVersion":"","piloteDate":"","pilotePresent":true}],
		"erreur":false}`)
	if len(pannes) != 1 || pannes[0].Reparation.ID != "pilote-reinstaller" ||
		pannes[0].Reparation.RetourArriere != "point-restauration" {
		t.Fatalf("code 28 pilote présent : %+v", pannes)
	}

	// Code 28 carte réseau sans pilote présent : réinstallation
	// refusée, aucune réparation, page réseau.
	pannes = pannesPiloteDiag(t, `{"appareils":[
		{"nom":"Carte réseau exemple","instanceId":"PCI\\VEN_0000&DEV_0011","classe":"Net",
		 "classGuid":"{4d36e972-e325-11ce-bfc1-08002be10318}","code":28,
		 "piloteVersion":"","piloteDate":"","pilotePresent":false}],
		"erreur":false}`)
	if len(pannes) != 1 || pannes[0].Reparation != nil || pannes[0].PageWindows != "reseau" {
		t.Fatalf("carte réseau sans pilote : %+v", pannes)
	}

	// Carte réseau en erreur mais pilote présent : redémarrage reste
	// possible même si le fichier de pilote est absent.
	pannes = pannesPiloteDiag(t, `{"appareils":[
		{"nom":"Carte réseau exemple","instanceId":"PCI\\VEN_0000&DEV_0011","classe":"Net",
		 "classGuid":"{4d36e972-e325-11ce-bfc1-08002be10318}","code":10,
		 "piloteVersion":"1.0","piloteDate":"2025-01-01T00:00:00+01:00","pilotePresent":false}],
		"erreur":false}`)
	if len(pannes) != 1 || pannes[0].Reparation.ID != "pilote-redemarrer" {
		t.Fatalf("carte réseau code 10 : %+v", pannes)
	}
}

func TestDiagPiloteClassesRefusees(t *testing.T) {
	classes := []struct {
		nom    string
		classe string
		guid   string
	}{
		{"disque", "DiskDrive", "{4d36e967-e325-11ce-bfc1-08002be10318}"},
		{"volume", "Volume", "{71a27cdd-812a-11d0-bec7-08002be10318}"},
		{"contrôleur de stockage", "SCSIAdapter", "{4d36e97b-e325-11ce-bfc1-08002be10318}"},
		{"contrôleur IDE", "HDC", "{4d36e96a-e325-11ce-bfc1-08002be10318}"},
		{"système", "System", "{4d36e97d-e325-11ce-bfc1-08002be10318}"},
		{"processeur", "Processor", "{50127dc3-0f36-415e-a6cc-4cb3be910b65}"},
		{"clavier", "Keyboard", "{4d36e96b-e325-11ce-bfc1-08002be10318}"},
		{"souris", "Mouse", "{4d36e96f-e325-11ce-bfc1-08002be10318}"},
		{"écran moniteur", "Monitor", "{4d36e96e-e325-11ce-bfc1-08002be10318}"},
		{"écran carte graphique", "Display", "{4d36e968-e325-11ce-bfc1-08002be10318}"},
		{"sécurité biométrie", "Biometric", "{53d29ef7-377c-4d14-864b-eb3a85769359}"},
		{"sécurité lecteur carte", "SmartCardReader", "{50dd5230-ba8a-11d1-bf5d-0000f805f530}"},
		{"sécurité par nom", "SecurityDevices", ""},
		{"classe inconnue", "", ""},
	}
	for _, c := range classes {
		sortie := fmt.Sprintf(`{"appareils":[
			{"nom":"Appareil exemple","instanceId":"X\\1","classe":%q,
			 "classGuid":%q,"code":10,"piloteVersion":"1.0",
			 "piloteDate":"2025-01-01T00:00:00+01:00","pilotePresent":true}],
			"erreur":false}`, c.classe, c.guid)
		pannes := pannesPiloteDiag(t, sortie)
		if len(pannes) != 1 {
			t.Errorf("%s : %d pannes", c.nom, len(pannes))
			continue
		}
		if pannes[0].Reparation != nil {
			t.Errorf("%s : réparation %q proposée à tort", c.nom, pannes[0].Reparation.ID)
		}
		if pannes[0].PageWindows == "" || pannes[0].Solution == "" {
			t.Errorf("%s : conseil et page Windows attendus : %+v", c.nom, pannes[0])
		}
	}
	// Refus par GUID même si le nom de classe dit autre chose.
	pannes := pannesPiloteDiag(t, `{"appareils":[
		{"nom":"Disque exemple","instanceId":"X\\2","classe":"USB",
		 "classGuid":"{4D36E967-E325-11CE-BFC1-08002BE10318}","code":10,
		 "piloteVersion":"1.0","piloteDate":"","pilotePresent":true}],
		"erreur":false}`)
	if len(pannes) != 1 || pannes[0].Reparation != nil {
		t.Fatalf("refus par GUID majuscules : %+v", pannes)
	}
}

func TestDiagPiloteTraductionsEtBorne(t *testing.T) {
	// Chaque code courant a une phrase française.
	for _, code := range []int{1, 3, 10, 12, 14, 16, 18, 19, 21, 24, 28, 29, 31, 32,
		33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 46, 47, 48, 49, 50, 51, 52, 53, 54} {
		phrase := phraseCodeAppareilDiag(code)
		if phrase == "" || strings.HasPrefix(phrase, "Code Windows") {
			t.Errorf("code %d non traduit : %q", code, phrase)
		}
	}
	// Boucle bornée : 80 appareils en erreur, 50 pannes au plus.
	var appareils []string
	for i := 0; i < 80; i++ {
		appareils = append(appareils, fmt.Sprintf(
			`{"nom":"Appareil %d","instanceId":"USB\\%d","classe":"USB","classGuid":"{36fc9e60-c465-11cf-8056-444553540000}","code":10,"piloteVersion":"1.0","piloteDate":"","pilotePresent":true}`, i, i))
	}
	pannes := pannesPiloteDiag(t, `{"appareils":[`+strings.Join(appareils, ",")+`],"erreur":false}`)
	if len(pannes) != maxAppareilsDiag {
		t.Errorf("borne appareils : %d pannes, attendu %d", len(pannes), maxAppareilsDiag)
	}
	// Code 24 : info, sans alerte.
	pannes = pannesPiloteDiag(t, `{"appareils":[
		{"nom":"Appareil absent","instanceId":"USB\\9","classe":"USB",
		 "classGuid":"{36fc9e60-c465-11cf-8056-444553540000}","code":24,
		 "piloteVersion":"","piloteDate":"","pilotePresent":false}],
		"erreur":false}`)
	if len(pannes) != 1 || pannes[0].Gravite != "info" {
		t.Fatalf("code 24 info : %+v", pannes)
	}
}

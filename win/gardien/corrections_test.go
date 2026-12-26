package gardien

// Lot 16E, relecture : défauts que les premiers tests ne voyaient pas.

import (
	"context"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"fmt"
	"os"
	"regexp"
	"strings"
	"testing"
	"time"
)

// ShellExecuteEx limite la ligne à environ 2 048 caractères : chaque
// réparation administrateur doit tenir dessous, cible longue comprise.
func TestLigneAdministrateurSousLaLimite(t *testing.T) {
	c := cibleTest()
	c.Nom = strings.Repeat("é", 200)
	c.InstanceID = `USB\` + strings.Repeat("X", 190)
	for id, g := range genresReparations {
		if g.genre != "admin" && g.genre != "selon" {
			continue
		}
		for _, annuler := range []bool{false, true} {
			cmds, err := construireCommandes(id, c, annuler)
			if err != nil {
				continue
			}
			arguments, nettoyer, err := preparerAdmin(cmds[0].Script)
			if err != nil {
				t.Fatalf("%s : %v", id, err)
			}
			if len(arguments) > ligneAdminMax {
				t.Errorf("%s : %d caractères", id, len(arguments))
			}
			amorce, err := DecoderCommandePS(arguments[strings.LastIndex(arguments, " ")+1:])
			if err != nil {
				t.Fatal(err)
			}
			somme := sha256.Sum256([]byte(cmds[0].Script))
			if !strings.Contains(amorce, hex.EncodeToString(somme[:])) || !strings.Contains(amorce, "exit 15") {
				t.Errorf("%s : empreinte absente de l'amorce", id)
			}
			// L'empreinte est contrôlée avant toute exécution.
			if strings.Index(amorce, "exit 15") > strings.Index(amorce, "[scriptblock]") {
				t.Errorf("%s : exécution avant le contrôle", id)
			}
			code := regexp.MustCompile(`FromBase64String\('([^']+)'\)`).FindStringSubmatch(amorce)[1]
			chemin, _ := base64.StdEncoding.DecodeString(code)
			if lu, err := os.ReadFile(string(chemin)); err != nil || string(lu) != cmds[0].Script {
				t.Errorf("%s : script illisible par l'amorce", id)
			}
			nettoyer()
			if _, err := os.Stat(string(chemin)); !os.IsNotExist(err) {
				t.Errorf("%s : fichier non effacé", id)
			}
		}
	}
}

func TestAnnulerRemetLeBonEtat(t *testing.T) {
	c := cibleTest()
	c.EtatAvant = "hors-ligne"
	cmds, _ := construireCommandes(RepImprimanteReprendre, c, true)
	if !strings.Contains(cmds[0].Script, "WorkOffline = $true") {
		t.Error("retour hors ligne absent")
	}
	for _, id := range []string{RepWifiActiverCarte, RepImprimanteReprendre, RepImprimanteDefaut} {
		cmds, _ := construireCommandes(id, cibleTest(), true)
		if !strings.Contains(cmds[0].Script, "exit 20") {
			t.Errorf("%s : retour en arrière non relu", id)
		}
	}
	// Annulation non prouvée : jamais « Annulé et vérifié ».
	m, f := nouveauFauxMoteur(t)
	m.sauverAnciensEtats(map[string]ancienEtat{"p": {PanneID: "p", ReparationID: RepWifiService, Cible: cibleTest()}})
	f.resultat = ResultatExec{Code: codeEchec}
	if r := m.Annuler("p"); r.Resultat != ResultatPasVerif {
		t.Errorf("annulation en échec : %q", r.Resultat)
	}
	if _, ok := m.lireAnciensEtats()["p"]; !ok {
		t.Error("ancien état perdu après un échec")
	}
}

func TestRadioAnnuleeResteCoupee(t *testing.T) {
	var appels []string
	exec := executeurDefaut(func(args ...string) (map[string]any, error) {
		appels = append(appels, strings.Join(args, " "))
		return map[string]any{"verifie": true, "plan": map[string]any{"id": "abc123"}}, nil
	})
	r, err := exec(context.Background(), Commande{Genre: "pcpy", Args: []string{"wifi", "off"}})
	if err != nil || r.Code != codeOK || len(appels) != 2 || appels[1] != "annuler abc123" {
		t.Fatalf("appels %v, %+v, %v", appels, r, err)
	}
	// Sans preuve de pc.py, ce n'est pas un succès.
	exec = executeurDefaut(func(...string) (map[string]any, error) { return map[string]any{}, nil })
	if r, _ := exec(context.Background(), Commande{Genre: "pcpy", Args: []string{"son", "muet", "off"}}); r.Code == codeOK {
		t.Error("succès sans vérification")
	}
}

func TestPnputilRedemarrageDemande(t *testing.T) {
	cmds, _ := construireCommandes(RepPiloteReinstaller, cibleTest(), false)
	s := cmds[0].Script
	if strings.Count(s, "@(0, 3010) -notcontains $LASTEXITCODE") != 2 {
		t.Error("3010 doit laisser la recherche des appareils se faire")
	}
	c := cibleTest()
	c.Classe = "usb"
	if _, err := construireCommandes(RepPiloteReinstaller, c, false); err == nil {
		t.Error("réinstallation USB acceptée")
	}
}

func imprimanteJSON(nom, extra, travaux string) string {
	return `{"service":{"etat":"Running"},"imprimantes":[{"nom":"` + nom + `","port":"IP_1","pilote":"Exemple",` +
		extra + `}],"travaux":[` + travaux + `],"erreur":false}`
}

const travailVieux = `{"imprimante":"Copieur 192.168.1.50","id":4,"soumis":"2026-12-26T10:00:00","statutMasque":0}`

func TestImprimanteNomExactEtAdresseMasquee(t *testing.T) {
	pannes := pannesImprimanteDiag(t, imprimanteJSON("Copieur 192.168.1.50", `"detectedErrorState":2`, travailVieux))
	if len(pannes) != 1 || pannes[0].cible.Imprimante != "Copieur 192.168.1.50" {
		t.Fatalf("cible : %+v", pannes)
	}
	if strings.Contains(pannes[0].Titre+pannes[0].Preuve, "192.168") {
		t.Error("adresse IP affichée")
	}
	if v := textePropre("HP: étage 1/2"); v != "HP: étage 1/2" {
		t.Errorf("nom ordinaire abîmé : %q", v)
	}
	if v := textePropre(`\\SERVEUR\HP bureau`); v != "HP bureau" {
		t.Errorf("nom de serveur affiché : %q", v)
	}
}

func TestImprimantePasPreteNeProposePasDeSupprimer(t *testing.T) {
	for nom, extra := range map[string]string{
		"éteinte":     `"workOffline":true`,
		"en pause":    `"etatImprimante":1`,
		"sans papier": `"detectedErrorState":4`,
		"port muet":   `"reseau":true,"portTeste":true,"portRepond":false`,
	} {
		for _, p := range pannesImprimanteDiag(t, imprimanteJSON("Copieur 192.168.1.50", extra, travailVieux)) {
			if p.Reparation != nil && strings.Contains(p.Reparation.ID, "travail") {
				t.Errorf("%s : suppression du document proposée", nom)
			}
			if p.Gravite == "info" {
				t.Errorf("%s : un document attend, ce n'est pas une simple information", nom)
			}
		}
	}
	pannes := pannesImprimanteDiag(t, imprimanteJSON("Copieur", `"workOffline":true`, ""))
	if len(pannes) != 1 || pannes[0].Gravite != "info" {
		t.Errorf("imprimante éteinte sans document : %+v", pannes)
	}
	// Document gardé après impression : pas un travail bloqué.
	garde := strings.Replace(travailVieux, `"statutMasque":0`, `"statutMasque":128`, 1)
	if p := pannesImprimanteDiag(t, imprimanteJSON("Copieur 192.168.1.50", `"detectedErrorState":2`, garde)); len(p) != 0 {
		t.Errorf("document déjà imprimé : %+v", p)
	}
}

func TestPiloteReinstallerAtteignable(t *testing.T) {
	for _, code := range []int{18, 31, 39} {
		p := pannesPiloteDiag(t, fmt.Sprintf(`{"appareils":[{"nom":"Webcam","instanceId":"A\\1","classe":"Camera",
			"code":%d,"piloteVersion":"10.0.1.2","pilotePresent":true}],"erreur":false}`, code))
		if len(p) != 1 || p[0].Reparation == nil || p[0].Reparation.ID != RepPiloteReinstaller {
			t.Errorf("code %d : %+v", code, p)
		}
	}
}

func TestPlantageFormesReellesDeWindows(t *testing.T) {
	// Code et paramètres dans le même champ + trace 41 du même plantage.
	evenements := []string{
		evenementXMLDiag("Microsoft-Windows-WER-SystemErrorReporting", 1001, 2, "2026-12-24T10:01:00.0Z",
			`<EventData><Data Name="param1">0x0000009f (0x0000000000000003, 0xffffaa0000000000, 0x0, 0x0)</Data></EventData>`),
		evenementXMLDiag("Microsoft-Windows-Kernel-Power", 41, 1, "2026-12-24T10:00:30.0Z",
			`<EventData><Data Name="BugcheckCode">159</Data></EventData>`),
	}
	p := pannesPlantageDiag(t, sortiePlantagesDiag(t, evenements, nil))
	if len(p) != 1 || p[0].ID != "plantage-ecran-bleu-9f" || !strings.Contains(p[0].Preuve, "1 écran bleu") {
		t.Fatalf("un seul plantage attendu : %+v", p)
	}
	// Sans la trace 41, le code doit rester lisible.
	if p := pannesPlantageDiag(t, sortiePlantagesDiag(t, evenements[:1], nil)); len(p) != 1 {
		t.Fatalf("code avec paramètres : %+v", p)
	}
	// Rapport Windows sans noms de champs : position 2 et 5.
	sansNom := evenementXMLDiag("Windows Error Reporting", 1001, 4, "2026-12-24T12:00:00.0Z",
		`<EventData><Data>0</Data><Data>0</Data><Data>LiveKernelEvent</Data><Data>Non disponible</Data><Data>0</Data><Data>141</Data></EventData>`)
	if p := pannesPlantageDiag(t, sortiePlantagesDiag(t, []string{sansNom}, nil)); len(p) != 1 || p[0].ID != "plantage-ecran-noir-141" {
		t.Fatalf("champs sans nom : %+v", p)
	}
	// WHEA niveau 4 = information de démarrage, pas une erreur.
	info := evenementXMLDiag("Microsoft-Windows-WHEA-Logger", 5, 4, "2026-12-24T12:00:00.0Z", "<EventData/>")
	if p := pannesPlantageDiag(t, sortiePlantagesDiag(t, []string{info}, nil)); len(p) != 0 {
		t.Fatalf("WHEA information : %+v", p)
	}
}

func TestJamaisAucunePanneApresRecherchePartielle(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	m.diagnostiquer([]string{DomaineMaj}, false)
	if !m.Etat().DiagnosticLe.IsZero() {
		t.Fatal("la pause seule ne vaut pas un diagnostic")
	}
	f.inconnus = []string{"Son : pas pu vérifier"}
	m.diagnostiquer([]string{DomaineSon}, false)
	f.inconnus = nil
	m.diagnostiquer([]string{DomaineWifi}, false)
	if e := m.Etat(); len(e.Inconnus) != 1 {
		t.Fatalf("« pas pu vérifier » perdu : %v", e.Inconnus)
	}
	m.diagnostiquer(domainesComplets, false)
	if e := m.Etat(); e.DiagnosticLe.IsZero() || len(e.Inconnus) != 0 {
		t.Fatalf("diagnostic complet : %+v", e)
	}
}

func TestFaitAncienPuisNouveauUneSeuleBulle(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	f.horloge = f.horloge.Add(10 * time.Minute)
	bleu := panneTest("plantage-ecran-bleu-9f", DomainePlantage, "")
	bleu.signature, bleu.fait16B = "jour-1", "sante-ecran-bleu"
	f.pannes = []Panne{bleu}
	diag := func() { m.diagnostiquer([]string{DomainePlantage}, true) }
	diag() // premier relevé : fait ancien, silence
	if len(f.alertes) != 0 {
		t.Fatalf("fait ancien : %v", f.alertes)
	}
	f.pannes[0].signature = "jour-2"
	diag()
	diag()
	f.horloge = f.horloge.Add(48 * time.Hour)
	diag()
	if len(f.alertes) != 1 || !strings.Contains(f.alertes[0], "sante-ecran-bleu") {
		t.Fatalf("une seule bulle attendue : %v", f.alertes)
	}
}

func TestAlerteAbandonneeSiPanneFinie(t *testing.T) {
	m, f := nouveauFauxMoteur(t) // silence de démarrage
	f.pannes = []Panne{panneTest("wifi-service-arrete", DomaineWifi, RepWifiService)}
	m.diagnostiquer([]string{DomaineWifi}, true)
	f.pannes = nil
	m.diagnostiquer([]string{DomaineWifi}, false)
	f.horloge = f.horloge.Add(10 * time.Minute)
	m.essayerAlertes()
	if len(f.alertes) != 0 {
		t.Fatalf("panne déjà finie : %v", f.alertes)
	}
}

func TestDiagnosticsArrierePlanEtCoupureBreve(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	f.horloge = f.horloge.Add(10 * time.Minute)
	f.pannes = []Panne{panneTest("wifi-internet-coupe", DomaineWifi, "")}
	m.controleLeger(false) // vu une fois : silence
	if len(f.alertes) != 0 {
		t.Fatalf("coupure vue une seule fois : %v", f.alertes)
	}
	f.pannes = nil
	for i := 0; i < 8; i++ {
		f.horloge = f.horloge.Add(2 * time.Minute)
		m.controleLeger(false)
	}
	if len(f.alertes) != 0 {
		t.Fatalf("coupure brève : %v", f.alertes)
	}
	if m.Etat().DiagnosticLe.IsZero() {
		t.Fatal("tous les domaines doivent être cherchés tout seuls")
	}
	if f.nbExecutions() != 0 {
		t.Fatal("réparation lancée par la surveillance")
	}
	// Coupure qui dure : alerte au deuxième passage.
	f.pannes = []Panne{panneTest("wifi-internet-coupe", DomaineWifi, "")}
	f.horloge = f.horloge.Add(2 * time.Hour)
	m.controleLeger(false)
	f.horloge = f.horloge.Add(2 * time.Minute)
	m.controleLeger(false)
	if len(f.alertes) != 1 {
		t.Fatalf("coupure qui dure : %v", f.alertes)
	}
}

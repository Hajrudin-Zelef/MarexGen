package gardien

// Lot 16E, partie B : commande exacte de chaque réparation, script
// décodé depuis -EncodedCommand, cible piégée, interdits, pilote.

import (
	"encoding/base64"
	"encoding/json"
	"strings"
	"testing"
)

func cibleTest() cibleReparation {
	return cibleReparation{
		InstanceID: `PCI\VEN_0000&DEV_0000\1`, Nom: "Imprimante de test",
		TravailID: 7, Classe: "Net", PilotePresent: true,
		AncienneDefaut: "Autre imprimante", VolumeAvant: 55,
		MuetAvant: true, VolumeConnu: true, BuildWindows: 22631,
	}
}

func TestCommandeExacteChaqueReparation(t *testing.T) {
	attendues := map[string]struct {
		genre    string
		contient []string
	}{
		RepWifiService:            {"admin", []string{"Start-Service -Name 'WlanSvc'"}},
		RepWifiActiverCarte:       {"admin", []string{"Enable-PnpDevice -InstanceId"}},
		RepWifiRedemarrerCarte:    {"admin", []string{"$_.Name -eq [string]$c.nom", "| Restart-NetAdapter -Confirm"}},
		RepImprimanteSpooler:      {"admin", []string{"Restart-Service -Name 'Spooler' -Force", "Start-Service -Name 'Spooler'"}},
		RepImprimanteSupprTravail: {"selon", []string{"Remove-PrintJob -PrinterName", "-ID ([int]$c.travailId)"}},
		RepImprimanteViderFile:    {"admin", []string{"Stop-Service -Name 'Spooler' -Force", `'spool\PRINTERS'`, "Start-Service -Name 'Spooler'"}},
		RepImprimanteReprendre:    {"selon", []string{"'Resume'", "WorkOffline = $false"}},
		RepImprimanteDefaut:       {"direct", []string{"'SetDefaultPrinter'"}},
		RepSonServices:            {"admin", []string{"Restart-Service -Name 'Audiosrv' -Force", "AudioEndpointBuilder"}},
		RepPiloteRedemarrer:       {"admin", []string{"pnputil.exe", "/restart-device", "Checkpoint-Computer", "Get-ComputerRestorePoint"}},
		RepPiloteReinstaller:      {"admin", []string{"/remove-device", "/scan-devices", "Checkpoint-Computer"}},
	}
	for id, attendu := range attendues {
		cmds, err := construireCommandes(id, cibleTest(), false)
		if err != nil {
			t.Fatalf("%s : %v", id, err)
		}
		if len(cmds) != 1 || cmds[0].Genre != attendu.genre {
			t.Fatalf("%s : commandes %+v, genre attendu %s", id, cmds, attendu.genre)
		}
		// Script décodé depuis -EncodedCommand = script construit.
		args := cmds[0].ArgumentsEncoded()
		if len(args) != 6 || args[4] != "-EncodedCommand" {
			t.Fatalf("%s : arguments %v", id, args)
		}
		decode, err := DecoderCommandePS(args[5])
		if err != nil || decode != cmds[0].Script {
			t.Fatalf("%s : script décodé différent (%v)", id, err)
		}
		for _, morceau := range attendu.contient {
			if !strings.Contains(cmds[0].Script, morceau) {
				t.Errorf("%s : script sans %q", id, morceau)
			}
		}
		// Interdits du brief, dans tous les scripts.
		for _, interdit := range []string{
			"/force", "/delete-driver", "/subtree", "/reboot",
			"HKCU", "Set-ItemProperty", "netsh", "Set-DnsClientServerAddress",
			"SystemRestorePointCreationFrequency", "Enable-ComputerRestore",
			"Restore-Computer", "Restart-Computer", "http://", "https://",
			"Set-ExecutionPolicy", "Out-File", "Set-Content",
		} {
			if strings.Contains(cmds[0].Script, interdit) {
				t.Errorf("%s : script contient l'interdit %q", id, interdit)
			}
		}
		if id != RepPiloteRedemarrer && id != RepPiloteReinstaller &&
			strings.Contains(cmds[0].Script, "pnputil") {
			t.Errorf("%s : pnputil hors réparation pilote", id)
		}
	}
}

func TestCommandesFixesEtPcPyExactes(t *testing.T) {
	cmds, err := construireCommandes(RepWifiViderDNS, cibleTest(), false)
	if err != nil || len(cmds) != 1 || cmds[0].Genre != "fixe" ||
		cmds[0].Programme != "ipconfig.exe" ||
		len(cmds[0].Args) != 1 || cmds[0].Args[0] != "/flushdns" {
		t.Fatalf("vider DNS : %+v %v", cmds, err)
	}
	cmds, err = construireCommandes(RepWifiRadio, cibleTest(), false)
	if err != nil || len(cmds) != 1 || strings.Join(cmds[0].Args, " ") != "wifi on" {
		t.Fatalf("radio : %+v %v", cmds, err)
	}
	cmds, err = construireCommandes(RepSonMuetVolume, cibleTest(), false)
	if err != nil || len(cmds) != 2 ||
		strings.Join(cmds[0].Args, " ") != "son muet off" ||
		strings.Join(cmds[1].Args, " ") != "son volume 30" {
		t.Fatalf("son : %+v %v", cmds, err)
	}
	// Annulations exactes.
	cmds, _ = construireCommandes(RepWifiRadio, cibleTest(), true)
	if strings.Join(cmds[0].Args, " ") != "wifi off" {
		t.Fatalf("annuler radio : %+v", cmds)
	}
	cmds, _ = construireCommandes(RepSonMuetVolume, cibleTest(), true)
	if len(cmds) != 2 || strings.Join(cmds[0].Args, " ") != "son volume 55" ||
		strings.Join(cmds[1].Args, " ") != "son muet on" {
		t.Fatalf("annuler son : %+v", cmds)
	}
	cmds, _ = construireCommandes(RepImprimanteDefaut, cibleTest(), true)
	brut, _ := base64.StdEncoding.DecodeString(
		strings.Split(strings.Split(cmds[0].Script, "FromBase64String('")[1], "')")[0])
	var c cibleReparation
	if json.Unmarshal(brut, &c) != nil || c.Nom != "Autre imprimante" {
		t.Fatalf("annuler défaut : cible %+v", c)
	}
}

func TestCiblePiegeeResteUneDonnee(t *testing.T) {
	piege := `"; $(Remove-Item -Recurse C:\) ; 'accentué'` + "\n" + `ligne2`
	c := cibleTest()
	c.Nom = piege
	c.InstanceID = piege
	for _, id := range []string{RepImprimanteReprendre, RepPiloteRedemarrer, RepWifiRedemarrerCarte} {
		cmds, err := construireCommandes(id, c, false)
		if err != nil {
			t.Fatalf("%s : %v", id, err)
		}
		script := cmds[0].Script
		if strings.Contains(script, piege) || strings.Contains(script, "$(Remove-Item") ||
			strings.Contains(script, "accentué") {
			t.Fatalf("%s : cible brute dans le script", id)
		}
		// La cible est bien là, en base64, et se relit à l'identique.
		code := strings.Split(strings.Split(script, "FromBase64String('")[1], "')")[0]
		brut, err := base64.StdEncoding.DecodeString(code)
		if err != nil {
			t.Fatalf("%s : base64 illisible : %v", id, err)
		}
		var relue cibleReparation
		if json.Unmarshal(brut, &relue) != nil || relue.Nom != piege || relue.InstanceID != piege {
			t.Fatalf("%s : cible relue %+v", id, relue)
		}
	}
}

func TestPilotePointRestaurationAvantPnputil(t *testing.T) {
	for _, id := range []string{RepPiloteRedemarrer, RepPiloteReinstaller} {
		cmds, err := construireCommandes(id, cibleTest(), false)
		if err != nil {
			t.Fatal(err)
		}
		script := cmds[0].Script
		// Le point est prouvé (créé puis relu) avant tout pnputil ;
		// sans preuve, sortie 13 avant pnputil.
		iPreuve := strings.Index(script, "PointRecentProuve")
		iCheckpoint := strings.Index(script, "Checkpoint-Computer")
		iExit13 := strings.Index(script, "exit 13")
		iPnputil := strings.Index(script, "& $pnputil")
		if !(0 <= iPreuve && iPreuve < iCheckpoint && iCheckpoint < iExit13 && iExit13 < iPnputil) {
			t.Fatalf("%s : ordre point/pnputil faux (%d %d %d %d)",
				id, iPreuve, iCheckpoint, iExit13, iPnputil)
		}
		if !strings.Contains(script, "AddHours(-24)") {
			t.Fatalf("%s : point de moins de 24 h non accepté", id)
		}
	}
}

func TestPiloteClassesRefuseesEtRegles(t *testing.T) {
	for _, classe := range classesRefuseesPilote {
		c := cibleTest()
		c.Classe = classe
		for _, id := range []string{RepPiloteRedemarrer, RepPiloteReinstaller} {
			if _, err := construireCommandes(id, c, false); err == nil {
				t.Errorf("classe %s acceptée pour %s", classe, id)
			}
		}
		// La casse ne doit pas contourner.
		c.Classe = strings.ToLower(classe)
		if !classeRefuseePilote(c.Classe) {
			t.Errorf("classe %s en minuscules non refusée", classe)
		}
	}
	c := cibleTest()
	c.BuildWindows = 18363 // avant 2004
	if _, err := construireCommandes(RepPiloteRedemarrer, c, false); err == nil {
		t.Error("Windows avant 2004 accepté")
	}
	c = cibleTest()
	c.PilotePresent = false // carte réseau sans fichier de pilote
	if _, err := construireCommandes(RepPiloteReinstaller, c, false); err == nil {
		t.Error("réinstallation carte réseau sans pilote acceptée")
	}
	if _, err := construireCommandes(RepPiloteRedemarrer, c, false); err != nil {
		t.Errorf("redémarrage carte réseau refusé à tort : %v", err)
	}
}

func TestReparationInconnueEtNonAnnulable(t *testing.T) {
	if _, err := construireCommandes("inconnue", cibleTest(), false); err == nil {
		t.Error("réparation inconnue acceptée")
	}
	for _, id := range []string{RepWifiViderDNS, RepImprimanteViderFile,
		RepImprimanteSupprTravail, RepPiloteReinstaller} {
		if _, err := construireCommandes(id, cibleTest(), true); err == nil {
			t.Errorf("%s annulable à tort", id)
		}
	}
	// Cohérence avec le catalogue de la partie A.
	for _, info := range Catalogue() {
		g, ok := genresReparations[info.ID]
		if !ok {
			t.Errorf("catalogue %s sans genre côté B", info.ID)
			continue
		}
		if (info.RetourArriere == "oui") != g.annulable {
			t.Errorf("%s : retour arrière catalogue %q, genre annulable %v",
				info.ID, info.RetourArriere, g.annulable)
		}
		if info.Admin && g.genre != "admin" {
			t.Errorf("%s : admin catalogue, genre %s", info.ID, g.genre)
		}
		if info.AdminSelonWindows && g.genre != "selon" {
			t.Errorf("%s : selon Windows catalogue, genre %s", info.ID, g.genre)
		}
	}
}

package gardien

// Lot 16E, partie A : tests du diagnostic plantages. XML complet
// d'événements réalistes, en français et en anglais : les champs
// nommés sont les mêmes, seul le texte affiché change — et il n'est
// jamais lu.

import (
	"encoding/json"
	"fmt"
	"strings"
	"testing"
	"time"
)

// evenementXMLDiag : événement XML complet, forme rendue par
// Get-WinEvent ToXml() après nettoyage du script.
func evenementXMLDiag(source string, id int, niveau int, date string, champs string) string {
	return fmt.Sprintf(`<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">`+
		`<System><Provider Name="%s" Guid="{00000000-0000-0000-0000-000000000000}"/>`+
		`<EventID>%d</EventID><Version>0</Version><Level>%d</Level><Task>0</Task>`+
		`<Opcode>0</Opcode><Keywords>0x8000000000000000</Keywords>`+
		`<TimeCreated SystemTime="%s"/><EventRecordID>12345</EventRecordID>`+
		`<Correlation/><Execution ProcessID="4" ThreadID="8"/>`+
		`<Channel>System</Channel></System>%s</Event>`,
		source, id, niveau, date, champs)
}

func sortiePlantagesDiag(t *testing.T, evenements []string, minidumps *InfosMinidumps) SortieDomaine {
	t.Helper()
	brut, err := json.Marshal(map[string]any{
		"evenements": evenements, "erreur": false, "partiel": false,
	})
	if err != nil {
		t.Fatal(err)
	}
	return SortieDomaine{Principal: string(brut), Minidumps: minidumps}
}

func pannesPlantageDiag(t *testing.T, sortie SortieDomaine) []Panne {
	t.Helper()
	lecteur := lecteurFauxDiag{sorties: map[string]SortieDomaine{
		DomainePlantage: sortie}}
	resultat := Diagnostiquer(lecteur, []string{DomainePlantage}, maintenantDiag)
	if len(resultat.Inconnus) != 0 {
		t.Fatalf("inconnus inattendus : %v", resultat.Inconnus)
	}
	return resultat.Pannes
}

const werEcranBleuDiag = `<EventData>` +
	`<Data Name="param1">0x0000009f</Data>` +
	`<Data Name="param2">0xffffaa0000000000</Data>` +
	`<Data Name="param3">0xffffaa0000000000</Data>` +
	`<Data Name="param4">0x0000000000000000</Data>` +
	`<Data Name="param5">0x0000000000000000</Data>` +
	`<Data Name="ShutdownTime">2026-12-24T10:00:00.0000000Z</Data>` +
	`</EventData>`

func TestDiagPlantageEcranBleu(t *testing.T) {
	// WER 1001 + Kernel-Power 41 même code : une panne, traduite,
	// rouge car récente, aucune réparation.
	evenements := []string{
		evenementXMLDiag("Microsoft-Windows-WER-SystemErrorReporting", 1001, 2,
			"2026-12-24T10:01:00.0000000Z", werEcranBleuDiag),
		evenementXMLDiag("Microsoft-Windows-Kernel-Power", 41, 1,
			"2026-12-24T10:00:30.0000000Z",
			`<UserData><EventXML xmlns="http://schemas.microsoft.com/win/2004/08/events/event">`+
				`<BugcheckCode>159</BugcheckCode><BugcheckParameter1>0x0</BugcheckParameter1>`+
				`<SleepInProgress>0</SleepInProgress></EventXML></UserData>`),
	}
	pannes := pannesPlantageDiag(t, sortiePlantagesDiag(t, evenements, nil))
	if len(pannes) != 1 || pannes[0].ID != "plantage-ecran-bleu-9f" {
		t.Fatalf("écran bleu 9f : %+v", pannes)
	}
	p := pannes[0]
	if p.Reparation != nil || p.Gravite != "rouge" || p.Certitude != "probable" {
		t.Errorf("écran bleu sans réparation, rouge : %+v", p)
	}
	for _, attendu := range []string{"DRIVER_POWER_STATE_FAILURE", "24 décembre 2026", "Causes possibles"} {
		if !strings.Contains(p.Preuve+p.Cause, attendu) {
			t.Errorf("preuve/cause sans %q : %q / %q", attendu, p.Preuve, p.Cause)
		}
	}
	// Ancien écran bleu (20 jours) : orange.
	evenements[0] = evenementXMLDiag("Microsoft-Windows-WER-SystemErrorReporting", 1001, 2,
		"2026-12-06T10:01:00.0000000Z", werEcranBleuDiag)
	pannes = pannesPlantageDiag(t, sortiePlantagesDiag(t, evenements[:1], nil))
	if len(pannes) != 1 || pannes[0].Gravite != "orange" {
		t.Fatalf("écran bleu ancien orange : %+v", pannes)
	}
	// Hors fenêtre 30 jours : rien.
	evenements[0] = evenementXMLDiag("Microsoft-Windows-WER-SystemErrorReporting", 1001, 2,
		"2026-11-01T10:01:00.0000000Z", werEcranBleuDiag)
	pannes = pannesPlantageDiag(t, sortiePlantagesDiag(t, evenements[:1], nil))
	if len(pannes) != 0 {
		t.Fatalf("écran bleu hors fenêtre : %+v", pannes)
	}
}

func TestDiagPlantageArretBrutalDisplayWheaLiveKernel(t *testing.T) {
	evenements := []string{
		// Arrêt brutal sans code.
		evenementXMLDiag("Microsoft-Windows-Kernel-Power", 41, 1,
			"2026-12-25T09:00:00.0000000Z",
			`<UserData><EventXML xmlns="http://schemas.microsoft.com/win/2004/08/events/event">`+
				`<BugcheckCode>0</BugcheckCode></EventXML></UserData>`),
		evenementXMLDiag("EventLog", 6008, 2, "2026-12-25T09:05:00.0000000Z",
			`<EventData><Data>09:00:00</Data><Data>25/12/2026</Data></EventData>`),
		// Display 4101 deux fois.
		evenementXMLDiag("Display", 4101, 3, "2026-12-25T11:00:00.0000000Z",
			`<EventData><Data>amdkmdag</Data></EventData>`),
		evenementXMLDiag("Display", 4101, 3, "2026-12-20T11:00:00.0000000Z",
			`<EventData><Data>amdkmdag</Data></EventData>`),
		// WHEA corrigée (avertissement) : info.
		evenementXMLDiag("Microsoft-Windows-WHEA-Logger", 19, 3,
			"2026-12-22T08:00:00.0000000Z", `<EventData><Data Name="Length">0</Data></EventData>`),
		// LiveKernelEvent 141, et un WER 1001 autre type à ignorer.
		evenementXMLDiag("Windows Error Reporting", 1001, 4,
			"2026-12-25T12:00:00.0000000Z",
			`<EventData><Data Name="Bucket">0</Data><Data Name="EventName">LiveKernelEvent</Data>`+
				`<Data Name="P1">141</Data><Data Name="P2">ffffaa0000000000</Data></EventData>`),
		evenementXMLDiag("Windows Error Reporting", 1001, 4,
			"2026-12-25T12:30:00.0000000Z",
			`<EventData><Data Name="EventName">APPCRASH</Data><Data Name="P1">exemple.exe</Data></EventData>`),
	}
	pannes := pannesPlantageDiag(t, sortiePlantagesDiag(t, evenements, nil))
	ids := idsPannesDiag(pannes)
	for _, attendu := range []string{
		"plantage-arret-brutal", "plantage-pilote-graphique",
		"plantage-materiel-whea", "plantage-ecran-noir-141",
	} {
		trouve := false
		for _, id := range ids {
			if id == attendu {
				trouve = true
			}
		}
		if !trouve {
			t.Errorf("panne %s absente : %v", attendu, ids)
		}
	}
	for _, p := range pannes {
		if p.Reparation != nil {
			t.Errorf("plantage %s avec réparation à tort", p.ID)
		}
		if p.ID == "plantage-materiel-whea" && p.Gravite != "info" {
			t.Errorf("WHEA corrigée info attendue : %+v", p)
		}
		if p.ID == "plantage-ecran-noir-141" &&
			!strings.Contains(p.Preuve, "VIDEO_ENGINE_TIMEOUT_DETECTED") {
			t.Errorf("preuve 141 : %q", p.Preuve)
		}
	}
}

func TestDiagPlantageMinidumps(t *testing.T) {
	// Dossier protégé : dit dans la preuve de l'écran bleu.
	evenements := []string{evenementXMLDiag(
		"Microsoft-Windows-WER-SystemErrorReporting", 1001, 2,
		"2026-12-24T10:01:00.0000000Z", werEcranBleuDiag)}
	pannes := pannesPlantageDiag(t, sortiePlantagesDiag(t, evenements,
		&InfosMinidumps{Lisible: false}))
	if len(pannes) != 1 || !strings.Contains(pannes[0].Preuve, "protégés par Windows") {
		t.Fatalf("minidumps protégés : %+v", pannes)
	}
	// Fichiers lisibles : nombre et date dans la preuve.
	pannes = pannesPlantageDiag(t, sortiePlantagesDiag(t, evenements,
		&InfosMinidumps{Lisible: true, Nombre: 3,
			PlusRecent: time.Date(2026, 12, 24, 10, 0, 0, 0, time.Local)}))
	if len(pannes) != 1 || !strings.Contains(pannes[0].Preuve, "3 fichiers de plantage") {
		t.Fatalf("minidumps lisibles : %+v", pannes)
	}
	// Aucun événement mais en-tête lisible récent : écran bleu dit
	// depuis le fichier.
	pannes = pannesPlantageDiag(t, sortiePlantagesDiag(t, nil,
		&InfosMinidumps{Lisible: true, Nombre: 1, EnteteLue: true,
			CodeEcranBleu: 0x50,
			PlusRecent:    time.Date(2026, 12, 25, 9, 0, 0, 0, time.Local)}))
	if len(pannes) != 1 || pannes[0].ID != "plantage-ecran-bleu-50" {
		t.Fatalf("écran bleu depuis minidump : %+v", pannes)
	}
	// Fichiers récents sans code lisible : dit sans inventer.
	pannes = pannesPlantageDiag(t, sortiePlantagesDiag(t, nil,
		&InfosMinidumps{Lisible: true, Nombre: 2,
			PlusRecent: time.Date(2026, 12, 25, 9, 0, 0, 0, time.Local)}))
	if len(pannes) != 1 || pannes[0].ID != "plantage-fichiers" {
		t.Fatalf("fichiers sans code : %+v", pannes)
	}
	// Rien du tout : aucune panne.
	pannes = pannesPlantageDiag(t, sortiePlantagesDiag(t, nil,
		&InfosMinidumps{Lisible: false}))
	if len(pannes) != 0 {
		t.Fatalf("aucun plantage : %+v", pannes)
	}
}

func TestDiagPlantagePartielEtCodesBleus(t *testing.T) {
	// Journal partiellement illisible : pannes + pas pu vérifier en partie.
	lecteur := lecteurFauxDiag{sorties: map[string]SortieDomaine{
		DomainePlantage: {Principal: `{"evenements":[],"erreur":false,"partiel":true}`}}}
	resultat := Diagnostiquer(lecteur, []string{DomainePlantage}, maintenantDiag)
	if len(resultat.Inconnus) != 1 || !strings.Contains(resultat.Inconnus[0], "en partie") {
		t.Fatalf("partiel : %+v", resultat)
	}
	// Au moins 20 codes bleus traduits, chacun avec causes et vérifications.
	if len(codesBleusConnus) < 20 {
		t.Fatalf("codes bleus traduits : %d, au moins 20 attendus", len(codesBleusConnus))
	}
	for code, traduit := range codesBleusConnus {
		if traduit.nom == "" || traduit.explication == "" ||
			traduit.causes == "" || traduit.verifications == "" {
			t.Errorf("code 0x%X incomplet : %+v", code, traduit)
		}
		nom, causes, verifications, connu := TraduireCodeBleu(code)
		if !connu || nom != traduit.nom || causes == "" || verifications == "" {
			t.Errorf("TraduireCodeBleu(0x%X) = %q, %v", code, nom, connu)
		}
	}
	// Code inconnu : prudent, sans accuser.
	nom, _, _, connu := TraduireCodeBleu(0xDEAD)
	if connu || !strings.Contains(nom, "0xDEAD") {
		t.Errorf("code inconnu : %q, %v", nom, connu)
	}
	// XML coupé ou vide dans la liste : ignoré, pas de panne inventée.
	pannes := pannesPlantageDiag(t, sortiePlantagesDiag(t,
		[]string{"", "<Event><System><Provider Name=", "pas du xml"}, nil))
	if len(pannes) != 0 {
		t.Fatalf("XML invalide : %+v", pannes)
	}
}

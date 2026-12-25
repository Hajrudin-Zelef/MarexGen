package systeme

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func date16b(s string) time.Time {
	t, err := time.Parse(time.RFC3339, s)
	if err != nil {
		panic(err)
	}
	return t
}

func TestLot16bReseauDonneesReelles(t *testing.T) {
	maintenant := date16b("2026-12-25T12:00:00+01:00")
	raw := `{
		"cartes":[
			{"nom":"PdaNet Broadband Connection","type":"cable","connecte":false,"debitMbps":0},
			{"nom":"Carte Wi-Fi","type":"wifi","connecte":true,"debitMbps":143,"signalPourcent":94,"bande":"2,4 GHz","canal":6,"ssid":"Maison-Privee","adresseIp":"192.168.1.42","mac":"AA:BB:CC:DD:EE:FF"}
		],
		"boxMs":3,"boxMaxMs":4,"internetMs":411.5,"internetMaxMs":679,
		"dnsOk":true,"dnsMs":18,"httpsOk":true,
		"deconnexions":[
			"2026-12-19T08:00:00+01:00","2026-12-20T08:00:00+01:00",
			"2026-12-21T08:00:00+01:00","2026-12-22T08:00:00+01:00",
			"2026-12-23T08:00:00+01:00","2026-12-24T08:00:00+01:00",
			"2026-12-25T08:00:00+01:00"
		],
		"veilles":[]
	}`
	sec, err := analyserReseau([]byte(raw), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "orange" {
		t.Fatalf("niveau = %q, phrase = %q", sec.Niveau, sec.Phrase)
	}
	if sec.Probleme != "connexion" {
		t.Fatalf("problème = %q", sec.Probleme)
	}
	if !strings.Contains(sec.Phrase, "Internet est lent, ton Wi-Fi est bon") {
		t.Fatalf("phrase attendue Internet lent / Wi-Fi bon : %q", sec.Phrase)
	}
	if sec.Carte == nil || sec.Carte.Type != "wifi" || sec.Carte.DebitMbps == nil ||
		*sec.Carte.DebitMbps != 143 || sec.Carte.SignalPourcent == nil ||
		*sec.Carte.SignalPourcent != 94 || sec.Carte.Bande != "2,4 GHz" ||
		sec.Carte.Canal == nil || *sec.Carte.Canal != 6 {
		t.Fatalf("carte = %+v", sec.Carte)
	}
	if sec.BoxMs == nil || *sec.BoxMs != 3 || sec.BoxMaxMs == nil || *sec.BoxMaxMs != 4 ||
		sec.InternetMs == nil || *sec.InternetMs != 411.5 || sec.InternetMaxMs == nil || *sec.InternetMaxMs != 679 {
		t.Fatalf("mesures = %+v", sec.BaseSection)
	}
	if !sec.DnsOk || !sec.HttpsOk || sec.MesureBloquee {
		t.Fatalf("dns/https : %+v", sec)
	}
	if sec.Deconnexions7Jours != 7 {
		t.Fatalf("déconnexions = %d", sec.Deconnexions7Jours)
	}
	out, _ := json.Marshal(sec)
	for _, interdit := range []string{"Maison-Privee", "192.168.1.42", "AA:BB", "PdaNet"} {
		if strings.Contains(string(out), interdit) {
			t.Fatalf("donnée personnelle %q dans la section : %s", interdit, out)
		}
	}
}

func TestLot16bReseauPingBloqueSansCarteLocalisationSeuils(t *testing.T) {
	maintenant := date16b("2026-12-25T12:00:00+01:00")

	// Ping bloqué mais DNS et HTTPS OK : pas « Internet coupé ».
	sec, err := analyserReseau([]byte(`{
		"cartes":[{"type":"wifi","connecte":true,"signalPourcent":80,"debitMbps":300,"bande":"5 GHz","canal":36}],
		"pingBloque":true,"dnsOk":true,"httpsOk":true
	}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if !sec.MesureBloquee || sec.Niveau == "rouge" ||
		!strings.Contains(strings.ToLower(sec.Phrase), "mesure bloquée par ce réseau") ||
		strings.Contains(strings.ToLower(sec.Phrase), "internet coupé") {
		t.Fatalf("ping bloqué mal rendu : %+v", sec.BaseSection)
	}

	// Aucune carte / aucune connexion : rouge.
	sec, err = analyserReseau([]byte(`{"cartes":[],"dnsOk":false,"httpsOk":false}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "rouge" || !sec.AucuneConnexion ||
		!strings.Contains(sec.Phrase, "Aucune connexion") {
		t.Fatalf("aucune carte mal rendue : %+v", sec.BaseSection)
	}

	// Localisation refusée : le dire, le reste reste affiché.
	sec, err = analyserReseau([]byte(`{
		"cartes":[],"localisationRefusee":true,
		"boxMs":3,"internetMs":12,"dnsOk":true,"httpsOk":true
	}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if !sec.LocalisationRefusee || sec.Avertissement == "" ||
		!strings.Contains(strings.ToLower(sec.Avertissement), "localisation") {
		t.Fatalf("localisation refusée non dite : %+v", sec.BaseSection)
	}
	if sec.Niveau != "vert" || sec.InternetMs == nil || *sec.InternetMs != 12 {
		t.Fatalf("le reste doit s'afficher : %+v", sec)
	}

	// Signal < 40 % ou box > 50 ms : orange, le Wi-Fi est en cause.
	sec, err = analyserReseau([]byte(`{
		"cartes":[{"type":"wifi","connecte":true,"signalPourcent":30,"debitMbps":50,"bande":"2,4 GHz","canal":1}],
		"boxMs":3,"internetMs":100,"dnsOk":true,"httpsOk":true
	}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "orange" || sec.Probleme != "wifi" {
		t.Fatalf("signal faible : %+v", sec.BaseSection)
	}
	sec, err = analyserReseau([]byte(`{
		"cartes":[{"type":"wifi","connecte":true,"signalPourcent":90,"debitMbps":300,"bande":"5 GHz","canal":36}],
		"boxMs":60,"internetMs":100,"dnsOk":true,"httpsOk":true
	}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "orange" || sec.Probleme != "wifi" {
		t.Fatalf("box lente : %+v", sec.BaseSection)
	}

	// Déconnexions : moins de 2 min d'une veille/arrêt = ignorées ; > 7 jours ignorées.
	sec, err = analyserReseau([]byte(`{
		"cartes":[{"type":"wifi","connecte":true,"signalPourcent":90}],
		"boxMs":3,"internetMs":10,"dnsOk":true,"httpsOk":true,
		"veilles":["2026-12-25T10:00:00+01:00","2026-12-25T15:00:00+01:00"],
		"deconnexions":[
			"2026-12-25T09:59:00+01:00","2026-12-25T10:01:00+01:00",
			"2026-12-25T10:03:00+01:00","2026-12-25T15:01:00+01:00",
			"2026-12-18T10:00:00+01:00"
		]
	}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Deconnexions7Jours != 1 {
		t.Fatalf("déconnexions retenues = %d, attendu 1", sec.Deconnexions7Jours)
	}
}

func TestLot16bReseauDiagnosticsFins(t *testing.T) {
	maintenant := date16b("2026-12-25T12:00:00+01:00")
	// DNS seul en panne alors que le ping répond : orange, phrase DNS.
	sec, err := analyserReseau([]byte(`{
		"cartes":[{"type":"wifi","connecte":true,"signalPourcent":90,"debitMbps":300,"bande":"5 GHz","canal":36}],
		"boxMs":3,"internetMs":12,"dnsOk":false,"httpsOk":true
	}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "orange" || sec.Probleme != "dns" ||
		!strings.Contains(sec.Phrase, "Les noms de sites ne se résolvent pas (DNS)") {
		t.Fatalf("DNS en panne : %+v", sec.BaseSection)
	}
	// Box OK, Internet ne répond pas : rouge, phrase dédiée (pas « Aucune connexion »).
	sec, err = analyserReseau([]byte(`{
		"cartes":[{"type":"wifi","connecte":true,"signalPourcent":90}],
		"boxMs":3,"dnsOk":false,"httpsOk":false
	}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "rouge" || !sec.SansInternet || sec.AucuneConnexion ||
		!strings.Contains(sec.Phrase, "Ton Wi-Fi marche, mais Internet ne répond pas") {
		t.Fatalf("box OK sans Internet : %+v", sec.BaseSection)
	}
	// Internet sans réponse au ping mais DNS et HTTPS OK : mesure bloquée,
	// même si la box répond.
	sec, err = analyserReseau([]byte(`{
		"cartes":[{"type":"wifi","connecte":true,"signalPourcent":90}],
		"boxMs":3,"dnsOk":true,"httpsOk":true
	}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if !sec.MesureBloquee || sec.Niveau == "rouge" ||
		!strings.Contains(strings.ToLower(sec.Phrase), "mesure bloquée") {
		t.Fatalf("ping Internet bloqué avec box OK : %+v", sec.BaseSection)
	}
	// Câble lent : jamais « Wi-Fi » dans la phrase, et le conseil non plus.
	cable := etatBase16b()
	ms, box, debit := 411.5, 3.0, 1000
	cable.Reseau.Carte = &CarteReseau{Type: "cable", DebitMbps: &debit}
	cable.Reseau.BoxMs = &box
	cable.Reseau.InternetMs = &ms
	cable.Reseau.DnsOk = true
	cable.Reseau.HttpsOk = true
	cable.Reseau.ReleveLe = maintenant
	sec, err = analyserReseau([]byte(`{
		"cartes":[{"type":"cable","connecte":true,"debitMbps":1000}],
		"boxMs":3,"internetMs":411.5,"dnsOk":true,"httpsOk":true
	}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "orange" || strings.Contains(strings.ToLower(sec.Phrase), "wi-fi") {
		t.Fatalf("câble lent : %+v", sec.BaseSection)
	}
	cable.Reseau.Carte = &CarteReseau{Type: "cable", DebitMbps: &debit}
	cable.Reseau.Probleme = "connexion"
	conseils := calculerConseils(cable, nil, maintenant)
	if len(conseils) != 1 || strings.Contains(strings.ToLower(conseils[0].Phrase+" "+conseils[0].Raison), "wi-fi") {
		t.Fatalf("conseil câble ne doit pas parler de Wi-Fi : %+v", conseils)
	}
	// Refus 5 sans aucune mesure : le dire (localisation), pas « Aucune connexion ».
	sec, err = analyserReseau([]byte(`{"cartes":[],"localisationRefusee":true,"dnsOk":false,"httpsOk":false}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if !sec.LocalisationRefusee || sec.AucuneConnexion || sec.Niveau != "inconnu" ||
		!strings.Contains(strings.ToLower(sec.Avertissement), "localisation") ||
		strings.Contains(sec.Phrase, "Aucune connexion") {
		t.Fatalf("refus localisation sans mesure : %+v", sec.BaseSection)
	}
	// Journal des déconnexions illisible : avertissement, pas un 0 silencieux.
	sec, err = analyserReseau([]byte(`{
		"cartes":[{"type":"wifi","connecte":true,"signalPourcent":90}],
		"boxMs":3,"internetMs":12,"dnsOk":true,"httpsOk":true,"deconnexionsErreur":true
	}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if !sec.DeconnexionsIllisible || sec.Deconnexions7Jours != 0 ||
		!strings.Contains(sec.Avertissement, "déconnexions") {
		t.Fatalf("journal déconnexions illisible : %+v", sec.BaseSection)
	}
}

func TestLot16bImprimantesDonneesReellesEtErreurs(t *testing.T) {
	maintenant := date16b("2026-12-25T12:00:00+01:00")
	raw := `{
		"service":{"nom":"Spooler","etat":"Running"},
		"imprimantes":[
			{"nom":"Universal Document Converter","port":"PORTPROMPT:","pilote":"Universal Document Converter","parDefaut":true,"printerStatus":3,"detectedErrorState":0,"workOffline":false,"jobs":[]},
			{"nom":"OneNote (Desktop)","port":"nul:","pilote":"Microsoft Software Printer Driver","parDefaut":false,"printerStatus":3,"detectedErrorState":0,"workOffline":false,"jobs":[]},
			{"nom":"Nitro PDF Creator","port":"NitroPDF:","pilote":"Nitro PDF","parDefaut":false,"printerStatus":3,"detectedErrorState":0,"workOffline":false,"jobs":[]},
			{"nom":"Microsoft Print to PDF","port":"PORTPROMPT:","pilote":"Microsoft Print To PDF","parDefaut":false,"printerStatus":3,"detectedErrorState":0,"workOffline":false,"jobs":[]},
			{"nom":"AnyDesk Printer","port":"AnyDesk","pilote":"AnyDesk Virtual Printer","parDefaut":false,"printerStatus":3,"detectedErrorState":0,"workOffline":false,"jobs":[]},
			{"nom":"MGPRI011","port":"IP_192.168.1.50","pilote":"Canon Generic Plus PCL6","parDefaut":false,"printerStatus":3,"detectedErrorState":0,"workOffline":false,"jobs":[],"reseau":true,"portRepond":true},
			{"nom":"iR-ADV C5535","port":"IP_192.168.1.51","pilote":"Canon iR-ADV C5535","parDefaut":false,"printerStatus":3,"detectedErrorState":0,"workOffline":false,"jobs":[],"reseau":true,"portRepond":false}
		]
	}`
	sec, err := analyserImprimantes([]byte(raw), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if len(sec.Imprimantes) != 2 || len(sec.Virtuelles) != 5 {
		t.Fatalf("réelles=%d virtuelles=%d", len(sec.Imprimantes), len(sec.Virtuelles))
	}
	if sec.ServiceImprimerieEtat != "en cours" || sec.ServiceImprimerieArrete || sec.TravailBloque {
		t.Fatalf("service/job = %+v", sec.BaseSection)
	}
	if sec.Niveau != "vert" {
		t.Fatalf("niveau = %q (%s)", sec.Niveau, sec.Phrase)
	}
	if !strings.Contains(sec.Phrase, "Windows ne signale pas d'erreur") ||
		strings.Contains(strings.ToLower(sec.Phrase), "elle marche") {
		t.Fatalf("phrase imprimante : %q", sec.Phrase)
	}
	if len(sec.Virtuelles) == 0 || !sec.Virtuelles[0].ParDefaut || !sec.Virtuelles[0].Virtuelle {
		t.Fatalf("par défaut virtuelle attendue : %+v", sec.Virtuelles)
	}
	var mgpri, iradv *Imprimante
	for i := range sec.Imprimantes {
		switch sec.Imprimantes[i].Nom {
		case "MGPRI011":
			mgpri = &sec.Imprimantes[i]
		case "iR-ADV C5535":
			iradv = &sec.Imprimantes[i]
		}
	}
	if mgpri == nil || iradv == nil || mgpri.PortRepond == nil || !*mgpri.PortRepond ||
		iradv.PortRepond == nil || *iradv.PortRepond {
		t.Fatalf("test port 9100 : mgpri=%+v iradv=%+v", mgpri, iradv)
	}
	out, _ := json.Marshal(sec)
	if strings.Contains(string(out), "192.168.1.50") || strings.Contains(string(out), "PORTPROMPT") {
		t.Fatalf("adresse/port stocké : %s", out)
	}

	// Service arrêté = rouge.
	sec, err = analyserImprimantes([]byte(`{"service":{"etat":"Stopped"},"imprimantes":[]}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "rouge" || !sec.ServiceImprimerieArrete ||
		!strings.Contains(strings.ToLower(sec.Phrase), "service d'impression") {
		t.Fatalf("service arrêté : %+v", sec.BaseSection)
	}

	// Travail bloqué depuis plus de 15 min = orange.
	sec, err = analyserImprimantes([]byte(`{
		"service":{"etat":"Running"},
		"imprimantes":[{"nom":"Vraie","port":"USB001","pilote":"Pilote","parDefaut":true,"printerStatus":3,"detectedErrorState":0,"workOffline":false,
			"jobs":[{"soumis":"2026-12-25T11:40:00+01:00"}]}]
	}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "orange" || !sec.TravailBloque || len(sec.Imprimantes) != 1 ||
		sec.Imprimantes[0].TravailPlusAncienMinutes != 20 || sec.Imprimantes[0].TravauxEnAttente != 1 {
		t.Fatalf("travail bloqué : %+v / %+v", sec.BaseSection, sec.Imprimantes)
	}

	// Erreur signalée (hors ligne / bourrage) = orange.
	sec, err = analyserImprimantes([]byte(`{
		"service":{"etat":"Running"},
		"imprimantes":[{"nom":"Vraie","port":"USB001","pilote":"Pilote","parDefaut":true,"printerStatus":3,"detectedErrorState":8,"workOffline":true,"jobs":[]}]
	}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "orange" || len(sec.Imprimantes) != 1 || sec.Imprimantes[0].Erreur == "" {
		t.Fatalf("erreur imprimante : %+v / %+v", sec.BaseSection, sec.Imprimantes)
	}
}

func TestLot16bImprimantesCorrections(t *testing.T) {
	maintenant := date16b("2026-12-25T12:00:00+01:00")
	// Nom de travail « iR-ADV C5535, 12 » vieux de 20 min = bloqué.
	sec, err := analyserImprimantes([]byte(`{
		"service":{"etat":"Running"},
		"imprimantes":[{"nom":"iR-ADV C5535","port":"USB001","pilote":"Pilote","parDefaut":true,"printerStatus":3,"detectedErrorState":0,"workOffline":false,"jobs":[]}],
		"travaux":[{"nom":"iR-ADV C5535, 12","soumis":"2026-12-25T11:40:00+01:00"}]
	}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "orange" || !sec.TravailBloque || len(sec.Imprimantes) != 1 ||
		sec.Imprimantes[0].TravauxEnAttente != 1 || sec.Imprimantes[0].TravailPlusAncienMinutes != 20 {
		t.Fatalf("travail « iR-ADV C5535, 12 » : %+v / %+v", sec.BaseSection, sec.Imprimantes)
	}
	// Service illisible : « inconnu », pas rouge ni alerte.
	sec, err = analyserImprimantes([]byte(`{"service":{"etat":"Inconnu"},"imprimantes":[]}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.ServiceImprimerieEtat != "inconnu" || sec.ServiceImprimerieArrete || sec.Niveau == "rouge" {
		t.Fatalf("service illisible : %+v", sec.BaseSection)
	}
	// Service arrêté + liste en échec : rouge, pas « non lue ».
	sec, err = analyserImprimantes([]byte(`{"service":{"etat":"Stopped"},"imprimantes":[],"erreur":true}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "rouge" || !sec.ServiceImprimerieArrete || sec.Avertissement == "" {
		t.Fatalf("service arrêté + liste en échec : %+v", sec.BaseSection)
	}
	// Travaux illisibles : drapeau + avertissement.
	sec, err = analyserImprimantes([]byte(`{"service":{"etat":"Running"},"imprimantes":[],"travauxErreur":true}`), maintenant)
	if err != nil {
		t.Fatal(err)
	}
	if !sec.TravauxIllisible || sec.Avertissement == "" || sec.TravailBloque {
		t.Fatalf("travaux illisibles : %+v", sec.BaseSection)
	}
}

func TestLot16bAppareilsCodes(t *testing.T) {
	sec, err := analyserAppareils([]byte(`{"appareils":[
		{"nom":"HP T87 System Firmware","code":10},
		{"nom":"Debranche","code":45},
		{"nom":"Desactive","code":22},
		{"nom":"Inconnu","code":99}
	]}`))
	if err != nil {
		t.Fatal(err)
	}
	if len(sec.Appareils) != 3 {
		t.Fatalf("appareils = %+v", sec.Appareils)
	}
	if sec.Niveau != "orange" || !strings.Contains(sec.Phrase, "HP T87 System Firmware") {
		t.Fatalf("section appareils : %+v", sec.BaseSection)
	}
	trouve := map[string]AppareilErreur{}
	for _, a := range sec.Appareils {
		trouve[a.Nom] = a
	}
	if _, ok := trouve["Debranche"]; ok {
		t.Fatal("code 45 doit être ignoré")
	}
	if a := trouve["Desactive"]; !a.Information || !strings.Contains(strings.ToLower(a.Phrase), "désactivé") {
		t.Fatalf("code 22 information : %+v", a)
	}
	if a := trouve["HP T87 System Firmware"]; a.Code != 10 || a.Phrase == "" || a.Information {
		t.Fatalf("code 10 : %+v", a)
	}
	if a := trouve["Inconnu"]; a.Code != 99 || !strings.Contains(a.Phrase, "99") {
		t.Fatalf("code inconnu doit être donné : %+v", a)
	}
	// Code 22 seul : simple information, pas d'orange.
	sec, err = analyserAppareils([]byte(`{"appareils":[{"nom":"Desactive","code":22}]}`))
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "vert" || !strings.Contains(strings.ToLower(sec.Phrase), "désactivé") {
		t.Fatalf("code 22 seul : %+v", sec.BaseSection)
	}
}

func etatBase16b() EtatSante {
	e := etatSanteInitial()
	for _, s := range sectionsSante {
		b := e.baseDe(s.cle)
		b.Niveau = "vert"
		b.Present = true
	}
	return e
}

func TestLot16bConseilsReglesTriIgnorance(t *testing.T) {
	now := date16b("2026-12-25T12:00:00+01:00")
	// Rien de lisible = aucun conseil.
	if c := calculerConseils(etatSanteInitial(), nil, now); len(c) != 0 {
		t.Fatalf("état initial : conseils inattendus %+v", c)
	}
	// Chaque règle, seule sur son état, tirée seulement d'une section lue.
	cas := []struct {
		nom    string
		regler func(*EtatSante)
		id     string
		phrase string
	}{
		{"batterie+arrêts", func(e *EtatSante) {
			s := 42
			e.Batterie.SantePourcent = &s
			e.Batterie.Present = true
			e.Batterie.Niveau = "orange"
			e.Batterie.ReleveLe = now
			e.Batterie.CapaciteActuelleMWh = 10000
			e.Plantages.Arrets7Jours = 1
			e.Plantages.Niveau = "orange"
			e.Plantages.ReleveLe = now
		}, "batterie-arrets", "Fais contrôler la batterie et son connecteur"},
		{"applis exposées", func(e *EtatSante) {
			e.Applis.Prioritaires = []AppliMaj{{Nom: "Navigateur", ID: "ex.nav"}}
			e.Applis.Niveau = "orange"
			e.Applis.ReleveLe = now
		}, "applis-exposees", "Mets à jour tes applications exposées"},
		{"windows old", func(e *EtatSante) {
			e.Place.Elements = []ElementPlace{{Cle: "windows-old", Nom: "Windows.old", TailleOctets: 2 << 30, NettoyableSansRisque: true}}
			e.Place.Niveau = "orange"
			e.Place.ReleveLe = now
		}, "windows-old", "Retire Windows.old"},
		{"imprimante virtuelle", func(e *EtatSante) {
			e.Imprimantes.Virtuelles = []Imprimante{{Nom: "PDF", Virtuelle: true, ParDefaut: true}}
			e.Imprimantes.Imprimantes = []Imprimante{{Nom: "Vraie", ParDefaut: false}}
			e.Imprimantes.Niveau = "vert"
			e.Imprimantes.ReleveLe = now
		}, "imprimante-virtuelle", "Choisis une vraie imprimante par défaut"},
		{"internet lent wifi bon", func(e *EtatSante) {
			ms, box, sig := 411.5, 3.0, 94
			e.Reseau.Carte = &CarteReseau{Type: "wifi", SignalPourcent: &sig}
			e.Reseau.BoxMs = &box
			e.Reseau.InternetMs = &ms
			e.Reseau.Niveau = "orange"
			e.Reseau.ReleveLe = now
		}, "internet-lent", "Internet lent alors que ton Wi-Fi est bon"},
	}
	for _, c := range cas {
		e := etatBase16b()
		c.regler(&e)
		conseils := calculerConseils(e, nil, now)
		if len(conseils) != 1 || conseils[0].ID != c.id || !strings.Contains(conseils[0].Phrase, c.phrase) ||
			conseils[0].Raison == "" || conseils[0].Action == "" {
			t.Fatalf("%s : %+v", c.nom, conseils)
		}
	}
	// Tous ensemble : 3 au plus.
	e := etatBase16b()
	for _, c := range cas {
		c.regler(&e)
	}
	if conseils := calculerConseils(e, nil, now); len(conseils) > 3 || len(conseils) < 1 {
		t.Fatalf("3 conseils au plus : %d", len(conseils))
	}
	// Ignoré 30 jours, revient plus tôt si la situation empire.
	s := 45
	e = etatBase16b()
	e.Batterie.SantePourcent = &s
	e.Batterie.Present = true
	e.Batterie.ReleveLe = now
	e.Plantages.Arrets7Jours = 1
	e.Plantages.ReleveLe = now
	conseils := calculerConseils(e, nil, now)
	if len(conseils) != 1 {
		t.Fatalf("conseil batterie attendu : %+v", conseils)
	}
	grav := conseils[0].Gravite
	ignores := map[string]conseilIgnore{"batterie-arrets": {Date: now, Gravite: grav}}
	if c := calculerConseils(e, ignores, now.AddDate(0, 0, 1)); len(c) != 0 {
		t.Fatalf("conseil ignoré reste caché : %+v", c)
	}
	// Situation empire : batterie plus basse -> gravité supérieure.
	s = 20
	e.Batterie.SantePourcent = &s
	if c := calculerConseils(e, ignores, now.AddDate(0, 0, 1)); len(c) != 1 || c[0].ID != "batterie-arrets" {
		t.Fatalf("conseil doit revenir si la situation empire : %+v", c)
	}
	// Après 30 jours, revient.
	s = 45
	e.Batterie.SantePourcent = &s
	if c := calculerConseils(e, ignores, now.AddDate(0, 0, 31)); len(c) != 1 {
		t.Fatalf("conseil doit revenir après 30 jours : %+v", c)
	}
}

func TestLot16bBilanSemaineTrousJoursTitres(t *testing.T) {
	dossier := t.TempDir()
	ecrireActivite := func(jour string, lignes []string) {
		chemin := filepath.Join(dossier, "activite", jour+".jsonl")
		if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(chemin, []byte(strings.Join(lignes, "\n")+"\n"), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	ligne := func(heure, processus, titre string) string {
		return `{"t":"2026-12-` + heure + `","titre":"` + titre + `","processus":"` + processus + `","cpu":1,"ram_libre":50}`
	}
	ecrireActivite("2026-12-20", []string{
		ligne("20T09:00:00+01:00", "chrome.exe", "Titre confidentiel 1"),
		ligne("20T09:01:00+01:00", "chrome.exe", "Titre confidentiel 2"),
		ligne("20T09:02:00+01:00", "chrome.exe", "Titre confidentiel 3"),
	})
	ecrireActivite("2026-12-21", []string{
		ligne("21T10:00:00+01:00", "word.exe", "Document secret"),
		ligne("21T10:01:00+01:00", "word.exe", "Document secret"),
		ligne("21T10:10:00+01:00", "word.exe", "Document secret"),
		ligne("21T10:11:00+01:00", "excel.exe", "Feuille secrete"),
	})
	now := date16b("2026-12-25T12:00:00+01:00")
	e := etatBase16b()
	e.Securite.Niveau = "rouge"
	e.Disque.Niveau = "vert"
	e.Plantages.Arrets7Jours = 2
	e.Plantages.Applis = []AppliPlantee{{Nom: "chrome.exe", Nombre7Jours: 3}}
	e.Historique = []ChangementEtat{
		{Date: now.AddDate(0, 0, -1), Section: CleSecurite, De: "vert", A: "rouge", Phrase: "Antivirus coupé."},
		{Date: now.AddDate(0, 0, -2), Section: CleDisque, De: "orange", A: "vert", Phrase: "Disque sain."},
		{Date: now.AddDate(0, 0, -8), Section: ClePlace, De: "vert", A: "rouge", Phrase: "Trop ancien."},
	}
	b := construireBilan(dossier, e, now)
	if b.JoursDonnees != 2 || !strings.Contains(b.Avertissement, "Moins de 3 jours") {
		t.Fatalf("moins de 3 jours : %+v", b)
	}
	if b.ArretsBrutaux != 2 || b.Plantages != 3 {
		t.Fatalf("arrêts/plantages : %+v", b)
	}
	if len(b.Ameliorations) != 1 || len(b.Degradations) != 1 {
		t.Fatalf("améliorations/dégradations : %+v / %+v", b.Ameliorations, b.Degradations)
	}
	// Jours 20: 2 min (intervalles 1+1); jour 21: 1 min + 1 min (trou 9 min non compté).
	var total int
	for _, j := range b.Jours {
		total += j.Minutes
	}
	if total != 4 {
		t.Fatalf("temps d'utilisation total = %d, attendu 4 : %+v", total, b.Jours)
	}
	if len(b.Applications) == 0 || b.Applications[0].Nom == "" {
		t.Fatalf("applications : %+v", b.Applications)
	}
	brut, _ := json.Marshal(b)
	for _, interdit := range []string{"Titre confidentiel", "Document secret", "Feuille secrete"} {
		if strings.Contains(string(brut), interdit) {
			t.Fatalf("titre de fenêtre dans le bilan : %s", brut)
		}
	}
	// 3 jours de données : plus d'avertissement.
	ecrireActivite("2026-12-22", []string{ligne("22T11:00:00+01:00", "chrome.exe", "x")})
	b = construireBilan(dossier, e, now)
	if b.JoursDonnees != 3 || b.Avertissement != "" {
		t.Fatalf("3 jours : %+v", b)
	}
}

func TestLot16bBilanNonLuEtAllersRetours(t *testing.T) {
	now := date16b("2026-12-25T12:00:00+01:00")
	dossier := t.TempDir()
	e := etatBase16b()
	// Une section avec 10 allers-retours : une seule ligne max, pas 10.
	e.Disque.Niveau = "vert"
	var hist []ChangementEtat
	for i := 0; i < 10; i++ {
		de, a := "vert", "orange"
		if i%2 == 1 {
			de, a = "orange", "vert"
		}
		hist = append(hist, ChangementEtat{Date: now.Add(-time.Duration(10-i) * time.Hour), Section: CleDisque, De: de, A: a, Phrase: "x"})
	}
	// « Non lu » ne compte ni comme amélioration ni comme dégradation.
	hist = append(hist,
		ChangementEtat{Date: now.Add(-2 * time.Hour), Section: CleApplis, De: "inconnu", A: "orange", Phrase: "x"},
		ChangementEtat{Date: now.Add(-time.Hour), Section: CleSecurite, De: "vert", A: "inconnu", Phrase: "x"},
	)
	e.Applis.Niveau = "orange"
	e.Securite.Niveau = "inconnu"
	e.Historique = hist
	b := construireBilan(dossier, e, now)
	if len(b.Ameliorations)+len(b.Degradations) != 0 {
		t.Fatalf("non lu et allers-retours revenus au même état : %+v / %+v", b.Ameliorations, b.Degradations)
	}
	// État actuel différent du début de semaine malgré 10 changements : 1 seule ligne.
	e.Disque.Niveau = "orange"
	b = construireBilan(dossier, e, now)
	if len(b.Degradations) != 1 || len(b.Ameliorations) != 0 || !strings.Contains(b.Degradations[0], "Disque") {
		t.Fatalf("une seule ligne par section attendue : %+v / %+v", b.Ameliorations, b.Degradations)
	}
}

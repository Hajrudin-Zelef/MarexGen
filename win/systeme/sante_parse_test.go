package systeme

// Lot 16A : parsers testés sur les sorties réelles du PC cible
// (brief) : winget en français avec accents et noms coupés, 18
// pilotes, Defender actif (397568) + Kaspersky inactif (262144),
// usure disque refusée, 6008/41 du même démarrage, 1001 d'une autre
// source ignoré.

import (
	"fmt"
	"strings"
	"testing"
	"time"
)

var maintenantTest = time.Date(2026, 12, 25, 10, 0, 0, 0, time.Local)

// Sortie winget française : en-tête localisé, accents, nom coupé
// (« … » collé à la colonne suivante), pied de tableau.
const wingetFrancais = `Nom                                                 ID                                Version         Disponible      Source
----------------------------------------------------------------------------------------------------------------------
Google Chrome                                       Google.Chrome                     131.0.6778.86   132.0.6834.83   winget
WinRAR 7.01 (64-bit)                                RARLab.WinRAR                     7.01.0          7.10.0          winget
VLC media player                                    VideoLAN.VLC                      3.0.20          3.0.21          winget
PuTTY release 0.81 (64-bit)                         PuTTY.PuTTY                       0.81.0.0        0.82.0.0        winget
Microsoft Visual C++ 2015-2022 Redistributable (x6… Microsoft.VCRedist.2015+.x64      14.40.33810.0   14.42.34433.0   winget
Éditeur de texte — café                             Exemple.EditeurCafe               1.2.3           1.2.4           winget
Git                                                 Git.Git                           2.47.1          2.47.1.2        winget

7 mises à niveau disponibles.
`

func TestWingetFrancaisAccentsEtNomsCoupes(t *testing.T) {
	sec, err := analyserApplis([]byte(wingetFrancais))
	if err != nil {
		t.Fatal(err)
	}
	if sec.Total != 7 || sec.Etat != "ok" {
		t.Fatalf("total/état = %d/%q", sec.Total, sec.Etat)
	}
	if len(sec.Prioritaires) != 4 {
		t.Fatalf("prioritaires = %+v", sec.Prioritaires)
	}
	ids := map[string]bool{}
	for _, a := range sec.Prioritaires {
		ids[a.ID] = true
	}
	for _, id := range []string{"Google.Chrome", "RARLab.WinRAR", "VideoLAN.VLC", "PuTTY.PuTTY"} {
		if !ids[id] {
			t.Fatalf("%s absent des prioritaires : %+v", id, sec.Prioritaires)
		}
	}
	var coupe, accent *AppliMaj
	for i := range sec.Autres {
		if strings.HasPrefix(sec.Autres[i].ID, "Microsoft.VCRedist") {
			coupe = &sec.Autres[i]
		}
		if sec.Autres[i].ID == "Exemple.EditeurCafe" {
			accent = &sec.Autres[i]
		}
	}
	if coupe == nil || !strings.HasSuffix(coupe.Nom, "…") || coupe.Version != "14.40.33810.0" {
		t.Fatalf("nom coupé mal découpé : %+v", coupe)
	}
	if accent == nil || accent.Nom != "Éditeur de texte — café" || accent.Disponible != "1.2.4" {
		t.Fatalf("accents mal découpés : %+v", accent)
	}
	if sec.Niveau != "orange" {
		t.Fatalf("niveau = %q", sec.Niveau)
	}
}

func TestWingetAccordDemandeEtRienAJour(t *testing.T) {
	sec, err := analyserApplis([]byte("Les conditions d'utilisation de la source doivent être acceptées.\n" +
		"Relancez avec --accept-source-agreements pour continuer.\n"))
	if err != nil {
		t.Fatal(err)
	}
	if sec.Etat != "accord-demande" || sec.Niveau != "inconnu" || sec.Erreur == "" {
		t.Fatalf("accord demandé mal rendu : %+v", sec)
	}
	sec, err = analyserApplis([]byte("Aucune mise à niveau disponible.\n"))
	if err != nil || sec.Total != 0 || sec.Niveau != "vert" {
		t.Fatalf("rien à jour : %+v, %v", sec, err)
	}
}

func TestMajDixHuitPilotesVert(t *testing.T) {
	var items []string
	for i := 0; i < 18; i++ {
		items = append(items, fmt.Sprintf(
			`{"titre":"Pilote %d","type":2,"categories":["Drivers"],"severite":"","date":"2026-12-20T00:00:00+01:00","kb":[]}`, i))
	}
	brut := []byte(`{"misesAJour":[` + strings.Join(items, ",") +
		`],"redemarrageRequis":false,"redemarrageEnAttente":false}`)
	sec, enAttente, err := analyserMaj(brut, maintenantTest, nil)
	if err != nil || enAttente {
		t.Fatalf("%v, enAttente=%v", err, enAttente)
	}
	phraseMaj(&sec)
	if len(sec.Pilotes) != 18 || len(sec.Securite) != 0 || sec.Niveau != "vert" {
		t.Fatalf("18 pilotes doivent rester verts : %+v", sec)
	}
	if !strings.Contains(sec.Phrase, "18 pilotes facultatifs") {
		t.Fatalf("phrase = %q", sec.Phrase)
	}
}

func TestMajSecuriteEtRedemarrage(t *testing.T) {
	brut := []byte(`{"misesAJour":[
		{"titre":"Mise à jour de sécurité KB5001","type":1,"categories":["Security Updates"],"severite":"Critical","date":"2026-12-15T00:00:00+01:00","kb":["5001"]},
		{"titre":"Mise à jour cumulative","type":1,"categories":["Updates"],"severite":"","date":"","kb":[]}
	],"redemarrageRequis":true,"redemarrageEnAttente":false}`)
	sec, enAttente, err := analyserMaj(brut, maintenantTest, nil)
	if err != nil || !enAttente {
		t.Fatalf("%v, enAttente=%v", err, enAttente)
	}
	if len(sec.Securite) != 1 || sec.Securite[0].DepuisJours != 10 || len(sec.Autres) != 1 {
		t.Fatalf("classement : %+v", sec)
	}
	sec.RedemarrageJours = 4
	phraseMaj(&sec)
	if sec.Niveau != "orange" || !strings.Contains(sec.Phrase, "redémarrage en attente depuis 4 jours") {
		t.Fatalf("phrase = %q niveau %q", sec.Phrase, sec.Niveau)
	}
}

const securiteReelle = `{"antivirus":[
	{"nom":"Windows Defender","etatBrut":397568},
	{"nom":"Kaspersky","etatBrut":262144}],
	"defender":{"actif":true,"tempsReel":true,"signaturesDate":"2026-12-25T06:00:00+01:00"},
	"pareFeu":[{"nom":"Domain","actif":true},{"nom":"Private","actif":true},{"nom":"Public","actif":true}]}`

func TestSecuriteDefenderActifKasperskyInactifVert(t *testing.T) {
	sec, err := analyserSecurite([]byte(securiteReelle), maintenantTest)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "vert" {
		t.Fatalf("niveau = %q (%q)", sec.Niveau, sec.Phrase)
	}
	if sec.Phrase != "Kaspersky est installé mais inactif, Defender te protège." {
		t.Fatalf("phrase = %q", sec.Phrase)
	}
}

func TestSecuriteRougeEtOrange(t *testing.T) {
	aucun := `{"antivirus":[{"nom":"Kaspersky","etatBrut":262144}],
		"defender":{"actif":false,"tempsReel":false,"signaturesDate":""},
		"pareFeu":[{"nom":"Public","actif":true}]}`
	sec, _ := analyserSecurite([]byte(aucun), maintenantTest)
	if sec.Niveau != "rouge" || !aucunAntivirusActif(sec) {
		t.Fatalf("aucun AV actif doit être rouge : %+v", sec)
	}
	pareFeu := strings.Replace(securiteReelle, `{"nom":"Public","actif":true}`,
		`{"nom":"Public","actif":false}`, 1)
	sec, _ = analyserSecurite([]byte(pareFeu), maintenantTest)
	if sec.Niveau != "rouge" || !pareFeuCoupe(sec) {
		t.Fatalf("pare-feu coupé doit être rouge : %+v", sec)
	}
	vieilles := strings.Replace(securiteReelle, "2026-12-25T06:00:00", "2026-12-20T06:00:00", 1)
	sec, _ = analyserSecurite([]byte(vieilles), maintenantTest)
	if sec.Niveau != "orange" || sec.SignaturesAgeJours != 5 {
		t.Fatalf("signatures de 5 jours = orange : %+v", sec)
	}
}

func TestDisqueUsureRefuseePasErreur(t *testing.T) {
	brut := []byte(`[{"nom":"NVMe Exemple 1TB","media":"SSD","etat":"Healthy",
		"fonctionnement":"OK","tailleOctets":1000204886016,"usure":null,"usureRefusee":true}]`)
	sec, err := analyserDisques(brut)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "vert" || len(sec.Disques) != 1 ||
		sec.Disques[0].UsureNote != "usure non lisible sans droits administrateur" {
		t.Fatalf("usure refusée mal rendue : %+v", sec)
	}
	brut = []byte(`[{"nom":"Disque fatigué","media":"HDD","etat":"Unhealthy","tailleOctets":1,"usure":92,"usureRefusee":false}]`)
	sec, _ = analyserDisques(brut)
	if sec.Niveau != "rouge" {
		t.Fatalf("disque non sain doit être rouge : %+v", sec)
	}
}

func TestBatterieSeuilsEtAbsente(t *testing.T) {
	// Valeur réelle mesurée : FullChargedCapacity 18742.
	sec, err := analyserBatterie([]byte(`{"presente":true,"capaciteActuelle":18742,"capaciteOrigine":24000}`))
	if err != nil || sec.SantePourcent == nil || *sec.SantePourcent != 78 || sec.Niveau != "orange" {
		t.Fatalf("18742/24000 = 78 %% orange : %+v, %v", sec, err)
	}
	sec, _ = analyserBatterie([]byte(`{"presente":true,"capaciteActuelle":18742,"capaciteOrigine":0}`))
	if sec.Niveau != "inconnu" || !strings.Contains(sec.Phrase, "Capacité d'origine inconnue") {
		t.Fatalf("origine inconnue : %+v", sec)
	}
	sec, _ = analyserBatterie([]byte(`{"presente":false,"capaciteActuelle":0,"capaciteOrigine":0}`))
	if sec.Present || sec.Niveau != "absent" {
		t.Fatalf("pas de batterie = section absente : %+v", sec)
	}
	origine, actuelle, err := capacitesPowercfg([]byte(`<?xml version="1.0"?>
<BatteryReport><Batteries><Battery><Id>EXEMPLE</Id>
<DesignCapacity>24000</DesignCapacity><FullChargeCapacity>18742</FullChargeCapacity>
</Battery></Batteries></BatteryReport>`))
	if err != nil || origine != 24000 || actuelle != 18742 {
		t.Fatalf("powercfg XML : %d/%d, %v", origine, actuelle, err)
	}
}

func TestPlantages6008Et41MemeDemarrage(t *testing.T) {
	brut := []byte(`{"applis":[
		{"nom":"exemple.exe","module":"module.dll","code":"0xc0000005","genre":"Application Error","date":"2026-12-24T09:00:00+01:00"},
		{"nom":"exemple.exe","module":"module.dll","code":"0xc0000005","genre":"Application Error","date":"2026-12-24T10:00:00+01:00"},
		{"nom":"autre.exe","module":"","code":"","genre":"Application Hang","date":"2026-12-23T10:00:00+01:00"}
	],"systeme":[
		{"genre":"6008","source":"EventLog","date":"2026-12-24T08:05:00+01:00","heureArret":"2026-12-24T07:58:00+01:00","bugcheck":0},
		{"genre":"41","source":"Microsoft-Windows-Kernel-Power","date":"2026-12-24T08:05:30+01:00","heureArret":"","bugcheck":0},
		{"genre":"1001","source":"AutreSource","date":"2026-12-24T08:06:00+01:00","heureArret":"","bugcheck":0}
	]}`)
	sec, err := analyserPlantages(brut, maintenantTest)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Arrets30Jours != 1 {
		t.Fatalf("6008+41 même démarrage = 1 arrêt, eu %d (%+v)", sec.Arrets30Jours, sec.Arrets)
	}
	if sec.EcransBleus != 0 {
		t.Fatalf("1001 d'une autre source ignoré, écrans bleus = %d", sec.EcransBleus)
	}
	if sec.Arrets[0].Date.Format("2006-01-02 15:04") != "2026-12-24 07:58" ||
		sec.Arrets[0].Approximative {
		t.Fatalf("heure d'arrêt de 6008 attendue : %+v", sec.Arrets[0])
	}
	if len(sec.Applis) != 2 || sec.Applis[0].Nom != "exemple.exe" || sec.Applis[0].Nombre != 2 ||
		sec.Applis[0].Module != "module.dll" ||
		!strings.Contains(sec.Applis[0].PhraseCode, "zone mémoire interdite") {
		t.Fatalf("applis groupées : %+v", sec.Applis)
	}
	if sec.Constat == "" || len(sec.CausesPossibles) == 0 {
		t.Fatal("constat et causes possibles attendus")
	}
}

func TestPlantagesEcranBleu(t *testing.T) {
	// 41 avec BugcheckCode non nul + 1001 WER du même démarrage :
	// un seul arrêt, écran bleu.
	brut := []byte(`{"applis":[],"systeme":[
		{"genre":"41","source":"Microsoft-Windows-Kernel-Power","date":"2026-12-24T08:05:00+01:00","heureArret":"","bugcheck":159},
		{"genre":"1001","source":"Microsoft-Windows-WER-SystemErrorReporting","date":"2026-12-24T08:07:00+01:00","heureArret":"","bugcheck":0},
		{"genre":"6008","source":"EventLog","date":"2026-12-24T08:05:20+01:00","heureArret":"2026-12-24T08:01:00+01:00","bugcheck":0}
	]}`)
	sec, err := analyserPlantages(brut, maintenantTest)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Arrets30Jours != 1 || sec.EcransBleus != 1 || !sec.Arrets[0].EcranBleu {
		t.Fatalf("écran bleu dédupliqué : %+v", sec)
	}
	if sec.Niveau != "rouge" {
		t.Fatalf("écran bleu récent = rouge, eu %q", sec.Niveau)
	}
	// 1001 WER seul = écran bleu aussi.
	brut = []byte(`{"applis":[],"systeme":[
		{"genre":"1001","source":"Microsoft-Windows-WER-SystemErrorReporting","date":"2026-12-10T08:07:00+01:00","heureArret":"","bugcheck":0}]}`)
	sec, _ = analyserPlantages(brut, maintenantTest)
	if sec.EcransBleus != 1 || sec.Arrets30Jours != 1 {
		t.Fatalf("1001 WER seul : %+v", sec)
	}
}

func TestScriptsFixesLectureSeule(t *testing.T) {
	scripts := map[string]string{
		"maj": scriptMajWindows, "securite": scriptSecurite,
		"disques": scriptDisques, "batterie": scriptBatterie,
		"plantages": scriptPlantages,
	}
	for nom, script := range scripts {
		for _, interdit := range []string{
			"Remove-", "Install-", "Set-", "Start-Process", "runas",
			"SerialNumber", "accept-source-agreements", "$env:USERNAME",
		} {
			if strings.Contains(script, interdit) {
				t.Fatalf("script %s contient %q (lecture seule)", nom, interdit)
			}
		}
		if !strings.Contains(script, "OutputEncoding") {
			t.Fatalf("script %s sans UTF-8 forcé", nom)
		}
	}
	if !strings.Contains(scriptMajWindows, "Online = $false") ||
		!strings.Contains(scriptMajWindows, "IsInstalled=0 and IsHidden=0") {
		t.Fatal("recherche Windows Update locale attendue")
	}
	for _, arg := range argumentsWinget {
		if strings.Contains(arg, "accept") {
			t.Fatalf("argument winget interdit : %s", arg)
		}
	}
}

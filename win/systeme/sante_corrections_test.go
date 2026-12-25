package systeme

// Corrections lot 16A : antivirus décodé, winget sans faux vert,
// « illisible » ≠ « rien », source écran bleu, alertes sur vieux
// faits, section en échec (dernier essai ≠ dernier relevé réussi).

import (
	"errors"
	"strings"
	"testing"
	"time"
)

// Point 1 : (productState >> 12) & 0xF == 1.
func TestAntivirusActifDecodage(t *testing.T) {
	for etat, actif := range map[int64]bool{
		397568: true, 266240: true, 262144: false, 393472: false,
	} {
		if antivirusActif(etat) != actif {
			t.Fatalf("productState %d : actif=%v attendu %v", etat, antivirusActif(etat), actif)
		}
	}
	// Kaspersky 266240 seul actif, Defender arrêté : vert.
	sec, err := analyserSecurite([]byte(`{"antivirus":[
		{"nom":"Kaspersky","etatBrut":266240},
		{"nom":"Microsoft Defender","etatBrut":393472}],
		"defender":{"actif":false,"tempsReel":false,"signaturesDate":""},
		"pareFeu":[{"nom":"Public","actif":true}]}`), maintenantTest)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "vert" || aucunAntivirusActif(sec) {
		t.Fatalf("Kaspersky actif seul = vert sans alerte : %+v", sec)
	}
}

// Point 2 : colonnes à un espace, roue de progression, sorties
// inconnues jamais vertes.
func TestWingetCorrections(t *testing.T) {
	// a) Tableau court, un seul espace entre colonnes.
	court := "Nom ID Version Disponible Source\n" +
		"----------------------------------\n" +
		"Git Git.Git 2.47.1 2.47.1.2 winget\n" +
		"VLC VideoLAN.VLC 3.0.20 3.0.21 winget\n"
	sec, err := analyserApplis([]byte(court))
	if err != nil || sec.Total != 2 {
		t.Fatalf("colonnes un espace : total=%d err=%v (%+v)", sec.Total, err, sec)
	}
	// b) Roue de progression avant l'en-tête.
	roue := "\r   - \r   \\ \r        \r" + wingetFrancais
	sec, err = analyserApplis([]byte(roue))
	if err != nil || sec.Total != 7 {
		t.Fatalf("roue de progression : total=%d err=%v", sec.Total, err)
	}
	// c) Sortie inconnue : section non lue, jamais vert.
	if _, err := analyserApplis([]byte("Quelque chose d'inattendu\n")); err == nil {
		t.Fatal("sortie inconnue doit être une erreur, pas un vert")
	}
	// Séparateur mais aucune ligne lue : erreur aussi.
	vide := "Nom ID Version Disponible Source\n----------------------------------\n\n"
	if _, err := analyserApplis([]byte(vide)); err == nil {
		t.Fatal("tableau sans ligne lisible doit être une erreur")
	}
	// Message clair « rien », français et anglais : vert.
	for _, message := range []string{
		"Aucune mise à niveau disponible.\n",
		"No available upgrade found.\n",
		"No newer package versions are available from the configured sources.\n",
	} {
		sec, err = analyserApplis([]byte(message))
		if err != nil || sec.Total != 0 || sec.Niveau != "vert" {
			t.Fatalf("message rien %q : %+v, %v", message, sec, err)
		}
	}
}

// Point 3 : illisible ≠ rien.
func TestIllisiblePasRien(t *testing.T) {
	// Antivirus + Defender illisibles : inconnu, ni rouge ni alerte.
	sec, err := analyserSecurite([]byte(`{"antivirus":[],"antivirusErreur":true,
		"defender":null,"defenderErreur":true,
		"pareFeu":[{"nom":"Public","actif":true}]}`), maintenantTest)
	if err != nil {
		t.Fatal(err)
	}
	if sec.Niveau != "inconnu" || !sec.AntivirusIllisible {
		t.Fatalf("AV illisible = inconnu : %+v", sec)
	}
	// Pare-feu coupé reste rouge même si l'antivirus est illisible.
	sec, _ = analyserSecurite([]byte(`{"antivirus":[],"antivirusErreur":true,
		"defender":null,"defenderErreur":true,
		"pareFeu":[{"nom":"Public","actif":false}]}`), maintenantTest)
	if sec.Niveau != "rouge" || !pareFeuCoupe(sec) {
		t.Fatalf("pare-feu coupé rouge malgré AV illisible : %+v", sec)
	}
	// Pare-feu illisible ou vide : jamais « pare-feu actif ».
	for _, brut := range []string{
		`{"antivirus":[{"nom":"Kaspersky","etatBrut":266240}],"defender":null,"defenderErreur":true,"pareFeu":[],"pareFeuErreur":true}`,
		`{"antivirus":[{"nom":"Kaspersky","etatBrut":266240}],"defender":null,"defenderErreur":true,"pareFeu":[]}`,
	} {
		sec, _ = analyserSecurite([]byte(brut), maintenantTest)
		if sec.Niveau == "vert" || strings.Contains(sec.Phrase, "pare-feu actif") {
			t.Fatalf("pare-feu illisible/vide ne doit pas être vert : %+v", sec)
		}
	}
	// Journal illisible : jamais « aucun plantage ».
	pl, err := analyserPlantages([]byte(
		`{"applis":[],"applisErreur":true,"systeme":[],"systemeErreur":true}`), maintenantTest)
	if err != nil {
		t.Fatal(err)
	}
	if pl.Niveau != "inconnu" || strings.Contains(pl.Phrase, "Aucun plantage") {
		t.Fatalf("journal illisible : %+v", pl)
	}
	// Journal lu, rien trouvé (NoMatchingEventsFound côté script =
	// aucun drapeau) : vert, phrase d'origine.
	pl, _ = analyserPlantages([]byte(`{"applis":[],"systeme":[]}`), maintenantTest)
	if pl.Niveau != "vert" || !strings.Contains(pl.Phrase, "Aucun plantage") {
		t.Fatalf("journal vide lu = vert : %+v", pl)
	}
	// Une lecture en échec ne cache pas les autres : écran bleu lu,
	// journal des applis illisible = rouge + avertissement.
	pl, _ = analyserPlantages([]byte(`{"applis":[],"applisErreur":true,"systeme":[
		{"genre":"41","source":"Microsoft-Windows-Kernel-Power","date":"2026-12-24T08:05:00+01:00","heureArret":"","bugcheck":159}]}`),
		maintenantTest)
	if pl.Niveau != "rouge" || pl.Avertissement == "" || pl.EcransBleus != 1 {
		t.Fatalf("écran bleu malgré journal applis illisible : %+v", pl)
	}
	// Disques illisibles : erreur de section, pas « aucun disque ».
	if _, err := analyserDisques([]byte(`{"disques":[],"erreur":true}`)); err == nil {
		t.Fatal("liste des disques illisible doit être une erreur")
	}
	// Batterie : présence illisible ≠ pas de batterie.
	if _, err := analyserBatterie([]byte(
		`{"presente":false,"presenteErreur":true,"capaciteActuelle":0}`)); err == nil {
		t.Fatal("présence batterie illisible doit être une erreur")
	}
}

// Point 4 : vrai nom de la source, script et analyseur.
func TestSourceEcranBleuNomComplet(t *testing.T) {
	if !strings.Contains(scriptPlantages, "Microsoft-Windows-WER-SystemErrorReporting") {
		t.Fatal("script : source écran bleu au nom complet attendue")
	}
	sec, err := analyserPlantages([]byte(`{"applis":[],"systeme":[
		{"genre":"1001","source":"Microsoft-Windows-WER-SystemErrorReporting","date":"2026-12-24T08:07:00+01:00","heureArret":"","bugcheck":0},
		{"genre":"1001","source":"WER-SystemErrorReporting","date":"2026-12-24T08:08:00+01:00","heureArret":"","bugcheck":0}]}`),
		maintenantTest)
	if err != nil {
		t.Fatal(err)
	}
	if sec.EcransBleus != 1 {
		t.Fatalf("seul le nom complet compte : %+v", sec.Arrets)
	}
}

// Point 5 : échec au 1er relevé des plantages, initialisation à la
// première lecture réussie ; signature seulement si alerte partie.
func TestAlertesVieuxFaitsInitialisationDifferee(t *testing.T) {
	src := nouvelleFausseSante()
	src.regler(ClePlantages, nil, errors.New("journal muet"))
	c, b, horloge, _ := nouveauSante(t, src)
	c.releverSections([]string{ClePlantages}) // 1er : échec
	// Lecture réussie ensuite, avec un vieil écran bleu : pas d'alerte.
	src.regler(ClePlantages, []byte(`{"applis":[],"systeme":[
		{"genre":"41","source":"Microsoft-Windows-Kernel-Power","date":"2026-12-20T08:05:00+01:00","heureArret":"","bugcheck":159}]}`), nil)
	*horloge = horloge.Add(2 * time.Hour)
	c.releverSections([]string{ClePlantages})
	*horloge = horloge.Add(time.Hour)
	c.releverSections([]string{ClePlantages})
	if len(b.liste()) != 0 {
		t.Fatalf("vieil écran bleu jamais alerté : %v", b.liste())
	}
	// Signature non enregistrée si la limite 1/jour bloque : même
	// cause déjà alertée aujourd'hui par un autre chemin, puis
	// nouvel écran bleu le même jour = bloqué, signature libre ;
	// le lendemain, l'alerte part.
	c.alerter("sante-ecran-bleu", "x", "y")
	src.regler(ClePlantages, []byte(`{"applis":[],"systeme":[
		{"genre":"41","source":"Microsoft-Windows-Kernel-Power","date":"2026-12-25T09:05:00+01:00","heureArret":"","bugcheck":159},
		{"genre":"41","source":"Microsoft-Windows-Kernel-Power","date":"2026-12-20T08:05:00+01:00","heureArret":"","bugcheck":159}]}`), nil)
	*horloge = horloge.Add(time.Hour)
	c.releverSections([]string{ClePlantages})
	if len(b.liste()) != 1 {
		t.Fatalf("alerte bloquée par la limite du jour : %v", b.liste())
	}
	*horloge = horloge.Add(24 * time.Hour)
	c.releverSections([]string{ClePlantages})
	if len(b.liste()) != 2 {
		t.Fatalf("le lendemain, l'alerte doit partir : %v", b.liste())
	}
}

// Point 6 : dernier essai ≠ dernier relevé réussi, réessai après 1 h,
// place garde son dernier résultat.
func TestSectionEnEchecEssaiEtReussiSepares(t *testing.T) {
	src := nouvelleFausseSante()
	c, _, horloge, _ := nouveauSante(t, src)
	c.releverSections([]string{ClePlace, CleSecurite})
	etat := c.EtatSante()
	reussiPlace, reussiSecu := etat.Place.ReleveLe, etat.Securite.ReleveLe
	if reussiPlace.IsZero() || len(etat.Place.Elements) == 0 {
		t.Fatalf("premier relevé place : %+v", etat.Place.BaseSection)
	}
	// Échec 2 h plus tard : ReleveLe garde l'heure du succès.
	src.regler(CleSecurite, nil, errors.New("service muet"))
	*horloge = horloge.Add(2 * time.Hour)
	c.releverSections([]string{CleSecurite})
	etat = c.EtatSante()
	if !etat.Securite.ReleveLe.Equal(reussiSecu) {
		t.Fatalf("ReleveLe doit garder le succès %v, eu %v", reussiSecu, etat.Securite.ReleveLe)
	}
	if !etat.Securite.EssaiLe.Equal(*horloge) || etat.Securite.Erreur == "" {
		t.Fatalf("EssaiLe doit dater l'échec : %+v", etat.Securite.BaseSection)
	}
	// Réessai : pas avant 1 h, oui après (rythme sécurité = 1 h,
	// place en échec aussi réessayée après 1 h, pas 7 jours).
	if dues := c.sectionsDues(); contient(dues, CleSecurite) {
		t.Fatalf("pas de réessai immédiat : %v", dues)
	}
	*horloge = horloge.Add(61 * time.Minute)
	if dues := c.sectionsDues(); !contient(dues, CleSecurite) {
		t.Fatalf("réessai après 1 h attendu : %v", dues)
	}
	// Place en échec : dernier résultat + date gardés, due après 1 h.
	c.placeRacines = func() []racinePlace { return nil }
	c.releverSections([]string{ClePlace})
	etat = c.EtatSante()
	if etat.Place.Erreur == "" || !etat.Place.ReleveLe.Equal(reussiPlace) ||
		len(etat.Place.Elements) == 0 {
		t.Fatalf("place : dernier résultat gardé attendu : %+v", etat.Place.BaseSection)
	}
	*horloge = horloge.Add(61 * time.Minute)
	if dues := c.sectionsDues(); !contient(dues, ClePlace) {
		t.Fatalf("place en échec réessayée après 1 h, pas 7 jours : %v", dues)
	}
}

func contient(liste []string, cle string) bool {
	for _, x := range liste {
		if x == cle {
			return true
		}
	}
	return false
}

// Retouche A : en-tête winget mixte (doubles espaces à un endroit,
// un seul ailleurs). Exactement 5 mots = 5 colonnes.
func TestWingetEnteteMixte(t *testing.T) {
	cas := []struct{ entete, ligne string }{
		{"Nom    ID            Version Disponible Source",
			"WinRAR RARLab.WinRAR 6.11    7.30.0     winget"},
		{"Nom    ID            Version       Disponible Source",
			"WinRAR RARLab.WinRAR 6.11          7.30.0     winget"},
		{"Nom    ID            Version Disponible    Source",
			"WinRAR RARLab.WinRAR 6.11    7.30.0        winget"},
	}
	for _, c := range cas {
		sortie := c.entete + "\n" + strings.Repeat("-", 60) + "\n" + c.ligne + "\n"
		sec, err := analyserApplis([]byte(sortie))
		if err != nil || sec.Total != 1 {
			t.Fatalf("en-tête %q : total=%d err=%v", c.entete, sec.Total, err)
		}
		toutes := append(append([]AppliMaj{}, sec.Prioritaires...), sec.Autres...)
		a := toutes[0]
		if a.Nom != "WinRAR" || a.ID != "RARLab.WinRAR" ||
			a.Version != "6.11" || a.Disponible != "7.30.0" || a.Source != "winget" {
			t.Fatalf("en-tête %q : champs inexacts : %+v", c.entete, a)
		}
	}
}

// Retouche B : journal lu en partie au 1er relevé = initialisation
// différée au premier relevé complet ; alertes de plantage
// évaluées seulement sur un relevé complet.
func TestPlantagesJournalPartielInitialisationDifferee(t *testing.T) {
	ecranBleu := func(date string) string {
		return `{"genre":"41","source":"Microsoft-Windows-Kernel-Power","date":"` +
			date + `","heureArret":"","bugcheck":159}`
	}
	src := nouvelleFausseSante()
	// 1er relevé : système illisible.
	src.regler(ClePlantages, []byte(
		`{"applis":[],"systeme":[],"systemeErreur":true}`), nil)
	c, b, horloge, _ := nouveauSante(t, src)
	c.releverSections([]string{ClePlantages})
	if c.chargerInterne().PlantagesInitialise {
		t.Fatal("relevé partiel : initialisation ne doit pas être marquée faite")
	}
	// 2e relevé complet, vieux arrêt : aucune alerte.
	src.regler(ClePlantages, []byte(`{"applis":[],"systeme":[`+
		ecranBleu("2026-12-20T08:05:00+01:00")+`]}`), nil)
	*horloge = horloge.Add(2 * time.Hour)
	c.releverSections([]string{ClePlantages})
	if !c.chargerInterne().PlantagesInitialise {
		t.Fatal("relevé complet : initialisation attendue")
	}
	if len(b.liste()) != 0 {
		t.Fatalf("vieux arrêt après journal partiel : aucune alerte attendue : %v", b.liste())
	}
	// 3e relevé, arrêt plus récent : une alerte.
	src.regler(ClePlantages, []byte(`{"applis":[],"systeme":[`+
		ecranBleu("2026-12-25T09:05:00+01:00")+`,`+
		ecranBleu("2026-12-20T08:05:00+01:00")+`]}`), nil)
	*horloge = horloge.Add(24 * time.Hour)
	c.releverSections([]string{ClePlantages})
	if len(b.liste()) != 1 {
		t.Fatalf("arrêt plus récent : une alerte attendue : %v", b.liste())
	}
	// Relevé partiel ensuite : pas d'évaluation, même avec un
	// arrêt encore plus récent dans la partie rendue.
	src.regler(ClePlantages, []byte(`{"applis":[],"systeme":[`+
		ecranBleu("2026-12-26T09:05:00+01:00")+`],"systemeErreur":true}`), nil)
	*horloge = horloge.Add(24 * time.Hour)
	c.releverSections([]string{ClePlantages})
	if len(b.liste()) != 1 {
		t.Fatalf("relevé partiel : aucune alerte de plantage attendue : %v", b.liste())
	}
	// Le même fait, relevé complet le lendemain : l'alerte part.
	src.regler(ClePlantages, []byte(`{"applis":[],"systeme":[`+
		ecranBleu("2026-12-26T09:05:00+01:00")+`]}`), nil)
	*horloge = horloge.Add(24 * time.Hour)
	c.releverSections([]string{ClePlantages})
	if len(b.liste()) != 2 {
		t.Fatalf("relevé complet ensuite : alerte attendue : %v", b.liste())
	}
}

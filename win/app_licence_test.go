package main

// Tests lot 19-3 : licence (Go win). Clés créées à la volée, mêmes
// valeurs de numéro PC que Python et Tools.

import (
	"crypto/ed25519"
	"encoding/binary"
	"math/big"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

const numeroTest = "GD6K-H9MC-TM5B-D5ZA"

func creerLicenceTest(t *testing.T, privee ed25519.PrivateKey,
	numero, typeLicence string, creation, fin time.Time) string {
	t.Helper()
	indices := []int{}
	for _, c := range strings.ReplaceAll(numero, "-", "") {
		indices = append(indices, strings.IndexRune(alphabetLicence, c))
	}
	charge := []byte{1}
	charge = append(charge, []byte{1, 2, 3, 4, 5, 6, 7, 8}...)
	// 16 caractères × 5 bits = 10 octets.
	bits := new(big.Int)
	for _, i := range indices {
		bits.Lsh(bits, 5)
		bits.Or(bits, big.NewInt(int64(i)))
	}
	octets := make([]byte, 10)
	bits.FillBytes(octets)
	charge = append(charge, octets...)
	if typeLicence == "vie" {
		charge = append(charge, 2)
	} else {
		charge = append(charge, 1)
	}
	epoque := time.Date(1970, 1, 1, 0, 0, 0, 0, time.UTC)
	jours := func(d time.Time) uint32 {
		if d.IsZero() {
			return 0
		}
		return uint32(d.Sub(epoque).Hours() / 24)
	}
	var buf [4]byte
	binary.BigEndian.PutUint32(buf[:], jours(creation))
	charge = append(charge, buf[:]...)
	binary.BigEndian.PutUint32(buf[:], jours(fin))
	charge = append(charge, buf[:]...)
	brut := append(charge, ed25519.Sign(privee, charge)...)
	// Base 31, longueur fixe 149.
	n := new(big.Int).SetBytes(brut)
	base := big.NewInt(31)
	reste := new(big.Int)
	caracteres := make([]byte, 149)
	for i := 148; i >= 0; i-- {
		n.DivMod(n, base, reste)
		caracteres[i] = alphabetLicence[reste.Int64()]
	}
	texte := "MGX1"
	for i, c := range caracteres {
		if i%4 == 0 {
			texte += "-"
		}
		texte += string(c)
	}
	return texte
}

func appLicenceTest(t *testing.T, publique ed25519.PublicKey,
	maintenant time.Time) *App {
	t.Helper()
	dossier := t.TempDir()
	return &App{
		licenceActive:       true,
		licenceChemin:       filepath.Join(dossier, "licence.json"),
		licenceDateChemin:   filepath.Join(dossier, "licence-date.bin"),
		licenceClePublique:  publique,
		licenceNumeroPC:     numeroTest,
		licenceMaintenantFn: func() time.Time { return maintenant },
		vendeurChemin:       filepath.Join(dossier, "cle-licence.enc"),
	}
}

func TestNumeroPCValeursCommunes(t *testing.T) {
	cas := map[string]string{
		"{12345678-1234-1234-1234-1234567890ab}": "GD6K-H9MC-TM5B-D5ZA",
		"aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee":   "2R7U-DGDQ-8KAN-CGCM",
		"00000000-0000-0000-0000-000000000001":   "5M27-FDFC-Q3S3-35EH",
	}
	for guid, attendu := range cas {
		if got := numeroPCDepuisGuid(guid); got != attendu {
			t.Errorf("%s : %s, attendu %s", guid, got, attendu)
		}
	}
	if _, ok := validerNumeroPC("GD6K-H9MC-TM5B-D5ZB"); ok {
		t.Error("faute de frappe acceptée")
	}
}

func TestVerdictsLicence(t *testing.T) {
	publique, privee, _ := ed25519.GenerateKey(nil)
	maintenant := time.Date(2027, 1, 15, 12, 0, 0, 0, time.UTC)
	fin := maintenant.AddDate(0, 0, 365)
	texte := creerLicenceTest(t, privee, numeroTest, "annuelle",
		maintenant, fin)
	verdict := analyserLicence(texte, publique, numeroTest, maintenant,
		time.Time{})
	if verdict.Etat != "valable" || !verdict.PeutTravailler {
		t.Fatalf("valable attendu : %+v", verdict)
	}
	// Messagerie : tirets perdus, retours, minuscules.
	abime := strings.ToLower(strings.ReplaceAll(texte, "-", "\n"))
	if v := analyserLicence(abime, publique, numeroTest, maintenant,
		time.Time{}); v.Etat != "valable" {
		t.Errorf("messagerie : %+v", v)
	}
	// Caractère changé, autre clé, autre PC, incomplet.
	change := []byte(strings.ReplaceAll(texte, "-", ""))
	if change[10] == 'A' {
		change[10] = 'B'
	} else {
		change[10] = 'A'
	}
	if v := analyserLicence(string(change), publique, numeroTest,
		maintenant, time.Time{}); v.Etat != "invalide" {
		t.Errorf("caractère changé : %+v", v)
	}
	autrePublique, _, _ := ed25519.GenerateKey(nil)
	if v := analyserLicence(texte, autrePublique, numeroTest,
		maintenant, time.Time{}); v.Etat != "invalide" {
		t.Errorf("autre clé : %+v", v)
	}
	v := analyserLicence(texte, publique, "2R7U-DGDQ-8KAN-CGCM",
		maintenant, time.Time{})
	if v.Etat != "autre_pc" || v.Message != messageLicenceAutrePC {
		t.Errorf("autre PC : %+v", v)
	}
	if v := analyserLicence(texte[:40], publique, numeroTest,
		maintenant, time.Time{}); v.Etat != "incomplete" {
		t.Errorf("incomplet : %+v", v)
	}
	// Finie le jour de fin, message exact.
	v = analyserLicence(texte, publique, numeroTest, fin, time.Time{})
	if v.Etat != "finie" || !strings.Contains(v.Message, "finie depuis le") {
		t.Errorf("finie : %+v", v)
	}
	// À vie : jamais finie, jamais bloquée par la date.
	vie := creerLicenceTest(t, privee, numeroTest, "vie", maintenant,
		time.Time{})
	v = analyserLicence(vie, publique, numeroTest,
		time.Date(2020, 1, 2, 0, 0, 0, 0, time.UTC),
		time.Date(2030, 1, 1, 0, 0, 0, 0, time.UTC))
	if v.Etat != "valable" {
		t.Errorf("vie : %+v", v)
	}
	// Date reculée de plus de 48 h : annuelle bloquée.
	v = analyserLicence(texte, publique, numeroTest, maintenant,
		maintenant.AddDate(0, 1, 0))
	if v.Etat != "date_fausse" || v.Message != messageLicenceDate {
		t.Errorf("date reculée : %+v", v)
	}
}

func TestRefusLicenceTableau(t *testing.T) {
	publique, privee, _ := ed25519.GenerateKey(nil)
	maintenant := time.Date(2027, 1, 15, 12, 0, 0, 0, time.UTC)

	// Pas de licence : tout refusé sauf « toujours ».
	app := appLicenceTest(t, publique, maintenant)
	for _, categorie := range []string{"lecture", "reglages", "travail"} {
		if app.refusLicence(categorie) == "" {
			t.Errorf("sans licence, %s permis", categorie)
		}
	}
	if app.refusLicence("toujours") != "" {
		t.Error("toujours refusé sans licence")
	}
	if app.LicenceEtat().Vendeur {
		t.Error("vendeur visible sans clé")
	}

	// Finie : lecture/réglages oui, travail non.
	finie := creerLicenceTest(t, privee, numeroTest, "annuelle",
		maintenant.AddDate(-2, 0, 0), maintenant.AddDate(-1, 0, 0))
	if err := app.ecrireFichierLicence(fichierLicence{
		Version: 1, Licence: finie}); err != nil {
		t.Fatal(err)
	}
	if app.refusLicence("lecture") != "" || app.refusLicence("reglages") != "" {
		t.Error("finie : lecture/réglages refusés")
	}
	if refus := app.refusLicence("travail"); !strings.Contains(
		refus, "finie depuis") {
		t.Errorf("finie travail : %q", refus)
	}
	// Commandes pont : send travail, list_sessions lecture.
	if categorieCommandePont("send") != "travail" ||
		categorieCommandePont("list_sessions") != "lecture" ||
		categorieCommandePont("settings_set") != "reglages" ||
		categorieCommandePont("inconnue") != "travail" {
		t.Error("catégories pont fausses")
	}
}

func TestActiverRemplacementEtAvertissement(t *testing.T) {
	publique, privee, _ := ed25519.GenerateKey(nil)
	maintenant := time.Date(2027, 1, 15, 12, 0, 0, 0, time.UTC)
	app := appLicenceTest(t, publique, maintenant)
	longue := creerLicenceTest(t, privee, numeroTest, "annuelle",
		maintenant, maintenant.AddDate(0, 0, 365))
	if v := app.LicenceActiver(longue); v.Etat != "valable" {
		t.Fatalf("activer : %+v", v)
	}
	// Plus courte refusée, ancienne gardée.
	courte := creerLicenceTest(t, privee, numeroTest, "annuelle",
		maintenant.AddDate(0, 0, -30), maintenant.AddDate(0, 0, 335))
	if v := app.LicenceActiver(courte); v.Message != messageLicencePlusCourte {
		t.Errorf("plus courte : %+v", v)
	}
	// À vie remplace.
	vie := creerLicenceTest(t, privee, numeroTest, "vie", maintenant,
		time.Time{})
	if v := app.LicenceActiver(vie); v.Etat != "valable" || v.Type != "vie" {
		t.Errorf("vie : %+v", v)
	}
	// Avertissement à 30 jours, une seule fois, même vu en retard (25 jours).
	app2 := appLicenceTest(t, publique, maintenant)
	presque := creerLicenceTest(t, privee, numeroTest, "annuelle",
		maintenant.AddDate(0, 0, -340), maintenant.AddDate(0, 0, 25))
	if err := app2.ecrireFichierLicence(fichierLicence{
		Version: 1, Licence: presque}); err != nil {
		t.Fatal(err)
	}
	if v := app2.LicenceEtat(); v.Avertissement == "" {
		t.Errorf("avertissement 30 j absent : %+v", v)
	}
	if v := app2.LicenceEtat(); v.Avertissement != "" {
		t.Errorf("avertissement répété le même jour : %+v", v)
	}
	// Fichier modifié refusé.
	if err := os.WriteFile(app2.licenceChemin,
		[]byte(`{"version":1,"licence":"MGX1-AAAA"}`), 0o600); err != nil {
		t.Fatal(err)
	}
	if v := app2.LicenceEtat(); v.Etat == "valable" {
		t.Errorf("fichier modifié accepté : %+v", v)
	}
}

func TestLicenceHorlogeAvancee(t *testing.T) {
	publique, privee, _ := ed25519.GenerateKey(nil)
	jour := 24 * time.Hour
	debut := time.Date(2027, 1, 15, 12, 0, 0, 0, time.UTC)
	heure := debut
	app := appLicenceTest(t, publique, debut)
	app.licenceMaintenantFn = func() time.Time { return heure }
	texte := creerLicenceTest(t, privee, numeroTest, "annuelle", debut,
		debut.AddDate(0, 0, 365))
	etat := func(quand time.Time, attendu string) {
		t.Helper()
		heure = quand
		if v := app.verdictLicenceActuel(); v.Etat != attendu {
			t.Fatalf("%s : %q, attendu %q", quand.Format(time.RFC3339), v.Etat, attendu)
		}
	}
	if v := app.LicenceActiver(texte); v.Etat != "valable" {
		t.Fatalf("activation : %+v", v)
	}
	for i := 0; i <= 5; i++ {
		etat(debut.Add(time.Duration(i)*jour), "valable")
	}
	// Horloge fausse un soir, puis corrigée : rien ne bloque.
	etat(time.Date(2099, 1, 1, 12, 0, 0, 0, time.UTC), "finie")
	etat(debut.Add(6*jour), "valable")
	// Vrai recul : toujours bloqué.
	etat(debut.Add(2*jour), "date_fausse")
	// PC éteint 40 jours : la vraie date est retenue après confirmation.
	etat(debut.Add(46*jour), "valable")
	etat(debut.Add(49*jour), "valable")
	etat(debut.Add(20*jour), "date_fausse")
	// Horloge fausse plusieurs jours : bloqué, la même licence ne débloque
	// pas, une licence neuve oui.
	faux := time.Date(2099, 1, 1, 12, 0, 0, 0, time.UTC)
	etat(faux, "finie")
	etat(faux.Add(3*jour), "finie")
	etat(debut.Add(50*jour), "date_fausse")
	if v := app.LicenceActiver(texte); v.Etat != "date_fausse" {
		t.Fatalf("même licence : %+v", v)
	}
	neuve := creerLicenceTest(t, privee, numeroTest, "annuelle", heure,
		heure.AddDate(0, 0, 365))
	if v := app.LicenceActiver(neuve); v.Etat != "valable" {
		t.Fatalf("licence neuve : %+v", v)
	}
	etat(debut.Add(51*jour), "valable")
}

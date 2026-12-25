package systeme

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func (f *fausseSante) Reseau(ctx context.Context) ([]byte, error) { return f.lire(ctx, CleReseau) }
func (f *fausseSante) Imprimantes(ctx context.Context) ([]byte, error) {
	return f.lire(ctx, CleImprimantes)
}
func (f *fausseSante) Appareils(ctx context.Context) ([]byte, error) {
	return f.lire(ctx, CleAppareils)
}

var toutesSections16b = []string{
	CleMaj, CleApplis, CleSecurite, CleDisque, CleBatterie, ClePlantages,
	CleReseau, CleImprimantes, CleAppareils, ClePlace,
}

func TestLot16bWingetDelai3MinEtEssaiRapideUnique(t *testing.T) {
	// Le délai par défaut de la section Applications est bien 3 minutes.
	var delai time.Duration
	for _, s := range sectionsSante {
		if s.cle == CleApplis {
			delai = s.delaiMax
		}
	}
	if delai != 3*time.Minute {
		t.Fatalf("délai winget = %s, attendu 3m", delai)
	}
	src := nouvelleFausseSante()
	src.bloquer[CleApplis] = true
	c, _, horloge, _ := nouveauSante(t, src)
	c.delaisSante = map[string]time.Duration{CleApplis: 50 * time.Millisecond}
	c.releverSections([]string{CleApplis})
	etat := c.EtatSante()
	if etat.Applis.Niveau != "inconnu" || !strings.Contains(etat.Applis.Erreur, "Délai dépassé") {
		t.Fatalf("timeout winget : %+v", etat.Applis.BaseSection)
	}
	// Un seul nouvel essai 5 min après, avant le rythme d'1 h.
	*horloge = horloge.Add(4 * time.Minute)
	if contientCle(c.sectionsDues(), CleApplis) {
		t.Fatal("essai rapide ne doit pas partir avant 5 minutes")
	}
	*horloge = horloge.Add(time.Minute)
	if !contientCle(c.sectionsDues(), CleApplis) {
		t.Fatal("essai rapide attendu 5 minutes après le premier délai")
	}
	// L'essai rapide échoue encore : ensuite c'est le rythme d'1 h, pas 5 min.
	c.releverSections([]string{CleApplis})
	*horloge = horloge.Add(6 * time.Minute)
	if contientCle(c.sectionsDues(), CleApplis) {
		t.Fatal("pas de second essai rapide")
	}
	*horloge = horloge.Add(54 * time.Minute)
	if !contientCle(c.sectionsDues(), CleApplis) {
		t.Fatal("réessai après 1 h attendu")
	}
}

func contientCle(cles []string, cle string) bool {
	for _, c := range cles {
		if c == cle {
			return true
		}
	}
	return false
}

func TestLot16bDelaiLisibleSansFormatGo(t *testing.T) {
	msg := raisonSection(context.DeadlineExceeded, 3*time.Minute)
	if !strings.Contains(msg, "3 minutes") || strings.Contains(msg, "3m0s") || strings.Contains(msg, "m0s") {
		t.Fatalf("message délai = %q", msg)
	}
	msg2 := raisonSection(context.DeadlineExceeded, 1500*time.Millisecond)
	if strings.Contains(msg2, "1.5s") || strings.Contains(msg2, "1,5s") {
		t.Fatalf("format Go resté à l'écran : %q", msg2)
	}
}

func TestLot16bPhraseGeneraleAccordNombre(t *testing.T) {
	e := etatBase16b()
	e.Securite.Niveau = "rouge"
	e.Disque.Niveau = "rouge"
	e.calculerGeneral()
	if !strings.HasPrefix(e.Phrase, "2 points demandent ton attention") {
		t.Fatalf("2 rouges : %q", e.Phrase)
	}
	e = etatBase16b()
	e.Securite.Niveau = "rouge"
	e.calculerGeneral()
	if !strings.HasPrefix(e.Phrase, "Un point demande ton attention") {
		t.Fatalf("1 rouge : %q", e.Phrase)
	}
}

func TestLot16bAlertesImprimantesAppareilsPremierReleve(t *testing.T) {
	src := nouvelleFausseSante()
	src.regler(CleReseau, []byte(`{"cartes":[{"type":"wifi","connecte":true,"signalPourcent":90}],"boxMs":3,"internetMs":10,"dnsOk":true,"httpsOk":true}`), nil)
	src.regler(CleImprimantes, []byte(`{
		"service":{"etat":"Stopped"},
		"imprimantes":[{"nom":"Vraie","port":"USB001","pilote":"Pilote","parDefaut":true,"printerStatus":3,"detectedErrorState":0,"workOffline":false,
			"jobs":[{"soumis":"2026-12-25T11:00:00+01:00"}]}]
	}`), nil)
	src.regler(CleAppareils, []byte(`{"appareils":[{"nom":"HP T87 System Firmware","code":10}]}`), nil)
	c, b, horloge, _ := nouveauSante(t, src)
	c.releverSections(toutesSections16b)
	if len(b.liste()) != 0 {
		t.Fatalf("premier relevé sans alerte : %v", b.liste())
	}
	*horloge = horloge.Add(time.Hour)
	c.releverSections([]string{CleImprimantes, CleAppareils})
	alertes := b.liste()
	if len(alertes) != 2 {
		t.Fatalf("2 alertes attendues (service + travail bloqué, pas le vieil appareil) : %v", alertes)
	}
	if !contientTexte(alertes, "service d'impression") || !contientTexte(alertes, "impression") {
		t.Fatalf("contenu des alertes : %v", alertes)
	}
	// Nouvel appareil en erreur : alerte.
	src.regler(CleAppareils, []byte(`{"appareils":[
		{"nom":"HP T87 System Firmware","code":10},
		{"nom":"Nouveau peripherique","code":28}
	]}`), nil)
	*horloge = horloge.Add(2 * time.Hour)
	c.releverSections([]string{CleAppareils})
	if len(b.liste()) != 3 || !contientTexte(b.liste()[2:], "Nouveau peripherique") {
		t.Fatalf("alerte nouvel appareil : %v", b.liste())
	}
	// Réglage coupé : plus d'alerte pour un autre nouvel appareil.
	reglages := c.ReglagesAlertes()
	reglages.AppareilEnErreur = false
	c.DefinirReglagesAlertes(reglages)
	src.regler(CleAppareils, []byte(`{"appareils":[
		{"nom":"HP T87 System Firmware","code":10},
		{"nom":"Nouveau peripherique","code":28},
		{"nom":"Encore un","code":43}
	]}`), nil)
	*horloge = horloge.Add(2 * time.Hour)
	c.releverSections([]string{CleAppareils})
	if len(b.liste()) != 3 {
		t.Fatalf("case appareil décochée doit couper : %v", b.liste())
	}
	// Une seule alerte par jour et par cause : le lendemain, le service resonne une fois.
	*horloge = horloge.Add(24 * time.Hour)
	c.releverSections([]string{CleImprimantes})
	if len(b.liste()) != 5 { // +service +travail bloqué
		t.Fatalf("lendemain : 2 alertes de plus attendues : %v", b.liste())
	}
}

func contientTexte(liste []string, extrait string) bool {
	for _, s := range liste {
		if strings.Contains(strings.ToLower(s), strings.ToLower(extrait)) {
			return true
		}
	}
	return false
}

func TestLot16bConseilIgnorePersisteEtRevientSiEmpire(t *testing.T) {
	src := nouvelleFausseSante()
	src.regler(CleBatterie, []byte(`{"presente":true,"capaciteActuelle":10000,"capaciteOrigine":24000}`), nil)
	src.regler(ClePlantages, []byte(`{"applis":[],"systeme":[
		{"genre":"41","source":"Microsoft-Windows-Kernel-Power","date":"2026-12-24T08:05:00+01:00","heureArret":"","bugcheck":0}
	]}`), nil)
	c, _, horloge, dossier := nouveauSante(t, src)
	c.releverSections([]string{CleBatterie, ClePlantages})
	etat := c.EtatSante()
	if !contientConseil(etat.Conseils, "batterie-arrets") {
		t.Fatalf("conseil batterie attendu : %+v", etat.Conseils)
	}
	etat = c.IgnorerConseil("batterie-arrets")
	if contientConseil(etat.Conseils, "batterie-arrets") {
		t.Fatalf("conseil ignoré encore visible : %+v", etat.Conseils)
	}
	// Persistance : nouveau collecteur sur le même dossier.
	c2 := NouveauCollecteur(src, dossier, nil)
	c2.maintenant = func() time.Time { return *horloge }
	if contientConseil(c2.EtatSante().Conseils, "batterie-arrets") {
		t.Fatal("conseil ignoré doit rester caché après rechargement")
	}
	// La batterie s'aggrave (< 30 %) : le conseil revient plus tôt.
	src.regler(CleBatterie, []byte(`{"presente":true,"capaciteActuelle":5000,"capaciteOrigine":24000}`), nil)
	*horloge = horloge.Add(time.Hour)
	c.releverSections([]string{CleBatterie})
	if !contientConseil(c.EtatSante().Conseils, "batterie-arrets") {
		t.Fatalf("conseil doit revenir si la situation empire : %+v", c.EtatSante().Conseils)
	}
}

func contientConseil(liste []Conseil, id string) bool {
	for _, c := range liste {
		if c.ID == id {
			return true
		}
	}
	return false
}

func TestLot16bBulleBilanLundiReglableEtCoffre(t *testing.T) {
	src := nouvelleFausseSante()
	c, _, horloge, _ := nouveauSante(t, src)
	var recues []string
	c.NotifierCible = func(titre, corps, cible string) {
		recues = append(recues, cible+"|"+titre+"|"+corps)
	}
	// Lundi à 0 h : pas de bulle avant 8 h.
	*horloge = time.Date(2026, 12, 21, 0, 0, 0, 0, time.Local)
	if horloge.Weekday() != time.Monday {
		t.Fatalf("date de test pas un lundi : %s", horloge.Weekday())
	}
	c.verifierBilanSemaine()
	if len(recues) != 0 {
		t.Fatalf("pas de bulle avant 8 h : %v", recues)
	}
	// 8 h : la bulle part.
	*horloge = time.Date(2026, 12, 21, 8, 0, 0, 0, time.Local)
	c.verifierBilanSemaine()
	if len(recues) != 1 || !strings.HasPrefix(recues[0], "monpc|") {
		t.Fatalf("bulle du lundi à 8 h attendue : %v", recues)
	}
	c.verifierBilanSemaine()
	if len(recues) != 1 {
		t.Fatalf("une seule bulle par semaine : %v", recues)
	}
	// Plein écran : rien ; mardi : rien.
	src.mu.Lock()
	src.pleinEcran = true
	src.mu.Unlock()
	*horloge = time.Date(2026, 12, 28, 9, 0, 0, 0, time.Local)
	c.verifierBilanSemaine()
	if len(recues) != 1 {
		t.Fatalf("plein écran : pas de bulle : %v", recues)
	}
	src.mu.Lock()
	src.pleinEcran = false
	src.mu.Unlock()
	*horloge = time.Date(2026, 12, 29, 9, 0, 0, 0, time.Local)
	c.verifierBilanSemaine()
	if len(recues) != 1 {
		t.Fatalf("pas de bulle hors lundi : %v", recues)
	}
	*horloge = time.Date(2027, 1, 4, 8, 0, 0, 0, time.Local) // lundi suivant
	c.verifierBilanSemaine()
	if len(recues) != 2 {
		t.Fatalf("bulle du lundi suivant attendue : %v", recues)
	}
	// Coupée dans Paramètres > Mon PC : plus rien.
	reglages := c.ReglagesAlertes()
	reglages.BilanSemaineBulle = false
	c.DefinirReglagesAlertes(reglages)
	*horloge = time.Date(2027, 1, 11, 8, 0, 0, 0, time.Local)
	c.verifierBilanSemaine()
	if len(recues) != 2 {
		t.Fatalf("bulle coupée doit se taire : %v", recues)
	}
	// « Tout couper » coupe aussi la bulle.
	reglages.BilanSemaineBulle = true
	reglages.ToutCouper = true
	c.DefinirReglagesAlertes(reglages)
	*horloge = time.Date(2027, 1, 18, 8, 0, 0, 0, time.Local)
	c.verifierBilanSemaine()
	if len(recues) != 2 {
		t.Fatalf("Tout couper doit couper la bulle : %v", recues)
	}
	// Coffre verrouillé : rien.
	reglages.ToutCouper = false
	c.DefinirReglagesAlertes(reglages)
	c.Deverrouille = func() bool { return false }
	*horloge = time.Date(2027, 1, 25, 8, 0, 0, 0, time.Local)
	c.verifierBilanSemaine()
	if len(recues) != 2 {
		t.Fatalf("coffre verrouillé : rien : %v", recues)
	}
}

func TestLot16bSanteJSONSansTitreNiAdresse(t *testing.T) {
	src := nouvelleFausseSante()
	src.regler(CleReseau, []byte(`{
		"cartes":[{"nom":"Intel","type":"wifi","connecte":true,"debitMbps":143,"signalPourcent":94,"bande":"2,4 GHz","canal":6,"ssid":"MonWiFiSecret","adresseIp":"10.1.2.3","mac":"11:22:33:44:55:66"}],
		"boxMs":3,"internetMs":10,"dnsOk":true,"httpsOk":true
	}`), nil)
	src.regler(CleImprimantes, []byte(`{"service":{"etat":"Running"},"imprimantes":[{"nom":"Imprimante","port":"IP_10.9.8.7","pilote":"Pilote","parDefaut":true,"printerStatus":3,"detectedErrorState":0,"workOffline":false,"jobs":[],"reseau":true,"portRepond":true}]}`), nil)
	src.regler(CleAppareils, []byte(`{"appareils":[]}`), nil)
	c, _, _, dossier := nouveauSante(t, src)
	c.releverSections([]string{CleReseau, CleImprimantes, CleAppareils})
	brut, err := os.ReadFile(filepath.Join(dossier, "sante.json"))
	if err != nil {
		t.Fatal(err)
	}
	for _, interdit := range []string{"MonWiFiSecret", "10.1.2.3", "11:22:33", "10.9.8.7"} {
		if strings.Contains(string(brut), interdit) {
			t.Fatalf("sante.json contient %q", interdit)
		}
	}
}

func TestLot16bImprimantesPremierReleveSurPCDejaEn16a(t *testing.T) {
	src := nouvelleFausseSante()
	c, b, horloge, _ := nouveauSante(t, src)
	// Simule un PC déjà équipé du 16a : le premier relevé global est déjà fait.
	c.interne = interneSante{PremierReleveFait: true}
	c.interneCharge = true
	src.regler(CleImprimantes, []byte(`{
		"service":{"etat":"Stopped"},
		"imprimantes":[{"nom":"Vraie","port":"USB001","pilote":"Pilote","parDefaut":true,"printerStatus":3,"detectedErrorState":0,"workOffline":false,
			"jobs":[{"soumis":"2026-12-25T11:00:00+01:00"}]}]
	}`), nil)
	c.releverSections([]string{CleImprimantes})
	if len(b.liste()) != 0 {
		t.Fatalf("premier relevé imprimantes sur PC déjà 16a : aucune alerte attendue, eu %v", b.liste())
	}
	*horloge = horloge.Add(time.Hour)
	c.releverSections([]string{CleImprimantes})
	if len(b.liste()) != 2 {
		t.Fatalf("relevé suivant : 2 alertes attendues, eu %v", b.liste())
	}
}

func TestLot16bBilanCache5MinHorsVerrou(t *testing.T) {
	dossier := t.TempDir()
	ecrire := func(heure, proc string) {
		chemin := filepath.Join(dossier, "activite", "2026-12-25.jsonl")
		if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
			t.Fatal(err)
		}
		f, err := os.OpenFile(chemin, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644)
		if err != nil {
			t.Fatal(err)
		}
		_, _ = f.WriteString(`{"t":"` + heure + `","processus":"` + proc + `","titre":"secret"}` + "\n")
		f.Close()
	}
	ecrire("2026-12-25T09:00:00+01:00", "a.exe")
	ecrire("2026-12-25T09:01:00+01:00", "a.exe")
	src := nouvelleFausseSante()
	c, _, horloge, _ := nouveauSante(t, src)
	c.dossier = dossier
	*horloge = date16b("2026-12-25T09:05:00+01:00")
	premier := c.EtatSante().Bilan
	if premier == nil || premier.Applications[0].Nom != "a.exe" {
		t.Fatalf("bilan initial : %+v", premier)
	}
	for i := 2; i <= 5; i++ {
		ecrire("2026-12-25T09:0"+string(rune('0'+i))+":00+01:00", "b.exe")
	}
	*horloge = horloge.Add(4 * time.Minute)
	cache := c.EtatSante().Bilan
	if cache == nil || len(cache.Applications) == 0 || cache.Applications[0].Nom != "a.exe" {
		t.Fatalf("bilan doit être gardé 5 min : %+v", cache)
	}
	*horloge = horloge.Add(2 * time.Minute)
	frais := c.EtatSante().Bilan
	if frais == nil || len(frais.Applications) == 0 || frais.Applications[0].Nom != "b.exe" || len(frais.Jours) != 7 {
		t.Fatalf("bilan après 5 min doit être recalculé : %+v", frais)
	}
}

// santePanique : la lecture du réseau panique, le reste répond.
type santePanique struct{ *fausseSante }

func (santePanique) Reseau(context.Context) ([]byte, error) { panic("adresse invalide") }

func TestLot16bPaniqueUneSectionNArretePasLesAutres(t *testing.T) {
	src := nouvelleFausseSante()
	src.regler(CleImprimantes, []byte(`{"service":{"nom":"Spooler","etat":"Running"},"imprimantes":[],"travaux":[]}`), nil)
	src.regler(CleAppareils, []byte(`{"appareils":[]}`), nil)
	c, _, _, _ := nouveauSante(t, src)
	c.source = santePanique{src}
	cles := []string{CleReseau, CleImprimantes, CleAppareils}
	for passage := 1; passage <= 2; passage++ { // le 2e prouve qu'aucun verrou n'est resté pris
		c.releverSections(cles)
		etat := c.EtatSante()
		if r := etat.Reseau; r.Niveau != "inconnu" || r.Erreur == "" || r.EssaiLe.IsZero() ||
			strings.Contains(r.Erreur, "adresse invalide") {
			t.Fatalf("passage %d, réseau : %+v", passage, r.BaseSection)
		}
		if etat.Imprimantes.ReleveLe.IsZero() || etat.Appareils.ReleveLe.IsZero() {
			t.Fatalf("passage %d, sections suivantes non relevées : %+v / %+v",
				passage, etat.Imprimantes.BaseSection, etat.Appareils.BaseSection)
		}
	}
}

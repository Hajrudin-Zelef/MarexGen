package systeme

// Lot 16A : moteur « Mon PC » avec fausse source (sorties réelles du
// brief) : premier relevé sans alerte, alerte une fois par jour,
// section en échec isolée, délai dépassé, fermeture pendant un
// relevé, gardes (coffre, plein écran, batterie), réglages persistés,
// historique, place sans suivre les liens.

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

type fausseSante struct {
	*fausseSource
	mu            sync.Mutex
	sorties       map[string][]byte
	erreurs       map[string]error
	bloquer       map[string]bool // attend l'annulation du contexte
	appels        map[string]int
	pleinEcran    bool
	charge        int
	surSecteur    bool
	chargeLisible bool
}

func nouvelleFausseSante() *fausseSante {
	return &fausseSante{
		fausseSource: baseSource(),
		sorties: map[string][]byte{
			CleMaj:       []byte(`{"misesAJour":[],"redemarrageRequis":false,"redemarrageEnAttente":false}`),
			CleApplis:    []byte(wingetFrancais),
			CleSecurite:  []byte(securiteReelle),
			CleDisque:    []byte(`[{"nom":"NVMe Exemple","media":"SSD","etat":"Healthy","tailleOctets":1000,"usure":null,"usureRefusee":true}]`),
			CleBatterie:  []byte(`{"presente":true,"capaciteActuelle":18742,"capaciteOrigine":24000}`),
			ClePlantages: []byte(`{"applis":[],"systeme":[]}`),
		},
		erreurs: map[string]error{},
		bloquer: map[string]bool{},
		appels:  map[string]int{},
		charge:  80, surSecteur: true, chargeLisible: true,
	}
}

func (f *fausseSante) lire(ctx context.Context, cle string) ([]byte, error) {
	f.mu.Lock()
	f.appels[cle]++
	bloquer := f.bloquer[cle]
	sortie, err := f.sorties[cle], f.erreurs[cle]
	f.mu.Unlock()
	if bloquer {
		<-ctx.Done()
		return nil, ctx.Err()
	}
	return sortie, err
}

func (f *fausseSante) MajWindows(ctx context.Context) ([]byte, error) { return f.lire(ctx, CleMaj) }
func (f *fausseSante) ApplisWinget(ctx context.Context) ([]byte, error) {
	return f.lire(ctx, CleApplis)
}
func (f *fausseSante) Securite(ctx context.Context) ([]byte, error) { return f.lire(ctx, CleSecurite) }
func (f *fausseSante) DisquesPhysiques(ctx context.Context) ([]byte, error) {
	return f.lire(ctx, CleDisque)
}
func (f *fausseSante) Batterie(ctx context.Context) ([]byte, error) { return f.lire(ctx, CleBatterie) }
func (f *fausseSante) Plantages(ctx context.Context) ([]byte, error) {
	return f.lire(ctx, ClePlantages)
}
func (f *fausseSante) PleinEcran() (bool, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.pleinEcran, nil
}
func (f *fausseSante) BatterieCharge() (int, bool, bool) {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.charge, f.surSecteur, f.chargeLisible
}
func (f *fausseSante) regler(cle string, sortie []byte, err error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	if sortie != nil {
		f.sorties[cle] = sortie
	}
	if err != nil {
		f.erreurs[cle] = err
	} else {
		delete(f.erreurs, cle)
	}
}

func nouveauSante(t *testing.T, src *fausseSante) (*Collecteur, *bulles, *time.Time, string) {
	t.Helper()
	dossier := filepath.Join(t.TempDir(), "systeme")
	b := &bulles{}
	c := NouveauCollecteur(src, dossier, b.notifier)
	horloge := maintenantTest
	c.maintenant = func() time.Time { return horloge }
	// Place : dossiers de test vides, jamais les vrais.
	racine := t.TempDir()
	c.placeRacines = func() []racinePlace {
		return []racinePlace{{cle: "temp", nom: "Fichiers temporaires",
			chemin: racine, nettoyable: true}}
	}
	return c, b, &horloge, dossier
}

var toutesSections = []string{CleMaj, CleApplis, CleSecurite, CleDisque, CleBatterie, ClePlantages, ClePlace}

func TestPremierReleveSansAlertePuisAlerteUneFoisParJour(t *testing.T) {
	src := nouvelleFausseSante()
	// Faits anciens graves : aucun antivirus actif + écran bleu.
	src.regler(CleSecurite, []byte(`{"antivirus":[{"nom":"Kaspersky","etatBrut":262144}],
		"defender":{"actif":false,"tempsReel":false,"signaturesDate":""},
		"pareFeu":[{"nom":"Public","actif":true}]}`), nil)
	src.regler(ClePlantages, []byte(`{"applis":[],"systeme":[
		{"genre":"41","source":"Microsoft-Windows-Kernel-Power","date":"2026-12-24T08:05:00+01:00","heureArret":"","bugcheck":159}]}`), nil)
	c, b, horloge, dossier := nouveauSante(t, src)

	c.releverSections(toutesSections)
	etat := c.EtatSante()
	if etat.Niveau != "rouge" || etat.Securite.Niveau != "rouge" {
		t.Fatalf("état premier relevé : %q / %q", etat.Niveau, etat.Securite.Niveau)
	}
	if len(b.liste()) != 0 {
		t.Fatalf("premier relevé : aucune alerte attendue, eu %v", b.liste())
	}
	if len(etat.Historique) != 0 {
		t.Fatalf("premier relevé : historique vide attendu, eu %+v", etat.Historique)
	}
	brut, err := os.ReadFile(filepath.Join(dossier, "sante.json"))
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(string(brut), dossier) || strings.Contains(string(brut), "Users") {
		t.Fatal("sante.json contient un chemin personnel")
	}

	// Relevé suivant le même jour : l'état en cours (antivirus)
	// alerte, mais l'écran bleu déjà présent au 1er relevé réussi
	// des plantages n'alerte jamais (signature enregistrée).
	*horloge = horloge.Add(2 * time.Hour)
	c.releverSections([]string{CleSecurite, ClePlantages})
	alertes := b.liste()
	if len(alertes) != 1 {
		t.Fatalf("1 alerte attendue (antivirus seul), eu %v", alertes)
	}
	// Encore un relevé le même jour : rien de plus.
	*horloge = horloge.Add(time.Hour)
	c.releverSections([]string{CleSecurite, ClePlantages})
	if len(b.liste()) != 1 {
		t.Fatalf("alerte une seule fois par jour et par cause : %v", b.liste())
	}
	// Le lendemain : l'antivirus resonne (état persistant), pas
	// l'écran bleu ancien.
	*horloge = horloge.Add(24 * time.Hour)
	c.releverSections([]string{CleSecurite, ClePlantages})
	if len(b.liste()) != 2 {
		t.Fatalf("lendemain : 1 alerte de plus attendue, eu %v", b.liste())
	}
	// Un écran bleu PLUS RÉCENT alerte, lui.
	src.regler(ClePlantages, []byte(`{"applis":[],"systeme":[
		{"genre":"41","source":"Microsoft-Windows-Kernel-Power","date":"2026-12-26T09:05:00+01:00","heureArret":"","bugcheck":159},
		{"genre":"41","source":"Microsoft-Windows-Kernel-Power","date":"2026-12-24T08:05:00+01:00","heureArret":"","bugcheck":159}]}`), nil)
	*horloge = horloge.Add(time.Hour)
	c.releverSections([]string{ClePlantages})
	if len(b.liste()) != 3 {
		t.Fatalf("écran bleu nouveau : 1 alerte de plus attendue, eu %v", b.liste())
	}
}

func TestSectionEnEchecIsolee(t *testing.T) {
	src := nouvelleFausseSante()
	src.regler(CleSecurite, nil, errors.New("service de sécurité muet"))
	c, _, _, _ := nouveauSante(t, src)
	c.releverSections(toutesSections)
	etat := c.EtatSante()
	if etat.Securite.Niveau != "inconnu" || etat.Securite.Erreur == "" {
		t.Fatalf("section en échec : %+v", etat.Securite.BaseSection)
	}
	if etat.Disque.Niveau != "vert" || etat.Maj.Niveau != "vert" {
		t.Fatalf("les autres sections doivent être relevées : %+v", etat.Sections)
	}
	if strings.Contains(etat.Phrase, "Tout va bien") {
		t.Fatalf("jamais « tout va bien » avec une section illisible : %q", etat.Phrase)
	}
}

func TestDelaiDepasse(t *testing.T) {
	src := nouvelleFausseSante()
	src.bloquer[CleSecurite] = true
	c, _, _, _ := nouveauSante(t, src)
	c.delaisSante = map[string]time.Duration{CleSecurite: 50 * time.Millisecond}
	debut := time.Now()
	c.releverSections([]string{CleSecurite, CleDisque})
	if time.Since(debut) > 5*time.Second {
		t.Fatal("délai maximal non respecté")
	}
	etat := c.EtatSante()
	if etat.Securite.Niveau != "inconnu" ||
		!strings.Contains(etat.Securite.Erreur, "Délai dépassé") {
		t.Fatalf("délai dépassé mal rendu : %+v", etat.Securite.BaseSection)
	}
	if etat.Disque.Niveau != "vert" {
		t.Fatal("la section suivante doit quand même être relevée")
	}
}

func TestFermeturePendantReleve(t *testing.T) {
	src := nouvelleFausseSante()
	src.bloquer[CleMaj] = true
	c, _, _, _ := nouveauSante(t, src)
	if !c.lancerReleve([]string{CleMaj}, true) {
		t.Fatal("relevé non lancé")
	}
	// Laisser le relevé démarrer puis fermer.
	time.Sleep(50 * time.Millisecond)
	debut := time.Now()
	c.FermerSante()
	if time.Since(debut) > 3*time.Second {
		t.Fatal("fermeture trop lente pendant un relevé")
	}
	c.travauxSante.Wait()
	etat := c.EtatSante()
	if etat.EnCours {
		t.Fatal("enCours doit retomber après fermeture")
	}
	if etat.Maj.Erreur != "" {
		t.Fatalf("fermeture ≠ erreur de section : %+v", etat.Maj.BaseSection)
	}
	if c.VerifierMaintenant() {
		t.Fatal("plus de relevé après fermeture")
	}
}

func TestGardesCoffrePleinEcranBatterie(t *testing.T) {
	src := nouvelleFausseSante()
	c, _, _, _ := nouveauSante(t, src)
	if !c.peutReleverAuto() {
		t.Fatal("relevé auto attendu dans le cas normal")
	}
	src.mu.Lock()
	src.pleinEcran = true
	src.mu.Unlock()
	if c.peutReleverAuto() {
		t.Fatal("rien en plein écran")
	}
	src.mu.Lock()
	src.pleinEcran = false
	src.charge, src.surSecteur = 15, false
	src.mu.Unlock()
	if c.peutReleverAuto() {
		t.Fatal("rien sur batterie sous 20 %")
	}
	src.mu.Lock()
	src.surSecteur = true // 15 % mais sur secteur : on relève
	src.mu.Unlock()
	if !c.peutReleverAuto() {
		t.Fatal("sur secteur, la charge basse ne bloque pas")
	}
	c.Deverrouille = func() bool { return false }
	if c.peutReleverAuto() || c.VerifierMaintenant() {
		t.Fatal("coffre verrouillé : pas de relevé, même manuel")
	}
}

func TestReglagesAlertesPersistesEtToutCouper(t *testing.T) {
	src := nouvelleFausseSante()
	src.regler(CleSecurite, []byte(`{"antivirus":[],
		"defender":null,"pareFeu":[{"nom":"Public","actif":true}]}`), nil)
	c, b, horloge, dossier := nouveauSante(t, src)
	c.releverSections([]string{CleSecurite}) // premier : sans alerte

	reglages := c.ReglagesAlertes()
	if !reglages.AucunAntivirus || reglages.ToutCouper {
		t.Fatalf("défauts : %+v", reglages)
	}
	reglages.ToutCouper = true
	c.DefinirReglagesAlertes(reglages)

	// Nouveau collecteur sur le même dossier : réglages relus.
	c2 := NouveauCollecteur(src, dossier, b.notifier)
	c2.maintenant = func() time.Time { return *horloge }
	if !c2.ReglagesAlertes().ToutCouper {
		t.Fatal("réglages non persistés")
	}
	*horloge = horloge.Add(2 * time.Hour)
	c.releverSections([]string{CleSecurite})
	if len(b.liste()) != 0 {
		t.Fatalf("tout couper doit couper : %v", b.liste())
	}
	// Case par alerte : décocher seulement l'antivirus.
	reglages.ToutCouper = false
	reglages.AucunAntivirus = false
	c.DefinirReglagesAlertes(reglages)
	*horloge = horloge.Add(2 * time.Hour)
	c.releverSections([]string{CleSecurite})
	if len(b.liste()) != 0 {
		t.Fatalf("case décochée doit couper son alerte : %v", b.liste())
	}
}

func TestHistoriqueChangementsEtPurge(t *testing.T) {
	src := nouvelleFausseSante()
	c, _, horloge, _ := nouveauSante(t, src)
	c.releverSections([]string{CleSecurite}) // vert, premier
	src.regler(CleSecurite, []byte(`{"antivirus":[],
		"defender":null,"pareFeu":[{"nom":"Public","actif":true}]}`), nil)
	*horloge = horloge.Add(time.Hour)
	c.releverSections([]string{CleSecurite}) // rouge : changement
	etat := c.EtatSante()
	if len(etat.Historique) != 1 || etat.Historique[0].De != "vert" ||
		etat.Historique[0].A != "rouge" || etat.Historique[0].Section != CleSecurite {
		t.Fatalf("historique : %+v", etat.Historique)
	}
	// Même niveau au relevé suivant : pas de nouvelle ligne.
	*horloge = horloge.Add(time.Hour)
	c.releverSections([]string{CleSecurite})
	if len(c.EtatSante().Historique) != 1 {
		t.Fatal("seuls les changements d'état sont historisés")
	}
	// 31 jours plus tard, retour au vert : l'ancienne ligne est purgée.
	*horloge = horloge.AddDate(0, 0, 31)
	src.regler(CleSecurite, []byte(strings.Replace(securiteReelle,
		"2026-12-25T06:00:00", "2027-01-25T06:00:00", 1)), nil)
	c.releverSections([]string{CleSecurite})
	historique := c.EtatSante().Historique
	if len(historique) != 1 || historique[0].A != "vert" {
		t.Fatalf("purge 30 jours : %+v", historique)
	}
}

func TestRedemarrageDepuisQuandEtAlerteMajSecurite(t *testing.T) {
	src := nouvelleFausseSante()
	maj := []byte(`{"misesAJour":[
		{"titre":"Mise à jour de sécurité KB5001","type":1,"categories":["Security Updates"],"severite":"Critical","date":"","kb":["5001"]}
	],"redemarrageRequis":true,"redemarrageEnAttente":false}`)
	src.regler(CleMaj, maj, nil)
	c, b, horloge, _ := nouveauSante(t, src)
	c.releverSections([]string{CleMaj}) // premier : sans alerte
	if len(b.liste()) != 0 {
		t.Fatalf("premier relevé sans alerte : %v", b.liste())
	}
	*horloge = horloge.AddDate(0, 0, 8)
	c.releverSections([]string{CleMaj})
	etat := c.EtatSante()
	if etat.Maj.RedemarrageJours != 8 {
		t.Fatalf("redémarrage en attente depuis 8 jours, eu %d", etat.Maj.RedemarrageJours)
	}
	if len(etat.Maj.Securite) != 1 || etat.Maj.Securite[0].DepuisJours != 8 {
		t.Fatalf("première vue mémorisée : %+v", etat.Maj.Securite)
	}
	// Alertes : redémarrage ≥ 3 jours + MAJ sécurité ≥ 7 jours.
	if len(b.liste()) != 2 {
		t.Fatalf("2 alertes attendues, eu %v", b.liste())
	}
	// Redémarrage fait : la mémoire se vide.
	src.regler(CleMaj, []byte(`{"misesAJour":[],"redemarrageRequis":false,"redemarrageEnAttente":false}`), nil)
	*horloge = horloge.Add(time.Hour)
	c.releverSections([]string{CleMaj})
	if c.EtatSante().Maj.RedemarrageEnAttente {
		t.Fatal("redémarrage en attente doit se vider")
	}
}

func TestWingetAbsentDitALecran(t *testing.T) {
	src := nouvelleFausseSante()
	src.regler(CleApplis, nil, ErrWingetAbsent)
	c, _, _, _ := nouveauSante(t, src)
	c.releverSections([]string{CleApplis})
	etat := c.EtatSante()
	if etat.Applis.Etat != "winget-absent" || etat.Applis.Niveau != "inconnu" ||
		!strings.Contains(etat.Applis.Phrase, "winget est absent") {
		t.Fatalf("winget absent : %+v", etat.Applis)
	}
}

func TestVerifierMaintenantAntiSpam(t *testing.T) {
	src := nouvelleFausseSante()
	c, _, _, _ := nouveauSante(t, src)
	if !c.VerifierMaintenant() {
		t.Fatal("premier « Vérifier maintenant » refusé")
	}
	c.travauxSante.Wait()
	if c.VerifierMaintenant() {
		t.Fatal("anti-spam : second départ dans la minute refusé")
	}
}

func TestPlaceSansSuivreLesLiens(t *testing.T) {
	racine := t.TempDir()
	temp := filepath.Join(racine, "temp")
	appData := filepath.Join(racine, "appdata")
	telechargements := filepath.Join(racine, "telechargements")
	for _, d := range []string{temp, filepath.Join(appData, "Gros"), filepath.Join(appData, "Petit"), telechargements} {
		if err := os.MkdirAll(d, 0o755); err != nil {
			t.Fatal(err)
		}
	}
	ecrire := func(chemin string, taille int) {
		if err := os.WriteFile(chemin, make([]byte, taille), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	ecrire(filepath.Join(temp, "a.tmp"), 1000)
	ecrire(filepath.Join(appData, "Gros", "cache.bin"), 5000)
	ecrire(filepath.Join(appData, "Petit", "x.bin"), 100)
	ecrire(filepath.Join(telechargements, "installeur.exe"), 2000)
	// Lien vers un gros dossier : jamais suivi ni compté.
	ailleurs := filepath.Join(racine, "ailleurs")
	if err := os.MkdirAll(ailleurs, 0o755); err != nil {
		t.Fatal(err)
	}
	ecrire(filepath.Join(ailleurs, "enorme.bin"), 999999)
	if err := os.Symlink(ailleurs, filepath.Join(appData, "Lien")); err != nil {
		t.Skipf("liens symboliques indisponibles : %v", err)
	}

	src := nouvelleFausseSante()
	c, _, _, dossier := nouveauSante(t, src)
	c.placeRacines = func() []racinePlace {
		return []racinePlace{
			{cle: "temp", nom: "Fichiers temporaires", chemin: temp, nettoyable: true},
			{cle: "telechargements", nom: "Téléchargements", chemin: telechargements},
			{cle: "appdata-local", nom: `AppData\Local`, chemin: appData, top: true},
			{cle: "windows-old", nom: "Windows.old", chemin: filepath.Join(racine, "Windows.old"), nettoyable: true},
		}
	}
	c.releverSections([]string{ClePlace})
	place := c.EtatSante().Place
	if place.TotalNettoyableOctets != 1000 {
		t.Fatalf("nettoyable = %d", place.TotalNettoyableOctets)
	}
	if place.TotalATrierOctets != 2000+5100 {
		t.Fatalf("à trier = %d (lien suivi ?)", place.TotalATrierOctets)
	}
	if len(place.AppDataTop) != 2 || place.AppDataTop[0].Nom != "Gros" ||
		place.AppDataTop[0].TailleOctets != 5000 {
		t.Fatalf("top AppData : %+v", place.AppDataTop)
	}
	for _, e := range place.Elements {
		if e.Cle == "windows-old" && !e.Absent {
			t.Fatal("Windows.old absent doit être marqué absent")
		}
		if strings.Contains(e.Nom, racine) {
			t.Fatal("chemin complet dans l'état place")
		}
	}
	brut, _ := os.ReadFile(filepath.Join(dossier, "sante.json"))
	if strings.Contains(string(brut), racine) {
		t.Fatal("chemin personnel complet dans sante.json")
	}
}

// Après une réparation du Gardien : la section touchée est relue tout de
// suite, elle seule, même juste après un « Vérifier maintenant ».
func TestRelireSections(t *testing.T) {
	src := nouvelleFausseSante()
	c, _, _, _ := nouveauSante(t, src)
	lus := func(cle string) int {
		src.mu.Lock()
		defer src.mu.Unlock()
		return src.appels[cle]
	}
	c.RelireSections(CleDisque)
	c.travauxSante.Wait()
	if lus(CleDisque) != 0 {
		t.Fatal("relecture avant le premier relevé complet")
	}
	c.VerifierMaintenant()
	c.travauxSante.Wait()
	c.RelireSections(CleDisque)
	c.travauxSante.Wait()
	if lus(CleDisque) != 2 || lus(CleSecurite) != 1 {
		t.Fatalf("disque %d, sécurité %d", lus(CleDisque), lus(CleSecurite))
	}

	// Un relevé tourne déjà : la demande attend sa fin, elle n'est pas perdue.
	c.enCoursSante.Store(true)
	c.RelireSections(CleDisque, CleDisque)
	c.enCoursSante.Store(false)
	if lus(CleDisque) != 2 {
		t.Fatal("deux relevés à la fois")
	}
	c.relireEnAttente()
	c.travauxSante.Wait()
	if lus(CleDisque) != 3 || len(c.aRelire) != 0 {
		t.Fatalf("demande perdue ou doublée : %d, reste %v", lus(CleDisque), c.aRelire)
	}
}

package gardien

// Lot 16E, partie B : Appliquer/Annuler avec faux diagnostic et faux
// exécuteur compteur — aucun vrai lancement, aucune vraie bulle.

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"sync"
	"testing"
	"time"
)

type fauxMoteur struct {
	mu         sync.Mutex
	pannes     []Panne
	inconnus   []string
	pauseMaj   PauseMaj
	executions []Commande
	resultat   ResultatExec
	erreur     error
	bloquer    chan struct{}
	alertes    []string
	horloge    time.Time
	verrouille bool
	pleinEcran bool
	reglages   ReglagesGardien
}

func panneTest(id, domaine, reparationID string) Panne {
	info, _ := ReparationParID(reparationID)
	p := Panne{
		ID: id, Domaine: domaine, Gravite: "rouge",
		Titre: "Panne de test", Cause: "Cause de test.",
		Certitude: "sûre", Preuve: "Relevé de test.", Solution: "Réparer.",
		cible: Cible{Genre: "service", Service: "WlanSvc",
			Imprimante: "Imprimante de test", TravailID: 3,
			AncienEtat: map[string]string{"defaut": "Autre imprimante",
				"volume": "55", "muet": "oui"}},
	}
	if reparationID != "" {
		p.Reparation = &info
	}
	return p
}

func nouveauFauxMoteur(t *testing.T) (*Moteur, *fauxMoteur) {
	t.Helper()
	f := &fauxMoteur{
		horloge:  time.Date(2026, 1, 5, 10, 0, 0, 0, time.UTC),
		reglages: ReglagesGardien{Domaines: map[string]bool{}},
	}
	m := NouveauMoteur(t.TempDir(), Dependances{
		Executeur: func(ctx context.Context, cmd Commande) (ResultatExec, error) {
			f.mu.Lock()
			f.executions = append(f.executions, cmd)
			bloquer := f.bloquer
			f.mu.Unlock()
			if bloquer != nil {
				<-bloquer
			}
			return f.resultat, f.erreur
		},
		Alerter: func(cause, fait16B, titre, corps, cible string) bool {
			f.mu.Lock()
			defer f.mu.Unlock()
			f.alertes = append(f.alertes, cause+"|"+fait16B+"|"+cible)
			return true
		},
		Reglages:     func() ReglagesGardien { return f.reglages },
		Deverrouille: func() bool { return !f.verrouille },
		PleinEcran:   func() (bool, error) { return f.pleinEcran, nil },
		Maintenant:   func() time.Time { return f.horloge },
		Sonde: func() ReleveLeger {
			return ReleveLeger{Services: map[string]EtatServiceLeger{}, Connexion: ConnexionPresente}
		},
		DelaiVerification: 60 * time.Millisecond,
		PasVerification:   10 * time.Millisecond,
	})
	m.diagnostiquerFn = func(domaines []string) ResultatDiagnostic {
		f.mu.Lock()
		defer f.mu.Unlock()
		demandes := map[string]bool{}
		for _, d := range domaines {
			demandes[d] = true
		}
		sortie := ResultatDiagnostic{Pannes: []Panne{}, Inconnus: f.inconnus}
		for _, p := range f.pannes {
			if demandes[p.Domaine] {
				sortie.Pannes = append(sortie.Pannes, p)
			}
		}
		if demandes[DomaineMaj] {
			sortie.PauseMaj = f.pauseMaj
		}
		return sortie
	}
	return m, f
}

func (f *fauxMoteur) nbExecutions() int {
	f.mu.Lock()
	defer f.mu.Unlock()
	return len(f.executions)
}

func TestAppliquerRepareEtVerifie(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	f.pannes = []Panne{panneTest("wifi-service-arrete", "wifi", RepWifiService)}
	m.diagnostiquer(domainesComplets, false)
	// Après l'exécution, la panne disparaît (relecture).
	go func() {
		for f.nbExecutions() == 0 {
			time.Sleep(time.Millisecond)
		}
		f.mu.Lock()
		f.pannes = nil
		f.mu.Unlock()
	}()
	r := m.Appliquer("wifi-service-arrete", RepWifiService)
	if r.Resultat != ResultatRepare {
		t.Fatalf("résultat %q (%s)", r.Resultat, r.Message)
	}
	if f.nbExecutions() != 1 || f.executions[0].Genre != "admin" {
		t.Fatalf("exécutions %+v", f.executions)
	}
	// Ancien état persisté + journal + annulable à l'écran.
	if _, ok := m.lireAnciensEtats()["wifi-service-arrete"]; !ok {
		t.Fatal("ancien état non persisté")
	}
	etat := m.Etat()
	if len(etat.DernieresReparations) != 1 ||
		etat.DernieresReparations[0].Resultat != ResultatRepare ||
		!etat.DernieresReparations[0].Annulable {
		t.Fatalf("journal écran %+v", etat.DernieresReparations)
	}
}

func TestAppliquerCodeZeroMaisPanneToujoursLa(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	f.pannes = []Panne{panneTest("wifi-service-arrete", "wifi", RepWifiService)}
	m.diagnostiquer(domainesComplets, false)
	r := m.Appliquer("wifi-service-arrete", RepWifiService)
	if r.Resultat != ResultatToujours {
		t.Fatalf("résultat %q, jamais réparé sur le code de retour", r.Resultat)
	}
}

func TestAppliquerRefusUACEtDelai(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	f.pannes = []Panne{panneTest("wifi-service-arrete", "wifi", RepWifiService)}
	m.diagnostiquer(domainesComplets, false)
	f.resultat = ResultatExec{RefusUAC: true}
	f.erreur = errRefusUAC
	r := m.Appliquer("wifi-service-arrete", RepWifiService)
	if r.Resultat != ResultatRefuse {
		t.Fatalf("refus UAC : %q", r.Resultat)
	}
	if _, ok := m.lireAnciensEtats()["wifi-service-arrete"]; ok {
		t.Fatal("ancien état gardé après un refus (rien n'a changé)")
	}
	// Délai dépassé + panne toujours là = pas pu vérifier.
	m2, f2 := nouveauFauxMoteur(t)
	f2.pannes = []Panne{panneTest("wifi-service-arrete", "wifi", RepWifiService)}
	m2.diagnostiquer(domainesComplets, false)
	f2.resultat = ResultatExec{DelaiDepasse: true}
	if r := m2.Appliquer("wifi-service-arrete", RepWifiService); r.Resultat != ResultatPasVerif {
		t.Fatalf("délai : %q", r.Resultat)
	}
	// Point de restauration non prouvé = refusé, pilote non touché.
	m3, f3 := nouveauFauxMoteur(t)
	p := panneTest("pilote-appareil", "pilote", RepPiloteReinstaller)
	p.cible = Cible{InstanceID: `USB\VID_0000\1`, Classe: "Camera", PilotePresent: true}
	f3.pannes = []Panne{p}
	m3.diagnostiquer(domainesComplets, false)
	f3.resultat = ResultatExec{Code: codePointRestaur}
	r = m3.Appliquer("pilote-appareil", RepPiloteReinstaller)
	if r.Resultat != ResultatRefuse || !strings.Contains(r.Message, "restauration") {
		t.Fatalf("point restauration : %q %s", r.Resultat, r.Message)
	}
}

func TestAppliquerRienLance(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	f.pannes = []Panne{panneTest("wifi-service-arrete", "wifi", RepWifiService)}
	m.diagnostiquer(domainesComplets, false)
	cas := []struct{ panne, reparation string }{
		{"wifi-service-arrete", "inconnue"},
		{"panne-inconnue", RepWifiService},
		{"wifi-service-arrete", RepWifiRadio}, // pas la réparation de la panne
		{"", ""},
	}
	for _, c := range cas {
		if r := m.Appliquer(c.panne, c.reparation); r.Resultat != ResultatRienFait {
			t.Errorf("%+v : %q", c, r.Resultat)
		}
	}
	// Panne disparue avant le clic.
	f.mu.Lock()
	f.pannes = nil
	f.mu.Unlock()
	if r := m.Appliquer("wifi-service-arrete", RepWifiService); r.Resultat != ResultatRienFait {
		t.Errorf("panne disparue : %q", r.Resultat)
	}
	// Cible changée entre le diagnostic affiché et le clic.
	m2, f2 := nouveauFauxMoteur(t)
	f2.pannes = []Panne{panneTest("wifi-service-arrete", "wifi", RepWifiService)}
	m2.diagnostiquer(domainesComplets, false)
	f2.mu.Lock()
	f2.pannes[0].cible.Service = "AutreService"
	f2.mu.Unlock()
	if r := m2.Appliquer("wifi-service-arrete", RepWifiService); r.Resultat != ResultatRienFait {
		t.Errorf("cible changée : %q", r.Resultat)
	}
	// Coffre verrouillé.
	m3, f3 := nouveauFauxMoteur(t)
	f3.pannes = []Panne{panneTest("wifi-service-arrete", "wifi", RepWifiService)}
	m3.diagnostiquer(domainesComplets, false)
	f3.verrouille = true
	if r := m3.Appliquer("wifi-service-arrete", RepWifiService); r.Resultat != ResultatRienFait {
		t.Errorf("coffre : %q", r.Resultat)
	}
	if etat := m3.Etat(); !etat.Verrouille || len(etat.Pannes) != 0 {
		t.Errorf("état verrouillé : %+v", etat)
	}
	if f.nbExecutions()+f2.nbExecutions()+f3.nbExecutions() != 0 {
		t.Fatal("quelque chose a été lancé")
	}
}

func TestAppliquerDoubleClic(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	f.pannes = []Panne{panneTest("wifi-service-arrete", "wifi", RepWifiService)}
	m.diagnostiquer(domainesComplets, false)
	f.bloquer = make(chan struct{})
	fini := make(chan ResultatReparation, 1)
	go func() { fini <- m.Appliquer("wifi-service-arrete", RepWifiService) }()
	for f.nbExecutions() == 0 {
		time.Sleep(time.Millisecond)
	}
	if r := m.Appliquer("wifi-service-arrete", RepWifiService); r.Resultat != ResultatRienFait {
		t.Fatalf("double clic : %q", r.Resultat)
	}
	// État pendant la réparation : en cours visible.
	if etat := m.Etat(); etat.ReparationEnCours == nil ||
		etat.ReparationEnCours.PanneID != "wifi-service-arrete" {
		t.Fatalf("en cours : %+v", etat.ReparationEnCours)
	}
	f.mu.Lock()
	f.pannes = nil
	f.mu.Unlock()
	close(f.bloquer)
	if r := <-fini; r.Resultat != ResultatRepare {
		t.Fatalf("premier clic : %q", r.Resultat)
	}
	if f.nbExecutions() != 1 {
		t.Fatalf("exécutions %d", f.nbExecutions())
	}
}

func TestAnnulerApresRedemarrage(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	f.pannes = []Panne{panneTest("wifi-service-arrete", "wifi", RepWifiService)}
	m.diagnostiquer(domainesComplets, false)
	go func() {
		for f.nbExecutions() == 0 {
			time.Sleep(time.Millisecond)
		}
		f.mu.Lock()
		f.pannes = nil
		f.mu.Unlock()
	}()
	if r := m.Appliquer("wifi-service-arrete", RepWifiService); r.Resultat != ResultatRepare {
		t.Fatalf("appliquer : %q", r.Resultat)
	}
	// Nouveau moteur, même dossier = redémarrage de l'appli.
	m2 := NouveauMoteur(m.dossier, m.deps)
	m2.diagnostiquerFn = m.diagnostiquerFn
	f.mu.Lock()
	f.pannes = []Panne{panneTest("wifi-service-arrete", "wifi", RepWifiService)}
	f.mu.Unlock()
	r := m2.Annuler("wifi-service-arrete")
	if r.Resultat != ResultatAnnule {
		t.Fatalf("annuler : %q (%s)", r.Resultat, r.Message)
	}
	if _, ok := m2.lireAnciensEtats()["wifi-service-arrete"]; ok {
		t.Fatal("ancien état gardé après annulation")
	}
	if r := m2.Annuler("wifi-service-arrete"); r.Resultat != ResultatRienFait {
		t.Fatalf("double annulation : %q", r.Resultat)
	}
}

func TestSelonWindowsDirectPuisAdmin(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	f.pannes = []Panne{panneTest("imprimante-pause", "imprimante", RepImprimanteReprendre)}
	m.diagnostiquer(domainesComplets, false)
	// Direct refusé (11), puis admin OK ; panne disparaît ensuite.
	appels := 0
	m.deps.Executeur = func(ctx context.Context, cmd Commande) (ResultatExec, error) {
		f.mu.Lock()
		f.executions = append(f.executions, cmd)
		appels++
		n := appels
		if n == 2 {
			f.pannes = nil
		}
		f.mu.Unlock()
		if n == 1 {
			return ResultatExec{Code: codeAccesRefuse}, nil
		}
		return ResultatExec{Code: codeOK}, nil
	}
	r := m.Appliquer("imprimante-pause", RepImprimanteReprendre)
	if r.Resultat != ResultatRepare {
		t.Fatalf("selon Windows : %q (%s)", r.Resultat, r.Message)
	}
	if len(f.executions) != 2 || f.executions[0].Genre != "direct" ||
		f.executions[1].Genre != "admin" {
		t.Fatalf("genres %+v", f.executions)
	}
}

func TestDiagnosticEtAlerteNeReparentJamais(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	f.pannes = []Panne{panneTest("imprimante-service-arrete", "imprimante", RepImprimanteSpooler)}
	// Silence de démarrage écoulé, panne confirmée par surveillance.
	f.horloge = f.horloge.Add(10 * time.Minute)
	m.deps.Sonde = func() ReleveLeger {
		return releveService("Spooler", ServiceArrete)
	}
	m.controleLeger(false)
	m.controleLeger(false)
	if f.nbExecutions() != 0 {
		t.Fatal("la surveillance a lancé une réparation")
	}
	f.mu.Lock()
	alertes := append([]string{}, f.alertes...)
	f.mu.Unlock()
	if len(alertes) != 1 ||
		alertes[0] != "gardien:imprimante-service-arrete|sante-imprimante-service|gardien:imprimante-service-arrete" {
		t.Fatalf("alertes %v", alertes)
	}
	// Chercher (manuel) : pas de bulle, pas de réparation.
	m.Chercher()
	time.Sleep(50 * time.Millisecond)
	if f.nbExecutions() != 0 {
		t.Fatal("Chercher a lancé une réparation")
	}
}

func TestAlertesPleinEcranReglagesInfo(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	info := panneTest("son-muet", "son", RepSonMuetVolume)
	info.Gravite = "info"
	f.pannes = []Panne{
		panneTest("wifi-service-arrete", "wifi", RepWifiService), info,
	}
	f.horloge = f.horloge.Add(10 * time.Minute)
	f.pleinEcran = true
	m.diagnostiquer([]string{"wifi", "son"}, true)
	f.mu.Lock()
	n := len(f.alertes)
	f.mu.Unlock()
	if n != 0 {
		t.Fatalf("alerte en plein écran : %d", n)
	}
	// Fin du plein écran : l'alerte en attente part, pas celle « info ».
	f.pleinEcran = false
	m.essayerAlertes()
	f.mu.Lock()
	alertes := append([]string{}, f.alertes...)
	f.mu.Unlock()
	if len(alertes) != 1 || !strings.HasPrefix(alertes[0], "gardien:wifi-service-arrete") {
		t.Fatalf("alertes %v", alertes)
	}
	// Case du domaine décochée : jetée. Tout couper : jetée aussi.
	m2, f2 := nouveauFauxMoteur(t)
	f2.pannes = []Panne{panneTest("wifi-service-arrete", "wifi", RepWifiService)}
	f2.horloge = f2.horloge.Add(10 * time.Minute)
	f2.reglages.Domaines["wifi"] = false
	m2.diagnostiquer([]string{"wifi"}, true)
	f2.reglages = ReglagesGardien{ToutCouper: true, Domaines: map[string]bool{}}
	m2.mettreAlertesEnAttente(f2.pannes)
	m2.essayerAlertes()
	f2.mu.Lock()
	defer f2.mu.Unlock()
	if len(f2.alertes) != 0 {
		t.Fatalf("alertes malgré réglages : %v", f2.alertes)
	}
}

func TestRappelPauseMajUneSeuleFois(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	f.pauseMaj = PauseMaj{Connue: true, Active: true,
		Fin: f.horloge.Add(48 * time.Hour), Phrase: "Pause active."}
	f.horloge = f.horloge.Add(10 * time.Minute)
	m.diagnostiquer([]string{DomaineMaj}, false)
	// Phrase de sécurité ajoutée dans l'état.
	if !strings.Contains(m.Etat().PauseMaj.Phrase, "sécurité") {
		t.Fatalf("phrase pause : %q", m.Etat().PauseMaj.Phrase)
	}
	m.diagnostiquer([]string{DomaineMaj}, false)
	// Nouveau moteur même dossier : pas de second rappel.
	m2 := NouveauMoteur(m.dossier, m.deps)
	m2.diagnostiquerFn = m.diagnostiquerFn
	m2.diagnostiquer([]string{DomaineMaj}, false)
	f.mu.Lock()
	defer f.mu.Unlock()
	rappels := 0
	for _, a := range f.alertes {
		if strings.HasPrefix(a, "gardien-pause-maj") {
			rappels++
		}
	}
	if rappels != 1 {
		t.Fatalf("rappels %d (%v)", rappels, f.alertes)
	}
}

func TestJournalBorneEtSansDonneesPerso(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	p := panneTest("imprimante-pause", "imprimante", RepImprimanteReprendre)
	p.cible.Imprimante = "Imprimante du bureau de test"
	f.pannes = []Panne{p}
	m.diagnostiquer(domainesComplets, false)
	for i := 0; i < 205; i++ {
		m.journaliser("imprimante-pause", p.Titre, RepImprimanteReprendre, ResultatRepare)
	}
	brut, err := os.ReadFile(filepath.Join(m.dossier, "journal.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	if lignes := strings.Count(string(brut), "\n"); lignes != journalMaxLignes {
		t.Fatalf("journal %d lignes", lignes)
	}
	pannes, err := os.ReadFile(filepath.Join(m.dossier, "pannes.json"))
	if err != nil {
		t.Fatal(err)
	}
	// Aucune donnée personnelle : ni cible, ni IP, ni MAC, ni chemin.
	interdits := []*regexp.Regexp{
		regexp.MustCompile(`\b\d{1,3}(\.\d{1,3}){3}\b`),
		regexp.MustCompile(`(?i)\b([0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b`),
		regexp.MustCompile(`[A-Za-z]:\\`),
	}
	for nom, contenu := range map[string][]byte{"journal": brut, "pannes": pannes} {
		for _, re := range interdits {
			if re.Match(contenu) {
				t.Errorf("%s contient %s", nom, re)
			}
		}
		if strings.Contains(string(contenu), "Imprimante du bureau") {
			t.Errorf("%s contient la cible", nom)
		}
	}
	// pannes.json est un JSON valide avec les pannes.
	var fichier fichierPannes
	if json.Unmarshal(pannes, &fichier) != nil || len(fichier.Pannes) != 1 {
		t.Fatalf("pannes.json %+v", fichier)
	}
}

func TestEtatListesNonNulles(t *testing.T) {
	m, _ := nouveauFauxMoteur(t)
	brut, _ := json.Marshal(m.Etat())
	for _, morceau := range []string{`"pannes":[]`, `"inconnus":[]`, `"dernieresReparations":[]`} {
		if !strings.Contains(string(brut), morceau) {
			t.Errorf("état sans %s : %s", morceau, brut)
		}
	}
	if r := m.PanneParID("inconnue"); r.Trouvee {
		t.Error("panne inconnue trouvée")
	}
}

// Mon PC doit suivre la réparation : le domaine touché est annoncé après
// une action, jamais quand Windows a refusé ni quand rien n'est parti.
func TestApresActionAnnonceLeDomaine(t *testing.T) {
	m, f := nouveauFauxMoteur(t)
	var domaines []string
	m.deps.ApresAction = func(domaine string) { domaines = append(domaines, domaine) }
	f.pannes = []Panne{panneTest("wifi-service-arrete", "wifi", RepWifiService)}
	m.diagnostiquer(domainesComplets, false)

	m.Appliquer("panne-inconnue", RepWifiService)
	f.resultat = ResultatExec{RefusUAC: true}
	if r := m.Appliquer("wifi-service-arrete", RepWifiService); r.Resultat != ResultatRefuse {
		t.Fatalf("résultat %q", r.Resultat)
	}
	if len(domaines) != 0 {
		t.Fatalf("annonce sans changement : %v", domaines)
	}
	f.resultat = ResultatExec{}
	m.Appliquer("wifi-service-arrete", RepWifiService)
	if r := m.Annuler("wifi-service-arrete"); r.Resultat != ResultatAnnule {
		t.Fatalf("annulation %q", r.Resultat)
	}
	if len(domaines) != 2 || domaines[0] != DomaineWifi || domaines[1] != DomaineWifi {
		t.Fatalf("domaines %v", domaines)
	}
}

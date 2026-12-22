package systeme

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

// fausseSource : réponses réglables, compteurs d'appels.
type fausseSource struct {
	mu        sync.Mutex
	procs     []ProcessusBrut
	services  []Service
	disques   []Disque
	demarrage []ProgrammeDemarrage
	errDem    error
	errProcs  error
	fenetres  []Fenetre
	memoire   Memoire
	inactif   uint64
	total     uint64
	paniquer  bool
}

func (f *fausseSource) Processus() ([]ProcessusBrut, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	if f.paniquer {
		panic("boum")
	}
	return append([]ProcessusBrut(nil), f.procs...), f.errProcs
}
func (f *fausseSource) Services() ([]Service, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	return append([]Service(nil), f.services...), nil
}
func (f *fausseSource) Disques() ([]Disque, error) { return f.disques, nil }
func (f *fausseSource) Demarrage() ([]ProgrammeDemarrage, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	return append([]ProgrammeDemarrage(nil), f.demarrage...), f.errDem
}
func (f *fausseSource) Applications() ([]Application, error) {
	return []Application{{Nom: "Bloc-notes++", Version: "8.6"}}, nil
}
func (f *fausseSource) FichiersRecents(n int) ([]FichierRecent, error) {
	return []FichierRecent{{Nom: "devis été.docx"}}, nil
}
func (f *fausseSource) Fenetres() ([]Fenetre, error) { return f.fenetres, nil }
func (f *fausseSource) Machine() (Machine, error) {
	return Machine{Nom: "PC-KOFFI", Windows: "Windows 11"}, nil
}
func (f *fausseSource) Memoire() (Memoire, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.memoire, nil
}
func (f *fausseSource) TempsSysteme() (uint64, uint64, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.inactif, f.total, nil
}
func (f *fausseSource) NombreCPU() int { return 4 }

type bulles struct {
	mu     sync.Mutex
	titres []string
}

func (b *bulles) notifier(titre, corps string) {
	b.mu.Lock()
	b.titres = append(b.titres, titre+" — "+corps)
	b.mu.Unlock()
}

func (b *bulles) liste() []string {
	b.mu.Lock()
	defer b.mu.Unlock()
	return append([]string(nil), b.titres...)
}

func nouveau(t *testing.T, src *fausseSource) (*Collecteur, *bulles, *time.Time, string) {
	t.Helper()
	dossier := filepath.Join(t.TempDir(), "systeme")
	b := &bulles{}
	c := NouveauCollecteur(src, dossier, b.notifier)
	horloge := time.Date(2026, 12, 22, 9, 0, 0, 0, time.Local)
	c.maintenant = func() time.Time { return horloge }
	return c, b, &horloge, dossier
}

func baseSource() *fausseSource {
	return &fausseSource{memoire: Memoire{TotaleOctets: 16 << 30, LibreOctets: 8 << 30}}
}

func TestInstantaneRegroupeEtCalculeLeCPU(t *testing.T) {
	src := baseSource()
	src.procs = []ProcessusBrut{
		{PID: 10, Nom: "chrome.exe", MemoireOctets: 300 << 20, TempsCPU: 0, TempsCPUValide: true},
		{PID: 11, Nom: "chrome.exe", MemoireOctets: 200 << 20, TempsCPU: 0, TempsCPUValide: true},
		{PID: 12, Nom: "Code.exe", MemoireOctets: 100 << 20, TempsCPU: 0, TempsCPUValide: true},
		{PID: 13, Nom: "protege.exe", MemoireOctets: 0, TempsCPUValide: false},
	}
	c, _, horloge, dossier := nouveau(t, src)
	inst := c.Instantane()
	if len(inst.TopMemoire) == 0 || inst.TopMemoire[0].Nom != "chrome.exe" ||
		inst.TopMemoire[0].Instances != 2 || inst.TopMemoire[0].MemoireMo != 500 {
		t.Fatalf("top mémoire = %+v", inst.TopMemoire)
	}
	if inst.TopCPU[0].CPUPourcent != 0 {
		t.Fatalf("1er instantané : CPU doit être 0, eu %+v", inst.TopCPU)
	}
	// 5 min plus tard : Code.exe a consommé 60 s de CPU sur 4 cœurs.
	*horloge = horloge.Add(5 * time.Minute)
	src.mu.Lock()
	src.procs[2].TempsCPU = uint64(60 * time.Second / 100)
	src.mu.Unlock()
	inst = c.Instantane()
	if inst.TopCPU[0].Nom != "Code.exe" || inst.TopCPU[0].CPUPourcent != 5 {
		t.Fatalf("top CPU = %+v (attendu Code.exe 5 %%)", inst.TopCPU)
	}
	brut, err := os.ReadFile(filepath.Join(dossier, "instantane.json"))
	if err != nil {
		t.Fatal(err)
	}
	var relu Instantane
	if err := json.Unmarshal(brut, &relu); err != nil {
		t.Fatal(err)
	}
	if relu.Machine.Nom != "PC-KOFFI" || relu.Machine.RAMLibrePourc != 50 || relu.Recents[0].Nom != "devis été.docx" {
		t.Fatalf("instantane.json relu = %+v", relu.Machine)
	}
	if _, err := os.Stat(filepath.Join(dossier, "instantane.json.tmp")); !os.IsNotExist(err) {
		t.Fatal("le .tmp doit avoir été renommé")
	}
}

func TestInstantaneSectionEnEchecEcriteSansBloquerLesAutres(t *testing.T) {
	src := baseSource()
	src.errProcs = errors.New("accès refusé")
	c, _, _, _ := nouveau(t, src)
	inst := c.Instantane()
	if inst.Erreurs["processus"] != "accès refusé" {
		t.Fatalf("erreurs = %v", inst.Erreurs)
	}
	if inst.Machine.Nom != "PC-KOFFI" || len(inst.Applis) != 1 {
		t.Fatal("les autres sections doivent être remplies")
	}
}

func TestTopLimiteA15(t *testing.T) {
	src := baseSource()
	for i := 0; i < 40; i++ {
		src.procs = append(src.procs, ProcessusBrut{PID: uint32(100 + i), Nom: fmt.Sprintf("p%02d.exe", i), MemoireOctets: uint64(i) << 20})
	}
	c, _, _, _ := nouveau(t, src)
	inst := c.Instantane()
	if len(inst.TopMemoire) != TailleTop || len(inst.TopCPU) != TailleTop {
		t.Fatalf("tops : %d / %d", len(inst.TopMemoire), len(inst.TopCPU))
	}
	if inst.TopMemoire[0].MemoireMo != 39 {
		t.Fatalf("tri mémoire : %+v", inst.TopMemoire[0])
	}
}

func TestEchantillonEcritActiviteEtAlerteCPUApres5Minutes(t *testing.T) {
	src := baseSource()
	src.fenetres = []Fenetre{{Titre: "Autre"}, {Titre: "Devis.xlsx - Excel", Processus: "EXCEL.EXE", PremierPlan: true}}
	c, b, horloge, dossier := nouveau(t, src)
	c.Echantillon() // référence
	for i := 1; i <= 6; i++ {
		*horloge = horloge.Add(time.Minute)
		src.mu.Lock()
		src.total += 1000
		src.inactif += 100 // 90 % de charge
		src.mu.Unlock()
		a := c.Echantillon()
		if a.CPUPourcent != 90 || a.Titre != "Devis.xlsx - Excel" || a.RAMLibrePourc != 50 {
			t.Fatalf("échantillon %d = %+v", i, a)
		}
		alertes := len(b.liste())
		if i < EchantillonsCPU && alertes != 0 {
			t.Fatalf("alerte CPU trop tôt (échantillon %d)", i)
		}
		if i >= EchantillonsCPU && alertes != 1 {
			t.Fatalf("échantillon %d : %d alertes, attendu exactement 1 (une par jour)", i, alertes)
		}
	}
	brut, err := os.ReadFile(filepath.Join(dossier, "activite", "2026-12-22.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	if n := strings.Count(string(brut), "\n"); n != 7 {
		t.Fatalf("%d lignes d'activité, attendu 7", n)
	}
	// Le lendemain, la même cause peut ré-alerter.
	*horloge = horloge.Add(24 * time.Hour)
	src.mu.Lock()
	src.total += 1000
	src.inactif += 100
	src.mu.Unlock()
	c.Echantillon()
	if len(b.liste()) != 2 {
		t.Fatalf("nouveau jour : %v", b.liste())
	}
}

func TestCPUSousLeSeuilRemetLeCompteurAZero(t *testing.T) {
	src := baseSource()
	c, b, horloge, _ := nouveau(t, src)
	c.Echantillon()
	charges := []uint64{900, 900, 900, 900, 100, 900, 900, 900, 900}
	for _, occupe := range charges {
		*horloge = horloge.Add(time.Minute)
		src.mu.Lock()
		src.total += 1000
		src.inactif += 1000 - occupe
		src.mu.Unlock()
		c.Echantillon()
	}
	if len(b.liste()) != 0 {
		t.Fatalf("pas 5 échantillons d'affilée : aucune alerte attendue, eu %v", b.liste())
	}
}

func TestAlerteRAM(t *testing.T) {
	src := baseSource()
	src.memoire = Memoire{TotaleOctets: 100, LibreOctets: 5}
	c, b, _, _ := nouveau(t, src)
	c.Echantillon()
	c.Echantillon()
	if l := b.liste(); len(l) != 1 || !strings.Contains(l[0], "5,0 %") {
		t.Fatalf("bulles = %v", l)
	}
}

func TestAlertesPersisteesApresRedemarrage(t *testing.T) {
	src := baseSource()
	src.disques = []Disque{{Lecteur: "C:", TotalGo: 100, LibreGo: 5, LibrePourc: 5}, {Lecteur: "D:", TotalGo: 100, LibreGo: 50, LibrePourc: 50}}
	c, b, horloge, dossier := nouveau(t, src)
	c.Instantane()
	if l := b.liste(); len(l) != 1 || !strings.Contains(l[0], "Disque C:") {
		t.Fatalf("bulles = %v", l)
	}
	// Redémarrage de l'app le même jour : pas de seconde bulle.
	b2 := &bulles{}
	c2 := NouveauCollecteur(src, dossier, b2.notifier)
	c2.maintenant = func() time.Time { return *horloge }
	c2.Instantane()
	if len(b2.liste()) != 0 {
		t.Fatalf("même jour après redémarrage : %v", b2.liste())
	}
	// 9 jours plus tard : les vieilles alertes sont purgées du fichier.
	*horloge = horloge.Add(9 * 24 * time.Hour)
	src.disques = nil
	b3 := &bulles{}
	c3 := NouveauCollecteur(src, dossier, b3.notifier)
	c3.maintenant = func() time.Time { return *horloge }
	c3.chargerAlertes(*horloge)
	brut, _ := os.ReadFile(filepath.Join(dossier, "alertes.jsonl"))
	if len(strings.TrimSpace(string(brut))) != 0 {
		t.Fatalf("alertes de plus de 7 jours non purgées : %q", brut)
	}
}

func TestServiceAlerteSeulementSiVuEnCours(t *testing.T) {
	src := baseSource()
	src.services = []Service{
		{Nom: "Spooler", Affichage: "Spouleur d'impression", Etat: "en cours", Demarrage: "auto"},
		{Nom: "sppsvc", Etat: "arrêté", Demarrage: "auto"}, // arrêté normalement
		{Nom: "Manuel", Etat: "en cours", Demarrage: "manuel"},
	}
	c, b, _, _ := nouveau(t, src)
	c.Instantane()
	if len(b.liste()) != 0 {
		t.Fatalf("aucun service ne s'est arrêté : %v", b.liste())
	}
	src.mu.Lock()
	src.services[0].Etat = "arrêté"
	src.services[2].Etat = "arrêté"
	src.mu.Unlock()
	c.Instantane()
	if l := b.liste(); len(l) != 1 || !strings.Contains(l[0], "Spouleur d'impression") {
		t.Fatalf("bulles = %v", l)
	}
}

func TestNouveauProgrammeAuDemarrage(t *testing.T) {
	src := baseSource()
	src.demarrage = []ProgrammeDemarrage{{Nom: "OneDrive", Source: `HKCU\Run`}}
	c, b, _, dossier := nouveau(t, src)
	c.Instantane() // référence, sans alerte
	if len(b.liste()) != 0 {
		t.Fatalf("premier passage : %v", b.liste())
	}
	src.mu.Lock()
	src.demarrage = append(src.demarrage,
		ProgrammeDemarrage{Nom: "MarexGen", Source: `HKCU\Run`},
		ProgrammeDemarrage{Nom: "Inconnu", Source: `HKLM\Run`})
	src.mu.Unlock()
	c.Instantane()
	if l := b.liste(); len(l) != 1 || !strings.Contains(l[0], "Inconnu") {
		t.Fatalf("bulles = %v", l)
	}
	// Lecture en échec : la référence n'est pas écrasée.
	avant, _ := os.ReadFile(filepath.Join(dossier, "demarrage-connu.json"))
	src.mu.Lock()
	src.errDem = errors.New("clé illisible")
	src.demarrage = nil
	src.mu.Unlock()
	inst := c.Instantane()
	apres, _ := os.ReadFile(filepath.Join(dossier, "demarrage-connu.json"))
	if string(avant) != string(apres) || inst.Erreurs["demarrage"] == "" {
		t.Fatal("une lecture en échec ne doit pas changer la référence")
	}
}

func TestReferenceDemarrageIllisibleRefaiteSansAlerte(t *testing.T) {
	src := baseSource()
	src.demarrage = []ProgrammeDemarrage{{Nom: "X", Source: "HKCU\\Run"}}
	c, b, _, dossier := nouveau(t, src)
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dossier, "demarrage-connu.json"), []byte("{pas du json"), 0o644); err != nil {
		t.Fatal(err)
	}
	c.Instantane()
	if len(b.liste()) != 0 {
		t.Fatalf("référence corrompue : refaite sans alerte, eu %v", b.liste())
	}
}

func TestPurgeActiviteDePlusDe7Jours(t *testing.T) {
	src := baseSource()
	c, _, _, dossier := nouveau(t, src)
	act := filepath.Join(dossier, "activite")
	if err := os.MkdirAll(act, 0o755); err != nil {
		t.Fatal(err)
	}
	for _, j := range []string{"2026-12-10", "2026-12-14", "2026-12-15", "2026-12-21"} {
		if err := os.WriteFile(filepath.Join(act, j+".jsonl"), []byte("{}\n"), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	c.Echantillon()
	entrees, _ := os.ReadDir(act)
	var noms []string
	for _, e := range entrees {
		noms = append(noms, e.Name())
	}
	if strings.Join(noms, ",") != "2026-12-15.jsonl,2026-12-21.jsonl,2026-12-22.jsonl" {
		t.Fatalf("fichiers restants : %v", noms)
	}
}

func TestBoucleSarreteEtSurvitAUnePanique(t *testing.T) {
	src := baseSource()
	src.paniquer = true
	dossier := filepath.Join(t.TempDir(), "systeme")
	c := NouveauCollecteur(src, dossier, nil)
	c.delaiPremiere = time.Millisecond
	c.intervalleActivite = 5 * time.Millisecond
	c.intervalleInstantane = 5 * time.Millisecond
	stop := make(chan struct{})
	fini := make(chan struct{})
	go func() {
		c.boucle(stop)
		close(fini)
	}()
	time.Sleep(60 * time.Millisecond)
	close(stop)
	select {
	case <-fini:
	case <-time.After(2 * time.Second):
		t.Fatal("la boucle ne s'arrête pas")
	}
	if _, err := os.Stat(filepath.Join(dossier, "activite")); err != nil {
		t.Fatal("l'activité doit continuer malgré la panique de l'instantané")
	}
}

func TestDureeEtNombre(t *testing.T) {
	cas := map[time.Duration]string{
		12 * time.Minute:                 "12 min",
		2*time.Hour + 15*time.Minute:     "2 h 15 min",
		(3*24+4)*time.Hour + time.Minute: "3 j 4 h",
		-time.Second:                     "0 min",
	}
	for d, voulu := range cas {
		if got := dureeLisible(d); got != voulu {
			t.Errorf("dureeLisible(%v) = %q, voulu %q", d, got, voulu)
		}
	}
	if nombre(4.25) != "4,3" && nombre(4.25) != "4,2" {
		t.Errorf("nombre = %q", nombre(4.25))
	}
}

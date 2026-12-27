package main

// Lot 18-4 A : surveillance agenda + ntfy (tests du brief 4, 5, 7, 8).
// Le moteur ne lit que des fichiers : IA coupée et coffre verrouillé,
// les alertes partent quand même.

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"
)

func ecrireAgenda(t *testing.T, dossier string, elements []map[string]any) {
	t.Helper()
	if err := os.MkdirAll(filepath.Join(dossier, "agenda"), 0o755); err != nil {
		t.Fatal(err)
	}
	brut, _ := json.Marshal(map[string]any{"version": 1, "elements": elements})
	if err := os.WriteFile(filepath.Join(dossier, "agenda", "agenda.json"),
		brut, 0o644); err != nil {
		t.Fatal(err)
	}
}

func elementTest(id, titre, debut string) map[string]any {
	return map[string]any{
		"id": id, "genre": "rendez-vous", "titre": titre, "debut": debut,
		"duree_minutes": 60, "statut": "a_faire",
		"rappels": []map[string]any{{"minutes": 60}},
	}
}

func TestAgendaManquesGroupesEtHorloge(t *testing.T) {
	dossier := t.TempDir()
	// PC éteint 3 jours : trois alertes manquées, un seul message.
	ecrireAgenda(t, dossier, []map[string]any{
		elementTest("e1", "Visite un", "2027-01-02T10:00:00+01:00"),
		elementTest("e2", "Visite deux", "2027-01-03T10:00:00+01:00"),
		elementTest("e3", "Visite trois", "2027-01-04T10:00:00+01:00"),
	})
	notif := &notifieurFactice{}
	s := nouveauSurveillantRappels(dossier, notif.Notifier, nil)
	horloge := time.Date(2027, 1, 5, 8, 0, 0, 0, time.UTC)
	s.debut = horloge
	s.maintenant = func() time.Time { return horloge }
	alertes := s.verifierAgenda()
	if len(alertes) != 3 {
		t.Fatalf("alertes manquées : %+v", alertes)
	}
	if notif.nb() != 1 || !strings.Contains(notif.bulles[0][0], "3 alertes manquées") {
		t.Fatalf("un seul message groupé attendu : %v", notif.bulles)
	}
	// Horloge reculée puis avancée : pas de doublon.
	horloge = horloge.Add(-48 * time.Hour)
	if got := s.verifierAgenda(); len(got) != 0 {
		t.Fatalf("horloge reculée : %+v", got)
	}
	horloge = horloge.Add(96 * time.Hour)
	if got := s.verifierAgenda(); len(got) != 0 || notif.nb() != 1 {
		t.Fatalf("horloge avancée, doublon : %+v / %v", got, notif.bulles)
	}
	// Redémarrage : faits persistés, rien ne repart.
	s2 := nouveauSurveillantRappels(dossier, notif.Notifier, nil)
	s2.maintenant = func() time.Time { return horloge }
	if got := s2.verifierAgenda(); len(got) != 0 {
		t.Fatalf("redémarrage : %+v", got)
	}
}

func TestAgendaSilenceSaufImportant(t *testing.T) {
	dossier := t.TempDir()
	normal := elementTest("e1", "Visite normale", "2027-01-05T10:00:00+01:00")
	important := elementTest("e2", "Visite importante", "2027-01-05T10:00:00+01:00")
	important["important"] = true
	ecrireAgenda(t, dossier, []map[string]any{normal, important})
	notif := &notifieurFactice{}
	s := nouveauSurveillantRappels(dossier, notif.Notifier, nil)
	horloge := time.Date(2027, 1, 5, 9, 0, 0, 0, time.UTC) // 10 h à +01
	s.maintenant = func() time.Time { return horloge }
	s.silence = func(time.Time) bool { return true }
	alertes := s.verifierAgenda()
	if len(alertes) != 1 || alertes[0].ElementID != "e2" {
		t.Fatalf("silence : seule l'importante passe, %+v", alertes)
	}
	s.silence = func(time.Time) bool { return false }
	alertes = s.verifierAgenda()
	if len(alertes) != 1 || alertes[0].ElementID != "e1" {
		t.Fatalf("après le silence, l'alerte n'est pas perdue : %+v", alertes)
	}
}

func TestAgendaReporterEtFait(t *testing.T) {
	dossier := t.TempDir()
	echeance := elementTest("e1", "Rendre le rapport", "2027-01-05T09:00:00+01:00")
	echeance["genre"] = "echeance"
	echeance["rappels"] = []map[string]any{{"minutes": 0}}
	ecrireAgenda(t, dossier, []map[string]any{echeance})
	s := nouveauSurveillantRappels(dossier, nil, nil)
	horloge := &horlogeTest{t: time.Date(2027, 1, 5, 8, 1, 0, 0, time.UTC)}
	s.maintenant = horloge.lire
	alertes := s.verifierAgenda()
	if len(alertes) != 1 || !alertes[0].EnRetard {
		t.Fatalf("échéance due : %+v", alertes)
	}
	s.actionAlerte(alertes[0].ID, "reporter-60")
	horloge.mettre(horloge.lire().Add(30 * time.Minute))
	if got := s.verifierAgenda(); len(got) != 0 {
		t.Fatalf("reportée, pas encore : %+v", got)
	}
	horloge.mettre(horloge.lire().Add(31 * time.Minute))
	alertes = s.verifierAgenda()
	if len(alertes) != 1 {
		t.Fatalf("report écoulé, elle revient : %+v", alertes)
	}
	s.actionAlerte(alertes[0].ID, "fait")
	brut, _ := os.ReadFile(filepath.Join(dossier, "agenda", "agenda.json"))
	if !strings.Contains(string(brut), `"statut": "fait"`) &&
		!strings.Contains(string(brut), `"statut":"fait"`) {
		t.Fatalf("échéance marquée faite dans agenda.json : %s", brut)
	}
	if got := s.verifierAgenda(); len(got) != 0 {
		t.Fatalf("faite, plus d'alerte : %+v", got)
	}
}

func TestDevisExpirePuisAccepteGo(t *testing.T) {
	dossier := t.TempDir()
	dossierDevis := filepath.Join(dossier, "documents", "devis", "2026")
	os.MkdirAll(dossierDevis, 0o755)
	os.WriteFile(filepath.Join(dossierDevis, "devis-1.json"), []byte(`{
		"type":"devis","numero":"DV2026-001","numero_base":"DV2026-001",
		"version_doc":1,"donnees":{"date":"2026-12-20","validite_jours":10}}`),
		0o644)
	s := nouveauSurveillantRappels(dossier, nil, nil)
	maintenant := time.Date(2027, 1, 4, 8, 0, 0, 0, time.UTC)
	alertes, _ := s.alertesCalculees(maintenant)
	trouve := false
	for _, a := range alertes {
		if a.Source == "devis" {
			trouve = true
		}
	}
	if !trouve {
		t.Fatalf("devis expiré : alerte attendue, %+v", alertes)
	}
	os.MkdirAll(filepath.Join(dossier, "suivi"), 0o755)
	os.WriteFile(filepath.Join(dossier, "suivi", "suivi.json"), []byte(`{
		"travaux":[{"id":"t1","date":"2027-01-04","statut":"En cours",
		"travail":"Travaux","numero_devis":"DV2026-001"}],
		"certifications":[]}`), 0o644)
	// Cache auto : forcer la relecture (le suivi a changé de taille).
	s.etatAgenda().cacheAutoCle = ""
	alertes, _ = s.alertesCalculees(maintenant)
	for _, a := range alertes {
		if a.Source == "devis" {
			t.Fatalf("devis accepté : l'alerte doit disparaître, %+v", a)
		}
	}
}

// faux serveur ntfy : note requêtes, jeton attendu, annulation possible ou non.
type fauxNtfy struct {
	mu           sync.Mutex
	requetes     []string
	jetonAttendu string
	saitAnnuler  bool
	redirige     bool
}

func (f *fauxNtfy) serveur(t *testing.T) *httptest.Server {
	t.Helper()
	return httptest.NewServer(http.HandlerFunc(
		func(w http.ResponseWriter, r *http.Request) {
			f.mu.Lock()
			f.requetes = append(f.requetes, r.Method+" "+r.URL.Path+
				" At="+r.Header.Get("At")+
				" Seq="+r.Header.Get("X-Sequence-ID"))
			f.mu.Unlock()
			if f.redirige {
				http.Redirect(w, r, "https://ailleurs.exemple/canal",
					http.StatusFound)
				return
			}
			if f.jetonAttendu != "" &&
				r.Header.Get("Authorization") != "Bearer "+f.jetonAttendu {
				w.WriteHeader(http.StatusUnauthorized)
				return
			}
			if r.Method == http.MethodDelete && !f.saitAnnuler {
				w.WriteHeader(http.StatusNotFound)
				return
			}
			w.WriteHeader(http.StatusOK)
		}))
}

func TestNtfyTesterBonMauvaisJetonEtAnnulation(t *testing.T) {
	faux := &fauxNtfy{jetonAttendu: "jeton-secret-123", saitAnnuler: true}
	serveur := faux.serveur(t)
	defer serveur.Close()
	reglages := reglagesAlertesDefaut()
	reglages.NtfyServeur = serveur.URL // http local : autorisé
	reglages.NtfyCanal = "canal-long-imprevisible"
	programmation, err := testerNtfy(context.Background(), reglages,
		"jeton-secret-123", nil)
	if err != nil || !programmation {
		t.Fatalf("tester bon jeton : prog=%v err=%v", programmation, err)
	}
	if _, err := testerNtfy(context.Background(), reglages,
		"mauvais", nil); err == nil {
		t.Fatal("mauvais jeton : erreur attendue")
	}
	faux.saitAnnuler = false
	programmation, err = testerNtfy(context.Background(), reglages,
		"jeton-secret-123", nil)
	if err != nil || programmation {
		t.Fatalf("serveur qui ne sait pas annuler : prog=%v err=%v",
			programmation, err)
	}
}

func TestNtfyRedirectionRefuseeEtHttpsExige(t *testing.T) {
	faux := &fauxNtfy{redirige: true, saitAnnuler: true}
	serveur := faux.serveur(t)
	defer serveur.Close()
	reglages := reglagesAlertesDefaut()
	reglages.NtfyServeur = serveur.URL
	reglages.NtfyCanal = "canal-long-imprevisible"
	if _, err := testerNtfy(context.Background(), reglages, "", nil); err == nil {
		t.Fatal("redirection vers un autre serveur : refus attendu")
	}
	if _, err := validerServeurNtfy("http://ntfy.exemple.fr",
		"canal-long-imprevisible"); err == nil {
		t.Fatal("HTTP hors réseau local : refus attendu")
	}
	if _, err := validerServeurNtfy("http://192.168.1.20:8080",
		"canal-long-imprevisible"); err != nil {
		t.Fatalf("HTTP réseau local autorisé : %v", err)
	}
	// Canal facile à deviner sans jeton : avertissement.
	reglages.NtfyActif = true
	reglages.NtfyCanal = "court"
	if avertissementCanal(reglages, false) == "" {
		t.Fatal("avertissement canal court attendu")
	}
	if avertissementCanal(reglages, true) != "" {
		t.Fatal("avec jeton, pas d'avertissement")
	}
}

func TestNtfyProgrammationDeplacementAnnulation(t *testing.T) {
	faux := &fauxNtfy{saitAnnuler: true}
	serveur := faux.serveur(t)
	defer serveur.Close()
	dossier := t.TempDir()
	reglages := reglagesAlertesDefaut()
	reglages.NtfyActif = true
	reglages.NtfyServeur = serveur.URL
	reglages.NtfyCanal = "canal-long-imprevisible"
	reglages.ProgrammationOK = true
	if err := ecrireReglagesAlertes(dossier, reglages); err != nil {
		t.Fatal(err)
	}
	s := nouveauSurveillantRappels(dossier, nil, nil)
	maintenant := time.Date(2027, 1, 5, 8, 0, 0, 0, time.UTC)
	s.maintenant = func() time.Time { return maintenant }
	alerte := AlerteAgenda{
		ID: "e1|2027-01-06|m60", ElementID: "e1", Titre: "Visite",
		Genre: "rendez-vous", typeNtfy: ntfyRendezVous,
		debut: time.Date(2027, 1, 6, 10, 0, 0, 0, time.UTC),
		quand: time.Date(2027, 1, 6, 9, 0, 0, 0, time.UTC),
	}
	s.telephoneAlertes(nil, nil, []AlerteAgenda{alerte}, reglages, maintenant)
	attendreSync(t, s)
	attendreRequetes(t, faux, 1)
	// Déplacée : republier avec le même identifiant.
	alerte.debut = alerte.debut.Add(2 * time.Hour)
	alerte.quand = alerte.quand.Add(2 * time.Hour)
	s.telephoneAlertes(nil, nil, []AlerteAgenda{alerte}, reglages, maintenant)
	attendreSync(t, s)
	attendreRequetes(t, faux, 2)
	// Faite/supprimée : DELETE.
	s.telephoneAlertes(nil, nil, nil, reglages, maintenant)
	attendreRequetes(t, faux, 3)
	faux.mu.Lock()
	defer faux.mu.Unlock()
	sequence := sequenceID(alerte.ID)
	if !strings.Contains(faux.requetes[0], "Seq="+sequence) ||
		!strings.Contains(faux.requetes[1], "Seq="+sequence) {
		t.Fatalf("même sequence_id attendu : %v", faux.requetes)
	}
	if !strings.HasPrefix(faux.requetes[2], "DELETE /canal-long-imprevisible/"+sequence) {
		t.Fatalf("DELETE attendu : %v", faux.requetes)
	}
}

func attendreRequetes(t *testing.T, faux *fauxNtfy, nombre int) {
	t.Helper()
	for i := 0; i < 100; i++ {
		faux.mu.Lock()
		n := len(faux.requetes)
		faux.mu.Unlock()
		if n >= nombre {
			return
		}
		time.Sleep(20 * time.Millisecond)
	}
	t.Fatalf("%d requêtes attendues, %v", nombre, faux.requetes)
}

func TestJetonNtfyJamaisEnClair(t *testing.T) {
	dossier := t.TempDir()
	reglages := reglagesAlertesDefaut()
	reglages.NtfyActif = true
	reglages.NtfyServeur = "https://ntfy.exemple.fr"
	reglages.NtfyCanal = "canal-long-imprevisible"
	if err := ecrireReglagesAlertes(dossier, reglages); err != nil {
		t.Fatal(err)
	}
	if err := ecrireJetonNtfy(dossier, "jeton-secret-123"); err != nil {
		t.Fatal(err)
	}
	if lireJetonNtfy(dossier) != "jeton-secret-123" {
		t.Fatal("jeton relu différent")
	}
	// Hors Windows le chiffrement est identité (dpapi_autres) : on vérifie
	// au moins qu'il n'est ni dans alertes.json ni rendu à l'écran.
	brut, _ := os.ReadFile(cheminAlertes(dossier))
	if strings.Contains(string(brut), "jeton-secret") {
		t.Fatal("jeton dans alertes.json")
	}
	app := &App{dossierApp: dossier}
	ecran := app.reglagesAlertesEcran()
	if ecran.Jeton != "" || !ecran.JetonPresent {
		t.Fatalf("écran : jeton jamais rendu, présence dite : %+v", ecran)
	}
}

// horlogeTest : lue aussi par les passages en arrière-plan.
type horlogeTest struct {
	mu sync.Mutex
	t  time.Time
}

func (h *horlogeTest) lire() time.Time { h.mu.Lock(); defer h.mu.Unlock(); return h.t }

func (h *horlogeTest) mettre(t time.Time) { h.mu.Lock(); h.t = t; h.mu.Unlock() }

func attendreSync(t *testing.T, s *surveillantRappels) {
	t.Helper()
	e := s.etatAgenda()
	for i := 0; i < 200; i++ {
		e.mu.Lock()
		libre := !e.syncEnCours && !e.envoiEnCours
		e.mu.Unlock()
		if libre {
			return
		}
		time.Sleep(10 * time.Millisecond)
	}
	t.Fatal("synchronisation ntfy trop longue")
}

func (f *fauxNtfy) prises() []string {
	f.mu.Lock()
	defer f.mu.Unlock()
	return append([]string{}, f.requetes...)
}

// surveillantNtfy : surveillance complète reliée à un faux serveur.
func surveillantNtfy(t *testing.T, faux *fauxNtfy, horloge *horlogeTest) *surveillantRappels {
	t.Helper()
	serveur := faux.serveur(t)
	t.Cleanup(serveur.Close)
	dossier := t.TempDir()
	reglages := reglagesAlertesDefaut()
	reglages.NtfyActif = true
	reglages.NtfyServeur = serveur.URL
	reglages.NtfyCanal = "canal-long-imprevisible"
	reglages.ProgrammationOK = true
	if err := ecrireReglagesAlertes(dossier, reglages); err != nil {
		t.Fatal(err)
	}
	s := nouveauSurveillantRappels(dossier, nil, nil)
	s.maintenant = horloge.lire
	return s
}

func TestNtfyDejaRecueNiEffaceeNiRenvoyee(t *testing.T) {
	faux := &fauxNtfy{saitAnnuler: true}
	horloge := &horlogeTest{t: time.Date(2027, 1, 5, 7, 0, 0, 0, time.UTC)}
	s := surveillantNtfy(t, faux, horloge)
	ecrireAgenda(t, s.dossier, []map[string]any{
		elementTest("e1", "Visite", "2027-01-05T10:00:00Z")})
	s.verifierAgenda()
	attendreSync(t, s)
	// 9 h : le serveur l'a donnée. Ni DELETE (il l'effacerait du
	// téléphone), ni deuxième envoi, même après plusieurs passages.
	for range 3 {
		horloge.mettre(time.Date(2027, 1, 5, 9, 0, 5, 0, time.UTC))
		s.verifierAgenda()
		attendreSync(t, s)
		horloge.mettre(horloge.lire().Add(15 * time.Second))
	}
	if r := faux.prises(); len(r) != 1 || !strings.HasPrefix(r[0], "POST") {
		t.Fatalf("une seule programmation attendue : %v", r)
	}
	// Reportée d'une heure : elle doit repartir vers le téléphone.
	s.actionAlerte("e1|2027-01-05|m60", "reporter-60")
	time.Sleep(50 * time.Millisecond)
	attendreSync(t, s)
	if r := faux.prises(); len(r) != 2 {
		t.Fatalf("report à programmer : %v", r)
	}
	// ntfy coupé : l'alerte encore à venir est retirée du serveur.
	s.annulerProgrammees(lireReglagesAlertes(s.dossier), "")
	attendreRequetes(t, faux, 3)
	if r := faux.prises(); !strings.HasPrefix(r[2], "DELETE") {
		t.Fatalf("annulation attendue : %v", r)
	}
}

func TestNtfySilenceRefusEtManqueesGroupees(t *testing.T) {
	faux := &fauxNtfy{saitAnnuler: true}
	horloge := &horlogeTest{t: time.Date(2027, 1, 5, 20, 0, 0, 0, time.UTC)}
	s := surveillantNtfy(t, faux, horloge)
	s.silence = func(q time.Time) bool { return q.Hour() >= 22 || q.Hour() < 7 }
	nuit := elementTest("e1", "Départ", "2027-01-06T05:30:00Z")
	ecrireAgenda(t, s.dossier, []map[string]any{nuit})
	s.verifierAgenda()
	attendreSync(t, s)
	matin := time.Date(2027, 1, 6, 7, 0, 0, 0, time.UTC).Unix()
	if r := faux.prises(); len(r) != 1 ||
		!strings.Contains(r[0], "At="+strconv.FormatInt(matin, 10)) {
		t.Fatalf("après les heures de silence : %v", r)
	}

	// Jeton refusé : une seule requête, pas une toutes les 15 secondes.
	refus := &fauxNtfy{jetonAttendu: "autre"}
	s = surveillantNtfy(t, refus, horloge)
	ecrireAgenda(t, s.dossier, []map[string]any{nuit})
	for range 5 {
		s.verifierAgenda()
		attendreSync(t, s)
		horloge.mettre(horloge.lire().Add(15 * time.Second))
	}
	if r := refus.prises(); len(r) != 1 {
		t.Fatalf("ne pas insister après un refus : %v", r)
	}

	// PC éteint, trois alertes manquées : un seul message.
	groupe := &fauxNtfy{saitAnnuler: true}
	s = surveillantNtfy(t, groupe, horloge)
	ecrireAgenda(t, s.dossier, []map[string]any{
		elementTest("a", "Un", "2027-01-03T10:00:00Z"),
		elementTest("b", "Deux", "2027-01-04T10:00:00Z"),
		elementTest("c", "Trois", "2027-01-05T10:00:00Z")})
	s.verifierAgenda()
	attendreSync(t, s)
	if r := groupe.prises(); len(r) != 1 {
		t.Fatalf("un seul message groupé : %v", r)
	}
}

func TestAgendaDeplaceAjouteTardEtRamene(t *testing.T) {
	dossier := t.TempDir()
	s := nouveauSurveillantRappels(dossier, nil, nil)
	horloge := time.Date(2027, 1, 5, 9, 0, 5, 0, time.UTC)
	s.maintenant = func() time.Time { return horloge }
	ecrireAgenda(t, dossier, []map[string]any{
		elementTest("e1", "Visite", "2027-01-05T10:00:00Z")})
	if got := s.verifierAgenda(); len(got) != 1 {
		t.Fatalf("première alerte : %+v", got)
	}
	// Déplacé plus tard le même jour : il sonne de nouveau.
	ecrireAgenda(t, dossier, []map[string]any{
		elementTest("e1", "Visite déplacée", "2027-01-05T15:00:00Z")})
	horloge = time.Date(2027, 1, 5, 14, 0, 5, 0, time.UTC)
	if got := s.verifierAgenda(); len(got) != 1 {
		t.Fatalf("déplacé, nouvelle alerte attendue : %+v", got)
	}
	// Ajouté à 20 h pour demain : la veille à 18 h n'est pas « manquée ».
	tard := elementTest("e2", "Réunion", "2027-01-06T10:00:00Z")
	tard["rappels"] = []map[string]any{{"genre": "veille", "heure": "18:00"}}
	tard["modifie"] = "2027-01-05T20:00:00Z"
	// Semaine prochaine, ramenée à demain par une exception.
	serie := elementTest("e3", "Point", "2027-01-04T10:00:00Z")
	serie["repetition"] = map[string]any{"frequence": "semaine", "fin": ""}
	serie["modifie"] = "2027-01-05T20:00:00Z"
	serie["exceptions"] = map[string]any{"2027-01-18": map[string]any{
		"debut": "2027-01-06T11:00:00Z"}}
	// Rappel une semaine avant.
	loin := elementTest("e4", "Salon", "2027-01-13T09:30:00Z")
	loin["rappels"] = []map[string]any{{"minutes": 7 * 24 * 60}}
	// Journée entière du jour : pas encore en retard.
	jour := elementTest("e5", "Déclaration", "2027-01-05")
	jour["genre"], jour["journee_entiere"] = "echeance", true
	jour["modifie"] = "2027-01-05T20:00:00Z"
	ecrireAgenda(t, dossier, []map[string]any{tard, serie, loin, jour})
	horloge = time.Date(2027, 1, 5, 20, 0, 5, 0, time.UTC)
	if got := s.verifierAgenda(); len(got) != 0 {
		t.Fatalf("rien à dire maintenant : %+v", got)
	}
	if s.etatAgenda().retardsEmis != 0 {
		t.Fatal("journée entière du jour : pas en retard")
	}
	horloge = time.Date(2027, 1, 6, 10, 0, 0, 0, time.UTC)
	ids := map[string]bool{}
	for _, a := range s.verifierAgenda() {
		ids[a.ElementID] = true
	}
	if !ids["e3"] || !ids["e4"] {
		t.Fatalf("occurrence ramenée et rappel lointain : %v", ids)
	}
}

func TestMessageTelephoneSansDetail(t *testing.T) {
	alerte := AlerteAgenda{Titre: "Visite client", Genre: "rendez-vous",
		typeNtfy: ntfyRendezVous,
		debut:    time.Date(2027, 1, 6, 14, 0, 0, 0, time.UTC)}
	for _, cas := range []struct {
		vu      time.Time
		titre   bool
		attendu string
	}{
		{alerte.debut.Add(-time.Hour), false, "Rendez-vous à 14 h"},
		{alerte.debut.AddDate(0, 0, -1), false, "Rendez-vous demain à 14 h"},
		{alerte.debut.AddDate(0, 0, -7), true,
			"Rendez-vous le 6/01 à 14 h : Visite client"},
	} {
		if got := messageAlerte(alerte, cas.vu, cas.titre); got != cas.attendu {
			t.Fatalf("%q, attendu %q", got, cas.attendu)
		}
	}
	if got := messageTelephone(ntfyAccord); got != "SAM attend ton accord" {
		t.Fatalf("accord : %q", got)
	}
}

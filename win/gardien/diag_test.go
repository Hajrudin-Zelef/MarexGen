package gardien

// Lot 16E, partie A : tests du modèle, du catalogue fermé et de
// l'orchestration des diagnostics. Sorties réalistes de Windows en
// français et en anglais, JSON vide, objet seul, accents, sortie
// coupée, accès refusé. Aucun nom de personne ni donnée réelle.

import (
	"encoding/json"
	"errors"
	"strings"
	"testing"
	"time"
)

var maintenantDiag = time.Date(2026, 12, 26, 14, 5, 0, 0, time.Local)

// lecteurFauxDiag : faux lecteur, sorties par domaine. Diagnostic
// sans internet et sans pont Python : tout est local et injecté.
type lecteurFauxDiag struct {
	sorties map[string]SortieDomaine
	erreurs map[string]error
}

func (l lecteurFauxDiag) Lire(domaine string) (SortieDomaine, error) {
	if err := l.erreurs[domaine]; err != nil {
		return SortieDomaine{}, err
	}
	sortie, ok := l.sorties[domaine]
	if !ok {
		return SortieDomaine{}, errors.New("pas pu vérifier : domaine absent du faux lecteur")
	}
	return sortie, nil
}

func lecteurJSONDiag(principal string) lecteurFauxDiag {
	return lecteurFauxDiag{sorties: map[string]SortieDomaine{
		DomaineWifi:       {Principal: principal},
		DomaineImprimante: {Principal: principal},
		DomainePilote:     {Principal: principal},
		DomaineSon:        {Principal: principal},
		DomainePlantage:   {Principal: principal},
		DomaineMaj:        {Principal: principal},
	}}
}

func TestDiagCatalogueFerme(t *testing.T) {
	attendus := []string{
		"wifi-radio", "wifi-service", "wifi-activer-carte", "wifi-redemarrer-carte",
		"wifi-vider-dns", "imprimante-spooler", "imprimante-supprimer-travail",
		"imprimante-vider-file", "imprimante-reprendre", "imprimante-defaut",
		"son-muet-volume", "son-services", "pilote-redemarrer", "pilote-reinstaller",
	}
	catalogue := Catalogue()
	if len(catalogue) != len(attendus) {
		t.Fatalf("catalogue : %d réparations, %d attendues", len(catalogue), len(attendus))
	}
	for i, id := range attendus {
		if catalogue[i].ID != id {
			t.Errorf("catalogue[%d] = %q, attendu %q", i, catalogue[i].ID, id)
		}
		r, ok := ReparationParID(id)
		if !ok || r.ID != id {
			t.Errorf("ReparationParID(%q) = %+v, %v", id, r, ok)
		}
		if r.Description == "" || r.DureeSecondes <= 0 {
			t.Errorf("%s : description ou durée manquante", id)
		}
	}
	if _, ok := ReparationParID("reinitialiser-reseau"); ok {
		t.Error("une réparation hors catalogue ne doit pas exister")
	}
	// Confirmation seulement pour les deux actions irréversibles.
	for _, r := range catalogue {
		irreversible := r.ID == "imprimante-supprimer-travail" || r.ID == "imprimante-vider-file"
		if r.Confirmation != irreversible {
			t.Errorf("%s : confirmation = %v, attendu %v", r.ID, r.Confirmation, irreversible)
		}
		if irreversible && r.RetourArriere != "non" {
			t.Errorf("%s : retour en arrière = %q, attendu non", r.ID, r.RetourArriere)
		}
	}
	// Tableau du brief : admin et retour en arrière.
	verifs := map[string]struct {
		admin        bool
		selonWindows bool
		retour       string
	}{
		"wifi-radio":                   {false, false, "oui"},
		"wifi-service":                 {true, false, "oui"},
		"wifi-activer-carte":           {true, false, "oui"},
		"wifi-redemarrer-carte":        {true, false, "sans-objet"},
		"wifi-vider-dns":               {false, false, "sans-objet"},
		"imprimante-spooler":           {true, false, "sans-objet"},
		"imprimante-supprimer-travail": {false, true, "non"},
		"imprimante-vider-file":        {true, false, "non"},
		"imprimante-reprendre":         {false, true, "oui"},
		"imprimante-defaut":            {false, false, "oui"},
		"son-muet-volume":              {false, false, "oui"},
		"son-services":                 {true, false, "sans-objet"},
		"pilote-redemarrer":            {true, false, "sans-objet"},
		"pilote-reinstaller":           {true, false, "point-restauration"},
	}
	for id, v := range verifs {
		r, _ := ReparationParID(id)
		if r.Admin != v.admin || r.AdminSelonWindows != v.selonWindows || r.RetourArriere != v.retour {
			t.Errorf("%s : admin=%v selonWindows=%v retour=%q, attendu %v/%v/%q",
				id, r.Admin, r.AdminSelonWindows, r.RetourArriere, v.admin, v.selonWindows, v.retour)
		}
		if r.Redemarrage {
			t.Errorf("%s : aucun redémarrage du PC ne doit être exigé", id)
		}
	}
	// Catalogue rend une copie : le modifier ne touche pas l'original.
	catalogue[0].ID = "modifie"
	if Catalogue()[0].ID != "wifi-radio" {
		t.Error("Catalogue doit rendre une copie")
	}
}

func TestDiagLectureRateePasPuVerifier(t *testing.T) {
	cas := []struct {
		nom     string
		lecteur Lecteur
	}{
		{"erreur de lecture", lecteurFauxDiag{erreurs: map[string]error{
			DomaineWifi: errors.New("accès refusé")}}},
		{"JSON vide", lecteurJSONDiag("")},
		{"JSON coupé", lecteurJSONDiag(`{"serviceWlan":"Stopped","cartes":[{"genre":"wifi"`)},
		{"JSON invalide", lecteurJSONDiag("pas du json")},
		{"lecteur nil", nil},
	}
	for _, c := range cas {
		resultat := Diagnostiquer(c.lecteur, []string{DomaineWifi}, maintenantDiag)
		if len(resultat.Pannes) != 0 {
			t.Errorf("%s : %d pannes, aucune attendue", c.nom, len(resultat.Pannes))
		}
		if len(resultat.Inconnus) != 1 || !strings.Contains(resultat.Inconnus[0], "pas pu vérifier") {
			t.Errorf("%s : inconnus = %v, attendu « pas pu vérifier »", c.nom, resultat.Inconnus)
		}
	}
	// Domaine inconnu : dit, sans arrêter les autres.
	resultat := Diagnostiquer(lecteurJSONDiag(`{"appareils":[],"erreur":false}`),
		[]string{"inconnu", DomainePilote}, maintenantDiag)
	if len(resultat.Inconnus) != 1 || len(resultat.Pannes) != 0 {
		t.Errorf("domaine inconnu : %+v", resultat)
	}
	// Listes jamais nil.
	if resultat.Pannes == nil || resultat.Inconnus == nil {
		t.Error("Pannes et Inconnus ne doivent jamais être nil")
	}
}

func TestDiagUnePanneNArretePasLesAutres(t *testing.T) {
	lecteur := lecteurFauxDiag{
		sorties: map[string]SortieDomaine{
			DomaineSon: {Principal: `{"serviceAudio":"Stopped","servicePoints":"Running",
				"sortiesActives":1,"appareils":[],"muet":false,"volume":50,"erreur":false}`},
		},
		erreurs: map[string]error{DomaineWifi: errors.New("accès refusé")},
	}
	resultat := Diagnostiquer(lecteur, []string{DomaineWifi, DomaineSon}, maintenantDiag)
	if len(resultat.Pannes) != 1 || resultat.Pannes[0].ID != "son-services-arretes" {
		t.Fatalf("pannes = %+v", resultat.Pannes)
	}
	if len(resultat.Inconnus) != 1 || !strings.HasPrefix(resultat.Inconnus[0], "Wi-Fi") {
		t.Fatalf("inconnus = %v", resultat.Inconnus)
	}
}

func TestDiagPauseMaj(t *testing.T) {
	cas := []struct {
		nom        string
		sortie     string
		active     bool
		connue     bool
		entreprise bool
		phrase     string
	}{
		{"pause active", `{"pauseFins":["2027-01-10T08:00:00Z"],"gereEntreprise":false,"erreur":false}`,
			true, true, false, "en pause jusqu'au 10 janvier 2027"},
		{"pause passée", `{"pauseFins":["2026-12-01T08:00:00Z"],"gereEntreprise":false,"erreur":false}`,
			false, true, false, "ne sont pas en pause"},
		{"jamais en pause", `{"pauseFins":[],"gereEntreprise":false,"erreur":false}`,
			false, true, false, "ne sont pas en pause"},
		{"géré entreprise", `{"pauseFins":[],"gereEntreprise":true,"erreur":false}`,
			false, true, true, "géré par une entreprise"},
		{"deux dates, la plus tardive gagne",
			`{"pauseFins":["2027-01-05T08:00:00Z","2027-01-20T08:00:00Z"],"gereEntreprise":false,"erreur":false}`,
			true, true, false, "20 janvier 2027"},
		{"lecture en échec", `{"pauseFins":[],"gereEntreprise":false,"erreur":true}`,
			false, false, false, "pas pu vérifier"},
	}
	for _, c := range cas {
		lecteur := lecteurFauxDiag{sorties: map[string]SortieDomaine{
			DomaineMaj: {Principal: c.sortie}}}
		resultat := Diagnostiquer(lecteur, []string{DomaineMaj}, maintenantDiag)
		pause := resultat.PauseMaj
		if pause.Active != c.active || pause.Connue != c.connue || pause.GereEntreprise != c.entreprise {
			t.Errorf("%s : pause = %+v", c.nom, pause)
		}
		if !strings.Contains(pause.Phrase, c.phrase) {
			t.Errorf("%s : phrase = %q, attendu contient %q", c.nom, pause.Phrase, c.phrase)
		}
		if pause.Active && !strings.Contains(pause.Phrase, "corrections de sécurité") {
			t.Errorf("%s : la phrase doit dire que les corrections de sécurité attendent", c.nom)
		}
		if len(resultat.Pannes) != 0 {
			t.Errorf("%s : la pause n'est pas une panne", c.nom)
		}
	}
	// Domaine maj non demandé : pause inconnue, phrase vide.
	resultat := Diagnostiquer(lecteurJSONDiag(`{"appareils":[],"erreur":false}`),
		[]string{DomainePilote}, maintenantDiag)
	if resultat.PauseMaj.Connue || resultat.PauseMaj.Phrase != "" {
		t.Errorf("pause non demandée : %+v", resultat.PauseMaj)
	}
}

// Aucune donnée personnelle dans les preuves : une fixture piégée
// avec nom de Wi-Fi, IP, MAC et titre de document ne doit rien laisser
// passer dans la sortie sérialisée.
func TestDiagAucuneDonneePersonnelle(t *testing.T) {
	lecteur := lecteurFauxDiag{sorties: map[string]SortieDomaine{
		DomaineWifi: {Principal: `{"serviceWlan":"Stopped","cartes":[
			{"genre":"wifi","etat":"Disconnected","admin":"Up","codeErreur":0,
			 "instanceId":"PCI\\VEN_8086","nom":"Wi-Fi","ssid":"ReseauPriveExemple",
			 "adresseIp":"192.168.1.42","mac":"AA:BB:CC:DD:EE:FF"}],
			"radio":"On","erreur":false}`},
		DomaineImprimante: {Principal: `{"service":{"nom":"Spooler","etat":"Running"},
			"imprimantes":[{"nom":"Imprimante Bureau","port":"IP_192.168.1.50",
			 "pilote":"Pilote Exemple","parDefaut":true,"printerStatus":3,
			 "detectedErrorState":2,"etatImprimante":0,"workOffline":false,
			 "reseau":true,"portTeste":true,"portRepond":true}],
			"travaux":[{"imprimante":"Imprimante Bureau","id":7,
			 "soumis":"2026-12-26T12:00:00+01:00","statutMasque":2,
			 "document":"Rapport confidentiel exemple.docx"}],
			"travauxErreur":false,"erreur":false}`},
	}}
	resultat := Diagnostiquer(lecteur, []string{DomaineWifi, DomaineImprimante}, maintenantDiag)
	if len(resultat.Pannes) != 2 {
		t.Fatalf("pannes = %+v", resultat.Pannes)
	}
	brut, err := json.Marshal(resultat.Pannes)
	if err != nil {
		t.Fatal(err)
	}
	for _, interdit := range []string{
		"ReseauPriveExemple", "192.168.1.42", "AA:BB:CC:DD:EE:FF",
		"192.168.1.50", "Rapport confidentiel", "PCI\\VEN_8086",
	} {
		if strings.Contains(string(brut), interdit) {
			t.Errorf("donnée personnelle dans la sortie : %q", interdit)
		}
	}
	// La cible interne n'est jamais sérialisée.
	for _, p := range resultat.Pannes {
		if p.CibleInterne().Genre == "" {
			t.Errorf("panne %s sans cible interne", p.ID)
		}
	}
}

func TestDiagTriGravite(t *testing.T) {
	lecteur := lecteurFauxDiag{sorties: map[string]SortieDomaine{
		DomaineSon: {Principal: `{"serviceAudio":"Running","servicePoints":"Running",
			"sortiesActives":1,"appareils":[],"muet":true,"volume":40,"erreur":false}`},
		DomaineWifi: {Principal: `{"serviceWlan":"Stopped","cartes":[
			{"genre":"wifi","etat":"Disconnected","admin":"Up","codeErreur":0,
			 "instanceId":"X","nom":"Wi-Fi"}],"radio":"On","erreur":false}`},
	}}
	resultat := Diagnostiquer(lecteur, []string{DomaineSon, DomaineWifi}, maintenantDiag)
	if len(resultat.Pannes) != 2 || resultat.Pannes[0].Gravite != "rouge" ||
		resultat.Pannes[1].Gravite != "info" {
		t.Fatalf("tri par gravité : %+v", resultat.Pannes)
	}
}

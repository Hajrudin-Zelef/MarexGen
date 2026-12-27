package main

// Lot 18-4 A : échéances automatiques côté surveillance, calculées
// depuis les documents et le suivi, sans les copier (même calcul que
// agenda.py echeances_auto) : fin de validité d'un devis non accepté,
// travail bloqué ou en cours depuis 7 jours, certification qui expire
// (60 et 15 jours avant). Si la source change ou est réglée, l'alerte
// suit. Lecture mise en cache : devis relus seulement si un dossier
// bouge, au plus toutes les 5 minutes.

import (
	"crypto/sha1"
	"encoding/hex"
	"encoding/json"
	"os"
	"path/filepath"
	"slices"
	"sort"
	"strconv"
	"strings"
	"time"
)

type suiviFichier struct {
	Travaux []struct {
		ID          string `json:"id"`
		Date        string `json:"date"`
		Client      string `json:"client"`
		Travail     string `json:"travail"`
		Statut      string `json:"statut"`
		NumeroDevis string `json:"numero_devis"`
	} `json:"travaux"`
	Certifications []struct {
		ID             string `json:"id"`
		Nom            string `json:"nom"`
		Statut         string `json:"statut"`
		DateExpiration string `json:"date_expiration"`
	} `json:"certifications"`
}

func (s *surveillantRappels) alertesAuto(maintenant time.Time,
	reglages ReglagesAlertes) []AlerteAgenda {
	e := s.etatAgenda()
	cle := cleFichier(filepath.Join(s.dossier, "suivi", "suivi.json")) +
		"|" + cleFichier(filepath.Join(s.dossier, "agenda",
		"agenda.json"))
	// Lot 18-4 B : fiches, visites et rapports comptent aussi ; relus
	// seulement si un dossier bouge (cache 15 s et au-delà).
	for _, genre := range []string{"devis", "interventions", "visites",
		"rapports", "contrats-maintenance", "contrats-location",
		"plannings", "releves"} {
		racine := filepath.Join(s.dossier, "documents", genre)
		cle += "|" + cleFichier(racine)
		if entrees, err := os.ReadDir(racine); err == nil {
			for _, entree := range entrees {
				if entree.IsDir() {
					cle += "|" + cleFichier(filepath.Join(racine,
						entree.Name()))
				}
			}
		}
	}
	cle += "|" + cleFichier(filepath.Join(s.dossier, "documents",
		"suivi-contrats.json"))
	// Réglages contrats : un changement se voit tout de suite.
	jv, jp, je, jr := reglages.joursContrats()
	cle += "|" + strconv.Itoa(jv) + "," + strconv.Itoa(jp) + "," +
		strconv.Itoa(je) + "," + strconv.Itoa(jr)
	if reglages.autoActive("contrats") {
		cle += "|contrats"
	}
	if cle == e.cacheAutoCle && maintenant.Sub(e.cacheAutoLe) < 5*time.Minute {
		return e.cacheAuto
	}
	e.cacheAutoCle = cle
	e.cacheAutoLe = maintenant
	e.cacheAuto = s.calculerAlertesAuto(maintenant, reglages)
	return e.cacheAuto
}

func (s *surveillantRappels) calculerAlertesAuto(maintenant time.Time,
	reglages ReglagesAlertes) []AlerteAgenda {
	aujourdhui := time.Date(maintenant.Year(), maintenant.Month(),
		maintenant.Day(), 0, 0, 0, 0, maintenant.Location())
	var suivi suiviFichier
	if brut, err := os.ReadFile(filepath.Join(s.dossier, "suivi",
		"suivi.json")); err == nil {
		_ = json.Unmarshal(brut, &suivi)
	}
	// Comme agenda.py : au-delà de 30 jours, plus signalé.
	limite := aujourdhui.AddDate(0, 0, -30)
	var sortie []AlerteAgenda
	ajouter := func(id, source, titre string, echeance time.Time) {
		debut := time.Date(echeance.Year(), echeance.Month(),
			echeance.Day(), 9, 0, 0, 0, maintenant.Location())
		sortie = append(sortie, AlerteAgenda{
			ElementID: id, Occurrence: echeance.Format("2006-01-02"),
			Titre: titre, Genre: "echeance", Source: source,
			EnRetard: echeance.Before(aujourdhui),
			typeNtfy: ntfyEcheances, debut: debut, journee: true,
			Debut: debut.Format(time.RFC3339),
		})
	}
	if reglages.autoActive("devis") {
		acceptes := map[string]bool{}
		for _, travail := range suivi.Travaux {
			if travail.Statut == "En cours" || travail.Statut == "Terminé" ||
				travail.Statut == "Bloqué" {
				acceptes[travail.NumeroDevis] = true
			}
		}
		type devisLu struct {
			version int
			numero  string
			date    string
			valid   float64
			statut  string
		}
		devis := map[string]devisLu{}
		racine := filepath.Join(s.dossier, "documents", "devis")
		annees, _ := os.ReadDir(racine)
		for _, annee := range annees {
			if !annee.IsDir() {
				continue
			}
			fichiers, _ := os.ReadDir(filepath.Join(racine, annee.Name()))
			for _, fichier := range fichiers {
				if !strings.HasSuffix(fichier.Name(), ".json") {
					continue
				}
				brut, err := os.ReadFile(filepath.Join(racine,
					annee.Name(), fichier.Name()))
				if err != nil {
					continue
				}
				var stocke struct {
					Type       string `json:"type"`
					Exemple    bool   `json:"exemple"`
					Numero     string `json:"numero"`
					NumeroBase string `json:"numero_base"`
					VersionDoc int    `json:"version_doc"`
					Donnees    struct {
						Date          string   `json:"date"`
						ValiditeJours *float64 `json:"validite_jours"`
						Statut        string   `json:"statut"`
					} `json:"donnees"`
				}
				if json.Unmarshal(brut, &stocke) != nil ||
					stocke.Exemple || stocke.Type != "devis" {
					continue
				}
				base := stocke.NumeroBase
				if base == "" {
					base = stocke.Numero
				}
				if base == "" {
					continue
				}
				valid := 15.0
				if stocke.Donnees.ValiditeJours != nil {
					valid = *stocke.Donnees.ValiditeJours
				}
				lu := devisLu{version: stocke.VersionDoc,
					numero: stocke.Numero, date: stocke.Donnees.Date,
					valid: valid, statut: stocke.Donnees.Statut}
				if ancien, ok := devis[base]; !ok ||
					lu.version >= ancien.version {
					devis[base] = lu
				}
			}
		}
		for base, lu := range devis {
			if acceptes[base] || acceptes[lu.numero] {
				continue
			}
			switch strings.ToLower(lu.statut) {
			case "accepté", "accepte", "terminé", "termine":
				continue
			}
			dateDoc, err := time.ParseInLocation("2006-01-02",
				lu.date[:min(10, len(lu.date))], maintenant.Location())
			if err != nil {
				continue
			}
			fin := dateDoc.AddDate(0, 0, int(lu.valid))
			if fin.Before(limite) {
				continue
			}
			somme := sha1.Sum([]byte(base))
			ajouter("auto-devis-"+hex.EncodeToString(somme[:5]), "devis",
				"Fin de validité du devis "+base, fin)
		}
	}
	if reglages.autoActive("travail") {
		for _, travail := range suivi.Travaux {
			if travail.Statut != "Bloqué" && travail.Statut != "En cours" {
				continue
			}
			depuis, err := time.ParseInLocation("2006-01-02",
				travail.Date[:min(10, len(travail.Date))],
				maintenant.Location())
			if err != nil {
				continue
			}
			echeance := depuis.AddDate(0, 0, 7)
			if echeance.After(aujourdhui) {
				continue
			}
			titre := "Travail " + strings.ToLower(travail.Statut) +
				" depuis 7 jours"
			if travail.Travail != "" {
				titre += " : " + travail.Travail
			}
			id := travail.ID
			if len(id) > 24 {
				id = id[:24]
			}
			ajouter("auto-travail-"+id, "travail", titre, echeance)
		}
	}
	if reglages.autoActive("certification") {
		for _, certif := range suivi.Certifications {
			if certif.Statut == "Expirée" {
				continue
			}
			expiration, err := time.ParseInLocation("2006-01-02",
				certif.DateExpiration[:min(10, len(certif.DateExpiration))],
				maintenant.Location())
			if err != nil {
				continue
			}
			if expiration.Before(limite) {
				continue
			}
			for _, jours := range []int{60, 15} {
				echeance := expiration.AddDate(0, 0, -jours)
				if echeance.After(aujourdhui.AddDate(0, 0, 90)) {
					continue
				}
				if jours == 60 && !expiration.AddDate(0, 0, -15).
					After(aujourdhui) {
					continue // l'étape des 15 jours a pris le relais
				}
				id := certif.ID
				if len(id) > 24 {
					id = id[:24]
				}
				ajouter("auto-certif-"+id+"-"+strconv.Itoa(jours),
					"certification",
					"Certification "+certif.Nom+" : expire dans "+
						strconv.Itoa(jours)+" jours le "+
						expiration.Format("2006-01-02"), echeance)
				// Un préavis n'est pas un retard.
				sortie[len(sortie)-1].EnRetard = expiration.Before(aujourdhui)
			}
		}
	}
	sortie = append(sortie,
		s.alertesDocumentsRapport(maintenant, reglages, suivi)...)
	// Lot 18-5 B : dates des contrats signés, même calcul que Python.
	sortie = append(sortie, s.alertesContrats(maintenant, reglages)...)
	return sortie
}

// ── Lot 18-4 B : document à faire et rapport de la semaine ─────────────────
// Même calcul que agenda.py (echeances_documents_rapport), test commun
// sur les mêmes données. Discret : journée entière, veille seulement.

type documentCree struct {
	Type      string
	Date      time.Time
	DateOK    bool
	Client    string
	Chemin    string
	AgendaID  string
	AgendaOcc string
}

var dossiersDocumentsGo = map[string]string{
	"intervention": "interventions", "visite": "visites",
	"rapport": "rapports",
}

// documentsCreesGo : d'un document refait, seule la dernière version
// compte ; les dossiers des années avant depuis ne sont pas relus.
func documentsCreesGo(dossier string, depuis time.Time,
	types ...string) []documentCree {
	var sortie []documentCree
	base := filepath.Join(dossier, "documents")
	remplaces := map[string]bool{}
	for _, typeDoc := range types {
		racine := filepath.Join(dossier, "documents",
			dossiersDocumentsGo[typeDoc])
		annees, _ := os.ReadDir(racine)
		for _, annee := range annees {
			if !annee.IsDir() {
				continue
			}
			if n, err := strconv.Atoi(annee.Name()); err == nil &&
				n < depuis.Year() {
				continue
			}
			fichiers, _ := os.ReadDir(filepath.Join(racine, annee.Name()))
			for _, fichier := range fichiers {
				nom := fichier.Name()
				if !strings.HasSuffix(nom, ".json") ||
					strings.HasPrefix(nom, "Exemple_") ||
					strings.HasPrefix(nom, "Vierge_") {
					continue
				}
				chemin := filepath.Join(racine, annee.Name(), nom)
				brut, err := os.ReadFile(chemin)
				if err != nil {
					continue
				}
				var stocke struct {
					Type    string `json:"type"`
					Exemple bool   `json:"exemple"`
					Vierge  bool   `json:"vierge"`

					Remplace string `json:"remplace"`
					Agenda   struct {
						ElementID  string `json:"element_id"`
						Occurrence string `json:"occurrence"`
					} `json:"agenda"`
					Donnees struct {
						Date         string          `json:"date"`
						SemaineDebut string          `json:"semaine_debut"`
						DateDebut    string          `json:"date_debut"`
						Client       json.RawMessage `json:"client"`
					} `json:"donnees"`
				}
				if json.Unmarshal(brut, &stocke) != nil || stocke.Exemple ||
					stocke.Vierge || stocke.Type != typeDoc {
					continue
				}
				if stocke.Remplace != "" {
					remplaces[stocke.Remplace] = true
				}
				brutDate := stocke.Donnees.Date
				if brutDate == "" {
					brutDate = stocke.Donnees.SemaineDebut
				}
				if brutDate == "" {
					brutDate = stocke.Donnees.DateDebut
				}
				doc := documentCree{Type: typeDoc, Chemin: chemin,
					AgendaID:  stocke.Agenda.ElementID,
					AgendaOcc: stocke.Agenda.Occurrence}
				if jour, err := time.Parse("2006-01-02",
					brutDate[:min(10, len(brutDate))]); err == nil {
					doc.Date, doc.DateOK = jour, true
				}
				var clientTexte string
				if json.Unmarshal(stocke.Donnees.Client,
					&clientTexte) == nil {
					doc.Client = clientTexte
				} else {
					var clientObjet struct {
						Nom string `json:"nom"`
					}
					_ = json.Unmarshal(stocke.Donnees.Client, &clientObjet)
					doc.Client = clientObjet.Nom
				}
				sortie = append(sortie, doc)
			}
		}
	}
	sortie = slices.DeleteFunc(sortie, func(doc documentCree) bool {
		rel, err := filepath.Rel(base, doc.Chemin)
		return err == nil && remplaces[filepath.ToSlash(rel)]
	})
	sort.Slice(sortie, func(i, j int) bool {
		if !sortie[i].Date.Equal(sortie[j].Date) {
			return sortie[i].Date.Before(sortie[j].Date)
		}
		return sortie[i].Chemin < sortie[j].Chemin
	})
	return sortie
}

func sansAccentsGo(texte string) string {
	remplacements := map[rune]rune{
		'à': 'a', 'á': 'a', 'â': 'a', 'ä': 'a', 'è': 'e', 'é': 'e',
		'ê': 'e', 'ë': 'e', 'ì': 'i', 'í': 'i', 'î': 'i', 'ï': 'i',
		'ò': 'o', 'ó': 'o', 'ô': 'o', 'ö': 'o', 'ù': 'u', 'ú': 'u',
		'û': 'u', 'ü': 'u', 'ç': 'c', 'ÿ': 'y', 'ñ': 'n',
	}
	return strings.Map(func(r rune) rune {
		if sans, ok := remplacements[r]; ok {
			return sans
		}
		return r
	}, strings.ToLower(strings.TrimSpace(texte)))
}

type occurrenceRDV struct {
	element    elementAgenda
	occurrence string // clé d'origine AAAA-MM-JJ
	jour       time.Time
	debut      time.Time
	journee    bool
	statut     string
	typeRDV    string
	rapport    bool
	client     string
	titre      string
	duree      int
}

// occurrencesRDVGo : rendez-vous entre deux jours (fin comprise),
// exceptions et intervalle compris, comme agenda.py.
func occurrencesRDVGo(elements []elementAgenda, debutJour,
	finJour time.Time, loc *time.Location) []occurrenceRDV {
	var sortie []occurrenceRDV
	for _, element := range elements {
		if element.Genre != "rendez-vous" {
			continue
		}
		ancre, ok := lireDebutAgenda(element.Debut,
			element.JourneeEntiere, loc)
		if !ok {
			continue
		}
		traiter := func(debut time.Time) {
			jour := debut.Format("2006-01-02")
			exception := element.Exceptions[jour]
			if exception.Annule {
				return
			}
			occ := occurrenceRDV{element: element, occurrence: jour,
				statut: element.Statut, typeRDV: element.TypeRDV,
				rapport: element.RapportDemande, client: element.Client,
				journee: element.JourneeEntiere, debut: debut,
				titre: element.Titre, duree: element.DureeMinutes}
			if exception.Titre != nil {
				occ.titre = *exception.Titre
			}
			if exception.Duree != nil {
				occ.duree = *exception.Duree
			}
			if exception.Statut != nil {
				occ.statut = *exception.Statut
			}
			if exception.TypeRDV != nil {
				occ.typeRDV = *exception.TypeRDV
			}
			if exception.Rapport != nil {
				occ.rapport = *exception.Rapport
			}
			if exception.Client != nil {
				occ.client = *exception.Client
			}
			if exception.Journee != nil {
				occ.journee = *exception.Journee
			}
			if exception.Debut != nil {
				if d, ok := lireDebutAgenda(*exception.Debut,
					occ.journee, loc); ok {
					occ.debut = d
				}
			}
			occ.jour = time.Date(occ.debut.Year(), occ.debut.Month(),
				occ.debut.Day(), 0, 0, 0, 0, loc)
			if !occ.jour.Before(debutJour) && !occ.jour.After(finJour) {
				sortie = append(sortie, occ)
			}
		}
		if element.Repetition == nil {
			traiter(ancre)
			continue
		}
		intervalle := max(1, element.Repetition.Intervalle)
		k := 0
		if f := element.Repetition.Frequence; f == "jour" || f == "semaine" {
			pas := 1
			if f == "semaine" {
				pas = 7 * intervalle
			}
			if ecart := int(debutJour.Sub(ancre).Hours() / 24); ecart > 0 {
				k = max(0, ecart/pas-1)
			}
		}
		for ; k <= 20000; k++ {
			debut := occurrenceAgenda(ancre, k,
				element.Repetition.Frequence, intervalle)
			if debut.IsZero() || debut.After(finJour.AddDate(0, 0, 400)) ||
				(element.Repetition.Fin != "" &&
					debut.Format("2006-01-02") > element.Repetition.Fin) {
				break
			}
			traiter(debut)
			if debut.After(finJour) {
				// Une exception peut ramener une occurrence lointaine :
				// continuer jusqu'à la dernière clé d'exception.
				dernier := ""
				for cle := range element.Exceptions {
					if cle > dernier {
						dernier = cle
					}
				}
				if dernier == "" || debut.Format("2006-01-02") >= dernier {
					break
				}
			}
		}
	}
	sort.Slice(sortie, func(i, j int) bool {
		if sortie[i].occurrence != sortie[j].occurrence {
			return sortie[i].occurrence < sortie[j].occurrence
		}
		return sortie[i].element.ID < sortie[j].element.ID
	})
	return sortie
}

func lundiGo(jour time.Time) time.Time {
	ecart := (int(jour.Weekday()) + 6) % 7
	return time.Date(jour.Year(), jour.Month(), jour.Day()-ecart,
		0, 0, 0, 0, jour.Location())
}

var sortesDocumentGo = map[string][2]string{
	"fiche":   {"intervention", "Fiche d'intervention à faire"},
	"visite":  {"visite", "Rapport de visite à faire"},
	"rapport": {"visite", "Rapport d'intervention à faire"},
}

func documentRegleGo(sorte string, occ occurrenceRDV,
	doc documentCree) bool {
	if doc.Type != sortesDocumentGo[sorte][0] || !doc.DateOK {
		return false
	}
	client := sansAccentsGo(occ.client)
	jourDoc := time.Date(doc.Date.Year(), doc.Date.Month(),
		doc.Date.Day(), 0, 0, 0, 0, occ.jour.Location())
	if client == "" || sansAccentsGo(doc.Client) != client {
		return false
	}
	return !jourDoc.Before(occ.jour) &&
		!jourDoc.After(occ.jour.AddDate(0, 0, 7))
}

// alertesDocumentsRapport : échéances document à faire + rapport de la
// semaine, calculées comme agenda.py.
func (s *surveillantRappels) alertesDocumentsRapport(
	maintenant time.Time, reglages ReglagesAlertes,
	suivi suiviFichier) []AlerteAgenda {
	e := s.etatAgenda()
	elements := s.elementsAgenda(e)
	loc := maintenant.Location()
	aujourdhui := time.Date(maintenant.Year(), maintenant.Month(),
		maintenant.Day(), 0, 0, 0, 0, loc)
	type besoin struct {
		cle, sorte string
		occ        occurrenceRDV
	}
	var besoins []besoin
	for _, occ := range occurrencesRDVGo(elements,
		aujourdhui.AddDate(0, 0, -30), aujourdhui, loc) {
		if occ.statut == "annule" ||
			(occ.typeRDV != "intervention" && occ.typeRDV != "visite") {
			continue
		}
		passe := false
		if occ.journee {
			passe = occ.jour.Before(aujourdhui)
		} else {
			fin := occ.debut.Add(time.Duration(
				occ.duree) * time.Minute)
			passe = !fin.After(maintenant)
		}
		if !passe {
			continue
		}
		sortes := []string{"visite"}
		if occ.typeRDV == "intervention" {
			sortes = []string{"fiche"}
		}
		if occ.rapport && occ.typeRDV == "intervention" {
			sortes = append(sortes, "rapport")
		}
		for _, sorte := range sortes {
			cle := occ.element.ID + "|" + occ.occurrence + "|" + sorte
			if e.cacheIgnores[cle] {
				continue
			}
			besoins = append(besoins, besoin{cle, sorte, occ})
		}
	}
	sort.Slice(besoins, func(i, j int) bool {
		if !besoins[i].occ.jour.Equal(besoins[j].occ.jour) {
			return besoins[i].occ.jour.Before(besoins[j].occ.jour)
		}
		if besoins[i].occ.element.ID != besoins[j].occ.element.ID {
			return besoins[i].occ.element.ID < besoins[j].occ.element.ID
		}
		return besoins[i].sorte != "rapport" && besoins[j].sorte == "rapport"
	})
	docs := documentsCreesGo(s.dossier, aujourdhui.AddDate(0, 0, -37),
		"intervention", "visite", "rapport")
	utilises := map[int]bool{}
	regles := map[string]bool{}
	for _, b := range besoins {
		for i, doc := range docs {
			if utilises[i] {
				continue
			}
			if doc.AgendaID == b.occ.element.ID &&
				doc.AgendaOcc == b.occ.occurrence &&
				doc.Type == sortesDocumentGo[b.sorte][0] {
				utilises[i], regles[b.cle] = true, true
				break
			}
		}
	}
	for _, b := range besoins {
		if regles[b.cle] {
			continue
		}
		for i, doc := range docs {
			if utilises[i] || doc.AgendaID != "" {
				continue
			}
			if documentRegleGo(b.sorte, b.occ, doc) {
				utilises[i], regles[b.cle] = true, true
				break
			}
		}
	}
	var sortie []AlerteAgenda
	ajouterAuto := func(id, source, titre string, echeance time.Time) {
		debut := time.Date(echeance.Year(), echeance.Month(),
			echeance.Day(), 9, 0, 0, 0, loc)
		sortie = append(sortie, AlerteAgenda{
			ElementID: id, Occurrence: echeance.Format("2006-01-02"),
			Titre: titre, Genre: "echeance", Source: source,
			EnRetard: echeance.Before(aujourdhui),
			typeNtfy: ntfyEcheances, debut: debut, journee: true,
			Debut: debut.Format(time.RFC3339),
		})
	}
	for _, b := range besoins {
		if regles[b.cle] {
			continue
		}
		ajouterAuto("auto-doc-"+b.occ.element.ID+"-"+b.occ.occurrence+
			"-"+b.sorte, "document", sortesDocumentGo[b.sorte][1],
			b.occ.jour)
	}
	if reglages.autoActive("rapport") {
		for _, lundi := range []time.Time{
			lundiGo(aujourdhui).AddDate(0, 0, -7), lundiGo(aujourdhui)} {
			dimanche := lundi.AddDate(0, 0, 6)
			jours := map[string]bool{}
			for _, occ := range occurrencesRDVGo(elements, lundi,
				dimanche, loc) {
				if occ.statut == "annule" {
					continue
				}
				if occ.typeRDV == "intervention" ||
					occ.typeRDV == "visite" ||
					strings.TrimSpace(occ.client) != "" ||
					strings.HasPrefix(sansAccentsGo(occ.titre), "travail") {
					jours[occ.jour.Format("2006-01-02")] = true
				}
			}
			for _, doc := range docs {
				if doc.DateOK && doc.Type != "rapport" {
					jour := time.Date(doc.Date.Year(), doc.Date.Month(),
						doc.Date.Day(), 0, 0, 0, 0, loc)
					if !jour.Before(lundi) && !jour.After(dimanche) {
						jours[jour.Format("2006-01-02")] = true
					}
				}
			}
			for _, travail := range suivi.Travaux {
				jour, err := time.ParseInLocation("2006-01-02",
					travail.Date[:min(10, len(travail.Date))], loc)
				if err == nil && !jour.Before(lundi) &&
					!jour.After(dimanche) {
					jours[jour.Format("2006-01-02")] = true
				}
			}
			if len(jours) == 0 {
				continue
			}
			existe := false
			for _, doc := range docs {
				if doc.DateOK && doc.Type == "rapport" && lundiGo(time.Date(doc.Date.Year(),
					doc.Date.Month(), doc.Date.Day(), 0, 0, 0, 0,
					loc)).Equal(lundi) {
					existe = true
				}
			}
			if existe {
				continue
			}
			samedi := lundi.AddDate(0, 0, 5)
			echeance := lundi.AddDate(0, 0, 4)
			if jours[samedi.Format("2006-01-02")] {
				echeance = samedi
			}
			ajouterAuto("auto-rapport-"+lundi.Format("2006-01-02"),
				"rapport-semaine", "Rapport de la semaine à faire",
				echeance)
		}
	}
	return sortie
}

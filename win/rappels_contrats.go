package main

// Lot 18-5 B : dates des contrats signés côté surveillance, calculées
// comme src/contrats_suivi.py (test commun sur les mêmes données) :
// visite, limite de préavis, échéance, relevé, fiche à faire.
// Jamais recopiées dans l'agenda ; un fichier illisible n'arrête rien.

import (
	"crypto/sha1"
	"encoding/hex"
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"
)

type docContrat struct {
	Type       string
	Chemin     string
	Numero     string
	NumeroBase string
	Version    int
	CreeLe     string
	AgendaID   string
	AgendaOcc  string
	Calcule    map[string]any
	Donnees    map[string]any
}

func texteGo(v any) string {
	s, _ := v.(string)
	return strings.TrimSpace(s)
}

func entierGo(v any, defaut int) int {
	switch n := v.(type) {
	case float64:
		return int(n)
	case string:
		if i, err := strconv.Atoi(strings.TrimSpace(n)); err == nil {
			return i
		}
	}
	return defaut
}

func dateGo(v any) (time.Time, bool) {
	s := texteGo(v)
	if len(s) < 10 {
		return time.Time{}, false
	}
	jour, err := time.Parse("2006-01-02", s[:10])
	return jour, err == nil
}

func ajouterMoisGo(jour time.Time, mois int) time.Time {
	total := jour.Year()*12 + int(jour.Month()) - 1 + mois
	annee, mois0 := total/12, time.Month(total%12+1)
	j := min(jour.Day(), dernierJourMois(annee, mois0))
	return time.Date(annee, mois0, j, 0, 0, 0, 0, time.UTC)
}

func finContratGo(debut time.Time, duree int) time.Time {
	return ajouterMoisGo(debut, duree).AddDate(0, 0, -1)
}

func idStableGo(morceaux ...string) string {
	somme := sha1.Sum([]byte(strings.Join(morceaux, "|")))
	return hex.EncodeToString(somme[:8])
}

var reVersionNumero = regexp.MustCompile(`-V\d+$`)

// numGo : numéro sans sa version (CMT2027-001-V2 → CMT2027-001).
func numGo(v any) string {
	return reVersionNumero.ReplaceAllString(texteGo(v), "")
}

var dossiersContratsGo = map[string]string{
	"contrat_maintenance": "contrats-maintenance",
	"contrat_location":    "contrats-location",
	"planning":            "plannings",
	"releve":              "releves",
	"intervention":        "interventions",
}

func documentsContratsGo(dossier string) []docContrat {
	var docs []docContrat
	remplaces := map[string]bool{}
	for typeDoc, nomDossier := range dossiersContratsGo {
		racine := filepath.Join(dossier, "documents", nomDossier)
		annees, _ := os.ReadDir(racine)
		for _, annee := range annees {
			if !annee.IsDir() {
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
				var stocke map[string]any
				if json.Unmarshal(brut, &stocke) != nil ||
					stocke["type"] != typeDoc ||
					stocke["exemple"] == true || stocke["vierge"] == true {
					continue
				}
				if remplace := texteGo(stocke["remplace"]); remplace != "" {
					remplaces[remplace] = true
				}
				donnees, _ := stocke["donnees"].(map[string]any)
				if donnees == nil {
					donnees = map[string]any{}
				}
				agenda, _ := stocke["agenda"].(map[string]any)
				calcule, _ := stocke["calcule"].(map[string]any)
				numeroBase := numGo(stocke["numero_base"])
				if numeroBase == "" {
					numeroBase = numGo(stocke["numero"])
				}
				docs = append(docs, docContrat{
					Type: typeDoc, Chemin: chemin,
					Numero:     texteGo(stocke["numero"]),
					NumeroBase: numeroBase,
					Version:    entierGo(stocke["version_doc"], 1),
					CreeLe:     texteGo(stocke["cree_le"]),
					AgendaID:   texteGo(agenda["element_id"]),
					AgendaOcc:  texteGo(agenda["occurrence"]),
					Calcule:    calcule, Donnees: donnees,
				})
			}
		}
	}
	base := filepath.Join(dossier, "documents")
	derniers := map[string]docContrat{}
	for _, d := range docs {
		rel, err := filepath.Rel(base, d.Chemin)
		if err == nil && remplaces[filepath.ToSlash(rel)] {
			continue
		}
		cle := d.Type + "|" + d.NumeroBase
		if d.NumeroBase == "" {
			cle = d.Type + "|" + d.Chemin
		}
		if ancien, ok := derniers[cle]; !ok ||
			d.Version > ancien.Version ||
			(d.Version == ancien.Version && d.CreeLe >= ancien.CreeLe) {
			derniers[cle] = d
		}
	}
	sortie := make([]docContrat, 0, len(derniers))
	for _, d := range derniers {
		sortie = append(sortie, d)
	}
	sort.Slice(sortie, func(i, j int) bool {
		if sortie[i].CreeLe != sortie[j].CreeLe {
			return sortie[i].CreeLe < sortie[j].CreeLe
		}
		return sortie[i].Chemin < sortie[j].Chemin
	})
	return sortie
}

func etatContratGo(donnees map[string]any) string {
	etat := sansAccentsGo(texteGo(donnees["etat_contrat"]))
	if etat == "" {
		etat = sansAccentsGo(texteGo(donnees["etat"]))
	}
	switch etat {
	case "validee":
		return "valide"
	case "signee":
		return "signe"
	case "":
		return "brouillon"
	}
	return etat
}

func clientGo(donnees map[string]any) string {
	if client, ok := donnees["client"].(map[string]any); ok {
		return texteGo(client["nom"])
	}
	return texteGo(donnees["client"])
}

type groupeContrat struct {
	id       string
	origine  docContrat
	effectif docContrat
	numeros  map[string]bool
	chaine   []docContrat // origine puis avenants signés
}

func debutDureeGo(donnees map[string]any) (time.Time, int) {
	debut, ok := dateGo(donnees["debut"])
	if !ok {
		debut, _ = dateGo(donnees["date"])
	}
	duree := entierGo(donnees["duree_mois"], 12)
	if duree < 1 {
		duree = 12
	}
	return debut, duree
}

// suiteAvenantsGo : comme _suite_avenants — un avenant signé remplace à
// partir de son début ; un autre début donne des identifiants à part.
func suiteAvenantsGo[T any](g groupeContrat,
	calculer func(groupeContrat, time.Time, int) []T,
	jourDe func(T) time.Time, prefixer func(*T, string)) []T {
	var sortie []T
	prefixe := ""
	for i, d := range g.chaine {
		debut, duree := debutDureeGo(d.Donnees)
		if i > 0 {
			if avant, _ := debutDureeGo(g.chaine[i-1].Donnees); !avant.Equal(debut) {
				prefixe = d.NumeroBase + ":"
			}
		}
		g2 := g
		g2.effectif = d
		elements := calculer(g2, debut, duree)
		var limite time.Time
		if i+1 < len(g.chaine) {
			limite, _ = debutDureeGo(g.chaine[i+1].Donnees)
			if debut.IsZero() || !limite.After(debut) {
				continue
			}
		}
		for _, element := range elements {
			if !limite.IsZero() && !jourDe(element).Before(limite) {
				continue
			}
			prefixer(&element, prefixe)
			sortie = append(sortie, element)
		}
	}
	return sortie
}

func groupesContratsGo(docs []docContrat) []groupeContrat {
	parNumero := map[string]docContrat{}
	var contrats []docContrat
	for _, d := range docs {
		if d.Type == "contrat_maintenance" || d.Type == "contrat_location" {
			contrats = append(contrats, d)
			if d.NumeroBase != "" {
				parNumero[d.NumeroBase] = d
			}
		}
	}
	groupes := map[string][]docContrat{}
	for _, d := range contrats {
		courant, vu := d, map[string]bool{}
		racine := ""
		for {
			parent := numGo(courant.Donnees["avenant_de"])
			if parent == "" {
				racine = courant.NumeroBase
				break
			}
			if vu[parent] {
				racine = parent
				break
			}
			suivant, ok := parNumero[parent]
			if !ok {
				racine = parent
				break
			}
			vu[parent] = true
			courant = suivant
		}
		groupes[racine] = append(groupes[racine], d)
	}
	var sortie []groupeContrat
	for racine, membres := range groupes {
		sort.Slice(membres, func(i, j int) bool {
			if membres[i].CreeLe != membres[j].CreeLe {
				return membres[i].CreeLe < membres[j].CreeLe
			}
			return membres[i].Numero < membres[j].Numero
		})
		origine, ok := parNumero[racine]
		if !ok {
			origine = membres[0]
			for _, d := range membres {
				if texteGo(d.Donnees["avenant_de"]) == "" {
					origine = d
					break
				}
			}
		}
		effectif, chaine := origine, []docContrat{origine}
		for _, d := range membres {
			if d.Chemin != origine.Chemin &&
				etatContratGo(d.Donnees) == "signe" {
				effectif = d // dernier avenant signé
				chaine = append(chaine, d)
			}
		}
		numeros := map[string]bool{racine: true}
		for _, d := range membres {
			if d.NumeroBase != "" {
				numeros[d.NumeroBase] = true
			}
		}
		sortie = append(sortie, groupeContrat{
			id: racine, origine: origine, effectif: effectif,
			numeros: numeros, chaine: chaine})
	}
	sort.Slice(sortie, func(i, j int) bool { return sortie[i].id < sortie[j].id })
	return sortie
}

func sitesGo(donnees map[string]any) []string {
	var sites []string
	vus := map[string]bool{}
	ajouter := func(nom string) {
		if nom != "" && !vus[nom] {
			vus[nom] = true
			sites = append(sites, nom)
		}
	}
	if liste, ok := donnees["sites"].([]any); ok {
		for _, brut := range liste {
			if site, ok := brut.(map[string]any); ok {
				nom := texteGo(site["nom"])
				if nom == "" {
					nom = texteGo(site["site"])
				}
				ajouter(nom)
			} else {
				ajouter(texteGo(brut))
			}
		}
	}
	if len(sites) == 0 {
		if equipement, ok := donnees["equipement"].(map[string]any); ok {
			ajouter(texteGo(equipement["site"]))
		}
	}
	return sites
}

type visiteContrat struct {
	id, site, periode string
	jour              time.Time
	aProgrammer       bool
}

var reNombresVisite = regexp.MustCompile(`\d{1,2}`)

func visitesCelluleGo(cellule string, annee, mois int, site,
	prefixe string) []visiteContrat {
	var sortie []visiteContrat
	rang := 0
	for _, morceau := range strings.FieldsFunc(cellule, func(r rune) bool {
		return r == ',' || r == ';'
	}) {
		morceau = strings.TrimSpace(morceau)
		if morceau == "" {
			continue
		}
		id := idStableGo(prefixe, site, strconv.Itoa(annee),
			strconv.Itoa(mois), strconv.Itoa(rang))
		rang++
		nombres := reNombresVisite.FindAllString(morceau, -1)
		if len(nombres) == 0 {
			sortie = append(sortie, visiteContrat{
				id: id, site: site, periode: morceau, aProgrammer: true,
				jour: time.Date(annee, time.Month(mois), 1, 0, 0, 0, 0, time.UTC)})
			continue
		}
		jour, _ := strconv.Atoi(nombres[0])
		date := time.Date(annee, time.Month(mois), jour, 0, 0, 0, 0, time.UTC)
		if date.Month() != time.Month(mois) {
			continue
		}
		periode := ""
		if len(nombres) > 1 || strings.Contains(morceau, "-") {
			periode = morceau
		}
		sortie = append(sortie, visiteContrat{
			id: id, site: site, periode: periode, jour: date})
	}
	return sortie
}

func cellulesSiteGo(site map[string]any) [12]string {
	var cellules [12]string
	mois, _ := site["mois"].(map[string]any)
	for i := 0; i < 12; i++ {
		valeur := mois[strconv.Itoa(i+1)]
		if valeur == nil {
			valeur = site["mois_"+strconv.Itoa(i+1)]
		}
		cellules[i] = texteGo(valeur)
		if cellules[i] == "" {
			if nombre, ok := valeur.(float64); ok {
				cellules[i] = strconv.Itoa(int(nombre))
			}
		}
	}
	if visites, ok := site["visites"].([]any); ok {
		for _, brut := range visites {
			visite, _ := brut.(map[string]any)
			if visite == nil {
				continue
			}
			var texte string
			var rang int
			if jour, ok := dateGo(visite["date"]); ok {
				texte, rang = strconv.Itoa(jour.Day()), int(jour.Month())-1
			} else if m := entierGo(visite["mois"], 0); m >= 1 && m <= 12 {
				rang = m - 1
				texte = texteGo(visite["jour"])
				if texte == "" {
					texte = texteGo(visite["periode"])
				}
			} else {
				continue
			}
			if texte != "" {
				if cellules[rang] != "" {
					cellules[rang] += ", " + texte
				} else {
					cellules[rang] = texte
				}
			}
		}
	}
	return cellules
}

func visitesPlanningGo(g groupeContrat, docs []docContrat) ([]visiteContrat, map[int]bool) {
	parAnnee := map[int]docContrat{}
	for _, d := range docs {
		if d.Type != "planning" || !g.numeros[numGo(d.Donnees["contrat"])] {
			continue
		}
		annee := entierGo(d.Donnees["annee"], 0)
		if annee == 0 {
			if jour, ok := dateGo(d.Donnees["date"]); ok {
				annee = jour.Year()
			}
		}
		if annee != 0 {
			parAnnee[annee] = d
		}
	}
	annees := map[int]bool{}
	var visites []visiteContrat
	for annee, planning := range parAnnee {
		annees[annee] = true
		sites, _ := planning.Donnees["sites"].([]any)
		for _, brut := range sites {
			site, _ := brut.(map[string]any)
			if site == nil {
				continue
			}
			nom := texteGo(site["nom"])
			if nom == "" {
				nom = texteGo(site["site"])
			}
			for mois, cellule := range cellulesSiteGo(site) {
				if cellule != "" {
					visites = append(visites, visitesCelluleGo(
						cellule, annee, mois+1, nom,
						"planning:"+g.id)...)
				}
			}
		}
	}
	return visites, annees
}

func visitesContratGo(g groupeContrat, debut time.Time,
	duree int) []visiteContrat {
	donnees := g.effectif.Donnees
	var explicites []map[string]any
	if liste, ok := donnees["visites"].([]any); ok {
		for _, brut := range liste {
			if visite, ok := brut.(map[string]any); ok {
				explicites = append(explicites, visite)
			}
		}
	}
	var visites []visiteContrat
	if len(explicites) > 0 {
		for rang, v := range explicites {
			site := texteGo(v["site"])
			jour, ok := dateGo(v["date"])
			periode := texteGo(v["periode"])
			aProgrammer := false
			if !ok {
				mois := entierGo(v["mois"], 0)
				annee := entierGo(v["annee"], debut.Year())
				if mois < 1 || mois > 12 {
					continue
				}
				nombres := reNombresVisite.FindAllString(periode, -1)
				if len(nombres) > 0 {
					n, _ := strconv.Atoi(nombres[0])
					jour = time.Date(annee, time.Month(mois), n, 0, 0, 0, 0, time.UTC)
					if jour.Month() != time.Month(mois) {
						continue
					}
				} else {
					jour = time.Date(annee, time.Month(mois), 1, 0, 0, 0, 0, time.UTC)
					aProgrammer = true
				}
			}
			id := texteGo(v["id"])
			if id == "" {
				id = idStableGo("contrat", g.id, site, strconv.Itoa(rang))
			}
			visites = append(visites, visiteContrat{
				id: id, site: site, periode: periode, jour: jour,
				aProgrammer: aProgrammer})
		}
		return visites
	}
	parAn := entierGo(donnees["visites_par_an"], 0)
	if debut.IsZero() || duree < 1 || parAn < 1 {
		return nil
	}
	sites := sitesGo(donnees)
	if len(sites) == 0 {
		sites = []string{""}
	}
	pas := max(1, int(math.Round(12/float64(parAn))))
	for _, site := range sites {
		rang := 0
		for mois := 0; mois < duree; mois += pas {
			visites = append(visites, visiteContrat{
				id:   idStableGo("contrat", g.id, site, strconv.Itoa(rang)),
				site: site, jour: ajouterMoisGo(debut, mois),
				// Jour choisi par personne : à programmer, sans alerte.
				aProgrammer: true})
			rang++
		}
	}
	return visites
}

type echeanceContrat struct {
	id         string
	jour       time.Time
	montant    int
	renouvelee bool
}

func genrePaiementGo(donnees map[string]any) string {
	cle := strings.ReplaceAll(sansAccentsGo(texteGo(donnees["paiement"])), " ", "_")
	switch cle {
	case "une_fois_par_an":
		cle = "annuel"
	case "deux_fois_par_an":
		cle = "semestriel"
	case "en_echeances":
		cle = "echeances"
	}
	switch cle {
	case "annuel", "semestriel", "trimestriel", "mensuel", "echeances":
		return cle
	}
	if cle == "" && entierGo(donnees["nombre_echeances"], 0) > 0 {
		return "echeances"
	}
	return ""
}

func planEcheancesGo(typeDoc string, donnees map[string]any, totalTTC int,
	debut time.Time, duree int) []echeanceContrat {
	genre := genrePaiementGo(donnees)
	if genre == "" || totalTTC == 0 {
		return nil
	}
	var nombre, pas int
	switch genre {
	case "echeances":
		nombre = max(1, entierGo(donnees["nombre_echeances"], 1))
		pas = max(1, duree/nombre)
	case "annuel":
		pas, nombre = 12, max(1, (duree+11)/12)
	case "semestriel":
		pas, nombre = 6, max(1, (duree+5)/6)
	case "trimestriel":
		pas, nombre = 3, max(1, (duree+2)/3)
	case "mensuel":
		pas, nombre = 1, max(1, duree)
	}
	part := totalTTC / nombre
	var sortie []echeanceContrat
	for i := 0; i < nombre; i++ {
		montant := part
		if i == nombre-1 {
			montant = totalTTC - part*(nombre-1)
		}
		var jour time.Time
		if genre == "echeances" {
			jour = ajouterMoisGo(debut, i*pas)
		} else if genre == "annuel" {
			jour = ajouterMoisGo(debut, 12*i)
		} else {
			jour = finContratGo(debut, min(duree, pas*(i+1)))
		}
		sortie = append(sortie, echeanceContrat{jour: jour, montant: montant})
	}
	return sortie
}

func echeancesContratGo(g groupeContrat, debut time.Time, duree,
	renouvellements int) []echeanceContrat {
	base := echeancesBaseGo(g, debut, duree)
	sortie := suiteAvenantsGo(g, echeancesBaseGo,
		func(e echeanceContrat) time.Time { return e.jour },
		func(e *echeanceContrat, prefixe string) { e.id = prefixe + e.id })
	return append(sortie, echeancesRenouveleesGo(g, base, debut, duree,
		renouvellements)...)
}

func echeancesBaseGo(g groupeContrat, debut time.Time,
	duree int) []echeanceContrat {
	donnees := g.effectif.Donnees
	var base []echeanceContrat
	if liste, ok := donnees["echeances"].([]any); ok {
		for rang, brut := range liste {
			e, _ := brut.(map[string]any)
			jour, ok := dateGo(e["date"])
			if e == nil || !ok {
				continue
			}
			id := texteGo(e["id"])
			if id == "" {
				id = idStableGo("echeance", g.id, strconv.Itoa(rang+1),
					jour.Format("2006-01-02"))
			}
			base = append(base, echeanceContrat{
				id: id, jour: jour,
				montant: entierGo(e["montant"], 0)})
		}
	}
	if len(base) == 0 {
		total := entierGo(g.effectif.Calcule["total_ttc"], 0)
		if g.effectif.Type == "contrat_maintenance" && duree > 12 {
			total = int(math.Round(float64(total) * float64(duree) / 12))
		}
		plan := planEcheancesGo(g.effectif.Type, donnees, total, debut, duree)
		for rang, e := range plan {
			e.id = idStableGo("echeance", g.id, strconv.Itoa(rang+1),
				e.jour.Format("2006-01-02"))
			base = append(base, e)
		}
	}
	return base
}

func echeancesRenouveleesGo(g groupeContrat, base []echeanceContrat,
	debut time.Time, duree, renouvellements int) []echeanceContrat {
	donnees := g.effectif.Donnees
	var sortie []echeanceContrat
	if renouvellements < 1 || len(base) == 0 {
		return nil
	}
	totalBase := 0
	for _, e := range base {
		totalBase += e.montant
	}
	annuel := int(math.Round(float64(totalBase) * 12 / float64(max(1, duree))))
	for rangAnnee := 1; rangAnnee <= renouvellements; rangAnnee++ {
		debutAnnee := ajouterMoisGo(debut, duree+12*(rangAnnee-1))
		copie := map[string]any{}
		for cle, valeur := range donnees {
			copie[cle] = valeur
		}
		if genrePaiementGo(copie) == "echeances" {
			nombreBase := max(1, entierGo(copie["nombre_echeances"], 1))
			copie["nombre_echeances"] = max(1, int(math.Round(
				float64(nombreBase)*12/float64(max(1, duree)))))
		}
		plan := planEcheancesGo(g.effectif.Type, copie, annuel,
			debutAnnee, 12)
		for rang, e := range plan {
			e.id = idStableGo("echeance", g.id, "renouv",
				strconv.Itoa(rangAnnee), strconv.Itoa(rang+1))
			e.renouvelee = true
			sortie = append(sortie, e)
		}
	}
	return sortie
}

func frequenceMoisGo(texte string) int {
	cle := sansAccentsGo(texte)
	if strings.Contains(cle, "trimestre") {
		return 3
	}
	if strings.Contains(cle, "semestre") {
		return 6
	}
	if strings.Contains(cle, "annee") || cle == "an" {
		return 12
	}
	if nombres := reNombresVisite.FindString(cle); nombres != "" {
		n, _ := strconv.Atoi(nombres)
		if n > 0 {
			return n
		}
	}
	return 1
}

// ficheDuContratGo : comme _fiche_du_contrat (fiche faite à la main).
func ficheDuContratGo(fiche docContrat, g groupeContrat,
	visite visiteContrat, prevue time.Time) bool {
	jour, ok := dateGo(fiche.Donnees["date"])
	if !ok || visite.aProgrammer || fiche.AgendaID != "" ||
		texteGo(fiche.Donnees["_visite_id"]) != "" ||
		!g.numeros[numGo(fiche.Donnees["contrat"])] {
		return false
	}
	site := sansAccentsGo(texteGo(fiche.Donnees["site"]))
	return !jour.Before(prevue.AddDate(0, 0, -3)) &&
		!jour.After(prevue.AddDate(0, 0, 7)) &&
		(site == "" || visite.site == "" ||
			site == sansAccentsGo(visite.site))
}

// alertesContrats : même calcul que contrats_suivi.dates_agenda.
func (s *surveillantRappels) alertesContrats(maintenant time.Time,
	reglages ReglagesAlertes) []AlerteAgenda {
	if !reglages.autoActive("contrats") {
		return nil
	}
	loc := maintenant.Location()
	aujourdhui := time.Date(maintenant.Year(), maintenant.Month(),
		maintenant.Day(), 0, 0, 0, 0, time.UTC)
	joursVisite, joursPreavis, joursEcheance, joursReleve :=
		reglages.joursContrats()
	docs := documentsContratsGo(s.dossier)
	var suivi map[string]any
	if brut, err := os.ReadFile(filepath.Join(s.dossier, "documents",
		"suivi-contrats.json")); err == nil {
		_ = json.Unmarshal(brut, &suivi) // illisible : sans suivi
	}
	contratsSuivi, _ := suivi["contrats"].(map[string]any)
	elements := s.elementsAgenda(s.etatAgenda())
	rdvLies := map[string]bool{}
	for _, element := range elements {
		if element.ContratID == "" || element.VisiteID == "" ||
			element.Genre != "rendez-vous" {
			continue
		}
		jourBase := ""
		if len(element.Debut) >= 10 {
			jourBase = element.Debut[:10]
		}
		_, baseChangee := element.Exceptions[jourBase]
		actif := element.Statut != "annule" && !baseChangee
		for _, exception := range element.Exceptions {
			if !exception.Annule && (exception.Statut == nil ||
				*exception.Statut != "annule") {
				actif = true
			}
		}
		if actif {
			rdvLies[element.ContratID+"|"+element.VisiteID] = true
		}
	}
	var fiches []docContrat
	for _, d := range docs {
		if d.Type == "intervention" {
			fiches = append(fiches, d)
		}
	}
	specJours := func(jours int) RappelSpec {
		return RappelSpec{Genre: "jours", Heure: "09:00", Jours: &jours}
	}
	var sortie []AlerteAgenda
	ajouter := func(id, source, titre string, jour time.Time,
		g groupeContrat, specs []RappelSpec) {
		debut := time.Date(jour.Year(), jour.Month(), jour.Day(), 9, 0, 0, 0, loc)
		// « cree_le » est à l'heure du PC, sans fuseau.
		modifie, err := time.Parse(time.RFC3339, g.effectif.CreeLe)
		if err != nil {
			modifie, _ = time.ParseInLocation("2006-01-02T15:04:05",
				g.effectif.CreeLe, loc)
		}
		sortie = append(sortie, AlerteAgenda{
			ElementID: id, Occurrence: jour.Format("2006-01-02"),
			Titre: titre, Genre: "echeance", Source: source,
			EnRetard: jour.Before(aujourdhui), typeNtfy: ntfyEcheances,
			specs: specs, debut: debut, journee: true, modifie: modifie,
			Debut: debut.Format(time.RFC3339),
		})
	}
	for _, g := range groupesContratsGo(docs) {
		donnees := g.effectif.Donnees
		if etatContratGo(donnees) != "signe" {
			continue
		}
		entree, _ := contratsSuivi[g.id].(map[string]any)
		if entree == nil {
			entree = map[string]any{}
		}
		if _, resilie := entree["resilie"]; resilie {
			continue
		}
		debut, duree := debutDureeGo(donnees)
		if debut.IsZero() {
			continue
		}
		dureeMax := entierGo(donnees["duree_max_mois"], 0)
		renouvellements := 0
		if liste, ok := entree["renouvellements"].([]any); ok {
			renouvellements = len(liste)
		}
		dureeEffective := duree + 12*renouvellements
		if dureeMax > 0 {
			dureeEffective = min(dureeEffective, dureeMax)
		}
		fin := finContratGo(debut, dureeEffective)
		_, termine := entree["termine"]
		if termine || (aujourdhui.After(fin) && dureeMax > 0 &&
			dureeEffective >= dureeMax) {
			continue
		}
		question := aujourdhui.After(fin)
		// Visites : planning devant, jamais les deux.
		visitesPlanning, anneesPlanning := visitesPlanningGo(g, docs)
		var visites []visiteContrat
		for _, v := range suiteAvenantsGo(g, visitesContratGo,
			func(v visiteContrat) time.Time { return v.jour },
			func(v *visiteContrat, prefixe string) { v.id = prefixe + v.id }) {
			if !anneesPlanning[v.jour.Year()] {
				visites = append(visites, v)
			}
		}
		visites = append(visites, visitesPlanning...)
		finBase, annee := ajouterMoisGo(debut, duree), min(12, duree)
		var modele []visiteContrat
		for _, v := range visites {
			if v.jour.Before(finBase) &&
				!v.jour.Before(ajouterMoisGo(finBase, -annee)) {
				modele = append(modele, v)
			}
		}
		for rangAnnee := 1; rangAnnee <= renouvellements; rangAnnee++ {
			for _, v := range modele {
				v.id += ":r" + strconv.Itoa(rangAnnee)
				v.jour = ajouterMoisGo(v.jour, annee+12*(rangAnnee-1))
				v.periode, v.aProgrammer = "", true
				if !v.jour.After(fin) && !anneesPlanning[v.jour.Year()] {
					visites = append(visites, v)
				}
			}
		}
		sort.Slice(visites, func(i, j int) bool {
			a, b := visites[i], visites[j]
			if !a.jour.Equal(b.jour) {
				return a.jour.Before(b.jour)
			}
			if a.site != b.site {
				return a.site < b.site
			}
			return a.id < b.id
		})
		fichesPrises := map[string]bool{}
		etatsVisites, _ := entree["visites"].(map[string]any)
		for _, visite := range visites {
			jour := visite.jour
			etatVisite, _ := etatsVisites[visite.id].(map[string]any)
			faite := texteGo(etatVisite["faite_le"]) != ""
			if reportee, ok := dateGo(etatVisite["reportee_le"]); ok {
				jour = reportee
				visite.aProgrammer = false
			}
			for _, fiche := range fiches {
				if texteGo(fiche.Donnees["_contrat_id"]) == g.id &&
					texteGo(fiche.Donnees["_visite_id"]) == visite.id {
					faite = true
					fichesPrises[fiche.Chemin] = true
				}
			}
			for _, fiche := range fiches {
				if !faite && !fichesPrises[fiche.Chemin] &&
					ficheDuContratGo(fiche, g, visite, jour) {
					faite = true
					fichesPrises[fiche.Chemin] = true
				}
			}
			if faite || rdvLies[g.id+"|"+visite.id] {
				continue
			}
			if jour.Before(aujourdhui.AddDate(0, 0, -30)) {
				continue // comme les fiches 18-4 B : plus signalé
			}
			if jour.Before(aujourdhui) && !visite.aProgrammer {
				ajouter("auto-contrat-fiche-"+g.id+"-"+visite.id,
					"contrat-fiche", "Fiche d'intervention à faire",
					jour, g, nil)
				continue
			}
			if question {
				continue
			}
			var specs []RappelSpec
			if !visite.aProgrammer {
				avances := map[int]bool{joursVisite: true, 1: true}
				var triees []int
				for avance := range avances {
					triees = append(triees, avance)
				}
				sort.Sort(sort.Reverse(sort.IntSlice(triees)))
				for _, avance := range triees {
					specs = append(specs, specJours(avance))
				}
			}
			titre := "Visite de contrat"
			if visite.periode != "" {
				titre += " (" + visite.periode + ")"
			}
			if visite.aProgrammer {
				titre += " à programmer"
			}
			if visite.site != "" {
				titre += " — " + visite.site
			}
			ajouter("auto-contrat-visite-"+g.id+"-"+visite.id,
				"contrat-visite", titre, jour, g, specs)
			// Un mois à programmer n'est en retard qu'une fois fini.
			sortie[len(sortie)-1].EnRetard = jour.Before(
				aujourdhui.AddDate(0, 0, 1-aujourdhui.Day()))
		}
		preavis := entierGo(donnees["preavis_mois"], 0)
		limite := ajouterMoisGo(fin, -preavis)
		if !question && !limite.Before(aujourdhui) {
			specs := []RappelSpec{specJours(joursPreavis)}
			ajouter("auto-contrat-preavis-"+g.id, "contrat-preavis",
				"Limite de préavis du contrat "+g.id, limite, g, specs)
		}
		payees, _ := entree["echeances"].(map[string]any)
		for _, echeance := range echeancesContratGo(
			g, debut, duree, renouvellements) {
			etatE, _ := payees[echeance.id].(map[string]any)
			if texteGo(etatE["payee_le"]) != "" ||
				echeance.jour.After(fin) && echeance.renouvelee ||
				echeance.jour.Before(aujourdhui.AddDate(0, 0, -370)) {
				continue
			}
			var specs []RappelSpec
			if !echeance.jour.Before(aujourdhui) {
				specs = []RappelSpec{specJours(joursEcheance)}
			}
			titre := "Échéance du contrat " + g.id
			if echeance.jour.Before(aujourdhui) {
				titre += " en retard"
			}
			ajouter("auto-contrat-echeance-"+g.id+"-"+echeance.id,
				"contrat-echeance", titre, echeance.jour, g, specs)
		}
		if !question && g.effectif.Type == "contrat_location" {
			pas := frequenceMoisGo(texteGo(donnees["frequence_releve"]))
			var faites []time.Time
			for _, d := range docs {
				if d.Type == "releve" &&
					g.numeros[numGo(d.Donnees["contrat"])] {
					jour, ok := dateGo(d.Donnees["date"])
					if !ok {
						jour, ok = dateGo(d.Donnees["date_releve"])
					}
					if ok {
						faites = append(faites, jour)
					}
				}
			}
			for rang := 1; rang <= 600; rang++ {
				jour := finContratGo(debut, pas*rang)
				if jour.After(fin) {
					break
				}
				if jour.Before(aujourdhui) {
					continue
				}
				debutPeriode := ajouterMoisGo(debut, pas*(rang-1))
				deja := false
				for _, faite := range faites {
					if !faite.Before(debutPeriode) &&
						!faite.After(jour.AddDate(0, 0, 15)) {
						deja = true
					}
				}
				if deja {
					continue
				}
				specs := []RappelSpec{specJours(joursReleve)}
				ajouter("auto-contrat-releve-"+g.id+"-"+
					idStableGo("releve-date", g.id, strconv.Itoa(rang)),
					"contrat-releve",
					"Relevé de compteur du contrat "+g.id,
					jour, g, specs)
			}
		}
	}
	sort.Slice(sortie, func(i, j int) bool {
		if sortie[i].Occurrence != sortie[j].Occurrence {
			return sortie[i].Occurrence < sortie[j].Occurrence
		}
		return sortie[i].ElementID < sortie[j].ElementID
	})
	return sortie
}

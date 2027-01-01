package main

// Lot 18-4 A : surveillance de l'agenda, dans le seul moteur de rappels
// (win/rappels.go, passage toutes les 15 s). Elle marche IA coupée, hors
// ligne et coffre verrouillé : Go lit les fichiers, rien d'autre.
// - rendez-vous/échéances de agenda/agenda.json (répétitions comprises),
//   tâches datées de taches.json, échéances automatiques calculées
//   depuis les devis et le suivi (jamais copiées : la source suit) ;
// - rappels par défaut veille 18 h + 1 h avant, réglables, par élément ;
// - PC éteint ou en veille : au retour, un seul message groupe les
//   manqués ; heure relue à l'horloge à chaque passage, faits par
//   identifiant (changement d'heure : ni oubli ni doublon) ;
// - mêmes heures de silence que Présence, sauf rendez-vous important ;
// - téléphone ntfy : envoi immédiat et programmation 3 jours
//   (sequence_id), sans doublon avec l'alerte déjà programmée.
// Aucune lecture lourde toutes les 15 s si rien n'a changé : les
// fichiers sont relus seulement quand leur taille/date bouge.

import (
	"context"
	"crypto/sha1"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"

	"marexgen/win/socle"
	"marexgen/win/systeme"
)

// AlerteAgenda : une alerte due ou à venir (bulle, bannière, téléphone).
type AlerteAgenda struct {
	ID         string `json:"id"`
	ElementID  string `json:"element_id"`
	Occurrence string `json:"occurrence"`
	Titre      string `json:"titre"`
	Genre      string `json:"genre"` // rendez-vous | echeance
	Source     string `json:"source,omitempty"`
	Debut      string `json:"debut"`
	Quand      string `json:"quand"` // heure de l'alerte
	Important  bool   `json:"important,omitempty"`
	Manque     bool   `json:"manque,omitempty"`
	EnRetard   bool   `json:"en_retard,omitempty"`
	typeNtfy   string
	specs      []RappelSpec // lot 18-5 B : alertes contrats
	debut      time.Time
	quand      time.Time
	journee    bool
	modifie    time.Time // élément créé ou changé : l'utilisateur sait
	cle        string    // alerte + heure prévue (déplacée = nouvelle)
}

type elementAgenda struct {
	ID             string                     `json:"id"`
	Genre          string                     `json:"genre"`
	Titre          string                     `json:"titre"`
	Debut          string                     `json:"debut"`
	JourneeEntiere bool                       `json:"journee_entiere"`
	DureeMinutes   int                        `json:"duree_minutes"`
	Client         string                     `json:"client"`
	Lieu           string                     `json:"lieu"`
	TypeRDV        string                     `json:"type_rdv"`
	RapportDemande bool                       `json:"rapport_demande"`
	ContratID      string                     `json:"contrat_id"`
	VisiteID       string                     `json:"visite_id"`
	Important      bool                       `json:"important"`
	Rappels        []RappelSpec               `json:"rappels"`
	Repetition     *repetitionAgenda          `json:"repetition"`
	Statut         string                     `json:"statut"`
	Origine        string                     `json:"origine"`
	Modifie        string                     `json:"modifie"`
	Exceptions     map[string]exceptionAgenda `json:"exceptions"`
}

type repetitionAgenda struct {
	Frequence  string `json:"frequence"`
	Fin        string `json:"fin"`
	Intervalle int    `json:"intervalle"` // semaine : 1, 2 (sur deux)… 4
}

type exceptionAgenda struct {
	Annule    bool         `json:"annule"`
	Titre     *string      `json:"titre"`
	Debut     *string      `json:"debut"`
	Statut    *string      `json:"statut"`
	Important *bool        `json:"important"`
	Rappels   []RappelSpec `json:"rappels"`
	Journee   *bool        `json:"journee_entiere"`
	Duree     *int         `json:"duree_minutes"`
	TypeRDV   *string      `json:"type_rdv"`
	Rapport   *bool        `json:"rapport_demande"`
	Client    *string      `json:"client"`
}

// programmeeNtfy : alerte confiée au serveur ntfy. Gardée après son
// heure : elle dit que le téléphone l'a déjà reçue.
type programmeeNtfy struct {
	Quand     int64  `json:"quand"`
	Empreinte string `json:"empreinte"`
}

// attenteNtfy : message à envoyer tout de suite ; passé Expire, il
// n'a plus de sens et n'est plus envoyé.
type attenteNtfy struct {
	Message string `json:"message"`
	Expire  int64  `json:"expire"`
}

// etatAgendaSurveillance : caches et état persisté de la surveillance.
type etatAgendaSurveillance struct {
	mu               sync.Mutex
	charge           bool
	premierLancement bool
	faits            map[string]bool
	reports          map[string]string         // alerte -> reporter jusqu'à (RFC3339)
	programmees      map[string]programmeeNtfy // par sequence_id
	enAttenteNtfy    map[string]attenteNtfy    // par sequence_id
	dernieres        map[string]AlerteAgenda
	retardsEmis      int
	// caches de lecture (mtime+taille)
	cacheElements []elementAgenda
	cacheIgnores  map[string]bool
	cacheCle      string
	cacheAuto     []AlerteAgenda
	cacheAutoCle  string
	cacheAutoLe   time.Time
	cacheRepris   map[string]bool
	forcerProg    bool
	envoiEnCours  bool
	syncEnCours   bool
	// Serveur en panne ou refus : ne pas insister avant cette heure.
	pauseEnvoi time.Time
	pauseSync  time.Time
	ecrits     map[string]string // dernier contenu écrit par fichier
	// Alertes parties avant que l'écran soit prêt (AgendaEtat).
	ecranPret bool
	aMontrer  []AlerteAgenda
}

func (s *surveillantRappels) etatAgenda() *etatAgendaSurveillance {
	s.muAgenda.Lock()
	defer s.muAgenda.Unlock()
	if s.agenda == nil {
		s.agenda = &etatAgendaSurveillance{
			faits: map[string]bool{}, reports: map[string]string{},
			programmees:   map[string]programmeeNtfy{},
			enAttenteNtfy: map[string]attenteNtfy{},
			cacheRepris:   map[string]bool{},
			ecrits:        map[string]string{},
			dernieres:     map[string]AlerteAgenda{},
		}
	}
	return s.agenda
}

func cleFichier(chemin string) string {
	info, err := os.Stat(chemin)
	if err != nil {
		return chemin + ":absent"
	}
	return fmt.Sprintf("%s:%d:%d", chemin, info.Size(),
		info.ModTime().UnixNano())
}

func (s *surveillantRappels) chargerEtatAgenda(e *etatAgendaSurveillance) {
	if e.charge {
		return
	}
	e.charge = true
	e.forcerProg = true // démarrage : le serveur a pu perdre ses alertes
	if _, err := os.Stat(filepath.Join(s.dossier, "agenda",
		"agenda-faits.json")); err != nil {
		e.premierLancement = true
	}
	lire := func(nom string, cible any) {
		brut, err := os.ReadFile(filepath.Join(s.dossier, "agenda", nom))
		if err == nil {
			_ = json.Unmarshal(brut, cible)
		}
	}
	var faits []string
	lire("agenda-faits.json", &faits)
	for _, id := range faits {
		e.faits[id] = true
	}
	lire("reports.json", &e.reports)
	lire("ntfy-programmees.json", &e.programmees)
	lire("ntfy-en-attente.json", &e.enAttenteNtfy)
}

func (s *surveillantRappels) sauverEtatAgenda(e *etatAgendaSurveillance) {
	dossier := filepath.Join(s.dossier, "agenda")
	_ = os.MkdirAll(dossier, 0o755)
	faits := make([]string, 0, len(e.faits))
	for id := range e.faits {
		faits = append(faits, id)
	}
	sort.Strings(faits)
	ecrire := func(nom string, valeur any) {
		brut, err := json.Marshal(valeur)
		if err != nil || e.ecrits[nom] == string(brut) {
			return // rien de neuf : pas d'écriture toutes les 15 s
		}
		if err := systeme.EcrireAtomique(
			filepath.Join(dossier, nom), brut); err != nil {
			log.Printf("agenda %s : %v", nom, err)
			return
		}
		e.ecrits[nom] = string(brut)
	}
	ecrire("agenda-faits.json", faits)
	ecrire("reports.json", e.reports)
	ecrire("ntfy-programmees.json", e.programmees)
	ecrire("ntfy-en-attente.json", e.enAttenteNtfy)
}

// elementsAgenda : relus seulement si agenda.json a changé.
func (s *surveillantRappels) elementsAgenda(
	e *etatAgendaSurveillance) []elementAgenda {
	chemin := filepath.Join(s.dossier, "agenda", "agenda.json")
	cle := cleFichier(chemin)
	if cle == e.cacheCle {
		return e.cacheElements
	}
	e.cacheCle = cle
	e.cacheElements = nil
	brut, err := os.ReadFile(chemin)
	if err != nil {
		return nil
	}
	var magasin struct {
		Elements []elementAgenda `json:"elements"`
		Reprise  struct {
			IDs []string `json:"ids"`
		} `json:"reprise"`
		DocumentsIgnores []string `json:"documents_ignores"`
	}
	if json.Unmarshal(brut, &magasin) != nil {
		// Abîmé : agenda.py le met de côté et le dit ; ici on réessaiera.
		log.Printf("agenda.json illisible (surveillance)")
		return nil
	}
	e.cacheElements = magasin.Elements
	e.cacheIgnores = map[string]bool{}
	for _, cle := range magasin.DocumentsIgnores {
		e.cacheIgnores[cle] = true
	}
	e.cacheRepris = map[string]bool{}
	for _, id := range magasin.Reprise.IDs {
		e.cacheRepris[id] = true
	}
	return e.cacheElements
}

func lireDebutAgenda(valeur string, journee bool, loc *time.Location) (time.Time, bool) {
	if journee || len(valeur) == 10 {
		jour, err := time.ParseInLocation("2006-01-02", valeur[:min(10, len(valeur))], loc)
		if err != nil {
			return time.Time{}, false
		}
		return time.Date(jour.Year(), jour.Month(), jour.Day(), 9, 0, 0, 0, loc), true
	}
	quand, err := time.Parse(time.RFC3339, valeur)
	if err != nil {
		return time.Time{}, false
	}
	return quand, true
}

func dernierJourMois(annee int, mois time.Month) int {
	return time.Date(annee, mois+1, 0, 0, 0, 0, 0, time.UTC).Day()
}

// occurrenceAgenda : k-ième occurrence (31 → dernier jour du mois,
// 29 février → 28 les années sans 29), comme agenda.py.
func occurrenceAgenda(ancre time.Time, k int, frequence string,
	intervalle int) time.Time {
	if intervalle < 1 {
		intervalle = 1
	}
	annee, mois, jour := ancre.Date()
	var cible time.Time
	switch frequence {
	case "jour":
		cible = ancre.AddDate(0, 0, k)
	case "semaine":
		// L'ancre fixe la bonne semaine (une semaine sur deux).
		cible = ancre.AddDate(0, 0, 7*intervalle*k)
	case "mois":
		total := annee*12 + int(mois) - 1 + k
		a, m := total/12, time.Month(total%12+1)
		j := min(jour, dernierJourMois(a, m))
		cible = time.Date(a, m, j, ancre.Hour(), ancre.Minute(), 0, 0,
			ancre.Location())
	case "annee":
		j := min(jour, dernierJourMois(annee+k, mois))
		cible = time.Date(annee+k, mois, j, ancre.Hour(), ancre.Minute(),
			0, 0, ancre.Location())
	}
	return cible
}

func heureAlerte(debut time.Time, spec RappelSpec) time.Time {
	if spec.Genre == "jours" {
		jours := 0
		if spec.Jours != nil {
			jours = *spec.Jours
		}
		jour := debut.AddDate(0, 0, -jours)
		return time.Date(jour.Year(), jour.Month(), jour.Day(),
			9, 0, 0, 0, debut.Location())
	}
	if spec.Genre == "veille" {
		heure, minute := 18, 0
		fmt.Sscanf(spec.Heure, "%d:%d", &heure, &minute)
		veille := debut.AddDate(0, 0, -1)
		return time.Date(veille.Year(), veille.Month(), veille.Day(),
			heure, minute, 0, 0, debut.Location())
	}
	minutes := 0
	if spec.Minutes != nil {
		minutes = *spec.Minutes
	}
	return debut.Add(-time.Duration(minutes) * time.Minute)
}

func idAlerte(elementID, occurrence string, spec RappelSpec) string {
	suffixe := "veille" + spec.Heure
	if spec.Genre == "jours" {
		jours := 0
		if spec.Jours != nil {
			jours = *spec.Jours
		}
		suffixe = fmt.Sprintf("j%d", jours)
	} else if spec.Genre != "veille" {
		minutes := 0
		if spec.Minutes != nil {
			minutes = *spec.Minutes
		}
		suffixe = fmt.Sprintf("m%d", minutes)
	}
	return elementID + "|" + occurrence + "|" + suffixe
}

// cleAlerte : une alerte déplacée à une autre heure sonne de nouveau.
func cleAlerte(id string, quand time.Time) string {
	return fmt.Sprintf("%s@%d", id, quand.Unix())
}

func avanceMax(specs []RappelSpec) time.Duration {
	avance := 24 * time.Hour // la veille
	for _, spec := range specs {
		if spec.Minutes != nil {
			avance = max(avance, time.Duration(*spec.Minutes)*time.Minute)
		}
		if spec.Jours != nil {
			avance = max(avance, time.Duration(*spec.Jours)*24*time.Hour)
		}
	}
	return avance
}

func sequenceID(alerteID string) string {
	somme := sha1.Sum([]byte(alerteID))
	return "mg" + hex.EncodeToString(somme[:8])
}

// alertesCalculees : alertes dues et à venir (3 jours) de toutes les
// sources, plus le nombre d'échéances en retard.
func (s *surveillantRappels) alertesCalculees(maintenant time.Time) (
	[]AlerteAgenda, int) {
	e := s.etatAgenda()
	reglages := lireReglagesAlertes(s.dossier)
	debutFenetre := maintenant.AddDate(0, 0, -30)
	finFenetre := maintenant.AddDate(0, 0, 3).Add(time.Hour)
	var alertes []AlerteAgenda
	retards := 0
	ajouter := func(a AlerteAgenda, specs []RappelSpec) {
		for _, spec := range specs {
			// Journée entière : pas d'heure inventée, le rappel
			// « minutes avant » ne s'applique pas (veille seulement).
			if a.journee && spec.Genre != "veille" &&
				spec.Genre != "jours" {
				continue
			}
			quand := heureAlerte(a.debut, spec)
			if quand.Before(debutFenetre) || quand.After(finFenetre) {
				continue
			}
			copie := a
			copie.quand = quand
			copie.Quand = quand.Format(time.RFC3339)
			copie.ID = idAlerte(a.ElementID, a.Occurrence, spec)
			copie.cle = cleAlerte(copie.ID, quand)
			alertes = append(alertes, copie)
		}
	}
	aujourdhui := maintenant.Format("2006-01-02")
	for _, element := range s.elementsAgenda(e) {
		ancre, ok := lireDebutAgenda(element.Debut, element.JourneeEntiere,
			maintenant.Location())
		if !ok {
			continue
		}
		// Rappel « une semaine avant » : regarder d'autant plus loin.
		horizon := finFenetre.Add(avanceMax(element.Rappels))
		modifie, _ := time.Parse(time.RFC3339, element.Modifie)
		if element.Origine == "ancien-rappel" {
			modifie = time.Time{} // repris : un rappel manqué se dit
		}
		vues := map[string]bool{}
		traiter := func(debut time.Time) {
			jour := debut.Format("2006-01-02")
			vues[jour] = true
			exception := element.Exceptions[jour]
			if exception.Annule {
				return
			}
			statut, titre := element.Statut, element.Titre
			important, specs := element.Important, element.Rappels
			journee, debutOcc := element.JourneeEntiere, debut
			if exception.Statut != nil {
				statut = *exception.Statut
			}
			if exception.Titre != nil {
				titre = *exception.Titre
			}
			if exception.Important != nil {
				important = *exception.Important
			}
			if exception.Rappels != nil {
				specs = exception.Rappels
			}
			if exception.Journee != nil {
				journee = *exception.Journee
			}
			if exception.Debut != nil {
				if d, ok := lireDebutAgenda(*exception.Debut, journee,
					maintenant.Location()); ok {
					debutOcc = d
				}
			}
			if statut != "a_faire" && statut != "" {
				return
			}
			rappel := element.Origine == "rappel" ||
				element.Origine == "ancien-rappel"
			passe := debutOcc.Before(maintenant)
			if journee { // en retard le lendemain seulement
				passe = debutOcc.Format("2006-01-02") < aujourdhui
			}
			enRetard := element.Genre == "echeance" && passe && !rappel
			if enRetard {
				retards++
			}
			typeNtfy := ntfyEcheances
			if element.Genre == "rendez-vous" || rappel {
				typeNtfy = ntfyRendezVous
			}
			ajouter(AlerteAgenda{
				ElementID: element.ID, Occurrence: jour,
				Titre: titre, Genre: element.Genre,
				Source: element.Origine, Important: important,
				EnRetard: enRetard, typeNtfy: typeNtfy,
				debut: debutOcc, journee: journee, modifie: modifie,
				Debut: debutOcc.Format(time.RFC3339),
			}, specs)
		}
		if element.Repetition == nil {
			traiter(ancre)
			continue
		}
		k := 0
		if f := element.Repetition.Frequence; f == "jour" || f == "semaine" {
			pas := 1
			if f == "semaine" {
				pas = 7 * max(1, element.Repetition.Intervalle)
			}
			if ecart := int(debutFenetre.Sub(ancre).Hours() / 24); ecart > 0 {
				k = max(0, ecart/pas-1)
			}
		}
		for ; k <= 20000; k++ {
			debut := occurrenceAgenda(ancre, k, element.Repetition.Frequence,
				element.Repetition.Intervalle)
			if debut.IsZero() || debut.After(horizon) ||
				(element.Repetition.Fin != "" &&
					debut.Format("2006-01-02") > element.Repetition.Fin) {
				break
			}
			traiter(debut)
		}
		// Occurrence plus lointaine ramenée dans la fenêtre.
		for jour, exception := range element.Exceptions {
			if vues[jour] || exception.Debut == nil {
				continue
			}
			if d, ok := lireDebutAgenda(jour, true,
				maintenant.Location()); ok {
				traiter(d)
			}
		}
	}
	// Tâches datées (taches.json, anciens chemins).
	alertes = append(alertes, s.alertesTaches(maintenant, debutFenetre,
		finFenetre, &retards)...)
	// Échéances automatiques (devis, travail, certification).
	for _, auto := range s.alertesAuto(maintenant, reglages) {
		if auto.EnRetard {
			retards++
		}
		switch auto.Source {
		case "contrat-visite", "contrat-preavis", "contrat-echeance",
			"contrat-releve":
			// Lot 18-5 B : jours réglés dans Réglages > Alertes.
			ajouter(auto, auto.specs)
		case "contrat-fiche":
			// Discrète, comme la fiche 18-4 B : pas d'alerte.
		case "document":
			// Discret : visible dans l'agenda et au point du matin.
		case "travail", "certification":
			// Toujours annoncé, même sans rappel « la veille » par défaut.
			ajouter(auto, []RappelSpec{{Genre: "veille", Heure: "18:00"}})
		default:
			ajouter(auto, reglages.RappelsDefaut)
		}
	}
	// Rappel du soir des liens du jour (même moteur).
	alertes = append(alertes, s.alertesLiens(maintenant)...)
	sort.Slice(alertes, func(i, j int) bool {
		return alertes[i].quand.Before(alertes[j].quand)
	})
	return alertes, retards
}

func (s *surveillantRappels) alertesTaches(maintenant, debutFenetre,
	finFenetre time.Time, retards *int) []AlerteAgenda {
	brut, err := os.ReadFile(filepath.Join(s.dossier, "taches.json"))
	if err != nil {
		return nil
	}
	var taches []struct {
		ID    string `json:"id"`
		Texte string `json:"texte"`
		Fait  bool   `json:"fait"`
		Date  string `json:"date"`
	}
	if json.Unmarshal(brut, &taches) != nil {
		return nil
	}
	var alertes []AlerteAgenda
	zero := 0
	for _, tache := range taches {
		if tache.Fait || tache.Date == "" || tache.ID == "" {
			continue
		}
		debut, ok := lireDebutAgenda(tache.Date, len(tache.Date) == 10,
			maintenant.Location())
		if !ok {
			continue
		}
		journee := len(tache.Date) == 10
		enRetard := debut.Before(maintenant)
		if journee {
			enRetard = tache.Date < maintenant.Format("2006-01-02")
		}
		if enRetard {
			*retards++
		}
		if journee {
			continue // veille/point du matin seulement, pas d'heure inventée
		}
		if debut.Before(debutFenetre) || debut.After(finFenetre) {
			continue
		}
		id := idAlerte("tache-"+tache.ID, debut.Format("2006-01-02"),
			RappelSpec{Minutes: &zero})
		alertes = append(alertes, AlerteAgenda{
			ID: id, cle: cleAlerte(id, debut), journee: journee,
			ElementID:  "tache-" + tache.ID,
			Occurrence: debut.Format("2006-01-02"), Titre: tache.Texte,
			Genre: "echeance", Source: "tache", EnRetard: enRetard,
			typeNtfy: ntfyEcheances, debut: debut,
			Debut: debut.Format(time.RFC3339), quand: debut,
			Quand: debut.Format(time.RFC3339),
		})
	}
	return alertes
}

// verifierAgenda : un passage de la surveillance agenda. Rend les
// alertes affichées (tests).
func (s *surveillantRappels) verifierAgenda() []AlerteAgenda {
	maintenant := s.maintenant()
	e := s.etatAgenda()
	e.mu.Lock()
	s.chargerEtatAgenda(e)
	alertes, retards := s.alertesCalculees(maintenant)
	reglages := lireReglagesAlertes(s.dossier)
	silence := s.silence != nil && s.silence(maintenant)
	var dues, manques []AlerteAgenda
	vivantes := map[string]bool{}
	e.dernieres = map[string]AlerteAgenda{}
	for _, alerte := range alertes {
		e.dernieres[alerte.ID] = alerte
		vivantes[alerte.cle] = true
		if e.faits[alerte.cle] || alerte.quand.After(maintenant) {
			continue
		}
		// Ancien rappel déjà affiché avant la reprise : pas de doublon.
		if strings.HasPrefix(alerte.ElementID, "ancien-rappel-") &&
			s.faitsLegacy(strings.TrimPrefix(alerte.ElementID,
				"ancien-rappel-")) {
			e.faits[alerte.cle] = true
			continue
		}
		// Rendez-vous ajouté à 20 h pour demain : « la veille à 18 h »
		// était déjà passé, ce n'est pas une alerte manquée.
		if e.premierLancement && strings.HasPrefix(alerte.Source, "contrat-") &&
			alerte.quand.Before(maintenant.Add(-2*time.Minute)) {
			e.faits[alerte.cle] = true
			continue
		}
		if alerte.quand.Before(alerte.modifie) && e.reports[alerte.ID] == "" {
			e.faits[alerte.cle] = true
			continue
		}
		if jusqua, ok := lireReport(e.reports[alerte.ID]); ok {
			if maintenant.Before(jusqua) {
				continue
			}
			alerte.quand = jusqua
		}
		if silence && !alerte.Important {
			continue // réessayée au prochain passage, jamais perdue
		}
		e.faits[alerte.cle] = true
		delete(e.reports, alerte.ID)
		if alerte.Source == "liens" &&
			alerte.quand.Before(maintenant.Add(-2*time.Minute)) {
			// Téléphone déjà sonné PC éteint : pas de deuxième rappel
			// à l'ouverture (un seul par jour).
			if prog, ok := e.programmees[sequenceID(alerte.ID)]; ok &&
				prog.Quand >= alerte.quand.Unix() &&
				prog.Quand <= maintenant.Unix() {
				continue
			}
		}
		if alerte.quand.Before(maintenant.Add(-2 * time.Minute)) {
			alerte.Manque = true
			manques = append(manques, alerte)
		} else {
			dues = append(dues, alerte)
		}
	}
	// Faits élagués : seulement les alertes encore calculables ou
	// récentes, pour borner le fichier sans risquer un doublon.
	if len(e.faits) > 2000 {
		for cle := range e.faits {
			if !vivantes[cle] {
				delete(e.faits, cle)
			}
		}
	}
	if !e.ecranPret {
		e.aMontrer = append(append(e.aMontrer, dues...), manques...)
	}
	s.sauverEtatAgenda(e)
	retardsChange := retards != e.retardsEmis
	e.retardsEmis = retards
	e.mu.Unlock()

	toutes := append(append([]AlerteAgenda{}, dues...), manques...)
	if len(toutes) > 0 {
		s.mu.Lock()
		s.dernierAfficheLe = maintenant
		s.mu.Unlock()
	}
	// Bulles Windows : dues une par une, manquées en un seul message.
	for _, alerte := range dues {
		s.notifierAlerte(alerte)
	}
	if len(manques) == 1 {
		s.notifierAlerte(manques[0])
	} else if len(manques) > 1 && s.notifier != nil {
		s.notifier(fmt.Sprintf("%d alertes manquées", len(manques)),
			manques[0].Titre+"… Ouvre l'agenda pour les voir.")
	}
	if len(toutes) > 0 && s.emettre != nil {
		s.emettre("agenda:alerte", map[string]any{"alertes": toutes})
	}
	if retardsChange && s.emettre != nil {
		s.emettre("agenda:retards", map[string]any{"nombre": retards})
	}
	// Téléphone : envoi immédiat (sauf déjà programmée) + programmation.
	s.telephoneAlertes(dues, manques, alertes, reglages, maintenant)
	return toutes
}

func (s *surveillantRappels) faitsLegacy(id string) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.faits[id]
}

func (s *surveillantRappels) notifierAlerte(alerte AlerteAgenda) {
	titre := "Rappel MarexGen"
	if alerte.Source == "liens" {
		titre = "Liens du jour"
	} else if alerte.Genre == "rendez-vous" {
		titre = "Rendez-vous " + momentFr(alerte, s.maintenant())
	} else if alerte.EnRetard {
		titre = "Échéance en retard"
	}
	corps := alerte.Titre
	if s.notifierBulle != nil {
		s.notifierBulle(titre, corps, alerte.ID)
	} else if s.notifier != nil {
		s.notifier(titre, corps)
	}
}

// actionAlerte : Ouvrir / Fait / Reporter (10 min, 1 h, demain matin).
func (s *surveillantRappels) actionAlerte(id, action string) {
	maintenant := s.maintenant()
	e := s.etatAgenda()
	e.mu.Lock()
	s.chargerEtatAgenda(e)
	alerte, connue := e.dernieres[id]
	switch action {
	case "fait":
		if connue {
			e.faits[alerte.cle] = true
		}
		delete(e.reports, id)
	case "reporter-10", "reporter-60", "reporter-demain":
		if estAlerteLiens(id) {
			// « Plus tard » : +1 h, une seule fois par jour.
			if action != "reporter-60" || e.reports[id+"-reporte"] != "" {
				e.mu.Unlock()
				return
			}
			e.reports[id+"-reporte"] = "1"
			action = "reporter-60"
		}
		delete(e.faits, alerte.cle)
		var jusqua time.Time
		switch action {
		case "reporter-10":
			jusqua = maintenant.Add(10 * time.Minute)
		case "reporter-60":
			jusqua = maintenant.Add(time.Hour)
		default:
			demain := maintenant.AddDate(0, 0, 1)
			jusqua = time.Date(demain.Year(), demain.Month(), demain.Day(),
				9, 0, 0, 0, maintenant.Location())
		}
		e.reports[id] = jusqua.Format(time.RFC3339)
	}
	s.sauverEtatAgenda(e)
	e.mu.Unlock()
	if action == "fait" && connue && alerte.Genre == "echeance" {
		s.marquerElementFait(alerte)
	}
	if s.emettre != nil {
		s.emettre("agenda:action", map[string]any{
			"id": id, "action": action,
			"element_id": alerte.ElementID})
	}
	// Fait/reporter : l'alerte programmée sur le téléphone est annulée.
	if action == "fait" || strings.HasPrefix(action, "reporter") {
		s.reprogrammerTelephone()
	}
}

// marquerElementFait : échéance marquée faite dans agenda.json, sous le
// même verrou que agenda.py. Les tâches/auto sont acquittées seulement
// (la source reste la vérité, l'écran suit via agenda:action).
func (s *surveillantRappels) marquerElementFait(alerte AlerteAgenda) {
	if strings.HasPrefix(alerte.ElementID, "tache-") ||
		strings.HasPrefix(alerte.ElementID, "auto-") {
		return
	}
	chemin := filepath.Join(s.dossier, "agenda", "agenda.json")
	verrou := chemin + ".lock"
	for essai := 0; essai < 100; essai++ {
		f, err := os.OpenFile(verrou, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
		if err == nil {
			f.Close()
			break
		}
		if info, err := os.Stat(verrou); err == nil &&
			time.Since(info.ModTime()) > 10*time.Second {
			os.Remove(verrou)
			continue
		}
		time.Sleep(20 * time.Millisecond)
		if essai == 99 {
			return
		}
	}
	defer os.Remove(verrou)
	brut, err := os.ReadFile(chemin)
	if err != nil {
		return
	}
	var magasin map[string]any
	if json.Unmarshal(brut, &magasin) != nil {
		return
	}
	elements, _ := magasin["elements"].([]any)
	for _, brutElement := range elements {
		element, _ := brutElement.(map[string]any)
		if element == nil || element["id"] != alerte.ElementID {
			continue
		}
		if element["repetition"] != nil {
			exceptions, _ := element["exceptions"].(map[string]any)
			if exceptions == nil {
				exceptions = map[string]any{}
			}
			exception, _ := exceptions[alerte.Occurrence].(map[string]any)
			if exception == nil {
				exception = map[string]any{}
			}
			exception["statut"] = "fait"
			exceptions[alerte.Occurrence] = exception
			element["exceptions"] = exceptions
		} else {
			element["statut"] = "fait"
		}
	}
	if brut, err := json.MarshalIndent(magasin, "", " "); err == nil {
		_ = systeme.EcrireAtomique(chemin, append(brut, '\n'))
	}
	e := s.etatAgenda()
	e.mu.Lock()
	e.cacheCle = ""
	e.mu.Unlock()
}

func lireReport(valeur string) (time.Time, bool) {
	if valeur == "" {
		return time.Time{}, false
	}
	jusqua, err := time.Parse(time.RFC3339, valeur)
	return jusqua, err == nil
}

// AgendaEtat : au montage de l'écran, retards en cours et alertes
// parties avant qu'il soit prêt (une seule fois).
func (a *App) AgendaEtat() map[string]any {
	if a.rappels == nil {
		return map[string]any{"retards": 0, "alertes": []AlerteAgenda{}}
	}
	e := a.rappels.etatAgenda()
	e.mu.Lock()
	defer e.mu.Unlock()
	alertes := append([]AlerteAgenda{}, e.aMontrer...)
	e.ecranPret, e.aMontrer = true, nil
	return map[string]any{"retards": e.retardsEmis, "alertes": alertes}
}

// ── téléphone (ntfy) ────────────────────────────────────────────────────────

const (
	pauseServeur = 5 * time.Minute  // coupé : réessayer plus tard
	pauseRefus   = 30 * time.Minute // jeton refusé : ne pas se faire bannir
	margeNtfy    = 30 * time.Second // ntfy refuse moins de 10 s d'avance
	lotNtfy      = 30               // rafale acceptée par ntfy : 60
)

// reprogrammerTelephone : réglage ou alerte changés, à faire partir tout
// de suite.
func (s *surveillantRappels) reprogrammerTelephone() {
	e := s.etatAgenda()
	e.mu.Lock()
	e.pauseEnvoi, e.pauseSync = time.Time{}, time.Time{}
	e.mu.Unlock()
	go s.verifierSansPanique()
}

// annulerProgrammees : ntfy coupé, ou autre serveur ou canal. Les alertes
// déjà confiées à l'ancien serveur ne doivent plus partir.
func (s *surveillantRappels) annulerProgrammees(reglages ReglagesAlertes,
	jeton string) {
	serveur, err := validerServeurNtfy(reglages.NtfyServeur,
		reglages.NtfyCanal)
	if err != nil {
		return
	}
	e := s.etatAgenda()
	maintenant := s.maintenant()
	e.mu.Lock()
	s.chargerEtatAgenda(e)
	var sequences []string
	for sequence, prog := range e.programmees {
		if prog.Quand > maintenant.Unix() {
			sequences = append(sequences, sequence)
			delete(e.programmees, sequence)
		}
	}
	e.enAttenteNtfy = map[string]attenteNtfy{}
	s.sauverEtatAgenda(e)
	e.mu.Unlock()
	go func() {
		defer socle.Rattraper("annulation des alertes")
		for _, sequence := range sequences {
			ctx, annuler := context.WithTimeout(context.Background(),
				12*time.Second)
			err := annulerNtfy(ctx, serveur, reglages.NtfyCanal, jeton,
				sequence, nil)
			annuler()
			if err != nil {
				log.Printf("ntfy : annulation impossible : %v", err)
				return
			}
		}
	}()
}

// envoyerTelephoneSimple : travail terminé / accord, sans détail. Plus
// d'intérêt après un quart d'heure.
func (s *surveillantRappels) envoyerTelephoneSimple(typeAlerte string) {
	reglages := lireReglagesAlertes(s.dossier)
	if !reglages.NtfyActif || !reglages.typeActif(typeAlerte) {
		return
	}
	s.mettreEnAttenteNtfy("simple-"+typeAlerte,
		messageTelephone(typeAlerte), 15*time.Minute)
	s.lancerEnvoisNtfy(reglages)
}

func (s *surveillantRappels) mettreEnAttenteNtfy(sequence, message string,
	duree time.Duration) {
	e := s.etatAgenda()
	e.mu.Lock()
	defer e.mu.Unlock()
	s.chargerEtatAgenda(e)
	e.enAttenteNtfy[sequence] = attenteNtfy{Message: message,
		Expire: s.maintenant().Add(duree).Unix()}
	s.sauverEtatAgenda(e)
}

// pauseApres : un refus (jeton, limite) attend plus qu'une panne.
func pauseApres(err error) time.Duration {
	var refus *erreurNtfy
	if errors.As(err, &refus) && refus.code >= 400 && refus.code < 500 {
		return pauseRefus
	}
	return pauseServeur
}

// lancerEnvoisNtfy : 3 essais espacés en arrière-plan, puis une pause.
// L'appli n'attend jamais l'envoi.
func (s *surveillantRappels) lancerEnvoisNtfy(reglages ReglagesAlertes) {
	serveur, err := validerServeurNtfy(reglages.NtfyServeur,
		reglages.NtfyCanal)
	if err != nil {
		return
	}
	e := s.etatAgenda()
	e.mu.Lock()
	maintenant := s.maintenant()
	for sequence, attente := range e.enAttenteNtfy {
		if attente.Expire <= maintenant.Unix() {
			delete(e.enAttenteNtfy, sequence)
		}
	}
	if e.envoiEnCours || len(e.enAttenteNtfy) == 0 ||
		maintenant.Before(e.pauseEnvoi) {
		e.mu.Unlock()
		return
	}
	e.envoiEnCours = true
	attente := map[string]attenteNtfy{}
	for k, v := range e.enAttenteNtfy {
		attente[k] = v
	}
	e.mu.Unlock()
	go func() {
		defer socle.Rattraper("envoi des alertes")
		defer func() {
			e.mu.Lock()
			e.envoiEnCours = false
			e.mu.Unlock()
		}()
		jeton := lireJetonNtfy(s.dossier)
		for sequence, message := range attente {
			var err error
			for _, pause := range []time.Duration{0, 2 * time.Second,
				10 * time.Second} {
				time.Sleep(pause)
				ctx, annuler := context.WithTimeout(context.Background(),
					12*time.Second)
				err = envoiNtfy{Serveur: serveur, Canal: reglages.NtfyCanal,
					Jeton: jeton, Message: message.Message}.publier(ctx)
				annuler()
				if err == nil || pauseApres(err) == pauseRefus {
					break
				}
			}
			e.mu.Lock()
			if err != nil {
				log.Printf("ntfy : envoi impossible : %v", err)
				e.pauseEnvoi = s.maintenant().Add(pauseApres(err))
				e.mu.Unlock()
				return
			}
			if e.enAttenteNtfy[sequence] == message {
				delete(e.enAttenteNtfy, sequence)
			}
			s.sauverEtatAgenda(e)
			e.mu.Unlock()
		}
	}()
}

// heureTelephone : heure d'arrivée voulue sur le téléphone (report, puis
// fin des heures de silence si l'alerte n'est pas importante).
func (s *surveillantRappels) heureTelephone(alerte AlerteAgenda,
	report string) time.Time {
	quand := alerte.quand
	if jusqua, ok := lireReport(report); ok && jusqua.After(quand) {
		quand = jusqua
	}
	if s.silence == nil || alerte.Important || !s.silence(quand) {
		return quand
	}
	quand = quand.Truncate(5 * time.Minute)
	for i := 0; i < 24*12 && s.silence(quand); i++ {
		quand = quand.Add(5 * time.Minute)
	}
	return quand
}

// telephoneAlertes : envoi immédiat des alertes que le serveur n'a pas
// déjà données, puis synchronisation des 3 prochains jours (republier si
// déplacée, DELETE si faite, annulée ou supprimée).
func (s *surveillantRappels) telephoneAlertes(dues, manques,
	toutes []AlerteAgenda, reglages ReglagesAlertes, maintenant time.Time) {
	if !reglages.NtfyActif {
		return
	}
	serveur, err := validerServeurNtfy(reglages.NtfyServeur,
		reglages.NtfyCanal)
	if err != nil {
		return
	}
	e := s.etatAgenda()
	e.mu.Lock()
	s.chargerEtatAgenda(e)
	aEnvoyer := func(alertes []AlerteAgenda) []AlerteAgenda {
		var reste []AlerteAgenda
		for _, alerte := range alertes {
			prog, connue := e.programmees[sequenceID(alerte.ID)]
			donnee := connue && prog.Quand >= alerte.quand.Unix() &&
				prog.Quand <= maintenant.Unix()
			if !donnee && reglages.typeActif(alerte.typeNtfy) {
				reste = append(reste, alerte)
			}
		}
		return reste
	}
	dues, manques = aEnvoyer(dues), aEnvoyer(manques)
	e.mu.Unlock()
	if len(manques) == 1 {
		dues = append(dues, manques[0])
	} else if len(manques) > 1 {
		s.mettreEnAttenteNtfy("manquees", fmt.Sprintf(
			"%d alertes à voir dans MarexGen", len(manques)), 12*time.Hour)
	}
	for _, alerte := range dues {
		s.mettreEnAttenteNtfy(sequenceID(alerte.ID),
			messageAlerte(alerte, maintenant, reglages.NtfyAvecTitre),
			2*time.Hour)
	}
	s.lancerEnvoisNtfy(reglages)
	if reglages.ProgrammationOK { // sinon rien d'avance
		s.synchroniserProgrammees(serveur, toutes, reglages, maintenant)
	}
}

func empreinteProgrammation(quand time.Time, message string) string {
	somme := sha1.Sum([]byte(fmt.Sprintf("%d|%s", quand.Unix(), message)))
	return hex.EncodeToString(somme[:8])
}

type travailNtfy struct {
	sequence, message string
	prog              programmeeNtfy
	annuler           bool
}

func (s *surveillantRappels) synchroniserProgrammees(serveur string,
	toutes []AlerteAgenda, reglages ReglagesAlertes, maintenant time.Time) {
	e := s.etatAgenda()
	e.mu.Lock()
	defer e.mu.Unlock()
	if e.syncEnCours || maintenant.Before(e.pauseSync) {
		return
	}
	var travaux []travailNtfy
	voulues := map[string]bool{}
	for _, alerte := range toutes {
		if e.faits[alerte.cle] || !reglages.typeActif(alerte.typeNtfy) {
			continue
		}
		quand := s.heureTelephone(alerte, e.reports[alerte.ID])
		if !quand.After(maintenant.Add(margeNtfy)) ||
			quand.After(maintenant.Add(72*time.Hour-time.Minute)) {
			continue
		}
		sequence := sequenceID(alerte.ID)
		voulues[sequence] = true
		message := messageAlerte(alerte, quand, reglages.NtfyAvecTitre)
		prog := programmeeNtfy{Quand: quand.Unix(),
			Empreinte: empreinteProgrammation(quand, message)}
		if e.programmees[sequence] != prog || e.forcerProg {
			travaux = append(travaux, travailNtfy{sequence: sequence,
				message: message, prog: prog})
		}
	}
	for sequence, prog := range e.programmees {
		if voulues[sequence] {
			continue
		}
		// Heure passée : déjà sur le téléphone. DELETE l'effacerait.
		if prog.Quand > maintenant.Add(margeNtfy).Unix() {
			travaux = append(travaux, travailNtfy{sequence: sequence,
				annuler: true})
		} else if prog.Quand < maintenant.AddDate(0, 0, -31).Unix() {
			delete(e.programmees, sequence)
		}
	}
	if len(travaux) == 0 {
		e.forcerProg = false
		return
	}
	reste := len(travaux) > lotNtfy
	if reste {
		// Le plus proche d'abord, la suite dans quelques minutes.
		sort.SliceStable(travaux, func(i, j int) bool {
			return travaux[i].prog.Quand < travaux[j].prog.Quand
		})
		travaux = travaux[:lotNtfy]
	}
	e.forcerProg = false
	e.syncEnCours = true
	go socle.Proteger("alertes du téléphone", func() {
		s.executerTravauxNtfy(serveur, reglages.NtfyCanal, travaux, reste)
	})
}

func (s *surveillantRappels) executerTravauxNtfy(serveur, canal string,
	travaux []travailNtfy, reste bool) {
	e := s.etatAgenda()
	jeton := lireJetonNtfy(s.dossier)
	pause := time.Duration(0)
	if reste {
		pause = 3 * time.Minute
	}
	for _, travail := range travaux {
		ctx, annuler := context.WithTimeout(context.Background(),
			12*time.Second)
		var err error
		if travail.annuler {
			err = annulerNtfy(ctx, serveur, canal, jeton, travail.sequence, nil)
		} else {
			err = envoiNtfy{Serveur: serveur, Canal: canal, Jeton: jeton,
				Message: travail.message, At: time.Unix(travail.prog.Quand, 0),
				SequenceID: travail.sequence}.publier(ctx)
		}
		annuler()
		if err != nil {
			log.Printf("ntfy : programmation impossible : %v", err)
			pause = pauseApres(err)
			break
		}
		e.mu.Lock()
		if travail.annuler {
			delete(e.programmees, travail.sequence)
		} else {
			e.programmees[travail.sequence] = travail.prog
		}
		e.mu.Unlock()
	}
	e.mu.Lock()
	defer e.mu.Unlock()
	if pause > 0 {
		e.pauseSync = s.maintenant().Add(pause)
	}
	e.syncEnCours = false
	s.sauverEtatAgenda(e)
}

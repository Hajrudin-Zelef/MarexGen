package gardien

// Moteur du Gardien : diagnostic (lecture seule), Appliquer et
// Annuler (section 5 du brief), surveillance et alertes (section 3),
// rappel de fin de pause des mises à jour (section 7).
//
// Appliquer, dans l'ordre : identifiants seulement, cible retrouvée
// dans le dernier diagnostic, re-diagnostic juste avant (panne
// disparue ou cible changée = rien fait), une seule réparation à la
// fois (double clic = rien), ancien état enregistré avant l'action
// et persisté, relecture de l'état réel jusqu'à 30 secondes,
// résultats exacts, jamais « réparé » sur le seul code de retour.
// Coffre verrouillé : aucun diagnostic affiché, aucune réparation
// (garde ici et dans les bindings).

import (
	"context"
	"errors"
	"reflect"
	"strconv"
	"strings"
	"sync"
	"time"

	"marexgen/win/socle"
)

// Domaines du diagnostic complet (maj = pause des mises à jour).
var domainesComplets = []string{
	DomaineWifi, DomaineImprimante, DomainePilote,
	DomaineSon, DomainePlantage, DomaineMaj,
}

// ReglagesGardien : cases par domaine (systeme.ReglagesAlertesSante,
// mappées par l'app) et tout couper.
type ReglagesGardien struct {
	ToutCouper bool
	Domaines   map[string]bool
}

func (r ReglagesGardien) domaineActif(domaine string) bool {
	if r.ToutCouper {
		return false
	}
	actif, ok := r.Domaines[domaine]
	return !ok || actif
}

// Dependances : tout est injectable (tests sans Windows, sans vrai
// lancement, sans vraie bulle).
type Dependances struct {
	Lecteur      Lecteur
	Executeur    Executeur
	PcPy         func(args ...string) (map[string]any, error)
	Alerter      func(cause, fait16B, titre, corps, cible string) bool
	Reglages     func() ReglagesGardien
	Deverrouille func() bool
	PleinEcran   func() (bool, error)
	PeutRelever  func() bool // conditions des diagnostics d'arrière-plan
	Emettre      func()      // événement « gardien:maj » côté app
	// ApresAction : une réparation ou un retour en arrière vient d'être
	// tenté sur ce domaine ; l'app relit les sections de Mon PC touchées.
	ApresAction func(domaine string)
	Maintenant  func() time.Time
	Sonde       SondeLegere

	IntervalleSurveillance time.Duration
	DelaiVerification      time.Duration // relecture après réparation (30 s)
	PasVerification        time.Duration
}

// Moteur : état du Gardien, sûr en concurrence.
type Moteur struct {
	dossier string // <données>/gardien
	deps    Dependances

	mu                sync.Mutex
	pannes            []Panne
	inconnus          []string
	pauseMaj          PauseMaj
	lusLe             map[string]time.Time // dernier diagnostic par domaine
	wifiAConfirmer    bool
	enCoursDiag       bool
	reparationEnCours *EnCours
	alertesEnAttente  []alerteEnAttente
	surveillant       *surveillant
	demarre           bool

	muInterne sync.Mutex // interne.json : lire-modifier-écrire

	verrouReparation sync.Mutex // une seule réparation à la fois

	// diagnostiquerFn : point d'injection des tests (nil = vrai
	// diagnostic de la partie A via le Lecteur).
	diagnostiquerFn func(domaines []string) ResultatDiagnostic
}

type alerteEnAttente struct {
	cause, fait16B, titre, corps, cible, domaine string
	panneID, signature                           string
	depuis                                       time.Time
	rappelPauseFin                               string // date de fin à marquer une fois envoyée
}

func NouveauMoteur(dossier string, deps Dependances) *Moteur {
	if deps.Maintenant == nil {
		deps.Maintenant = time.Now
	}
	if deps.Sonde == nil {
		deps.Sonde = sondeLegerePlateforme
	}
	if deps.Executeur == nil {
		deps.Executeur = executeurDefaut(deps.PcPy)
	}
	if deps.IntervalleSurveillance <= 0 {
		deps.IntervalleSurveillance = intervalleSurveillance
	}
	if deps.DelaiVerification <= 0 {
		deps.DelaiVerification = 30 * time.Second
	}
	if deps.PasVerification <= 0 {
		deps.PasVerification = 3 * time.Second
	}
	return &Moteur{
		dossier:     dossier,
		deps:        deps,
		pannes:      []Panne{},
		inconnus:    []string{},
		lusLe:       map[string]time.Time{},
		surveillant: nouveauSurveillant(deps.Maintenant()),
	}
}

func (m *Moteur) maintenant() time.Time { return m.deps.Maintenant() }

func (m *Moteur) deverrouille() bool {
	return m.deps.Deverrouille == nil || m.deps.Deverrouille()
}

func (m *Moteur) emettre() {
	if m.deps.Emettre != nil {
		m.deps.Emettre()
	}
}

// Etat : photographie pour l'écran. Coffre verrouillé : rien.
func (m *Moteur) Etat() Etat {
	if !m.deverrouille() {
		return etatVide(true)
	}
	m.mu.Lock()
	etat := Etat{
		EnCours:      m.enCoursDiag,
		DiagnosticLe: m.diagnosticComplet(),
		Pannes:       append([]Panne{}, m.pannes...),
		Inconnus:     append([]string{}, m.inconnus...),
		PauseMaj:     m.pauseMaj,
	}
	if m.reparationEnCours != nil {
		enCours := *m.reparationEnCours
		etat.ReparationEnCours = &enCours
		etat.EnCours = true
	}
	m.mu.Unlock()
	etat.DernieresReparations = m.dernieresReparations(10)
	return etat
}

// PanneParID : carte SAM / clic bulle.
func (m *Moteur) PanneParID(id string) ReponsePanne {
	etat := m.Etat()
	if etat.Verrouille {
		return ReponsePanne{Etat: etat}
	}
	for i := range etat.Pannes {
		if etat.Pannes[i].ID == id {
			panne := etat.Pannes[i]
			return ReponsePanne{Trouvee: true, Panne: &panne, Etat: etat}
		}
	}
	return ReponsePanne{Etat: etat}
}

// Chercher : bouton « Chercher les pannes ». Diagnostic complet en
// arrière-plan, état rendu aussitôt (EnCours), événement
// « gardien:maj » à la fin. Pas de bulle : l'utilisateur regarde.
func (m *Moteur) Chercher() Etat {
	if !m.deverrouille() {
		return m.Etat()
	}
	m.mu.Lock()
	if m.enCoursDiag {
		m.mu.Unlock()
		return m.Etat()
	}
	m.enCoursDiag = true
	m.mu.Unlock()
	go func() {
		defer socle.Rattraper("diagnostic du PC")
		defer func() {
			m.mu.Lock()
			m.enCoursDiag = false
			m.mu.Unlock()
			m.emettre()
		}()
		m.diagnostiquer(domainesComplets, false)
	}()
	return m.Etat()
}

// diagnostiquer : diagnostic synchrone des domaines demandés, fusion
// dans l'état (les pannes des autres domaines restent), pannes.json
// réécrit, alertes mises en attente si demandé (surveillance).
func (m *Moteur) diagnostiquer(domaines []string, alerter bool) ResultatDiagnostic {
	var resultat ResultatDiagnostic
	if m.diagnostiquerFn != nil {
		resultat = m.diagnostiquerFn(domaines)
	} else {
		resultat = m.lireDiagnostic(domaines)
	}
	m.fusionner(domaines, resultat)
	m.ecrirePannes()
	aDire := m.noterFaits(domaines, resultat, alerter)
	if alerter {
		m.mettreAlertesEnAttente(aDire)
		m.essayerAlertes()
	}
	m.verifierRappelPauseMaj()
	return resultat
}

func (m *Moteur) lireDiagnostic(domaines []string) ResultatDiagnostic {
	if m.deps.Lecteur == nil {
		inconnus := []string{}
		for _, d := range domaines {
			if d != DomaineMaj {
				inconnus = append(inconnus, libellesDomaines[d]+" : pas pu vérifier")
			}
		}
		return ResultatDiagnostic{Pannes: []Panne{}, Inconnus: inconnus}
	}
	resultat := Diagnostiquer(m.deps.Lecteur, domaines, m.maintenant())
	if resultat.Pannes == nil {
		resultat.Pannes = []Panne{}
	}
	if resultat.Inconnus == nil {
		resultat.Inconnus = []string{}
	}
	return resultat
}

// diagnosticComplet : date du plus ancien des diagnostics en cours de
// validité, ou zéro si un domaine n'a jamais été cherché. L'écran ne dit
// donc jamais « aucune panne » après une recherche partielle. m.mu tenu.
func (m *Moteur) diagnosticComplet() time.Time {
	var plusAncien time.Time
	for _, d := range domainesComplets {
		lu, ok := m.lusLe[d]
		if !ok {
			return time.Time{}
		}
		if plusAncien.IsZero() || lu.Before(plusAncien) {
			plusAncien = lu
		}
	}
	return plusAncien
}

// noterFaits : retient les faits datés déjà vus et rend les pannes qui
// méritent une bulle. Au premier relevé d'un domaine, les faits anciens
// sont notés sans alerter ; un fait disparu est oublié, donc redit s'il
// revient. Lecture ratée ou partielle : rien n'est oublié.
func (m *Moteur) noterFaits(domaines []string, resultat ResultatDiagnostic, alerter bool) []Panne {
	m.muInterne.Lock()
	defer m.muInterne.Unlock()
	interne := m.lireInterne()
	if interne.FaitsVus == nil {
		interne.FaitsVus = map[string]map[string]string{}
	}
	aDire, change := []Panne{}, false
	for _, domaine := range domaines {
		if domaine == DomaineMaj {
			continue
		}
		rate, partiel := false, false
		for _, inconnu := range resultat.Inconnus {
			if inconnu == libellesDomaines[domaine]+" : pas pu vérifier" {
				rate = true
			} else if strings.HasPrefix(inconnu, libellesDomaines[domaine]+" :") {
				partiel = true
			}
		}
		if rate {
			continue
		}
		anciens, dejaReleve := interne.FaitsVus[domaine]
		nouveaux := map[string]string{}
		if partiel {
			for id, signature := range anciens {
				nouveaux[id] = signature
			}
		}
		for _, p := range resultat.Pannes {
			if p.Domaine != domaine {
				continue
			}
			switch {
			case p.signature == "":
				aDire = append(aDire, p)
			case !alerter || !dejaReleve || anciens[p.ID] == p.signature:
				nouveaux[p.ID] = p.signature // vu à l'écran, ancien ou déjà dit
			default:
				aDire = append(aDire, p) // noté quand la bulle est partie
				if ancienne, ok := anciens[p.ID]; ok {
					nouveaux[p.ID] = ancienne
				}
			}
		}
		if !dejaReleve || !reflect.DeepEqual(anciens, nouveaux) {
			interne.FaitsVus[domaine] = nouveaux
			change = true
		}
	}
	if change {
		m.sauverInterne(interne)
	}
	return aDire
}

// modifierInterne : une mise à jour à la fois d'interne.json.
func (m *Moteur) modifierInterne(changer func(*interneGardien)) {
	m.muInterne.Lock()
	defer m.muInterne.Unlock()
	interne := m.lireInterne()
	changer(&interne)
	m.sauverInterne(interne)
}

func (m *Moteur) fusionner(domaines []string, resultat ResultatDiagnostic) {
	demandes := map[string]bool{}
	for _, d := range domaines {
		demandes[d] = true
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	complet := len(domaines) >= len(domainesComplets)
	if complet {
		m.pannes = append([]Panne{}, resultat.Pannes...)
		m.inconnus = append([]string{}, resultat.Inconnus...)
	} else {
		gardees := []Panne{}
		for _, p := range m.pannes {
			if !demandes[p.Domaine] {
				gardees = append(gardees, p)
			}
		}
		m.pannes = append(gardees, resultat.Pannes...)
		trierPannes(m.pannes)
		inconnus := []string{}
		for _, inconnu := range m.inconnus {
			domaine, _, _ := strings.Cut(inconnu, " :")
			garder := true
			for d := range demandes {
				if libellesDomaines[d] == domaine {
					garder = false
				}
			}
			if garder {
				inconnus = append(inconnus, inconnu)
			}
		}
		m.inconnus = append(inconnus, resultat.Inconnus...)
	}
	maintenant := m.maintenant()
	for d := range demandes {
		m.lusLe[d] = maintenant
	}
	if demandes[DomaineMaj] {
		m.pauseMaj = resultat.PauseMaj
		// Phrase de sécurité (section 7) : les corrections de
		// sécurité attendent aussi pendant la pause.
		if m.pauseMaj.Active && !strings.Contains(m.pauseMaj.Phrase, "sécurité") {
			if m.pauseMaj.Phrase != "" && !strings.HasSuffix(m.pauseMaj.Phrase, " ") {
				m.pauseMaj.Phrase += " "
			}
			m.pauseMaj.Phrase += "Les corrections de sécurité attendent aussi."
		}
	}
}

func (m *Moteur) panneConnue(id string) (Panne, bool) {
	m.mu.Lock()
	defer m.mu.Unlock()
	for _, p := range m.pannes {
		if p.ID == id {
			return p, true
		}
	}
	return Panne{}, false
}

// cibleDe : cible du diagnostic → cible de réparation (ancien état
// compris). Point d'adaptation unique avec la partie A.
func cibleDe(p Panne) cibleReparation {
	c := p.CibleInterne()
	sortie := cibleReparation{
		InstanceID:    c.InstanceID,
		Classe:        c.Classe,
		TravailID:     c.TravailID,
		PilotePresent: c.PilotePresent,
	}
	sortie.Nom = c.Imprimante
	if sortie.Nom == "" {
		sortie.Nom = c.NomCarte
	}
	if c.AncienEtat != nil {
		sortie.AncienneDefaut = c.AncienEtat["defaut"]
		sortie.EtatAvant = c.AncienEtat["etat"]
		if v, ok := c.AncienEtat["volume"]; ok {
			if n, err := strconv.Atoi(v); err == nil {
				sortie.VolumeAvant = n
				sortie.VolumeConnu = true
			}
		}
		sortie.MuetAvant = c.AncienEtat["muet"] == "oui"
	}
	return sortie
}

func domaineDeReparation(id string) string {
	switch {
	case strings.HasPrefix(id, "wifi-"):
		return DomaineWifi
	case strings.HasPrefix(id, "imprimante-"):
		return DomaineImprimante
	case strings.HasPrefix(id, "son-"):
		return DomaineSon
	case strings.HasPrefix(id, "pilote-"):
		return DomainePilote
	}
	return ""
}

// Appliquer : bouton « Appliquer » (section 5, voir en-tête).
func (m *Moteur) Appliquer(panneID, reparationID string) ResultatReparation {
	rien := func(message string) ResultatReparation {
		return ResultatReparation{Resultat: ResultatRienFait, Message: message, Etat: m.Etat()}
	}
	if !m.deverrouille() {
		return rien("Coffre verrouillé : rien n'a été fait.")
	}
	if _, ok := ReparationParID(reparationID); !ok {
		return rien("Réparation inconnue : rien n'a été fait.")
	}
	if _, ok := genresReparations[reparationID]; !ok {
		return rien("Réparation inconnue : rien n'a été fait.")
	}
	if !m.verrouReparation.TryLock() {
		return rien("Une réparation est déjà en cours : rien n'a été lancé deux fois.")
	}
	defer m.verrouReparation.Unlock()

	panne, ok := m.panneConnue(panneID)
	if !ok || panne.Reparation == nil || panne.Reparation.ID != reparationID {
		return rien("Cette panne n'est plus là : rien n'a été fait.")
	}

	// Re-diagnostic juste avant : panne disparue ou cible changée =
	// rien fait, et on le dit.
	frais := m.diagnostiquer([]string{panne.Domaine}, false)
	actuelle, trouvee := trouverPanne(frais.Pannes, panneID)
	if !trouvee {
		if len(frais.Inconnus) > 0 {
			return ResultatReparation{Resultat: ResultatPasVerif,
				Message: "Pas pu vérifier avant de réparer : rien n'a été lancé.", Etat: m.Etat()}
		}
		return rien("La panne a disparu entre-temps : rien n'a été fait.")
	}
	if actuelle.Reparation == nil || actuelle.Reparation.ID != reparationID ||
		!reflect.DeepEqual(actuelle.CibleInterne(), panne.CibleInterne()) {
		return rien("La panne a changé entre-temps : rien n'a été fait, relis la carte.")
	}
	panne = actuelle
	cible := cibleDe(panne)

	if err := verifierReglesPilote(reparationID, cible); err != nil {
		message := messageReglePilote(reparationID, cible)
		m.journaliser(panneID, panne.Titre, reparationID, ResultatRefuse)
		return ResultatReparation{Resultat: ResultatRefuse, Message: message, Etat: m.Etat()}
	}
	commandes, err := construireCommandes(reparationID, cible, false)
	if err != nil {
		return rien("Réparation impossible à préparer : rien n'a été fait.")
	}

	// Ancien état enregistré AVANT l'action, persisté (survit à un
	// redémarrage de l'appli). Sans lui, on n'applique pas une
	// réparation annulable.
	annulable := genresReparations[reparationID].annulable
	if annulable {
		anciens := m.lireAnciensEtats()
		anciens[panneID] = ancienEtat{
			PanneID: panneID, ReparationID: reparationID, Titre: panne.Titre,
			Date: m.maintenant(), Cible: cible,
		}
		m.sauverAnciensEtats(anciens)
		if _, ok := m.lireAnciensEtats()[panneID]; !ok {
			return rien("Ancien état impossible à enregistrer : rien n'a été fait.")
		}
	}

	m.poserEnCours(panneID, reparationID, panne.Titre)
	exec := m.executerCommandes(commandes)
	resultat, message := m.verifierApres(panne, reparationID, exec, false)
	m.poserEnCours("", "", "")
	m.apresAction(panne.Domaine, resultat)

	if resultat == ResultatRefuse && annulable {
		// Rien n'a changé : pas d'annulation à proposer.
		anciens := m.lireAnciensEtats()
		delete(anciens, panneID)
		m.sauverAnciensEtats(anciens)
	}
	m.journaliser(panneID, panne.Titre, reparationID, resultat)
	m.emettre()
	return ResultatReparation{Resultat: resultat, Message: message, Etat: m.Etat()}
}

// Annuler : retour en arrière vérifié par relecture, depuis l'ancien
// état persisté (marche après un redémarrage de l'appli).
func (m *Moteur) Annuler(panneID string) ResultatReparation {
	rien := func(message string) ResultatReparation {
		return ResultatReparation{Resultat: ResultatRienFait, Message: message, Etat: m.Etat()}
	}
	if !m.deverrouille() {
		return rien("Coffre verrouillé : rien n'a été fait.")
	}
	if !m.verrouReparation.TryLock() {
		return rien("Une réparation est déjà en cours : rien n'a été lancé deux fois.")
	}
	defer m.verrouReparation.Unlock()

	ancien, ok := m.lireAnciensEtats()[panneID]
	if !ok {
		return rien("Rien à annuler pour cette panne.")
	}
	commandes, err := construireCommandes(ancien.ReparationID, ancien.Cible, true)
	if err != nil {
		return rien("Annulation impossible à préparer : rien n'a été fait.")
	}
	panne := Panne{ID: panneID, Titre: ancien.Titre,
		Domaine: domaineDeReparation(ancien.ReparationID)}

	m.poserEnCours(panneID, ancien.ReparationID, ancien.Titre)
	exec := m.executerCommandes(commandes)
	resultat, message := m.verifierApres(panne, ancien.ReparationID, exec, true)
	m.poserEnCours("", "", "")
	m.apresAction(panne.Domaine, resultat)

	if resultat == ResultatAnnule {
		anciens := m.lireAnciensEtats()
		delete(anciens, panneID)
		m.sauverAnciensEtats(anciens)
	}
	m.journaliser(panneID, ancien.Titre, ancien.ReparationID, resultat)
	m.emettre()
	return ResultatReparation{Resultat: resultat, Message: message, Etat: m.Etat()}
}

// apresAction : Windows a refusé = rien n'a changé, rien à relire.
func (m *Moteur) apresAction(domaine, resultat string) {
	if m.deps.ApresAction != nil && resultat != ResultatRefuse {
		m.deps.ApresAction(domaine)
	}
}

func (m *Moteur) poserEnCours(panneID, reparationID, titre string) {
	m.mu.Lock()
	if panneID == "" {
		m.reparationEnCours = nil
	} else {
		m.reparationEnCours = &EnCours{PanneID: panneID, ReparationID: reparationID, Titre: titre}
	}
	m.mu.Unlock()
	m.emettre()
}

func trouverPanne(pannes []Panne, id string) (Panne, bool) {
	for _, p := range pannes {
		if p.ID == id {
			return p, true
		}
	}
	return Panne{}, false
}

func messageReglePilote(id string, c cibleReparation) string {
	switch {
	case classeRefuseePilote(c.Classe):
		return "Ce type d'appareil n'est jamais touché par le Gardien : " +
			"utilise la page Windows. Rien n'a changé."
	case c.BuildWindows > 0 && c.BuildWindows < buildWindows2004:
		return "Cette réparation demande Windows 10 version 2004 ou plus : " +
			"utilise la page Windows. Rien n'a changé."
	case id == RepPiloteReinstaller && !c.PilotePresent:
		return "Aucun fichier de pilote pour cet appareil dans Windows : " +
			"réinstaller le laisserait sans pilote. Rien n'a changé."
	}
	return "Réparation refusée par les règles du Gardien. Rien n'a changé."
}

// executerCommandes : séquence bornée. Genre « selon » : direct
// d'abord, admin seulement si Windows refuse (code 11).
func (m *Moteur) executerCommandes(commandes []Commande) ResultatExec {
	var dernier ResultatExec
	for _, cmd := range commandes {
		res, err := m.executerUne(cmd)
		dernier = res
		if err != nil || res.RefusUAC || res.DelaiDepasse || res.Code != codeOK {
			if err != nil && !res.RefusUAC && !res.DelaiDepasse && res.Code == 0 {
				dernier.Code = codeEchec
				if errors.Is(err, errIndisponible) {
					dernier.Code = codeAccesRefuse
				}
			}
			return dernier
		}
	}
	return dernier
}

func (m *Moteur) executerUne(cmd Commande) (ResultatExec, error) {
	ctx, annuler := context.WithTimeout(context.Background(), cmd.Delai)
	defer annuler()
	if cmd.Genre == "selon" {
		direct := cmd
		direct.Genre = "direct"
		res, err := m.deps.Executeur(ctx, direct)
		if err == nil && res.Code == codeAccesRefuse && !res.RefusUAC {
			admin := cmd
			admin.Genre = "admin"
			ctx2, annuler2 := context.WithTimeout(context.Background(), cmd.Delai)
			defer annuler2()
			return m.deps.Executeur(ctx2, admin)
		}
		return res, err
	}
	return m.deps.Executeur(ctx, cmd)
}

// verifierApres : relecture de l'état réel, jusqu'à
// DelaiVerification. Jamais « réparé » sur le seul code de retour.
func (m *Moteur) verifierApres(panne Panne, reparationID string, exec ResultatExec, annulation bool) (string, string) {
	if exec.RefusUAC {
		m.diagnostiquer([]string{panne.Domaine}, false)
		return ResultatRefuse, "Windows a demandé les droits d'administrateur et la fenêtre a été refusée : rien n'a changé."
	}
	switch exec.Code {
	case codeAccesRefuse:
		m.diagnostiquer([]string{panne.Domaine}, false)
		return ResultatRefuse, "Windows a refusé : rien n'a changé."
	case codePointRestaur:
		m.diagnostiquer([]string{panne.Domaine}, false)
		return ResultatRefuse, "Point de restauration impossible à prouver (protection du système peut-être désactivée) : le pilote n'a pas été touché."
	case codeEmpreinte:
		m.diagnostiquer([]string{panne.Domaine}, false)
		return ResultatRefuse, "La réparation a été modifiée avant son lancement : rien n'a été exécuté."
	case codeRegleRefusee:
		m.diagnostiquer([]string{panne.Domaine}, false)
		return ResultatRefuse, "Cette réparation n'est pas autorisée sur ce PC (version de Windows ou type d'appareil) : rien n'a changé, utilise la page Windows."
	}

	if annulation {
		// Chaque retour en arrière relit lui-même l'état obtenu (script
		// ou pc.py) : code 0 = ancien état relu. Tout autre code = non
		// prouvé, et on le dit sans attendre.
		m.diagnostiquer([]string{panne.Domaine}, false)
		switch {
		case exec.DelaiDepasse:
			return ResultatPasVerif, "Délai dépassé : je ne sais pas si l'ancien état est revenu."
		case exec.Code == codeOK:
			return ResultatAnnule, "Ancien état remis et vérifié par relecture."
		}
		return ResultatPasVerif, "L'ancien état n'a pas pu être remis, ou je n'ai pas pu le relire."
	}

	// Échéance en temps réel (pas l'horloge injectable, qui peut
	// être figée en test) : la relecture est bornée à 30 s.
	deadline := time.Now().Add(m.deps.DelaiVerification)
	for {
		frais := m.diagnostiquer([]string{panne.Domaine}, false)
		_, presente := trouverPanne(frais.Pannes, panne.ID)
		connu := len(frais.Inconnus) == 0
		if connu && !presente {
			return ResultatRepare, "État relu : la panne n'est plus là."
		}
		if !time.Now().Before(deadline) {
			switch {
			case !connu:
				return ResultatPasVerif, "Pas pu relire l'état du PC : je ne sais pas si c'est réparé."
			case exec.DelaiDepasse:
				return ResultatPasVerif, "Délai dépassé et la panne est toujours là : je ne sais pas si l'action a abouti."
			default:
				return ResultatToujours, "État relu : la panne est toujours là."
			}
		}
		time.Sleep(m.deps.PasVerification)
	}
}

// ── alertes ──────────────────────────────────────────────────────────

// fait16B : cause 16B du même fait, pour ne pas doubler la bulle
// (imprimante, appareil, écran bleu). Préfixe terminé par « : » =
// toute cause 16B de cette famille aujourd'hui.
func fait16B(p Panne) string {
	rep := ""
	if p.Reparation != nil {
		rep = p.Reparation.ID
	}
	switch {
	case rep == RepImprimanteSpooler:
		return "sante-imprimante-service"
	case rep == RepImprimanteSupprTravail || rep == RepImprimanteViderFile:
		return "sante-impression-bloquee"
	}
	return p.fait16B
}

func (m *Moteur) mettreAlertesEnAttente(pannes []Panne) {
	m.mu.Lock()
	defer m.mu.Unlock()
	for _, p := range pannes {
		if p.Gravite == "info" {
			continue // muet / volume : sur demande, sans alerte
		}
		cause := "gardien:" + p.ID
		deja := false
		for _, a := range m.alertesEnAttente {
			if a.cause == cause {
				deja = true
			}
		}
		if deja {
			continue
		}
		m.alertesEnAttente = append(m.alertesEnAttente, alerteEnAttente{
			cause: cause, fait16B: fait16B(p),
			titre: "Gardien : " + p.Titre, corps: p.Cause,
			cible: "gardien:" + p.ID, domaine: p.Domaine,
			panneID: p.ID, signature: p.signature,
			depuis: m.maintenant(),
		})
	}
}

// AlerteEnCours (lot 16C) : une alerte du Gardien attend son envoi
// (plein écran, silence démarrage/veille…) — la présence de SAM se
// tait alors, priorité à l'alerte.
func (m *Moteur) AlerteEnCours() bool {
	m.mu.Lock()
	defer m.mu.Unlock()
	return len(m.alertesEnAttente) > 0
}

// essayerAlertes : envoie ce qui peut partir. Silence
// démarrage/veille, plein écran ou coffre verrouillé = ça attend ;
// case du domaine décochée ou tout couper = on jette (pas de bulle
// périmée des heures plus tard). Une par cause et par jour : le
// collecteur système s'en charge (AlerterGardien).
func (m *Moteur) essayerAlertes() {
	if m.deps.Alerter == nil || !m.deverrouille() {
		return
	}
	maintenant := m.maintenant()
	m.mu.Lock()
	silence := !m.surveillant.peutAlerter(maintenant)
	m.mu.Unlock()
	if silence {
		return
	}
	if m.deps.PleinEcran != nil {
		if plein, err := m.deps.PleinEcran(); err == nil && plein {
			return // plein écran : l'alerte attend
		}
	}
	reglages := ReglagesGardien{}
	if m.deps.Reglages != nil {
		reglages = m.deps.Reglages()
	}
	m.mu.Lock()
	attente := m.alertesEnAttente
	m.alertesEnAttente = nil
	presentes := map[string]bool{}
	for _, p := range m.pannes {
		presentes[p.ID] = true
	}
	m.mu.Unlock()
	for _, a := range attente {
		if maintenant.Sub(a.depuis) > 12*time.Hour {
			continue
		}
		if a.panneID != "" && !presentes[a.panneID] {
			continue // réparée ou disparue pendant l'attente
		}
		if a.panneID != "" && a.signature != "" {
			// Dit maintenant, déjà dit par « Mon PC » ou case décochée :
			// dans tous les cas, ce fait ne revient pas demain.
			m.modifierInterne(func(i *interneGardien) {
				if i.FaitsVus[a.domaine] != nil {
					i.FaitsVus[a.domaine][a.panneID] = a.signature
				}
			})
		}
		if a.domaine != "" && !reglages.domaineActif(a.domaine) {
			continue
		}
		if a.domaine == "" && reglages.ToutCouper {
			continue
		}
		envoyee := m.deps.Alerter(a.cause, a.fait16B, a.titre, a.corps, a.cible)
		if envoyee && a.rappelPauseFin != "" {
			m.modifierInterne(func(i *interneGardien) { i.PauseMajRappeleePour = a.rappelPauseFin })
		}
	}
}

// verifierRappelPauseMaj : rappel 3 jours avant la fin de la pause,
// une seule fois (persisté). toutCouper coupe aussi ce rappel.
func (m *Moteur) verifierRappelPauseMaj() {
	m.mu.Lock()
	pause := m.pauseMaj
	m.mu.Unlock()
	if !pause.Active || pause.Fin.IsZero() {
		return
	}
	maintenant := m.maintenant()
	if pause.Fin.Before(maintenant) || pause.Fin.After(maintenant.Add(72*time.Hour)) {
		return
	}
	cle := pause.Fin.Format(time.RFC3339)
	if m.lireInterne().PauseMajRappeleePour == cle {
		return
	}
	m.mu.Lock()
	for _, a := range m.alertesEnAttente {
		if a.rappelPauseFin == cle {
			m.mu.Unlock()
			m.essayerAlertes()
			return
		}
	}
	m.alertesEnAttente = append(m.alertesEnAttente, alerteEnAttente{
		cause: "gardien-pause-maj", titre: "Gardien : fin de la pause des mises à jour",
		corps: "La pause des mises à jour Windows se termine le " +
			pause.Fin.Format("02/01/2006") +
			". Les corrections de sécurité attendent aussi.",
		cible: "gardien:pause-maj", depuis: maintenant, rappelPauseFin: cle,
	})
	m.mu.Unlock()
	m.essayerAlertes()
}

// ── surveillance ─────────────────────────────────────────────────────

// Demarrer : boucle de surveillance légère (2 min). Arrêt par stop.
func (m *Moteur) Demarrer(stop <-chan struct{}) {
	m.mu.Lock()
	if m.demarre {
		m.mu.Unlock()
		return
	}
	m.demarre = true
	m.mu.Unlock()
	m.ecrirePannes() // SAM ne lit pas les pannes d'une session passée
	go func() {
		defer socle.Rattraper("surveillance du PC")
		ticker := time.NewTicker(m.deps.IntervalleSurveillance)
		defer ticker.Stop()
		finPrecedente := time.Now().Round(0) // heure murale
		for {
			select {
			case <-stop:
				return
			case <-ticker.C:
			}
			// Sous Windows, l'horloge monotone de Go avance aussi pendant
			// la veille : elle ne peut pas la révéler. On compare donc
			// l'attente réelle à l'intervalle prévu, sans compter la durée
			// du contrôle précédent (un diagnostic peut être long).
			veille := time.Now().Round(0).Sub(finPrecedente) > m.deps.IntervalleSurveillance+margeVeille
			socle.Proteger("contrôle du PC", func() { m.controleLeger(veille) })
			finPrecedente = time.Now().Round(0)
		}
	}()
}

// rythmesDiagnostics : diagnostics d'arrière-plan, au plus un par passage.
// Le contrôle léger ne voit que les services et la connexion ; sans eux,
// un travail bloqué, un pilote ou un écran bleu ne serait jamais trouvé
// tout seul.
var rythmesDiagnostics = []struct {
	domaine string
	rythme  time.Duration
}{
	{DomaineWifi, time.Hour},
	{DomaineImprimante, time.Hour},
	{DomainePlantage, time.Hour},
	{DomaineSon, 12 * time.Hour},
	{DomainePilote, 12 * time.Hour},
}

// diagnosticDu : prochain diagnostic d'arrière-plan à faire, ou vide.
func (m *Moteur) diagnosticDu() string {
	m.mu.Lock()
	defer m.mu.Unlock()
	maintenant := m.maintenant()
	if !m.surveillant.peutAlerter(maintenant) || m.enCoursDiag || m.reparationEnCours != nil {
		return ""
	}
	for _, r := range rythmesDiagnostics {
		if lu, ok := m.lusLe[r.domaine]; !ok || maintenant.Sub(lu) >= r.rythme {
			return r.domaine
		}
	}
	return ""
}

// controleLeger : un passage de surveillance (testable). Diagnostic
// complet sur panne confirmée ou à son rythme ; pause MAJ relue au plus
// une fois par heure ; alertes en attente réessayées à chaque passage
// (fin de plein écran, fin de silence).
func (m *Moteur) controleLeger(veille bool) {
	if !m.deverrouille() {
		return
	}
	releve := m.deps.Sonde()
	m.mu.Lock()
	domaines := m.surveillant.observer(releve, m.maintenant(), veille)
	confirmerWifi := m.wifiAConfirmer
	m.wifiAConfirmer = false
	m.mu.Unlock()
	for _, domaine := range domaines {
		m.diagnostiquer([]string{domaine}, true)
	}
	if confirmerWifi && len(domaines) == 0 {
		// Coupure vue au passage précédent : elle n'alerte que si elle
		// est encore là (une coupure de quelques secondes se tait).
		m.diagnostiquer([]string{DomaineWifi}, true)
	} else if len(domaines) == 0 && (m.deps.PeutRelever == nil || m.deps.PeutRelever()) {
		if domaine := m.diagnosticDu(); domaine == DomaineWifi {
			resultat := m.diagnostiquer([]string{domaine}, false)
			m.mu.Lock()
			m.wifiAConfirmer = len(resultat.Pannes) > 0
			m.mu.Unlock()
		} else if domaine != "" {
			m.diagnostiquer([]string{domaine}, true)
		}
	}
	m.mu.Lock()
	majDue := m.maintenant().Sub(m.lusLe[DomaineMaj]) >= time.Hour
	m.mu.Unlock()
	if majDue {
		m.diagnostiquer([]string{DomaineMaj}, false)
	}
	m.essayerAlertes()
	m.emettre()
}

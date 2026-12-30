package outils

// Lot 19-6 : les applis choisies dans l'installateur.
//
// L'installateur écrit %LOCALAPPDATA%\MarexGen\choix-installation.json
// (contrat partagé, version 1) : profil, modules, applis choisies,
// applis_a_installer (celles qui restent à poser) et dossier. Il
// n'installe pas les applis lui-même : MarexGen-Tools le fait, par le
// moteur existant (paquet collé vérifié/repris/réparé, ou paquet
// téléchargé depuis le manifeste signé du lot 19-4), sans reposer la
// question — la personne a déjà dit oui dans l'installateur, où la
// place de chaque appli était affichée.
//
// Règles : sans licence valable, rien ne s'installe ; une appli déjà
// sur le PC (prête, déjà là, copie choisie, Browse à relier) n'est ni
// réinstallée ni touchée ; l'échec d'une appli n'arrête pas les
// autres ; sans internet, les applis sans paquet collé restent « à
// installer » et reprennent au prochain lancement ou au clic.
// applis_a_installer est mis à jour au fur et à mesure, de façon
// atomique, et une appli en est retirée quand elle est faite. Une
// case décochée (appli retirée de applis) ne désinstalle jamais rien :
// elle sort seulement de la liste à installer.
//
// SAM ne peut ni lancer MarexGen-Tools ni écrire ce fichier (motifs
// protégés côté pont, Godmode compris).

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
)

// ChoixInstallation : le fichier de choix, tel que l'installateur
// l'écrit. Lecture seule ici, sauf applis_a_installer que Tools
// met à jour (les autres champs, y compris ceux qu'il ne connaît
// pas, sont recopiés tels quels).
type ChoixInstallation struct {
	Version          int             `json:"version"`
	Profil           string          `json:"profil"`
	Modules          map[string]bool `json:"modules"`
	Applis           []string        `json:"applis"`
	ApplisAInstaller []string        `json:"applis_a_installer"`
	Dossier          string          `json:"dossier"`
}

// EtatChoix : où en sont les applis choisies, pour l'écran
// (« J'installe tes applis : 2 sur 5 »). Faites est réel : choisies
// moins restantes, relu dans le fichier à chaque fois.
type EtatChoix struct {
	Present   bool     `json:"present"`
	Total     int      `json:"total"`
	Faites    int      `json:"faites"`
	Restantes []string `json:"restantes"`
}

// ResultatChoix : le bilan d'un passage d'installation des applis
// choisies, un résultat par appli tentée, dans l'ordre choisi.
type ResultatChoix struct {
	Total     int        `json:"total"`
	Faites    int        `json:"faites"`
	Restantes []string   `json:"restantes"`
	Resultats []Resultat `json:"resultats"`
	Message   string     `json:"message"`
}

// ChoixParDefaut : %LOCALAPPDATA%\MarexGen\choix-installation.json,
// à côté de l'état partagé et de la licence.
func ChoixParDefaut() string {
	return filepath.Join(filepath.Dir(EtatParDefaut()), "choix-installation.json")
}

// cheminChoix : le fichier de choix du service (à côté de l'état
// partagé par défaut, même dossier MarexGen).
func (s *Service) cheminChoix() string {
	if s.ChoixChemin != "" {
		return s.ChoixChemin
	}
	return filepath.Join(filepath.Dir(s.EtatChemin), "choix-installation.json")
}

// LireChoix lit le fichier de choix. Absent : present faux, pas
// d'erreur (PC installé avant ce lot, ou rien de choisi). Abîmé ou
// d'une version inconnue : erreur, on n'y touche pas.
func LireChoix(chemin string) (choix ChoixInstallation, present bool, err error) {
	brut, err := os.ReadFile(chemin)
	if os.IsNotExist(err) {
		return ChoixInstallation{}, false, nil
	}
	if err != nil {
		return ChoixInstallation{}, false, err
	}
	if err := json.Unmarshal(brut, &choix); err != nil {
		return ChoixInstallation{}, true, fmt.Errorf("choix illisible : %w", err)
	}
	if choix.Version != 1 {
		return ChoixInstallation{}, true,
			fmt.Errorf("choix de version inconnue : %d", choix.Version)
	}
	return choix, true, nil
}

// choisies : les applis retenues, sans doublon, dans l'ordre du
// fichier. Si applis est vide mais applis_a_installer non (fichier
// écrit par une version qui ne notait que l'attente), l'attente fait
// foi : mieux vaut installer ce qui était demandé que rien.
func (c ChoixInstallation) choisies() []string {
	source := c.Applis
	if len(source) == 0 {
		source = c.ApplisAInstaller
	}
	vues := map[string]bool{}
	var ids []string
	for _, id := range source {
		if id == "" || vues[id] {
			continue
		}
		vues[id] = true
		ids = append(ids, id)
	}
	return ids
}

// restantes : les choisies encore dans applis_a_installer, dans
// l'ordre choisi. Une appli décochée depuis (retirée de applis) n'y
// est plus : elle ne sera ni installée ni désinstallée.
func (c ChoixInstallation) restantes() []string {
	enAttente := map[string]bool{}
	for _, id := range c.ApplisAInstaller {
		enAttente[id] = true
	}
	var ids []string
	for _, id := range c.choisies() {
		if enAttente[id] {
			ids = append(ids, id)
		}
	}
	return ids
}

// EtatApplisChoisies relit le fichier de choix et dit où on en est.
// Fichier absent ou illisible : rien à montrer, rien à installer.
func (s *Service) EtatApplisChoisies() EtatChoix {
	choix, present, err := LireChoix(s.cheminChoix())
	if !present || err != nil {
		if err != nil {
			s.journal("applis choisies : %v", err)
		}
		return EtatChoix{Restantes: []string{}}
	}
	restantes := choix.restantes()
	if restantes == nil {
		restantes = []string{}
	}
	total := len(choix.choisies())
	return EtatChoix{
		Present:   true,
		Total:     total,
		Faites:    total - len(restantes),
		Restantes: restantes,
	}
}

// InstallerApplisChoisies pose les applis choisies encore en attente,
// sans reposer la question. Un passage à la fois (l'appelant tient le
// verrou de travail). Licence refusée : rien n'est tenté, l'attente
// reste telle quelle.
func (s *Service) InstallerApplisChoisies() ResultatChoix {
	etat := s.EtatApplisChoisies()
	bilan := ResultatChoix{
		Total:     etat.Total,
		Faites:    etat.Faites,
		Restantes: etat.Restantes,
		Resultats: []Resultat{},
	}
	if !etat.Present || len(etat.Restantes) == 0 {
		return bilan
	}
	if s.RefusLicence != nil {
		if refus := s.RefusLicence(); refus != "" {
			bilan.Message = refus
			s.journal("applis choisies : rien installé, licence refusée")
			return bilan
		}
	}

	enAttente := append([]string{}, etat.Restantes...)
	// Une appli décochée depuis l'installation sort de l'attente
	// dès maintenant, sans rien désinstaller.
	s.noterAttente(enAttente)

	for _, id := range etat.Restantes {
		resultat := s.installerChoisie(id)
		bilan.Resultats = append(bilan.Resultats, resultat)
		if resultatFaite(resultat) {
			enAttente = retirer(enAttente, id)
			// Au fur et à mesure : si la fenêtre se ferme au milieu,
			// ce qui est fait est noté, le reste reprendra.
			s.noterAttente(enAttente)
		}
	}

	apres := s.EtatApplisChoisies()
	bilan.Faites = apres.Faites
	bilan.Restantes = apres.Restantes
	if len(bilan.Restantes) == 0 {
		bilan.Message = "Tes applis sont installées."
	} else {
		bilan.Message = "Certaines applis restent à installer. " +
			"Vérifie ta connexion, puis clique pour réessayer."
	}
	s.journal("applis choisies : %d sur %d, %d restante(s)",
		bilan.Faites, bilan.Total, len(bilan.Restantes))
	return bilan
}

// resultatFaite : l'appli est là, on la retire de l'attente. Hex
// « installateur terminé mais introuvable » (OK, état problème) reste
// en attente : elle n'est pas là.
func resultatFaite(r Resultat) bool {
	return r.OK && (r.Etat == EtatPret || r.Etat == EtatDejaPC ||
		r.Etat == EtatCopie || r.Etat == EtatARelier)
}

// installerChoisie pose une appli choisie par le moteur existant :
// déjà là = on n'y touche pas ; paquet collé (Tools complet, clé
// USB) = sans internet ; sinon paquet téléchargé depuis le manifeste
// signé, sans redemander confirmation (déjà dit oui, place affichée
// dans l'installateur). Sans internet, elle reste « à installer ».
func (s *Service) installerChoisie(id string) Resultat {
	o, ok := Trouver(s.Catalogue, id)
	if !ok {
		s.journal("applis choisies : %q inconnue du catalogue, laissée en attente", id)
		return Resultat{ID: id, Etat: EtatProbleme,
			Message: "Je ne connais pas cette appli. Elle reste à installer."}
	}
	vue := s.vue(o, mustEtat(s))
	switch vue.Etat {
	case EtatPret, EtatDejaPC, EtatCopie, EtatARelier:
		// Déjà sur le PC : ni réinstallée, ni touchée, ni mise à jour.
		s.progression(id, 100, EtapePret)
		return Resultat{ID: id, OK: true, Etat: vue.Etat,
			Message: o.Nom + " est déjà là."}
	}
	if s.Paquets != nil {
		if _, present := s.Paquets.Entree(id); present {
			return s.Installer(id)
		}
	}
	// Paquet absent de ce fichier : téléchargement signé (lot 19-4).
	// Le manifeste est relu pour connaître version et taille signées ;
	// la confirmation de taille a déjà eu lieu dans l'installateur.
	manifeste, err := s.lireManifesteDistant()
	if err != nil {
		s.progression(id, PourcentInconnu, "")
		if errors.Is(err, errVerificationMAJ) {
			s.retenirManifeste(nil)
			s.journal("%s : %v", o.Nom, err)
			return Resultat{ID: id, Etat: EtatProbleme,
				Message: "Le fichier reçu pour " + o.Nom + " n'est pas valable. Elle reste à installer."}
		}
		s.journal("%s : pas d'internet pour la télécharger (%v)", o.Nom, err)
		return Resultat{ID: id, Etat: EtatProbleme,
			Message: "Pas d'internet pour l'instant : " + o.Nom +
				" reste à installer. MarexGen marche quand même ; " +
				"clique pour réessayer quand tu seras connecté."}
	}
	s.retenirManifeste(manifeste)
	distant, fichier, ok := manifeste.OutilDistant(id)
	if !ok {
		s.progression(id, PourcentInconnu, "")
		return Resultat{ID: id, Etat: EtatProbleme,
			Message: o.Nom + " n'est pas proposée au téléchargement pour le moment. Elle reste à installer."}
	}
	return s.TelechargerInstaller(id, distant.Version, fichier.Taille)
}

// noterAttente réécrit applis_a_installer, atomiquement, en gardant
// tous les autres champs du fichier tels quels (profil, modules,
// applis, dossier, et tout champ futur). Échec : journalisé, jamais
// bloquant — au pire l'appli sera revérifiée au prochain passage et
// trouvée déjà là.
func (s *Service) noterAttente(enAttente []string) {
	chemin := s.cheminChoix()
	brut, err := os.ReadFile(chemin)
	if err != nil {
		s.journal("applis choisies : attente non notée : %v", err)
		return
	}
	var champs map[string]json.RawMessage
	if err := json.Unmarshal(brut, &champs); err != nil {
		s.journal("applis choisies : attente non notée : %v", err)
		return
	}
	if enAttente == nil {
		enAttente = []string{}
	}
	attente, err := json.Marshal(enAttente)
	if err != nil {
		return
	}
	champs["applis_a_installer"] = attente
	nouveau, err := json.MarshalIndent(champs, "", "  ")
	if err != nil {
		return
	}
	nouveau = append(nouveau, '\n')
	if err := ecrireAtomique(chemin, nouveau); err != nil {
		s.journal("applis choisies : attente non notée : %v", err)
	}
}

// ecrireAtomique : fichier provisoire dans le même dossier, sync,
// renommage. Un arrêt au milieu laisse l'ancien fichier.
func ecrireAtomique(chemin string, contenu []byte) error {
	dossier := filepath.Dir(chemin)
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		return err
	}
	tmp, err := os.CreateTemp(dossier, ".choix-*.json.tmp")
	if err != nil {
		return err
	}
	nomTmp := tmp.Name()
	defer os.Remove(nomTmp) // sans effet si le renommage a réussi
	if _, err := tmp.Write(contenu); err != nil {
		tmp.Close()
		return err
	}
	if err := tmp.Sync(); err != nil {
		tmp.Close()
		return err
	}
	if err := tmp.Close(); err != nil {
		return err
	}
	return os.Rename(nomTmp, chemin)
}

func retirer(ids []string, id string) []string {
	var gardes []string
	for _, autre := range ids {
		if autre != id {
			gardes = append(gardes, autre)
		}
	}
	return gardes
}

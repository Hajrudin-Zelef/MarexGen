package gardien

// Fichiers du Gardien, dans <données>/gardien :
//   - pannes.json : dernier diagnostic (écriture atomique, sans
//     donnée personnelle : les pannes de la partie A n'en portent
//     pas et la cible n'est pas exportée, donc pas sérialisée) ;
//   - journal.jsonl : date, panne, réparation, résultat, 200 lignes
//     au plus ;
//   - ancien-etat.json : ancien état enregistré AVANT chaque
//     réparation annulable, pour que « Annuler » survive à un
//     redémarrage de l'appli ;
//   - interne.json : mémoire du moteur (rappel pause MAJ déjà fait).

import (
	"bufio"
	"encoding/json"
	"os"
	"path/filepath"
	"sync"
	"time"
)

const journalMaxLignes = 200

var verrouFichiersGardien sync.Mutex

// ecrireAtomiqueGardien : .tmp puis renommage, quelques essais
// espacés (sous Windows, un lecteur peut tenir le fichier ouvert).
func ecrireAtomiqueGardien(chemin string, donnees []byte) error {
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		return err
	}
	tmp := chemin + ".tmp"
	if err := os.WriteFile(tmp, donnees, 0o644); err != nil {
		return err
	}
	var err error
	for essai := 0; essai < 5; essai++ {
		if err = os.Rename(tmp, chemin); err == nil {
			return nil
		}
		time.Sleep(100 * time.Millisecond)
	}
	os.Remove(tmp)
	return err
}

// fichierPannes : contenu de pannes.json (lu par SAM en lecture
// seule ; aucune cible, aucune donnée personnelle).
type fichierPannes struct {
	Version      int       `json:"version"`
	DiagnosticLe time.Time `json:"diagnosticLe,omitzero"`
	Pannes       []Panne   `json:"pannes"`
	Inconnus     []string  `json:"inconnus"`
	PauseMaj     PauseMaj  `json:"pauseMaj"`
}

func (m *Moteur) ecrirePannes() {
	m.mu.Lock()
	f := fichierPannes{
		Version:      1,
		DiagnosticLe: m.diagnosticComplet(),
		Pannes:       append([]Panne{}, m.pannes...),
		Inconnus:     append([]string{}, m.inconnus...),
		PauseMaj:     m.pauseMaj,
	}
	m.mu.Unlock()
	if f.Pannes == nil {
		f.Pannes = []Panne{}
	}
	if f.Inconnus == nil {
		f.Inconnus = []string{}
	}
	if brut, err := json.MarshalIndent(f, "", " "); err == nil {
		_ = ecrireAtomiqueGardien(filepath.Join(m.dossier, "pannes.json"), brut)
	}
}

// ligneJournal : format disque du journal (le titre est celui de la
// panne, texte du catalogue Go, jamais une donnée du PC).
type ligneJournal struct {
	Date         time.Time `json:"date"`
	PanneID      string    `json:"panneId"`
	Titre        string    `json:"titre"`
	ReparationID string    `json:"reparationId"`
	Resultat     string    `json:"resultat"`
}

func (m *Moteur) journaliser(panneID, titre, reparationID, resultat string) {
	ligne := ligneJournal{
		Date: m.maintenant(), PanneID: panneID, Titre: titre,
		ReparationID: reparationID, Resultat: resultat,
	}
	brut, err := json.Marshal(ligne)
	if err != nil {
		return
	}
	verrouFichiersGardien.Lock()
	defer verrouFichiersGardien.Unlock()
	chemin := filepath.Join(m.dossier, "journal.jsonl")
	lignes := lireLignesJournal(chemin)
	lignes = append(lignes, brut)
	if len(lignes) > journalMaxLignes {
		lignes = lignes[len(lignes)-journalMaxLignes:]
	}
	var tout []byte
	for _, l := range lignes {
		tout = append(tout, l...)
		tout = append(tout, '\n')
	}
	_ = ecrireAtomiqueGardien(chemin, tout)
}

func lireLignesJournal(chemin string) [][]byte {
	f, err := os.Open(chemin)
	if err != nil {
		return nil
	}
	defer f.Close()
	var lignes [][]byte
	lecteur := bufio.NewScanner(f)
	lecteur.Buffer(make([]byte, 64*1024), 1<<20)
	for lecteur.Scan() {
		l := lecteur.Bytes()
		if len(l) == 0 {
			continue
		}
		var v ligneJournal
		if json.Unmarshal(l, &v) != nil {
			continue // ligne abîmée : ignorée, jamais bloquante
		}
		lignes = append(lignes, append([]byte(nil), l...))
	}
	return lignes
}

// dernieresReparations : les n dernières lignes, plus récentes
// d'abord, avec Annulable calculé depuis l'ancien état persisté.
func (m *Moteur) dernieresReparations(n int) []EntreeJournal {
	verrouFichiersGardien.Lock()
	lignes := lireLignesJournal(filepath.Join(m.dossier, "journal.jsonl"))
	verrouFichiersGardien.Unlock()
	anciens := m.lireAnciensEtats()
	vues := map[string]bool{} // « Annuler » sur la dernière ligne de la panne seulement
	sorties := []EntreeJournal{}
	for i := len(lignes) - 1; i >= 0 && len(sorties) < n; i-- {
		var v ligneJournal
		if json.Unmarshal(lignes[i], &v) != nil {
			continue
		}
		_, annulable := anciens[v.PanneID]
		sorties = append(sorties, EntreeJournal{
			Date: v.Date, PanneID: v.PanneID, Titre: v.Titre,
			ReparationID: v.ReparationID, Resultat: v.Resultat,
			Annulable: annulable && !vues[v.PanneID] && v.Resultat != ResultatAnnule,
		})
		vues[v.PanneID] = true
	}
	return sorties
}

// ancienEtat : ce qu'il faut pour annuler une réparation, enregistré
// avant l'action. La cible ne contient que ce que le diagnostic a lu
// pour agir (nom d'imprimante, identifiant d'appareil, anciennes
// valeurs) : jamais SSID, IP, MAC, titre de document ni chemin.
type ancienEtat struct {
	PanneID      string          `json:"panneId"`
	ReparationID string          `json:"reparationId"`
	Titre        string          `json:"titre"`
	Date         time.Time       `json:"date"`
	Cible        cibleReparation `json:"cible"`
}

func (m *Moteur) lireAnciensEtats() map[string]ancienEtat {
	sortie := map[string]ancienEtat{}
	brut, err := os.ReadFile(filepath.Join(m.dossier, "ancien-etat.json"))
	if err != nil {
		return sortie
	}
	var liste []ancienEtat
	if json.Unmarshal(brut, &liste) != nil {
		return sortie
	}
	for _, a := range liste {
		if a.PanneID != "" {
			sortie[a.PanneID] = a
		}
	}
	return sortie
}

func (m *Moteur) sauverAnciensEtats(anciens map[string]ancienEtat) {
	liste := make([]ancienEtat, 0, len(anciens))
	for _, a := range anciens {
		liste = append(liste, a)
	}
	if brut, err := json.MarshalIndent(liste, "", " "); err == nil {
		_ = ecrireAtomiqueGardien(filepath.Join(m.dossier, "ancien-etat.json"), brut)
	}
}

// interneGardien : mémoire persistée du moteur.
type interneGardien struct {
	// PauseMajRappeleePour : date de fin de pause déjà rappelée
	// (une seule fois par pause, section 7 du brief).
	PauseMajRappeleePour string `json:"pauseMajRappeleePour,omitempty"`
	// FaitsVus : par domaine, panne -> signature déjà dite ou déjà vue.
	// Domaine absent = premier relevé : rien n'alerte sur l'ancien.
	FaitsVus map[string]map[string]string `json:"faitsVus,omitempty"`
}

func (m *Moteur) lireInterne() interneGardien {
	var in interneGardien
	brut, err := os.ReadFile(filepath.Join(m.dossier, "interne.json"))
	if err == nil {
		_ = json.Unmarshal(brut, &in)
	}
	return in
}

func (m *Moteur) sauverInterne(in interneGardien) {
	if brut, err := json.MarshalIndent(in, "", " "); err == nil {
		_ = ecrireAtomiqueGardien(filepath.Join(m.dossier, "interne.json"), brut)
	}
}

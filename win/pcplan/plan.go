// Package pcplan : plans d'action PC tenus par MarexGen (lot 16d).
package pcplan

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"sync"
	"time"
)

type Plan struct {
	ID    string `json:"id"`
	Type  string `json:"type"`
	Quand string `json:"quand"`
	Cree  string `json:"cree"`
}

var reID = regexp.MustCompile(`^[0-9a-f]{16,32}$`)
var types = map[string]bool{"arret": true, "redemarrage": true, "wifi_on": true, "bluetooth_on": true}

func ValiderPlan(p Plan, maintenant time.Time) (time.Time, error) {
	if !reID.MatchString(p.ID) {
		return time.Time{}, errors.New("identifiant invalide")
	}
	if !types[p.Type] {
		return time.Time{}, errors.New("type de plan refusé")
	}
	quand, err := time.Parse(time.RFC3339, p.Quand)
	if err != nil {
		return time.Time{}, errors.New("date du plan invalide")
	}
	cree, err := time.Parse(time.RFC3339, p.Cree)
	if err != nil {
		return time.Time{}, errors.New("date de création invalide")
	}
	delta := quand.Sub(cree)
	if p.Type == "arret" || p.Type == "redemarrage" {
		if delta < 2*time.Minute || delta > 24*time.Hour {
			return time.Time{}, errors.New("arrêt ou redémarrage entre 2 minutes et 24 heures")
		}
	} else if delta > 24*time.Hour {
		return time.Time{}, errors.New("retour automatique hors limites")
	}
	if quand.Before(maintenant.Add(-24*time.Hour)) || cree.After(maintenant.Add(time.Minute)) {
		return time.Time{}, errors.New("horaire de plan invalide")
	}
	return quand, nil
}

func decoderStrict(brut []byte) ([]Plan, error) {
	var liste []Plan
	if err := json.Unmarshal(brut, &liste); err != nil {
		return nil, err
	}
	// Champs inconnus : on relit chaque objet en map pour les refuser.
	var maps []map[string]json.RawMessage
	if err := json.Unmarshal(brut, &maps); err != nil {
		return nil, err
	}
	for _, m := range maps {
		for k := range m {
			if k != "id" && k != "type" && k != "quand" && k != "cree" {
				return nil, errors.New("champ inconnu dans un plan")
			}
		}
	}
	return liste, nil
}

type Notifier func(titre, corps, actionArgs string) bool
type Executeur func(p Plan) error

type Surveillant struct {
	Dossier    string
	Notifier   Notifier
	Executer   Executeur
	Maintenant func() time.Time
	mu         sync.Mutex
	premier    bool
	notifies   map[string]bool
	finis      map[string]bool
}

func Nouveau(dossier string, notifier Notifier, executer Executeur) *Surveillant {
	return &Surveillant{Dossier: dossier, Notifier: notifier, Executer: executer,
		Maintenant: time.Now, notifies: map[string]bool{}, finis: map[string]bool{}}
}

func (s *Surveillant) chemin(nom string) string { return filepath.Join(s.Dossier, "pc", nom) }

func ecrireAtomique(chemin string, v any) error {
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		return err
	}
	brut, err := json.MarshalIndent(v, "", " ")
	if err != nil {
		return err
	}
	tmp := chemin + ".tmp"
	if err := os.WriteFile(tmp, brut, 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, chemin)
}

func (s *Surveillant) lirePlans() []Plan {
	brut, err := os.ReadFile(s.chemin("plans.json"))
	if err != nil {
		return nil
	}
	liste, err := decoderStrict(brut)
	if err != nil {
		// Fichier invalide : on refuse tout (le plan sera retiré au tick).
		return []Plan{{ID: "invalide", Type: "invalide"}}
	}
	return liste
}

func (s *Surveillant) accuses() map[string]string {
	var m map[string]string
	brut, err := os.ReadFile(s.chemin("accuses.json"))
	if err != nil {
		return map[string]string{}
	}
	if json.Unmarshal(brut, &m) != nil || m == nil {
		return map[string]string{}
	}
	return m
}

func (s *Surveillant) ecrireAccuses(m map[string]string) {
	_ = ecrireAtomique(s.chemin("accuses.json"), m)
}

func (s *Surveillant) Annuler(id string) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	plans := s.lirePlans()
	var gardes []Plan
	trouve := false
	for _, p := range plans {
		if p.ID == id {
			trouve = true
			continue
		}
		gardes = append(gardes, p)
	}
	if trouve {
		_ = ecrireAtomique(s.chemin("plans.json"), gardes)
		acc := s.accuses()
		delete(acc, id)
		s.ecrireAccuses(acc)
	}
	return trouve
}

// Tick : une passe (testable). Au premier tick, les arrêts/redémarrages
// restants sont annulés (jamais rejoués) ; les retours radio en retard sont
// exécutés.
func (s *Surveillant) Tick() {
	s.mu.Lock()
	defer s.mu.Unlock()
	maintenant := s.Maintenant()
	plans := s.lirePlans()
	premier := !s.premier
	s.premier = true
	accuses := s.accuses()
	var gardes []Plan
	for _, p := range plans {
		quand, err := ValiderPlan(p, maintenant)
		if err != nil {
			continue // plan refusé : retiré
		}
		if premier && (p.Type == "arret" || p.Type == "redemarrage") {
			continue // app fermée entre-temps : annulé, jamais rejoué
		}
		if premier && (p.Type == "wifi_on" || p.Type == "bluetooth_on") && maintenant.Before(quand) {
			// Pas encore dû : on continue à le suivre (mais pas d'ack ancien).
			gardes = append(gardes, p)
			continue
		}
		if _, ok := accuses[p.ID]; !ok {
			if s.Notifier == nil || !s.Notifier("MarexGen — plan PC accepté", "Action programmée : "+libellePlan(p), "pc-annuler:"+p.ID) {
				continue // bulle impossible : pas d'ack, pas d'action
			}
			accuses[p.ID] = maintenant.Format(time.RFC3339)
			s.ecrireAccuses(accuses)
		}
		if p.Type == "arret" || p.Type == "redemarrage" {
			if maintenant.Before(quand.Add(-time.Minute)) {
				gardes = append(gardes, p)
				continue
			}
			if !s.notifies[p.ID] {
				ok := s.Notifier != nil && s.Notifier("MarexGen — "+libellePlan(p),
					"Dans 1 minute. Clique sur Annuler pour arrêter.", "pc-annuler:"+p.ID)
				if !ok {
					continue // pas de bulle d'avertissement = pas d'arrêt
				}
				s.notifies[p.ID] = true
			}
			if !maintenant.Before(quand) {
				if s.Executer != nil {
					_ = s.Executer(p)
				}
				delete(accuses, p.ID)
				s.ecrireAccuses(accuses)
				continue
			}
			gardes = append(gardes, p)
			continue
		}
		// wifi_on / bluetooth_on
		if maintenant.Before(quand) {
			gardes = append(gardes, p)
			continue
		}
		if s.Executer != nil {
			_ = s.Executer(p)
		}
		delete(accuses, p.ID)
		s.ecrireAccuses(accuses)
	}
	// Nettoie aussi les plans invalides/retirés du fichier.
	_ = ecrireAtomique(s.chemin("plans.json"), gardes)
}

func libellePlan(p Plan) string {
	switch p.Type {
	case "arret":
		return "arrêt du PC"
	case "redemarrage":
		return "redémarrage du PC"
	case "wifi_on":
		return "rallumer le Wi-Fi"
	case "bluetooth_on":
		return "rallumer le Bluetooth"
	}
	return strings.TrimSpace(p.Type)
}

func (s *Surveillant) Demarrer(stop <-chan struct{}) {
	go func() {
		t := time.NewTicker(500 * time.Millisecond)
		defer t.Stop()
		for {
			select {
			case <-stop:
				return
			case <-t.C:
				s.Tick()
			}
		}
	}()
}

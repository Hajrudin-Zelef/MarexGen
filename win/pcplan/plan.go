// Package pcplan : plans d'action PC tenus par MarexGen (lot 16d).
package pcplan

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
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
	Dossier       string
	Notifier      Notifier
	Executer      Executeur
	Maintenant    func() time.Time
	DelaiRadio    time.Duration
	EssaisRadio   int
	mu            sync.Mutex
	premier       bool
	avertiA       map[string]time.Time
	prochainEssai map[string]time.Time
	enCours       map[string]bool
}

func Nouveau(dossier string, notifier Notifier, executer Executeur) *Surveillant {
	return &Surveillant{
		Dossier: dossier, Notifier: notifier, Executer: executer,
		Maintenant: func() time.Time { return time.Now().Round(0) },
		DelaiRadio: 2 * time.Second, EssaisRadio: 3,
		avertiA: map[string]time.Time{}, prochainEssai: map[string]time.Time{},
		enCours: map[string]bool{},
	}
}

func (s *Surveillant) maintenant() time.Time {
	if s.Maintenant != nil {
		return s.Maintenant()
	}
	return time.Now().Round(0)
}

func (s *Surveillant) chemin(nom string) string { return filepath.Join(s.Dossier, "pc", nom) }

// verrou : même protocole que verrou_fichier() de rappels.py (O_EXCL, péremption 10 s).
func verrou(chemin string) (func(), error) {
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		return nil, err
	}
	l := chemin + ".lock"
	for i := 0; i < 100; i++ {
		f, err := os.OpenFile(l, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
		if err == nil {
			fmt.Fprint(f, os.Getpid())
			f.Close()
			return func() { _ = os.Remove(l) }, nil
		}
		if st, e := os.Stat(l); e == nil && time.Since(st.ModTime()) > 10*time.Second {
			_ = os.Remove(l)
			continue
		}
		time.Sleep(20 * time.Millisecond)
	}
	return nil, errors.New("plans occupés")
}

func ecrireAtomique(chemin string, v any) error {
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		return err
	}
	brut, err := json.MarshalIndent(v, "", " ")
	if err != nil {
		return err
	}
	tmp, err := os.CreateTemp(filepath.Dir(chemin), filepath.Base(chemin)+".tmp-*")
	if err != nil {
		return err
	}
	tmpNom := tmp.Name()
	if _, err := tmp.Write(brut); err != nil {
		tmp.Close()
		_ = os.Remove(tmpNom)
		return err
	}
	if err := tmp.Close(); err != nil {
		_ = os.Remove(tmpNom)
		return err
	}
	if err := os.Rename(tmpNom, chemin); err != nil {
		_ = os.Remove(tmpNom)
		return err
	}
	return nil
}

func ecrirePlansSiChange(chemin string, original []byte, existe bool, plans []Plan) error {
	if plans == nil {
		plans = []Plan{}
	}
	if !existe && len(plans) == 0 {
		return nil
	}
	nouveau, err := json.MarshalIndent(plans, "", " ")
	if err != nil {
		return err
	}
	if existe && bytes.Equal(nouveau, original) {
		return nil
	}
	return ecrireAtomique(chemin, plans)
}

func (s *Surveillant) lirePlansAvecBrut(chemin string) ([]Plan, []byte, bool, error) {
	brut, err := os.ReadFile(chemin)
	if os.IsNotExist(err) {
		return []Plan{}, nil, false, nil
	}
	if err != nil {
		return []Plan{}, nil, false, err
	}
	liste, err := decoderStrict(brut)
	if err != nil {
		// Fichier invalide : on refuse tout (retiré au tick).
		return []Plan{}, brut, true, nil
	}
	if liste == nil {
		liste = []Plan{}
	}
	return liste, brut, true, nil
}

func (s *Surveillant) lirePlans() []Plan {
	brut, err := os.ReadFile(s.chemin("plans.json"))
	if err != nil {
		return nil
	}
	liste, err := decoderStrict(brut)
	if err != nil {
		return nil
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
	chemin := s.chemin("plans.json")
	liberer, err := verrou(chemin)
	if err != nil {
		return false
	}
	defer liberer()
	plans, brut, existe, err := s.lirePlansAvecBrut(chemin)
	if err != nil {
		return false
	}
	var gardes []Plan
	trouve := false
	for _, p := range plans {
		if p.ID == id {
			trouve = true
			continue
		}
		gardes = append(gardes, p)
	}
	if !trouve {
		return false
	}
	_ = ecrirePlansSiChange(chemin, brut, existe, gardes)
	acc := s.accuses()
	if _, ok := acc[id]; ok {
		delete(acc, id)
		s.ecrireAccuses(acc)
	}
	delete(s.avertiA, id)
	delete(s.prochainEssai, id)
	delete(s.enCours, id)
	return true
}

func (s *Surveillant) notifier(titre, corps, args string) bool {
	return s.Notifier != nil && s.Notifier(titre, corps, args)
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

func (s *Surveillant) retirerPlanSousVerrou(chemin string, brut []byte, existe bool, plans []Plan, id string, accuses map[string]string, accusesModifie *bool) {
	var gardes []Plan
	for _, q := range plans {
		if q.ID != id {
			gardes = append(gardes, q)
		}
	}
	_ = ecrirePlansSiChange(chemin, brut, existe, gardes)
	if _, ok := accuses[id]; ok {
		delete(accuses, id)
		*accusesModifie = true
	}
}

func (s *Surveillant) essayerRadio(p Plan) {
	essais := s.EssaisRadio
	if essais <= 0 {
		essais = 1
	}
	succes := false
	for i := 0; i < essais; i++ {
		if i > 0 && s.DelaiRadio > 0 {
			time.Sleep(s.DelaiRadio)
		}
		if s.Executer != nil && s.Executer(p) == nil {
			succes = true
			break
		}
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	chemin := s.chemin("plans.json")
	liberer, err := verrou(chemin)
	if err != nil {
		s.enCours[p.ID] = false
		s.prochainEssai[p.ID] = s.maintenant().Add(time.Second)
		return
	}
	defer liberer()
	plans, brut, existe, _ := s.lirePlansAvecBrut(chemin)
	accuses := s.accuses()
	modifie := false
	if succes {
		s.retirerPlanSousVerrou(chemin, brut, existe, plans, p.ID, accuses, &modifie)
		if modifie {
			s.ecrireAccuses(accuses)
		}
		delete(s.enCours, p.ID)
		delete(s.prochainEssai, p.ID)
		delete(s.avertiA, p.ID)
		return
	}
	s.enCours[p.ID] = false
	s.prochainEssai[p.ID] = s.maintenant().Add(time.Minute)
	var corps string
	if p.Type == "bluetooth_on" {
		corps = "Bluetooth non rallumé, nouvel essai dans 1 min"
	} else {
		corps = "Wi-Fi non rallumé, nouvel essai dans 1 min"
	}
	s.notifier("MarexGen — "+libellePlan(p), corps, "")
}

// Tick : une passe (testable). Au premier tick, les arrêts/redémarrages
// restants sont annulés (jamais rejoués) ; les retours radio en retard sont
// exécutés (avec 3 essais et relecture).
func (s *Surveillant) Tick() {
	s.mu.Lock()
	defer s.mu.Unlock()
	chemin := s.chemin("plans.json")
	liberer, err := verrou(chemin)
	if err != nil {
		return // verrou non pris : on saute ce tick, on ne réécrit rien
	}
	defer liberer()
	plans, brut, existe, err := s.lirePlansAvecBrut(chemin)
	if err != nil {
		return
	}
	maintenant := s.maintenant()
	premier := !s.premier
	s.premier = true
	accuses := s.accuses()
	accusesModifie := false
	gardes := []Plan{}
	for _, p := range plans {
		quand, err := ValiderPlan(p, maintenant)
		if err != nil {
			continue // plan refusé : retiré
		}
		if premier && (p.Type == "arret" || p.Type == "redemarrage") {
			delete(s.avertiA, p.ID)
			continue // app fermée entre-temps : annulé, jamais rejoué
		}
		if p.Type == "wifi_on" || p.Type == "bluetooth_on" {
			// Le retour radio ne dépend d'aucune bulle ; l'accusé est écrit
			// tout de suite sinon pc.py retire le plan au bout de 3 s.
			if _, ok := accuses[p.ID]; !ok {
				accuses[p.ID] = maintenant.Format(time.RFC3339)
				accusesModifie = true
			}
			if maintenant.Before(quand) {
				gardes = append(gardes, p)
				continue
			}
			if s.enCours[p.ID] || (!s.prochainEssai[p.ID].IsZero() && maintenant.Before(s.prochainEssai[p.ID])) {
				gardes = append(gardes, p)
				continue
			}
			s.enCours[p.ID] = true
			gardes = append(gardes, p)
			go s.essayerRadio(p)
			continue
		}
		// Arrêt / redémarrage.
		if _, ok := accuses[p.ID]; !ok {
			autre := false
			for _, q := range plans {
				if q.ID == p.ID || (q.Type != "arret" && q.Type != "redemarrage") {
					continue
				}
				if _, ok := accuses[q.ID]; ok {
					autre = true
					break
				}
			}
			if autre {
				s.notifier("MarexGen — plan PC refusé", "2e arrêt refusé", "")
				continue
			}
			if !s.notifier("MarexGen — plan PC accepté", "Action programmée : "+libellePlan(p), "pc-annuler:"+p.ID) {
				continue // bulle impossible : pas d'ack, pas d'action
			}
			accuses[p.ID] = maintenant.Format(time.RFC3339)
			accusesModifie = true
		}
		if _, averti := s.avertiA[p.ID]; !averti {
			retard := maintenant.Sub(quand)
			if retard > 2*time.Minute {
				s.notifier("MarexGen — plan annulé",
					"Arrêt annulé : l'heure était dépassée de plus de 2 min (PC sorti de veille ?)", "")
				delete(accuses, p.ID)
				accusesModifie = true
				delete(s.avertiA, p.ID)
				continue
			}
			if maintenant.Before(quand.Add(-time.Minute)) {
				gardes = append(gardes, p)
				continue
			}
			if !s.notifier("MarexGen — "+libellePlan(p),
				"Dans 1 minute. Clique sur Annuler pour arrêter.", "pc-annuler:"+p.ID) {
				delete(accuses, p.ID)
				accusesModifie = true
				continue // pas de bulle d'avertissement = pas d'arrêt
			}
			s.avertiA[p.ID] = maintenant
			gardes = append(gardes, p)
			continue
		}
		echeance := quand
		if t := s.avertiA[p.ID].Add(time.Minute); t.After(echeance) {
			echeance = t
		}
		if maintenant.Before(echeance) {
			gardes = append(gardes, p)
			continue
		}
		if maintenant.Sub(echeance) > 2*time.Minute {
			s.notifier("MarexGen — plan annulé", "Plan annulé : retard de plus de 2 min", "")
			delete(accuses, p.ID)
			accusesModifie = true
			delete(s.avertiA, p.ID)
			continue
		}
		if s.Executer != nil {
			_ = s.Executer(p)
		}
		delete(accuses, p.ID)
		accusesModifie = true
		delete(s.avertiA, p.ID)
	}
	if err := ecrirePlansSiChange(chemin, brut, existe, gardes); err != nil {
		return
	}
	if accusesModifie {
		s.ecrireAccuses(accuses)
	}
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

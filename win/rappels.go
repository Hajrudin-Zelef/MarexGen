package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"sort"
	"sync"
	"time"

	"marexgen/win/systeme"
)

// Lot 12 : rappels. Le pont (panneau) et l'agent (src/rappels.py) écrivent
// <données>/rappels.json ; l'app Go le LIT seulement, toutes les 15 s, et
// affiche une bulle à l'heure dite. Les rappels déjà affichés sont notés
// dans rappels-faits.json (seul fichier que Go écrit). Un rappel dont
// l'heure est passée AVANT le démarrage de l'app (PC éteint, app fermée)
// est « manqué » : une bulle les annonce et l'écran les liste.

const (
	intervalleRappels = 15 * time.Second
	margeManque       = time.Minute // tolérance au démarrage
)

// RappelDu : rappel à montrer (bulle + écran).
type RappelDu struct {
	ID     string `json:"id"`
	Quand  string `json:"quand"`
	Texte  string `json:"texte"`
	Manque bool   `json:"manque,omitempty"`
}

type rappelFichier struct {
	ID    string `json:"id"`
	Quand string `json:"quand"`
	Texte string `json:"texte"`
}

type surveillantRappels struct {
	dossier    string
	notifier   func(titre, corps string)
	emettre    func(nom string, donnees ...any)
	maintenant func() time.Time
	debut      time.Time
	// Lot 18-4 A : bulle avec boutons Ouvrir/Fait/Reporter (nil = bulle
	// simple), heures de silence de Présence (nil = pas de silence).
	notifierBulle func(titre, corps, alerteID string)
	silence       func(maintenant time.Time) bool
	muAgenda      sync.Mutex
	agenda        *etatAgendaSurveillance

	mu      sync.Mutex
	faits   map[string]bool
	charge  bool
	manques []RappelDu // en attente de l'écran (RappelsManques)
	// dernierAfficheLe : dernier rappel montré (lot 16C, priorité
	// rappel sur la présence de SAM).
	dernierAfficheLe time.Time
}

func nouveauSurveillantRappels(dossier string, notifier func(titre, corps string), emettre func(string, ...any)) *surveillantRappels {
	return &surveillantRappels{
		dossier: dossier, notifier: notifier, emettre: emettre,
		maintenant: time.Now, debut: time.Now(), faits: map[string]bool{},
	}
}

func (s *surveillantRappels) demarrer(stop <-chan struct{}) {
	go func() {
		ticker := time.NewTicker(intervalleRappels)
		defer ticker.Stop()
		for {
			s.verifierSansPanique()
			select {
			case <-stop:
				return
			case <-ticker.C:
			}
		}
	}()
}

func (s *surveillantRappels) verifierSansPanique() {
	defer func() {
		if r := recover(); r != nil {
			log.Printf("rappels : panique récupérée : %v", r)
		}
	}()
	s.verifier()
}

// verifier : un passage. Renvoie les rappels affichés (tests).
// Lot 18-4 A : le même passage surveille aussi l'agenda (un seul moteur).
func (s *surveillantRappels) verifier() []RappelDu {
	s.verifierAgenda()
	rappels, err := s.lireRappels()
	if err != nil {
		log.Printf("rappels : %v", err)
		return nil
	}
	maintenant := s.maintenant()
	s.mu.Lock()
	if !s.charge {
		s.chargerFaits()
		s.charge = true
	}
	var dus, manques []RappelDu
	existants := map[string]bool{}
	// Lot 18-4 A : un ancien rappel repris dans l'agenda n'est affiché
	// qu'une fois, par la surveillance agenda.
	agenda := s.etatAgenda()
	agenda.mu.Lock()
	s.elementsAgenda(agenda)
	repris := agenda.cacheRepris // remplacé en entier, jamais modifié
	agenda.mu.Unlock()
	silence := s.silence != nil && s.silence(maintenant)
	for _, r := range rappels {
		existants[r.ID] = true
		if s.faits[r.ID] || repris[r.ID] || silence {
			continue
		}
		quand, err := time.Parse(time.RFC3339, r.Quand)
		if err != nil || quand.After(maintenant) {
			continue
		}
		s.faits[r.ID] = true
		du := RappelDu{ID: r.ID, Quand: r.Quand, Texte: r.Texte}
		if quand.Before(s.debut.Add(-margeManque)) {
			du.Manque = true
			manques = append(manques, du)
		} else {
			dus = append(dus, du)
		}
	}
	change := len(dus)+len(manques) > 0
	// Oublie les ids disparus de rappels.json (fichier des faits borné).
	for id := range s.faits {
		if !existants[id] {
			delete(s.faits, id)
			change = true
		}
	}
	s.manques = append(s.manques, manques...)
	if len(dus)+len(manques) > 0 {
		s.dernierAfficheLe = maintenant
	}
	faits := make([]string, 0, len(s.faits))
	for id := range s.faits {
		faits = append(faits, id)
	}
	s.mu.Unlock()
	if change {
		sort.Strings(faits)
		if brut, err := json.Marshal(faits); err == nil {
			if err := systeme.EcrireAtomique(filepath.Join(s.dossier, "rappels-faits.json"), brut); err != nil {
				log.Printf("rappels-faits.json : %v", err)
			}
		}
	}
	for _, d := range dus {
		if s.notifier != nil {
			s.notifier("Rappel MarexGen", d.Texte)
		}
	}
	if len(manques) > 0 && s.notifier != nil {
		titre := "1 rappel manqué"
		if len(manques) > 1 {
			titre = fmt.Sprintf("%d rappels manqués", len(manques))
		}
		s.notifier(titre, manques[0].Texte)
	}
	tous := append(dus, manques...)
	if len(tous) > 0 && s.emettre != nil {
		s.emettre("rappels:du", map[string]any{"rappels": tous})
	}
	return tous
}

func (s *surveillantRappels) lireRappels() ([]rappelFichier, error) {
	brut, err := os.ReadFile(filepath.Join(s.dossier, "rappels.json"))
	if errors.Is(err, os.ErrNotExist) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	var rappels []rappelFichier
	if err := json.Unmarshal(brut, &rappels); err != nil {
		// Fichier en cours d'écriture ou abîmé : on réessaiera ; le pont le
		// met de côté s'il est vraiment illisible.
		return nil, fmt.Errorf("rappels.json illisible : %w", err)
	}
	return rappels, nil
}

// chargerFaits : appelé sous verrou.
func (s *surveillantRappels) chargerFaits() {
	brut, err := os.ReadFile(filepath.Join(s.dossier, "rappels-faits.json"))
	if err != nil {
		return
	}
	var ids []string
	if json.Unmarshal(brut, &ids) == nil {
		for _, id := range ids {
			s.faits[id] = true
		}
	}
}

// prendreManques : rappels manqués pas encore montrés à l'écran.
func (s *surveillantRappels) prendreManques() []RappelDu {
	s.mu.Lock()
	defer s.mu.Unlock()
	m := s.manques
	s.manques = nil
	if m == nil {
		return []RappelDu{}
	}
	return m
}

// ── bindings ────────────────────────────────────────────────────────────────

// RappelsManques : liste (une seule fois) des rappels manqués pendant que
// l'app ne tournait pas — l'écran les affiche au montage.
func (a *App) RappelsManques() []RappelDu {
	if a.rappels == nil {
		return []RappelDu{}
	}
	return a.rappels.prendreManques()
}

// ListerRappels / AjouterRappel / SupprimerRappel : panneau Rappels (envois
// secs, la liste revient en pont:ok {rappels}).
func (a *App) ListerRappels() {
	a.envoyer(map[string]any{"name": "rappels_lister"})
}

func (a *App) AjouterRappel(quand, texte string) {
	a.envoyer(map[string]any{"name": "rappel_ajouter", "quand": quand, "texte": texte})
}

func (a *App) SupprimerRappel(id string) {
	a.envoyer(map[string]any{"name": "rappel_supprimer", "rappel": id})
}

// AjouterTacheAvecDate / DefinirDateTache : date facultative d'une
// tâche (lot 18-4 A), anciens chemins inchangés.
func (a *App) AjouterTacheAvecDate(texte, date string) {
	a.envoyer(map[string]any{"name": "tache_ajouter", "texte": texte,
		"date": date})
}

func (a *App) DefinirDateTache(id, date string) {
	a.envoyer(map[string]any{"name": "tache_date", "tache": id,
		"date": date})
}

// dernierAffiche (lot 16C) : date du dernier rappel montré, zéro si
// aucun depuis le démarrage.
func (s *surveillantRappels) dernierAffiche() time.Time {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.dernierAfficheLe
}

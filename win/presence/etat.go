package presence

// Persistance de la présence : <données>/presence/etat.json,
// écriture atomique (systeme.EcrireAtomique, comme les actualités).
// Fichier absent ou partiel = défauts champ par champ. Fichier
// corrompu : écarté en etat.json.corrompu et défauts repris (les
// vus sont perdus, la présence ne meurt pas) ; si même l'écart
// échoue, le moteur se tait (état impossible à lire = rien).

import (
	"encoding/json"
	"errors"
	"log"
	"os"
	"path/filepath"
	"sort"
	"time"

	"marexgen/win/systeme"
)

// Bornes des listes persistées (boucles et fichier bornés).
const (
	maxVus     = 10000
	maxRefuses = 10000
	// Les vus d'infos plus vieux que ceci sont oubliés : l'article
	// a disparu des flux depuis longtemps, son id ne sert plus.
	ageMaxVuInfo = 90 * 24 * time.Hour
)

// etatDisque : forme en mémoire et sur disque (reglages complets).
type etatDisque struct {
	Version       int                  `json:"version"`
	Reglages      Reglages             `json:"reglages"`
	Vus           map[string]time.Time `json:"vus,omitempty"`
	Refuses       map[string]time.Time `json:"refuses,omitempty"`
	DerniereSorte Sorte                `json:"derniereSorte,omitempty"`
}

// reglagesPartiels : lecture tolérante — un champ absent garde son
// défaut, y compris un booléen (absent ≠ décoché) et une heure de
// nuit (0 est une heure valide).
type reglagesPartiels struct {
	Active           *bool   `json:"active"`
	FrequenceMinutes *int    `json:"frequenceMinutes"`
	NuitDebut        *int    `json:"nuitDebut"`
	NuitFin          *int    `json:"nuitFin"`
	Astuce           *bool   `json:"astuce"`
	BienEtre         *bool   `json:"bienEtre"`
	Proverbe         *bool   `json:"proverbe"`
	Info             *bool   `json:"info"`
	PauseJusqua      *string `json:"pauseJusqua"`
}

func (p reglagesPartiels) appliquer(r Reglages) Reglages {
	if p.Active != nil {
		r.Active = *p.Active
	}
	if p.FrequenceMinutes != nil {
		r.FrequenceMinutes = *p.FrequenceMinutes
	}
	if p.NuitDebut != nil {
		r.NuitDebut = *p.NuitDebut
	}
	if p.NuitFin != nil {
		r.NuitFin = *p.NuitFin
	}
	if p.Astuce != nil {
		r.Astuce = *p.Astuce
	}
	if p.BienEtre != nil {
		r.BienEtre = *p.BienEtre
	}
	if p.Proverbe != nil {
		r.Proverbe = *p.Proverbe
	}
	if p.Info != nil {
		r.Info = *p.Info
	}
	if p.PauseJusqua != nil {
		r.PauseJusqua = *p.PauseJusqua
	}
	return r.normaliser()
}

type etatFichier struct {
	Version       int                  `json:"version"`
	Reglages      reglagesPartiels     `json:"reglages"`
	Vus           map[string]time.Time `json:"vus"`
	Refuses       map[string]time.Time `json:"refuses"`
	DerniereSorte Sorte                `json:"derniereSorte"`
}

func (m *Moteur) cheminEtat() string {
	return filepath.Join(m.dossier, "etat.json")
}

// chargerVerrouille : lit etat.json une fois (m.mu tenu).
func (m *Moteur) chargerVerrouille() {
	if m.etatCharge {
		return
	}
	m.etatCharge = true
	m.etat = etatDisque{
		Version:  1,
		Reglages: ReglagesDefaut(),
		Vus:      map[string]time.Time{},
		Refuses:  map[string]time.Time{},
	}
	brut, err := os.ReadFile(m.cheminEtat())
	if errors.Is(err, os.ErrNotExist) {
		return
	}
	if err != nil {
		log.Printf("présence : etat.json illisible : %v", err)
		m.etatIllisible = true
		return
	}
	var f etatFichier
	if err := json.Unmarshal(brut, &f); err != nil {
		log.Printf("présence : etat.json corrompu : %v", err)
		// Écarter le fichier corrompu (une fois) et repartir des
		// défauts ; si l'écart échoue, se taire plutôt qu'écraser
		// un état qu'on n'a pas su lire.
		if err := os.Rename(m.cheminEtat(), m.cheminEtat()+".corrompu"); err != nil {
			log.Printf("présence : écart de etat.json impossible : %v", err)
			m.etatIllisible = true
		}
		return
	}
	m.etat.Reglages = f.Reglages.appliquer(ReglagesDefaut())
	if f.Vus != nil {
		m.etat.Vus = f.Vus
	}
	if f.Refuses != nil {
		m.etat.Refuses = f.Refuses
	}
	m.etat.DerniereSorte = f.DerniereSorte
}

// sauverVerrouille : écrit l'état (m.mu tenu). Listes bornées
// avant écriture : vus d'infos trop vieux oubliés, plus anciens
// retirés au-delà des plafonds.
func (m *Moteur) sauverVerrouille() {
	if m.etatIllisible {
		return // ne jamais écraser un état illisible
	}
	maintenant := m.maintenant()
	for id, vu := range m.etat.Vus {
		if len(id) > 5 && id[:5] == "info:" && maintenant.Sub(vu) > ageMaxVuInfo {
			delete(m.etat.Vus, id)
		}
	}
	bornerDates(m.etat.Vus, maxVus)
	bornerDates(m.etat.Refuses, maxRefuses)
	brut, err := json.MarshalIndent(m.etat, "", " ")
	if err != nil {
		log.Printf("présence : encodage etat.json : %v", err)
		return
	}
	if err := systeme.EcrireAtomique(m.cheminEtat(), brut); err != nil {
		log.Printf("présence : etat.json : %v", err)
	}
}

// bornerDates : garde les max dates les plus récentes.
func bornerDates(dates map[string]time.Time, max int) {
	if len(dates) <= max {
		return
	}
	ids := make([]string, 0, len(dates))
	for id := range dates {
		ids = append(ids, id)
	}
	sort.Slice(ids, func(i, j int) bool { return dates[ids[i]].Before(dates[ids[j]]) })
	for _, id := range ids[:len(ids)-max] {
		delete(dates, id)
	}
}

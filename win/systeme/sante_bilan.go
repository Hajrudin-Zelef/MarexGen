package systeme

// Lot 16B : bilan de la semaine calculé en local depuis activite/*.jsonl et
// l'historique de santé. Noms d'applications seulement : le titre de fenêtre
// n'est jamais désérialisé ni recopié.

import (
	"bufio"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"
)

type echantillonBilan struct {
	T         time.Time `json:"t"`
	Processus string    `json:"processus"`
}

const trouMaxBilan = 3 * time.Minute

func libelleNiveauGo(n string) string {
	switch n {
	case "vert":
		return "OK"
	case "orange":
		return "À surveiller"
	case "rouge":
		return "À corriger"
	default:
		return "Non lu"
	}
}

func rangGravite(n string) int {
	switch n {
	case "rouge":
		return 3
	case "orange":
		return 2
	case "inconnu":
		return 1
	default:
		return 0
	}
}

var nomsSectionsGo = map[string]string{
	CleMaj: "Mises à jour Windows", CleApplis: "Applications", CleSecurite: "Sécurité",
	CleDisque: "Disque", CleBatterie: "Batterie", ClePlantages: "Plantages",
	CleReseau: "Réseau", CleImprimantes: "Imprimantes", CleAppareils: "Appareils",
	ClePlace: "Place occupée",
}

func construireBilan(dossier string, etat EtatSante, maintenant time.Time) BilanSemaine {
	b := BilanSemaine{
		Jours: []JourUsage{}, Applications: []AppliUsage{},
		Ameliorations: []string{}, Degradations: []string{},
	}
	debut := time.Date(maintenant.Year(), maintenant.Month(), maintenant.Day(), 0, 0, 0, 0, maintenant.Location()).AddDate(0, 0, -6)
	b.Debut = debut.Format("2006-01-02")
	b.Fin = maintenant.Format("2006-01-02")
	appSecondes := map[string]int{}
	appNoms := map[string]string{}
	for i := 0; i < 7; i++ {
		jour := debut.AddDate(0, 0, i)
		date := jour.Format("2006-01-02")
		chemin := filepath.Join(dossier, "activite", date+".jsonl")
		lignes, err := os.Open(chemin)
		var echantillons []echantillonBilan
		if err == nil {
			sc := bufio.NewScanner(lignes)
			sc.Buffer(make([]byte, 64*1024), 1<<20)
			for sc.Scan() {
				var e echantillonBilan
				if json.Unmarshal(sc.Bytes(), &e) == nil && !e.T.IsZero() {
					echantillons = append(echantillons, e)
				}
			}
			lignes.Close()
		}
		if len(echantillons) > 0 {
			b.JoursDonnees++
		}
		sort.SliceStable(echantillons, func(a, c int) bool {
			return echantillons[a].T.Before(echantillons[c].T)
		})
		secondes := 0
		for j := 1; j < len(echantillons); j++ {
			delta := echantillons[j].T.Sub(echantillons[j-1].T)
			if delta <= 0 || delta > trouMaxBilan {
				continue // trou de plus de 3 min : pas du temps d'utilisation
			}
			sec := int(math.Round(delta.Seconds()))
			secondes += sec
			nom := propre(echantillons[j-1].Processus)
			if nom != "" {
				cle := strings.ToLower(nom)
				if _, ok := appNoms[cle]; !ok {
					appNoms[cle] = nom
				}
				appSecondes[cle] += sec
			}
		}
		b.Jours = append(b.Jours, JourUsage{Date: date, Minutes: int(math.Round(float64(secondes) / 60)), Releve: len(echantillons) > 0})
	}
	for cle, sec := range appSecondes {
		minutes := int(math.Round(float64(sec) / 60))
		if minutes <= 0 {
			continue
		}
		b.Applications = append(b.Applications, AppliUsage{Nom: appNoms[cle], Minutes: minutes})
	}
	sort.SliceStable(b.Applications, func(i, j int) bool {
		if b.Applications[i].Minutes != b.Applications[j].Minutes {
			return b.Applications[i].Minutes > b.Applications[j].Minutes
		}
		return strings.ToLower(b.Applications[i].Nom) < strings.ToLower(b.Applications[j].Nom)
	})
	if len(b.Applications) > 5 {
		b.Applications = b.Applications[:5]
	}
	b.ArretsBrutaux = etat.Plantages.Arrets7Jours
	for _, a := range etat.Plantages.Applis {
		b.Plantages += a.Nombre7Jours
	}
	// Une seule ligne par section : état au début de la semaine contre état
	// actuel. Les passages par « Non lu » ne comptent ni comme amélioration
	// ni comme dégradation (et un aller-retour ne remplit pas la page).
	debutSemaine := time.Date(maintenant.Year(), maintenant.Month(), maintenant.Day(), 0, 0, 0, 0, maintenant.Location()).AddDate(0, 0, -7)
	histParSection := map[string][]ChangementEtat{}
	for _, h := range etat.Historique {
		if h.Date.Before(debutSemaine) || h.Date.After(maintenant) {
			continue
		}
		histParSection[h.Section] = append(histParSection[h.Section], h)
	}
	for _, s := range sectionsSante {
		base := etat.baseDe(s.cle)
		if base == nil || !base.Present || base.Niveau == "absent" {
			continue
		}
		actuel := base.Niveau
		if actuel == "inconnu" || actuel == "" {
			continue
		}
		hist := histParSection[s.cle]
		sort.SliceStable(hist, func(i, j int) bool { return hist[i].Date.Before(hist[j].Date) })
		avant := actuel
		if len(hist) > 0 {
			avant = hist[0].De
		}
		if avant == "inconnu" || avant == "" || avant == actuel {
			continue
		}
		nom := nomsSectionsGo[s.cle]
		if nom == "" {
			nom = s.cle
		}
		switch {
		case rangGravite(actuel) < rangGravite(avant):
			b.Ameliorations = append(b.Ameliorations, fmt.Sprintf("%s : %s → %s.", nom,
				libelleNiveauGo(avant), libelleNiveauGo(actuel)))
		case rangGravite(actuel) > rangGravite(avant):
			b.Degradations = append(b.Degradations, fmt.Sprintf("%s : %s → %s.", nom,
				libelleNiveauGo(avant), libelleNiveauGo(actuel)))
		}
	}
	if b.JoursDonnees < 3 {
		b.Avertissement = fmt.Sprintf("Moins de 3 jours de données (%d) : le bilan est incomplet.", b.JoursDonnees)
	}
	return b
}

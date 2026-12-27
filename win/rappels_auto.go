package main

// Lot 18-4 A : échéances automatiques côté surveillance, calculées
// depuis les documents et le suivi, sans les copier (même calcul que
// agenda.py echeances_auto) : fin de validité d'un devis non accepté,
// travail bloqué ou en cours depuis 7 jours, certification qui expire
// (60 et 15 jours avant). Si la source change ou est réglée, l'alerte
// suit. Lecture mise en cache : devis relus seulement si un dossier
// bouge, au plus toutes les 5 minutes.

import (
	"crypto/sha1"
	"encoding/hex"
	"encoding/json"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

type suiviFichier struct {
	Travaux []struct {
		ID          string `json:"id"`
		Date        string `json:"date"`
		Client      string `json:"client"`
		Travail     string `json:"travail"`
		Statut      string `json:"statut"`
		NumeroDevis string `json:"numero_devis"`
	} `json:"travaux"`
	Certifications []struct {
		ID             string `json:"id"`
		Nom            string `json:"nom"`
		Statut         string `json:"statut"`
		DateExpiration string `json:"date_expiration"`
	} `json:"certifications"`
}

func (s *surveillantRappels) alertesAuto(maintenant time.Time,
	reglages ReglagesAlertes) []AlerteAgenda {
	e := s.etatAgenda()
	racineDevis := filepath.Join(s.dossier, "documents", "devis")
	cle := cleFichier(filepath.Join(s.dossier, "suivi", "suivi.json")) +
		"|" + cleFichier(racineDevis)
	if entrees, err := os.ReadDir(racineDevis); err == nil {
		for _, entree := range entrees {
			if entree.IsDir() {
				cle += "|" + cleFichier(filepath.Join(racineDevis,
					entree.Name()))
			}
		}
	}
	if cle == e.cacheAutoCle && maintenant.Sub(e.cacheAutoLe) < 5*time.Minute {
		return e.cacheAuto
	}
	e.cacheAutoCle = cle
	e.cacheAutoLe = maintenant
	e.cacheAuto = s.calculerAlertesAuto(maintenant, reglages)
	return e.cacheAuto
}

func (s *surveillantRappels) calculerAlertesAuto(maintenant time.Time,
	reglages ReglagesAlertes) []AlerteAgenda {
	aujourdhui := time.Date(maintenant.Year(), maintenant.Month(),
		maintenant.Day(), 0, 0, 0, 0, maintenant.Location())
	var suivi suiviFichier
	if brut, err := os.ReadFile(filepath.Join(s.dossier, "suivi",
		"suivi.json")); err == nil {
		_ = json.Unmarshal(brut, &suivi)
	}
	// Comme agenda.py : au-delà de 30 jours, plus signalé.
	limite := aujourdhui.AddDate(0, 0, -30)
	var sortie []AlerteAgenda
	ajouter := func(id, source, titre string, echeance time.Time) {
		debut := time.Date(echeance.Year(), echeance.Month(),
			echeance.Day(), 9, 0, 0, 0, maintenant.Location())
		sortie = append(sortie, AlerteAgenda{
			ElementID: id, Occurrence: echeance.Format("2006-01-02"),
			Titre: titre, Genre: "echeance", Source: source,
			EnRetard: echeance.Before(aujourdhui),
			typeNtfy: ntfyEcheances, debut: debut, journee: true,
			Debut: debut.Format(time.RFC3339),
		})
	}
	if reglages.autoActive("devis") {
		acceptes := map[string]bool{}
		for _, travail := range suivi.Travaux {
			if travail.Statut == "En cours" || travail.Statut == "Terminé" ||
				travail.Statut == "Bloqué" {
				acceptes[travail.NumeroDevis] = true
			}
		}
		type devisLu struct {
			version int
			numero  string
			date    string
			valid   float64
			statut  string
		}
		devis := map[string]devisLu{}
		racine := filepath.Join(s.dossier, "documents", "devis")
		annees, _ := os.ReadDir(racine)
		for _, annee := range annees {
			if !annee.IsDir() {
				continue
			}
			fichiers, _ := os.ReadDir(filepath.Join(racine, annee.Name()))
			for _, fichier := range fichiers {
				if !strings.HasSuffix(fichier.Name(), ".json") {
					continue
				}
				brut, err := os.ReadFile(filepath.Join(racine,
					annee.Name(), fichier.Name()))
				if err != nil {
					continue
				}
				var stocke struct {
					Type       string `json:"type"`
					Exemple    bool   `json:"exemple"`
					Numero     string `json:"numero"`
					NumeroBase string `json:"numero_base"`
					VersionDoc int    `json:"version_doc"`
					Donnees    struct {
						Date          string   `json:"date"`
						ValiditeJours *float64 `json:"validite_jours"`
						Statut        string   `json:"statut"`
					} `json:"donnees"`
				}
				if json.Unmarshal(brut, &stocke) != nil ||
					stocke.Exemple || stocke.Type != "devis" {
					continue
				}
				base := stocke.NumeroBase
				if base == "" {
					base = stocke.Numero
				}
				if base == "" {
					continue
				}
				valid := 15.0
				if stocke.Donnees.ValiditeJours != nil {
					valid = *stocke.Donnees.ValiditeJours
				}
				lu := devisLu{version: stocke.VersionDoc,
					numero: stocke.Numero, date: stocke.Donnees.Date,
					valid: valid, statut: stocke.Donnees.Statut}
				if ancien, ok := devis[base]; !ok ||
					lu.version >= ancien.version {
					devis[base] = lu
				}
			}
		}
		for base, lu := range devis {
			if acceptes[base] || acceptes[lu.numero] {
				continue
			}
			switch strings.ToLower(lu.statut) {
			case "accepté", "accepte", "terminé", "termine":
				continue
			}
			dateDoc, err := time.ParseInLocation("2006-01-02",
				lu.date[:min(10, len(lu.date))], maintenant.Location())
			if err != nil {
				continue
			}
			fin := dateDoc.AddDate(0, 0, int(lu.valid))
			if fin.Before(limite) {
				continue
			}
			somme := sha1.Sum([]byte(base))
			ajouter("auto-devis-"+hex.EncodeToString(somme[:5]), "devis",
				"Fin de validité du devis "+base, fin)
		}
	}
	if reglages.autoActive("travail") {
		for _, travail := range suivi.Travaux {
			if travail.Statut != "Bloqué" && travail.Statut != "En cours" {
				continue
			}
			depuis, err := time.ParseInLocation("2006-01-02",
				travail.Date[:min(10, len(travail.Date))],
				maintenant.Location())
			if err != nil {
				continue
			}
			echeance := depuis.AddDate(0, 0, 7)
			if echeance.After(aujourdhui) {
				continue
			}
			titre := "Travail " + strings.ToLower(travail.Statut) +
				" depuis 7 jours"
			if travail.Travail != "" {
				titre += " : " + travail.Travail
			}
			id := travail.ID
			if len(id) > 24 {
				id = id[:24]
			}
			ajouter("auto-travail-"+id, "travail", titre, echeance)
		}
	}
	if reglages.autoActive("certification") {
		for _, certif := range suivi.Certifications {
			if certif.Statut == "Expirée" {
				continue
			}
			expiration, err := time.ParseInLocation("2006-01-02",
				certif.DateExpiration[:min(10, len(certif.DateExpiration))],
				maintenant.Location())
			if err != nil {
				continue
			}
			if expiration.Before(limite) {
				continue
			}
			for _, jours := range []int{60, 15} {
				echeance := expiration.AddDate(0, 0, -jours)
				if echeance.After(aujourdhui.AddDate(0, 0, 90)) {
					continue
				}
				if jours == 60 && !expiration.AddDate(0, 0, -15).
					After(aujourdhui) {
					continue // l'étape des 15 jours a pris le relais
				}
				id := certif.ID
				if len(id) > 24 {
					id = id[:24]
				}
				ajouter("auto-certif-"+id+"-"+strconv.Itoa(jours),
					"certification",
					"Certification "+certif.Nom+" : expire dans "+
						strconv.Itoa(jours)+" jours le "+
						expiration.Format("2006-01-02"), echeance)
				// Un préavis n'est pas un retard.
				sortie[len(sortie)-1].EnRetard = expiration.Before(aujourdhui)
			}
		}
	}
	return sortie
}

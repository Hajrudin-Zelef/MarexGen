package main

// Rappel du soir des liens du jour (lot Actualités lecture) : intégré au
// seul moteur de rappels (verifierAgenda). Une alerte par jour à l'heure
// réglée (18 h par défaut) seulement s'il reste des liens à envoyer ;
// marqués envoyés avant l'heure, l'alerte disparaît du calcul, donc la
// programmation téléphone est annulée par la synchronisation existante.
// PC éteint à l'heure dite : le téléphone programmé sonne, sinon
// l'alerte est « manquée » et dite une fois à la prochaine ouverture
// (faits persistés). « Plus tard » = reporter-60 existant, une fois :
// un second report du même jour est refusé ici.

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"
)

const idAlerteLiensPrefixe = "liens-jour-"

func estAlerteLiens(id string) bool {
	return strings.HasPrefix(id, idAlerteLiensPrefixe)
}

// etatLiensAttente : jours et articles pas encore envoyés, lus dans
// l'état écrit par le moteur Actualités (lecture seule ici).
// avant non nul : seulement les articles ouverts avant ce moment.
func etatLiensAttente(dossier string, avant time.Time) (jours, articles int) {
	brut, err := os.ReadFile(filepath.Join(dossier, "actualites", "etat-liens.json"))
	if err != nil {
		return 0, 0
	}
	var etat struct {
		Jours map[string][]struct {
			Envoye bool   `json:"envoye"`
			Ouvert string `json:"ouvert"`
		} `json:"jours"`
	}
	if json.Unmarshal(brut, &etat) != nil {
		return 0, 0
	}
	for _, entrees := range etat.Jours {
		attente := 0
		for _, e := range entrees {
			if !e.Envoye && (avant.IsZero() ||
				e.Ouvert < avant.Format("2006-01-02 15:04")) {
				attente++
			}
		}
		if attente > 0 {
			jours++
			articles += attente
		}
	}
	return jours, articles
}

func reglagesRappelLiens(dossier string) (actif bool, heure, minute int) {
	actif, heure, minute = true, 18, 0
	brut, err := os.ReadFile(filepath.Join(dossier, "actualites", "lecture-reglages.json"))
	if err != nil {
		return actif, heure, minute
	}
	var r struct {
		RappelSoir  *bool  `json:"rappelSoir"`
		RappelHeure string `json:"rappelHeure"`
	}
	if json.Unmarshal(brut, &r) != nil {
		return actif, heure, minute
	}
	if r.RappelSoir != nil {
		actif = *r.RappelSoir
	}
	var h, m int
	if _, err := fmt.Sscanf(r.RappelHeure, "%d:%d", &h, &m); err == nil &&
		h >= 0 && h < 24 && m >= 0 && m < 60 {
		heure, minute = h, m
	}
	return actif, heure, minute
}

func texteRappelLiens(jours, articles int) string {
	jour := "jours"
	if jours == 1 {
		jour = "jour"
	}
	article := "articles"
	if articles == 1 {
		article = "article"
	}
	return fmt.Sprintf("%d %s de liens à envoyer (%d %s)", jours, jour, articles, article)
}

// alerteLiens : l'alerte du jour (et celle de demain, pour la
// programmation téléphone), ou rien s'il ne reste aucun lien.
func (s *surveillantRappels) alertesLiens(maintenant time.Time) []AlerteAgenda {
	actif, heure, minute := reglagesRappelLiens(s.dossier)
	if !actif {
		return nil
	}
	jours, articles := etatLiensAttente(s.dossier, time.Time{})
	if articles == 0 {
		return nil
	}
	var alertes []AlerteAgenda
	for _, decalage := range []int{-1, 0, 1, 2} {
		jour := maintenant.AddDate(0, 0, decalage)
		quand := time.Date(jour.Year(), jour.Month(), jour.Day(),
			heure, minute, 0, 0, maintenant.Location())
		// Hier seulement si l'heure d'aujourd'hui n'est pas encore
		// passée : sinon c'est l'alerte d'aujourd'hui, manquée, qui
		// se dit à l'ouverture (une seule fois, faits persistés).
		if decalage == -1 {
			aujourdhui := time.Date(maintenant.Year(), maintenant.Month(),
				maintenant.Day(), heure, minute, 0, 0, maintenant.Location())
			if !maintenant.Before(aujourdhui) {
				continue
			}
		}
		// Heure déjà passée : un article ouvert après elle n'est pas un
		// oubli, il attend le rappel suivant.
		if quand.Before(maintenant.Add(-2 * time.Minute)) {
			if _, oublies := etatLiensAttente(s.dossier, quand); oublies == 0 {
				continue
			}
		}
		id := idAlerteLiensPrefixe + quand.Format("2006-01-02")
		alertes = append(alertes, AlerteAgenda{
			ID: id, ElementID: "auto-actualites-liens",
			Occurrence: quand.Format("2006-01-02"),
			Titre:      texteRappelLiens(jours, articles),
			Genre:      "echeance", Source: "liens",
			Debut: quand.Format(time.RFC3339), Quand: quand.Format(time.RFC3339),
			typeNtfy: ntfyEcheances, debut: quand, quand: quand,
			cle: id, // stable : changer l'heure ne re-sonne pas le même jour
		})
	}
	return alertes
}

// programmerRappelLiens / annulerRappelLiensSiRien : réglage ou marquage
// changés — un passage immédiat resynchronise PC et téléphone
// (l'alerte disparue du calcul annule la programmation ntfy).
func (a *App) programmerRappelLiens() {
	if a.rappels != nil {
		a.rappels.reprogrammerTelephone()
	}
}

func (a *App) annulerRappelLiensSiRien() {
	if a.rappels == nil {
		return
	}
	if _, reste := etatLiensAttente(a.rappels.dossier, time.Time{}); reste == 0 {
		// Marqué après le tir : l'envoi téléphone en file ne part plus.
		e := a.rappels.etatAgenda()
		e.mu.Lock()
		a.rappels.chargerEtatAgenda(e)
		maintenant := a.rappels.maintenant()
		for _, decalage := range []int{-1, 0, 1, 2} {
			jour := maintenant.AddDate(0, 0, decalage)
			id := idAlerteLiensPrefixe + jour.Format("2006-01-02")
			delete(e.enAttenteNtfy, sequenceID(id))
		}
		a.rappels.sauverEtatAgenda(e)
		e.mu.Unlock()
	}
	a.programmerRappelLiens()
}

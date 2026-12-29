package main

// Lot 16E, partie B : bindings « Gardien du PC » (contrat figé avec
// l'écran) vers le moteur win/gardien. L'écran envoie seulement des
// identifiants ; Go retrouve la cible dans son dernier diagnostic.
// Coffre verrouillé : aucun diagnostic affiché, aucune réparation
// (garde ici et dans le moteur). Événement Wails « gardien:maj »
// après diagnostic/réparation : l'écran relit GardienEtat().
//
//   - GardienEtat() gardien.Etat
//   - GardienChercher() gardien.Etat
//   - GardienAppliquer(panneID, reparationID) gardien.ResultatReparation
//   - GardienAnnuler(panneID) gardien.ResultatReparation
//   - GardienPanne(id) gardien.ReponsePanne

import (
	"bytes"
	"context"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"marexgen/win/gardien"
	"marexgen/win/systeme"
)

// État du Gardien côté app : variables de paquet (pas de champ App
// nouveau, câblage minimal). Un seul moteur par processus.
var (
	gardienMu     sync.Mutex
	moteurGardien *gardien.Moteur
	// lecteurGardien : lecteur réel du diagnostic (partie A), posé
	// par main sous Windows ; nil = pas pu vérifier.
	lecteurGardien gardien.Lecteur
	// executeurGardien : injectable (tests app) ; nil = exécuteur
	// par défaut du moteur.
	executeurGardien gardien.Executeur
)

// sectionsMonPCGardien : sections de Mon PC touchées par une réparation,
// par domaine. Le son n'a pas de section ; plantage ne se répare pas.
var sectionsMonPCGardien = map[string][]string{
	gardien.DomaineWifi:       {systeme.CleReseau, systeme.CleAppareils},
	gardien.DomaineImprimante: {systeme.CleImprimantes},
	gardien.DomainePilote:     {systeme.CleAppareils},
}

// gardienMoteur : moteur créé à la demande, dossier
// <données>/gardien, alertes par le collecteur système (une par
// cause et par jour, sans doublon 16B), réglages par domaine lus
// dans ReglagesAlertesSante, plein écran réutilisé du 16A.
func (a *App) gardienMoteur() *gardien.Moteur {
	gardienMu.Lock()
	defer gardienMu.Unlock()
	if moteurGardien == nil {
		lecteur := lecteurGardien
		if lecteur == nil {
			lecteur = gardien.NouveauLecteur() // réel sous Windows, absent ailleurs
		}
		moteurGardien = gardien.NouveauMoteur(
			filepath.Join(a.dossierDonnees(), "gardien"),
			gardien.Dependances{
				Lecteur:      lecteur,
				Executeur:    executeurGardien,
				PcPy:         a.executerPcGardien,
				Deverrouille: func() bool { return !a.coffreVerrouille() },
				Emettre: func() {
					if a.emetteur != nil {
						a.emetteur.Emit("gardien:maj")
					}
				},
				// L'état affiché suit la réparation : sections relues
				// tout de suite, « monpc:maj » à la fin.
				ApresAction: func(domaine string) {
					a.monPC().RelireSections(sectionsMonPCGardien[domaine]...)
				},
				Alerter: func(cause, fait16B, titre, corps, cible string) bool {
					return a.monPC().AlerterGardien(cause, fait16B, titre, corps, cible)
				},
				Reglages: func() gardien.ReglagesGardien {
					r := a.monPC().ReglagesAlertes()
					return gardien.ReglagesGardien{
						ToutCouper: r.ToutCouper,
						Domaines: map[string]bool{
							gardien.DomaineWifi:       r.GardienWifi,
							gardien.DomaineImprimante: r.GardienImprimante,
							gardien.DomainePilote:     r.GardienPilote,
							gardien.DomaineSon:        r.GardienSon,
							gardien.DomainePlantage:   r.GardienPlantage,
						},
					}
				},
				PleinEcran:  func() (bool, error) { return a.monPC().PleinEcran() },
				PeutRelever: func() bool { return a.monPC().PeutReleverAuto() },
			})
	}
	return moteurGardien
}

// demarrerGardien : surveillance légère, lancée par main sous
// Windows avec le même canal d'arrêt que la collecte système.
func (a *App) demarrerGardien(stop <-chan struct{}) {
	a.gardienMoteur().Demarrer(stop)
}

// GardienEtat : photographie du Gardien pour Mon PC et la carte SAM.
func (a *App) GardienEtat() gardien.Etat {
	if a.coffreVerrouille() {
		return gardien.Etat{Verrouille: true,
			Pannes: []gardien.Panne{}, Inconnus: []string{},
			DernieresReparations: []gardien.EntreeJournal{}}
	}
	return a.gardienMoteur().Etat()
}

// GardienChercher : bouton « Chercher les pannes » (diagnostic
// complet en arrière-plan, « gardien:maj » à la fin).
func (a *App) GardienChercher() gardien.Etat {
	if a.coffreVerrouille() {
		return a.GardienEtat()
	}
	return a.gardienMoteur().Chercher()
}

// GardienAppliquer : clic « Appliquer ». Identifiants seulement.
func (a *App) GardienAppliquer(panneID, reparationID string) gardien.ResultatReparation {
	if refus := a.refusLicence("travail"); refus != "" { // lot 19-3 : action
		return gardien.ResultatReparation{
			Resultat: gardien.ResultatRienFait, Message: refus,
			Etat: a.GardienEtat()}
	}
	if a.coffreVerrouille() {
		return gardien.ResultatReparation{
			Resultat: gardien.ResultatRienFait,
			Message:  "Coffre verrouillé : rien n'a été fait.",
			Etat:     a.GardienEtat(),
		}
	}
	return a.gardienMoteur().Appliquer(panneID, reparationID)
}

// GardienAnnuler : bouton « Annuler » (ancien état persisté).
func (a *App) GardienAnnuler(panneID string) gardien.ResultatReparation {
	if a.coffreVerrouille() {
		return gardien.ResultatReparation{
			Resultat: gardien.ResultatRienFait,
			Message:  "Coffre verrouillé : rien n'a été fait.",
			Etat:     a.GardienEtat(),
		}
	}
	return a.gardienMoteur().Annuler(panneID)
}

// GardienPanne : carte SAM / clic sur la bulle (« gardien:<id> »).
func (a *App) GardienPanne(id string) gardien.ReponsePanne {
	if a.coffreVerrouille() {
		return gardien.ReponsePanne{Etat: a.GardienEtat()}
	}
	return a.gardienMoteur().PanneParID(id)
}

// executerPcGardien : exception pont admise (radio, son) — lance
// src/pc.py comme executerMedia lance media.py : interpréteur et
// dossier déduits de la commande du pont, arguments constants du
// catalogue, une ligne JSON sur stdout. pc.py se donne lui-même
// jusqu'à 55 s pour une radio : délai juste au-dessus.
func (a *App) executerPcGardien(args ...string) (map[string]any, error) {
	python := a.pythonMedia
	if python == "" {
		python = "python"
	}
	script := filepath.Join("src", "pc.py")
	if a.scriptMedia != "" {
		script = filepath.Join(filepath.Dir(a.scriptMedia), "pc.py")
	}
	ctx, annuler := context.WithTimeout(context.Background(), 65*time.Second)
	defer annuler()
	cmd := exec.CommandContext(ctx, python, append([]string{script}, args...)...)
	cmd.Env = append(append(os.Environ(), "PYTHONIOENCODING=utf-8"), a.envMedia...)
	cmd.Dir = a.dirMedia
	sansConsole(cmd)
	var sortie, errSortie bytes.Buffer
	cmd.Stdout = &sortie
	cmd.Stderr = &errSortie
	err := cmd.Run()
	var rep map[string]any
	ligne := strings.TrimSpace(sortie.String())
	if i := strings.LastIndexByte(ligne, '\n'); i >= 0 {
		ligne = ligne[i+1:]
	}
	if ligne != "" {
		_ = json.Unmarshal([]byte(ligne), &rep)
	}
	if err != nil {
		return rep, err
	}
	return rep, nil
}

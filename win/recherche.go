package main

// Lot 14b : clés des moteurs de recherche — chiffrées DPAPI sous Windows
// (<données>/secrets/), fichier 0600 ailleurs (dev/CI). NWS garde son
// fichier historique nws.cle (jamais déplacé ni renommé) ; les 8 autres
// utilisent recherche-<moteur>.cle. La clé n'est jamais renvoyée au front
// (seul l'indice ••••XXXX), jamais dans les paramètres ni les journaux.
//
// Une SEULE implémentation des appels par moteur : web.py (« tester »),
// lancé par le pont — Go ne fait que stocker, transmettre et relayer.

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"
)

var moteursConnus = []string{"nws", "tavily", "exa", "brave", "you",
	"parallel", "oxylabs", "searxng", "jina"}

func moteurConnu(nom string) bool {
	for _, m := range moteursConnus {
		if m == nom {
			return true
		}
	}
	return false
}

func (a *App) cheminCleMoteur(nom string) string {
	if nom == "nws" {
		return filepath.Join(a.dossierDonnees(), "secrets", "nws.cle")
	}
	return filepath.Join(a.dossierDonnees(), "secrets", "recherche-"+nom+".cle")
}

func (a *App) lireCleMoteur(nom string) string {
	brut, err := os.ReadFile(a.cheminCleMoteur(nom))
	if err != nil {
		return ""
	}
	clair, err := dechiffrerDPAPI(brut)
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(clair))
}

// transmettreMoteur : vers le pont (RAM) — sans pont (tests), sans effet.
func (a *App) transmettreMoteur(nom, cle string) {
	if a.pont == nil {
		return
	}
	a.envoyer(map[string]any{"name": "recherche_cles",
		"cles": map[string]any{nom: cle}})
}

// RechercheCles : après auth et réauth (pont relancé = environnement vierge),
// transmet TOUTES les clés déchiffrables au pont — en RAM seulement. Le pont
// ne met dans l'environnement du noyau que les moteurs ACTIFS.
func (a *App) RechercheCles() {
	cles := map[string]any{}
	for _, nom := range moteursConnus {
		if c := a.lireCleMoteur(nom); c != "" {
			cles[nom] = c
		}
	}
	if len(cles) == 0 || a.pont == nil {
		return
	}
	a.envoyer(map[string]any{"name": "recherche_cles", "cles": cles})
}

func indiceCle(cle string) string {
	if len(cle) > 4 {
		return "••••" + cle[len(cle)-4:]
	}
	return "••••"
}

// MoteurStatut : seulement l'indice ••••XXXX, jamais la clé.
func (a *App) MoteurStatut(nom string) map[string]any {
	if !moteurConnu(nom) {
		return map[string]any{"erreur": "moteur inconnu"}
	}
	cle := a.lireCleMoteur(nom)
	if cle == "" {
		return map[string]any{"enregistree": false}
	}
	return map[string]any{"enregistree": true, "indice": indiceCle(cle)}
}

func (a *App) MoteurEnregistrer(nom, cle string) map[string]any {
	if !moteurConnu(nom) {
		return map[string]any{"erreur": "moteur inconnu"}
	}
	cle = strings.TrimSpace(cle)
	if cle == "" {
		return map[string]any{"erreur": "clé vide"}
	}
	chiffre, err := chiffrerDPAPI([]byte(cle))
	if err != nil {
		return map[string]any{"erreur": "chiffrement impossible"}
	}
	chemin := a.cheminCleMoteur(nom)
	if err := os.MkdirAll(filepath.Dir(chemin), 0o700); err != nil {
		return map[string]any{"erreur": "dossier secrets inaccessible"}
	}
	if err := os.WriteFile(chemin, chiffre, 0o600); err != nil {
		return map[string]any{"erreur": "écriture impossible"}
	}
	// Transmise au pont pour la RAM (masquage de la valeur, env entre deux tours).
	a.transmettreMoteur(nom, cle)
	return a.MoteurStatut(nom)
}

func (a *App) MoteurSupprimer(nom string) map[string]any {
	if !moteurConnu(nom) {
		return map[string]any{"erreur": "moteur inconnu"}
	}
	_ = os.Remove(a.cheminCleMoteur(nom))
	a.transmettreMoteur(nom, "")
	return map[string]any{"enregistree": false}
}

// MoteurTester : relaie vers web.py (seule implémentation des appels) — la
// clé part de la RAM du pont vers l'environnement du sous-processus, jamais
// en argument de commande.
func (a *App) MoteurTester(nom string) map[string]any {
	if !moteurConnu(nom) {
		return map[string]any{"moteur": nom, "statut": "injoignable",
			"message": "moteur inconnu"}
	}
	rep := a.appelerAvecDelai(
		map[string]any{"name": "moteur_tester", "moteur": nom}, 45*time.Second)
	if rep == nil {
		return map[string]any{"moteur": nom, "statut": "injoignable",
			"message": fmt.Sprintf("pont indisponible (%d s)", 45)}
	}
	return map[string]any{"moteur": nom, "statut": rep["statut"],
		"message": rep["message"]}
}

// MoteursStatut : mises de côté (nom, cause, fin) lues côté pont.
func (a *App) MoteursStatut() map[string]any {
	rep := a.appeler(map[string]any{"name": "moteurs_statut"})
	if rep == nil {
		return map[string]any{"etat": map[string]any{}}
	}
	etat, _ := rep["etat"].(map[string]any)
	if etat == nil {
		etat = map[string]any{}
	}
	return map[string]any{"etat": etat}
}

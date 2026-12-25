package main

// Lot 16A, partie A : bindings « Mon PC » vers le moteur
// win/systeme (même collecteur que le lot 8, créé par main sous
// Windows). Lecture seule : les seuls boutons ouvrent une page de
// Windows, depuis une liste fixe côté Go — jamais une adresse venue
// de l'écran. Coffre verrouillé : ni relevé, ni affichage, ni
// réglages (même garde que les actualités).
//
// La page « Mon PC » et Paramètres > Mon PC consomment :
//   - MonPCEtat() systeme.EtatSante
//   - MonPCVerifierMaintenant() systeme.EtatSante (enCours=true si le
//     relevé part ; événement « monpc:maj » à la fin, niveau en
//     charge utile, puis relire MonPCEtat)
//   - MonPCOuvrirPageWindows(cle) Resultat
//   - MonPCReglagesAlertes() systeme.ReglagesAlertesSante
//   - MonPCDefinirReglagesAlertes(r) systeme.ReglagesAlertesSante

import (
	"path/filepath"

	"marexgen/win/systeme"
)

// pagesWindowsMonPC : liste fixe des pages Windows ouvrables depuis
// « Mon PC ». La clé vient de l'écran, l'adresse jamais.
var pagesWindowsMonPC = map[string]string{
	"windows-update": "ms-settings:windowsupdate",
	"securite":       "ms-settings:windowsdefender",
	"stockage":       "ms-settings:storagesense",
	"batterie":       "ms-settings:batterysaver",
	"applications":   "ms-settings:appsfeatures",
	"reseau":         "ms-settings:network-status",
	"imprimantes":    "ms-settings:printers",
}

// monPC : le collecteur système. Sous Windows, main pose celui du
// lot 8 (un seul collecteur). Hors Windows / tests, créé à la
// demande sans source : état inconnu, réglages persistés, pages
// refusées par la plateforme.
func (a *App) monPC() *systeme.Collecteur {
	a.monPCMu.Lock()
	defer a.monPCMu.Unlock()
	if a.collecteurSysteme == nil {
		a.collecteurSysteme = systeme.NouveauCollecteur(
			systeme.NouvelleSource(),
			filepath.Join(a.dossierDonnees(), "systeme"),
			func(titre, corps string) {
				if a.notifieur != nil {
					a.notifieur.Notifier(titre, corps)
				}
			})
		a.collecteurSysteme.Deverrouille = func() bool { return !a.coffreVerrouille() }
		a.collecteurSysteme.Emettre = func(nom string, donnees ...any) {
			if a.emetteur != nil {
				a.emetteur.Emit(nom, donnees...)
			}
		}
		a.collecteurSysteme.NotifierCible = func(titre, corps, cible string) {
			if a.notifieur == nil {
				return
			}
			if n, ok := a.notifieur.(interface{ NotifierCible(string, string, string) }); ok {
				n.NotifierCible(titre, corps, cible)
			} else {
				a.notifieur.Notifier(titre, corps)
			}
		}
	}
	return a.collecteurSysteme
}

// MonPCEtat : photographie « Mon PC » pour la page et la pastille.
// Coffre verrouillé : état vide marqué verrouille, aucune donnée.
func (a *App) MonPCEtat() systeme.EtatSante {
	if a.coffreVerrouille() {
		return systeme.EtatSante{
			Version: 1, Niveau: "inconnu", Verrouille: true,
			Phrase:   "Coffre verrouillé.",
			Sections: []systeme.BaseSection{},
		}
	}
	return a.monPC().EtatSante()
}

// MonPCVerifierMaintenant : bouton « Vérifier maintenant » (force
// toutes les sections, anti-spam côté moteur). Rend l'état aussitôt,
// enCours dit si un relevé tourne ; la fin arrive par « monpc:maj ».
func (a *App) MonPCVerifierMaintenant() systeme.EtatSante {
	if a.coffreVerrouille() {
		return a.MonPCEtat()
	}
	a.monPC().VerifierMaintenant()
	return a.monPC().EtatSante()
}

// MonPCOuvrirPageWindows : ouvre une page de Windows depuis la liste
// fixe. Clé inconnue refusée, rien n'est lancé.
func (a *App) MonPCOuvrirPageWindows(cle string) Resultat {
	adresse, ok := pagesWindowsMonPC[cle]
	if !ok {
		return Resultat{Erreur: "page Windows inconnue"}
	}
	if a.coffreVerrouille() {
		return Resultat{Erreur: "coffre verrouillé"}
	}
	fn := a.ouvrirPageWindows
	if fn == nil {
		fn = ouvrirReglagesVocauxPlateforme // même lanceur ms-settings:, adresse fixe
	}
	if err := fn(adresse); err != nil {
		return Resultat{Erreur: "page Windows indisponible"}
	}
	return Resultat{Valeur: cle}
}

// MonPCReglagesAlertes : cases d'alertes pour Paramètres > Mon PC.
func (a *App) MonPCReglagesAlertes() systeme.ReglagesAlertesSante {
	if a.coffreVerrouille() {
		return systeme.ReglagesAlertesSante{}
	}
	return a.monPC().ReglagesAlertes()
}

// MonPCDefinirReglagesAlertes : persiste les cases (fichier côté Go,
// <données>/systeme/reglages-alertes-sante.json) et rend les réglages
// en vigueur.
func (a *App) MonPCDefinirReglagesAlertes(r systeme.ReglagesAlertesSante) systeme.ReglagesAlertesSante {
	if a.coffreVerrouille() {
		return systeme.ReglagesAlertesSante{}
	}
	return a.monPC().DefinirReglagesAlertes(r)
}

// MonPCIgnorerConseil : masque un conseil 30 jours (sauf gravité en hausse)
// et rend l'état à jour. Coffre verrouillé : rien n'est écrit.
func (a *App) MonPCIgnorerConseil(id string) systeme.EtatSante {
	if a.coffreVerrouille() {
		return a.MonPCEtat()
	}
	a.monPC().IgnorerConseil(id)
	return a.MonPCEtat()
}

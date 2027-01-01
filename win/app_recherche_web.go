package main

// Lot 19-42 : la page de recherche DuckDuckGo, affichée dans la page
// Actualités. C'est la vraie page web (aucune API) dans une seconde WebView,
// posée au-dessus de l'emplacement que l'interface lui réserve. Elle n'a
// aucun accès à MarexGen : ni fonctions de l'app, ni messages, ni pont.

import (
	"net/url"
	"strings"
	"sync"
	"unicode/utf8"
)

const questionWebMax = 500 // caractères

// CadreWeb : l'emplacement réservé, en pixels d'écran dans la fenêtre.
// Gauche = largeur cachée par un menu de la barre ; Rang = ordre des mesures
// (les appels de l'interface peuvent arriver dans le désordre).
type CadreWeb struct {
	X       int     `json:"x"`
	Y       int     `json:"y"`
	Largeur int     `json:"largeur"`
	Hauteur int     `json:"hauteur"`
	Gauche  int     `json:"gauche"`
	Echelle float64 `json:"echelle"`
	Visible bool    `json:"visible"`
	Rang    int64   `json:"rang"`
}

// vueWeb : la seconde WebView. Chaque méthode rend la main tout de suite.
type vueWeb interface {
	Ouvrir(adresse string, cadre CadreWeb)
	Placer(cadre CadreWeb)
	Retour()
	Actualiser()
	Vider()  // page blanche, cachée : plus de son ni de script
	Fermer() // à la fin de l'app
}

type etatWeb struct {
	Adresse string
	Erreur  string
}

type rechercheWeb struct {
	mu       sync.Mutex
	vue      vueWeb
	rang     int64
	premiere string // question de départ : « Retour » n'a rien avant elle
}

// adresseRecherche : toujours DuckDuckGo, jamais une adresse choisie par
// l'interface. Vide si la question l'est.
func adresseRecherche(question string) string {
	question = strings.TrimSpace(question)
	if question == "" {
		return ""
	}
	if utf8.RuneCountInString(question) > questionWebMax {
		question = string([]rune(question)[:questionWebMax])
	}
	return "https://duckduckgo.com/?" + url.Values{"q": {question}, "kl": {"fr-fr"}}.Encode()
}

// decrireWeb : ce que l'interface affiche — le nom du site, et s'il y a une
// page avant celle-ci. Jamais l'adresse entière.
func decrireWeb(adresse, premiere string) (site string, retour bool) {
	u, err := url.Parse(adresse)
	if err != nil || u.Hostname() == "" {
		return "", false
	}
	site = strings.TrimPrefix(u.Hostname(), "www.")
	return site, site != "duckduckgo.com" || u.Query().Get("q") != premiere
}

func cadreValide(c CadreWeb) CadreWeb {
	borner := func(v, maxi int) int { return max(0, min(v, maxi)) }
	c.X, c.Y = borner(c.X, 20000), borner(c.Y, 20000)
	c.Largeur, c.Hauteur = borner(c.Largeur, 20000), borner(c.Hauteur, 20000)
	c.Gauche = borner(c.Gauche, c.Largeur)
	if c.Echelle < 0.5 || c.Echelle > 5 {
		c.Echelle = 1
	}
	if c.Largeur-c.Gauche < 1 || c.Hauteur < 1 {
		c.Visible = false
	}
	return c
}

func (a *App) surEtatWeb(e etatWeb) {
	if a.emetteur == nil {
		return
	}
	a.web.mu.Lock()
	premiere := a.web.premiere
	a.web.mu.Unlock()
	site, retour := decrireWeb(e.Adresse, premiere)
	if site == "" && e.Erreur == "" {
		return // page blanche de fermeture
	}
	a.emetteur.Emit("recherche:web", map[string]any{"site": site, "retour": retour, "erreur": e.Erreur})
}

// RechercheWebOuvrir affiche les résultats de DuckDuckGo dans le cadre.
func (a *App) RechercheWebOuvrir(question string, cadre CadreWeb) Resultat {
	adresse := adresseRecherche(question)
	if adresse == "" {
		return Resultat{Erreur: "Écris d'abord ce que tu cherches."}
	}
	a.web.mu.Lock()
	defer a.web.mu.Unlock()
	if a.web.vue == nil {
		a.web.vue = nouvelleVueWeb(a.surEtatWeb)
		if a.web.vue == nil {
			return Resultat{Erreur: "La recherche web s'affiche seulement sous Windows."}
		}
	}
	lue, _ := url.Parse(adresse)
	a.web.premiere = lue.Query().Get("q")
	a.web.rang = max(a.web.rang, cadre.Rang)
	a.web.vue.Ouvrir(adresse, cadreValide(cadre))
	return Resultat{Valeur: "ok"}
}

// placer : verrou tenu ; une mesure plus ancienne que la dernière est ignorée.
func (w *rechercheWeb) placer(cadre CadreWeb) {
	if cadre.Rang < w.rang {
		return
	}
	w.rang = cadre.Rang
	w.vue.Placer(cadreValide(cadre))
}

// RechercheWebPlacer suit la fenêtre, les menus et les changements de page.
func (a *App) RechercheWebPlacer(cadre CadreWeb) {
	a.web.mu.Lock()
	defer a.web.mu.Unlock()
	if a.web.vue != nil {
		a.web.placer(cadre)
	}
}

// RechercheWebAction : retour, actualiser ou fermer.
func (a *App) RechercheWebAction(action string) {
	a.web.mu.Lock()
	defer a.web.mu.Unlock()
	if a.web.vue == nil {
		return
	}
	switch action {
	case "retour":
		a.web.vue.Retour()
	case "actualiser":
		a.web.vue.Actualiser()
	case "fermer":
		a.web.vue.Vider()
	}
}

// fermerRechercheWeb : à la fin de l'app.
func (a *App) fermerRechercheWeb() {
	a.web.mu.Lock()
	vue := a.web.vue
	a.web.vue = nil
	a.web.mu.Unlock()
	if vue != nil {
		vue.Fermer()
	}
}

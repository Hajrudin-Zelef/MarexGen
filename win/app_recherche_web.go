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

const (
	questionWebMax = 500 // caractères
	// Chargée d'avance, cachée : la connexion et le moteur sont déjà prêts
	// quand la vraie recherche part.
	accueilWeb = "https://duckduckgo.com/"
)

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
	Preparer() // en mémoire, rien à l'écran
	Ouvrir(adresse string, cadre CadreWeb)
	Placer(cadre CadreWeb)
	// Retour recule d'une page ; sur la page de départ, appelle auDepart.
	Retour(estDepart func(adresse string) bool, auDepart func())
	Avancer()
	Actualiser()
	Vider()  // cachée, revenue à l'accueil : plus de son, et toujours prête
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
	ouverte  bool
	premiere string // question de départ : « Retour » ramène aux articles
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

// siteWeb : ce que l'interface affiche, jamais l'adresse entière.
func siteWeb(adresse string) string {
	u, err := url.Parse(adresse)
	if err != nil {
		return ""
	}
	return strings.TrimPrefix(u.Hostname(), "www.")
}

// estDepartWeb : la première liste de résultats. « ia » est l'onglet choisi
// dans DuckDuckGo (images, vidéos…) : en revenir est une page en arrière.
func estDepartWeb(adresse, premiere string) bool {
	u, err := url.Parse(adresse)
	if err != nil || u.Hostname() != "duckduckgo.com" {
		return false
	}
	q := u.Query()
	return q.Get("q") == premiere && (q.Get("ia") == "" || q.Get("ia") == "web")
}

// pisteursWeb : régies de publicité et mesureurs d'audience. Ils pèsent
// souvent plus lourd que l'article ; leurs adresses ne répondent pas dans la
// page de recherche, et nulle part ailleurs.
var pisteursWeb = []string{
	"doubleclick.net", "googlesyndication.com", "googleadservices.com", "googletagservices.com",
	"google-analytics.com", "googletagmanager.com", "adservice.google.com", "amazon-adsystem.com",
	"adnxs.com", "criteo.com", "criteo.net", "taboola.com", "outbrain.com", "pubmatic.com",
	"rubiconproject.com", "openx.net", "casalemedia.com", "smartadserver.com", "teads.tv",
	"scorecardresearch.com", "hotjar.com", "quantserve.com", "moatads.com", "adform.net",
	"3lift.com", "bidswitch.net", "connect.facebook.net",
}

// regleSansPisteurs : option du moteur web, lue une fois à son démarrage.
func regleSansPisteurs() string {
	var regles []string
	for _, h := range pisteursWeb {
		regles = append(regles, "MAP "+h+" ~NOTFOUND", "MAP *."+h+" ~NOTFOUND")
	}
	return `--host-resolver-rules="` + strings.Join(regles, ",") + `"`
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
	if e.Erreur != "" {
		a.web.mu.Lock()
		a.web.ouverte = false
		a.web.mu.Unlock()
	}
	a.emetteur.Emit("recherche:web", map[string]any{"site": siteWeb(e.Adresse), "erreur": e.Erreur})
}

// vueWebPrete : verrou tenu.
func (a *App) vueWebPrete() bool {
	if a.web.vue == nil {
		a.web.vue = nouvelleVueWeb(a.surEtatWeb)
	}
	return a.web.vue != nil
}

// RechercheWebPreparer garde la page prête en mémoire, peu après l'ouverture
// de MarexGen : la première recherche n'attend plus le démarrage du moteur.
func (a *App) RechercheWebPreparer() {
	a.web.mu.Lock()
	defer a.web.mu.Unlock()
	if !a.web.ouverte && a.vueWebPrete() {
		a.web.vue.Preparer()
	}
}

// RechercheWebOuvrir affiche les résultats de DuckDuckGo dans le cadre.
func (a *App) RechercheWebOuvrir(question string, cadre CadreWeb) Resultat {
	adresse := adresseRecherche(question)
	if adresse == "" {
		return Resultat{Erreur: "Écris d'abord ce que tu cherches."}
	}
	a.web.mu.Lock()
	defer a.web.mu.Unlock()
	if !a.vueWebPrete() {
		return Resultat{Erreur: "La recherche web s'affiche seulement sous Windows."}
	}
	if !a.web.ouverte {
		lue, _ := url.Parse(adresse)
		a.web.ouverte, a.web.premiere = true, lue.Query().Get("q")
	}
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

// RechercheWebAction : retour, avancer, actualiser ou fermer.
func (a *App) RechercheWebAction(action string) {
	a.web.mu.Lock()
	defer a.web.mu.Unlock()
	if a.web.vue == nil {
		return
	}
	switch action {
	case "retour":
		premiere := a.web.premiere
		a.web.vue.Retour(
			func(adresse string) bool { return estDepartWeb(adresse, premiere) },
			func() {
				if a.emetteur != nil {
					a.emetteur.Emit("recherche:web", map[string]any{"fermer": true})
				}
			})
	case "avancer":
		a.web.vue.Avancer()
	case "actualiser":
		a.web.vue.Actualiser()
	case "fermer":
		a.web.ouverte = false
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

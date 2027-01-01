package main

import (
	"net/url"
	"strings"
	"testing"
)

type fausseVueWeb struct {
	adresses []string
	cadres   []CadreWeb
	actions  []string
}

func (f *fausseVueWeb) Ouvrir(a string, c CadreWeb) {
	f.adresses, f.cadres = append(f.adresses, a), append(f.cadres, c)
}
func (f *fausseVueWeb) Placer(c CadreWeb) { f.cadres = append(f.cadres, c) }
func (f *fausseVueWeb) Retour()           { f.actions = append(f.actions, "retour") }
func (f *fausseVueWeb) Actualiser()       { f.actions = append(f.actions, "actualiser") }
func (f *fausseVueWeb) Vider()            { f.actions = append(f.actions, "vider") }
func (f *fausseVueWeb) Fermer()           { f.actions = append(f.actions, "fermer") }

type emissionsWeb struct{ recues []map[string]any }

func (e *emissionsWeb) Emit(nom string, donnees ...any) {
	if nom == "recherche:web" {
		e.recues = append(e.recues, donnees[0].(map[string]any))
	}
}

func TestAdresseRechercheToujoursDuckDuckGo(t *testing.T) {
	for _, question := range []string{"onduleur 3 kVA & prix", "https://exemple.fr/?q=1", "a#b", "éà漢"} {
		u, err := url.Parse(adresseRecherche("  " + question + " "))
		if err != nil || u.Scheme != "https" || u.Host != "duckduckgo.com" || u.Query().Get("q") != question {
			t.Errorf("%q → %v (%v)", question, u, err)
		}
	}
	if adresseRecherche("  ") != "" {
		t.Error("une question vide ne doit rien ouvrir")
	}
	u, _ := url.Parse(adresseRecherche(strings.Repeat("é", 900)))
	if n := len([]rune(u.Query().Get("q"))); n != questionWebMax {
		t.Errorf("question coupée à %d caractères", n)
	}
}

func TestRechercheWebOrdreActionsEtRetour(t *testing.T) {
	emis := &emissionsWeb{}
	app := &App{emetteur: emis}
	app.RechercheWebPlacer(CadreWeb{}) // rien d'ouvert : sans effet
	app.RechercheWebAction("fermer")
	vue := &fausseVueWeb{}
	app.web.vue = vue
	if rep := app.RechercheWebOuvrir(" ", CadreWeb{}); rep.Erreur == "" || len(vue.adresses) != 0 {
		t.Fatal("question vide acceptée")
	}
	app.RechercheWebOuvrir("raid 5", CadreWeb{Largeur: 800, Hauteur: 600, Echelle: 1.25, Visible: true, Rang: 5})
	app.RechercheWebPlacer(CadreWeb{Largeur: 1, Hauteur: 1, Rang: 4}) // en retard
	app.RechercheWebPlacer(CadreWeb{Largeur: 800, Hauteur: 600, Gauche: 900, Echelle: 90, Visible: true, Rang: 6})
	if len(vue.cadres) != 2 || !vue.cadres[0].Visible {
		t.Fatalf("cadres : %+v", vue.cadres)
	}
	if c := vue.cadres[1]; c.Visible || c.Gauche != 800 || c.Echelle != 1 {
		t.Errorf("cadre mal borné : %+v", c)
	}
	app.surEtatWeb(etatWeb{Adresse: vue.adresses[0] + "&ia=web"})
	app.surEtatWeb(etatWeb{Adresse: "https://www.exemple.fr/secret?jeton=1"})
	app.surEtatWeb(etatWeb{Adresse: "about:blank"})
	if len(emis.recues) != 2 || emis.recues[0]["retour"] != false ||
		emis.recues[1]["retour"] != true || emis.recues[1]["site"] != "exemple.fr" {
		t.Errorf("événements : %v", emis.recues)
	}
	for _, a := range []string{"retour", "actualiser", "fermer", "autre"} {
		app.RechercheWebAction(a)
	}
	app.fermerRechercheWeb()
	app.fermerRechercheWeb()
	if got := strings.Join(vue.actions, " "); got != "retour actualiser vider fermer" {
		t.Errorf("actions : %s", got)
	}
}

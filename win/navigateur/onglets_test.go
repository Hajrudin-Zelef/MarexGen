package navigateur

import (
	"reflect"
	"testing"
	"time"
)

const reponseTabsExemple = `{"tabs":[` +
	`{"tab":291858034,"url":"https://exemple.fr/a","title":"Page A","lent":false,"lastUsed":"2026-12-24T20:26:33.977Z","busy":false,"browser":"chrome-this-computer","window":291857152},` +
	`{"tab":291858035,"url":"https://exemple.fr/b","title":"Page B","lent":true,"lastUsed":"2026-12-24T20:26:34.977Z","busy":false,"browser":"chrome-this-computer","window":291857152}` +
	`]}`

func TestLireOngletsFormatWindows(t *testing.T) {
	onglets, err := LireOnglets(reponseTabsExemple)
	if err != nil {
		t.Fatalf("LireOnglets : %v", err)
	}
	if len(onglets) != 2 {
		t.Fatalf("len = %d, veux 2", len(onglets))
	}
	o := onglets[0]
	if o.Tab != "291858034" || o.URL != "https://exemple.fr/a" || o.Titre != "Page A" || o.Lent || o.Busy {
		t.Fatalf("onglet 0 = %+v", o)
	}
	if o.LastUsed.UTC().Format(time.RFC3339Nano) != "2026-12-24T20:26:33.977Z" {
		t.Fatalf("lastUsed = %v", o.LastUsed)
	}
	if !onglets[1].Lent {
		t.Fatalf("onglet 1 lent = false, veux true")
	}
}

func TestLireOngletsIllisibleOuFormatChange(t *testing.T) {
	for _, brut := range []string{"", "pas du json", `{"tabs":"non"}`, `{"tabs":[{"url":"x"}]}`, `{"tabs":[{"tab":1,"lastUsed":"pas une date","lent":false}]}`} {
		if _, err := LireOnglets(brut); err == nil {
			t.Fatalf("LireOnglets(%q) = nil, veux erreur", brut)
		}
	}
}

func TestLireOngletsLentAbsent(t *testing.T) {
	onglets, err := LireOnglets(`{"tabs":[{"tab":7,"url":"https://x.fr","title":"X","lastUsed":"2026-12-24T20:00:00Z"}]}`)
	if err != nil {
		t.Fatalf("LireOnglets : %v", err)
	}
	if len(onglets) != 1 || onglets[0].Lent || !onglets[0].LentAbsent {
		t.Fatalf("onglet = %+v, veux lent absent", onglets[0])
	}
}

func TestChoisirOngletRegles(t *testing.T) {
	debut := time.Date(2026, 12, 24, 20, 0, 0, 0, time.UTC)
	apres := debut.Add(5 * time.Second)
	avant := debut.Add(-5 * time.Second)

	// lent=false ET lastUsed postérieur au début : éligible sans id connu
	o1 := Onglet{Tab: "1", Lent: false, LastUsed: apres}
	o2 := Onglet{Tab: "2", Lent: true, LastUsed: apres.Add(time.Minute)}
	if got := ChoisirOnglet([]Onglet{o1, o2}, map[string]bool{}, debut, nil); got == nil || got.Tab != "1" {
		t.Fatalf("choix = %+v, veux onglet 1 (lent=false récent)", got)
	}
	// lent=false mais lastUsed antérieur au début : pas éligible
	o3 := Onglet{Tab: "3", Lent: false, LastUsed: avant}
	if got := ChoisirOnglet([]Onglet{o3}, map[string]bool{}, debut, nil); got != nil {
		t.Fatalf("choix = %+v, veux nil (lastUsed avant tour)", got)
	}
	// lent=true : éligible seulement avec id connu
	o4 := Onglet{Tab: "4", Lent: true, LastUsed: apres}
	if got := ChoisirOnglet([]Onglet{o4}, map[string]bool{}, debut, nil); got != nil {
		t.Fatalf("choix = %+v, veux nil (lent sans id connu)", got)
	}
	if got := ChoisirOnglet([]Onglet{o4}, map[string]bool{"4": true}, debut, nil); got == nil || got.Tab != "4" {
		t.Fatalf("choix = %+v, veux onglet 4 (lent avec id connu)", got)
	}
	// lent absent : traité comme lent (id requis)
	o5 := Onglet{Tab: "5", LentAbsent: true, LastUsed: apres}
	if got := ChoisirOnglet([]Onglet{o5}, map[string]bool{}, debut, nil); got != nil {
		t.Fatalf("choix = %+v, veux nil (lent absent sans id)", got)
	}
	// plusieurs éligibles : lastUsed le plus récent (comparaison de dates)
	o6 := Onglet{Tab: "6", Lent: false, LastUsed: apres.Add(2 * time.Second)}
	o7 := Onglet{Tab: "7", Lent: false, LastUsed: apres.Add(10 * time.Second)}
	if got := ChoisirOnglet([]Onglet{o6, o7}, map[string]bool{}, debut, nil); got == nil || got.Tab != "7" {
		t.Fatalf("choix = %+v, veux onglet 7 le plus récent", got)
	}
	// notre enregistrement ne doit pas faire quitter l'onglet courant :
	// courant 6 dont lastUsed a grossi, autre 7 plus ancien → garder 6
	courant := o6
	o6b := Onglet{Tab: "6", Lent: false, LastUsed: apres.Add(20 * time.Second)}
	if got := ChoisirOnglet([]Onglet{o6b, o7}, map[string]bool{}, debut, &courant); got == nil || got.Tab != "6" {
		t.Fatalf("choix = %+v, veux garder onglet courant 6", got)
	}
	// changement réel : un autre onglet utilisé plus tard que le courant
	o8 := Onglet{Tab: "8", Lent: false, LastUsed: apres.Add(30 * time.Second)}
	if got := ChoisirOnglet([]Onglet{o6b, o8}, map[string]bool{}, debut, &courant); got == nil || got.Tab != "8" {
		t.Fatalf("choix = %+v, veux suivre onglet 8", got)
	}
}

func TestIDsDepuisCodeEtSortie(t *testing.T) {
	code := `browse navigate "https://exemple.fr"
browse snapshot --tab 291858034
browse handoff "Connexion" 291858035
browse fill e12 "x" --tab=291858036`
	ids := IDsDepuisCode(code)
	for _, id := range []string{"291858034", "291858035", "291858036"} {
		if !ids[id] {
			t.Fatalf("IDsDepuisCode manque %s : %v", id, ids)
		}
	}
	// sortie de navigate (tab rendu)
	out := IDsDepuisSortie(`{"tab":291858037,"url":"https://exemple.fr"}`)
	if !out["291858037"] {
		t.Fatalf("IDsDepuisSortie = %v, veux 291858037", out)
	}
	// sortie de browse tabs : ne doit PAS rendre tous les onglets connus
	out = IDsDepuisSortie(reponseTabsExemple)
	if len(out) != 0 {
		t.Fatalf("IDsDepuisSortie(tabs) = %v, veux vide", out)
	}
	// texte libre sans rapport
	if got := IDsDepuisSortie("Erreur : onglet 123 introuvable"); !reflect.DeepEqual(got, map[string]bool{}) {
		t.Fatalf("IDsDepuisSortie bruit = %v, veux vide", got)
	}
}

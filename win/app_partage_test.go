package main

import (
	"errors"
	"testing"
	"time"
)

// RED Tunnel-1 : boutons Partager/Arrêter + statut, et le téléphone qui reçoit
// la réponse du tour (texte_delta accumulés jusqu'à tour_fin).

type tunnelFactice struct {
	disponible bool
	url        string
	errPartage error
	retire     []string
}

func (f *tunnelFactice) Disponible() bool { return f.disponible }

func (f *tunnelFactice) Partager(portLocal, nom string) (string, error) {
	if f.errPartage != nil {
		return "", f.errPartage
	}
	return f.url, nil
}

func (f *tunnelFactice) Retirer(nom string) error {
	f.retire = append(f.retire, nom)
	return nil
}

func TestPartagerSansBinaire(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.tunnelPartage = &tunnelFactice{disponible: false}
	res := app.Partager()
	if res.Disponible {
		t.Fatal("sans binaire, Disponible doit être faux")
	}
	if res.Actif {
		t.Fatal("sans binaire, rien ne doit être partagé")
	}
}

func TestPartagerPuisArreter(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	faux := &tunnelFactice{disponible: true, url: "https://abc.opentunnel.xyz"}
	app.tunnelPartage = faux

	res := app.Partager()
	if !res.Actif || res.URL != "https://abc.opentunnel.xyz" || res.Jeton == "" {
		t.Fatalf("partage actif attendu (url+jeton) : %+v", res)
	}
	st := app.StatutPartage()
	if !st.Actif || st.URL != res.URL || st.Jeton != res.Jeton {
		t.Fatalf("statut incohérent : %+v", st)
	}
	app.ArreterPartage()
	if st2 := app.StatutPartage(); st2.Actif {
		t.Fatalf("après arrêt, inactif attendu : %+v", st2)
	}
	if len(faux.retire) != 1 || faux.retire[0] != "marexgen" {
		t.Fatalf("route non retirée : %v", faux.retire)
	}
}

func TestPartagerErreurTunnel(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.tunnelPartage = &tunnelFactice{disponible: true, errPartage: errors.New("route add refusée")}
	res := app.Partager()
	if res.Actif || res.Erreur == "" {
		t.Fatalf("échec attendu avec message : %+v", res)
	}
}

func TestTelephoneRecoitLeTour(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.delaiTour = 2 * time.Second
	fini := make(chan reponseTour, 1)
	go func() {
		texte, err := app.repondreTelephone("bonjour")
		fini <- reponseTour{texte: texte, err: err}
	}()
	time.Sleep(50 * time.Millisecond) // l'envoi send part avant les événements
	idTel, _ := pont.dernier()["id"].(int)
	app.distribuer(map[string]any{"name": "tour_debut", "tour": idTel})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "réponse ", "tour": idTel})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "de SAM", "tour": idTel})
	app.distribuer(map[string]any{"name": "tour_fin", "meta": map[string]any{}, "tour": idTel})
	select {
	case r := <-fini:
		if r.err != nil {
			t.Fatalf("tour : %v", r.err)
		}
		if r.texte != "réponse de SAM" {
			t.Fatalf("texte du tour : %q", r.texte)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("tour sans fin en 2 s")
	}
}

func TestTelephoneTimeout(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.delaiTour = 50 * time.Millisecond
	if _, err := app.repondreTelephone("bonjour"); err == nil {
		t.Fatal("sans tour_fin, timeout attendu")
	}
}

func TestTelephoneIgnoreUnAutreTour(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.delaiTour = 2 * time.Second
	fini := make(chan reponseTour, 1)
	go func() {
		texte, err := app.repondreTelephone("bonjour")
		fini <- reponseTour{texte: texte, err: err}
	}()
	time.Sleep(50 * time.Millisecond) // l'envoi send part avant les événements
	idTel, _ := pont.dernier()["id"].(int)

	// Tour du bureau (autre id, ou sans tag) : ignoré par le téléphone.
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "réponse bureau", "tour": idTel + 100})
	app.distribuer(map[string]any{"name": "tour_fin", "meta": map[string]any{}, "tour": idTel + 100})
	select {
	case <-fini:
		t.Fatal("le tour d'un autre id ne doit pas clore l'attente téléphone")
	case <-time.After(100 * time.Millisecond):
	}

	// Puis SON tour, taggé : texte accumulé, réponse rendue.
	app.distribuer(map[string]any{"name": "tour_debut", "tour": idTel})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "réponse ", "tour": idTel})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "téléphone", "tour": idTel})
	app.distribuer(map[string]any{"name": "tour_fin", "meta": map[string]any{}, "tour": idTel})
	select {
	case r := <-fini:
		if r.err != nil {
			t.Fatalf("tour : %v", r.err)
		}
		if r.texte != "réponse téléphone" {
			t.Fatalf("seul son tour compte : %q", r.texte)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("tour tagué sans réponse en 2 s")
	}
}

func TestTelephoneIgnoreLeBruitAvantSonDebut(t *testing.T) {
	// Deltas non taggés d'un tour bureau encore en vol quand le téléphone
	// envoie : ignorés (pas d'amorce), seul le texte post-début compte.
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.delaiTour = 2 * time.Second
	fini := make(chan reponseTour, 1)
	go func() {
		texte, err := app.repondreTelephone("bonjour")
		fini <- reponseTour{texte: texte, err: err}
	}()
	time.Sleep(50 * time.Millisecond)
	idTel, _ := pont.dernier()["id"].(int)

	app.distribuer(map[string]any{"name": "texte_delta", "texte": "bruit bureau"})
	app.distribuer(map[string]any{"name": "tour_debut", "tour": idTel})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "à moi"})
	app.distribuer(map[string]any{"name": "tour_fin", "meta": map[string]any{}, "tour": idTel})
	select {
	case r := <-fini:
		if r.err != nil {
			t.Fatalf("tour : %v", r.err)
		}
		if r.texte != "à moi" {
			t.Fatalf("seul le post-début compte : %q", r.texte)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("tour tagué sans réponse en 2 s")
	}
}

func TestTelephoneErreurCommandeEchoueVite(t *testing.T) {
	// send refusé (pont non authentifié, texte vide…) : l'erreur corrélée
	// par id termine l'attente aussitôt — pas de hang jusqu'au délai.
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.delaiTour = 5 * time.Second
	fini := make(chan reponseTour, 1)
	go func() {
		texte, err := app.repondreTelephone("bonjour")
		fini <- reponseTour{texte: texte, err: err}
	}()
	time.Sleep(50 * time.Millisecond)
	idTel, _ := pont.dernier()["id"].(int)

	app.distribuer(map[string]any{"name": "erreur", "id": idTel, "message": "non authentifié"})
	select {
	case r := <-fini:
		if r.err == nil {
			t.Fatal("erreur de commande : erreur attendue, pas de texte")
		}
	case <-time.After(2 * time.Second):
		t.Fatal("erreur corrélée ignorée : attente jusqu'au délai")
	}
}

func TestSansChoix(t *testing.T) {
	for entree, voulu := range map[string]string{
		"Fait. On continue ?\nCHOIX : Oui | Non": "Fait. On continue ?",
		"Fait.\n- **Choix :** Oui | Non\n":       "Fait.",
		"R.\nChoix : garder le C3530.":           "R.\nChoix : garder le C3530.",
		"CHOIX : a | b\nSuite.":                  "CHOIX : a | b\nSuite.",
	} {
		if obtenu := sansChoix(entree); obtenu != voulu {
			t.Errorf("%q → %q, voulu %q", entree, obtenu, voulu)
		}
	}
}

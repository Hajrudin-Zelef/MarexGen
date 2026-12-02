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
	app, _, _, _ := nouvelleAppDeTest(t)
	app.delaiTour = 2 * time.Second
	fini := make(chan reponseTour, 1)
	go func() {
		texte, err := app.repondreTelephone("bonjour")
		fini <- reponseTour{texte: texte, err: err}
	}()
	time.Sleep(50 * time.Millisecond) // l'envoi send part avant les événements
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "réponse "})
	app.distribuer(map[string]any{"name": "texte_delta", "texte": "de SAM"})
	app.distribuer(map[string]any{"name": "tour_fin", "meta": map[string]any{}})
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

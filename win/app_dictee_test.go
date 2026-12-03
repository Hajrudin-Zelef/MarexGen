package main

import (
	"errors"
	"testing"
)

// RED Hex-1 : bindings de dictée — démarrer/arrêter/statut, binaire injecté.

type dicteeFactice struct {
	disponible bool
	transcript string
	errArret   error
	demarre    int
}

func (f *dicteeFactice) Disponible() bool { return f.disponible }

func (f *dicteeFactice) Demarrer() error {
	f.demarre++
	if !f.disponible {
		return errors.New("hex absent")
	}
	return nil
}

func (f *dicteeFactice) Arreter() (string, error) { return f.transcript, f.errArret }

func TestDicteeSansBinaire(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.dicteeMoteur = &dicteeFactice{disponible: false}
	if st := app.StatutDictee(); st.Disponible {
		t.Fatal("sans binaire, Disponible doit être faux")
	}
	if res := app.DicteeDemarrer(); res.Erreur == "" {
		t.Fatal("sans binaire, erreur attendue")
	}
}

func TestDicteeCycleComplet(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.dicteeMoteur = &dicteeFactice{disponible: true, transcript: "rappelle-moi le pain"}

	if res := app.DicteeDemarrer(); res.Erreur != "" {
		t.Fatalf("démarrage : %+v", res)
	}
	res := app.DicteeArreter()
	if res.Erreur != "" {
		t.Fatalf("arrêt : %+v", res)
	}
	if res.Texte != "rappelle-moi le pain" {
		t.Fatalf("transcript : %+v", res)
	}
}

func TestDicteeSilenceVideSansErreur(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.dicteeMoteur = &dicteeFactice{disponible: true, transcript: ""}
	res := app.DicteeArreter()
	if res.Erreur != "" || res.Texte != "" {
		t.Fatalf("silence : vide sans erreur, eu %+v", res)
	}
}

func TestDicteeErreurArret(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	app.dicteeMoteur = &dicteeFactice{disponible: true, errArret: errors.New("micro occupé")}
	res := app.DicteeArreter()
	if res.Erreur == "" {
		t.Fatalf("échec attendu : %+v", res)
	}
}

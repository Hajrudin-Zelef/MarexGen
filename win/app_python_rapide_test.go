package main

import (
	"errors"
	"os/exec"
	"path/filepath"
	"testing"
	"time"
)

func appRapide(t *testing.T) *App {
	t.Helper()
	python, err := exec.LookPath("python3")
	if err != nil {
		if python, err = exec.LookPath("python"); err != nil {
			t.Skip("python absent")
		}
	}
	src, _ := filepath.Abs(filepath.Join("..", "src"))
	app := &App{dossierApp: t.TempDir(), pythonMedia: python, scriptMedia: filepath.Join(src, "media.py")}
	app.demarrerPythonRapide()
	t.Cleanup(app.rapide.Fermer)
	<-app.rapide.tour // attendre la fin du démarrage
	pret := app.rapide.entree != nil
	app.rapide.tour <- struct{}{}
	if !pret {
		// Chauffer n'a peut-être pas encore pris son tour.
		<-app.rapide.tour
		app.rapide.demarrer()
		pret = app.rapide.entree != nil
		app.rapide.tour <- struct{}{}
	}
	if !pret {
		t.Fatal("le Python rapide ne démarre pas")
	}
	return app
}

func TestPythonRapideRepondCommeUnPythonNeuf(t *testing.T) {
	app := appRapide(t)
	ecrit, fait, err := app.repondreVite("notes.py", []byte(`{"titre":"Été à Cocody","texte":"漢 ok"}`), []string{"ecrire"})
	if !fait || err != nil || ecrit["erreur"] != nil {
		t.Fatalf("écriture : %v %v %v", ecrit, fait, err)
	}
	liste, fait, _ := app.repondreVite("notes.py", []byte("{}"), []string{"lister"})
	if notes, _ := liste["notes"].([]any); !fait || len(notes) != 1 {
		t.Fatalf("liste : %v", liste)
	}
	docs, fait, _ := app.repondreVite("documents.py", nil, []string{"liste"})
	if _, ok := docs["documents"]; !fait || !ok {
		t.Errorf("documents : %v", docs)
	}
	if app.rapide.appels != 3 {
		t.Errorf("%d appels dans le même processus", app.rapide.appels)
	}
	// Les commandes longues gardent leur processus.
	if _, fait, _ := app.repondreVite("documents.py", nil, []string{"creer", "devis"}); fait {
		t.Error("une création de document ne doit pas passer ici")
	}
}

func TestPythonRapideNeBloqueJamais(t *testing.T) {
	app := appRapide(t)
	// Occupé : l'appelant reprend l'ancienne méthode, même pour écrire.
	<-app.rapide.tour
	debut := time.Now()
	if _, fait, _ := app.repondreVite("notes.py", []byte("{}"), []string{"ecrire"}); fait || time.Since(debut) > time.Second {
		t.Error("occupé : il fallait rendre la main")
	}
	app.rapide.tour <- struct{}{}
	// Mort pendant qu'il attend : une lecture se relance, une écriture non.
	app.rapide.tuer()
	time.Sleep(200 * time.Millisecond)
	rep, fait, err := app.repondreVite("notes.py", []byte("{}"), []string{"ecrire"})
	if !fait || !errors.Is(err, errRapidePerdu) || rep["erreur"] == nil {
		t.Errorf("écriture perdue : %v %v %v", rep, fait, err)
	}
	if _, fait, _ := app.repondreVite("notes.py", []byte("{}"), []string{"lister"}); fait {
		t.Error("lecture : un autre Python doit la faire")
	}
	app.rapide.Fermer()
}

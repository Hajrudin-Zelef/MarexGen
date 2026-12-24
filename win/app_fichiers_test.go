package main

import (
	"bytes"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"marexgen/win/fichiers"
)

func TestFichiersSessionsEtCheminsLibres(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	dir := t.TempDir()
	f := filepath.Join(dir, "devis été.pdf")
	if err := os.WriteFile(f, []byte("12345"), 0o600); err != nil {
		t.Fatal(err)
	}
	// chemin libre jamais vu : aucun identifiant
	if infos := app.DecrireFichiers([]string{f}); len(infos) != 1 || infos[0].ID != "" || infos[0].Erreur == "" {
		t.Fatalf("chemin libre accepté : %+v", infos)
	}
	// session rouverte : Go lit le bloc joint exact depuis les messages du pont
	contenu := "Analyse\n\n[Fichiers joints par l'utilisateur — ouvre-les et lis-les avant de répondre ; si un fichier est illisible, dis-le au lieu d’inventer :\n- \"" + f + "\"]"
	app.observerFichiers("session_chargee", map[string]any{"messages": []any{
		map[string]any{"role": "user", "content": contenu},
	}})
	infos := app.DecrireFichiers([]string{f})
	if len(infos) != 1 || infos[0].ID == "" || infos[0].Erreur != "" || infos[0].Chemin != f {
		t.Fatalf("session rouverte : %+v", infos)
	}
	// texte ressemblant mais pas exact : aucun enregistrement
	f2 := filepath.Join(dir, "libre.txt")
	os.WriteFile(f2, []byte("x"), 0o600)
	app.observerFichiers("session_chargee", map[string]any{"messages": []any{
		map[string]any{"role": "user", "content": "Fichiers joints : " + f2},
	}})
	if infos := app.DecrireFichiers([]string{f2}); len(infos) != 1 || infos[0].ID != "" {
		t.Fatalf("bloc non exact enregistré : %+v", infos)
	}
}

func TestFichiersApercuHttpEtActions(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	dir := t.TempDir()
	f := filepath.Join(dir, "notes.txt")
	if err := os.WriteFile(f, []byte("café"), 0o600); err != nil {
		t.Fatal(err)
	}
	app.marquerFichiersChoisis([]string{f})
	info := app.DecrireFichiers([]string{f})[0]
	if info.ID == "" {
		t.Fatal("id manquant")
	}
	a := app.ApercuFichier(info.ID)
	if a.Texte != "café" || a.Type != "texte" {
		t.Fatalf("aperçu = %+v", a)
	}
	// handler HTTP /fichier/<id>
	w := httptest.NewRecorder()
	app.fichierHandler().ServeHTTP(w, httptest.NewRequest("GET", "/fichier/"+info.ID, nil))
	if w.Code != 200 || w.Body.String() != "café" || w.Header().Get("X-Content-Type-Options") != "nosniff" {
		t.Fatalf("HTTP = %d %q %q", w.Code, w.Body.String(), w.Header().Get("X-Content-Type-Options"))
	}
	// route voisine refusée
	w = httptest.NewRecorder()
	app.fichierHandler().ServeHTTP(w, httptest.NewRequest("GET", "/fichier/"+info.ID+"/x", nil))
	if w.Code != 404 {
		t.Fatalf("sous-route = %d", w.Code)
	}
	// téléchargement : dialogue injecté, copie réelle, même fichier refusé
	dest := filepath.Join(dir, "copie.txt")
	app.dialogueEnregistrement = func(nom string) (string, error) { return dest, nil }
	r := app.TelechargerFichier(info.ID)
	if r.Erreur != "" || r.Valeur != dest {
		t.Fatalf("téléchargement = %+v", r)
	}
	got, _ := os.ReadFile(dest)
	if string(got) != "café" {
		t.Fatalf("copie = %q", got)
	}
	app.dialogueEnregistrement = func(nom string) (string, error) { return f, nil }
	if r := app.TelechargerFichier(info.ID); r.Erreur == "" {
		t.Fatal("destination identique acceptée")
	}
	// Ouvrir avec : exécutable refusé ; non-exécutable passe par l'injectable
	exe := filepath.Join(dir, "outil.EXE. ")
	os.WriteFile(exe, []byte("MZ"), 0o600)
	app.marquerFichiersChoisis([]string{exe})
	idExe := app.DecrireFichiers([]string{exe})[0].ID
	var ouvert string
	app.ouvrirAvecFichier = func(chemin string) error { ouvert = chemin; return nil }
	if r := app.OuvrirAvec(idExe); r.Erreur == "" || ouvert != "" {
		t.Fatalf("exécutable ouvert : %+v %q", r, ouvert)
	}
	if r := app.OuvrirAvec(info.ID); r.Erreur != "" || ouvert == "" {
		t.Fatalf("ouvrir avec = %+v %q", r, ouvert)
	}
	var affiche string
	app.afficherFichier = func(chemin string) error { affiche = chemin; return nil }
	if r := app.AfficherDansDossier(idExe); r.Erreur != "" || !strings.Contains(affiche, "outil") {
		t.Fatalf("afficher = %+v %q", r, affiche)
	}
	// capture : identifiant fourni et fichier vu
	rp := appPressePapiers(t, contenuPressePapiers{DIB: dib(1, 1, 24, biRGB, nil, []byte{1, 2, 3, 0})}, nil).LirePressePapiers()
	if rp.ID == "" || rp.Fichier == "" {
		t.Fatalf("capture sans id : %+v", rp)
	}
}

func TestFichiersCorrectionsDroitsEtTaille(t *testing.T) {
	// verify fichier modifié entre deux lectures via app
	app, _, _, _ := nouvelleAppDeTest(t)
	dir := t.TempDir()
	f := filepath.Join(dir, "gros.txt")
	os.WriteFile(f, []byte("petit"), 0o600)
	app.marquerFichiersChoisis([]string{f})
	id := app.DecrireFichiers([]string{f})[0].ID
	if a := app.ApercuFichier(id); a.Texte != "petit" {
		t.Fatalf("initial = %+v", a)
	}
	os.WriteFile(f, bytes.Repeat([]byte("x"), fichiers.MaxOctets+1), 0o600)
	w := httptest.NewRecorder()
	app.fichierHandler().ServeHTTP(w, httptest.NewRequest("GET", "/fichier/"+id, nil))
	if w.Code != 413 {
		t.Fatalf("fichier changé trop grand : code %d", w.Code)
	}
}

// Au dépôt, le front peut demander le fichier juste avant que Go l'enregistre.
func TestDepotDemandeAvantEnregistrement(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	f := filepath.Join(t.TempDir(), "a.txt")
	if err := os.WriteFile(f, []byte("x"), 0o600); err != nil {
		t.Fatal(err)
	}
	fini := make(chan []InfoFichier, 1)
	go func() { fini <- app.DecrireFichiers([]string{f}) }()
	time.Sleep(40 * time.Millisecond)
	app.marquerFichiersChoisis([]string{f})
	if infos := <-fini; infos[0].ID == "" || infos[0].Erreur != "" {
		t.Fatalf("dépôt refusé : %+v", infos)
	}
}

func TestFichiersCartesSeulementTourFinEtSessionAssistant(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	dir := t.TempDir()
	f1 := filepath.Join(dir, "rapport.pdf")
	f2 := filepath.Join(dir, "tableau.csv")
	f3 := filepath.Join(dir, "user.txt")
	for _, f := range []string{f1, f2, f3} {
		if err := os.WriteFile(f, []byte("x"), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	// Chemin libre jamais vu : aucun identifiant
	if infos := app.DecrireFichiers([]string{f1}); len(infos) != 1 || infos[0].ID != "" {
		t.Fatalf("chemin libre accepté : %+v", infos)
	}
	// tour_fin : la liste "fichiers" du pont est enregistrée avant le relais
	app.observerFichiers("tour_fin", map[string]any{"fichiers": []any{f1}})
	if infos := app.DecrireFichiers([]string{f1}); len(infos) != 1 || infos[0].ID == "" {
		t.Fatalf("tour_fin non enregistré : %+v", infos)
	}
	// Carte dans une réponse assistant de session rouverte : enregistrée.
	// (JSON invalide à cause des \ : réparé par ExtraireCartesFichier)
	carte := `:::carte {"type":"fichier","chemin":"` + strings.ReplaceAll(f2, `\`, `\`) + `"} :::`
	// sur Linux les chemins n'ont pas de backslash : on teste aussi avec des \
	// dans un chemin Windows mappé sur le fichier réel via une carte relative.
	app.observerFichiers("session_chargee", map[string]any{"messages": []any{
		map[string]any{"role": "assistant", "content": "Voici :\n" + carte},
	}})
	if infos := app.DecrireFichiers([]string{f2}); len(infos) != 1 || infos[0].ID == "" {
		t.Fatalf("carte assistant session non enregistrée : %+v", infos)
	}
	// Carte dans un message utilisateur : ignorée (aucun identifiant).
	carteUser := `:::carte {"type":"fichier","chemin":"` + f3 + `"} :::`
	app.observerFichiers("session_chargee", map[string]any{"messages": []any{
		map[string]any{"role": "user", "content": carteUser},
	}})
	if infos := app.DecrireFichiers([]string{f3}); len(infos) != 1 || infos[0].ID != "" {
		t.Fatalf("carte utilisateur acceptée : %+v", infos)
	}
	// Protégé, réseau et dossier refusés (jamais d'id).
	prot := filepath.Join(dir, ".env")
	os.WriteFile(prot, []byte("x"), 0o600)
	for _, chemin := range []string{prot, `\\serveur\partage\x.txt`, dir} {
		app.observerFichiers("tour_fin", map[string]any{"fichiers": []string{chemin}})
		if infos := app.DecrireFichiers([]string{chemin}); len(infos) != 1 || infos[0].ID != "" {
			t.Fatalf("chemin refusé accepté (%q) : %+v", chemin, infos)
		}
	}
	// Fichier inexistant montré par SAM : id mais décrit introuvable (carte grise)
	absent := filepath.Join(dir, "absent.pdf")
	app.observerFichiers("tour_fin", map[string]any{"fichiers": []string{absent}})
	infos := app.DecrireFichiers([]string{absent})
	if len(infos) != 1 || infos[0].Erreur == "" {
		t.Fatalf("inexistant : %+v", infos)
	}
}

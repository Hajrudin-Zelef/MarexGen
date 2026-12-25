package main

import (
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestMediaUrlsEtVlcParId(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	dir := t.TempDir()
	film := filepath.Join(dir, "film.mp4")
	if err := os.WriteFile(film, []byte("0123"), 0o600); err != nil {
		t.Fatal(err)
	}
	txt := filepath.Join(dir, "notes.txt")
	os.WriteFile(txt, []byte("x"), 0o600)
	liste := filepath.Join(dir, "liste.m3u")
	os.WriteFile(liste, []byte("#EXTM3U"), 0o600)
	app.marquerFichiersChoisis([]string{film, txt})

	// chemin libre : aucun id, donc aucune URL
	if r := app.MediaUrl("inconnu"); r.Erreur == "" {
		t.Fatalf("id inconnu accepté : %+v", r)
	}
	idFilm := app.DecrireFichiers([]string{film})[0].ID
	if idFilm == "" {
		t.Fatal("id film manquant")
	}
	r := app.MediaUrl(idFilm)
	if r.Erreur != "" || !strings.HasPrefix(r.Valeur, "http://127.0.0.1:") || !strings.Contains(r.Valeur, "/media/") {
		t.Fatalf("MediaUrl = %+v", r)
	}
	if app.srvMedia == nil || app.srvMedia.Adresse() == "" {
		t.Fatal("serveur média non démarré au premier média")
	}
	// Non média refusé.
	idTxt := app.DecrireFichiers([]string{txt})[0].ID
	if r := app.MediaUrl(idTxt); r.Erreur == "" {
		t.Fatalf("fichier texte accepté comme média : %+v", r)
	}
	// Playlist refusée (jamais enregistrée).
	if infos := app.DecrireFichiers([]string{liste}); len(infos) != 1 || infos[0].ID != "" {
		t.Fatalf("playlist enregistrée : %+v", infos)
	}
	// YouTube : id valide seulement.
	if r := app.YoutubeUrl("dQw4w9WgXcQ", "Clip"); r.Erreur != "" || !strings.HasSuffix(r.Valeur, "/youtube/dQw4w9WgXcQ") {
		t.Fatalf("YoutubeUrl = %+v", r)
	}
	for _, mauvais := range []string{"", "court", "dQw4w9WgXcQ!", "https://youtu.be/dQw4w9WgXcQ"} {
		if r := app.YoutubeUrl(mauvais, ""); r.Erreur == "" {
			t.Fatalf("YoutubeUrl(%q) accepté : %+v", mauvais, r)
		}
	}
	// Lire dans VLC : passe par Go avec le chemin résolu de l'identifiant.
	var appele string
	app.lancerVlcMedia = func(chemin string) Resultat {
		appele = chemin
		return Resultat{Valeur: chemin}
	}
	if r := app.LireDansVlc(idFilm); r.Erreur != "" || appele != film {
		t.Fatalf("LireDansVlc = %+v, chemin %q", r, appele)
	}
	appele = ""
	if r := app.LireDansVlc("inconnu"); r.Erreur == "" || appele != "" {
		t.Fatalf("id inconnu VLC : %+v %q", r, appele)
	}
	if r := app.LireDansVlc(idTxt); r.Erreur == "" || appele != "" {
		t.Fatalf("texte lancé dans VLC : %+v %q", r, appele)
	}
	if r := app.YoutubeUrl("dQw4w9WgXcQ", "Porno gratuit"); !strings.HasPrefix(r.Erreur, "Contenu interdit") {
		t.Fatalf("titre interdit accepté : %+v", r)
	}
	// VlcDisponible : injectable, cache la réponse.
	appels := 0
	app.vlcDisponibleFn = func() bool { appels++; return true }
	if !app.VlcDisponible() || !app.VlcDisponible() || appels != 1 {
		t.Fatalf("VlcDisponible : appels %d", appels)
	}

	// Fermer l'app arrête le serveur média.
	adresse := app.srvMedia.Adresse()
	app.Fermer()
	if app.srvMedia.Adresse() != "" {
		t.Fatalf("serveur encore actif après Fermer (%q)", adresse)
	}
	client := &http.Client{Timeout: time.Second}
	if _, err := client.Get(r.Valeur); err == nil {
		t.Fatal("le serveur média répond encore après Fermer")
	}
}

// media.py doit écrire vlc.json dans le même dossier que le pont, sinon SAM ne
// pourrait pas commander un VLC ouvert par le bouton.
func TestMediaEnvPartageAvecLePont(t *testing.T) {
	python, err := exec.LookPath("python3")
	if err != nil {
		t.Skip("python3 absent")
	}
	script := filepath.Join(t.TempDir(), "media.py")
	code := "import json, os\nprint(json.dumps({'env': os.environ.get('MAREXGEN_APP')}))\n"
	if err := os.WriteFile(script, []byte(code), 0o600); err != nil {
		t.Fatal(err)
	}
	app := &App{pythonMedia: python, scriptMedia: script, envMedia: []string{"MAREXGEN_APP=/donnees"}}
	rep, err := app.executerMedia("vlc-etat")
	if err != nil || rep["env"] != "/donnees" {
		t.Fatalf("env non transmis : %v %v", rep, err)
	}
}

// L'icône lance l'app depuis win/build/bin : avec « python src/bridge.py »,
// media.py doit être trouvé depuis la racine du projet.
func TestMediaTrouveDepuisUnAutreDossier(t *testing.T) {
	if _, err := exec.LookPath("python3"); err != nil {
		t.Skip("python3 absent")
	}
	racine := t.TempDir()
	if err := os.Mkdir(filepath.Join(racine, "src"), 0o700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(racine, "src", "media.py"), []byte("print('{\"vlc\": true}')\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	for _, commande := range []string{"python3 src/bridge.py", "python3"} {
		app := &App{dirMedia: racine}
		app.pythonMedia, app.scriptMedia = commandeMedia(commande)
		if !app.VlcDisponible() {
			t.Fatalf("VLC non détecté avec %q", commande)
		}
	}
}

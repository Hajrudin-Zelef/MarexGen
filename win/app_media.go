package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"

	"marexgen/win/fichiers"
)

// Lot 14k : médias locaux (serveur HTTP loopback, VLC par media.py, YouTube).
// Le frontend ne fournit jamais de chemin : il donne un identifiant déjà
// enregistré par Go. « Lire dans VLC » passe par Go, qui lance media.py avec
// le chemin résolu de l'identifiant : une seule façon d'ouvrir VLC.

func (a *App) serveurMedia() *fichiers.ServeurMedia {
	a.mediaMu.Lock()
	defer a.mediaMu.Unlock()
	if a.srvMedia == nil {
		a.srvMedia = fichiers.NouveauServeurMedia(a.registreFichiers())
	}
	return a.srvMedia
}

// MediaUrl : démarre le serveur média au premier média et rend l'adresse à
// jeton du fichier (jamais un chemin dans l'adresse).
func (a *App) MediaUrl(id string) Resultat {
	url, err := a.serveurMedia().URLMedia(id)
	if err != nil {
		return Resultat{Erreur: err.Error()}
	}
	return Resultat{Valeur: url}
}

// YoutubeUrl : page locale minimale portant l'iframe youtube-nocookie.
func (a *App) YoutubeUrl(id, titre string) Resultat {
	if fichiers.EstContenuInterdit(titre) {
		return Resultat{Erreur: fichiers.ErrContenuInterdit.Error()}
	}
	url, err := a.serveurMedia().URLYoutube(id)
	if err != nil {
		return Resultat{Erreur: "identifiant YouTube invalide"}
	}
	return Resultat{Valeur: url}
}

// LireDansVlc : un clic « Lire dans VLC » sur un fichier déjà vu par Go.
func (a *App) LireDansVlc(id string) Resultat {
	reg := a.registreFichiers()
	chemin, _, err := reg.Resoudre(id)
	if err != nil {
		return Resultat{Erreur: "fichier introuvable"}
	}
	base := filepath.Base(chemin)
	if fichiers.EstListeLecture(base) || fichiers.GenreMedia(base) == "" {
		return Resultat{Erreur: "format média non pris en charge"}
	}
	if fichiers.EstContenuInterdit(chemin) {
		return Resultat{Erreur: fichiers.ErrContenuInterdit.Error()}
	}
	if a.lancerVlcMedia != nil {
		return a.lancerVlcMedia(chemin)
	}
	rep, err := a.executerMedia("vlc", chemin)
	if err != nil {
		return Resultat{Erreur: erreurMedia(rep, err)}
	}
	return Resultat{Valeur: chemin}
}

// VlcDisponible : VLC installé ? (détecté par media.py, réponse mise en cache)
func (a *App) VlcDisponible() bool {
	a.mediaMu.Lock()
	if a.vlcDispoCalcule {
		v := a.vlcDispoValeur
		a.mediaMu.Unlock()
		return v
	}
	fn := a.vlcDisponibleFn
	a.mediaMu.Unlock()
	if fn != nil {
		v := fn()
		a.mediaMu.Lock()
		a.vlcDispoCalcule, a.vlcDispoValeur = true, v
		a.mediaMu.Unlock()
		return v
	}
	rep, err := a.executerMedia("disponible")
	if err != nil {
		return false
	}
	v, _ := rep["vlc"].(bool)
	if _, ok := rep["vlc"]; ok {
		a.mediaMu.Lock()
		a.vlcDispoCalcule, a.vlcDispoValeur = true, v
		a.mediaMu.Unlock()
	}
	return v
}

// executerMedia : lance src/media.py (UTF-8, une ligne JSON sur stdout, sans
// console Windows). Délai court : les commandes rendent la main tout de suite.
func (a *App) executerMedia(args ...string) (map[string]any, error) {
	python := a.pythonMedia
	if python == "" {
		python = "python"
	}
	script := a.scriptMedia
	if script == "" {
		script = filepath.Join("src", "media.py")
	}
	ctx, annuler := context.WithTimeout(context.Background(), 20*time.Second)
	defer annuler()
	cmd := exec.CommandContext(ctx, python, append([]string{script}, args...)...)
	cmd.Env = append(append(os.Environ(), "PYTHONIOENCODING=utf-8"), a.envMedia...)
	// Comme le pont : « src/bridge.py » est relatif à la racine du projet, pas à
	// win/build/bin d'où l'icône lance l'app.
	cmd.Dir = a.dirMedia
	sansConsole(cmd)
	var sortie, errSortie bytes.Buffer
	cmd.Stdout = &sortie
	cmd.Stderr = &errSortie
	err := cmd.Run()
	var rep map[string]any
	ligne := strings.TrimSpace(sortie.String())
	if i := strings.LastIndexByte(ligne, '\n'); i >= 0 {
		ligne = ligne[i+1:]
	}
	if ligne != "" {
		_ = json.Unmarshal([]byte(ligne), &rep)
	}
	if err != nil {
		return rep, err
	}
	return rep, nil
}

func erreurMedia(rep map[string]any, err error) string {
	if rep != nil {
		if e, ok := rep["erreur"].(string); ok && e != "" {
			return e
		}
	}
	var ee *exec.ExitError
	if errors.As(err, &ee) {
		return "media.py a échoué"
	}
	if errors.Is(err, context.DeadlineExceeded) {
		return "media.py ne répond pas"
	}
	return "media.py indisponible"
}

// commandeMedia : extrait l'interpréteur Python et le script media.py de la
// commande du pont (ex. `"C:\...\python.exe" "C:\...\src\bridge.py"`).
func commandeMedia(cmdPython string) (string, string) {
	mots := decouperCommandeSimple(cmdPython)
	python := "python"
	if len(mots) > 0 && strings.TrimSpace(mots[0]) != "" {
		python = mots[0]
	}
	script := ""
	for _, m := range mots {
		if strings.EqualFold(filepath.Base(m), "bridge.py") {
			script = filepath.Join(filepath.Dir(m), "media.py")
			break
		}
	}
	if script == "" {
		script = filepath.Join("src", "media.py") // relatif à dirMedia
	}
	return python, script
}

func decouperCommandeSimple(s string) []string {
	var mots []string
	var mot strings.Builder
	var ouvert rune
	for _, r := range s {
		switch {
		case ouvert != 0:
			if r == ouvert {
				ouvert = 0
			} else {
				mot.WriteRune(r)
			}
		case r == '"' || r == '\'':
			ouvert = r
		case r == ' ' || r == '\t':
			if mot.Len() > 0 {
				mots = append(mots, mot.String())
				mot.Reset()
			}
		default:
			mot.WriteRune(r)
		}
	}
	if mot.Len() > 0 {
		mots = append(mots, mot.String())
	}
	return mots
}

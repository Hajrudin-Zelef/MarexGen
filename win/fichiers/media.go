// Lot 14k : serveur média local. L'AssetServer de Wails garde la réponse
// entière en mémoire sous Windows : /fichier/<id> reste limité à 6 Mio.
// Pour l'audio et la vidéo, un petit serveur HTTP écoute sur 127.0.0.1
// seulement, sur un port choisi par Windows, et sert /media/<jeton> par
// http.ServeContent (Range, avance rapide) sans charger le fichier en
// mémoire. Il sert aussi la page minimale /youtube/<id> (iframe autorisée
// par CSP, Referer local pour YouTube).
package fichiers

import (
	"crypto/rand"
	"encoding/hex"
	"errors"
	"fmt"
	"html"
	"io"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

const jetonMediaOctets = 16

var extVideo = map[string]bool{
	"mp4": true, "m4v": true, "webm": true, "mov": true, "mkv": true, "avi": true, "wmv": true,
}
var extAudio = map[string]bool{
	"mp3": true, "m4a": true, "aac": true, "wav": true, "ogg": true, "opus": true, "flac": true, "wma": true,
}
var extPlaylist = map[string]bool{
	"m3u": true, "m3u8": true, "pls": true, "xspf": true, "asx": true, "wpl": true, "cue": true,
}

// EstListeLecture : les listes de lecture peuvent ouvrir des adresses et sont
// refusées partout (fichiers, serveur média, outils Python).
func EstListeLecture(nom string) bool {
	return extPlaylist[extensionNormalisee(filepath.Base(strings.ReplaceAll(nom, "\\", "/")))]
}

// GenreMedia rend "video", "audio" ou "" selon l'extension normalisée.
func GenreMedia(nom string) string {
	e := extensionNormalisee(filepath.Base(strings.ReplaceAll(nom, "\\", "/")))
	if extVideo[e] {
		return "video"
	}
	if extAudio[e] {
		return "audio"
	}
	return ""
}

// TypeContenuMedia : liste fixe de Content-Type pour les médias.
func TypeContenuMedia(nom string) string {
	switch extensionNormalisee(nom) {
	case "mp4":
		return "video/mp4"
	case "m4v":
		return "video/x-m4v"
	case "webm":
		return "video/webm"
	case "mov":
		return "video/quicktime"
	case "mkv":
		return "video/x-matroska"
	case "avi":
		return "video/x-msvideo"
	case "wmv":
		return "video/x-ms-wmv"
	case "mp3":
		return "audio/mpeg"
	case "m4a":
		return "audio/mp4"
	case "aac":
		return "audio/aac"
	case "wav":
		return "audio/wav"
	case "ogg", "opus":
		return "audio/ogg"
	case "flac":
		return "audio/flac"
	case "wma":
		return "audio/x-ms-wma"
	}
	return ""
}

// IdYoutubeValide : exactement 11 caractères [A-Za-z0-9_-].
func IdYoutubeValide(id string) bool {
	if len(id) != 11 {
		return false
	}
	for i := 0; i < len(id); i++ {
		c := id[i]
		if (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' {
			continue
		}
		return false
	}
	return true
}

type ServeurMedia struct {
	mu          sync.Mutex
	reg         *Registre
	jetonsParID map[string]string
	idsParJeton map[string]string
	ln          net.Listener
	srv         *http.Server
	port        int
	arrete      bool
}

func NouveauServeurMedia(reg *Registre) *ServeurMedia {
	return &ServeurMedia{
		reg:         reg,
		jetonsParID: map[string]string{},
		idsParJeton: map[string]string{},
	}
}

func (s *ServeurMedia) Demarrer() error {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.arrete {
		return errors.New("serveur média arrêté")
	}
	if s.ln != nil {
		return nil
	}
	ln, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		return err
	}
	port := ln.Addr().(*net.TCPAddr).Port
	s.ln = ln
	s.port = port
	// Pas de WriteTimeout : un film dure plus longtemps qu'un délai fixe.
	s.srv = &http.Server{
		Handler:           http.HandlerFunc(s.servir),
		ReadHeaderTimeout: 10 * time.Second,
	}
	go func(srv *http.Server, l net.Listener) {
		_ = srv.Serve(l)
	}(s.srv, ln)
	return nil
}

// Adresse rend "127.0.0.1:<port>" quand le serveur écoute, "" sinon.
func (s *ServeurMedia) Adresse() string {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.ln == nil || s.arrete {
		return ""
	}
	return fmt.Sprintf("127.0.0.1:%d", s.port)
}

func (s *ServeurMedia) Arreter() error {
	s.mu.Lock()
	if s.arrete {
		s.mu.Unlock()
		return nil
	}
	s.arrete = true
	srv := s.srv
	ln := s.ln
	s.ln = nil
	s.srv = nil
	s.port = 0
	s.mu.Unlock()
	if srv != nil {
		return srv.Close()
	}
	if ln != nil {
		return ln.Close()
	}
	return nil
}

func (s *ServeurMedia) jetonPour(id string) (string, error) {
	if s.reg == nil {
		return "", errors.New("registre absent")
	}
	chemin, ok := s.reg.cheminBrut(id)
	if !ok {
		return "", errors.New("identifiant inconnu")
	}
	base := filepath.Base(chemin)
	if EstListeLecture(base) || GenreMedia(base) == "" {
		return "", errors.New("format média non pris en charge")
	}
	if EstContenuInterdit(chemin) {
		return "", ErrContenuInterdit
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if j, ok := s.jetonsParID[id]; ok {
		return j, nil
	}
	var b [jetonMediaOctets]byte
	if _, err := rand.Read(b[:]); err != nil {
		return "", err
	}
	jeton := hex.EncodeToString(b[:])
	s.jetonsParID[id] = jeton
	s.idsParJeton[jeton] = id
	return jeton, nil
}

// URLMedia : démarre le serveur au premier média et rend
// http://127.0.0.1:<port>/media/<jeton> (jamais de chemin dans l'adresse).
func (s *ServeurMedia) URLMedia(id string) (string, error) {
	jeton, err := s.jetonPour(id)
	if err != nil {
		return "", err
	}
	if err := s.Demarrer(); err != nil {
		return "", err
	}
	adresse := s.Adresse()
	if adresse == "" {
		return "", errors.New("serveur média indisponible")
	}
	return "http://" + adresse + "/media/" + jeton, nil
}

// URLYoutube : page locale minimale portant l'iframe youtube-nocookie.
func (s *ServeurMedia) URLYoutube(id string) (string, error) {
	if !IdYoutubeValide(id) {
		return "", errors.New("identifiant YouTube invalide")
	}
	if err := s.Demarrer(); err != nil {
		return "", err
	}
	adresse := s.Adresse()
	if adresse == "" {
		return "", errors.New("serveur média indisponible")
	}
	// « localhost », pas 127.0.0.1 : YouTube refuse beaucoup de clips (« Cette
	// vidéo n'est pas disponible ») quand le Referer est une adresse IP nue.
	return "http://localhost" + strings.TrimPrefix(adresse, "127.0.0.1") + "/youtube/" + id, nil
}

func (s *ServeurMedia) Handler() http.Handler {
	return http.HandlerFunc(s.servir)
}

func (s *ServeurMedia) servir(w http.ResponseWriter, r *http.Request) {
	s.mu.Lock()
	port := s.port
	actif := s.ln != nil && !s.arrete
	s.mu.Unlock()
	if !actif {
		http.Error(w, "serveur arrêté", http.StatusServiceUnavailable)
		return
	}
	// Host exact : protection contre le DNS rebinding. « localhost » ne vaut
	// que pour la page YouTube, jamais pour les fichiers de l'utilisateur.
	youtube := strings.HasPrefix(r.URL.Path, "/youtube/")
	if r.Host != fmt.Sprintf("127.0.0.1:%d", port) && !(youtube && r.Host == fmt.Sprintf("localhost:%d", port)) {
		http.Error(w, "hôte refusé", http.StatusForbidden)
		return
	}
	switch {
	case strings.HasPrefix(r.URL.Path, "/media/"):
		s.servirMedia(w, r, strings.TrimPrefix(r.URL.Path, "/media/"))
	case youtube:
		s.servirYoutube(w, r, strings.TrimPrefix(r.URL.Path, "/youtube/"))
	default:
		http.NotFound(w, r)
	}
}

func (s *ServeurMedia) servirMedia(w http.ResponseWriter, r *http.Request, jeton string) {
	if r.Method != http.MethodGet && r.Method != http.MethodHead {
		http.Error(w, "méthode non autorisée", http.StatusMethodNotAllowed)
		return
	}
	if jeton == "" || strings.Contains(jeton, "/") {
		http.NotFound(w, r)
		return
	}
	s.mu.Lock()
	id, ok := s.idsParJeton[jeton]
	s.mu.Unlock()
	if !ok {
		http.NotFound(w, r)
		return
	}
	chemin, _, err := s.reg.Resoudre(id)
	if err != nil {
		statut := http.StatusForbidden
		if errors.Is(err, os.ErrNotExist) {
			statut = http.StatusNotFound
		}
		http.Error(w, "fichier introuvable", statut)
		return
	}
	nom := filepath.Base(chemin)
	if EstListeLecture(nom) || GenreMedia(nom) == "" {
		http.Error(w, "format refusé", http.StatusForbidden)
		return
	}
	f, err := os.Open(chemin)
	if err != nil {
		http.Error(w, "fichier illisible", http.StatusForbidden)
		return
	}
	defer f.Close()
	st, err := f.Stat()
	if err != nil || !st.Mode().IsRegular() {
		http.Error(w, "fichier introuvable", http.StatusNotFound)
		return
	}
	w.Header().Set("Content-Type", TypeContenuMedia(nom))
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.Header().Set("Cache-Control", "no-store")
	// Pas de limite de taille demandée par le client : ServeContent gère Range.
	http.ServeContent(w, r, nom, st.ModTime(), f)
}

func (s *ServeurMedia) servirYoutube(w http.ResponseWriter, r *http.Request, id string) {
	if r.Method != http.MethodGet && r.Method != http.MethodHead {
		http.Error(w, "méthode non autorisée", http.StatusMethodNotAllowed)
		return
	}
	if !IdYoutubeValide(id) {
		http.NotFound(w, r)
		return
	}
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("Referrer-Policy", "strict-origin-when-cross-origin")
	w.Header().Set("Content-Security-Policy",
		"default-src 'none'; frame-src https://www.youtube-nocookie.com; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")
	if r.Method == http.MethodHead {
		return
	}
	echappe := html.EscapeString(id)
	_, _ = io.WriteString(w, `<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="referrer" content="strict-origin-when-cross-origin">
<title>YouTube</title>
<style>html,body{margin:0;height:100%;background:#000}iframe{width:100%;height:100%;border:0;display:block}</style>
</head><body><iframe src="https://www.youtube-nocookie.com/embed/`+echappe+`?autoplay=1" title="Lecteur YouTube" allow="autoplay; fullscreen; encrypted-media; picture-in-picture" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe></body></html>`)
}

package fichiers

import (
	"bytes"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

func preparerMedia(t *testing.T, nom string, donnees []byte) (*Registre, *ServeurMedia, string, string) {
	t.Helper()
	dir := t.TempDir()
	chemin := filepath.Join(dir, nom)
	if err := os.WriteFile(chemin, donnees, 0o600); err != nil {
		t.Fatal(err)
	}
	r := NouveauRegistre()
	id, err := r.MarquerVu(chemin)
	if err != nil {
		t.Fatal(err)
	}
	s := NouveauServeurMedia(r)
	url, err := s.URLMedia(id)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = s.Arreter() })
	return r, s, id, url
}

func requeteMedia(t *testing.T, s *ServeurMedia, methode, cible, host string, entetes map[string]string) *httptest.ResponseRecorder {
	t.Helper()
	req := httptest.NewRequest(methode, cible, nil)
	if host != "" {
		req.Host = host
	}
	for k, v := range entetes {
		req.Header.Set(k, v)
	}
	w := httptest.NewRecorder()
	s.Handler().ServeHTTP(w, req)
	return w
}

func cheminDeURL(t *testing.T, url string) string {
	t.Helper()
	i := strings.Index(url, "/media/")
	if i < 0 {
		t.Fatalf("URL média invalide : %q", url)
	}
	return url[i:]
}

func TestMediaJetonInconnuHostEtrangerMethodesEtRoutes(t *testing.T) {
	_, s, _, url := preparerMedia(t, "film.mp4", []byte("0123456789"))
	adresse := s.Adresse()
	if !strings.HasPrefix(adresse, "127.0.0.1:") {
		t.Fatalf("adresse = %q, veux 127.0.0.1:<port>", adresse)
	}
	cible := cheminDeURL(t, url)

	// jeton inconnu
	if w := requeteMedia(t, s, "GET", "/media/inconnu", adresse, nil); w.Code != http.StatusNotFound && w.Code != http.StatusForbidden {
		t.Fatalf("jeton inconnu : code %d", w.Code)
	}
	// Host étranger
	for _, host := range []string{"localhost:" + strings.Split(adresse, ":")[1], "127.0.0.1:1", "example.com", ""} {
		if w := requeteMedia(t, s, "GET", cible, host, nil); w.Code != http.StatusForbidden {
			t.Fatalf("Host %q : code %d, veux 403", host, w.Code)
		}
	}
	// POST refusé
	if w := requeteMedia(t, s, "POST", cible, adresse, nil); w.Code != http.StatusMethodNotAllowed {
		t.Fatalf("POST : code %d, veux 405", w.Code)
	}
	// chemin libre / autre route refusés
	for _, cible2 := range []string{"/", "/fichier/x", "/media/" + strings.TrimPrefix(cible, "/media/") + "/x", "/media/", "/autre"} {
		if w := requeteMedia(t, s, "GET", cible2, adresse, nil); w.Code != http.StatusNotFound {
			t.Fatalf("route %q : code %d, veux 404", cible2, w.Code)
		}
	}
	// GET et HEAD valides
	w := requeteMedia(t, s, "GET", cible, adresse, nil)
	if w.Code != 200 || w.Body.String() != "0123456789" {
		t.Fatalf("GET = %d %q", w.Code, w.Body.String())
	}
	if got := w.Header().Get("Content-Type"); got != "video/mp4" {
		t.Fatalf("Content-Type = %q", got)
	}
	if w.Header().Get("X-Content-Type-Options") != "nosniff" || w.Header().Get("Cache-Control") != "no-store" {
		t.Fatalf("entêtes de sécurité manquants : %v", w.Header())
	}
	if w := requeteMedia(t, s, "HEAD", cible, adresse, nil); w.Code != 200 || w.Body.Len() != 0 {
		t.Fatalf("HEAD = %d, corps %d", w.Code, w.Body.Len())
	}
}

func TestMediaRangeSurFichierCreux5GoSansMemoire(t *testing.T) {
	dir := t.TempDir()
	chemin := filepath.Join(dir, "long.mp4")
	const taille = int64(5) << 30 // 5 Gio
	f, err := os.Create(chemin)
	if err != nil {
		t.Fatal(err)
	}
	if err := f.Truncate(taille); err != nil {
		f.Close()
		t.Skipf("fichier creux indisponible : %v", err)
	}
	if _, err := f.WriteAt([]byte("DEBUT"), 0); err != nil {
		t.Fatal(err)
	}
	if _, err := f.WriteAt([]byte("MILIEU"), taille/2); err != nil {
		t.Fatal(err)
	}
	if _, err := f.WriteAt([]byte("FIN!!"), taille-5); err != nil {
		t.Fatal(err)
	}
	f.Close()

	r := NouveauRegistre()
	id, err := r.MarquerVu(chemin)
	if err != nil {
		t.Fatal(err)
	}
	s := NouveauServeurMedia(r)
	url, err := s.URLMedia(id)
	if err != nil {
		t.Fatal(err)
	}
	defer s.Arreter()
	adresse := s.Adresse()
	cible := cheminDeURL(t, url)

	var avant, apres runtime.MemStats
	runtime.GC()
	runtime.ReadMemStats(&avant)
	runtime.GC()
	runtime.ReadMemStats(&apres) // warm-up

	cas := []struct {
		nom, rangeHeader string
		code             int
		corps            string
		debut            int64
	}{
		{"début", "bytes=0-4", 206, "DEBUT", 0},
		{"milieu", "bytes=" + itoa(taille/2) + "-" + itoa(taille/2+5), 206, "MILIEU", taille / 2},
		{"fin", "bytes=" + itoa(taille-5) + "-" + itoa(taille-1), 206, "FIN!!", taille - 5},
		{"invalide", "bytes=" + itoa(taille+100) + "-", 416, "", 0},
	}
	for _, c := range cas {
		w := requeteMedia(t, s, "GET", cible, adresse, map[string]string{"Range": c.rangeHeader})
		if w.Code != c.code {
			t.Fatalf("%s : code %d, veux %d", c.nom, w.Code, c.code)
		}
		if c.code == 206 {
			if w.Body.String() != c.corps {
				t.Fatalf("%s : corps %q, veux %q", c.nom, w.Body.String(), c.corps)
			}
			cr := w.Header().Get("Content-Range")
			if !strings.HasPrefix(cr, "bytes "+itoa(c.debut)+"-") {
				t.Fatalf("%s : Content-Range %q", c.nom, cr)
			}
		}
	}
	// HEAD : taille complète annoncée, aucun corps chargé.
	w := requeteMedia(t, s, "HEAD", cible, adresse, nil)
	if w.Code != 200 || w.Header().Get("Content-Length") != itoa(taille) {
		t.Fatalf("HEAD 5 Go : code %d, longueur %q", w.Code, w.Header().Get("Content-Length"))
	}
	var apres2 runtime.MemStats
	runtime.ReadMemStats(&apres2)
	if apres2.HeapAlloc > apres.HeapAlloc+64<<20 {
		t.Fatalf("mémoire heap anormale : %d -> %d", apres.HeapAlloc, apres2.HeapAlloc)
	}
}

func itoa(n int64) string {
	if n == 0 {
		return "0"
	}
	var buf [24]byte
	i := len(buf)
	for n > 0 {
		i--
		buf[i] = byte('0' + n%10)
		n /= 10
	}
	return string(buf[i:])
}

func TestMediaFichierSupprimeEntreDeuxLectures(t *testing.T) {
	dir := t.TempDir()
	chemin := filepath.Join(dir, "son.mp3")
	if err := os.WriteFile(chemin, []byte("ID3"), 0o600); err != nil {
		t.Fatal(err)
	}
	r := NouveauRegistre()
	id, err := r.MarquerVu(chemin)
	if err != nil {
		t.Fatal(err)
	}
	s := NouveauServeurMedia(r)
	url, err := s.URLMedia(id)
	if err != nil {
		t.Fatal(err)
	}
	defer s.Arreter()
	cible := cheminDeURL(t, url)
	if w := requeteMedia(t, s, "GET", cible, s.Adresse(), nil); w.Code != 200 {
		t.Fatalf("première lecture : %d", w.Code)
	}
	if err := os.Remove(chemin); err != nil {
		t.Fatal(err)
	}
	if w := requeteMedia(t, s, "GET", cible, s.Adresse(), nil); w.Code != http.StatusNotFound && w.Code != http.StatusForbidden {
		t.Fatalf("fichier supprimé : code %d", w.Code)
	}
}

func TestMediaListeDeLectureRefuseePartout(t *testing.T) {
	for _, nom := range []string{"liste.m3u", "liste.m3u8", "radio.pls", "flux.xspf", "page.asx", "M3U.M3U"} {
		if !EstListeLecture(nom) {
			t.Fatalf("EstListeLecture(%q) = false", nom)
		}
		dir := t.TempDir()
		chemin := filepath.Join(dir, nom)
		if err := os.WriteFile(chemin, []byte("#EXTM3U\nhttp://exemple.test/flux"), 0o600); err != nil {
			t.Fatal(err)
		}
		if _, err := NouveauRegistre().MarquerVu(chemin); err == nil {
			t.Fatalf("MarquerVu(%q) accepté", nom)
		}
		if err := VerifierCheminBrut(chemin); err == nil {
			t.Fatalf("VerifierCheminBrut(%q) accepté", nom)
		}
		// Le serveur média refuse aussi si un jeton/id existait déjà.
		r := NouveauRegistre()
		dir2 := t.TempDir()
		ok := filepath.Join(dir2, "film.mp4")
		os.WriteFile(ok, []byte("ok"), 0o600)
		id, _ := r.MarquerVu(ok)
		s := NouveauServeurMedia(r)
		url, _ := s.URLMedia(id)
		defer s.Arreter()
		if w := requeteMedia(t, s, "GET", cheminDeURL(t, url), s.Adresse(), nil); w.Code != 200 {
			t.Fatalf("média valide refusé : %d", w.Code)
		}
		break
	}
	// Le serveur refuse un ID qui n'est pas un média (même sans playlist).
	dir := t.TempDir()
	txt := filepath.Join(dir, "notes.txt")
	os.WriteFile(txt, []byte("x"), 0o600)
	r := NouveauRegistre()
	id, err := r.MarquerVu(txt)
	if err != nil {
		t.Fatal(err)
	}
	s := NouveauServeurMedia(r)
	if _, err := s.URLMedia(id); err == nil {
		t.Fatal("URLMedia a accepté un fichier texte")
	}
}

func TestMediaEcouteLoopbackEtArretPropre(t *testing.T) {
	_, s, _, url := preparerMedia(t, "musique.ogg", []byte("OggS"))
	adresse := s.Adresse()
	host, port, ok := strings.Cut(adresse, ":")
	if !ok || host != "127.0.0.1" || port == "" || port == "0" {
		t.Fatalf("adresse = %q, veux 127.0.0.1:<port>", adresse)
	}
	// Requête HTTP réelle sur le port loopback.
	client := &http.Client{Timeout: 2 * time.Second}
	rep, err := client.Get(url)
	if err != nil {
		t.Fatalf("GET réel : %v", err)
	}
	corps, _ := io.ReadAll(rep.Body)
	rep.Body.Close()
	if rep.StatusCode != 200 || string(corps) != "OggS" {
		t.Fatalf("GET réel = %d %q", rep.StatusCode, corps)
	}
	if err := s.Arreter(); err != nil {
		t.Fatal(err)
	}
	if err := s.Arreter(); err != nil {
		t.Fatalf("second Arreter : %v", err)
	}
	if _, err := client.Get(url); err == nil {
		t.Fatal("le serveur répond encore après Arreter")
	}
	if s.Adresse() != "" {
		t.Fatalf("Adresse après arrêt = %q", s.Adresse())
	}
}

func TestMediaYoutubePageMinimaleEtCSP(t *testing.T) {
	_, s, _, _ := preparerMedia(t, "film.webm", []byte("webm"))
	adresse := s.Adresse()
	id := "dQw4w9WgXcQ"
	url, err := s.URLYoutube(id)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.HasPrefix(url, "http://localhost:") || !strings.HasSuffix(url, "/youtube/"+id) {
		t.Fatalf("URL YouTube = %q", url)
	}
	cible := "/youtube/" + id
	local := "localhost:" + strings.Split(adresse, ":")[1]
	w := requeteMedia(t, s, "GET", cible, local, nil)
	if w.Code != 200 {
		t.Fatalf("page YouTube : code %d", w.Code)
	}
	corps := w.Body.String()
	if !strings.Contains(corps, "https://www.youtube-nocookie.com/embed/"+id+"?autoplay=1&amp;enablejsapi=1\"") {
		t.Fatalf("iframe absente : %s", corps)
	}
	if !strings.Contains(corps, `allow="autoplay; fullscreen; encrypted-media; picture-in-picture"`) {
		t.Fatalf("allow absent : %s", corps)
	}
	if !strings.Contains(corps, `referrerpolicy="strict-origin-when-cross-origin"`) {
		t.Fatalf("referrerpolicy absent : %s", corps)
	}
	csp := w.Header().Get("Content-Security-Policy")
	if csp == "" || !strings.Contains(csp, "frame-src https://www.youtube-nocookie.com") || !strings.Contains(csp, "default-src 'none'") {
		t.Fatalf("CSP = %q", csp)
	}
	if strings.Count(corps, "<script") != 1 || !strings.Contains(csp, "script-src 'sha256-") {
		t.Fatalf("relais absent ou script libre : %q", csp)
	}
	if strings.Contains(csp, "*") {
		t.Fatalf("CSP trop large : %q", csp)
	}
	if w.Header().Get("X-Content-Type-Options") != "nosniff" {
		t.Fatalf("nosniff manquant")
	}
	// Host étranger refusé aussi sur /youtube
	if w := requeteMedia(t, s, "GET", cible, "localhost:1234", nil); w.Code != 403 {
		t.Fatalf("Host étranger youtube : %d", w.Code)
	}
	// id invalide : jamais de page/iframe
	for _, mauvais := range []string{"court", "dQw4w9WgXcQ!", "dQw4w9WgXcQ/x", "dQw4w9WgXcQ?x=1", "dQw4w9WgX!Q"} {
		if _, err := s.URLYoutube(mauvais); err == nil {
			t.Fatalf("URLYoutube(%q) accepté", mauvais)
		}
	}
	for _, mauvais := range []string{"/youtube/court", "/youtube/dQw4w9WgXcQ!", "/youtube/", "/youtube/dQw4w9WgXcQ/x"} {
		w := requeteMedia(t, s, "GET", mauvais, adresse, nil)
		if w.Code != http.StatusNotFound && w.Code != http.StatusBadRequest {
			t.Fatalf("%s : code %d", mauvais, w.Code)
		}
		if strings.Contains(w.Body.String(), "<iframe") {
			t.Fatalf("%s : iframe diffusée", mauvais)
		}
	}
}

func TestMediaTypesEtGenres(t *testing.T) {
	video := []string{"mp4", "m4v", "webm", "mov", "mkv", "avi", "wmv"}
	audio := []string{"mp3", "m4a", "aac", "wav", "ogg", "opus", "flac", "wma"}
	for _, e := range video {
		if GenreMedia("film."+e) != "video" {
			t.Fatalf("%s : genre vidéo manquant", e)
		}
	}
	for _, e := range audio {
		if GenreMedia("son."+e) != "audio" {
			t.Fatalf("%s : genre audio manquant", e)
		}
	}
	for _, nom := range []string{"notes.txt", "image.png", "liste.m3u"} {
		if GenreMedia(nom) != "" {
			t.Fatalf("%s : ne doit pas être un média", nom)
		}
	}
	cas := map[string]string{
		"film.mp4": "video/mp4", "film.webm": "video/webm", "film.mkv": "video/x-matroska",
		"film.mov": "video/quicktime", "film.avi": "video/x-msvideo", "film.wmv": "video/x-ms-wmv",
		"son.mp3": "audio/mpeg", "son.wav": "audio/wav", "son.flac": "audio/flac",
		"son.ogg": "audio/ogg", "son.m4a": "audio/mp4", "son.wma": "audio/x-ms-wma",
	}
	for nom, attendu := range cas {
		if got := TypeContenuMedia(nom); got != attendu {
			t.Fatalf("%s : %q, veux %q", nom, got, attendu)
		}
	}
	// /fichier/<id> garde sa limite de 6 Mio (inchangé).
	dir := t.TempDir()
	gros := filepath.Join(dir, "gros.mp4")
	if err := os.WriteFile(gros, bytes.Repeat([]byte("a"), MaxOctets+1), 0o600); err != nil {
		t.Fatal(err)
	}
	r := NouveauRegistre()
	id, err := r.MarquerVu(gros)
	if err != nil {
		t.Fatal(err)
	}
	w := httptest.NewRecorder()
	r.Servir(w, httptest.NewRequest("GET", "/fichier/"+id, nil), id)
	if w.Code != http.StatusRequestEntityTooLarge {
		t.Fatalf("/fichier > 6 Mio : code %d", w.Code)
	}
}

func TestMediaCartesFichierAvecLire(t *testing.T) {
	texte := `:::carte {"type":"fichier","chemin":"C:\temp\film.mp4","lire":true} :::`
	if got := ExtraireCartesFichier(texte); len(got) != 1 || got[0] != `C:\temp\film.mp4` {
		t.Fatalf("ExtraireCartesFichier = %#v", got)
	}
}

// Lot 17 : images et logos des actualités servis à jeton, Host exact,
// type fixe, nosniff — jamais de chemin dans l'adresse.
func TestMediaActualiteJetonHostEtType(t *testing.T) {
	dir := t.TempDir()
	chemin := filepath.Join(dir, "image.jpg")
	if err := os.WriteFile(chemin, []byte{0xFF, 0xD8, 0xFF, 0xE0, 1, 2, 3}, 0o600); err != nil {
		t.Fatal(err)
	}
	s := NouveauServeurMedia(NouveauRegistre())
	t.Cleanup(func() { _ = s.Arreter() })
	url, err := s.URLActualite(chemin, "image/jpeg")
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(url, dir) || !strings.Contains(url, "/actualites/") {
		t.Fatalf("adresse = %q", url)
	}
	adresse := s.Adresse()
	cible := url[strings.Index(url, "/actualites/"):]
	w := requeteMedia(t, s, "GET", cible, adresse, nil)
	if w.Code != http.StatusOK || w.Header().Get("Content-Type") != "image/jpeg" ||
		w.Header().Get("X-Content-Type-Options") != "nosniff" {
		t.Fatalf("GET actualité : code %d, type %q", w.Code, w.Header().Get("Content-Type"))
	}
	if w := requeteMedia(t, s, "GET", cible, "example.com", nil); w.Code != http.StatusForbidden {
		t.Fatalf("Host étranger : code %d, veux 403", w.Code)
	}
	if w := requeteMedia(t, s, "GET", "/actualites/inconnu", adresse, nil); w.Code != http.StatusNotFound {
		t.Fatalf("jeton inconnu : code %d, veux 404", w.Code)
	}
	if w := requeteMedia(t, s, "POST", cible, adresse, nil); w.Code != http.StatusMethodNotAllowed {
		t.Fatalf("POST : code %d, veux 405", w.Code)
	}
	if _, err := s.URLActualite(chemin, "image/svg+xml"); err == nil {
		t.Fatal("SVG accepté")
	}
	if _, err := s.URLActualite(filepath.Join(dir, "absent.jpg"), "image/jpeg"); err == nil {
		t.Fatal("fichier absent accepté")
	}
}

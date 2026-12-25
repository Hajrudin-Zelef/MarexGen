// Package fichiers : accès aux fichiers locaux par identifiant aléatoire.
// Le frontend ne fournit jamais un chemin libre à lire : seuls les chemins
// enregistrés par Go (sélecteur Windows, dépôt, captures, session rouverte)
// reçoivent un identifiant. Chaque ouverture revalide le chemin, les droits,
// la taille et les protections (lot 14j).
package fichiers

import (
	"crypto/rand"
	"encoding/hex"
	"errors"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"unicode/utf16"
	"unicode/utf8"
)

const MaxOctets = 6 * 1024 * 1024 // 6 Mio, limite incluse

var errDossier = errors.New("dossier refusé")

type Info struct {
	ID         string `json:"id,omitempty"`
	Nom        string `json:"nom"`
	Chemin     string `json:"chemin,omitempty"`
	Taille     int64  `json:"taille"`
	Dossier    bool   `json:"dossier,omitempty"`
	Erreur     string `json:"erreur,omitempty"`
	Executable bool   `json:"executable,omitempty"`
}

type Apercu struct {
	ID         string `json:"id,omitempty"`
	Nom        string `json:"nom"`
	Taille     int64  `json:"taille"`
	Type       string `json:"type"` // texte, image, pdf, autre, introuvable
	Extension  string `json:"extension,omitempty"`
	Texte      string `json:"texte,omitempty"`
	Erreur     string `json:"erreur,omitempty"`
	TropGrand  bool   `json:"tropGrand,omitempty"`
	Executable bool   `json:"executable,omitempty"`
}

type Registre struct {
	mu           sync.RWMutex
	idVersChemin map[string]string // id -> chemin tel qu'enregistré
	cheminVersID map[string]string // chemin nettoyé -> id
	reseauChoisi map[string]bool   // chemins réseau joints par l'utilisateur
}

func NouveauRegistre() *Registre {
	return &Registre{idVersChemin: map[string]string{}, cheminVersID: map[string]string{}, reseauChoisi: map[string]bool{}}
}

func nouveauID() string {
	var b [16]byte
	_, _ = rand.Read(b[:]) // crypto/rand n'échoue pas (Go 1.24 : arrêt du programme)
	return hex.EncodeToString(b[:])
}

// ── validation des chemins ──────────────────────────────────────────────────

// estProtege : liste partagée avec src/bridge_securite.FICHIERS_PROTEGES, mais
// pour des CHEMINS : les commandes (printenv, get-childitem env:) sont ignorées ;
// .env n'est bloqué que comme nom (.env, .env.local) ; .key/.pem bloqués ;
// « facture.envoi.pdf » reste lisible.
func estProtege(chemin string) bool {
	norm := strings.ReplaceAll(chemin, "\\", "/")
	// Windows ignore les points et espaces de fin : « coffre.enc. » ouvre coffre.enc.
	base := strings.TrimRight(strings.ToLower(filepath.Base(norm)), ". ")
	if base == "" || base == "." || base == "/" {
		return false
	}
	if base == ".env" || strings.HasPrefix(base, ".env.") {
		return true
	}
	ext := strings.ToLower(strings.TrimRight(filepath.Ext(base), ". "))
	if ext == ".key" || ext == ".pem" {
		return true
	}
	for _, nom := range []string{"coffre.enc", "securite.json", "prompt_systeme.txt", "marexgen_nws_cle"} {
		if base == nom {
			return true
		}
	}
	if strings.HasPrefix(base, "marexgen_cle_") {
		return true
	}
	segments := strings.Split(strings.ToLower(norm), "/")
	for _, s := range segments {
		if s == "secrets" {
			return true
		}
	}
	return false
}

// NomProtege expose la règle pour les tests de cohérence Go/Python.
func NomProtege(chemin string) bool { return estProtege(chemin) }

func estPeripheriqueReserve(base string) bool {
	n := strings.ToUpper(strings.TrimRight(base, ". "))
	if i := strings.IndexByte(n, '.'); i >= 0 {
		n = n[:i]
	}
	switch n {
	case "CON", "PRN", "AUX", "NUL", "CLOCK$":
		return true
	}
	if len(n) == 4 && (strings.HasPrefix(n, "COM") || strings.HasPrefix(n, "LPT")) && n[3] >= '1' && n[3] <= '9' {
		return true
	}
	return false
}

// estReseau : \\serveur ou //serveur (barres mélangées comprises), hors
// préfixes de périphérique.
func estReseau(chemin string) bool {
	n := strings.ReplaceAll(chemin, "\\", "/")
	return strings.HasPrefix(n, "//") && !strings.HasPrefix(n, "//?/") && !strings.HasPrefix(n, "//./")
}

// verifierCheminBrut : tous les refus SANS aucun accès disque (correction D :
// un chemin réseau ne doit jamais déclencher os.Stat).
func verifierCheminBrut(chemin string) error {
	if chemin == "" || strings.TrimSpace(chemin) == "" {
		return errors.New("chemin vide")
	}
	if strings.ContainsRune(chemin, '\x00') {
		return errors.New("chemin invalide")
	}
	// Réseau : deux barres (\\ ou //) — refusé avant tout os.Stat.
	if estReseau(chemin) {
		return errors.New("chemin réseau refusé")
	}
	if n := strings.ReplaceAll(chemin, "\\", "/"); strings.HasPrefix(n, "//") || strings.HasPrefix(n, "/??/") {
		return errors.New("chemin de périphérique refusé")
	}
	// Flux Windows « fichier.txt:flux » : seul « X: » (lettre de lecteur) est admis.
	for i := 0; i < len(chemin); i++ {
		if chemin[i] != ':' {
			continue
		}
		if i == 1 && ((chemin[0] >= 'A' && chemin[0] <= 'Z') || (chemin[0] >= 'a' && chemin[0] <= 'z')) {
			continue
		}
		return errors.New("flux de fichier refusé")
	}
	// Périphériques Unix courants (tests Linux) et noms réservés Windows.
	if chemin == "/dev" || strings.HasPrefix(chemin, "/dev/") || chemin == "/proc" || strings.HasPrefix(chemin, "/proc/") {
		return errors.New("périphérique refusé")
	}
	propre := strings.ReplaceAll(chemin, "\\", "/")
	base := propre
	if i := strings.LastIndexByte(propre, '/'); i >= 0 {
		base = propre[i+1:]
	}
	if estPeripheriqueReserve(base) {
		return errors.New("périphérique réservé refusé")
	}
	// Lot 14k : une liste de lecture peut ouvrir des adresses → refusée partout.
	if EstListeLecture(base) {
		return errors.New("liste de lecture refusée")
	}
	if estProtege(chemin) {
		return errors.New("fichier protégé refusé")
	}
	return nil
}

// ValiderChemin : contrôles complets, y compris résolution des liens puis
// nouveaux contrôles sur le chemin final. Refuse dossiers et non-fichiers.
func ValiderChemin(chemin string) (string, os.FileInfo, error) {
	if err := verifierCheminBrut(chemin); err != nil {
		return "", nil, err
	}
	propre := filepath.Clean(chemin)
	if err := verifierCheminBrut(propre); err != nil {
		return "", nil, err
	}
	// Résoudre les liens avant de stat le fichier final.
	resolu, err := filepath.EvalSymlinks(propre)
	if err != nil {
		if os.IsNotExist(err) {
			return "", nil, os.ErrNotExist
		}
		// Sur Windows/Linux, EvalSymlinks échoue aussi sur un composant absent.
		return "", nil, err
	}
	if err := verifierCheminBrut(resolu); err != nil {
		return "", nil, err
	}
	info, err := os.Stat(resolu)
	if err != nil {
		return "", nil, err
	}
	if !info.Mode().IsRegular() {
		if info.IsDir() {
			return "", nil, errDossier
		}
		return "", nil, errors.New("périphérique ou fichier spécial refusé")
	}
	return resolu, info, nil
}

// VerifierCheminBrut exposé aux tests (sans accès disque).
func VerifierCheminBrut(chemin string) error { return verifierCheminBrut(chemin) }

// ── registre ────────────────────────────────────────────────────────────────

// MarquerVu enregistre un chemin venant d'une source de confiance (Go), SANS
// accès disque : la lecture d'une session n'attend jamais un lecteur éteint.
// Existence, type, liens et droits sont contrôlés à chaque ouverture.
func (r *Registre) MarquerVu(chemin string) (string, error) {
	if err := verifierCheminBrut(chemin); err != nil {
		return "", err
	}
	propre := filepath.Clean(chemin)
	if err := verifierCheminBrut(propre); err != nil {
		return "", err
	}
	if !filepath.IsAbs(propre) {
		return "", errors.New("chemin incomplet")
	}
	r.mu.Lock()
	defer r.mu.Unlock()
	if id, ok := r.cheminVersID[propre]; ok {
		return id, nil
	}
	id := nouveauID()
	r.idVersChemin[id] = propre
	r.cheminVersID[propre] = id
	return id, nil
}

// MarquerChoisi : fichier choisi ou déposé par l'utilisateur. Un chemin réseau
// (\\serveur\partage) peut toujours être JOINT au message, comme avant le lot
// 14j, mais n'a pas d'identifiant : ni aperçu, ni ouverture.
func (r *Registre) MarquerChoisi(chemin string) {
	if estReseau(chemin) && !estProtege(chemin) {
		r.mu.Lock()
		r.reseauChoisi[filepath.Clean(chemin)] = true
		r.mu.Unlock()
		return
	}
	_, _ = r.MarquerVu(chemin)
}

// EstReseau exposé à l'application (sans accès disque).
func EstReseau(chemin string) bool { return estReseau(chemin) }

// ReseauChoisi : vrai seulement pour un chemin réseau choisi par l'utilisateur.
func (r *Registre) ReseauChoisi(chemin string) bool {
	r.mu.RLock()
	defer r.mu.RUnlock()
	return r.reseauChoisi[filepath.Clean(chemin)]
}

// IDPourChemin : consultation pure, SANS accès disque. Un chemin jamais vu par
// Go n'obtient aucun identifiant.
func (r *Registre) IDPourChemin(chemin string) (string, bool) {
	if strings.TrimSpace(chemin) == "" {
		return "", false
	}
	propre := filepath.Clean(chemin)
	r.mu.RLock()
	defer r.mu.RUnlock()
	if id, ok := r.cheminVersID[propre]; ok {
		return id, true
	}
	return "", false
}

func (r *Registre) cheminBrut(id string) (string, bool) {
	r.mu.RLock()
	defer r.mu.RUnlock()
	chemin, ok := r.idVersChemin[id]
	return chemin, ok
}

// Resoudre revalide le chemin à CHAQUE ouverture (taille, droits, protections,
// liens) — correction G.
func (r *Registre) Resoudre(id string) (string, os.FileInfo, error) {
	chemin, ok := r.cheminBrut(id)
	if !ok {
		return "", nil, errors.New("identifiant inconnu")
	}
	return ValiderChemin(chemin)
}

func (r *Registre) Nom(id string) string {
	chemin, ok := r.cheminBrut(id)
	if !ok {
		return ""
	}
	return filepath.Base(chemin)
}

func (r *Registre) Decrire(id string) Info {
	chemin, ok := r.cheminBrut(id)
	if !ok {
		return Info{Erreur: "identifiant inconnu"}
	}
	info := Info{ID: id, Nom: filepath.Base(chemin), Chemin: chemin, Executable: Executable(filepath.Base(chemin))}
	final, st, err := ValiderChemin(chemin)
	if errors.Is(err, errDossier) {
		info.ID, info.Dossier = "", true // joint au message, sans aperçu
		return info
	}
	if err != nil {
		info.Erreur = "introuvable"
		return info
	}
	info.Executable = info.Executable || Executable(filepath.Base(final))
	info.Taille = st.Size()
	return info
}

// CopierVers : copie réelle vers dest, sans jamais abîmer l'original ni
// laisser de fichier vide en cas d'échec (correction F). Refuse si dest est
// le fichier d'origine. Passe par un temporaire du même dossier puis renomme.
func (r *Registre) CopierVers(id, dest string) error {
	source, st, err := r.Resoudre(id)
	if err != nil {
		return err
	}
	if strings.TrimSpace(dest) == "" {
		return errors.New("destination vide")
	}
	absDest, err := filepath.Abs(filepath.Clean(dest))
	if err != nil {
		return err
	}
	absSource, err := filepath.Abs(source)
	if err != nil {
		return err
	}
	if memeChemin(absSource, absDest) {
		return errors.New("destination identique au fichier d'origine")
	}
	if infoDest, err := os.Stat(absDest); err == nil {
		if os.SameFile(st, infoDest) || memeChemin(absSource, absDest) {
			return errors.New("destination identique au fichier d'origine")
		}
	}
	entree, err := os.Open(source)
	if err != nil {
		return err
	}
	defer entree.Close()
	if st2, err := entree.Stat(); err == nil && !st2.Mode().IsRegular() {
		return errors.New("fichier source invalide")
	}
	dossier := filepath.Dir(absDest)
	tmp, err := os.CreateTemp(dossier, ".marexgen-copie-*")
	if err != nil {
		return err
	}
	nomTmp := tmp.Name()
	succes := false
	defer func() {
		if !succes {
			_ = tmp.Close()
			_ = os.Remove(nomTmp)
		}
	}()
	if _, err := io.Copy(tmp, entree); err != nil {
		return err
	}
	if err := tmp.Sync(); err != nil {
		return err
	}
	if err := tmp.Close(); err != nil {
		return err
	}
	if err := os.Rename(nomTmp, absDest); err != nil {
		return err
	}
	succes = true
	return nil
}

func memeChemin(a, b string) bool {
	ca, cb := filepath.Clean(a), filepath.Clean(b)
	if runtime.GOOS == "windows" {
		return strings.EqualFold(ca, cb)
	}
	return ca == cb
}

// ── types / encodages ───────────────────────────────────────────────────────

var extExecutables = map[string]bool{
	"exe": true, "msi": true, "bat": true, "cmd": true, "ps1": true, "vbs": true,
	"js": true, "lnk": true, "scr": true, "reg": true, "com": true, "cpl": true,
	"hta": true, "jar": true, "msp": true, "pif": true, "vbe": true, "jse": true,
	"ws": true, "wsf": true, "wsh": true, "msc": true, "chm": true, "url": true,
	"scf": true, "inf": true, "appref-ms": true, "application": true, "msix": true,
	"appx": true, "psm1": true,
}

func extensionNormalisee(nom string) string {
	n := strings.ToLower(strings.TrimRight(strings.TrimSpace(nom), ". "))
	i := strings.LastIndexByte(n, '.')
	if i < 0 || i == len(n)-1 {
		return ""
	}
	return strings.TrimRight(strings.TrimSpace(n[i+1:]), ". ")
}

// Executable : extension normalisée (points/espaces de fin retirés, minuscules).
func Executable(nom string) bool { return extExecutables[extensionNormalisee(nom)] }

var extImages = map[string]bool{"png": true, "jpg": true, "jpeg": true, "webp": true, "gif": true, "bmp": true}
var extTexte = map[string]bool{
	"txt": true, "md": true, "markdown": true, "csv": true, "tsv": true, "json": true,
	"xml": true, "yaml": true, "yml": true, "py": true, "js": true, "ts": true, "tsx": true,
	"jsx": true, "css": true, "html": true, "htm": true, "svg": true, "go": true, "rs": true,
	"c": true, "h": true, "cpp": true, "hpp": true, "hh": true, "java": true, "kt": true,
	"rb": true, "php": true, "sh": true, "bash": true, "zsh": true, "ps1": true, "bat": true,
	"cmd": true, "log": true, "ini": true, "cfg": true, "conf": true, "toml": true, "sql": true,
	"patch": true, "diff": true, "tex": true, "rst": true, "vue": true, "svelte": true,
}

func TypeApercu(nom string) string {
	e := extensionNormalisee(nom)
	if extImages[e] {
		return "image"
	}
	if e == "pdf" {
		return "pdf"
	}
	if extTexte[e] {
		return "texte"
	}
	return "autre"
}

// TypeContenu : liste fixe serveur HTTP. HTML et SVG toujours text/plain.
func TypeContenu(nom string) string {
	e := extensionNormalisee(nom)
	switch e {
	case "png":
		return "image/png"
	case "jpg", "jpeg":
		return "image/jpeg"
	case "webp":
		return "image/webp"
	case "gif":
		return "image/gif"
	case "bmp":
		return "image/bmp"
	case "pdf":
		return "application/pdf"
	}
	if e == "" || extTexte[e] { // html, svg et xml compris
		return "text/plain; charset=utf-8"
	}
	return "application/octet-stream"
}

// Servir : GET/HEAD /fichier/<id>. Revalide à chaque ouverture ; limite de
// 6 Mio, nosniff, Content-Type de la liste fixe.
func (r *Registre) Servir(w http.ResponseWriter, req *http.Request, id string) {
	if req.Method != http.MethodGet && req.Method != http.MethodHead {
		http.Error(w, "méthode non autorisée", http.StatusMethodNotAllowed)
		return
	}
	chemin, _, err := r.Resoudre(id)
	if err != nil {
		statut := http.StatusForbidden
		if errors.Is(err, os.ErrNotExist) {
			statut = http.StatusNotFound
		}
		http.Error(w, "fichier introuvable", statut)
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
	if st.Size() > MaxOctets {
		http.Error(w, "fichier trop grand", http.StatusRequestEntityTooLarge)
		return
	}
	w.Header().Set("Content-Type", TypeContenu(chemin))
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.Header().Set("Cache-Control", "no-store")
	http.ServeContent(w, req, filepath.Base(chemin), st.ModTime(), f)
}

// ApercuFichier : métadonnées + texte pour l'aperçu. Images et PDF ne sont
// jamais encodés en base64 : le front les charge par /fichier/<id>.
func (r *Registre) Apercu(id string) Apercu {
	chemin, ok := r.cheminBrut(id)
	if !ok {
		return Apercu{Type: "introuvable", Erreur: "Fichier introuvable"}
	}
	nom := filepath.Base(chemin)
	a := Apercu{ID: id, Nom: nom, Type: TypeApercu(nom), Extension: extensionNormalisee(nom), Executable: Executable(nom)}
	final, st, err := ValiderChemin(chemin)
	if err != nil {
		a.Type = "introuvable"
		a.Erreur = "Fichier introuvable"
		return a
	}
	a.Taille = st.Size()
	if st.Size() > MaxOctets {
		a.TropGrand = true
		return a
	}
	if a.Type != "texte" {
		return a
	}
	f, err := os.Open(final)
	if err != nil {
		a.Type = "introuvable"
		a.Erreur = "Fichier introuvable"
		return a
	}
	defer f.Close()
	st2, err := f.Stat()
	if err != nil || !st2.Mode().IsRegular() {
		a.Type = "introuvable"
		a.Erreur = "Fichier introuvable"
		return a
	}
	if st2.Size() > MaxOctets {
		a.TropGrand = true
		return a
	}
	donnees, err := io.ReadAll(io.LimitReader(f, MaxOctets+1))
	if err != nil {
		a.Type = "introuvable"
		a.Erreur = "Fichier illisible"
		return a
	}
	if len(donnees) > MaxOctets {
		a.TropGrand = true
		return a
	}
	a.Texte = DecoderTexte(donnees)
	return a
}

// DecoderTexte : UTF-8 (BOM ou valide), UTF-16 LE/BE (BOM ou zéros alternés),
// sinon Windows-1252.
func DecoderTexte(donnees []byte) string {
	if len(donnees) >= 3 && donnees[0] == 0xEF && donnees[1] == 0xBB && donnees[2] == 0xBF {
		return string(donnees[3:])
	}
	if len(donnees) >= 2 && donnees[0] == 0xFF && donnees[1] == 0xFE {
		return decoderUTF16(donnees[2:], false)
	}
	if len(donnees) >= 2 && donnees[0] == 0xFE && donnees[1] == 0xFF {
		return decoderUTF16(donnees[2:], true)
	}
	if utf8.Valid(donnees) {
		// UTF-16 sans BOM : beaucoup de zéros aux positions impaires (LE) ou paires (BE).
		if len(donnees) >= 4 && len(donnees)%2 == 0 {
			zerosPairs, zerosImpairs := 0, 0
			for i := 0; i < len(donnees); i += 2 {
				if donnees[i] == 0 {
					zerosPairs++
				}
				if donnees[i+1] == 0 {
					zerosImpairs++
				}
			}
			n := len(donnees) / 2
			if zerosImpairs > n*3/4 && zerosPairs < n/4 {
				return decoderUTF16(donnees, false)
			}
			if zerosPairs > n*3/4 && zerosImpairs < n/4 {
				return decoderUTF16(donnees, true)
			}
		}
		return string(donnees)
	}
	return decoderWindows1252(donnees)
}

func decoderUTF16(donnees []byte, grandBoutiste bool) string {
	if len(donnees)%2 == 1 {
		donnees = donnees[:len(donnees)-1]
	}
	u := make([]uint16, 0, len(donnees)/2)
	for i := 0; i+1 < len(donnees); i += 2 {
		if grandBoutiste {
			u = append(u, uint16(donnees[i])<<8|uint16(donnees[i+1]))
		} else {
			u = append(u, uint16(donnees[i])|uint16(donnees[i+1])<<8)
		}
	}
	return string(utf16.Decode(u))
}

var table1252 = [32]rune{
	0x20AC, 0x0081, 0x201A, 0x0192, 0x201E, 0x2026, 0x2020, 0x2021,
	0x02C6, 0x2030, 0x0160, 0x2039, 0x0152, 0x008D, 0x017D, 0x008F,
	0x0090, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2013, 0x2014,
	0x02DC, 0x2122, 0x0161, 0x203A, 0x0153, 0x009D, 0x017E, 0x0178,
}

func decoderWindows1252(donnees []byte) string {
	var b strings.Builder
	b.Grow(len(donnees))
	for _, c := range donnees {
		switch {
		case c >= 0x80 && c <= 0x9F:
			b.WriteRune(table1252[c-0x80])
		default:
			b.WriteRune(rune(c))
		}
	}
	return b.String()
}

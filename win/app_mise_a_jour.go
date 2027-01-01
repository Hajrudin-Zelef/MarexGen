package main

// Lot 19-4 : bouton « Mettre à jour » (sections 3-4 et 7 côté Go).
//
// Les mises à jour vivent dans les Releases publiques du dépôt
// MarexGen-Installations : seulement des fichiers de
// releases/latest/download/, aucun jeton, aucune API, HTTPS seulement,
// tailles bornées. Ordre obligatoire : signature Ed25519 du JSON
// (même clé publique que les licences, message préfixé
// « MarexGen-MAJ-v1\0 » pour qu'une licence ne serve jamais de
// signature, et inversement), puis version (jamais ≤ l'actuelle,
// comparaison par nombres), puis taille + SHA-256 du fichier
// téléchargé, puis lancement. Une vérification ratée : le fichier est
// effacé, rien n'est lancé, message simple.
//
// Rien ne se télécharge ni ne s'installe sans clic. L'application est
// faite par une copie provisoire de l'ancien exe (option interne
// --appliquer-maj) : attente de fermeture sans tuer un autre
// programme, sauvegarde dans version-precedente, installateur
// silencieux Inno, relance, santé (fenêtre affichée ET agent Python
// qui répond, fichier maj-saine.json) sous 3 minutes, sinon retour
// à l'ancienne version et version écartée. Les données
// (%APPDATA%\MarexGen, licence, profil du navigateur) ne sont jamais
// déplacées, copiées ni effacées : la sauvegarde ne touche que le
// dossier programme, hors data/ et coffre.enc.
//
// SAM n'a aucun moyen de publier, signer, lancer ou fabriquer une
// mise à jour depuis Go : aucun binding d'action ne lui est exposé,
// aucune commande pont n'est ajoutée. La lecture (version, prête)
// passe par le fichier d'état, côté Python.

import (
	"context"
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"log"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"sync/atomic"
	"time"

	"marexgen/win/chemins"
	"marexgen/win/socle"
)

// versionApp : posée à la construction par
// -ldflags "-X main.versionApp=1.1.0". Un fichier VERSION à côté de
// l'exe prime (posé par l'assembleur / l'installateur).
var versionApp = "1.0.0"

const (
	urlBaseMAJ          = "https://github.com/Hajrudin-Zelef/MarexGen-Installations/releases/latest/download/"
	nomManifesteMAJ     = "mise-a-jour.json"
	nomSignatureMAJ     = "mise-a-jour.sig"
	nomInstallateurLeg  = "MarexGen-Mise-a-jour.exe"
	nomInstallateurComp = "MarexGen-Installation.exe"
	prefixeSignatureMAJ = "MarexGen-MAJ-v1\x00"

	tailleMaxManifeste = 256 << 10 // 256 Ko
	tailleMaxSignature = 4 << 10   // 4 Ko
	tailleMaxExe       = 2 << 30   // 2 Go

	messageRetourMAJ  = "La mise à jour n'a pas marché. J'ai remis la version d'avant, rien n'est perdu."
	messageDevMAJ     = "MarexGen tourne depuis un dossier de développement : les mises à jour ne sont pas proposées ici."
	messageLicenceMAJ = "Il te faut une licence (valable ou finie) pour mettre à jour."
	messageReseauMAJ  = "Je n'arrive pas à joindre le serveur de mise à jour. Vérifie internet, puis réessaie."
	messageVerifMAJ   = "La mise à jour reçue n'est pas valable : je l'ai effacée, rien n'a été lancé."
)

// ── manifeste signé ──────────────────────────────────────────────────────────

type fichierMAJ struct {
	Nom    string `json:"nom"`
	Taille int64  `json:"taille"`
	SHA256 string `json:"sha256"`
}

type outilMAJ struct {
	ID      string `json:"id"`
	Version string `json:"version"`
	Fichier string `json:"fichier"`
}

type manifesteMAJ struct {
	Version          string       `json:"version"`
	Date             string       `json:"date"`
	Nouveautes       []string     `json:"nouveautes"`
	ComposantsLourds string       `json:"composants_lourds"`
	Fichiers         []fichierMAJ `json:"fichiers"`
	Outils           []outilMAJ   `json:"outils"`
}

func (m *manifesteMAJ) fichier(nom string) (fichierMAJ, bool) {
	for _, f := range m.Fichiers {
		if f.Nom == nom {
			return f, true
		}
	}
	return fichierMAJ{}, false
}

// comparerVersions : par nombres, pas par texte (1.10.0 > 1.9.0).
// Rend -1, 0 ou 1 ; erreur si un numéro n'est pas « n[.n[.n[.n]]] ».
func comparerVersions(a, b string) (int, error) {
	pa, err := analyserVersion(a)
	if err != nil {
		return 0, err
	}
	pb, err := analyserVersion(b)
	if err != nil {
		return 0, err
	}
	for i := 0; i < len(pa) || i < len(pb); i++ {
		var va, vb int
		if i < len(pa) {
			va = pa[i]
		}
		if i < len(pb) {
			vb = pb[i]
		}
		if va != vb {
			if va < vb {
				return -1, nil
			}
			return 1, nil
		}
	}
	return 0, nil
}

func analyserVersion(v string) ([]int, error) {
	v = strings.TrimSpace(v)
	if v == "" {
		return nil, errors.New("version vide")
	}
	morceaux := strings.Split(v, ".")
	if len(morceaux) > 4 {
		return nil, fmt.Errorf("version illisible : %q", v)
	}
	nombres := make([]int, len(morceaux))
	for i, m := range morceaux {
		if m == "" || len(m) > 6 {
			return nil, fmt.Errorf("version illisible : %q", v)
		}
		for _, c := range m {
			if c < '0' || c > '9' {
				return nil, fmt.Errorf("version illisible : %q", v)
			}
		}
		n, err := strconv.Atoi(m)
		if err != nil {
			return nil, err
		}
		nombres[i] = n
	}
	return nombres, nil
}

func nomFichierSur(nom string) bool {
	return nom != "" && nom == filepath.Base(nom) &&
		!strings.ContainsAny(nom, `/\`) && nom != "." && nom != ".."
}

func validerManifeste(m *manifesteMAJ) error {
	if _, err := analyserVersion(m.Version); err != nil {
		return err
	}
	if m.Date != "" {
		if _, err := time.Parse("2006-01-02", m.Date); err != nil {
			return fmt.Errorf("date illisible : %q", m.Date)
		}
	}
	if len(m.Nouveautes) > 5 {
		return errors.New("plus de 5 nouveautés")
	}
	for _, n := range m.Nouveautes {
		if len([]rune(n)) > 300 {
			return errors.New("nouveauté trop longue")
		}
	}
	if len(m.Fichiers) == 0 || len(m.Fichiers) > 64 {
		return errors.New("liste de fichiers illisible")
	}
	vus := map[string]bool{}
	for _, f := range m.Fichiers {
		if !nomFichierSur(f.Nom) || vus[f.Nom] {
			return fmt.Errorf("nom de fichier refusé : %q", f.Nom)
		}
		vus[f.Nom] = true
		if f.Taille <= 0 || f.Taille > tailleMaxExe {
			return fmt.Errorf("taille refusée pour %s", f.Nom)
		}
		brut, err := hex.DecodeString(f.SHA256)
		if err != nil || len(brut) != sha256.Size {
			return fmt.Errorf("SHA-256 illisible pour %s", f.Nom)
		}
	}
	for _, o := range m.Outils {
		if o.ID == "" || !nomFichierSur(o.Fichier) {
			return errors.New("outil illisible")
		}
		if _, ok := m.fichier(o.Fichier); !ok {
			return fmt.Errorf("paquet d'outil absent des fichiers : %s", o.Fichier)
		}
	}
	return nil
}

// verifierSignatureMAJ : la signature base64 doit porter sur
// « MarexGen-MAJ-v1\0 » + les octets exacts du JSON. Une licence
// (autre message) ne peut donc jamais servir ici.
func verifierSignatureMAJ(jsonBrut, signatureBrute, clePublique []byte) bool {
	if len(clePublique) != ed25519.PublicKeySize || len(signatureBrute) > tailleMaxSignature {
		return false
	}
	signature, err := base64.StdEncoding.DecodeString(
		strings.TrimSpace(string(signatureBrute)))
	if err != nil || len(signature) != ed25519.SignatureSize {
		return false
	}
	message := append([]byte(prefixeSignatureMAJ), jsonBrut...)
	return ed25519.Verify(ed25519.PublicKey(clePublique), message, signature)
}

// choixInstallateur : même empreinte de composants lourds que sur le
// PC = léger, sinon complet. Empreinte locale absente (vide) =
// complet, le choix sûr.
func choixInstallateur(empreinteLocale, empreinteManifeste string) (nom string, complet bool) {
	if empreinteLocale != "" && empreinteLocale == empreinteManifeste {
		return nomInstallateurLeg, false
	}
	return nomInstallateurComp, true
}

// ── état persistant (%LOCALAPPDATA%\MarexGen\mise-a-jour.json) ───────────────

type majEnCours struct {
	Version      string `json:"version"`
	Etape        string `json:"etape"`
	Installateur string `json:"installateur"`
}

type nouveautesAMontrer struct {
	Version    string   `json:"version"`
	Nouveautes []string `json:"nouveautes,omitempty"`
	Message    string   `json:"message,omitempty"`
}

type etatMAJFichier struct {
	DerniereVerification string              `json:"derniere_verification,omitempty"`
	PlusTardJusqua       string              `json:"plus_tard_jusqua,omitempty"`
	VersionEcartee       string              `json:"version_ecartee,omitempty"`
	Prevenir             *bool               `json:"prevenir,omitempty"`
	MajEnCours           *majEnCours         `json:"maj_en_cours,omitempty"`
	NouveautesAMontrer   *nouveautesAMontrer `json:"nouveautes_a_montrer,omitempty"`
}

func (e *etatMAJFichier) prevenir() bool {
	return e.Prevenir == nil || *e.Prevenir // défaut : vrai
}

func lireEtatMAJFichier(chemin string) etatMAJFichier {
	var etat etatMAJFichier
	if brut, err := os.ReadFile(chemin); err == nil {
		_ = json.Unmarshal(brut, &etat) // illisible = repartir propre
	}
	return etat
}

func ecrireEtatMAJFichier(chemin string, etat etatMAJFichier) error {
	brut, err := json.Marshal(etat)
	if err != nil {
		return err
	}
	return ecrireAtomiqueLicence(chemin, brut)
}

// ── état rendu à l'écran ─────────────────────────────────────────────────────

type EtatMiseAJour struct {
	VersionActuelle    string   `json:"version_actuelle"`
	Installee          bool     `json:"installee"`
	LicenceOK          bool     `json:"licence_ok"`
	Prevenir           bool     `json:"prevenir"`
	Disponible         bool     `json:"disponible"`
	VersionDisponible  string   `json:"version_disponible"`
	Date               string   `json:"date"`
	Nouveautes         []string `json:"nouveautes"`
	Taille             int64    `json:"taille"`
	Complet            bool     `json:"complet"`
	Prete              bool     `json:"prete"` // téléchargée et vérifiée
	Telechargement     bool     `json:"telechargement"`
	Recu               int64    `json:"recu"`
	SamEnCours         bool     `json:"sam_en_cours"`
	AttenteSAM         bool     `json:"attente_sam"`
	Bandeau            bool     `json:"bandeau"`
	Pastille           bool     `json:"pastille"`
	Ecartee            bool     `json:"ecartee"`
	Message            string   `json:"message"`
	Erreur             string   `json:"erreur"`
	MessageAJour       string   `json:"message_a_jour"`
	NouveautesMontrees []string `json:"nouveautes_montrees"`
}

// ── chemins et réglages injectables (tests) ──────────────────────────────────

func (a *App) majDossierLocal() string {
	if a.majDossierLocalForce != "" {
		return a.majDossierLocalForce
	}
	return dossierLicence() // %LOCALAPPDATA%\MarexGen
}

func (a *App) majDossierExe() string {
	if a.majDossierExeForce != "" {
		return a.majDossierExeForce
	}
	return chemins.DossierExe()
}

func (a *App) majCheminEtat() string {
	return filepath.Join(a.majDossierLocal(), "mise-a-jour.json")
}

func (a *App) majDossierTelechargements() string {
	return filepath.Join(a.majDossierLocal(), "maj")
}

func (a *App) majMaintenant() time.Time {
	if a.majMaintenantFn != nil {
		return a.majMaintenantFn()
	}
	return time.Now()
}

func (a *App) majClePublique() []byte {
	if a.majClePubliqueForce != nil {
		return a.majClePubliqueForce
	}
	return a.licencePublique()
}

// majURLBase : constante HTTPS en production ; le champ injecté ne
// sert qu'aux tests (serveur local), jamais posé par main.
func (a *App) majURLBase() string {
	if a.majURLBaseForce != "" {
		return a.majURLBaseForce
	}
	return urlBaseMAJ
}

func (a *App) majClient() *http.Client {
	if a.majClientForce != nil {
		return a.majClientForce
	}
	base := a.majURLBase()
	return &http.Client{
		CheckRedirect: func(req *http.Request, via []*http.Request) error {
			// HTTPS seulement, redirections comprises (GitHub renvoie
			// vers son CDN, toujours en HTTPS).
			if strings.HasPrefix(base, "https://") && req.URL.Scheme != "https" {
				return errors.New("redirection hors HTTPS refusée")
			}
			if len(via) >= 10 {
				return errors.New("trop de redirections")
			}
			return nil
		},
	}
}

// versionActuelleMAJ : fichier VERSION à côté de l'exe s'il existe et
// se lit, sinon la version posée à la construction.
func versionActuelleMAJ(dossierExe string) string {
	if brut, err := os.ReadFile(filepath.Join(dossierExe, "VERSION")); err == nil {
		if v := strings.TrimSpace(string(brut)); v != "" {
			if _, err := analyserVersion(v); err == nil {
				return v
			}
		}
	}
	return versionApp
}

func (a *App) majVersionActuelle() string {
	if a.majVersionForce != "" {
		return a.majVersionForce
	}
	return versionActuelleMAJ(a.majDossierExe())
}

// empreinteLourdsLocale : composants-lourds.txt à côté de l'exe
// (écrit par l'assembleur) ; absent = vide = installateur complet.
func empreinteLourdsLocale(dossierExe string) string {
	brut, err := os.ReadFile(filepath.Join(dossierExe, "composants-lourds.txt"))
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(brut))
}

// installeeMAJ : dossier programme reconnu comme aujourd'hui (bundle :
// src/bridge.py à côté de l'exe) et aucun .git à côté ni dans les
// parents proches — un dossier de développement ne propose rien et
// n'est jamais touché.
func installeeMAJ(dossierExe string) bool {
	if !chemins.EstBundle(dossierExe) {
		return false
	}
	for dossier, n := dossierExe, 0; n < 5; n++ {
		if _, err := os.Stat(filepath.Join(dossier, ".git")); err == nil {
			return false
		}
		parent := filepath.Dir(dossier)
		if parent == dossier {
			break
		}
		dossier = parent
	}
	return true
}

func (a *App) majLicenceOK() bool {
	etat := a.verdictLicenceActuel().Etat
	return etat == "valable" || etat == "finie"
}

func (a *App) majSamTravaille() bool {
	if a.majSamEnCoursFn != nil {
		return a.majSamEnCoursFn()
	}
	return a.majTourEnCours.Load()
}

// ── lecture réseau bornée ────────────────────────────────────────────────────

func telechargerBorne(ctx context.Context, client *http.Client, url string, max int64) ([]byte, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("User-Agent", "MarexGen/"+versionApp)
	rep, err := client.Do(req)
	if err != nil {
		return nil, err
	}
	defer rep.Body.Close()
	if rep.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("réponse %d", rep.StatusCode)
	}
	brut, err := io.ReadAll(io.LimitReader(rep.Body, max+1))
	if err != nil {
		return nil, err
	}
	if int64(len(brut)) > max {
		return nil, errors.New("fichier trop gros")
	}
	return brut, nil
}

var errAnnuleMAJ = errors.New("téléchargement annulé")

// telechargerFichierMAJ : reprise par .part (Range si le serveur
// l'accepte, sinon recommence), borne de taille stricte, SHA-256
// vérifiée avant le renommage final. Annulation ou coupure : le
// .part reste pour reprendre. Taille dépassée ou SHA fausse : tout
// est effacé.
func telechargerFichierMAJ(ctx context.Context, client *http.Client, url, destination string,
	taille int64, shaAttendu string, surProgres func(recu int64)) error {
	if taille <= 0 || taille > tailleMaxExe {
		return errors.New("taille refusée")
	}
	if err := os.MkdirAll(filepath.Dir(destination), 0o755); err != nil {
		return err
	}
	partiel := partielMAJ(destination, shaAttendu)
	effacerAutresPartielsMAJ(destination, partiel)
	var deja int64
	if info, err := os.Stat(partiel); err == nil {
		deja = info.Size()
	}
	if deja > taille {
		_ = os.Remove(partiel)
		deja = 0
	}
	if deja == taille && taille > 0 {
		if shaFichierMAJ(partiel) == strings.ToLower(shaAttendu) {
			if surProgres != nil {
				surProgres(taille)
			}
			return os.Rename(partiel, destination)
		}
		_ = os.Remove(partiel)
		deja = 0
	}
	for essai := 0; essai < 2; essai++ {
		err := telechargerMorceauMAJ(ctx, client, url, partiel, deja, taille, surProgres)
		if errors.Is(err, errRecommencerMAJ) {
			_ = os.Remove(partiel)
			deja = 0
			continue
		}
		if err != nil {
			return err // .part gardé : reprise possible
		}
		break
	}
	if shaFichierMAJ(partiel) != strings.ToLower(shaAttendu) {
		_ = os.Remove(partiel)
		_ = os.Remove(destination)
		return errors.New("SHA-256 fausse")
	}
	return os.Rename(partiel, destination)
}

// partielMAJ : le morceau porte le début de l'empreinte attendue. Le nom de
// l'installateur ne change jamais : sans cela, le morceau d'une version
// serait complété avec les octets de la suivante.
func partielMAJ(destination, sha string) string {
	return destination + "." + strings.ToLower(sha[:min(8, len(sha))]) + ".part"
}

func effacerAutresPartielsMAJ(destination, garder string) {
	restes, _ := filepath.Glob(destination + ".*part")
	for _, reste := range restes {
		if reste != garder {
			_ = os.Remove(reste)
		}
	}
}

var errRecommencerMAJ = errors.New("recommencer le téléchargement")

func telechargerMorceauMAJ(ctx context.Context, client *http.Client, url, partiel string,
	deja, taille int64, surProgres func(recu int64)) error {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return err
	}
	req.Header.Set("User-Agent", "MarexGen/"+versionApp)
	if deja > 0 {
		req.Header.Set("Range", fmt.Sprintf("bytes=%d-", deja))
	}
	rep, err := client.Do(req)
	if err != nil {
		if ctx.Err() != nil {
			return errAnnuleMAJ
		}
		return err
	}
	defer rep.Body.Close()
	drapeau := os.O_CREATE | os.O_WRONLY
	switch rep.StatusCode {
	case http.StatusOK:
		deja = 0 // le serveur ignore Range : on recommence proprement
		drapeau |= os.O_TRUNC
	case http.StatusPartialContent:
		if deja == 0 {
			return errRecommencerMAJ
		}
		drapeau |= os.O_APPEND
	case http.StatusRequestedRangeNotSatisfiable:
		return errRecommencerMAJ
	default:
		return fmt.Errorf("réponse %d", rep.StatusCode)
	}
	fichier, err := os.OpenFile(partiel, drapeau, 0o644)
	if err != nil {
		return err
	}
	recu := deja
	tampon := make([]byte, 64<<10)
	for {
		n, errLecture := rep.Body.Read(tampon)
		if n > 0 {
			if recu+int64(n) > taille {
				_ = fichier.Close()
				_ = os.Remove(partiel) // trop gros : tout est effacé
				return errors.New("fichier trop gros")
			}
			if _, err := fichier.Write(tampon[:n]); err != nil {
				_ = fichier.Close()
				return err
			}
			recu += int64(n)
			if surProgres != nil {
				surProgres(recu)
			}
		}
		if errLecture == io.EOF {
			break
		}
		if errLecture != nil {
			_ = fichier.Close()
			if ctx.Err() != nil {
				return errAnnuleMAJ // .part gardé
			}
			return errLecture // coupure : .part gardé
		}
	}
	if err := fichier.Close(); err != nil {
		return err
	}
	if recu != taille {
		return fmt.Errorf("téléchargement incomplet : %d sur %d", recu, taille)
	}
	return nil
}

func shaFichierMAJ(chemin string) string {
	fichier, err := os.Open(chemin)
	if err != nil {
		return ""
	}
	defer fichier.Close()
	h := sha256.New()
	if _, err := io.Copy(h, fichier); err != nil {
		return ""
	}
	return hex.EncodeToString(h.Sum(nil))
}

// ── état en mémoire + rendu ──────────────────────────────────────────────────

func (a *App) majEtatFichier() etatMAJFichier {
	return lireEtatMAJFichier(a.majCheminEtat())
}

func (a *App) majSauverEtat(maj func(*etatMAJFichier)) {
	etat := a.majEtatFichier()
	maj(&etat)
	if err := ecrireEtatMAJFichier(a.majCheminEtat(), etat); err != nil {
		log.Printf("mise à jour : état non enregistré : %v", err)
	}
}

// empreinteComposantsLourds : même formule que
// scripts/commun-version.ps1. nomChromium vide = nouvelle formule
// (lot 19-6, sans Chromium) ; rempli = ancienne formule des PC
// installés avant ce lot.
func empreinteComposantsLourds(requirements []byte, nomChromium string) string {
	entete := "python=3.12.10\n"
	if nomChromium != "" {
		entete += "chromium=" + nomChromium + "\n"
	}
	somme := sha256.Sum256(append([]byte(entete), requirements...))
	return hex.EncodeToString(somme[:])
}

// ancienneEmpreinteAcceptee : transition lot 19-6. Un PC d'avant a
// l'ancienne empreinte (avec chromium) dans composants-lourds.txt :
// jamais égale à la nouvelle du manifeste, il téléchargerait
// l'installateur complet une fois pour rien. On accepte le léger si
// l'ancienne empreinte correspond au Python/requirements.txt du PC
// (nom du dossier chromium-* dans ms-playwright, requirements.txt à
// côté de l'exe) ET si ce requirements.txt donne déjà la nouvelle
// empreinte du manifeste (Python inchangé). Sinon : complet, le
// choix sûr.
func ancienneEmpreinteAcceptee(dossierExe, empreinteLocale, empreinteManifeste string) bool {
	if empreinteLocale == "" || empreinteManifeste == "" {
		return false
	}
	requirements, err := os.ReadFile(filepath.Join(dossierExe, "requirements.txt"))
	if err != nil {
		return false
	}
	if empreinteComposantsLourds(requirements, "") != empreinteManifeste {
		return false // requirements changé : Python à refaire, complet
	}
	entrees, err := os.ReadDir(filepath.Join(dossierExe, "ms-playwright"))
	if err != nil {
		return false
	}
	for _, entree := range entrees {
		if entree.IsDir() && strings.HasPrefix(entree.Name(), "chromium-") &&
			empreinteComposantsLourds(requirements, entree.Name()) == empreinteLocale {
			return true
		}
	}
	return false
}

// majInstallateurChoisi : nom + entrée du manifeste selon l'empreinte.
func (a *App) majInstallateurChoisi(m *manifesteMAJ) (fichierMAJ, bool, bool) {
	dossierExe := a.majDossierExe()
	locale := empreinteLourdsLocale(dossierExe)
	nom, complet := choixInstallateur(locale, m.ComposantsLourds)
	if complet && ancienneEmpreinteAcceptee(dossierExe, locale, m.ComposantsLourds) {
		nom, complet = nomInstallateurLeg, false
	}
	fichier, ok := m.fichier(nom)
	return fichier, complet, ok
}

func (a *App) MiseAJourEtat() EtatMiseAJour {
	etat := EtatMiseAJour{
		VersionActuelle: a.majVersionActuelle(),
		Installee:       installeeMAJ(a.majDossierExe()),
		LicenceOK:       a.majLicenceOK(),
		Nouveautes:      []string{},
		SamEnCours:      a.majSamTravaille(),
	}
	fichier := a.majEtatFichier()
	etat.Prevenir = fichier.prevenir()
	if fichier.NouveautesAMontrer != nil {
		etat.MessageAJour = fichier.NouveautesAMontrer.Message
		etat.NouveautesMontrees = fichier.NouveautesAMontrer.Nouveautes
		if etat.MessageAJour == "" {
			etat.MessageAJour = "MarexGen est à jour"
		}
	}
	a.majMu.Lock()
	manifeste := a.majManifeste
	etat.Prete = a.majPrete
	etat.Telechargement = a.majTelechargementEnCours
	etat.Recu = a.majRecu
	etat.AttenteSAM = a.majAttenteSAM
	etat.Message = a.majMessage
	etat.Erreur = a.majErreur
	ignoreEcartee := a.majIgnoreEcartee
	a.majMu.Unlock()
	if manifeste != nil {
		if cmp, err := comparerVersions(manifeste.Version, etat.VersionActuelle); err == nil && cmp > 0 {
			etat.VersionDisponible = manifeste.Version
			etat.Date = manifeste.Date
			etat.Nouveautes = manifeste.Nouveautes
			if entree, complet, ok := a.majInstallateurChoisi(manifeste); ok {
				etat.Taille = entree.Taille
				etat.Complet = complet
				etat.Disponible = etat.Installee && etat.LicenceOK
			}
			etat.Ecartee = fichier.VersionEcartee == manifeste.Version
			if etat.Ecartee && !ignoreEcartee {
				etat.Disponible = false
			}
		}
	}
	plusTard := false
	if fichier.PlusTardJusqua != "" {
		if jusqua, err := time.Parse(time.RFC3339, fichier.PlusTardJusqua); err == nil &&
			a.majMaintenant().Before(jusqua) {
			plusTard = true
		}
	}
	// Pastille discrète près du nom de SAM ; bandeau seulement hors
	// « Plus tard » (3 jours) et si la personne veut être prévenue.
	etat.Pastille = etat.Disponible && etat.Prevenir && !etat.Ecartee
	etat.Bandeau = etat.Pastille && !plusTard
	return etat
}

func (a *App) majPoserMessage(message, erreur string) {
	a.majMu.Lock()
	a.majMessage, a.majErreur = message, erreur
	a.majMu.Unlock()
	a.majEmettre()
}

func (a *App) majEmettre() {
	if a.emetteur != nil {
		a.emetteur.Emit("maj:etat", a.MiseAJourEtat())
	}
}

// ── vérification ─────────────────────────────────────────────────────────────

// majVerifier : lit mise-a-jour.json + .sig, vérifie la signature
// PUIS la version. Silencieuse = aucun message à l'écran (pas
// d'internet : rien ne s'affiche). Rend vrai si une version plus
// récente est proposable.
func (a *App) majVerifier(manuel bool) bool {
	if !installeeMAJ(a.majDossierExe()) {
		if manuel {
			a.majPoserMessage("", messageDevMAJ)
		}
		return false
	}
	if !a.majLicenceOK() {
		if manuel {
			a.majPoserMessage("", messageLicenceMAJ)
		}
		return false
	}
	ctx, annuler := context.WithTimeout(context.Background(), 30*time.Second)
	defer annuler()
	client := a.majClient()
	base := a.majURLBase()
	jsonBrut, err := telechargerBorne(ctx, client, base+nomManifesteMAJ, tailleMaxManifeste)
	if err != nil {
		log.Printf("mise à jour : vérification impossible : %v", err)
		if manuel {
			a.majPoserMessage("", messageReseauMAJ)
		}
		return false
	}
	signature, err := telechargerBorne(ctx, client, base+nomSignatureMAJ, tailleMaxSignature)
	if err != nil {
		log.Printf("mise à jour : signature illisible : %v", err)
		if manuel {
			a.majPoserMessage("", messageReseauMAJ)
		}
		return false
	}
	if !verifierSignatureMAJ(jsonBrut, signature, a.majClePublique()) {
		log.Printf("mise à jour : signature refusée")
		if manuel {
			a.majPoserMessage("", messageVerifMAJ)
		}
		return false
	}
	var manifeste manifesteMAJ
	if err := json.Unmarshal(jsonBrut, &manifeste); err != nil || validerManifeste(&manifeste) != nil {
		log.Printf("mise à jour : manifeste refusé")
		if manuel {
			a.majPoserMessage("", messageVerifMAJ)
		}
		return false
	}
	a.majSauverEtat(func(e *etatMAJFichier) {
		e.DerniereVerification = a.majMaintenant().Format(time.RFC3339)
	})
	cmp, err := comparerVersions(manifeste.Version, a.majVersionActuelle())
	if err != nil || cmp <= 0 {
		// Jamais de retour en arrière : rien n'est proposé.
		a.majMu.Lock()
		a.majManifeste, a.majPrete = nil, false
		a.majMu.Unlock()
		a.majNettoyerTelechargements("")
		if manuel {
			a.majPoserMessage("MarexGen est à jour.", "")
		} else {
			a.majEmettre()
		}
		return false
	}
	if _, _, ok := a.majInstallateurChoisi(&manifeste); !ok {
		if manuel {
			a.majPoserMessage("", messageVerifMAJ)
		}
		return false
	}
	// Manifeste gardé pour l'applicateur (il revérifie tout) et pour
	// retrouver les nouveautés après la mise à jour.
	dossier := a.majDossierTelechargements()
	_ = os.MkdirAll(dossier, 0o755)
	_ = ecrireAtomiqueLicence(filepath.Join(dossier, nomManifesteMAJ), jsonBrut)
	_ = ecrireAtomiqueLicence(filepath.Join(dossier, nomSignatureMAJ), signature)
	a.majMu.Lock()
	ancien := a.majManifeste
	a.majManifeste = &manifeste
	if manuel {
		a.majIgnoreEcartee = true // « Chercher maintenant » repropose, même écartée
	}
	if ancien == nil || ancien.Version != manifeste.Version {
		a.majPrete = false
	}
	a.majMu.Unlock()
	a.majVerifierPrete()
	if manuel {
		a.majPoserMessage("", "")
	} else {
		a.majEmettre()
	}
	return a.MiseAJourEtat().Disponible
}

// majNettoyerTelechargements : retire les installateurs qui ne sont
// plus la version proposée (jamais le .part de la version en cours).
func (a *App) majNettoyerTelechargements(garder string) {
	for _, nom := range []string{nomInstallateurLeg, nomInstallateurComp} {
		if nom == garder {
			continue
		}
		_ = os.Remove(filepath.Join(a.majDossierTelechargements(), nom))
	}
}

// majVerifierPrete : l'installateur déjà téléchargé est-il celui du
// manifeste, taille + SHA-256 ? (Une fois, pas à chaque rendu.)
func (a *App) majVerifierPrete() {
	a.majMu.Lock()
	manifeste := a.majManifeste
	a.majMu.Unlock()
	if manifeste == nil {
		return
	}
	entree, _, ok := a.majInstallateurChoisi(manifeste)
	if !ok {
		return
	}
	chemin := filepath.Join(a.majDossierTelechargements(), entree.Nom)
	info, err := os.Stat(chemin)
	prete := err == nil && info.Size() == entree.Taille &&
		shaFichierMAJ(chemin) == strings.ToLower(entree.SHA256)
	if err == nil && !prete {
		_ = os.Remove(chemin) // faux ou tronqué : effacé, jamais lancé
	}
	a.majMu.Lock()
	a.majPrete = prete
	if prete {
		a.majRecu = entree.Taille
	}
	a.majMu.Unlock()
}

// MiseAJourChercher : « Chercher maintenant » (Paramètres). Manuel :
// les échecs se disent, contrairement à la vérification silencieuse.
func (a *App) MiseAJourChercher() EtatMiseAJour {
	a.majVerifier(true)
	return a.MiseAJourEtat()
}

// MiseAJourPlusTard : pas de nouveau bandeau avant 3 jours.
func (a *App) MiseAJourPlusTard() EtatMiseAJour {
	// « Plus tard » pendant un téléchargement enchaîné : on garde le
	// fichier, mais rien ne s'appliquera tout seul.
	a.majMu.Lock()
	a.majAppliquerApres = false
	a.majAttenteSAM = false
	a.majMu.Unlock()
	a.majSauverEtat(func(e *etatMAJFichier) {
		e.PlusTardJusqua = a.majMaintenant().Add(3 * 24 * time.Hour).Format(time.RFC3339)
	})
	a.majEmettre()
	return a.MiseAJourEtat()
}

// MiseAJourPrevenir : case « Me prévenir » (pastille + bandeau).
func (a *App) MiseAJourPrevenir(prevenir bool) EtatMiseAJour {
	a.majSauverEtat(func(e *etatMAJFichier) { e.Prevenir = &prevenir })
	a.majEmettre()
	return a.MiseAJourEtat()
}

// MiseAJourNouveautesVues : le message « MarexGen est à jour » (ou le
// retour en arrière) ne se montre qu'une fois.
func (a *App) MiseAJourNouveautesVues() EtatMiseAJour {
	a.majSauverEtat(func(e *etatMAJFichier) { e.NouveautesAMontrer = nil })
	a.majEmettre()
	return a.MiseAJourEtat()
}

// ── place libre ──────────────────────────────────────────────────────────────

func (a *App) majEspaceLibre(chemin string) (int64, error) {
	if a.majEspaceLibreFn != nil {
		return a.majEspaceLibreFn(chemin)
	}
	return espaceLibreMAJ(chemin)
}

func formaterMo(octets int64) string {
	mo := float64(octets) / (1 << 20)
	if mo < 10 {
		return fmt.Sprintf("%.1f Mo", mo)
	}
	return fmt.Sprintf("%.0f Mo", mo)
}

// majVerifierPlace : refus clair s'il manque de la place (téléchargement
// ou sauvegarde, surtout en complet). Espace illisible = on laisse
// faire plutôt que bloquer à tort, l'écriture dira.
func (a *App) majVerifierPlace(besoin int64, quoi string) error {
	libre, err := a.majEspaceLibre(a.majDossierLocal())
	if err != nil {
		return nil
	}
	if libre < besoin {
		return fmt.Errorf("Pas assez de place pour %s : il faut environ %s libres, il reste %s. Libère de la place, puis réessaie.",
			quoi, formaterMo(besoin), formaterMo(libre))
	}
	return nil
}

// ── téléchargement ───────────────────────────────────────────────────────────

func (a *App) MiseAJourTelecharger() EtatMiseAJour {
	a.majDemarrerTelechargement(false)
	return a.MiseAJourEtat()
}

func (a *App) MiseAJourAnnuler() EtatMiseAJour {
	a.majMu.Lock()
	annuler := a.majAnnulerTelechargement
	a.majAppliquerApres = false
	a.majMu.Unlock()
	if annuler != nil {
		annuler() // le .part reste : reprise possible
	}
	return a.MiseAJourEtat()
}

func (a *App) majDemarrerTelechargement(appliquerApres bool) {
	etat := a.MiseAJourEtat()
	if !etat.Installee {
		a.majPoserMessage("", messageDevMAJ)
		return
	}
	if !etat.LicenceOK {
		a.majPoserMessage("", messageLicenceMAJ)
		return
	}
	a.majMu.Lock()
	if a.majTelechargementEnCours {
		a.majAppliquerApres = a.majAppliquerApres || appliquerApres
		a.majMu.Unlock()
		return
	}
	manifeste := a.majManifeste
	a.majMu.Unlock()
	if manifeste == nil || !etat.Disponible {
		// Rien en mémoire (premier clic après démarrage) : vérifier
		// d'abord, en le disant — c'est un clic, pas du silence.
		if !a.majVerifier(true) {
			return
		}
		a.majMu.Lock()
		manifeste = a.majManifeste
		a.majMu.Unlock()
		if manifeste == nil {
			return
		}
	}
	entree, _, ok := a.majInstallateurChoisi(manifeste)
	if !ok {
		a.majPoserMessage("", messageVerifMAJ)
		return
	}
	a.majVerifierPrete()
	a.majMu.Lock()
	prete := a.majPrete
	a.majMu.Unlock()
	if prete {
		if appliquerApres {
			a.majAppliquerOuAttendre()
		}
		return
	}
	// Place avant de commencer : ce qui reste à télécharger + marge.
	partiel := partielMAJ(filepath.Join(a.majDossierTelechargements(), entree.Nom), entree.SHA256)
	var deja int64
	if info, err := os.Stat(partiel); err == nil && info.Size() < entree.Taille {
		deja = info.Size()
	}
	if err := a.majVerifierPlace(entree.Taille-deja+(64<<20), "télécharger la mise à jour"); err != nil {
		a.majPoserMessage("", err.Error())
		return
	}
	ctx, annuler := context.WithCancel(context.Background())
	a.majMu.Lock()
	a.majTelechargementEnCours = true
	a.majAnnulerTelechargement = annuler
	a.majAppliquerApres = appliquerApres
	a.majRecu = deja
	a.majMessage, a.majErreur = "", ""
	a.majMu.Unlock()
	a.majEmettre()
	go func() {
		defer socle.Rattraper("téléchargement de la mise à jour")
		var dernier time.Time
		err := telechargerFichierMAJ(ctx, a.majClient(), a.majURLBase()+entree.Nom,
			filepath.Join(a.majDossierTelechargements(), entree.Nom),
			entree.Taille, entree.SHA256, func(recu int64) {
				a.majMu.Lock()
				a.majRecu = recu
				a.majMu.Unlock()
				if time.Since(dernier) > 250*time.Millisecond {
					dernier = time.Now()
					a.majEmettre()
				}
			})
		a.majMu.Lock()
		a.majTelechargementEnCours = false
		a.majAnnulerTelechargement = nil
		appliquer := a.majAppliquerApres
		a.majAppliquerApres = false
		a.majMu.Unlock()
		switch {
		case err == nil:
			a.majMu.Lock()
			a.majPrete = true
			a.majRecu = entree.Taille
			a.majMu.Unlock()
			a.majPoserMessage("Mise à jour téléchargée et vérifiée.", "")
			if appliquer {
				a.majAppliquerOuAttendre()
			}
		case errors.Is(err, errAnnuleMAJ):
			a.majPoserMessage("Téléchargement annulé. Tu pourras reprendre où il s'est arrêté.", "")
		default:
			log.Printf("mise à jour : téléchargement : %v", err)
			a.majPoserMessage("", "Le téléchargement n'a pas fini. Vérifie internet, puis réessaie : il reprendra où il s'est arrêté.")
		}
		a.majEmettre()
	}()
}

// ── appliquer ────────────────────────────────────────────────────────────────

// MiseAJourAppliquer : le clic « Mettre à jour ». Télécharge si
// besoin, puis applique. Travail de SAM en cours : jamais coupé —
// attendreSAM=true propose d'attendre la fin du tour.
func (a *App) MiseAJourAppliquer(attendreSAM bool) EtatMiseAJour {
	a.majMu.Lock()
	if attendreSAM {
		a.majAttenteSAM = true
	}
	a.majMu.Unlock()
	a.majDemarrerTelechargement(true)
	return a.MiseAJourEtat()
}

func (a *App) majAppliquerOuAttendre() {
	if a.majSamTravaille() {
		a.majMu.Lock()
		attente := a.majAttenteSAM
		a.majMu.Unlock()
		if attente {
			a.majPoserMessage("SAM finit son travail, puis la mise à jour se fera toute seule.", "")
		} else {
			a.majPoserMessage("", "SAM est en train de travailler. Attends la fin, ou demande d'attendre puis mettre à jour.")
		}
		return
	}
	a.majAppliquerReel()
}

// majTourTermine : appelé à tour_fin (fenetre.go) — si l'attente SAM
// était demandée et l'installateur prêt, on applique maintenant.
func (a *App) majTourTermine() {
	a.majTourEnCours.Store(false)
	a.majMu.Lock()
	attente, prete := a.majAttenteSAM, a.majPrete
	a.majMu.Unlock()
	if attente && prete {
		go socle.Proteger("application de la mise à jour", func() { a.majAppliquerOuAttendre() })
	}
}

func (a *App) majAppliquerReel() {
	etat := a.MiseAJourEtat()
	if !etat.Installee {
		a.majPoserMessage("", messageDevMAJ)
		return
	}
	if !etat.LicenceOK {
		a.majPoserMessage("", messageLicenceMAJ)
		return
	}
	a.majMu.Lock()
	manifeste := a.majManifeste
	a.majMu.Unlock()
	if manifeste == nil {
		a.majPoserMessage("", messageVerifMAJ)
		return
	}
	entree, complet, ok := a.majInstallateurChoisi(manifeste)
	if !ok {
		a.majPoserMessage("", messageVerifMAJ)
		return
	}
	// Revérification complète juste avant : version, taille, SHA.
	if cmp, err := comparerVersions(manifeste.Version, a.majVersionActuelle()); err != nil || cmp <= 0 {
		a.majPoserMessage("MarexGen est à jour.", "")
		return
	}
	cheminInstallateur := filepath.Join(a.majDossierTelechargements(), entree.Nom)
	if info, err := os.Stat(cheminInstallateur); err != nil || info.Size() != entree.Taille ||
		shaFichierMAJ(cheminInstallateur) != strings.ToLower(entree.SHA256) {
		_ = os.Remove(cheminInstallateur)
		a.majMu.Lock()
		a.majPrete = false
		a.majMu.Unlock()
		a.majPoserMessage("", messageVerifMAJ)
		return
	}
	// Place pour la sauvegarde (+ l'installateur en complet).
	besoin := tailleSauvegardeMAJ(a.majDossierExe(), complet) + (64 << 20)
	if complet {
		besoin += entree.Taille
	}
	if err := a.majVerifierPlace(besoin, "mettre à jour"); err != nil {
		a.majPoserMessage("", err.Error())
		return
	}
	// Copie provisoire de l'ancien exe : c'est elle qui applique,
	// pendant que MarexGen est fermé.
	exe := a.majExeCourantForce
	if exe == "" {
		var err error
		if exe, err = os.Executable(); err != nil {
			a.majPoserMessage("", "Je n'arrive pas à préparer la mise à jour. Réessaie.")
			return
		}
	}
	dossierApplicateur := filepath.Join(a.majDossierTelechargements(), "applicateur")
	if err := os.MkdirAll(dossierApplicateur, 0o755); err != nil {
		a.majPoserMessage("", "Je n'arrive pas à préparer la mise à jour. Réessaie.")
		return
	}
	copie := filepath.Join(dossierApplicateur, "MarexGen.exe")
	if err := copierFichierMAJ(exe, copie); err != nil {
		log.Printf("mise à jour : copie applicateur : %v", err)
		a.majPoserMessage("", "Je n'arrive pas à préparer la mise à jour. Réessaie.")
		return
	}
	a.majSauverEtat(func(e *etatMAJFichier) {
		e.MajEnCours = &majEnCours{
			Version: manifeste.Version, Etape: "preparation",
			Installateur: entree.Nom,
		}
	})
	lancer := a.majLancerApplicateurFn
	if lancer == nil {
		lancer = func(copie string, args []string) error {
			cmd := exec.Command(copie, args...)
			cmd.Dir = dossierApplicateur
			if err := cmd.Start(); err != nil {
				return err
			}
			return cmd.Process.Release()
		}
	}
	completArg := "0"
	if complet {
		completArg = "1"
	}
	args := []string{"--appliquer-maj", a.majDossierExe(), entree.Nom,
		manifeste.Version, completArg, strconv.Itoa(os.Getpid())}
	if err := lancer(copie, args); err != nil {
		log.Printf("mise à jour : applicateur : %v", err)
		a.majSauverEtat(func(e *etatMAJFichier) { e.MajEnCours = nil })
		a.majPoserMessage("", "Je n'arrive pas à lancer la mise à jour. Réessaie.")
		return
	}
	a.majMu.Lock()
	a.majAttenteSAM = false
	a.majMu.Unlock()
	a.majPoserMessage("MarexGen se ferme pour se mettre à jour, puis rouvre tout seul.", "")
	if a.majQuitterFn != nil {
		a.majQuitterFn() // fermeture propre, l'applicateur attend ce pid
	}
}

// ── sauvegarde / restauration du dossier programme ───────────────────────────
// Léger : tout le dossier programme sauf les composants lourds
// (python-embarqué, ms-playwright) ; complet : tout. Dans les deux
// cas, jamais les données : data/ et coffre.enc (repli dev à côté de
// l'exe) sont exclus, %APPDATA%\MarexGen n'est pas dans ce dossier.

var dossiersLourdsMAJ = map[string]bool{
	"python-embarqué": true, "ms-playwright": true,
}

// Même liste que [InstallDelete] dans scripts/installateur/MarexGen.iss.
var elementsProgrammeMAJ = map[string]bool{
	"marexgen.exe": true, "marexgen-tools.exe": true, "agent_chat.py": true,
	"navigateur.py": true, "setup_coffre.py": true, "requirements.txt": true,
	"version": true, "modules.json": true, "composants-lourds.txt": true, "src": true, ".agent": true,
	"unins000.exe": true, "unins000.dat": true,
}

func excluSauvegardeMAJ(rel string, complet bool) bool {
	premier := strings.ToLower(strings.Split(filepath.ToSlash(rel), "/")[0])
	if dossiersLourdsMAJ[premier] {
		return !complet
	}
	// Seul le programme est sauvegardé et remis. Tout le reste du dossier
	// (coffre, data, profil_agent, fichiers posés par la personne) n'est
	// ni copié ni effacé, même inconnu.
	return !elementsProgrammeMAJ[premier]
}

func tailleSauvegardeMAJ(dossierProgramme string, complet bool) int64 {
	var total int64
	_ = filepath.WalkDir(dossierProgramme, func(chemin string, d fs.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		rel, err := filepath.Rel(dossierProgramme, chemin)
		if err != nil || rel == "." {
			return nil
		}
		if excluSauvegardeMAJ(rel, complet) {
			if d.IsDir() {
				return filepath.SkipDir
			}
			return nil
		}
		if info, err := d.Info(); err == nil && !d.IsDir() {
			total += info.Size()
		}
		return nil
	})
	return total
}

func copierFichierMAJ(source, destination string) error {
	if err := os.MkdirAll(filepath.Dir(destination), 0o755); err != nil {
		return err
	}
	entree, err := os.Open(source)
	if err != nil {
		return err
	}
	defer entree.Close()
	info, err := entree.Stat()
	if err != nil {
		return err
	}
	tmp := destination + ".tmp-maj"
	sortie, err := os.OpenFile(tmp, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, info.Mode().Perm()|0o200)
	if err != nil {
		return err
	}
	if _, err := io.Copy(sortie, entree); err != nil {
		_ = sortie.Close()
		_ = os.Remove(tmp)
		return err
	}
	if err := sortie.Close(); err != nil {
		_ = os.Remove(tmp)
		return err
	}
	return remplacerFichierMAJ(tmp, destination)
}

// remplacerFichierMAJ : un antivirus, ou un programme qui finit de se
// fermer, bloque souvent un fichier quelques instants : on insiste. Windows
// refuse d'effacer un exe qui tourne, mais accepte de le renommer.
func remplacerFichierMAJ(tmp, destination string) error {
	var err error
	for essai := 0; essai < 20; essai++ {
		if errEfface := os.Remove(destination); errEfface != nil && !errors.Is(errEfface, fs.ErrNotExist) {
			_ = os.Rename(destination, fmt.Sprintf("%s.ancien%d", destination, essai))
		}
		if err = os.Rename(tmp, destination); err == nil {
			return nil
		}
		time.Sleep(250 * time.Millisecond)
	}
	_ = os.Remove(tmp)
	return err
}

// sauvegarderProgrammeMAJ : copie le périmètre dans version-precedente
// (repartie de zéro : une ancienne sauvegarde ne se mélange pas).
func sauvegarderProgrammeMAJ(dossierProgramme, dossierSauvegarde string, complet bool) error {
	if err := os.RemoveAll(dossierSauvegarde); err != nil {
		return err
	}
	return filepath.WalkDir(dossierProgramme, func(chemin string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		rel, err := filepath.Rel(dossierProgramme, chemin)
		if err != nil || rel == "." {
			return nil
		}
		if excluSauvegardeMAJ(rel, complet) {
			if d.IsDir() {
				return filepath.SkipDir
			}
			return nil
		}
		if d.IsDir() {
			return os.MkdirAll(filepath.Join(dossierSauvegarde, rel), 0o755)
		}
		if !d.Type().IsRegular() {
			return nil
		}
		return copierFichierMAJ(chemin, filepath.Join(dossierSauvegarde, rel))
	})
}

// restaurerProgrammeMAJ : remet la sauvegarde par-dessus le dossier
// programme et retire, dans le même périmètre, les fichiers que la
// nouvelle version avait ajoutés. Les données exclues ne bougent pas.
func restaurerProgrammeMAJ(dossierProgramme, dossierSauvegarde string, complet bool) error {
	presents := map[string]bool{}
	err := filepath.WalkDir(dossierSauvegarde, func(chemin string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		rel, err := filepath.Rel(dossierSauvegarde, chemin)
		if err != nil || rel == "." {
			return nil
		}
		presents[filepath.ToSlash(rel)] = true
		if d.IsDir() {
			return os.MkdirAll(filepath.Join(dossierProgramme, rel), 0o755)
		}
		if !d.Type().IsRegular() {
			return nil
		}
		return copierFichierMAJ(chemin, filepath.Join(dossierProgramme, rel))
	})
	if err != nil {
		return err
	}
	// Fichiers ajoutés par la nouvelle version, dans le périmètre.
	var aRetirer []string
	_ = filepath.WalkDir(dossierProgramme, func(chemin string, d fs.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		rel, err := filepath.Rel(dossierProgramme, chemin)
		if err != nil || rel == "." {
			return nil
		}
		if excluSauvegardeMAJ(rel, complet) {
			if d.IsDir() {
				return filepath.SkipDir
			}
			return nil
		}
		if !d.IsDir() && !presents[filepath.ToSlash(rel)] {
			aRetirer = append(aRetirer, chemin)
		}
		return nil
	})
	for _, chemin := range aRetirer {
		_ = os.Remove(chemin)
	}
	return nil
}

// ── applicateur (copie provisoire de l'ancien exe) ───────────────────────────

type processusMAJ interface {
	Vivant() bool
	Tuer()
}

type processusReelMAJ struct {
	cmd  *exec.Cmd
	fini atomic.Bool
}

func (p *processusReelMAJ) Vivant() bool { return !p.fini.Load() }
func (p *processusReelMAJ) Tuer() {
	if p.cmd.Process != nil {
		// Avec ses enfants : Python resté ouvert bloquerait la remise.
		tuerEnfantsMAJ(p.cmd.Process.Pid)
		_ = p.cmd.Process.Kill()
	}
}

type depsApplicateurMAJ struct {
	attendreFermeture  func(pid int) error
	lancerInstallateur func(chemin string) error
	lancerAppli        func(chemin string) (processusMAJ, error)
	attendreSante      func(version string, depuis time.Time, delai time.Duration) bool
	maintenant         func() time.Time
	delaiSante         time.Duration
	clePublique        []byte
	// Coupure de courant pendant l'installation : Windows relance la copie
	// à l'ouverture de session suivante (RunOnce), pour finir ou remettre.
	poserReprise   func()
	retirerReprise func()
}

type configApplicateurMAJ struct {
	dossierProgramme string
	dossierLocal     string // %LOCALAPPDATA%\MarexGen
	nomInstallateur  string
	version          string
	complet          bool
	pidAncien        int
	reprise          string // étape où la coupure a eu lieu ; vide = normal
}

// appliquerMAJ : le travail de la copie provisoire. Toute étape est
// notée dans maj_en_cours (coupure de courant : l'état se reprend au
// démarrage suivant). Échec de santé ou d'installation : ancienne
// version remise, rouverte, message exact, version écartée (santé).
func appliquerMAJ(cfg configApplicateurMAJ, deps depsApplicateurMAJ) error {
	if deps.maintenant == nil {
		deps.maintenant = time.Now
	}
	if deps.delaiSante == 0 {
		deps.delaiSante = 3 * time.Minute
	}
	cheminEtat := filepath.Join(cfg.dossierLocal, "mise-a-jour.json")
	dossierMaj := filepath.Join(cfg.dossierLocal, "maj")
	cheminInstallateur := filepath.Join(dossierMaj, cfg.nomInstallateur)
	dossierSauvegarde := filepath.Join(cfg.dossierLocal, "version-precedente")
	exeProgramme := filepath.Join(cfg.dossierProgramme, "MarexGen.exe")

	noterEtape := func(etape string) {
		etat := lireEtatMAJFichier(cheminEtat)
		etat.MajEnCours = &majEnCours{
			Version: cfg.version, Etape: etape,
			Installateur: cfg.nomInstallateur,
		}
		_ = ecrireEtatMAJFichier(cheminEtat, etat)
	}
	terminer := func(nouveautes *nouveautesAMontrer, ecarter bool) {
		if deps.retirerReprise != nil {
			deps.retirerReprise()
		}
		etat := lireEtatMAJFichier(cheminEtat)
		etat.MajEnCours = nil
		etat.NouveautesAMontrer = nouveautes
		if ecarter {
			etat.VersionEcartee = cfg.version
		}
		_ = ecrireEtatMAJFichier(cheminEtat, etat)
	}
	relancerAncienne := func() {
		if _, err := deps.lancerAppli(exeProgramme); err != nil {
			log.Printf("mise à jour : relance ancienne version : %v", err)
		}
	}

	retour := func(ecarter bool) {
		noterEtape("retour")
		if err := restaurerProgrammeMAJ(cfg.dossierProgramme, dossierSauvegarde, cfg.complet); err != nil {
			log.Printf("mise à jour : restauration : %v", err)
		}
		terminer(&nouveautesAMontrer{Version: cfg.version, Message: messageRetourMAJ}, ecarter)
		relancerAncienne()
	}
	// Coupure pendant la copie : le programme est peut-être mélangé, on
	// remet l'ancien. Coupure pendant la santé : on la refait.
	if cfg.reprise == "installation" || cfg.reprise == "retour" {
		retour(false)
		return errors.New("mise à jour coupée, ancienne version remise")
	}
	var nouveautes []string
	if cfg.reprise == "" {
		// Revérification complète avant quoi que ce soit : signature du
		// manifeste gardé, version, taille + SHA de l'installateur.
		manifeste, ok := lireManifesteSauveMAJ(dossierMaj, deps.clePublique)
		nouveautes = nil
		if ok {
			nouveautes = manifeste.Nouveautes
		}
		if !ok || manifeste.Version != cfg.version {
			_ = os.Remove(cheminInstallateur)
			terminer(&nouveautesAMontrer{Version: cfg.version, Message: messageVerifMAJ}, false)
			relancerAncienne()
			return errors.New("manifeste refusé")
		}
		entree, ok := manifeste.fichier(cfg.nomInstallateur)
		if !ok {
			_ = os.Remove(cheminInstallateur)
			terminer(&nouveautesAMontrer{Version: cfg.version, Message: messageVerifMAJ}, false)
			relancerAncienne()
			return errors.New("installateur absent du manifeste")
		}
		if cmp, err := comparerVersions(cfg.version, versionActuelleMAJ(cfg.dossierProgramme)); err != nil || cmp <= 0 {
			_ = os.Remove(cheminInstallateur)
			terminer(&nouveautesAMontrer{Version: cfg.version, Message: messageVerifMAJ}, false)
			relancerAncienne()
			return errors.New("version pas plus récente")
		}
		if info, err := os.Stat(cheminInstallateur); err != nil || info.Size() != entree.Taille ||
			shaFichierMAJ(cheminInstallateur) != strings.ToLower(entree.SHA256) {
			_ = os.Remove(cheminInstallateur)
			terminer(&nouveautesAMontrer{Version: cfg.version, Message: messageVerifMAJ}, false)
			relancerAncienne()
			return errors.New("installateur refusé")
		}

		// 1. Attendre la fermeture de MarexGen, sans tuer un autre programme.
		noterEtape("attente-fermeture")
		if err := deps.attendreFermeture(cfg.pidAncien); err != nil {
			terminer(&nouveautesAMontrer{Version: cfg.version,
				Message: "La mise à jour n'a pas pu se faire : MarexGen ne s'est pas fermé. Réessaie depuis Paramètres, « Mises à jour »."}, false)
			return err
		}
		// 2. Sauvegarde de ce qui va changer (complet : tout le programme).
		noterEtape("sauvegarde")
		if err := sauvegarderProgrammeMAJ(cfg.dossierProgramme, dossierSauvegarde, cfg.complet); err != nil {
			terminer(&nouveautesAMontrer{Version: cfg.version,
				Message: "La mise à jour n'a pas pu se faire : la sauvegarde a échoué. Rien n'a été touché."}, false)
			relancerAncienne()
			return err
		}
		// 3. Installateur vérifié, silencieux, attendu jusqu'au bout.
		noterEtape("installation")
		if deps.poserReprise != nil {
			deps.poserReprise()
		}
		if err := deps.lancerInstallateur(cheminInstallateur); err != nil {
			log.Printf("mise à jour : installateur : %v", err)
			retour(false)
			return err
		}
	} else if manifeste, ok := lireManifesteSauveMAJ(dossierMaj, deps.clePublique); ok {
		nouveautes = manifeste.Nouveautes
	}
	// 4-5. Nouvelle version ouverte, santé attendue 3 minutes au plus.
	noterEtape("sante")
	depuis := deps.maintenant()
	nouvelle, err := deps.lancerAppli(exeProgramme)
	if err != nil {
		log.Printf("mise à jour : lancement nouvelle version : %v", err)
		retour(true)
		return err
	}
	if !deps.attendreSante(cfg.version, depuis, deps.delaiSante) || !nouvelle.Vivant() && !santePresenteMAJ(cfg.dossierLocal, cfg.version, depuis) {
		// 6. Pas saine : fermer la nouvelle (celle qu'on a lancée,
		// aucune autre), remettre l'ancienne, la rouvrir.
		nouvelle.Tuer()
		// Laisser le processus mourir avant d'écraser ses fichiers.
		for i := 0; i < 50 && nouvelle.Vivant(); i++ {
			time.Sleep(100 * time.Millisecond)
		}
		retour(true)
		return errors.New("nouvelle version pas saine")
	}
	// Saine : ménage (sauvegarde, installateur), nouveautés une fois.
	_ = os.RemoveAll(dossierSauvegarde)
	_ = os.Remove(cheminInstallateur)
	terminer(&nouveautesAMontrer{
		Version: cfg.version, Nouveautes: nouveautes,
	}, false)
	return nil
}

func lireManifesteSauveMAJ(dossierMaj string, clePublique []byte) (*manifesteMAJ, bool) {
	jsonBrut, err := os.ReadFile(filepath.Join(dossierMaj, nomManifesteMAJ))
	if err != nil || int64(len(jsonBrut)) > tailleMaxManifeste {
		return nil, false
	}
	signature, err := os.ReadFile(filepath.Join(dossierMaj, nomSignatureMAJ))
	if err != nil || !verifierSignatureMAJ(jsonBrut, signature, clePublique) {
		return nil, false
	}
	var manifeste manifesteMAJ
	if json.Unmarshal(jsonBrut, &manifeste) != nil || validerManifeste(&manifeste) != nil {
		return nil, false
	}
	return &manifeste, true
}

// santePresenteMAJ : maj-saine.json écrit par la nouvelle version
// (fenêtre affichée ET agent Python qui répond), après le lancement.
func santePresenteMAJ(dossierLocal, version string, depuis time.Time) bool {
	brut, err := os.ReadFile(filepath.Join(dossierLocal, "maj-saine.json"))
	if err != nil {
		return false
	}
	var sante struct {
		Version string `json:"version"`
		Quand   string `json:"quand"`
	}
	if json.Unmarshal(brut, &sante) != nil || sante.Version != version {
		return false
	}
	quand, err := time.Parse(time.RFC3339, sante.Quand)
	return err == nil && !quand.Before(depuis.Add(-time.Minute))
}

func attendreSanteReelleMAJ(dossierLocal string) func(string, time.Time, time.Duration) bool {
	return func(version string, depuis time.Time, delai time.Duration) bool {
		fin := time.Now().Add(delai)
		for time.Now().Before(fin) {
			if santePresenteMAJ(dossierLocal, version, depuis) {
				return true
			}
			time.Sleep(500 * time.Millisecond)
		}
		return santePresenteMAJ(dossierLocal, version, depuis)
	}
}

// executerApplicateurMAJ : option interne --appliquer-maj, seulement
// pour la copie provisoire lancée par MarexGen lui-même. Arguments
// fermés et revérifiés dans appliquerMAJ ; rien ici n'est exposé à SAM.
func executerApplicateurMAJ(args []string) int {
	if len(args) != 5 {
		return 2
	}
	dossierProgramme, nomInstallateur, version := args[0], args[1], args[2]
	if nomInstallateur != nomInstallateurLeg && nomInstallateur != nomInstallateurComp {
		return 2
	}
	if _, err := analyserVersion(version); err != nil {
		return 2
	}
	pid, err := strconv.Atoi(args[4])
	if err != nil || pid <= 0 {
		return 2
	}
	// Le dossier programme doit être un bundle installé, jamais un
	// dossier de développement.
	if !installeeMAJ(dossierProgramme) {
		return 2
	}
	cfg := configApplicateurMAJ{
		dossierProgramme: dossierProgramme,
		dossierLocal:     dossierLicence(),
		nomInstallateur:  nomInstallateur,
		version:          version,
		complet:          args[3] == "1",
		pidAncien:        pid,
	}
	return terminerApplicateurMAJ(cfg)
}

// executerRepriseMAJ : option interne --reprendre-maj, posée dans RunOnce
// juste avant l'installation et retirée à la fin. Rien en cours : rien.
func executerRepriseMAJ(args []string) int {
	if len(args) != 1 || !filepath.IsAbs(args[0]) {
		return 2
	}
	dossierLocal := dossierLicence()
	enCours := lireEtatMAJFichier(filepath.Join(dossierLocal, "mise-a-jour.json")).MajEnCours
	if enCours == nil {
		return 0
	}
	switch enCours.Etape {
	case "installation", "retour", "sante":
	default:
		return 0 // programme pas encore touché : l'appli s'en occupe
	}
	return terminerApplicateurMAJ(configApplicateurMAJ{
		dossierProgramme: args[0],
		dossierLocal:     dossierLocal,
		nomInstallateur:  enCours.Installateur,
		version:          enCours.Version,
		complet:          enCours.Installateur == nomInstallateurComp,
		reprise:          enCours.Etape,
	})
}

func terminerApplicateurMAJ(cfg configApplicateurMAJ) int {
	deps := depsApplicateurMAJ{
		attendreFermeture: func(pid int) error {
			fin := time.Now().Add(5 * time.Minute)
			for time.Now().Before(fin) {
				if !processusVivantMAJ(pid) {
					return nil
				}
				time.Sleep(300 * time.Millisecond)
			}
			return errors.New("MarexGen ne s'est pas fermé")
		},
		lancerInstallateur: func(chemin string) error {
			cmd := exec.Command(chemin, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
			return cmd.Run()
		},
		lancerAppli: func(chemin string) (processusMAJ, error) {
			cmd := exec.Command(chemin)
			cmd.Dir = filepath.Dir(chemin)
			if err := cmd.Start(); err != nil {
				return nil, err
			}
			proc := &processusReelMAJ{cmd: cmd}
			// sans filet : attendre un processus ne panique pas.
			go func() {
				_ = cmd.Wait()
				proc.fini.Store(true)
			}()
			return proc, nil
		},
		attendreSante: attendreSanteReelleMAJ(cfg.dossierLocal),
		clePublique:   (&App{}).licencePublique(),
		poserReprise: func() {
			if exe, err := os.Executable(); err == nil {
				poserRepriseMAJ(exe, cfg.dossierProgramme)
			}
		},
		retirerReprise: retirerRepriseMAJ,
	}
	if err := appliquerMAJ(cfg, deps); err != nil {
		log.Printf("mise à jour : %v", err)
		return 1
	}
	return 0
}

// ── santé de cette version + démarrage ───────────────────────────────────────

// MiseAJourFenetrePrete : l'écran signale la fenêtre affichée. Avec
// l'agent Python qui répond (ping), cette version se déclare saine.
func (a *App) MiseAJourFenetrePrete() {
	a.majMu.Lock()
	if !a.majFenetrePrete {
		a.majFenetrePrete = true
		if a.majFenetrePreteCanal != nil {
			close(a.majFenetrePreteCanal)
		}
	}
	a.majMu.Unlock()
}

func (a *App) majDeclarerSante() {
	// Fenêtre affichée d'abord (signal de l'écran), borne large : un
	// écran de connexion affiché compte, l'applicateur borne à 3 min.
	a.majMu.Lock()
	if a.majFenetrePreteCanal == nil {
		a.majFenetrePreteCanal = make(chan struct{})
		if a.majFenetrePrete {
			close(a.majFenetrePreteCanal)
		}
	}
	canal := a.majFenetrePreteCanal
	a.majMu.Unlock()
	select {
	case <-canal:
	case <-a.ferme:
		return
	case <-time.After(5 * time.Minute):
		return
	}
	// Agent Python qui répond : ping jusqu'à réponse (démarrage lent
	// compris), borne 5 minutes — l'applicateur, lui, attend 3 min.
	fin := time.Now().Add(5 * time.Minute)
	for time.Now().Before(fin) {
		select {
		case <-a.ferme:
			return
		default:
		}
		if rep := a.appelerAvecDelai(map[string]any{"name": "ping"}, 5*time.Second); rep != nil {
			version := a.majVersionActuelle()
			brut, _ := json.Marshal(map[string]string{
				"version": version,
				"quand":   a.majMaintenant().Format(time.RFC3339),
			})
			_ = ecrireAtomiqueLicence(
				filepath.Join(a.majDossierLocal(), "maj-saine.json"), brut)
			a.majFinaliserSiReprise(version)
			return
		}
		time.Sleep(2 * time.Second)
	}
}

// majFinaliserSiReprise : coupure pendant l'étape santé, applicateur
// mort — la nouvelle version saine remet l'état propre elle-même.
func (a *App) majFinaliserSiReprise(version string) {
	etat := a.majEtatFichier()
	if etat.MajEnCours == nil || etat.MajEnCours.Version != version {
		return
	}
	var nouveautes []string
	if manifeste, ok := lireManifesteSauveMAJ(a.majDossierTelechargements(), a.majClePublique()); ok {
		nouveautes = manifeste.Nouveautes
	}
	_ = os.RemoveAll(filepath.Join(a.majDossierLocal(), "version-precedente"))
	a.majSauverEtat(func(e *etatMAJFichier) {
		e.MajEnCours = nil
		e.NouveautesAMontrer = &nouveautesAMontrer{Version: version, Nouveautes: nouveautes}
	})
	a.majEmettre()
}

// majReprendreAuDemarrage : PC éteint au milieu — l'état est repris
// ou remis proprement, jamais bloqué.
func (a *App) majReprendreAuDemarrage() {
	etat := a.majEtatFichier()
	if etat.MajEnCours == nil {
		// Ménage de la copie provisoire d'une mise à jour finie.
		_ = os.RemoveAll(filepath.Join(a.majDossierTelechargements(), "applicateur"))
		return
	}
	actuelle := a.majVersionActuelle()
	if cmp, err := comparerVersions(actuelle, etat.MajEnCours.Version); err == nil && cmp >= 0 {
		// La nouvelle version tourne : la santé finalisera (ou c'est
		// déjà fait). Rien à casser ici.
		return
	}
	// L'ancienne version tourne encore : l'applicateur a été coupé
	// avant ou pendant l'installation. État remis proprement, la
	// sauvegarde reste en place, on peut réessayer depuis Paramètres.
	// RunOnce peut remettre l'ancienne version en ce moment même : on lui
	// laisse le temps, l'état ne se vide que s'il n'a rien fait.
	if e := etat.MajEnCours.Etape; e == "installation" || e == "retour" {
		if _, err := os.Stat(filepath.Join(a.majDossierLocal(), "version-precedente")); err == nil {
			time.AfterFunc(3*time.Minute, func() {
				if suite := a.majEtatFichier().MajEnCours; suite != nil && suite.Etape == e {
					a.majAbandonnerApresCoupure(*suite)
				}
			})
			return
		}
	}
	a.majAbandonnerApresCoupure(*etat.MajEnCours)
}

func (a *App) majAbandonnerApresCoupure(enCours majEnCours) {
	log.Printf("mise à jour : reprise après coupure (étape %s)", enCours.Etape)
	a.majSauverEtat(func(e *etatMAJFichier) {
		e.MajEnCours = nil
		e.PlusTardJusqua = a.majMaintenant().Add(3 * 24 * time.Hour).Format(time.RFC3339)
		e.NouveautesAMontrer = &nouveautesAMontrer{
			Version: enCours.Version,
			Message: "La mise à jour ne s'est pas finie (coupure ?). Rien n'est perdu : tu peux réessayer dans Paramètres, « Mises à jour ».",
		}
	})
}

// majChargerManifesteSauve : au démarrage, retrouver une mise à jour
// déjà trouvée/téléchargée sans attendre le réseau (signature
// revérifiée, version revérifiée).
func (a *App) majChargerManifesteSauve() {
	if !installeeMAJ(a.majDossierExe()) || !a.majLicenceOK() {
		return
	}
	manifeste, ok := lireManifesteSauveMAJ(a.majDossierTelechargements(), a.majClePublique())
	if !ok {
		return
	}
	if cmp, err := comparerVersions(manifeste.Version, a.majVersionActuelle()); err != nil || cmp <= 0 {
		return
	}
	a.majMu.Lock()
	a.majManifeste = manifeste
	a.majMu.Unlock()
	a.majVerifierPrete()
}

// demarrerMiseAJour : reprise, santé, vérification au démarrage puis
// une fois par jour, en silence. Posé par main (OnStartup).
func (a *App) demarrerMiseAJour() {
	a.majMu.Lock()
	if a.majDemarre {
		a.majMu.Unlock()
		return
	}
	a.majDemarre = true
	a.majMu.Unlock()
	if !installeeMAJ(a.majDossierExe()) {
		return // dossier de développement : rien n'est proposé ni touché
	}
	a.majReprendreAuDemarrage()
	a.majChargerManifesteSauve()
	go socle.Proteger("santé de la mise à jour", a.majDeclarerSante)
	go func() {
		defer socle.Rattraper("recherche de mise à jour")
		a.majVerifier(false) // au démarrage, en silence
		ticker := time.NewTicker(time.Hour)
		defer ticker.Stop()
		for {
			select {
			case <-a.ferme:
				return
			case <-ticker.C:
				etat := a.majEtatFichier()
				derniere, err := time.Parse(time.RFC3339, etat.DerniereVerification)
				if err != nil || a.majMaintenant().Sub(derniere) >= 24*time.Hour {
					a.majVerifier(false) // une fois par jour
				}
			}
		}
	}()
}

package outils

// Lot 19-4, section 5 : paquets absents du fichier (version légère de
// MarexGen-Tools, sans paquets collés) et mises à jour des outils.
//
// Source unique : la dernière « Release » du dépôt public
// MarexGen-Installations, fichiers de releases/latest/download/.
// Aucun jeton, aucune API GitHub, HTTPS seulement, tailles bornées.
// La vérification à l'ouverture ne fait que lire deux petits fichiers
// publics (mise-a-jour.json + sa signature) : aucun envoi d'information
// sur la personne ou son PC, aucun en-tête personnalisé. Rien ne se
// télécharge ni ne s'installe sans un clic : la taille signée est
// affichée avant le clic, et le clic renvoie la version et la taille
// affichées — si le manifeste relu au moment du clic dit autre chose,
// on redemande confirmation avec la nouvelle taille au lieu de
// télécharger.
//
// Ordre obligatoire : signature du JSON, puis version (jamais plus
// ancienne, jamais égale pour une mise à jour), puis taille et
// SHA-256 du paquet téléchargé, puis installation par le pipeline
// existant (réglages gardés). Une vérification ratée : le fichier
// reçu est effacé, rien n'est installé, message simple. Une coupure
// réseau, elle, garde le .part : le clic suivant reprend où ça s'est
// arrêté (en-tête Range).
//
// Le paquet téléchargé est le même format .tar.zst que les paquets
// collés à l'exe (paquets.go). Son ancre de confiance est le SHA-256
// du manifeste signé, pas l'empreinte de l'éditeur du catalogue
// (inconnue pour une version plus récente que le catalogue).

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
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

// AdresseMisesAJour : constante unique, dernière version publiée.
const AdresseMisesAJour = "https://github.com/Hajrudin-Zelef/MarexGen-Installations/releases/latest/download/"

// prefixeSignatureMAJ : une licence ne peut jamais servir de signature
// de mise à jour, et inversement (même clé Ed25519 que les licences,
// cle_publique.txt).
const prefixeSignatureMAJ = "MarexGen-MAJ-v1\x00"

const (
	tailleMaxManifeste = 1 << 20 // mise-a-jour.json
	tailleMaxSignature = 4 << 10 // mise-a-jour.sig (base64)
	tailleMaxFichier   = 2 << 30 // un paquet d'outil, borne large
	nombreMaxFichiers  = 200
	nombreMaxOutilsMAJ = 100
)

// EtatAConfirmer : résultat (pas un état de carte) quand la taille à
// télécharger n'a pas encore été montrée, ou a changé depuis
// l'affichage. L'écran demande confirmation avec Version et Taille,
// puis rappelle avec ces valeurs.
const EtatAConfirmer = "a-confirmer"

var (
	errVerificationMAJ = errors.New("vérification de mise à jour ratée")
	errReseauMAJ       = errors.New("serveur de mises à jour injoignable")
)

// SeMetAJourSeul : Hex et Browse se mettent à jour seuls, à leur
// emplacement normal — aucun bouton, une ligne le dit, jamais les deux.
//
// Constat pour les autres, dans leur forme portable (dossier extrait
// dans C:\Outils, aucun installateur, aucun service) : aucun ne
// remplace ses propres fichiers tout seul. VLC portable (zip officiel
// VideoLAN) ne se met pas à jour en place ; Filee (zip « Portable »)
// non plus ; ffmpeg est un binaire seul, sans mécanisme de mise à
// jour ; MPC-HC portable (zip) non plus ; WordCraft, GridCraft et
// PdfCraft (zip « portable ») non plus. C'est donc MarexGen-Tools qui
// les met à jour, depuis le manifeste signé, jamais depuis les
// éditeurs directement.
func SeMetAJourSeul(id string) bool {
	return id == "hex" || id == "browse"
}

// FichierMAJ : un fichier de la version publiée.
type FichierMAJ struct {
	Nom    string `json:"nom"`
	Taille int64  `json:"taille"`
	SHA256 string `json:"sha256"`
	// Etiquette : publication où se trouve le fichier ; vide = la
	// dernière. Les paquets des outils (650 Mo) restent dans la leur et ne
	// sont pas renvoyés à chaque version de MarexGen.
	Etiquette string `json:"etiquette,omitempty"`
}

// OutilMAJ : la version publiée d'un outil et son paquet.
type OutilMAJ struct {
	ID      string `json:"id"`
	Version string `json:"version"`
	Fichier string `json:"fichier"`
}

// ManifesteMAJ : mise-a-jour.json, une fois la signature vérifiée.
// Les paquets des outils sont aussi dans Fichiers (taille et SHA-256).
type ManifesteMAJ struct {
	Version          string       `json:"version"`
	Date             string       `json:"date"`
	Nouveautes       []string     `json:"nouveautes"`
	ComposantsLourds string       `json:"composants_lourds"`
	Fichiers         []FichierMAJ `json:"fichiers"`
	Outils           []OutilMAJ   `json:"outils"`
}

// Fichier renvoie l'entrée fichiers[] d'un nom.
func (m *ManifesteMAJ) Fichier(nom string) (FichierMAJ, bool) {
	for _, f := range m.Fichiers {
		if f.Nom == nom {
			return f, true
		}
	}
	return FichierMAJ{}, false
}

// OutilDistant renvoie l'entrée outils[] d'un identifiant.
func (m *ManifesteMAJ) OutilDistant(id string) (OutilMAJ, FichierMAJ, bool) {
	for _, o := range m.Outils {
		if o.ID == id {
			f, ok := m.Fichier(o.Fichier)
			return o, f, ok
		}
	}
	return OutilMAJ{}, FichierMAJ{}, false
}

// VerifierManifeste : signature d'abord, lecture ensuite. Le message
// signé est "MarexGen-MAJ-v1\x00" suivi du JSON exact ; la signature
// est en base64. Tout échec rend errVerificationMAJ.
func VerifierManifeste(brut, signatureBrute, clePublique []byte) (*ManifesteMAJ, error) {
	if len(brut) == 0 || len(brut) > tailleMaxManifeste {
		return nil, fmt.Errorf("%w : manifeste de taille inattendue (%d octets)",
			errVerificationMAJ, len(brut))
	}
	if len(signatureBrute) == 0 || len(signatureBrute) > tailleMaxSignature {
		return nil, fmt.Errorf("%w : signature de taille inattendue", errVerificationMAJ)
	}
	if len(clePublique) != ed25519.PublicKeySize {
		return nil, fmt.Errorf("%w : clé publique absente", errVerificationMAJ)
	}
	signature, err := decoderSignature(signatureBrute)
	if err != nil || len(signature) != ed25519.SignatureSize {
		return nil, fmt.Errorf("%w : signature illisible", errVerificationMAJ)
	}
	message := append([]byte(prefixeSignatureMAJ), brut...)
	if !ed25519.Verify(ed25519.PublicKey(clePublique), message, signature) {
		return nil, fmt.Errorf("%w : signature fausse", errVerificationMAJ)
	}
	var manifeste ManifesteMAJ
	if err := json.Unmarshal(brut, &manifeste); err != nil {
		return nil, fmt.Errorf("%w : manifeste illisible : %v", errVerificationMAJ, err)
	}
	if err := manifeste.valider(); err != nil {
		return nil, err
	}
	return &manifeste, nil
}

func decoderSignature(brut []byte) ([]byte, error) {
	texte := strings.Join(strings.Fields(string(brut)), "")
	if signature, err := base64.StdEncoding.DecodeString(texte); err == nil {
		return signature, nil
	}
	return base64.RawStdEncoding.DecodeString(texte)
}

func (m *ManifesteMAJ) valider() error {
	if len(m.Fichiers) > nombreMaxFichiers || len(m.Outils) > nombreMaxOutilsMAJ {
		return fmt.Errorf("%w : manifeste trop grand", errVerificationMAJ)
	}
	vus := map[string]bool{}
	for _, f := range m.Fichiers {
		if !nomFichierSur(f.Nom) || vus[f.Nom] {
			return fmt.Errorf("%w : nom de fichier refusé %q", errVerificationMAJ, f.Nom)
		}
		vus[f.Nom] = true
		if !etiquetteSure(f.Etiquette) {
			return fmt.Errorf("%w : étiquette refusée pour %q", errVerificationMAJ, f.Nom)
		}
		if f.Taille <= 0 || f.Taille > tailleMaxFichier {
			return fmt.Errorf("%w : taille refusée pour %q", errVerificationMAJ, f.Nom)
		}
		if len(f.SHA256) != 64 || strings.ToLower(f.SHA256) != f.SHA256 {
			return fmt.Errorf("%w : empreinte invalide pour %q", errVerificationMAJ, f.Nom)
		}
		if _, err := hex.DecodeString(f.SHA256); err != nil {
			return fmt.Errorf("%w : empreinte invalide pour %q", errVerificationMAJ, f.Nom)
		}
	}
	vusOutils := map[string]bool{}
	for _, o := range m.Outils {
		if o.ID == "" || vusOutils[o.ID] {
			return fmt.Errorf("%w : outil en double ou sans identifiant %q",
				errVerificationMAJ, o.ID)
		}
		vusOutils[o.ID] = true
		if _, err := analyserVersion(o.Version); err != nil {
			return fmt.Errorf("%w : version illisible pour %q (%q)",
				errVerificationMAJ, o.ID, o.Version)
		}
		if _, ok := m.Fichier(o.Fichier); !ok {
			return fmt.Errorf("%w : paquet %q absent de la liste des fichiers",
				errVerificationMAJ, o.Fichier)
		}
	}
	return nil
}

// etiquetteSure : lettres, chiffres, point et tirets, rien d'autre.
func etiquetteSure(etiquette string) bool {
	if etiquette == ".." || len(etiquette) > 60 {
		return false
	}
	for _, c := range etiquette {
		if !(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || strings.ContainsRune(".-_", c)) {
			return false
		}
	}
	return true
}

// nomFichierSur : un nom simple, sans dossier, sans « .. », sans
// antislash — le fichier téléchargé reste dans son dossier.
func nomFichierSur(nom string) bool {
	if nom == "" || nom == "." || nom == ".." || len(nom) > 200 {
		return false
	}
	return !strings.ContainsAny(nom, `/\`) && !strings.ContainsRune(nom, 0)
}

// analyserVersion : nombres séparés par des points (« 3.0.24 »,
// « 9.1 »). Tout le reste est refusé : une version illisible n'est
// jamais proposée.
func analyserVersion(version string) ([]int, error) {
	texte := strings.TrimSpace(version)
	texte = strings.TrimPrefix(texte, "v")
	texte = strings.TrimPrefix(texte, "V")
	if texte == "" {
		return nil, fmt.Errorf("version vide")
	}
	parties := strings.Split(texte, ".")
	if len(parties) > 6 {
		return nil, fmt.Errorf("version trop longue : %q", version)
	}
	nombres := make([]int, len(parties))
	for i, partie := range parties {
		if partie == "" || len(partie) > 9 {
			return nil, fmt.Errorf("version illisible : %q", version)
		}
		for _, c := range partie {
			if c < '0' || c > '9' {
				return nil, fmt.Errorf("version illisible : %q", version)
			}
		}
		n, err := strconv.Atoi(partie)
		if err != nil {
			return nil, fmt.Errorf("version illisible : %q", version)
		}
		nombres[i] = n
	}
	return nombres, nil
}

// ComparerVersions compare par nombres, pas par texte : 1.10.0 est
// plus récente que 1.9.0 ; 9.1 et 9.1.0 sont égales.
func ComparerVersions(a, b string) (int, error) {
	na, err := analyserVersion(a)
	if err != nil {
		return 0, err
	}
	nb, err := analyserVersion(b)
	if err != nil {
		return 0, err
	}
	for i := 0; i < len(na) || i < len(nb); i++ {
		var x, y int
		if i < len(na) {
			x = na[i]
		}
		if i < len(nb) {
			y = nb[i]
		}
		if x != y {
			if x < y {
				return -1, nil
			}
			return 1, nil
		}
	}
	return 0, nil
}

// versionPlusRecente : distante strictement plus récente qu'installée.
// Illisible d'un côté ou de l'autre : jamais proposée.
func versionPlusRecente(distante, installee string) bool {
	cmp, err := ComparerVersions(distante, installee)
	return err == nil && cmp > 0
}

// --- lecture du manifeste (silencieuse à l'ouverture) ---

func (s *Service) adresseMAJ() string {
	adresse := s.AdresseMAJ
	if adresse == "" {
		adresse = AdresseMisesAJour
	}
	if !strings.HasSuffix(adresse, "/") {
		adresse += "/"
	}
	return adresse
}

func (s *Service) clientHTTP() *http.Client {
	client := http.Client{}
	if s.ClientHTTP != nil {
		client = *s.ClientHTTP
	}
	if client.CheckRedirect == nil {
		// GitHub redirige releases/latest/download/ vers son stockage :
		// suivi, mais jamais de descente vers http hors boucle locale,
		// et pas plus de 10 sauts.
		client.CheckRedirect = func(req *http.Request, via []*http.Request) error {
			if len(via) >= 10 {
				return fmt.Errorf("trop de redirections")
			}
			return verifierAdresseSure(req.URL)
		}
	}
	return &client
}

// verifierAdresseSure : HTTPS seulement. Exception : http vers la
// boucle locale, pour les tests (serveur httptest) — jamais en vrai,
// l'adresse de production est en https.
func verifierAdresseSure(adresse *url.URL) error {
	if adresse.Scheme == "https" {
		return nil
	}
	if adresse.Scheme == "http" && hoteLocal(adresse.Hostname()) {
		return nil
	}
	return fmt.Errorf("%w : adresse non sûre %q", errVerificationMAJ, adresse.Redacted())
}

func hoteLocal(hote string) bool {
	if hote == "localhost" {
		return true
	}
	ip := net.ParseIP(hote)
	return ip != nil && ip.IsLoopback()
}

// requeteMAJ prépare une lecture sans aucun en-tête personnalisé :
// rien sur la personne ni sur son PC ne part. Accept-Encoding
// identity : la taille et l'empreinte portent sur les octets exacts.
func (s *Service) requeteMAJ(ctx context.Context, etiquette, nom string) (*http.Request, error) {
	base := s.adresseMAJ()
	if etiquette != "" {
		base = strings.TrimSuffix(base, "latest/download/") + "download/" + etiquette + "/"
	}
	adresse, err := url.Parse(base + url.PathEscape(nom))
	if err != nil {
		return nil, fmt.Errorf("%w : %v", errVerificationMAJ, err)
	}
	if err := verifierAdresseSure(adresse); err != nil {
		return nil, err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, adresse.String(), nil)
	if err != nil {
		return nil, fmt.Errorf("%w : %v", errVerificationMAJ, err)
	}
	req.Header.Set("Accept-Encoding", "identity")
	return req, nil
}

// lireManifesteDistant lit mise-a-jour.json et sa signature, vérifie
// la signature, rend le manifeste. Réseau coupé : errReseauMAJ ;
// contenu faux : errVerificationMAJ.
func (s *Service) lireManifesteDistant() (*ManifesteMAJ, error) {
	ctx, annuler := context.WithTimeout(context.Background(), 20*time.Second)
	defer annuler()
	brut, err := s.lirePetitFichier(ctx, "mise-a-jour.json", tailleMaxManifeste)
	if err != nil {
		return nil, err
	}
	signature, err := s.lirePetitFichier(ctx, "mise-a-jour.sig", tailleMaxSignature)
	if err != nil {
		return nil, err
	}
	return VerifierManifeste(brut, signature, s.ClePubliqueMAJ)
}

func (s *Service) lirePetitFichier(ctx context.Context, nom string, max int64) ([]byte, error) {
	req, err := s.requeteMAJ(ctx, "", nom)
	if err != nil {
		return nil, err
	}
	reponse, err := s.clientHTTP().Do(req)
	if err != nil {
		return nil, fmt.Errorf("%w : %v", errReseauMAJ, err)
	}
	defer reponse.Body.Close()
	if reponse.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("%w : %s répond %s", errReseauMAJ, nom, reponse.Status)
	}
	brut, err := io.ReadAll(io.LimitReader(reponse.Body, max+1))
	if err != nil {
		return nil, fmt.Errorf("%w : %v", errReseauMAJ, err)
	}
	if int64(len(brut)) > max {
		return nil, fmt.Errorf("%w : %s trop gros", errVerificationMAJ, nom)
	}
	return brut, nil
}

// retenirManifeste garde le manifeste vérifié pour l'affichage
// (tailles et versions sur les cartes). nil l'efface.
func (s *Service) retenirManifeste(manifeste *ManifesteMAJ) {
	s.manifesteMu.Lock()
	s.manifeste = manifeste
	s.manifesteMu.Unlock()
}

func (s *Service) manifesteRetenu() *ManifesteMAJ {
	s.manifesteMu.Lock()
	defer s.manifesteMu.Unlock()
	return s.manifeste
}

// VerifierMisesAJour : la vérification silencieuse à l'ouverture.
// Pas d'internet : silence, faux, rien à l'écran. Signature fausse :
// le manifeste retenu est effacé (plus aucun bouton de mise à jour)
// et le journal le dit.
func (s *Service) VerifierMisesAJour() bool {
	manifeste, err := s.lireManifesteDistant()
	if err != nil {
		if errors.Is(err, errVerificationMAJ) {
			s.retenirManifeste(nil)
			s.journal("mises à jour : %v", err)
		} else {
			s.journal("mises à jour : pas de réponse du serveur (%v)", err)
		}
		return false
	}
	s.retenirManifeste(manifeste)
	s.journal("mises à jour : version %s publiée, %d outil(s) proposé(s)",
		manifeste.Version, len(manifeste.Outils))
	return true
}

// --- téléchargement d'un paquet, reprenable après coupure ---

func (s *Service) dossierTelechargements() string {
	if s.DossierTelechargements != "" {
		return s.DossierTelechargements
	}
	return filepath.Join(filepath.Dir(s.EtatChemin), "telechargements")
}

// telechargerPaquet ramène le fichier dans le dossier des
// téléchargements, en reprenant un .part existant (Range). Taille et
// SHA-256 sont vérifiés avant de rendre le chemin ; faux : tout est
// effacé. Coupure réseau : le .part reste pour la reprise.
// progression reçoit les octets présents (reprise comprise).
func (s *Service) telechargerPaquet(fichier FichierMAJ, progression func(lus int64)) (string, error) {
	dossier := s.dossierTelechargements()
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		return "", err
	}
	final := filepath.Join(dossier, fichier.Nom)
	partiel := final + ".part"
	// La reprise ne vaut que pour le même fichier signé (même taille,
	// même empreinte) : un .part d'une autre version est effacé au
	// lieu d'être complété avec les mauvais octets.
	meta := partiel + ".json"
	if tailleFichier(partiel) > 0 && !metaPartielOK(meta, fichier) {
		os.Remove(partiel)
		os.Remove(meta)
	}

	// Déjà téléchargé et vérifié (installation ratée la fois d'avant) :
	// pas de nouveau téléchargement.
	if info, err := os.Stat(final); err == nil {
		if info.Size() == fichier.Taille && empreinteOK(final, fichier.SHA256) {
			if progression != nil {
				progression(fichier.Taille)
			}
			return final, nil
		}
		os.Remove(final)
	}

	ecrireMetaPartiel(meta, fichier)
	for essai := 0; essai < 2; essai++ {
		deja := tailleFichier(partiel)
		if deja > fichier.Taille {
			os.Remove(partiel)
			os.Remove(meta)
			deja = 0
		}
		if deja == fichier.Taille && deja > 0 {
			if empreinteOK(partiel, fichier.SHA256) {
				if err := renommer(partiel, final); err != nil {
					return "", err
				}
				os.Remove(meta)
				if progression != nil {
					progression(fichier.Taille)
				}
				return final, nil
			}
			os.Remove(partiel) // complet mais faux : effacé, on repart
			os.Remove(meta)
			deja = 0
		}

		req, err := s.requeteMAJ(context.Background(), fichier.Etiquette, fichier.Nom)
		if err != nil {
			return "", err
		}
		if deja > 0 {
			req.Header.Set("Range", fmt.Sprintf("bytes=%d-", deja))
		}
		reponse, err := s.clientHTTP().Do(req)
		if err != nil {
			return "", fmt.Errorf("%w : %v", errReseauMAJ, err)
		}
		switch reponse.StatusCode {
		case http.StatusOK:
			// Reprise ignorée par le serveur : le corps est le fichier
			// entier, on repart de zéro avec cette réponse.
			deja = 0
		case http.StatusPartialContent:
			if debut, ok := debutPlage(reponse.Header.Get("Content-Range")); !ok || debut != deja {
				reponse.Body.Close()
				os.Remove(partiel)
				os.Remove(meta)
				continue // .part incohérent : un essai propre
			}
		case http.StatusRequestedRangeNotSatisfiable:
			reponse.Body.Close()
			os.Remove(partiel)
			os.Remove(meta)
			continue
		default:
			reponse.Body.Close()
			return "", fmt.Errorf("%w : %s répond %s", errReseauMAJ, fichier.Nom, reponse.Status)
		}

		err = ecrirePartiel(partiel, deja, reponse.Body, fichier.Taille, progression)
		reponse.Body.Close()
		if err != nil {
			return "", err
		}
		break
	}

	if tailleFichier(partiel) != fichier.Taille {
		// Coupure propre mais fichier court : le .part reste, la
		// reprise continuera.
		return "", fmt.Errorf("%w : téléchargement interrompu", errReseauMAJ)
	}
	if !empreinteOK(partiel, fichier.SHA256) {
		os.Remove(partiel)
		os.Remove(meta)
		os.Remove(final)
		return "", fmt.Errorf("%w : empreinte du paquet différente", errVerificationMAJ)
	}
	if err := renommer(partiel, final); err != nil {
		return "", err
	}
	os.Remove(meta)
	return final, nil
}

// metaPartiel : ce que le .part est censé devenir, pour ne reprendre
// que le même fichier signé.
type metaPartiel struct {
	Taille int64  `json:"taille"`
	SHA256 string `json:"sha256"`
}

func metaPartielOK(chemin string, fichier FichierMAJ) bool {
	brut, err := os.ReadFile(chemin)
	if err != nil {
		return false
	}
	var meta metaPartiel
	if json.Unmarshal(brut, &meta) != nil {
		return false
	}
	return meta.Taille == fichier.Taille && meta.SHA256 == fichier.SHA256
}

func ecrireMetaPartiel(chemin string, fichier FichierMAJ) {
	brut, err := json.Marshal(metaPartiel{Taille: fichier.Taille, SHA256: fichier.SHA256})
	if err == nil {
		os.WriteFile(chemin, brut, 0o644)
	}
}

// ecrirePartiel écrit le corps dans le .part, jamais au-delà de la
// taille signée (+1 octet pour détecter un fichier trop gros, alors
// effacé). Coupure en route : errReseauMAJ, .part gardé.
func ecrirePartiel(partiel string, deja int64, corps io.Reader, taille int64,
	progression func(lus int64)) error {
	drapeaux := os.O_CREATE | os.O_WRONLY
	if deja > 0 {
		drapeaux |= os.O_APPEND
	} else {
		drapeaux |= os.O_TRUNC
	}
	sortie, err := os.OpenFile(partiel, drapeaux, 0o644)
	if err != nil {
		return err
	}
	lecteur := io.LimitReader(corps, taille-deja+1)
	if progression != nil {
		progression(deja)
		lecteur = &lecteurCompte{r: lecteur, lu: deja, vu: progression}
	}
	ecrits, err := io.Copy(sortie, lecteur)
	if cerr := sortie.Close(); err == nil {
		err = cerr
	}
	if deja+ecrits > taille {
		os.Remove(partiel)
		return fmt.Errorf("%w : fichier plus gros que la taille signée", errVerificationMAJ)
	}
	if err != nil {
		return fmt.Errorf("%w : %v", errReseauMAJ, err)
	}
	return nil
}

// debutPlage lit le début d'un Content-Range « bytes 123-456/789 ».
func debutPlage(entete string) (int64, bool) {
	reste, ok := strings.CutPrefix(entete, "bytes ")
	if !ok {
		return 0, false
	}
	debut, _, ok := strings.Cut(reste, "-")
	if !ok {
		return 0, false
	}
	n, err := strconv.ParseInt(strings.TrimSpace(debut), 10, 64)
	return n, err == nil
}

func tailleFichier(chemin string) int64 {
	info, err := os.Stat(chemin)
	if err != nil {
		return 0
	}
	return info.Size()
}

func empreinteOK(chemin, attendue string) bool {
	empreinte, err := empreinteFichier(chemin)
	return err == nil && empreinte == attendue
}

// paquetTelecharge : un paquet .tar.zst téléchargé, vu comme une
// source à un seul paquet pour le pipeline d'installation existant.
type paquetTelecharge struct {
	chemin string
	entree EntreeIndex
}

func (p paquetTelecharge) Entree(id string) (EntreeIndex, bool) {
	if id == p.entree.ID {
		return p.entree, true
	}
	return EntreeIndex{}, false
}

func (p paquetTelecharge) Ouvrir(e EntreeIndex) (io.ReadCloser, error) {
	return os.Open(p.chemin)
}

// --- télécharger puis installer (paquet absent, ou mise à jour) ---

// TelechargerInstaller télécharge le paquet de l'outil depuis la
// dernière version publiée, le vérifie, puis l'installe par le
// pipeline existant (réglages gardés). versionAffichee et
// tailleAffichee sont ce que la carte montrait au clic : si le
// manifeste relu dit autre chose (ou si rien n'était affiché), le
// résultat est EtatAConfirmer avec la vraie taille, et rien n'est
// téléchargé. Licence : même refus que Installer, relu à chaque fois.
func (s *Service) TelechargerInstaller(id, versionAffichee string, tailleAffichee int64) Resultat {
	if s.RefusLicence != nil {
		if refus := s.RefusLicence(); refus != "" {
			s.progression(id, PourcentInconnu, "")
			return Resultat{ID: id, Etat: EtatProbleme, Message: refus}
		}
	}
	resultat := s.telechargerInstaller(id, versionAffichee, tailleAffichee)
	if resultat.Etat == EtatProbleme {
		s.progression(id, PourcentInconnu, "")
	}
	return resultat
}

func (s *Service) telechargerInstaller(id, versionAffichee string, tailleAffichee int64) Resultat {
	o, ok := Trouver(s.Catalogue, id)
	if !ok {
		return Resultat{ID: id, Etat: EtatProbleme, Message: "Je ne connais pas cet outil."}
	}
	echec := func(message string, err error) Resultat {
		if err != nil {
			s.journal("%s : %v", o.Nom, err)
		}
		return Resultat{ID: id, Etat: EtatProbleme, Message: message}
	}

	// 1. Signature du manifeste, relu au moment du clic (le manifeste
	// retenu à l'ouverture ne sert qu'à l'affichage).
	manifeste, err := s.lireManifesteDistant()
	if err != nil {
		if errors.Is(err, errVerificationMAJ) {
			s.retenirManifeste(nil)
			return echec("La mise à jour reçue n'est pas valable. Rien n'a été installé.", err)
		}
		return echec("Je n'arrive pas à joindre le serveur des mises à jour. Vérifie ta connexion, puis réessaie.", err)
	}
	s.retenirManifeste(manifeste)
	distant, fichier, ok := manifeste.OutilDistant(id)
	if !ok {
		return echec(o.Nom+" n'est pas proposé au téléchargement pour le moment.", nil)
	}

	// 2. Version et origine : jamais plus ancienne, jamais égale pour
	// une mise à jour, jamais un outil « déjà sur ce PC » ou « ta
	// copie », jamais Hex/Browse déjà installés (ils se mettent à
	// jour seuls). Réparer un outil installé par Tools mais disparu
	// reste permis à version égale ou plus récente.
	etat, _ := LireEtat(s.EtatChemin)
	entreeEtat, connue := etat.Outils[id]
	vue := s.vue(o, etat)
	etaitPret := vue.Etat == EtatPret
	switch {
	case vue.Etat == EtatDejaPC:
		return echec(o.Nom+" est déjà sur ce PC : je n'y touche pas.", nil)
	case connue && entreeEtat.Origine == OrigineCopie:
		return echec("MarexGen utilise ta copie de "+o.Nom+" : je n'y touche pas.", nil)
	case SeMetAJourSeul(id) && (vue.Etat == EtatPret || vue.Etat == EtatARelier):
		return echec(o.Nom+" se met à jour tout seul : rien à faire.", nil)
	case connue && entreeEtat.Origine == OrigineTools:
		cmp, err := ComparerVersions(distant.Version, entreeEtat.Version)
		if err != nil || cmp < 0 || (cmp == 0 && vue.Etat != EtatProbleme) {
			return echec(o.Nom+" est déjà à jour (version "+entreeEtat.Version+").", err)
		}
	}

	// 3. La taille signée a été montrée avant le clic : si elle a
	// changé (ou n'était pas connue), on la montre et on attend un
	// nouveau clic. Rien n'est téléchargé avant.
	if versionAffichee != distant.Version || tailleAffichee != fichier.Taille {
		return Resultat{
			ID: id, Etat: EtatAConfirmer,
			Version: distant.Version, Taille: fichier.Taille,
			Message: fmt.Sprintf("Télécharger et installer %s %s (%s) ?",
				o.Nom, distant.Version, tailleLisible(fichier.Taille)),
		}
	}

	// 4. Téléchargement reprenable, puis taille et SHA-256.
	s.progression(id, 0, EtapeTelechargement)
	dernier := -1
	chemin, err := s.telechargerPaquet(fichier, func(lus int64) {
		if fichier.Taille <= 0 {
			return
		}
		if pct := int(min(lus*100/fichier.Taille, 100)); pct != dernier {
			dernier = pct
			s.progression(id, pct, EtapeTelechargement)
		}
	})
	if err != nil {
		if errors.Is(err, errVerificationMAJ) {
			return echec("Le fichier reçu pour "+o.Nom+" n'est pas valable. Je l'ai effacé ; réessaie.", err)
		}
		if errors.Is(err, errReseauMAJ) {
			return echec("Le téléchargement de "+o.Nom+" s'est coupé. Réessaie : je reprendrai où je me suis arrêté.", err)
		}
		return echec("Je n'arrive pas à préparer le téléchargement de "+o.Nom+".", err)
	}
	s.journal("%s %s : paquet téléchargé et vérifié (%d octets)", o.Nom, distant.Version, fichier.Taille)

	// 5. Installation par le pipeline existant. La version installée
	// devient celle du manifeste signé ; l'empreinte de l'éditeur du
	// catalogue ne s'applique pas (ancre : le SHA-256 signé du paquet).
	outil := o
	outil.Version = distant.Version
	entree := EntreeIndex{
		ID: id, Version: distant.Version, Taille: fichier.Taille,
		SHA256: fichier.SHA256, Place: max(o.Place, fichier.Taille),
	}
	resultat := s.installerPaquet(outil, paquetTelecharge{chemin: chemin, entree: entree}, entree, true)
	if resultat.OK {
		// Paquet installé : on ne garde pas 147 Mo pour rien. En cas
		// d'échec, le fichier vérifié reste pour réessayer sans
		// retélécharger.
		os.Remove(chemin)
		if etaitPret && resultat.Etat == EtatPret {
			resultat.Message = fmt.Sprintf("%s est à jour : version %s.", o.Nom, distant.Version)
		}
	}
	return resultat
}

// tailleLisible : « 147 Mo », pour les messages et la confirmation.
func tailleLisible(octets int64) string {
	if octets >= 1_000_000_000 {
		return strings.Replace(
			fmt.Sprintf("%.1f Go", float64(octets)/1_000_000_000), ".", ",", 1)
	}
	return fmt.Sprintf("%d Mo", max(1, (octets+500_000)/1_000_000))
}

// sha256Hex : petit aide-mémoire pour les tests et le journal.
func sha256Hex(brut []byte) string {
	empreinte := sha256.Sum256(brut)
	return hex.EncodeToString(empreinte[:])
}

package outils

// Lot 19-4, section 5 : manifeste signé, téléchargement reprenable,
// paquet faux refusé, Hex/Browse sans mise à jour proposée, version
// ancienne jamais proposée. Serveur httptest local, aucune vraie
// publication, aucune vraie installation.

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

// --- fabrique : clé, manifeste signé, serveur local ---

type serveurMAJ struct {
	*httptest.Server
	paquetsDemandes atomic.Int32
	plagesVues      []string
	// couperPaquet : la première demande du paquet reçoit la moitié
	// des octets puis la connexion tombe.
	couperPaquet atomic.Bool
}

func cleTest(t *testing.T) (ed25519.PublicKey, ed25519.PrivateKey) {
	t.Helper()
	publique, privee, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	return publique, privee
}

// manifestePour construit le manifeste d'un outil et son paquet.
func manifestePour(id, version string, paquet []byte) ManifesteMAJ {
	nom := fmt.Sprintf("%s-%s.tar.zst", id, version)
	return ManifesteMAJ{
		Version: "1.1.0", Date: "2026-12-29",
		Nouveautes:       []string{"Des outils à jour."},
		ComposantsLourds: "empreinte-test",
		Fichiers: []FichierMAJ{
			{Nom: "MarexGen-Mise-a-jour.exe", Taille: 10, SHA256: sha256Hex([]byte("0123456789"))},
			{Nom: nom, Taille: int64(len(paquet)), SHA256: sha256Hex(paquet)},
		},
		Outils: []OutilMAJ{{ID: id, Version: version, Fichier: nom}},
	}
}

func signer(t *testing.T, manifeste ManifesteMAJ, privee ed25519.PrivateKey) ([]byte, []byte) {
	t.Helper()
	brut, err := json.Marshal(manifeste)
	if err != nil {
		t.Fatal(err)
	}
	signature := ed25519.Sign(privee, append([]byte(prefixeSignatureMAJ), brut...))
	return brut, []byte(base64.StdEncoding.EncodeToString(signature) + "\n")
}

// demarrerServeur sert le manifeste signé et les paquets donnés
// (nom de fichier -> octets), avec reprise Range (ServeContent).
func demarrerServeur(t *testing.T, brut, signature []byte, paquets map[string][]byte) *serveurMAJ {
	t.Helper()
	s := &serveurMAJ{}
	s.Server = httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		nom := strings.TrimPrefix(r.URL.Path, "/")
		switch nom {
		case "mise-a-jour.json":
			w.Write(brut)
		case "mise-a-jour.sig":
			w.Write(signature)
		default:
			contenu, ok := paquets[nom]
			if !ok {
				http.NotFound(w, r)
				return
			}
			s.paquetsDemandes.Add(1)
			if plage := r.Header.Get("Range"); plage != "" {
				s.plagesVues = append(s.plagesVues, plage)
			}
			if s.couperPaquet.CompareAndSwap(true, false) {
				// Coupure : taille annoncée entière, moitié envoyée,
				// connexion fermée d'un coup.
				w.Header().Set("Content-Length", fmt.Sprint(len(contenu)))
				w.WriteHeader(http.StatusOK)
				w.Write(contenu[:len(contenu)/2])
				if f, ok := w.(http.Flusher); ok {
					f.Flush()
				}
				if hijack, ok := w.(http.Hijacker); ok {
					if conn, _, err := hijack.Hijack(); err == nil {
						conn.Close()
					}
				}
				return
			}
			http.ServeContent(w, r, nom, time.Unix(0, 0), bytes.NewReader(contenu))
		}
	}))
	t.Cleanup(s.Close)
	return s
}

// serviceMAJ : service sans paquets collés (version légère), branché
// sur le serveur local avec la clé de test.
func serviceMAJ(t *testing.T, serveur *serveurMAJ, publique ed25519.PublicKey) *Service {
	t.Helper()
	dossier := t.TempDir()
	return &Service{
		Catalogue:      catalogueTest(),
		Racine:         filepath.Join(dossier, "Outils"),
		EtatChemin:     filepath.Join(dossier, "MarexGen", "outils.json"),
		PlaceLibre:     func(string) (uint64, error) { return 1 << 40, nil },
		Lanceur:        &lanceurDouble{},
		Detecteur:      detecteurDouble{},
		AdresseMAJ:     serveur.URL + "/",
		ClePubliqueMAJ: publique,
	}
}

func paquetVLC(t *testing.T, programme string) []byte {
	t.Helper()
	chemin := fabriquerPaquet(t, contenuTest{"vlc.exe": programme, "LICENCE.txt": "GPLv2"})
	brut, err := os.ReadFile(chemin)
	if err != nil {
		t.Fatal(err)
	}
	return brut
}

// --- paquet absent : taille montrée avant, puis téléchargé installé ---

func TestTelechargerPaquetAbsent(t *testing.T) {
	publique, privee := cleTest(t)
	paquet := paquetVLC(t, "vlc-neuf")
	manifeste := manifestePour("vlc", "2", paquet)
	brut, signature := signer(t, manifeste, privee)
	serveur := demarrerServeur(t, brut, signature,
		map[string][]byte{manifeste.Outils[0].Fichier: paquet})
	service := serviceMAJ(t, serveur, publique)

	// Vérification silencieuse : la carte connaît version et taille.
	if !service.VerifierMisesAJour() {
		t.Fatal("vérification silencieuse refusée")
	}
	vue := service.Vues()[0]
	if vue.PaquetPresent {
		t.Fatal("paquet dit présent alors que le fichier est léger")
	}
	if vue.DistantVersion != "2" || vue.DistantTaille != int64(len(paquet)) {
		t.Fatalf("carte sans taille signée : %+v", vue)
	}

	// Clic sans taille affichée : confirmation demandée, rien téléchargé.
	resultat := service.TelechargerInstaller("vlc", "", 0)
	if resultat.Etat != EtatAConfirmer || resultat.Taille != int64(len(paquet)) ||
		resultat.Version != "2" {
		t.Fatalf("confirmation attendue : %+v", resultat)
	}
	if serveur.paquetsDemandes.Load() != 0 {
		t.Fatal("paquet téléchargé avant confirmation")
	}

	// Clic avec la taille affichée : téléchargé, vérifié, installé.
	resultat = service.TelechargerInstaller("vlc", "2", int64(len(paquet)))
	if !resultat.OK || resultat.Etat != EtatPret {
		t.Fatalf("installation téléchargée : %+v", resultat)
	}
	programme := filepath.Join(service.Racine, "vlc", "vlc.exe")
	if contenu, err := os.ReadFile(programme); err != nil || string(contenu) != "vlc-neuf" {
		t.Fatalf("programme installé : %q, %v", contenu, err)
	}
	etat, _ := LireEtat(service.EtatChemin)
	if etat.Outils["vlc"].Version != "2" || etat.Outils["vlc"].Origine != OrigineTools {
		t.Fatalf("état après téléchargement : %+v", etat.Outils["vlc"])
	}
	// Le paquet téléchargé ne reste pas sur le disque après succès.
	if _, err := os.Stat(filepath.Join(service.dossierTelechargements(),
		manifeste.Outils[0].Fichier)); !os.IsNotExist(err) {
		t.Fatal("paquet téléchargé gardé après installation")
	}
}

// --- téléchargement coupé puis repris (Range) ---

func TestTelechargementCoupePuisRepris(t *testing.T) {
	publique, privee := cleTest(t)
	// Programme assez gros pour que la coupure laisse un vrai .part.
	paquet := paquetVLC(t, strings.Repeat("vlc-", 5000))
	manifeste := manifestePour("vlc", "2", paquet)
	brut, signature := signer(t, manifeste, privee)
	serveur := demarrerServeur(t, brut, signature,
		map[string][]byte{manifeste.Outils[0].Fichier: paquet})
	serveur.couperPaquet.Store(true)
	service := serviceMAJ(t, serveur, publique)

	resultat := service.TelechargerInstaller("vlc", "2", int64(len(paquet)))
	if resultat.OK {
		t.Fatalf("coupure non détectée : %+v", resultat)
	}
	partiel := filepath.Join(service.dossierTelechargements(),
		manifeste.Outils[0].Fichier+".part")
	deja := tailleFichier(partiel)
	if deja == 0 || deja >= int64(len(paquet)) {
		t.Fatalf(".part après coupure : %d octets (paquet %d)", deja, len(paquet))
	}
	if _, err := os.Stat(filepath.Join(service.Racine, "vlc")); !os.IsNotExist(err) {
		t.Fatal("outil installé malgré la coupure")
	}

	// Deuxième clic : reprise au bon endroit, installation complète.
	resultat = service.TelechargerInstaller("vlc", "2", int64(len(paquet)))
	if !resultat.OK || resultat.Etat != EtatPret {
		t.Fatalf("reprise : %+v", resultat)
	}
	attendue := fmt.Sprintf("bytes=%d-", deja)
	if len(serveur.plagesVues) != 1 || serveur.plagesVues[0] != attendue {
		t.Fatalf("Range vu par le serveur : %v, attendu %s", serveur.plagesVues, attendue)
	}
}

// --- paquet faux : refusé, effacé, rien installé ---

func TestPaquetTelechargeFauxRefuse(t *testing.T) {
	publique, privee := cleTest(t)
	paquet := paquetVLC(t, "vlc-neuf")
	manifeste := manifestePour("vlc", "2", paquet)
	brut, signature := signer(t, manifeste, privee)
	// Le serveur sert d'autres octets, de même taille.
	faux := bytes.Clone(paquet)
	faux[len(faux)/2] ^= 0xFF
	serveur := demarrerServeur(t, brut, signature,
		map[string][]byte{manifeste.Outils[0].Fichier: faux})
	service := serviceMAJ(t, serveur, publique)

	resultat := service.TelechargerInstaller("vlc", "2", int64(len(paquet)))
	if resultat.OK || resultat.Etat != EtatProbleme {
		t.Fatalf("paquet faux accepté : %+v", resultat)
	}
	nom := manifeste.Outils[0].Fichier
	for _, chemin := range []string{
		filepath.Join(service.dossierTelechargements(), nom),
		filepath.Join(service.dossierTelechargements(), nom+".part"),
		filepath.Join(service.Racine, "vlc"),
	} {
		if _, err := os.Stat(chemin); !os.IsNotExist(err) {
			t.Fatalf("reste après refus : %s", chemin)
		}
	}
}

// --- signature modifiée : rien proposé, rien téléchargé ---

func TestSignatureModifieeRefusee(t *testing.T) {
	publique, privee := cleTest(t)
	paquet := paquetVLC(t, "vlc-neuf")
	manifeste := manifestePour("vlc", "2", paquet)
	brut, signature := signer(t, manifeste, privee)
	// Un octet du JSON changé après signature (version gonflée).
	brutModifie := bytes.Replace(brut, []byte(`"version":"2"`), []byte(`"version":"9"`), 1)
	if bytes.Equal(brut, brutModifie) {
		t.Fatal("fabrique : JSON non modifié")
	}
	serveur := demarrerServeur(t, brutModifie, signature,
		map[string][]byte{manifeste.Outils[0].Fichier: paquet})
	service := serviceMAJ(t, serveur, publique)

	if service.VerifierMisesAJour() {
		t.Fatal("manifeste à signature fausse accepté")
	}
	if vue := service.Vues()[0]; vue.DistantVersion != "" || vue.MajVersion != "" {
		t.Fatalf("version proposée malgré signature fausse : %+v", vue)
	}
	resultat := service.TelechargerInstaller("vlc", "9", int64(len(paquet)))
	if resultat.OK {
		t.Fatalf("téléchargement accepté malgré signature fausse : %+v", resultat)
	}
	if serveur.paquetsDemandes.Load() != 0 {
		t.Fatal("paquet demandé malgré signature fausse")
	}

	// Une signature de licence (sans préfixe MAJ) ne vaut pas non plus.
	sansPrefixe := ed25519.Sign(privee, brut)
	if _, err := VerifierManifeste(brut,
		[]byte(base64.StdEncoding.EncodeToString(sansPrefixe)), publique); err == nil {
		t.Fatal("signature sans préfixe acceptée")
	}
	// Manifeste signé par une autre clé : refusé.
	_, autrePrivee := cleTest(t)
	_, autreSignature := signer(t, manifeste, autrePrivee)
	if _, err := VerifierManifeste(brut, autreSignature, publique); err == nil {
		t.Fatal("manifeste d'une autre clé accepté")
	}
}

// --- mise à jour : proposée si plus récente, réglages gardés ---

func TestMiseAJourOutilInstalleReglagesGardes(t *testing.T) {
	// Installation d'abord par le paquet collé (version 1 du catalogue).
	serviceColle, _ := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": "vlc-v1", "LICENCE.txt": "GPLv2"},
	})
	if resultat := serviceColle.Installer("vlc"); !resultat.OK {
		t.Fatalf("installation initiale : %+v", resultat)
	}
	reglage := filepath.Join(serviceColle.Racine, "vlc", "mes-reglages.txt")
	if err := os.WriteFile(reglage, []byte("à moi"), 0o644); err != nil {
		t.Fatal(err)
	}

	publique, privee := cleTest(t)
	paquet := paquetVLC(t, "vlc-v2")
	manifeste := manifestePour("vlc", "2", paquet)
	brut, signature := signer(t, manifeste, privee)
	serveur := demarrerServeur(t, brut, signature,
		map[string][]byte{manifeste.Outils[0].Fichier: paquet})
	serviceColle.AdresseMAJ = serveur.URL + "/"
	serviceColle.ClePubliqueMAJ = publique

	if !serviceColle.VerifierMisesAJour() {
		t.Fatal("vérification silencieuse refusée")
	}
	vue := serviceColle.Vues()[0]
	if vue.MajVersion != "2" || vue.MajTaille != int64(len(paquet)) ||
		vue.VersionInstallee != "1" || vue.Version != "1" {
		t.Fatalf("mise à jour non proposée sur la carte : %+v", vue)
	}
	resultat := serviceColle.TelechargerInstaller("vlc", vue.MajVersion, vue.MajTaille)
	if !resultat.OK || !strings.Contains(resultat.Message, "à jour") {
		t.Fatalf("mise à jour : %+v", resultat)
	}
	if contenu, _ := os.ReadFile(filepath.Join(serviceColle.Racine, "vlc", "vlc.exe")); string(contenu) != "vlc-v2" {
		t.Fatalf("programme après mise à jour : %q", contenu)
	}
	if contenu, err := os.ReadFile(reglage); err != nil || string(contenu) != "à moi" {
		t.Fatalf("réglages perdus : %q, %v", contenu, err)
	}
	etat, _ := LireEtat(serviceColle.EtatChemin)
	if etat.Outils["vlc"].Version != "2" {
		t.Fatalf("version en état : %+v", etat.Outils["vlc"])
	}
	// À jour : plus rien de proposé.
	if vue := serviceColle.Vues()[0]; vue.MajVersion != "" || vue.Version != "2" {
		t.Fatalf("mise à jour encore proposée : %+v", vue)
	}
}

// --- version ancienne ou égale : jamais proposée, jamais installée ---

func TestVersionAncienneNonProposee(t *testing.T) {
	for _, distante := range []string{"1", "0.9"} {
		publique, privee := cleTest(t)
		paquet := paquetVLC(t, "vlc-autre")
		manifeste := manifestePour("vlc", distante, paquet)
		brut, signature := signer(t, manifeste, privee)
		serveur := demarrerServeur(t, brut, signature,
			map[string][]byte{manifeste.Outils[0].Fichier: paquet})
		service := serviceMAJ(t, serveur, publique)
		// VLC version 1 installé par Tools, programme présent.
		dossier := filepath.Join(service.Racine, "vlc")
		if err := os.MkdirAll(dossier, 0o755); err != nil {
			t.Fatal(err)
		}
		programme := filepath.Join(dossier, "vlc.exe")
		if err := os.WriteFile(programme, []byte("vlc-v1"), 0o644); err != nil {
			t.Fatal(err)
		}
		etat := Etat{Outils: map[string]EntreeEtat{"vlc": {
			Chemin: programme, Version: "1", Origine: OrigineTools,
		}}}
		if err := EcrireEtat(service.EtatChemin, etat); err != nil {
			t.Fatal(err)
		}
		if !service.VerifierMisesAJour() {
			t.Fatal("vérification silencieuse refusée")
		}
		if vue := service.Vues()[0]; vue.MajVersion != "" {
			t.Fatalf("version %s proposée sur 1 : %+v", distante, vue)
		}
		resultat := service.TelechargerInstaller("vlc", distante, int64(len(paquet)))
		if resultat.OK {
			t.Fatalf("version %s installée sur 1 : %+v", distante, resultat)
		}
		if serveur.paquetsDemandes.Load() != 0 {
			t.Fatal("paquet téléchargé pour une version non proposée")
		}
		if contenu, _ := os.ReadFile(programme); string(contenu) != "vlc-v1" {
			t.Fatalf("programme touché : %q", contenu)
		}
	}
}

// --- Hex et Browse : se mettent à jour seuls, rien de proposé ---

func TestHexBrowseSansMiseAJourProposee(t *testing.T) {
	publique, privee := cleTest(t)
	paquet := paquetVLC(t, "peu-importe")
	manifeste := ManifesteMAJ{
		Version: "1.1.0",
		Fichiers: []FichierMAJ{
			{Nom: "hex-9.tar.zst", Taille: int64(len(paquet)), SHA256: sha256Hex(paquet)},
			{Nom: "browse-9.tar.zst", Taille: int64(len(paquet)), SHA256: sha256Hex(paquet)},
			{Nom: "vlc-9.tar.zst", Taille: int64(len(paquet)), SHA256: sha256Hex(paquet)},
		},
		Outils: []OutilMAJ{
			{ID: "hex", Version: "9", Fichier: "hex-9.tar.zst"},
			{ID: "browse", Version: "9", Fichier: "browse-9.tar.zst"},
			{ID: "vlc", Version: "9", Fichier: "vlc-9.tar.zst"},
		},
	}
	brut, signature := signer(t, manifeste, privee)
	serveur := demarrerServeur(t, brut, signature, map[string][]byte{})
	service := serviceMAJ(t, serveur, publique)
	service.Catalogue = append(service.Catalogue, Outil{
		ID: "hex", Nom: "Hex", Version: "1", Programme: "hex.com",
		Emplacement: "%APPDATA%\\hex\\bin\\hex.com", Coche: true,
	})
	// Les trois installés par Tools, programmes présents.
	etat := Etat{Outils: map[string]EntreeEtat{}}
	for id, programme := range map[string]string{
		"hex": "hex.com", "browse": "browse.exe", "vlc": "vlc.exe",
	} {
		dossier := filepath.Join(service.Racine, id)
		if err := os.MkdirAll(dossier, 0o755); err != nil {
			t.Fatal(err)
		}
		chemin := filepath.Join(dossier, programme)
		if err := os.WriteFile(chemin, []byte("programme"), 0o644); err != nil {
			t.Fatal(err)
		}
		etat.Outils[id] = EntreeEtat{Chemin: chemin, Version: "1", Origine: OrigineTools}
	}
	if err := EcrireEtat(service.EtatChemin, etat); err != nil {
		t.Fatal(err)
	}
	if !service.VerifierMisesAJour() {
		t.Fatal("vérification silencieuse refusée")
	}
	for _, vue := range service.Vues() {
		switch vue.ID {
		case "hex", "browse":
			if !vue.AutoMaj || vue.MajVersion != "" {
				t.Fatalf("%s : mise à jour proposée alors qu'il se met à jour seul : %+v", vue.ID, vue)
			}
			if resultat := service.TelechargerInstaller(vue.ID, "9", int64(len(paquet))); resultat.OK {
				t.Fatalf("%s : téléchargement accepté : %+v", vue.ID, resultat)
			}
		case "vlc":
			if vue.AutoMaj || vue.MajVersion != "9" {
				t.Fatalf("vlc : mise à jour attendue : %+v", vue)
			}
		}
	}
	if serveur.paquetsDemandes.Load() != 0 {
		t.Fatal("paquet téléchargé pour Hex/Browse")
	}
}

// --- déjà sur ce PC / ta copie : jamais touchés ---

func TestCopieEtDejaPCJamaisTouches(t *testing.T) {
	publique, privee := cleTest(t)
	paquet := paquetVLC(t, "vlc-neuf")
	manifeste := manifestePour("vlc", "2", paquet)
	brut, signature := signer(t, manifeste, privee)
	serveur := demarrerServeur(t, brut, signature,
		map[string][]byte{manifeste.Outils[0].Fichier: paquet})

	// Ta copie.
	service := serviceMAJ(t, serveur, publique)
	dossierCopie := filepath.Join(t.TempDir(), "ma-copie")
	if err := os.MkdirAll(dossierCopie, 0o755); err != nil {
		t.Fatal(err)
	}
	programme := filepath.Join(dossierCopie, "vlc.exe")
	if err := os.WriteFile(programme, []byte("ma copie"), 0o644); err != nil {
		t.Fatal(err)
	}
	etat := Etat{Outils: map[string]EntreeEtat{"vlc": {
		Chemin: programme, Version: "1", Origine: OrigineCopie,
	}}}
	if err := EcrireEtat(service.EtatChemin, etat); err != nil {
		t.Fatal(err)
	}
	service.VerifierMisesAJour()
	if vue := service.Vues()[0]; vue.MajVersion != "" || vue.Etat != EtatCopie {
		t.Fatalf("copie : mise à jour proposée : %+v", vue)
	}
	if resultat := service.TelechargerInstaller("vlc", "2", int64(len(paquet))); resultat.OK {
		t.Fatalf("copie touchée : %+v", resultat)
	}

	// Déjà sur ce PC (détecté, pas dans l'état).
	service2 := serviceMAJ(t, serveur, publique)
	service2.Detecteur = detecteurDouble{"vlc": programme}
	service2.VerifierMisesAJour()
	if vue := service2.Vues()[0]; vue.MajVersion != "" || vue.Etat != EtatDejaPC {
		t.Fatalf("déjà sur ce PC : mise à jour proposée : %+v", vue)
	}
	if resultat := service2.TelechargerInstaller("vlc", "2", int64(len(paquet))); resultat.OK {
		t.Fatalf("déjà sur ce PC touché : %+v", resultat)
	}
	if serveur.paquetsDemandes.Load() != 0 {
		t.Fatal("paquet téléchargé pour une copie ou un déjà-sur-PC")
	}
	if contenu, _ := os.ReadFile(programme); string(contenu) != "ma copie" {
		t.Fatalf("copie modifiée : %q", contenu)
	}
}

// --- licence : installer refusé avant tout téléchargement ---

func TestTelechargerRefuseSansLicence(t *testing.T) {
	publique, privee := cleTest(t)
	paquet := paquetVLC(t, "vlc-neuf")
	manifeste := manifestePour("vlc", "2", paquet)
	brut, signature := signer(t, manifeste, privee)
	serveur := demarrerServeur(t, brut, signature,
		map[string][]byte{manifeste.Outils[0].Fichier: paquet})
	service := serviceMAJ(t, serveur, publique)
	service.RefusLicence = func() string { return "Il te faut une licence." }
	resultat := service.TelechargerInstaller("vlc", "2", int64(len(paquet)))
	if resultat.OK || !strings.Contains(resultat.Message, "licence") {
		t.Fatalf("téléchargement sans licence : %+v", resultat)
	}
	if serveur.paquetsDemandes.Load() != 0 {
		t.Fatal("paquet téléchargé sans licence")
	}
}

// --- pas d'internet : silence à la vérification ---

func TestVerificationSilencieuseSansInternet(t *testing.T) {
	publique, _ := cleTest(t)
	serveur := demarrerServeur(t, []byte("{}"), []byte("x"), nil)
	adresse := serveur.URL + "/"
	serveur.Close() // plus personne ne répond
	service := serviceMAJ(t, serveur, publique)
	service.AdresseMAJ = adresse
	if service.VerifierMisesAJour() {
		t.Fatal("vérification réussie sans serveur")
	}
	if vue := service.Vues()[0]; vue.DistantVersion != "" || vue.MajVersion != "" {
		t.Fatalf("quelque chose proposé sans internet : %+v", vue)
	}
}

// --- HTTPS seulement, bornes, comparaison de versions ---

func TestAdresseHTTPSObligatoire(t *testing.T) {
	publique, _ := cleTest(t)
	serveur := demarrerServeur(t, []byte("{}"), []byte("x"), nil)
	service := serviceMAJ(t, serveur, publique)
	service.AdresseMAJ = "http://example.invalid/releases/"
	if service.VerifierMisesAJour() {
		t.Fatal("adresse http acceptée")
	}
}

func TestManifesteRefuseSiHorsBornes(t *testing.T) {
	publique, privee := cleTest(t)
	paquet := paquetVLC(t, "vlc")
	cas := []ManifesteMAJ{
		// Nom de fichier qui sort du dossier.
		{Version: "1", Fichiers: []FichierMAJ{
			{Nom: "../evil.tar.zst", Taille: 1, SHA256: sha256Hex(paquet)}},
			Outils: []OutilMAJ{{ID: "vlc", Version: "2", Fichier: "../evil.tar.zst"}}},
		// Taille au-delà de la borne.
		{Version: "1", Fichiers: []FichierMAJ{
			{Nom: "vlc.tar.zst", Taille: tailleMaxFichier + 1, SHA256: sha256Hex(paquet)}},
			Outils: []OutilMAJ{{ID: "vlc", Version: "2", Fichier: "vlc.tar.zst"}}},
		// Paquet d'outil absent de fichiers[].
		{Version: "1", Fichiers: []FichierMAJ{
			{Nom: "autre.tar.zst", Taille: 1, SHA256: sha256Hex(paquet)}},
			Outils: []OutilMAJ{{ID: "vlc", Version: "2", Fichier: "vlc.tar.zst"}}},
		// Version illisible.
		{Version: "1", Fichiers: []FichierMAJ{
			{Nom: "vlc.tar.zst", Taille: 1, SHA256: sha256Hex(paquet)}},
			Outils: []OutilMAJ{{ID: "vlc", Version: "deux", Fichier: "vlc.tar.zst"}}},
	}
	for i, manifeste := range cas {
		brut, signature := signer(t, manifeste, privee)
		if _, err := VerifierManifeste(brut, signature, publique); err == nil {
			t.Fatalf("cas %d accepté : %+v", i, manifeste)
		}
	}
}

func TestComparerVersions(t *testing.T) {
	cas := []struct {
		a, b  string
		signe int
	}{
		{"1.10.0", "1.9.0", 1},
		{"1.9.0", "1.10.0", -1},
		{"9.1", "9.1.0", 0},
		{"3.0.24", "3.0.24", 0},
		{"0.22.0", "0.20.0", 1},
		{"2", "1.9.9", 1},
		{"v1.2", "1.2", 0},
	}
	for _, c := range cas {
		cmp, err := ComparerVersions(c.a, c.b)
		if err != nil || cmp != c.signe {
			t.Fatalf("ComparerVersions(%q, %q) = %d, %v ; attendu %d", c.a, c.b, cmp, err, c.signe)
		}
	}
	for _, illisible := range []string{"", "deux", "1..2", "1.2-beta", "1,2"} {
		if _, err := ComparerVersions(illisible, "1"); err == nil {
			t.Fatalf("version illisible acceptée : %q", illisible)
		}
	}
}

// Un .part d'une autre version (méta différente) n'est jamais repris.
func TestPartielAutreVersionNonRepris(t *testing.T) {
	publique, privee := cleTest(t)
	paquet := paquetVLC(t, "vlc-neuf")
	manifeste := manifestePour("vlc", "2", paquet)
	brut, signature := signer(t, manifeste, privee)
	serveur := demarrerServeur(t, brut, signature,
		map[string][]byte{manifeste.Outils[0].Fichier: paquet})
	service := serviceMAJ(t, serveur, publique)
	dossier := service.dossierTelechargements()
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		t.Fatal(err)
	}
	partiel := filepath.Join(dossier, manifeste.Outils[0].Fichier+".part")
	if err := os.WriteFile(partiel, []byte("vieux octets"), 0o644); err != nil {
		t.Fatal(err)
	}
	resultat := service.TelechargerInstaller("vlc", "2", int64(len(paquet)))
	if !resultat.OK {
		t.Fatalf("installation après .part étranger : %+v", resultat)
	}
	if len(serveur.plagesVues) != 0 {
		t.Fatalf("reprise demandée sur un .part étranger : %v", serveur.plagesVues)
	}
}

func TestEtiquetteMAJ(t *testing.T) {
	s := &Service{AdresseMAJ: "https://exemple.test/releases/latest/download/"}
	req, err := s.requeteMAJ(context.Background(), "outils", "hex-1.tar.zst")
	if err != nil || req.URL.String() != "https://exemple.test/releases/download/outils/hex-1.tar.zst" {
		t.Fatalf("adresse étiquetée : %v %v", req, err)
	}
	for _, mauvaise := range []string{"..", "a/b", "a b", "a?b", "é"} {
		if etiquetteSure(mauvaise) {
			t.Fatalf("étiquette acceptée : %q", mauvaise)
		}
	}
}

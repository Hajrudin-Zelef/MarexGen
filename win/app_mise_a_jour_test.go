package main

// Tests lot 19-4 (sections 3-4, 7 côté Go, section 9 côté win) :
// signature bonne/modifiée/licence-comme-signature, version plus
// ancienne, fichier trop gros, SHA fausse, léger/complet, 1.10 > 1.9,
// téléchargement coupé puis repris, annulation, place insuffisante,
// applicateur avec faux programmes (saine, ne démarre pas, agent
// muet, installateur en échec), coupure au milieu, données jamais
// touchées, dossier de développement refusé, sans licence refusé.
// Clé publique de test injectée ici seulement.

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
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

type contexteMAJ struct {
	app       *App
	programme string
	local     string
	privee    ed25519.PrivateKey
	serveur   *httptest.Server
	requetes  atomic.Int32
	ranges    atomic.Value // dernier en-tête Range vu
}

func shaDe(contenu []byte) string {
	somme := sha256.Sum256(contenu)
	return hex.EncodeToString(somme[:])
}

func manifesteTest(version, empreinte string, contenus map[string][]byte) manifesteMAJ {
	manifeste := manifesteMAJ{
		Version: version, Date: "2026-12-29",
		Nouveautes:       []string{"Nouveauté un.", "Nouveauté deux."},
		ComposantsLourds: empreinte,
	}
	for nom, contenu := range contenus {
		manifeste.Fichiers = append(manifeste.Fichiers, fichierMAJ{
			Nom: nom, Taille: int64(len(contenu)), SHA256: shaDe(contenu),
		})
	}
	return manifeste
}

// serveurMAJ : sert manifeste signé + installateurs (Range via
// ServeContent, comme GitHub). signer permet de falsifier.
func (c *contexteMAJ) servir(manifeste manifesteMAJ, contenus map[string][]byte,
	signer func(jsonBrut []byte) []byte) {
	jsonBrut, _ := json.Marshal(manifeste)
	var signature []byte
	if signer != nil {
		signature = signer(jsonBrut)
	} else {
		signature = ed25519.Sign(c.privee,
			append([]byte(prefixeSignatureMAJ), jsonBrut...))
	}
	sigB64 := base64.StdEncoding.EncodeToString(signature)
	mux := http.NewServeMux()
	compter := func(suivant http.HandlerFunc) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			c.requetes.Add(1)
			if plage := r.Header.Get("Range"); plage != "" {
				c.ranges.Store(plage)
			}
			suivant(w, r)
		}
	}
	mux.HandleFunc("/"+nomManifesteMAJ, compter(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write(jsonBrut)
	}))
	mux.HandleFunc("/"+nomSignatureMAJ, compter(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(sigB64))
	}))
	for nom, contenu := range contenus {
		contenu := contenu
		mux.HandleFunc("/"+nom, compter(func(w http.ResponseWriter, r *http.Request) {
			http.ServeContent(w, r, nom, time.Time{}, bytes.NewReader(contenu))
		}))
	}
	if c.serveur != nil {
		c.serveur.Close()
	}
	c.serveur = httptest.NewServer(mux)
	c.app.majURLBaseForce = c.serveur.URL + "/"
}

func nouveauContexteMAJ(t *testing.T) *contexteMAJ {
	t.Helper()
	racine := t.TempDir()
	programme := filepath.Join(racine, "programme")
	local := filepath.Join(racine, "local")
	ecrire := func(chemin, contenu string) {
		if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(chemin, []byte(contenu), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	ecrire(filepath.Join(programme, "src", "bridge.py"), "# pont")
	ecrire(filepath.Join(programme, "MarexGen.exe"), "ancienne version")
	ecrire(filepath.Join(programme, "VERSION"), "1.0.0\n")
	ecrire(filepath.Join(programme, "composants-lourds.txt"), "empreinte-1\n")
	ecrire(filepath.Join(programme, "data", "donnees.txt"), "données à garder")
	ecrire(filepath.Join(programme, "coffre.enc"), "coffre à garder")
	ecrire(filepath.Join(local, "licence.json"), "licence à garder")
	publique, privee, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	app := &App{
		ferme:                make(chan struct{}),
		enAttente:            map[int]chan map[string]any{},
		majDossierLocalForce: local,
		majDossierExeForce:   programme,
		majClePubliqueForce:  publique,
		majEspaceLibreFn:     func(string) (int64, error) { return 10 << 30, nil },
		majExeCourantForce:   filepath.Join(programme, "MarexGen.exe"),
		licenceChemin:        filepath.Join(local, "licence.json"),
		licenceDateChemin:    filepath.Join(local, "licence-date.bin"),
		vendeurChemin:        filepath.Join(racine, "cle-licence.enc"),
	}
	c := &contexteMAJ{app: app, programme: programme, local: local, privee: privee}
	t.Cleanup(func() {
		if c.serveur != nil {
			c.serveur.Close()
		}
	})
	return c
}

func contenusInstallateurs() map[string][]byte {
	return map[string][]byte{
		nomInstallateurLeg:  []byte("installateur léger, contenu de test"),
		nomInstallateurComp: []byte("installateur complet, beaucoup plus gros, contenu de test"),
	}
}

func attendreMAJ(t *testing.T, quoi string, condition func() bool) {
	t.Helper()
	fin := time.Now().Add(5 * time.Second)
	for time.Now().Before(fin) {
		if condition() {
			return
		}
		time.Sleep(10 * time.Millisecond)
	}
	t.Fatalf("délai dépassé : %s", quoi)
}

func TestComparerVersionsMAJ(t *testing.T) {
	cas := []struct {
		a, b string
		veut int
	}{
		{"1.10.0", "1.9.0", 1},
		{"1.9.0", "1.10.0", -1},
		{"1.0.0", "1.0.0", 0},
		{"2.0", "1.99.99", 1},
		{"1.0.1", "1.0", 1},
	}
	for _, c := range cas {
		got, err := comparerVersions(c.a, c.b)
		if err != nil || got != c.veut {
			t.Errorf("comparerVersions(%s,%s) = %d, %v ; veut %d", c.a, c.b, got, err, c.veut)
		}
	}
	for _, invalide := range []string{"", "1.x.0", "v1.0.0", "1..0", "1.0.0.0.0"} {
		if _, err := comparerVersions(invalide, "1.0.0"); err == nil {
			t.Errorf("version %q acceptée à tort", invalide)
		}
	}
}

func TestSignatureMAJ(t *testing.T) {
	publique, privee, _ := ed25519.GenerateKey(rand.Reader)
	jsonBrut := []byte(`{"version":"1.1.0"}`)
	bonne := base64.StdEncoding.EncodeToString(ed25519.Sign(privee,
		append([]byte(prefixeSignatureMAJ), jsonBrut...)))
	if !verifierSignatureMAJ(jsonBrut, []byte(bonne), publique) {
		t.Fatal("bonne signature refusée")
	}
	// JSON modifié après signature.
	if verifierSignatureMAJ([]byte(`{"version":"9.9.9"}`), []byte(bonne), publique) {
		t.Fatal("JSON modifié accepté")
	}
	// Une licence comme signature : signée sans le préfixe MAJ.
	licence := base64.StdEncoding.EncodeToString(ed25519.Sign(privee, jsonBrut))
	if verifierSignatureMAJ(jsonBrut, []byte(licence), publique) {
		t.Fatal("signature sans préfixe (licence) acceptée")
	}
	// Autre clé, base64 illisible, trop gros.
	autrePublique, _, _ := ed25519.GenerateKey(rand.Reader)
	if verifierSignatureMAJ(jsonBrut, []byte(bonne), autrePublique) {
		t.Fatal("autre clé acceptée")
	}
	if verifierSignatureMAJ(jsonBrut, []byte("pas du base64 !!"), publique) {
		t.Fatal("base64 illisible accepté")
	}
	if verifierSignatureMAJ(jsonBrut, bytes.Repeat([]byte("A"), tailleMaxSignature+1), publique) {
		t.Fatal("signature trop grosse acceptée")
	}
}

func TestVerifierLegerEtCompletMAJ(t *testing.T) {
	c := nouveauContexteMAJ(t)
	contenus := contenusInstallateurs()
	// Même empreinte : léger, taille affichée avant le clic.
	c.servir(manifesteTest("1.1.0", "empreinte-1", contenus), contenus, nil)
	etat := c.app.MiseAJourChercher()
	if !etat.Disponible || etat.Complet || etat.VersionDisponible != "1.1.0" {
		t.Fatalf("léger attendu : %+v", etat)
	}
	if etat.Taille != int64(len(contenus[nomInstallateurLeg])) {
		t.Fatalf("taille légère fausse : %d", etat.Taille)
	}
	if !etat.Bandeau || !etat.Pastille {
		t.Fatalf("bandeau/pastille attendus : %+v", etat)
	}
	// Empreinte différente : complet.
	c.servir(manifesteTest("1.2.0", "empreinte-2", contenus), contenus, nil)
	etat = c.app.MiseAJourChercher()
	if !etat.Disponible || !etat.Complet ||
		etat.Taille != int64(len(contenus[nomInstallateurComp])) {
		t.Fatalf("complet attendu : %+v", etat)
	}
	// Empreinte locale absente : complet (choix sûr).
	_ = os.Remove(filepath.Join(c.programme, "composants-lourds.txt"))
	c.servir(manifesteTest("1.3.0", "empreinte-1", contenus), contenus, nil)
	if etat = c.app.MiseAJourChercher(); !etat.Complet {
		t.Fatalf("sans empreinte locale, complet attendu : %+v", etat)
	}
}

func TestVerifierRefusMAJ(t *testing.T) {
	c := nouveauContexteMAJ(t)
	contenus := contenusInstallateurs()
	// Version plus ancienne ou égale : jamais proposée.
	c.servir(manifesteTest("0.9.0", "empreinte-1", contenus), contenus, nil)
	if etat := c.app.MiseAJourChercher(); etat.Disponible || etat.VersionDisponible != "" {
		t.Fatalf("ancienne version proposée : %+v", etat)
	}
	c.servir(manifesteTest("1.0.0", "empreinte-1", contenus), contenus, nil)
	if etat := c.app.MiseAJourChercher(); etat.Disponible {
		t.Fatalf("même version proposée : %+v", etat)
	}
	// Signature modifiée : refus, message simple en manuel, silence sinon.
	c.servir(manifesteTest("1.1.0", "empreinte-1", contenus), contenus,
		func(jsonBrut []byte) []byte { return make([]byte, ed25519.SignatureSize) })
	if etat := c.app.MiseAJourChercher(); etat.Disponible || etat.Erreur != messageVerifMAJ {
		t.Fatalf("signature modifiée : %+v", etat)
	}
	c.app.majPoserMessage("", "")
	c.app.majVerifier(false)
	if etat := c.app.MiseAJourEtat(); etat.Erreur != "" || etat.Message != "" {
		t.Fatalf("vérification silencieuse pas silencieuse : %+v", etat)
	}
	// Licence comme signature (sans préfixe) : refus.
	c.servir(manifesteTest("1.1.0", "empreinte-1", contenus), contenus,
		func(jsonBrut []byte) []byte { return ed25519.Sign(c.privee, jsonBrut) })
	if etat := c.app.MiseAJourChercher(); etat.Disponible {
		t.Fatalf("licence-comme-signature acceptée : %+v", etat)
	}
	// Manifeste trop gros (> 256 Ko) : refus avant signature.
	gros := manifesteTest("1.1.0", "empreinte-1", contenus)
	gros.Nouveautes = []string{strings.Repeat("x", tailleMaxManifeste)}
	c.servir(gros, contenus, nil)
	if etat := c.app.MiseAJourChercher(); etat.Disponible {
		t.Fatalf("manifeste trop gros accepté : %+v", etat)
	}
	// Pas d'internet : silence en automatique, message en manuel.
	c.serveur.Close()
	c.serveur = nil
	c.app.majPoserMessage("", "")
	c.app.majVerifier(false)
	if etat := c.app.MiseAJourEtat(); etat.Erreur != "" {
		t.Fatalf("pas d'internet doit être silencieux : %+v", etat)
	}
	if etat := c.app.MiseAJourChercher(); etat.Erreur != messageReseauMAJ {
		t.Fatalf("manuel sans internet : %+v", etat)
	}
}

func TestDevEtSansLicenceRefusesMAJ(t *testing.T) {
	c := nouveauContexteMAJ(t)
	contenus := contenusInstallateurs()
	c.servir(manifesteTest("1.1.0", "empreinte-1", contenus), contenus, nil)
	// Dossier de développement (.git dans le parent) : aucune requête.
	if err := os.MkdirAll(filepath.Join(filepath.Dir(c.programme), ".git"), 0o755); err != nil {
		t.Fatal(err)
	}
	etat := c.app.MiseAJourChercher()
	if etat.Installee || etat.Disponible || etat.Erreur != messageDevMAJ {
		t.Fatalf("dev doit être refusé : %+v", etat)
	}
	if c.requetes.Load() != 0 {
		t.Fatalf("requêtes malgré dev : %d", c.requetes.Load())
	}
	_ = os.RemoveAll(filepath.Join(filepath.Dir(c.programme), ".git"))
	// Sans licence : aucune requête non plus.
	c.app.licenceActive = true
	c.app.licenceNumeroPC = numeroTest
	c.app.licenceClePublique = c.app.majClePubliqueForce
	c.app.licenceChemin = filepath.Join(c.local, "absente.json")
	etat = c.app.MiseAJourChercher()
	if etat.LicenceOK || etat.Disponible || etat.Erreur != messageLicenceMAJ {
		t.Fatalf("sans licence doit être refusé : %+v", etat)
	}
	if c.requetes.Load() != 0 {
		t.Fatalf("requêtes malgré sans licence : %d", c.requetes.Load())
	}
	// Licence finie : permise.
	maintenant := time.Now()
	texte := creerLicenceTest(t, c.privee, numeroTest, "annuelle",
		maintenant.AddDate(-2, 0, 0), maintenant.AddDate(-1, 0, 0))
	if err := c.app.ecrireFichierLicence(fichierLicence{Version: 1, Licence: texte}); err != nil {
		t.Fatal(err)
	}
	c.app.licenceMaintenantFn = func() time.Time { return maintenant }
	if etat = c.app.MiseAJourChercher(); !etat.LicenceOK || !etat.Disponible {
		t.Fatalf("licence finie doit permettre : %+v", etat)
	}
}

func TestTelechargementRepriseEtAnnulationMAJ(t *testing.T) {
	c := nouveauContexteMAJ(t)
	contenus := contenusInstallateurs()
	c.servir(manifesteTest("1.1.0", "empreinte-1", contenus), contenus, nil)
	c.app.MiseAJourChercher()
	// Coupure simulée : moitié déjà là en .part, reprise par Range.
	leger := contenus[nomInstallateurLeg]
	dossier := c.app.majDossierTelechargements()
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		t.Fatal(err)
	}
	moitie := len(leger) / 2
	if err := os.WriteFile(partielMAJ(filepath.Join(dossier, nomInstallateurLeg), shaDe(leger)),
		leger[:moitie], 0o644); err != nil {
		t.Fatal(err)
	}
	c.app.MiseAJourTelecharger()
	attendreMAJ(t, "téléchargement repris fini", func() bool {
		return c.app.MiseAJourEtat().Prete
	})
	if plage, _ := c.ranges.Load().(string); plage != fmt.Sprintf("bytes=%d-", moitie) {
		t.Fatalf("Range attendu bytes=%d-, vu %q", moitie, plage)
	}
	recu, err := os.ReadFile(filepath.Join(dossier, nomInstallateurLeg))
	if err != nil || !bytes.Equal(recu, leger) {
		t.Fatalf("fichier repris faux : %v", err)
	}
	// Annuler garde le .part (fonction pure, serveur qui bloque).
	bloque := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write(leger[:5])
		if f, ok := w.(http.Flusher); ok {
			f.Flush()
		}
		<-r.Context().Done()
	}))
	defer bloque.Close()
	ctx, annuler := context.WithCancel(context.Background())
	destination := filepath.Join(t.TempDir(), "inst.exe")
	fini := make(chan error, 1)
	go func() {
		fini <- telechargerFichierMAJ(ctx, http.DefaultClient, bloque.URL,
			destination, int64(len(leger)), shaDe(leger), nil)
	}()
	attendreMAJ(t, ".part commencé", func() bool {
		info, err := os.Stat(partielMAJ(destination, shaDe(leger)))
		return err == nil && info.Size() == 5
	})
	annuler()
	if err := <-fini; !errors.Is(err, errAnnuleMAJ) {
		t.Fatalf("annulation : %v", err)
	}
	if info, err := os.Stat(partielMAJ(destination, shaDe(leger))); err != nil || info.Size() != 5 {
		t.Fatalf(".part doit rester après Annuler : %v", err)
	}
}

func TestTelechargementShaFausseEtTropGrosMAJ(t *testing.T) {
	dossier := t.TempDir()
	contenu := []byte("contenu servi")
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.ServeContent(w, r, "x", time.Time{}, bytes.NewReader(contenu))
	}))
	defer serveur.Close()
	// SHA fausse : tout effacé.
	destination := filepath.Join(dossier, "a.exe")
	err := telechargerFichierMAJ(context.Background(), http.DefaultClient,
		serveur.URL, destination, int64(len(contenu)), shaDe([]byte("autre")), nil)
	if err == nil {
		t.Fatal("SHA fausse acceptée")
	}
	if _, err := os.Stat(destination); !os.IsNotExist(err) {
		t.Fatal("fichier à SHA fausse pas effacé")
	}
	if restes, _ := filepath.Glob(destination + "*part"); len(restes) != 0 {
		t.Fatal(".part à SHA fausse pas effacé")
	}
	// Trop gros : le serveur envoie plus que la taille déclarée.
	destination = filepath.Join(dossier, "b.exe")
	err = telechargerFichierMAJ(context.Background(), http.DefaultClient,
		serveur.URL, destination, 3, shaDe(contenu[:3]), nil)
	if err == nil {
		t.Fatal("fichier trop gros accepté")
	}
	if restes, _ := filepath.Glob(destination + "*part"); len(restes) != 0 {
		t.Fatal(".part trop gros pas effacé")
	}
}

func TestPlaceInsuffisanteMAJ(t *testing.T) {
	c := nouveauContexteMAJ(t)
	contenus := contenusInstallateurs()
	c.servir(manifesteTest("1.1.0", "empreinte-2", contenus), contenus, nil) // complet
	c.app.MiseAJourChercher()
	c.app.majEspaceLibreFn = func(string) (int64, error) { return 1024, nil }
	etat := c.app.MiseAJourTelecharger()
	if !strings.Contains(etat.Erreur, "Pas assez de place") {
		t.Fatalf("refus de place clair attendu : %+v", etat)
	}
	if etat.Telechargement {
		t.Fatal("téléchargement lancé malgré la place")
	}
	// Place retrouvée pour télécharger, puis manquante pour appliquer.
	c.app.majEspaceLibreFn = func(string) (int64, error) { return 10 << 30, nil }
	c.app.MiseAJourTelecharger()
	attendreMAJ(t, "prête", func() bool { return c.app.MiseAJourEtat().Prete })
	c.app.majEspaceLibreFn = func(string) (int64, error) { return 1024, nil }
	lance := false
	c.app.majLancerApplicateurFn = func(string, []string) error { lance = true; return nil }
	etat = c.app.MiseAJourAppliquer(false)
	if lance || !strings.Contains(etat.Erreur, "Pas assez de place") {
		t.Fatalf("appliquer sans place doit refuser : %+v lance=%v", etat, lance)
	}
}

func TestAppliquerAttenteSAMMAJ(t *testing.T) {
	c := nouveauContexteMAJ(t)
	contenus := contenusInstallateurs()
	c.servir(manifesteTest("1.1.0", "empreinte-1", contenus), contenus, nil)
	c.app.MiseAJourChercher()
	var samTravaille atomic.Bool
	samTravaille.Store(true)
	c.app.majSamEnCoursFn = func() bool { return samTravaille.Load() }
	argsCanal := make(chan []string, 1)
	c.app.majLancerApplicateurFn = func(copie string, args []string) error {
		if _, err := os.Stat(copie); err != nil {
			return err
		}
		argsCanal <- args
		return nil
	}
	var quitte atomic.Bool
	c.app.majQuitterFn = func() { quitte.Store(true) }
	// SAM travaille, pas d'attente demandée : rien n'est coupé ni lancé.
	c.app.MiseAJourAppliquer(false)
	attendreMAJ(t, "téléchargée", func() bool { return c.app.MiseAJourEtat().Prete })
	attendreMAJ(t, "message SAM", func() bool {
		return strings.Contains(c.app.MiseAJourEtat().Erreur, "SAM est en train")
	})
	if len(argsCanal) != 0 || quitte.Load() {
		t.Fatal("appliqué malgré le travail de SAM")
	}
	// Attendre la fin : à tour_fin, ça s'applique tout seul.
	c.app.MiseAJourAppliquer(true)
	if len(argsCanal) != 0 {
		t.Fatal("appliqué avant la fin du tour")
	}
	samTravaille.Store(false)
	c.app.majTourTermine()
	var argsLances []string
	select {
	case argsLances = <-argsCanal:
	case <-time.After(5 * time.Second):
		t.Fatal("applicateur pas lancé après le tour")
	}
	attendreMAJ(t, "fermeture propre demandée", func() bool { return quitte.Load() })
	if len(argsLances) != 6 || argsLances[0] != "--appliquer-maj" ||
		argsLances[2] != nomInstallateurLeg || argsLances[3] != "1.1.0" {
		t.Fatalf("arguments applicateur : %v", argsLances)
	}
	etatFichier := lireEtatMAJFichier(c.app.majCheminEtat())
	if etatFichier.MajEnCours == nil || etatFichier.MajEnCours.Version != "1.1.0" {
		t.Fatalf("maj_en_cours absent : %+v", etatFichier)
	}
}

// fauxProcessus : programme lancé par l'applicateur, en mémoire.
type fauxProcessus struct{ vivant, tue bool }

func (p *fauxProcessus) Vivant() bool { return p.vivant }
func (p *fauxProcessus) Tuer()        { p.tue, p.vivant = true, false }

// preparerApplicateur : manifeste sauvé + installateur téléchargé,
// comme après le clic « Mettre à jour ».
func preparerApplicateur(t *testing.T, c *contexteMAJ, complet bool) configApplicateurMAJ {
	t.Helper()
	contenus := contenusInstallateurs()
	empreinte := "empreinte-1"
	nom := nomInstallateurLeg
	if complet {
		empreinte, nom = "empreinte-2", nomInstallateurComp
	}
	manifeste := manifesteTest("1.1.0", empreinte, contenus)
	jsonBrut, _ := json.Marshal(manifeste)
	dossier := c.app.majDossierTelechargements()
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		t.Fatal(err)
	}
	signature := ed25519.Sign(c.privee, append([]byte(prefixeSignatureMAJ), jsonBrut...))
	_ = os.WriteFile(filepath.Join(dossier, nomManifesteMAJ), jsonBrut, 0o644)
	_ = os.WriteFile(filepath.Join(dossier, nomSignatureMAJ),
		[]byte(base64.StdEncoding.EncodeToString(signature)), 0o644)
	_ = os.WriteFile(filepath.Join(dossier, nom), contenus[nom], 0o644)
	return configApplicateurMAJ{
		dossierProgramme: c.programme, dossierLocal: c.local,
		nomInstallateur: nom, version: "1.1.0", complet: complet, pidAncien: 4242,
	}
}

func depsTest(c *contexteMAJ, installer func() error, sante bool) (depsApplicateurMAJ, *[]*fauxProcessus) {
	lances := &[]*fauxProcessus{}
	deps := depsApplicateurMAJ{
		attendreFermeture:  func(int) error { return nil },
		lancerInstallateur: func(string) error { return installer() },
		lancerAppli: func(string) (processusMAJ, error) {
			p := &fauxProcessus{vivant: true}
			*lances = append(*lances, p)
			return p, nil
		},
		attendreSante: func(string, time.Time, time.Duration) bool { return sante },
		clePublique:   c.app.majClePubliqueForce,
	}
	return deps, lances
}

// installerNouvelleVersion : simule Inno — remplace l'exe et la
// VERSION, ajoute un fichier, touche aux lourds si complet.
func installerNouvelleVersion(c *contexteMAJ) func() error {
	return func() error {
		_ = os.WriteFile(filepath.Join(c.programme, "MarexGen.exe"),
			[]byte("nouvelle version"), 0o644)
		_ = os.WriteFile(filepath.Join(c.programme, "VERSION"), []byte("1.1.0\n"), 0o644)
		_ = os.WriteFile(filepath.Join(c.programme, "src", "nouveau-fichier.py"),
			[]byte("ajouté par la nouvelle version"), 0o644)
		return nil
	}
}

func verifierDonneesIntactes(t *testing.T, c *contexteMAJ) {
	t.Helper()
	for chemin, veut := range map[string]string{
		filepath.Join(c.programme, "data", "donnees.txt"): "données à garder",
		filepath.Join(c.programme, "coffre.enc"):          "coffre à garder",
		filepath.Join(c.local, "licence.json"):            "licence à garder",
	} {
		brut, err := os.ReadFile(chemin)
		if err != nil || string(brut) != veut {
			t.Errorf("données touchées %s : %q, %v", chemin, brut, err)
		}
	}
}

func TestApplicateurSaineMAJ(t *testing.T) {
	c := nouveauContexteMAJ(t)
	cfg := preparerApplicateur(t, c, false)
	deps, lances := depsTest(c, installerNouvelleVersion(c), true)
	if err := appliquerMAJ(cfg, deps); err != nil {
		t.Fatal(err)
	}
	if len(*lances) != 1 {
		t.Fatalf("nouvelle version lancée %d fois", len(*lances))
	}
	etat := lireEtatMAJFichier(c.app.majCheminEtat())
	if etat.MajEnCours != nil || etat.NouveautesAMontrer == nil ||
		len(etat.NouveautesAMontrer.Nouveautes) != 2 {
		t.Fatalf("état final : %+v", etat)
	}
	if _, err := os.Stat(filepath.Join(c.local, "version-precedente")); !os.IsNotExist(err) {
		t.Fatal("sauvegarde pas nettoyée après succès")
	}
	verifierDonneesIntactes(t, c)
}

func TestApplicateurAgentMuetRetourMAJ(t *testing.T) {
	c := nouveauContexteMAJ(t)
	cfg := preparerApplicateur(t, c, true) // complet : retour complet aussi
	deps, lances := depsTest(c, installerNouvelleVersion(c), false)
	if err := appliquerMAJ(cfg, deps); err == nil {
		t.Fatal("agent muet accepté")
	}
	// Nouvelle fermée, ancienne rouverte.
	if len(*lances) != 2 || !(*lances)[0].tue {
		t.Fatalf("processus : %+v", *lances)
	}
	exe, _ := os.ReadFile(filepath.Join(c.programme, "MarexGen.exe"))
	if string(exe) != "ancienne version" {
		t.Fatalf("ancienne version pas remise : %q", exe)
	}
	if _, err := os.Stat(filepath.Join(c.programme, "src", "nouveau-fichier.py")); !os.IsNotExist(err) {
		t.Fatal("fichier de la nouvelle version pas retiré")
	}
	etat := lireEtatMAJFichier(c.app.majCheminEtat())
	if etat.VersionEcartee != "1.1.0" || etat.NouveautesAMontrer == nil ||
		etat.NouveautesAMontrer.Message != messageRetourMAJ {
		t.Fatalf("état après retour : %+v", etat)
	}
	verifierDonneesIntactes(t, c)
}

func TestApplicateurNeDemarrePasEtInstallateurEchoueMAJ(t *testing.T) {
	// Nouvelle version qui ne démarre pas du tout.
	c := nouveauContexteMAJ(t)
	cfg := preparerApplicateur(t, c, false)
	deps, _ := depsTest(c, installerNouvelleVersion(c), false)
	essais := 0
	deps.lancerAppli = func(string) (processusMAJ, error) {
		essais++
		if essais == 1 {
			return nil, errors.New("ne démarre pas")
		}
		return &fauxProcessus{vivant: true}, nil
	}
	if err := appliquerMAJ(cfg, deps); err == nil {
		t.Fatal("démarrage impossible accepté")
	}
	exe, _ := os.ReadFile(filepath.Join(c.programme, "MarexGen.exe"))
	if string(exe) != "ancienne version" {
		t.Fatalf("retour après non-démarrage : %q", exe)
	}
	verifierDonneesIntactes(t, c)

	// Installateur en échec : retour, version pas écartée.
	c = nouveauContexteMAJ(t)
	cfg = preparerApplicateur(t, c, false)
	deps, _ = depsTest(c, func() error { return errors.New("Inno a échoué") }, true)
	if err := appliquerMAJ(cfg, deps); err == nil {
		t.Fatal("échec installateur accepté")
	}
	etat := lireEtatMAJFichier(c.app.majCheminEtat())
	if etat.VersionEcartee != "" || etat.NouveautesAMontrer == nil ||
		etat.NouveautesAMontrer.Message != messageRetourMAJ {
		t.Fatalf("état après échec installateur : %+v", etat)
	}
	verifierDonneesIntactes(t, c)
}

func TestCoupureRepriseDemarrageMAJ(t *testing.T) {
	c := nouveauContexteMAJ(t)
	// Coupure pendant l'installation, ancienne version encore là.
	c.app.majSauverEtat(func(e *etatMAJFichier) {
		e.MajEnCours = &majEnCours{Version: "1.1.0", Etape: "installation",
			Installateur: nomInstallateurLeg}
	})
	c.app.majReprendreAuDemarrage()
	etat := lireEtatMAJFichier(c.app.majCheminEtat())
	if etat.MajEnCours != nil || etat.NouveautesAMontrer == nil ||
		!strings.Contains(etat.NouveautesAMontrer.Message, "ne s'est pas finie") {
		t.Fatalf("reprise coupure : %+v", etat)
	}
	// Coupure pendant la santé, nouvelle version en place : gardé,
	// puis la santé finalise proprement.
	_ = os.WriteFile(filepath.Join(c.programme, "VERSION"), []byte("1.1.0\n"), 0o644)
	preparerApplicateur(t, c, false)
	c.app.majSauverEtat(func(e *etatMAJFichier) {
		e.MajEnCours = &majEnCours{Version: "1.1.0", Etape: "sante",
			Installateur: nomInstallateurLeg}
		e.NouveautesAMontrer = nil
	})
	c.app.majReprendreAuDemarrage()
	if etat = lireEtatMAJFichier(c.app.majCheminEtat()); etat.MajEnCours == nil {
		t.Fatal("maj_en_cours effacé alors que la nouvelle version tourne")
	}
	c.app.majFinaliserSiReprise("1.1.0")
	etat = lireEtatMAJFichier(c.app.majCheminEtat())
	if etat.MajEnCours != nil || etat.NouveautesAMontrer == nil ||
		len(etat.NouveautesAMontrer.Nouveautes) != 2 {
		t.Fatalf("finalisation reprise : %+v", etat)
	}
}

func TestPlusTardPrevenirEtNouveautesVuesMAJ(t *testing.T) {
	c := nouveauContexteMAJ(t)
	contenus := contenusInstallateurs()
	c.servir(manifesteTest("1.1.0", "empreinte-1", contenus), contenus, nil)
	maintenant := time.Date(2026, 12, 29, 12, 0, 0, 0, time.UTC)
	c.app.majMaintenantFn = func() time.Time { return maintenant }
	etat := c.app.MiseAJourChercher()
	if !etat.Bandeau || !etat.Prevenir {
		t.Fatalf("défaut prévenir=vrai, bandeau : %+v", etat)
	}
	etat = c.app.MiseAJourPlusTard()
	if etat.Bandeau || !etat.Pastille {
		t.Fatalf("Plus tard : bandeau coupé 3 jours, pastille discrète : %+v", etat)
	}
	maintenant = maintenant.Add(3*24*time.Hour + time.Minute)
	if etat = c.app.MiseAJourEtat(); !etat.Bandeau {
		t.Fatalf("bandeau de retour après 3 jours : %+v", etat)
	}
	etat = c.app.MiseAJourPrevenir(false)
	if etat.Bandeau || etat.Pastille || !etat.Disponible {
		t.Fatalf("Me prévenir décoché : %+v", etat)
	}
	// Nouveautés montrées une fois.
	c.app.majSauverEtat(func(e *etatMAJFichier) {
		e.NouveautesAMontrer = &nouveautesAMontrer{Version: "1.1.0",
			Nouveautes: []string{"Nouveauté un."}}
	})
	etat = c.app.MiseAJourEtat()
	if etat.MessageAJour != "MarexGen est à jour" || len(etat.NouveautesMontrees) != 1 {
		t.Fatalf("message à jour : %+v", etat)
	}
	if etat = c.app.MiseAJourNouveautesVues(); etat.MessageAJour != "" {
		t.Fatalf("nouveautés revues : %+v", etat)
	}
}

func TestSanteDeclareeMAJ(t *testing.T) {
	c := nouveauContexteMAJ(t)
	pont := nouveauPontFactice()
	emi := &emetteurFactice{pret: make(chan struct{})}
	app := NouvelleApp(pont, nil, emi)
	app.majDossierLocalForce = c.local
	app.majDossierExeForce = c.programme
	app.majClePubliqueForce = c.app.majClePubliqueForce
	pont.surEnvoyer = func(cmd map[string]any) {
		if cmd["name"] == "ping" {
			app.distribuer(map[string]any{"name": "pong", "id": cmd["id"]})
		}
	}
	// Fenêtre pas encore affichée : rien n'est déclaré.
	fini := make(chan struct{})
	go func() { app.majDeclarerSante(); close(fini) }()
	time.Sleep(100 * time.Millisecond)
	if _, err := os.Stat(filepath.Join(c.local, "maj-saine.json")); !os.IsNotExist(err) {
		t.Fatal("santé déclarée avant la fenêtre")
	}
	app.MiseAJourFenetrePrete()
	select {
	case <-fini:
	case <-time.After(5 * time.Second):
		t.Fatal("santé jamais déclarée")
	}
	if !santePresenteMAJ(c.local, "1.0.0", time.Now().Add(-time.Minute)) {
		t.Fatal("maj-saine.json absent ou faux")
	}
}

func TestPartielAutreVersionIgnoreMAJ(t *testing.T) {
	contenu := []byte("version suivante")
	serveur := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.ServeContent(w, r, "x", time.Time{}, bytes.NewReader(contenu))
	}))
	defer serveur.Close()
	destination := filepath.Join(t.TempDir(), "a.exe")
	ancien := partielMAJ(destination, shaDe([]byte("ancienne")))
	if err := os.WriteFile(ancien, []byte("ANCIEN"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := telechargerFichierMAJ(context.Background(), http.DefaultClient, serveur.URL,
		destination, int64(len(contenu)), shaDe(contenu), nil); err != nil {
		t.Fatal(err)
	}
	if _, err := os.Stat(ancien); !os.IsNotExist(err) {
		t.Fatal("morceau de l'ancienne version gardé")
	}
}

func TestRestaurationNeTouchePasAuxFichiersPersonnelsMAJ(t *testing.T) {
	programme, sauvegarde := t.TempDir(), filepath.Join(t.TempDir(), "s")
	ecrire := func(rel, texte string) {
		chemin := filepath.Join(programme, rel)
		if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(chemin, []byte(texte), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	ecrire("src/page.py", "ancien")
	ecrire("profil_agent/Cookies", "avant")
	if err := sauvegarderProgrammeMAJ(programme, sauvegarde, true); err != nil {
		t.Fatal(err)
	}
	if _, err := os.Stat(filepath.Join(sauvegarde, "profil_agent")); !os.IsNotExist(err) {
		t.Fatal("profil copié")
	}
	ecrire("src/page.py", "nouveau")
	ecrire("src/ajoute.py", "x")
	ecrire("profil_agent/Cookies", "apres")
	ecrire("mes notes.txt", "à moi")
	if err := restaurerProgrammeMAJ(programme, sauvegarde, true); err != nil {
		t.Fatal(err)
	}
	for rel, attendu := range map[string]string{"src/page.py": "ancien",
		"profil_agent/Cookies": "apres", "mes notes.txt": "à moi"} {
		if lu, _ := os.ReadFile(filepath.Join(programme, rel)); string(lu) != attendu {
			t.Fatalf("%s : %q", rel, lu)
		}
	}
	if _, err := os.Stat(filepath.Join(programme, "src/ajoute.py")); !os.IsNotExist(err) {
		t.Fatal("fichier de la nouvelle version gardé")
	}
}

func TestRepriseApresCoupureRemetAncienneMAJ(t *testing.T) {
	programme, local := t.TempDir(), t.TempDir()
	sauvegarde := filepath.Join(local, "version-precedente")
	if err := os.MkdirAll(sauvegarde, 0o755); err != nil {
		t.Fatal(err)
	}
	// L'installateur a déjà effacé MarexGen.exe quand le courant est coupé.
	if err := os.WriteFile(filepath.Join(sauvegarde, "MarexGen.exe"), []byte("ancien"), 0o755); err != nil {
		t.Fatal(err)
	}
	ouvert, retire := "", false
	err := appliquerMAJ(configApplicateurMAJ{dossierProgramme: programme, dossierLocal: local,
		version: "1.1.0", reprise: "installation"}, depsApplicateurMAJ{
		lancerAppli: func(chemin string) (processusMAJ, error) {
			ouvert = chemin
			return nil, errors.New("banc")
		},
		retirerReprise: func() { retire = true },
	})
	if err == nil || !retire || ouvert != filepath.Join(programme, "MarexGen.exe") {
		t.Fatalf("reprise : %v %v %q", err, retire, ouvert)
	}
	if lu, _ := os.ReadFile(ouvert); string(lu) != "ancien" {
		t.Fatalf("exe non remis : %q", lu)
	}
	if lireEtatMAJFichier(filepath.Join(local, "mise-a-jour.json")).MajEnCours != nil {
		t.Fatal("état bloqué")
	}
}

// Lot 19-6 : transition d'empreinte. Un PC d'avant a l'ancienne
// empreinte (avec chromium) : léger accepté si elle correspond au
// requirements.txt du PC et si Python n'a pas changé, complet sinon.
func TestAncienneEmpreinteAcceptee(t *testing.T) {
	dossier := t.TempDir()
	requirements := []byte("playwright==1.49.0\n")
	if err := os.WriteFile(filepath.Join(dossier, "requirements.txt"),
		requirements, 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(filepath.Join(dossier, "ms-playwright", "chromium-1148"),
		0o755); err != nil {
		t.Fatal(err)
	}
	ancienne := empreinteComposantsLourds(requirements, "chromium-1148")
	nouvelle := empreinteComposantsLourds(requirements, "")
	if ancienne == nouvelle {
		t.Fatal("les deux formules donnent la même empreinte")
	}
	// PC d'avant, Python inchangé : léger, pas de complet pour rien.
	if !ancienneEmpreinteAcceptee(dossier, ancienne, nouvelle) {
		t.Fatal("ancienne empreinte refusée alors que Python est inchangé")
	}
	// Requirements changé dans la nouvelle version : complet.
	autre := empreinteComposantsLourds([]byte("playwright==1.50.0\n"), "")
	if ancienneEmpreinteAcceptee(dossier, ancienne, autre) {
		t.Fatal("léger accepté alors que requirements a changé")
	}
	// Empreinte locale qui ne correspond pas au PC : complet.
	if ancienneEmpreinteAcceptee(dossier,
		empreinteComposantsLourds(requirements, "chromium-9999"), nouvelle) {
		t.Fatal("léger accepté avec un autre Chromium")
	}
	// Sans dossier chromium (retiré) : pas de preuve, complet.
	if err := os.RemoveAll(filepath.Join(dossier, "ms-playwright")); err != nil {
		t.Fatal(err)
	}
	if ancienneEmpreinteAcceptee(dossier, ancienne, nouvelle) {
		t.Fatal("léger accepté sans dossier chromium")
	}
	// Nouvelle empreinte déjà là : choixInstallateur inchangé.
	if nom, complet := choixInstallateur(nouvelle, nouvelle); complet ||
		nom != nomInstallateurLeg {
		t.Fatalf("nouvelle empreinte : %s complet=%v", nom, complet)
	}
}

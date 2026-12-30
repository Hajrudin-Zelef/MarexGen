package outils

// Lot 19-6 : applis choisies dans l'installateur, posées par Tools
// sans reposer la question. Faux paquets, faux serveur, aucune vraie
// installation ni vrai téléchargement.

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func ecrireChoix(t *testing.T, s *Service, contenu string) string {
	t.Helper()
	chemin := filepath.Join(filepath.Dir(s.EtatChemin), "choix-installation.json")
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(chemin, []byte(contenu), 0o644); err != nil {
		t.Fatal(err)
	}
	return chemin
}

func attenteLue(t *testing.T, chemin string) []string {
	t.Helper()
	choix, present, err := LireChoix(chemin)
	if err != nil || !present {
		t.Fatalf("choix relu : present=%v err=%v", present, err)
	}
	return choix.ApplisAInstaller
}

// --- sans licence : rien ne s'installe, l'attente reste ---

func TestChoixSansLicenceRien(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": "programme"},
	})
	chemin := ecrireChoix(t, service,
		`{"version":1,"profil":"complet","modules":{"documents":true},`+
			`"applis":["vlc"],"applis_a_installer":["vlc"],"dossier":"C:\\MarexGen"}`)
	service.RefusLicence = func() string { return "Il te faut une licence." }

	bilan := service.InstallerApplisChoisies()
	if bilan.Message != "Il te faut une licence." || len(bilan.Resultats) != 0 {
		t.Fatalf("sans licence : %+v", bilan)
	}
	if _, err := os.Stat(filepath.Join(service.Racine, "vlc", "vlc.exe")); !os.IsNotExist(err) {
		t.Fatal("vlc installée sans licence")
	}
	if attente := attenteLue(t, chemin); len(attente) != 1 || attente[0] != "vlc" {
		t.Fatalf("attente modifiée sans licence : %v", attente)
	}
}

// --- paquet collé (Tools complet, clé USB) : sans internet, champs gardés ---

func TestChoixPaquetColleSansInternet(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc":    {"vlc.exe": "programme-vlc"},
		"browse": {"browse.exe": "programme-browse"},
	})
	// Adresse injoignable : si le code cherchait internet, il échouerait.
	service.AdresseMAJ = "http://127.0.0.1:1/"
	chemin := ecrireChoix(t, service,
		`{"version":1,"profil":"personnaliser","modules":{"documents":true,"agenda":false},`+
			`"applis":["vlc","browse"],"applis_a_installer":["vlc","browse"],`+
			`"dossier":"C:\\MarexGen","champ_futur":{"x":1}}`)

	etat := service.EtatApplisChoisies()
	if !etat.Present || etat.Total != 2 || etat.Faites != 0 || len(etat.Restantes) != 2 {
		t.Fatalf("état avant : %+v", etat)
	}
	bilan := service.InstallerApplisChoisies()
	if bilan.Total != 2 || bilan.Faites != 2 || len(bilan.Restantes) != 0 {
		t.Fatalf("bilan : %+v", bilan)
	}
	for _, r := range bilan.Resultats {
		if !r.OK {
			t.Fatalf("résultat : %+v", r)
		}
	}
	if attente := attenteLue(t, chemin); len(attente) != 0 {
		t.Fatalf("attente pas vidée : %v", attente)
	}
	// Les autres champs, connu ou futur, sont recopiés tels quels.
	brut, err := os.ReadFile(chemin)
	if err != nil {
		t.Fatal(err)
	}
	for _, morceau := range []string{`"profil": "personnaliser"`, `"agenda": false`,
		`"dossier": "C:\\MarexGen"`, `"champ_futur"`, `"applis": [`} {
		if !strings.Contains(string(brut), morceau) {
			t.Fatalf("champ perdu %q dans %s", morceau, brut)
		}
	}
	// Deuxième passage : plus rien à faire, aucun résultat.
	if bilan = service.InstallerApplisChoisies(); len(bilan.Resultats) != 0 || bilan.Faites != 2 {
		t.Fatalf("second passage : %+v", bilan)
	}
}

// --- déjà sur le PC : ni réinstallée ni touchée ---

func TestChoixDejaSurPCIntouchee(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc":    {"vlc.exe": "programme-tools"},
		"mpc-hc": {"mpc-hc64.exe": "programme-mpc"},
	})
	chezLui := filepath.Join(t.TempDir(), "vlc.exe")
	if err := os.WriteFile(chezLui, []byte("sa-copie-a-lui"), 0o644); err != nil {
		t.Fatal(err)
	}
	service.Detecteur = detecteurDouble{"vlc": chezLui}
	chemin := ecrireChoix(t, service,
		`{"version":1,"profil":"complet","modules":{},`+
			`"applis":["vlc","mpc-hc"],"applis_a_installer":["vlc","mpc-hc"],"dossier":""}`)

	bilan := service.InstallerApplisChoisies()
	if bilan.Faites != 2 || len(bilan.Restantes) != 0 {
		t.Fatalf("bilan : %+v", bilan)
	}
	if bilan.Resultats[0].Etat != EtatDejaPC {
		t.Fatalf("vlc déjà là pas reconnue : %+v", bilan.Resultats[0])
	}
	if contenu, _ := os.ReadFile(chezLui); string(contenu) != "sa-copie-a-lui" {
		t.Fatal("copie de la personne touchée")
	}
	if _, err := os.Stat(filepath.Join(service.Racine, "vlc")); !os.IsNotExist(err) {
		t.Fatal("vlc réinstallée alors qu'elle était déjà là")
	}
	if attente := attenteLue(t, chemin); len(attente) != 0 {
		t.Fatalf("attente : %v", attente)
	}
}

// --- échec d'une appli (pas d'internet) : les autres continuent,
// elle reste « à installer », reprise au passage suivant ---

func TestChoixEchecPuisReprise(t *testing.T) {
	// vlc sans paquet collé et sans internet ; mpc-hc avec paquet.
	service, _ := serviceTest(t, map[string]contenuTest{
		"mpc-hc": {"mpc-hc64.exe": "programme-mpc"},
	})
	service.AdresseMAJ = "http://127.0.0.1:1/"
	chemin := ecrireChoix(t, service,
		`{"version":1,"profil":"complet","modules":{},`+
			`"applis":["vlc","mpc-hc"],"applis_a_installer":["vlc","mpc-hc"],"dossier":""}`)

	bilan := service.InstallerApplisChoisies()
	if bilan.Faites != 1 || len(bilan.Restantes) != 1 || bilan.Restantes[0] != "vlc" {
		t.Fatalf("bilan après échec : %+v", bilan)
	}
	if !strings.Contains(bilan.Resultats[0].Message, "reste à installer") {
		t.Fatalf("message hors ligne : %q", bilan.Resultats[0].Message)
	}
	if !bilan.Resultats[1].OK {
		t.Fatalf("mpc-hc arrêtée par l'échec de vlc : %+v", bilan.Resultats[1])
	}
	if attente := attenteLue(t, chemin); len(attente) != 1 || attente[0] != "vlc" {
		t.Fatalf("attente après échec : %v", attente)
	}
	etat := service.EtatApplisChoisies()
	if etat.Total != 2 || etat.Faites != 1 {
		t.Fatalf("état « 1 sur 2 » : %+v", etat)
	}

	// Reprise après fermeture : nouveau service, mêmes dossiers,
	// cette fois le paquet de vlc est là (clé USB retrouvée).
	reprise, _ := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": "programme-vlc"},
	})
	reprise.Racine = service.Racine
	reprise.EtatChemin = service.EtatChemin
	bilan = reprise.InstallerApplisChoisies()
	if bilan.Faites != 2 || len(bilan.Restantes) != 0 || len(bilan.Resultats) != 1 {
		t.Fatalf("reprise : %+v", bilan)
	}
	if attente := attenteLue(t, chemin); len(attente) != 0 {
		t.Fatalf("attente après reprise : %v", attente)
	}
}

// --- paquet absent : téléchargement signé sans reposer la question ---

func TestChoixTelechargementSigneSansConfirmation(t *testing.T) {
	publique, privee := cleTest(t)
	paquet := paquetVLC(t, "vlc-telecharge")
	manifeste := manifestePour("vlc", "2", paquet)
	brut, signature := signer(t, manifeste, privee)
	serveur := demarrerServeur(t, brut, signature,
		map[string][]byte{manifeste.Outils[0].Fichier: paquet})
	service := serviceMAJ(t, serveur, publique)
	chemin := ecrireChoix(t, service,
		`{"version":1,"profil":"complet","modules":{},`+
			`"applis":["vlc"],"applis_a_installer":["vlc"],"dossier":""}`)

	bilan := service.InstallerApplisChoisies()
	if bilan.Faites != 1 || len(bilan.Restantes) != 0 || !bilan.Resultats[0].OK {
		t.Fatalf("téléchargement choisi : %+v", bilan)
	}
	if serveur.paquetsDemandes.Load() != 1 {
		t.Fatalf("paquet demandé %d fois", serveur.paquetsDemandes.Load())
	}
	if attente := attenteLue(t, chemin); len(attente) != 0 {
		t.Fatalf("attente : %v", attente)
	}
}

// --- décochée : jamais désinstallée, sortie de l'attente ---

func TestChoixDecocheeJamaisDesinstallee(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc":    {"vlc.exe": "programme-vlc"},
		"mpc-hc": {"mpc-hc64.exe": "programme-mpc"},
	})
	// mpc-hc déjà installée par Tools, puis décochée : elle reste.
	if r := service.Installer("mpc-hc"); !r.OK {
		t.Fatalf("préparation : %+v", r)
	}
	chemin := ecrireChoix(t, service,
		`{"version":1,"profil":"personnaliser","modules":{},`+
			`"applis":["vlc"],"applis_a_installer":["vlc","mpc-hc"],"dossier":""}`)

	bilan := service.InstallerApplisChoisies()
	if bilan.Total != 1 || bilan.Faites != 1 || len(bilan.Resultats) != 1 {
		t.Fatalf("bilan : %+v", bilan)
	}
	if contenu, err := os.ReadFile(filepath.Join(service.Racine, "MPC-HC", "mpc-hc64.exe")); err != nil ||
		string(contenu) != "programme-mpc" {
		t.Fatalf("appli décochée touchée : %q, %v", contenu, err)
	}
	if attente := attenteLue(t, chemin); len(attente) != 0 {
		t.Fatalf("attente : %v", attente)
	}
}

// --- fichier absent, illisible, version inconnue, appli inconnue ---

func TestChoixFichierAbsentOuInconnu(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": "programme"},
	})
	if etat := service.EtatApplisChoisies(); etat.Present || etat.Total != 0 {
		t.Fatalf("absent : %+v", etat)
	}
	if bilan := service.InstallerApplisChoisies(); len(bilan.Resultats) != 0 {
		t.Fatalf("absent, résultats : %+v", bilan)
	}

	ecrireChoix(t, service, `{"version":99,"applis":["vlc"],"applis_a_installer":["vlc"]}`)
	if etat := service.EtatApplisChoisies(); etat.Present {
		t.Fatalf("version inconnue acceptée : %+v", etat)
	}
	if bilan := service.InstallerApplisChoisies(); len(bilan.Resultats) != 0 {
		t.Fatalf("version inconnue, résultats : %+v", bilan)
	}

	// Appli inconnue du catalogue : laissée en attente, l'autre avance.
	chemin := ecrireChoix(t, service,
		`{"version":1,"profil":"complet","modules":{},`+
			`"applis":["inconnue","vlc"],"applis_a_installer":["inconnue","vlc"],"dossier":""}`)
	bilan := service.InstallerApplisChoisies()
	if bilan.Faites != 1 || len(bilan.Restantes) != 1 || bilan.Restantes[0] != "inconnue" {
		t.Fatalf("inconnue : %+v", bilan)
	}
	if attente := attenteLue(t, chemin); len(attente) != 1 || attente[0] != "inconnue" {
		t.Fatalf("attente : %v", attente)
	}
}

package outils

import (
	"archive/tar"
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// --- fabrique de paquets de test ---

type contenuTest map[string]string // chemin dans l'archive -> contenu

func fabriquerPaquet(t *testing.T, contenu contenuTest) string {
	t.Helper()
	var tampon bytes.Buffer
	encodeur, err := NouveauCompresseur(&tampon)
	if err != nil {
		t.Fatal(err)
	}
	tw := tar.NewWriter(encodeur)
	for nom, texte := range contenu {
		if err := tw.WriteHeader(&tar.Header{
			Name: nom, Mode: 0o644, Size: int64(len(texte)),
			ModTime: time.Unix(0, 0), Typeflag: tar.TypeReg,
		}); err != nil {
			t.Fatal(err)
		}
		if _, err := tw.Write([]byte(texte)); err != nil {
			t.Fatal(err)
		}
	}
	if err := tw.Close(); err != nil {
		t.Fatal(err)
	}
	if err := encodeur.Close(); err != nil {
		t.Fatal(err)
	}
	chemin := filepath.Join(t.TempDir(), "paquet.tar.zst")
	if err := os.WriteFile(chemin, tampon.Bytes(), 0o644); err != nil {
		t.Fatal(err)
	}
	return chemin
}

// catalogueTest : deux outils cochés, un non coché, empreintes connues.
func catalogueTest() []Outil {
	empreinte := func(s string) string {
		h := sha256.Sum256([]byte(s))
		return hex.EncodeToString(h[:])
	}
	return []Outil{
		{ID: "vlc", Nom: "VLC", Version: "1", Adresse: "https://example.invalid/vlc.zip",
			SHA256: empreinte("source-vlc"), Licence: "GPLv2", Programme: "vlc.exe",
			Dossier: "vlc", Coche: true, Usage: "Lit tes vidéos.", Place: 10},
		{ID: "browse", Nom: "Browse", Version: "1", Adresse: "https://example.invalid/browse.tgz",
			SHA256: empreinte("source-browse"), Licence: "MIT", Programme: "browse.exe",
			Dossier: "Browse", Coche: true, Usage: "Lit des pages.", Place: 10},
		{ID: "mpc-hc", Nom: "MPC-HC", Version: "1", Adresse: "https://example.invalid/mpc.zip",
			SHA256: empreinte("source-mpc"), Licence: "GPLv3", Programme: "mpc-hc64.exe",
			Dossier: "MPC-HC", Coche: false, Usage: "Lit tes vidéos.", Place: 10},
	}
}

// serviceTest : service complet sur dossiers provisoires, paquets collés à
// un faux exe, lanceur et détecteur doubles.
func serviceTest(t *testing.T, paquets map[string]contenuTest) (*Service, string) {
	t.Helper()
	catalogue := catalogueTest()
	dossier := t.TempDir()
	exe := filepath.Join(dossier, "MarexGen-Tools.exe")
	if err := os.WriteFile(exe, []byte("FAUX-EXE"), 0o644); err != nil {
		t.Fatal(err)
	}
	var aColler []PaquetAColler
	for _, o := range catalogue {
		contenu, ok := paquets[o.ID]
		if !ok {
			continue
		}
		aColler = append(aColler, PaquetAColler{
			ID: o.ID, Version: o.Version, SHA256Source: o.SHA256,
			Chemin: fabriquerPaquet(t, contenu),
		})
	}
	if _, err := CollerPaquets(exe, exe, aColler); err != nil {
		t.Fatal(err)
	}
	source, err := OuvrirPaquets(exe)
	if err != nil {
		t.Fatal(err)
	}
	racine := filepath.Join(dossier, "Outils")
	service := &Service{
		Catalogue:  catalogue,
		Racine:     racine,
		EtatChemin: filepath.Join(dossier, "MarexGen", "outils.json"),
		Paquets:    source,
		PlaceLibre: func(string) (uint64, error) { return 1 << 40, nil },
		Lanceur:    &lanceurDouble{},
		Detecteur:  detecteurDouble{},
	}
	return service, exe
}

type lanceurDouble struct {
	appels [][]string
	erreur error
}

func (l *lanceurDouble) Lancer(chemin string, args ...string) error {
	l.appels = append(l.appels, append([]string{chemin}, args...))
	return l.erreur
}

type detecteurDouble map[string]string

func (d detecteurDouble) Chercher(o Outil) (string, bool) {
	chemin, ok := d[o.ID]
	return chemin, ok
}

// --- aller-retour compression + lecture des paquets collés ---

func TestAllerRetourPaquetsColles(t *testing.T) {
	service, exe := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": "programme", "LICENCE.txt": "GPLv2"},
	})
	// Relançable : recoller sur le résultat ne duplique rien.
	source, err := OuvrirPaquets(exe)
	if err != nil {
		t.Fatal(err)
	}
	if len(source.Index.Paquets) != 1 {
		t.Fatalf("paquets : %d", len(source.Index.Paquets))
	}
	entree, ok := source.Entree("vlc")
	if !ok {
		t.Fatal("entrée vlc absente")
	}
	if err := VerifierPaquet(source, entree); err != nil {
		t.Fatal(err)
	}
	resultat := service.Installer("vlc")
	if !resultat.OK || resultat.Etat != EtatPret {
		t.Fatalf("installation : %+v", resultat)
	}
	programme := filepath.Join(service.Racine, "vlc", "vlc.exe")
	if contenu, err := os.ReadFile(programme); err != nil || string(contenu) != "programme" {
		t.Fatalf("programme installé : %q, %v", contenu, err)
	}
	etat, err := LireEtat(service.EtatChemin)
	if err != nil {
		t.Fatal(err)
	}
	entreeEtat := etat.Outils["vlc"]
	if entreeEtat.Chemin != programme || entreeEtat.Origine != OrigineTools || entreeEtat.Date == "" {
		t.Fatalf("état : %+v", entreeEtat)
	}
	// Recoller puis relire : toujours un seul paquet.
	paquet := fabriquerPaquet(t, contenuTest{"vlc.exe": "programme"})
	o, _ := Trouver(service.Catalogue, "vlc")
	if _, err := CollerPaquets(exe, exe, []PaquetAColler{
		{ID: "vlc", Version: o.Version, SHA256Source: o.SHA256, Chemin: paquet},
	}); err != nil {
		t.Fatal(err)
	}
	source, err = OuvrirPaquets(exe)
	if err != nil || len(source.Index.Paquets) != 1 {
		t.Fatalf("après recollage : %v, %d paquets", err, len(source.Index.Paquets))
	}
}

// --- paquet modifié refusé, rien écrit ---

func TestPaquetModifieRefuse(t *testing.T) {
	service, exe := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": "programme"},
	})
	// Un octet retourné dans le paquet collé.
	brut, err := os.ReadFile(exe)
	if err != nil {
		t.Fatal(err)
	}
	source, _ := OuvrirPaquets(exe)
	entree, _ := source.Entree("vlc")
	brut[entree.Debut+2] ^= 0xFF
	if err := os.WriteFile(exe, brut, 0o644); err != nil {
		t.Fatal(err)
	}
	source, err = OuvrirPaquets(exe)
	if err != nil {
		t.Fatal(err)
	}
	service.Paquets = source
	resultat := service.Installer("vlc")
	if resultat.OK {
		t.Fatalf("paquet modifié accepté : %+v", resultat)
	}
	if _, err := os.Stat(filepath.Join(service.Racine, "vlc")); !os.IsNotExist(err) {
		t.Fatal("quelque chose a été écrit malgré l'empreinte différente")
	}
}

// --- chemins dangereux refusés ---

func TestCheminsDangereuxRefuses(t *testing.T) {
	for _, nom := range []string{"../evil.exe", "a/../../evil.exe", "/etc/passwd",
		`C:\Windows\evil.exe`, `a\evil.exe`, ".."} {
		if _, err := CheminSur(nom); err == nil {
			t.Errorf("chemin accepté : %q", nom)
		}
	}
	// Lien symbolique et lien dur dans le tar : refusés à l'extraction.
	for _, typeflag := range []byte{tar.TypeSymlink, tar.TypeLink} {
		var tampon bytes.Buffer
		tw := tar.NewWriter(&tampon)
		tw.WriteHeader(&tar.Header{Name: "lien", Typeflag: typeflag, Linkname: "/etc/passwd"})
		tw.Close()
		if err := ExtraireTar(&tampon, t.TempDir()); err == nil {
			t.Errorf("lien accepté (type %c)", typeflag)
		}
	}
	// .. dans le tar : refusé, rien hors du dossier.
	var tampon bytes.Buffer
	tw := tar.NewWriter(&tampon)
	tw.WriteHeader(&tar.Header{Name: "../dehors.txt", Mode: 0o644, Size: 1, Typeflag: tar.TypeReg})
	tw.Write([]byte("x"))
	tw.Close()
	dossier := t.TempDir()
	if err := ExtraireTar(&tampon, dossier); err == nil {
		t.Fatal(".. accepté dans le tar")
	}
	if _, err := os.Stat(filepath.Join(filepath.Dir(dossier), "dehors.txt")); !os.IsNotExist(err) {
		t.Fatal("fichier écrit hors du dossier")
	}
}

// --- arrêt au milieu sans reste ---

type lecteurCoupe struct {
	r     io.ReadCloser
	reste int64
}

func (l *lecteurCoupe) Read(b []byte) (int, error) {
	if l.reste <= 0 {
		return 0, errors.New("arrêt simulé")
	}
	if int64(len(b)) > l.reste {
		b = b[:l.reste]
	}
	n, err := l.r.Read(b)
	l.reste -= int64(n)
	return n, err
}
func (l *lecteurCoupe) Close() error { return l.r.Close() }

func TestArretAuMilieuSansReste(t *testing.T) {
	gros := strings.Repeat("abcd", 100000)
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": gros, "donnees.bin": gros},
	})
	// La vérification d'empreinte passerait d'abord : on simule l'arrêt
	// pendant l'extraction en coupant la seconde lecture seulement.
	entree, _ := service.Paquets.Entree("vlc")
	service.Paquets = &sourceDeuxLectures{SourcePaquets: service.Paquets, entree: entree}
	resultat := service.Installer("vlc")
	if resultat.OK {
		t.Fatalf("installation coupée annoncée réussie : %+v", resultat)
	}
	entrees, _ := os.ReadDir(service.Racine)
	for _, e := range entrees {
		t.Errorf("reste après arrêt : %s", e.Name())
	}
	if _, err := os.Stat(service.EtatChemin); !os.IsNotExist(err) {
		t.Error("état écrit malgré l'arrêt")
	}
}

type sourceDeuxLectures struct {
	SourcePaquets
	entree   EntreeIndex
	lectures int
}

func (s *sourceDeuxLectures) Ouvrir(e EntreeIndex) (io.ReadCloser, error) {
	s.lectures++
	if s.lectures == 1 {
		return s.SourcePaquets.Ouvrir(e) // empreinte : entière
	}
	r, err := s.SourcePaquets.Ouvrir(e)
	if err != nil {
		return nil, err
	}
	return &lecteurCoupe{r: r, reste: e.Taille / 2}, nil
}

// --- suppression limitée à ce qui a été installé ---

func TestSuppressionLimitee(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": "programme"},
	})
	// Jamais installé : refusé.
	if r := service.Supprimer("vlc"); r.OK {
		t.Fatal("suppression d'un outil jamais installé")
	}
	if r := service.Installer("vlc"); !r.OK {
		t.Fatalf("installation : %+v", r)
	}
	// État trafiqué vers un dossier hors racine : refusé, dossier intact.
	dehors := t.TempDir()
	programmeDehors := filepath.Join(dehors, "vlc.exe")
	os.WriteFile(programmeDehors, []byte("x"), 0o644)
	etat, _ := LireEtat(service.EtatChemin)
	entree := etat.Outils["vlc"]
	entree.Chemin = programmeDehors
	etat.Outils["vlc"] = entree
	EcrireEtat(service.EtatChemin, etat)
	if r := service.Supprimer("vlc"); r.OK {
		t.Fatal("suppression hors racine acceptée")
	}
	if _, err := os.Stat(programmeDehors); err != nil {
		t.Fatal("dossier hors racine touché")
	}
	// Origine copie : refusé aussi.
	entree.Chemin = filepath.Join(service.Racine, "vlc", "vlc.exe")
	entree.Origine = OrigineCopie
	etat.Outils["vlc"] = entree
	EcrireEtat(service.EtatChemin, etat)
	if r := service.Supprimer("vlc"); r.OK {
		t.Fatal("suppression d'une copie acceptée")
	}
	// Origine tools, sous la racine : supprimé, état nettoyé.
	entree.Origine = OrigineTools
	etat.Outils["vlc"] = entree
	EcrireEtat(service.EtatChemin, etat)
	if r := service.Supprimer("vlc"); !r.OK {
		t.Fatalf("suppression légitime refusée : %+v", r)
	}
	if _, err := os.Stat(filepath.Join(service.Racine, "vlc")); !os.IsNotExist(err) {
		t.Fatal("dossier toujours là après suppression")
	}
	etat, _ = LireEtat(service.EtatChemin)
	if _, ok := etat.Outils["vlc"]; ok {
		t.Fatal("état non nettoyé")
	}
}

// --- déjà présent respecté, copie choisie jamais déplacée ---

func TestDejaPresentEtCopie(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": "programme"},
	})
	ailleurs := t.TempDir()
	programme := filepath.Join(ailleurs, "vlc.exe")
	os.WriteFile(programme, []byte("deja la"), 0o644)
	service.Detecteur = detecteurDouble{"vlc": programme}
	vues := service.Vues()
	if vues[0].Etat != EtatDejaPC || vues[0].Supprimable {
		t.Fatalf("vue déjà présent : %+v", vues[0])
	}
	// Tout installer le laisse tranquille.
	resultats := service.ToutInstaller()
	for _, r := range resultats {
		if r.ID == "vlc" && r.Etat != EtatDejaPC {
			t.Fatalf("tout installer a touché l'outil déjà présent : %+v", r)
		}
	}
	if _, err := os.Stat(filepath.Join(service.Racine, "vlc")); !os.IsNotExist(err) {
		t.Fatal("copie installée par-dessus un outil déjà présent")
	}
	// Utiliser ma copie : enregistrée, jamais déplacée, non supprimable.
	if r := service.UtiliserCopie("vlc", ailleurs); !r.OK || r.Etat != EtatCopie {
		t.Fatalf("copie : %+v", r)
	}
	if r := service.Supprimer("vlc"); r.OK {
		t.Fatal("copie supprimable")
	}
	if _, err := os.Stat(programme); err != nil {
		t.Fatal("copie déplacée ou effacée")
	}
	// Dossier sans le programme : refusé simplement.
	if r := service.UtiliserCopie("vlc", t.TempDir()); r.OK {
		t.Fatal("copie sans programme acceptée")
	}
}

// --- dossier inconnu à la place : on n'y touche pas ---

func TestDossierInconnuRespecte(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": "programme"},
	})
	inconnu := filepath.Join(service.Racine, "vlc")
	os.MkdirAll(inconnu, 0o755)
	os.WriteFile(filepath.Join(inconnu, "a-moi.txt"), []byte("perso"), 0o644)
	if r := service.Installer("vlc"); r.OK {
		t.Fatalf("installation par-dessus un dossier inconnu : %+v", r)
	}
	if contenu, _ := os.ReadFile(filepath.Join(inconnu, "a-moi.txt")); string(contenu) != "perso" {
		t.Fatal("dossier inconnu touché")
	}
}

// --- mise à jour : réglages gardés ---

func TestMiseAJourReglagesGardes(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": "v1", "vieux.dll": "v1"},
	})
	if r := service.Installer("vlc"); !r.OK {
		t.Fatalf("installation : %+v", r)
	}
	reglage := filepath.Join(service.Racine, "vlc", "mes-reglages.ini")
	vieux := filepath.Join(service.Racine, "vlc", "vieux.dll")
	os.WriteFile(reglage, []byte("volume=3"), 0o644)
	// Nouvelle version du paquet.
	o, _ := Trouver(service.Catalogue, "vlc")
	exe := filepath.Join(t.TempDir(), "exe")
	os.WriteFile(exe, []byte("FAUX"), 0o644)
	CollerPaquets(exe, exe, []PaquetAColler{
		{ID: "vlc", Version: o.Version, SHA256Source: o.SHA256,
			Chemin: fabriquerPaquet(t, contenuTest{"vlc.exe": "v2-plus-long"})},
	})
	source, err := OuvrirPaquets(exe)
	if err != nil {
		t.Fatal(err)
	}
	service.Paquets = source
	if r := service.Installer("vlc"); !r.OK {
		t.Fatalf("mise à jour : %+v", r)
	}
	if contenu, _ := os.ReadFile(filepath.Join(service.Racine, "vlc", "vlc.exe")); string(contenu) != "v2-plus-long" {
		t.Fatalf("programme non mis à jour : %q", contenu)
	}
	if contenu, _ := os.ReadFile(reglage); string(contenu) != "volume=3" {
		t.Fatalf("réglages perdus : %q", contenu)
	}
	if _, err := os.Stat(vieux); err == nil {
		t.Fatal("fichier de l'ancienne version gardé")
	}
}

// --- Browse : liaison préparée, sortie jamais journalisée, à relier ---

func TestBrowseARelier(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"browse": {"bin/browse.exe": "programme"},
	})
	maison := t.TempDir()
	t.Setenv("USERPROFILE", maison)
	service.Catalogue[1].Dossier = ""
	service.Catalogue[1].Emplacement = `%USERPROFILE%\.local\bin\browse.exe`
	cible := filepath.Join(maison, ".local", "bin", "browse.exe")
	var journal []string
	service.Journal = func(ligne string) { journal = append(journal, ligne) }
	lanceur := &lanceurDouble{erreur: errors.New("code secret dans la sortie")}
	service.Lanceur = lanceur
	if r := service.Installer("browse"); !r.OK || r.Etat != EtatARelier {
		t.Fatalf("browse : %+v", r)
	}
	if contenu, _ := os.ReadFile(cible); string(contenu) != "programme" {
		t.Fatalf("browse mal rangé : %q", contenu)
	}
	if restes, _ := os.ReadDir(filepath.Dir(cible)); len(restes) != 1 {
		t.Fatalf("restes : %v", restes)
	}
	// Pas relié : reste à relier, même après réouverture (état sur disque).
	if service.Relier("browse") || service.Vues()[1].Etat != EtatARelier {
		t.Fatalf("relié à tort : %+v", service.Vues()[1])
	}
	if got := strings.Join(lanceur.appels[0], " "); got != cible+" install --agent none --no-modify-path --wait-seconds 180" {
		t.Fatalf("commande browse : %v", got)
	}
	for _, ligne := range journal {
		if strings.Contains(ligne, "secret") {
			t.Fatalf("sortie de browse journalisée : %q", ligne)
		}
	}
	lanceur.erreur = nil
	if !service.Relier("browse") || service.Vues()[1].Etat != EtatPret {
		t.Fatalf("pas relié : %+v", service.Vues()[1])
	}
}

// --- Hex : option silencieuse, commande stable, fenêtre ouverte une fois ---

func TestHexSilencieux(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{"vlc": {"hex-setup.exe": "source-vlc"}})
	base := t.TempDir()
	commande := filepath.Join(base, "bin", "hex.com")
	fenetre := filepath.Join(base, "versions", "3.9.1", "hex.exe")
	for chemin, contenu := range map[string]string{commande: "c", fenetre: "f", filepath.Join(base, "current-version"): "3.9.1\n"} {
		os.MkdirAll(filepath.Dir(chemin), 0o755)
		os.WriteFile(chemin, []byte(contenu), 0o755)
	}
	service.Catalogue[0].Installateur = true
	service.Catalogue[0].Programme = "hex.com"
	service.Detecteur = detecteurDouble{"vlc": commande}
	lanceur := &lanceurDouble{}
	service.Lanceur = lanceur
	var ouvert string
	service.Ouvrir = func(chemin string, _ ...string) error { ouvert = chemin; return nil }
	if r := service.Installer("vlc"); !r.OK || r.Etat != EtatPret {
		t.Fatalf("hex : %+v", r)
	}
	if got := strings.Join(lanceur.appels[0][1:], " "); got != "/SILENT /SP- /NORESTART" {
		t.Fatalf("options : %q", got)
	}
	if ouvert != fenetre || mustEtat(service).Outils["vlc"].Chemin != commande {
		t.Fatalf("ouvert %q, état %+v", ouvert, mustEtat(service))
	}
}

func TestLicencesCompletes(t *testing.T) {
	brut, err := os.ReadFile("../../outils.json")
	if err != nil {
		t.Fatal(err)
	}
	catalogue, err := ChargerCatalogue(brut)
	if err != nil {
		t.Fatal(err)
	}
	for _, o := range catalogue {
		if len(TexteLicence(o)) < 1300 {
			t.Errorf("%s : texte de licence absent", o.Nom)
		}
	}
}

// --- tout installer : un échec n'arrête pas les autres ---

func TestToutInstallerEchecIsole(t *testing.T) {
	// vlc sans paquet (échec), browse avec paquet (réussite), mpc non coché.
	service, _ := serviceTest(t, map[string]contenuTest{
		"browse": {"browse.exe": "programme"},
	})
	resultats := service.ToutInstaller()
	if len(resultats) != 2 {
		t.Fatalf("résultats : %+v", resultats)
	}
	if resultats[0].OK {
		t.Fatal("vlc sans paquet annoncé installé")
	}
	if !resultats[1].OK {
		t.Fatalf("browse arrêté par l'échec de vlc : %+v", resultats[1])
	}
}

// --- place libre insuffisante : rien écrit ---

func TestPlaceInsuffisante(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": "programme"},
	})
	service.PlaceLibre = func(string) (uint64, error) { return 1, nil }
	if r := service.Installer("vlc"); r.OK {
		t.Fatal("installation sans place acceptée")
	}
	if _, err := os.Stat(filepath.Join(service.Racine, "vlc")); !os.IsNotExist(err) {
		t.Fatal("quelque chose écrit sans place")
	}
}

// --- état atomique et catalogue réel ---

func TestEtatAtomiqueEtCatalogue(t *testing.T) {
	chemin := filepath.Join(t.TempDir(), "sous", "outils.json")
	etat := Etat{Outils: map[string]EntreeEtat{
		"vlc": {Chemin: "/tmp/vlc.exe", Version: "1", Origine: OrigineTools, Date: "2026-12-28T00:00:00Z"},
	}}
	if err := EcrireEtat(chemin, etat); err != nil {
		t.Fatal(err)
	}
	relu, err := LireEtat(chemin)
	if err != nil || relu.Outils["vlc"].Chemin != "/tmp/vlc.exe" {
		t.Fatalf("état relu : %+v, %v", relu, err)
	}
	entrees, _ := os.ReadDir(filepath.Dir(chemin))
	if len(entrees) != 1 {
		t.Fatalf("fichiers provisoires restants : %v", entrees)
	}
	// Le vrai catalogue : 9 outils, 5 cochés, empreintes et adresses présentes.
	brut, err := os.ReadFile(filepath.Join("..", "..", "outils.json"))
	if err != nil {
		t.Fatal(err)
	}
	catalogue, err := ChargerCatalogue(brut)
	if err != nil {
		t.Fatal(err)
	}
	if len(catalogue) != 9 {
		t.Fatalf("catalogue : %d outils", len(catalogue))
	}
	coches := 0
	for _, o := range catalogue {
		if o.Coche {
			coches++
		}
		if o.Licence == "" || o.Usage == "" || o.Place <= 0 {
			t.Errorf("outil incomplet : %+v", o)
		}
		if strings.HasPrefix(o.Licence, "GPL") && o.Source == "" {
			t.Errorf("GPL sans adresse source : %s", o.Nom)
		}
	}
	if coches != 5 {
		t.Fatalf("cochés : %d", coches)
	}
}

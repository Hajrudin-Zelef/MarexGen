package outils

import (
	"archive/tar"
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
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
			SHA256: empreinte("source-vlc"), Licence: "GPLv2", Editeur: "VideoLAN",
			Source: "https://example.invalid/vlc-source", EnClair: "Gratuit.", Programme: "vlc.exe",
			Dossier: "vlc", Coche: true, Usage: "Lit tes vidéos.", Place: 10},
		{ID: "browse", Nom: "Browse", Version: "1", Adresse: "https://example.invalid/browse.tgz",
			SHA256: empreinte("source-browse"), Licence: "MIT", Editeur: "opencode",
			EnClair: "Gratuit.", Programme: "browse.exe",
			Dossier: "Browse", Coche: true, Usage: "Lit des pages.", Place: 10},
		{ID: "mpc-hc", Nom: "MPC-HC", Version: "1", Adresse: "https://example.invalid/mpc.zip",
			SHA256: empreinte("source-mpc"), Licence: "GPLv3", Editeur: "Les auteurs de MPC-HC",
			Source: "https://example.invalid/mpc-source", EnClair: "Gratuit.", Programme: "mpc-hc64.exe",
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
	// Défaut 19-2b : ni version ni taille du paquet dans ce cas seulement.
	if vues[0].Version != "" || vues[0].Place != 0 {
		t.Fatalf("déjà présent avec version/taille du paquet : %+v", vues[0])
	}
	if vues[1].Version == "" || vues[1].Place == 0 {
		t.Fatalf("outil non installé sans version/taille : %+v", vues[1])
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
	if vue := service.Vues()[0]; vue.Version == "" || vue.Place == 0 {
		t.Fatalf("copie sans version/taille : %+v", vue)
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
	if remarque := service.Vues()[1].Remarque; strings.Contains(remarque, "relier") {
		t.Fatalf("remarque de liaison encore là une fois relié : %q", remarque)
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
	if len(catalogue) != 9 {
		t.Fatalf("catalogue : %d outils", len(catalogue))
	}
	for _, o := range catalogue {
		// Texte officiel complet, tel quel, dans le texte rendu.
		officiel, err := licences.ReadFile("licences/" + o.ID + ".txt")
		if err != nil {
			t.Errorf("%s : texte officiel absent : %v", o.Nom, err)
			continue
		}
		if !strings.Contains(TexteLicence(o), string(officiel)) {
			t.Errorf("%s : texte officiel incomplet ou modifié", o.Nom)
		}
		if strings.TrimSpace(o.Editeur) == "" || strings.TrimSpace(o.EnClair) == "" {
			t.Errorf("%s : éditeur ou résumé « en clair » manquant", o.Nom)
		}
		if strings.HasPrefix(o.Licence, "GPL") && o.Source == "" {
			t.Errorf("%s : GPL sans adresse du code source", o.Nom)
		}
	}
}

// --- catalogue : éditeur et résumé de licence obligatoires ---

func TestCatalogueExigeEditeurEtEnClair(t *testing.T) {
	for _, champ := range []string{"editeur", "en_clair"} {
		catalogue := catalogueTest()
		if champ == "editeur" {
			catalogue[0].Editeur = "  "
		} else {
			catalogue[0].EnClair = ""
		}
		brut, err := json.Marshal(catalogueJSON{Outils: catalogue})
		if err != nil {
			t.Fatal(err)
		}
		if _, err := ChargerCatalogue(brut); err == nil {
			t.Errorf("catalogue accepté sans %s", champ)
		}
	}
	brut, err := json.Marshal(catalogueJSON{Outils: catalogueTest()})
	if err != nil {
		t.Fatal(err)
	}
	if _, err := ChargerCatalogue(brut); err != nil {
		t.Fatalf("catalogue complet refusé : %v", err)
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

// --- progression par étape (lot 19-2b) ---

type evenementTest struct {
	id       string
	pourcent int
	etape    string
}

func capterProgression(service *Service) *[]evenementTest {
	evenements := &[]evenementTest{}
	service.Progression = func(id string, pourcent int, etape string) {
		*evenements = append(*evenements, evenementTest{id, pourcent, etape})
	}
	return evenements
}

// verifierOrdreEtapes : les étapes ne reviennent jamais en arrière, les
// pourcentages sont réels (0 à 100) ou inconnus (-1), jamais inventés.
func verifierOrdreEtapes(t *testing.T, evenements []evenementTest) {
	t.Helper()
	rang := map[string]int{EtapeVerification: 0, EtapeInstallation: 1, EtapeControle: 2, EtapePret: 3}
	dernier := -1
	for _, e := range evenements {
		if e.pourcent < PourcentInconnu || e.pourcent > 100 {
			t.Fatalf("pourcentage hors limites : %+v", e)
		}
		r, ok := rang[e.etape]
		if !ok {
			t.Fatalf("étape inconnue : %+v", e)
		}
		if r < dernier {
			t.Fatalf("étapes dans le désordre : %+v", evenements)
		}
		dernier = r
	}
}

func TestProgressionEtapesDossier(t *testing.T) {
	gros := strings.Repeat("abcd", 100000)
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": gros, "donnees.bin": gros},
	})
	evenements := capterProgression(service)
	if r := service.Installer("vlc"); !r.OK {
		t.Fatalf("installation : %+v", r)
	}
	ev := *evenements
	verifierOrdreEtapes(t, ev)
	if len(ev) == 0 || ev[0] != (evenementTest{"vlc", PourcentInconnu, EtapeVerification}) {
		t.Fatalf("début de progression : %+v", ev)
	}
	// Pourcentage réel pendant la lecture du paquet (vérification), puis
	// pendant l'extraction (installation) ; contrôle sans chiffre.
	vu := map[string]bool{}
	for _, e := range ev {
		switch e.etape {
		case EtapeVerification, EtapeInstallation:
			if e.pourcent >= 0 {
				vu[e.etape] = true
			}
		case EtapeControle:
			if e.pourcent != PourcentInconnu {
				t.Fatalf("contrôle avec pourcentage inventé : %+v", e)
			}
			vu[e.etape] = true
		}
	}
	for _, etape := range []string{EtapeVerification, EtapeInstallation, EtapeControle} {
		if !vu[etape] {
			t.Fatalf("étape %s absente ou sans pourcentage réel : %+v", etape, ev)
		}
	}
	if dernier := ev[len(ev)-1]; dernier != (evenementTest{"vlc", 100, EtapePret}) {
		t.Fatalf("fin de progression : %+v", ev)
	}
}

type lanceurFonction func(chemin string, args ...string) error

func (f lanceurFonction) Lancer(chemin string, args ...string) error { return f(chemin, args...) }

func TestProgressionHexInconnue(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{"vlc": {"hex-setup.exe": "source-vlc"}})
	base := t.TempDir()
	commande := filepath.Join(base, "bin", "hex.com")
	os.MkdirAll(filepath.Dir(commande), 0o755)
	os.WriteFile(commande, []byte("c"), 0o755)
	service.Catalogue[0].Installateur = true
	service.Catalogue[0].Programme = "hex.com"
	service.Detecteur = detecteurDouble{"vlc": commande}
	evenements := capterProgression(service)
	// Pendant l'installateur : étape installation, pourcentage inconnu.
	service.Lanceur = lanceurFonction(func(string, ...string) error {
		ev := *evenements
		if len(ev) == 0 || ev[len(ev)-1] != (evenementTest{"vlc", PourcentInconnu, EtapeInstallation}) {
			t.Errorf("progression pendant l'installateur : %+v", ev)
		}
		return nil
	})
	if r := service.Installer("vlc"); !r.OK || r.Etat != EtatPret {
		t.Fatalf("hex : %+v", r)
	}
	ev := *evenements
	verifierOrdreEtapes(t, ev)
	controle := false
	for _, e := range ev {
		if e.etape == EtapeControle && e.pourcent == PourcentInconnu {
			controle = true
		}
	}
	if !controle {
		t.Fatalf("contrôle sans chiffre absent : %+v", ev)
	}
	if dernier := ev[len(ev)-1]; dernier != (evenementTest{"vlc", 100, EtapePret}) {
		t.Fatalf("fin de progression : %+v", ev)
	}
}

func TestProgressionEchecEfface(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": "programme"},
	})
	service.PlaceLibre = func(string) (uint64, error) { return 1, nil }
	evenements := capterProgression(service)
	if r := service.Installer("vlc"); r.OK {
		t.Fatalf("installation sans place acceptée : %+v", r)
	}
	ev := *evenements
	if len(ev) < 2 || ev[0].etape != EtapeVerification {
		t.Fatalf("vérification absente : %+v", ev)
	}
	if dernier := ev[len(ev)-1]; dernier != (evenementTest{"vlc", PourcentInconnu, ""}) {
		t.Fatalf("barre non effacée après échec : %+v", ev)
	}
}

// --- défaut 19-2b n°1 : Browse relié, remarque partie, même au redémarrage ---

func TestBrowseRelieRemarquePartie(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"browse": {"bin/browse.exe": "programme"},
	})
	maison := t.TempDir()
	t.Setenv("USERPROFILE", maison)
	service.Catalogue[1].Dossier = ""
	service.Catalogue[1].Emplacement = `%USERPROFILE%\.local\bin\browse.exe`
	service.Catalogue[1].Remarque = "Après l'installation, il reste à le relier à ton navigateur."
	r := service.Installer("browse")
	// Message d'installation à relier inchangé, remarque gardée tant que
	// ce n'est pas relié.
	if !r.OK || r.Etat != EtatARelier ||
		r.Message != "Browse est installé. Il reste à le relier à ton navigateur." {
		t.Fatalf("browse à relier : %+v", r)
	}
	if vue := service.Vues()[1]; vue.Etat != EtatARelier || !strings.Contains(vue.Remarque, "relier") {
		t.Fatalf("vue à relier : %+v", vue)
	}
	service.ConfirmerLiaison("browse")
	if vue := service.Vues()[1]; vue.Etat != EtatPret || vue.Remarque != "" {
		t.Fatalf("vue reliée : %+v", vue)
	}
	// Redémarrage : même état sur disque, remarque toujours partie.
	redemarre := &Service{
		Catalogue: service.Catalogue, Racine: service.Racine,
		EtatChemin: service.EtatChemin, Detecteur: detecteurDouble{},
	}
	if vue := redemarre.Vues()[1]; vue.Etat != EtatPret || vue.Remarque != "" {
		t.Fatalf("vue reliée après redémarrage : %+v", vue)
	}
}

// Lot 19-3 : sans licence valable, Installer et Tout installer sont
// refusés côté Go ; supprimer et ouvrir restent possibles (licence
// finie comprise), les outils déjà installés ne sont jamais touchés.
func TestLicenceRefuseInstaller(t *testing.T) {
	service, _ := serviceTest(t, map[string]contenuTest{
		"vlc": {"vlc.exe": "programme"},
	})
	service.RefusLicence = func() string {
		return "Ta licence est finie depuis le 01/01/2026. Tes documents sont toujours là."
	}
	if r := service.Installer("vlc"); r.OK ||
		!strings.Contains(r.Message, "finie") {
		t.Fatalf("installer sans licence : %+v", r)
	}
	for _, r := range service.ToutInstaller() {
		if r.ID == "vlc" && r.OK {
			t.Fatalf("tout installer sans licence : %+v", r)
		}
	}
	if r := service.UtiliserCopie("vlc", service.Racine); r.OK {
		t.Fatalf("utiliser ma copie sans licence : %+v", r)
	}
	// Licence arrivée : l'installation repart sans relancer.
	service.RefusLicence = func() string { return "" }
	if r := service.Installer("vlc"); !r.OK {
		t.Fatalf("installation après licence : %+v", r)
	}
	// Finie de nouveau : supprimer reste possible.
	service.RefusLicence = func() string { return "licence finie" }
	if r := service.Supprimer("vlc"); !r.OK {
		t.Fatalf("suppression licence finie : %+v", r)
	}
}

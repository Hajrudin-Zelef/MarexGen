package fichiers

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"testing"
)

func ecrire(t *testing.T, chemin string, donnees []byte) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(chemin, donnees, 0o600); err != nil {
		t.Fatal(err)
	}
}

func TestCheminsRefusesAvantAccesDisque(t *testing.T) {
	for _, chemin := range []string{
		`\\serveur\partage\fichier.txt`, `//serveur/partage/fichier.txt`, `\/serveur\partage\a.txt`, `/\serveur\a.txt`,
		`\??\UNC\serveur\a.txt`, `C:\temp\coffre.enc.`, `C:\temp\.env. `,
		`\\?\C:\temp\x.txt`, `\\.\NUL`, `C:\dossier\fichier.txt:flux`,
		`/chemin/file.txt:flux`, `/dev/null`, `CON`, `C:\temp\NUL.txt`,
		`C:\temp\.env`, `C:\temp\.env.local`, `C:\temp\cle.key`, `C:\temp\cert.PEM`,
		`C:\temp\secrets\nws.cle`, `C:\temp\marexgen_cle_abc`, `C:\temp\coffre.enc`,
	} {
		if err := VerifierCheminBrut(chemin); err == nil {
			t.Fatalf("VerifierCheminBrut(%q) = nil, veux refus", chemin)
		}
	}
	for _, chemin := range []string{`Z:\Documents\facture.envoi.pdf`, `Z:\lecture\printenv`, `C:\temp\mon.env.txt`} {
		if err := VerifierCheminBrut(chemin); err != nil {
			t.Fatalf("VerifierCheminBrut(%q) = %v, veux accepté (syntaxe)", chemin, err)
		}
	}
}

func TestProtegesGoEtPythonAccord(t *testing.T) {
	src, err := os.ReadFile(filepath.Join("..", "..", "src", "bridge_securite.py"))
	if err != nil {
		t.Fatal(err)
	}
	m := regexp.MustCompile(`(?s)FICHIERS_PROTEGES\s*=\s*\((.*?)\)`).FindSubmatch(src)
	if m == nil {
		t.Fatal("FICHIERS_PROTEGES introuvable")
	}
	entrees := regexp.MustCompile(`"([^"]+)"`).FindAllStringSubmatch(string(m[1]), -1)
	for _, e := range entrees {
		v := e[1]
		if v == "printenv" || v == "get-childitem env:" || v == ".env" || v == "secrets/" || v == "secrets\\" {
			continue // commandes ignorées pour les chemins / .env traité comme nom
		}
		if !NomProtege(filepath.Join("C:\\temp", v)) && !NomProtege(v) {
			t.Fatalf("entrée Python non protégée côté Go : %q", v)
		}
	}
	if !NomProtege(`C:\temp\.env`) || !NomProtege(`C:\temp\.env.local`) || !NomProtege(`C:\temp\a.key`) || !NomProtege(`C:\temp\a.pem`) {
		t.Fatal("règles .env/.key/.pem manquantes")
	}
	if NomProtege(`C:\temp\facture.envoi.pdf`) {
		t.Fatal("facture.envoi.pdf ne doit pas être protégé")
	}
}

func TestDossiersEtLiensRefuses(t *testing.T) {
	dir := t.TempDir()
	r := NouveauRegistre()
	idDossier, err := r.MarquerVu(dir)
	if err != nil {
		t.Fatal(err)
	}
	if _, _, err := r.Resoudre(idDossier); err == nil {
		t.Fatal("dossier ouvert")
	}
	if d := r.Decrire(idDossier); !d.Dossier || d.ID != "" || d.Erreur != "" {
		t.Fatalf("dossier joint : %+v", d)
	}
	fichier := filepath.Join(dir, "ok.txt")
	ecrire(t, fichier, []byte("bonjour"))
	secret := filepath.Join(dir, ".env")
	ecrire(t, secret, []byte("SECRET=1"))
	lien := filepath.Join(dir, "lien.txt")
	if err := os.Symlink(fichier, lien); err != nil {
		t.Skipf("symlinks indisponibles : %v", err)
	}
	id, err := r.MarquerVu(lien)
	if err != nil {
		t.Fatalf("symlink normal refusé : %v", err)
	}
	// le lien est changé après enregistrement : chaque ouverture revalide
	_ = os.Remove(lien)
	if err := os.Symlink(secret, lien); err != nil {
		t.Fatal(err)
	}
	if _, _, err := r.Resoudre(id); err == nil {
		t.Fatal("symlink vers fichier protégé accepté après changement")
	}
}

func TestIdentifiantInconnuEtCheminLibre(t *testing.T) {
	r := NouveauRegistre()
	req := httptest.NewRequest("GET", "/fichier/inconnu", nil)
	w := httptest.NewRecorder()
	r.Servir(w, req, "inconnu")
	if w.Code != http.StatusNotFound && w.Code != http.StatusForbidden {
		t.Fatalf("id inconnu : code %d", w.Code)
	}
	dir := t.TempDir()
	f := filepath.Join(dir, "a.txt")
	ecrire(t, f, []byte("x"))
	if _, ok := r.IDPourChemin(f); ok {
		t.Fatal("chemin libre ne doit pas avoir d'identifiant")
	}
	id, err := r.MarquerVu(f)
	if err != nil {
		t.Fatal(err)
	}
	if id2, ok := r.IDPourChemin(f); !ok || id2 != id {
		t.Fatal("chemin vu doit retrouver son identifiant")
	}
}

func TestLimite6MoPileEtUnOctetPlus(t *testing.T) {
	dir := t.TempDir()
	r := NouveauRegistre()
	pile := filepath.Join(dir, "pile.txt")
	ecrire(t, pile, bytes.Repeat([]byte("a"), MaxOctets))
	id, err := r.MarquerVu(pile)
	if err != nil {
		t.Fatal(err)
	}
	req := httptest.NewRequest("HEAD", "/fichier/"+id, nil)
	w := httptest.NewRecorder()
	r.Servir(w, req, id)
	if w.Code != 200 {
		t.Fatalf("6 Mio pile : code %d", w.Code)
	}
	plus := filepath.Join(dir, "plus.txt")
	ecrire(t, plus, bytes.Repeat([]byte("a"), MaxOctets+1))
	id2, err := r.MarquerVu(plus)
	if err != nil {
		t.Fatal(err)
	}
	w = httptest.NewRecorder()
	r.Servir(w, httptest.NewRequest("GET", "/fichier/"+id2, nil), id2)
	if w.Code != http.StatusRequestEntityTooLarge {
		t.Fatalf("6 Mio + 1 : code %d, veux 413", w.Code)
	}
	a := r.Apercu(id2)
	if !a.TropGrand {
		t.Fatal("Apercu 6 Mo + 1 doit être TropGrand")
	}
}

func TestServeurTypesEtNosniff(t *testing.T) {
	dir := t.TempDir()
	r := NouveauRegistre()
	cas := []struct {
		nom, contenu, attendu string
	}{
		{"photo.PNG", "\x89PNG", "image/png"},
		{"doc.pdf", "%PDF-1.4", "application/pdf"},
		{"page.html", "<script>alert(1)</script>", "text/plain; charset=utf-8"},
		{"image.svg", `<svg onload="alert(1)"></svg>`, "text/plain; charset=utf-8"},
		{"notes.txt", "café", "text/plain; charset=utf-8"},
		{"binaire.bin", "\x00\x01", "application/octet-stream"},
	}
	for _, c := range cas {
		f := filepath.Join(dir, c.nom)
		ecrire(t, f, []byte(c.contenu))
		id, err := r.MarquerVu(f)
		if err != nil {
			t.Fatalf("%s : %v", c.nom, err)
		}
		w := httptest.NewRecorder()
		r.Servir(w, httptest.NewRequest("GET", "/fichier/"+id, nil), id)
		if w.Code != 200 {
			t.Fatalf("%s : code %d", c.nom, w.Code)
		}
		if got := w.Header().Get("Content-Type"); got != c.attendu {
			t.Fatalf("%s : Content-Type %q, veux %q", c.nom, got, c.attendu)
		}
		if w.Header().Get("X-Content-Type-Options") != "nosniff" {
			t.Fatalf("%s : nosniff manquant", c.nom)
		}
		if c.nom == "page.html" || c.nom == "image.svg" {
			corps, _ := io.ReadAll(w.Body)
			if string(corps) != c.contenu {
				t.Fatalf("%s : contenu modifié", c.nom)
			}
		}
	}
}

func TestEncodages(t *testing.T) {
	if got := DecoderTexte(append([]byte{0xEF, 0xBB, 0xBF}, []byte("café")...)); got != "café" {
		t.Fatalf("UTF-8 BOM = %q", got)
	}
	if got := DecoderTexte([]byte{0xFF, 0xFE, 'c', 0, 'a', 0, 'f', 0, 0xE9, 0}); got != "café" {
		t.Fatalf("UTF-16 LE = %q", got)
	}
	if got := DecoderTexte([]byte{0xFE, 0xFF, 0, 'c', 0, 'a', 0, 'f', 0, 0xE9}); got != "café" {
		t.Fatalf("UTF-16 BE = %q", got)
	}
	// Windows-1252 : é=0xE9, €=0x80, œ=0x9C
	if got := DecoderTexte([]byte{'c', 'a', 'f', 0xE9, ' ', 0x80, ' ', 0x9C}); got != "café € œ" {
		t.Fatalf("Windows-1252 = %q", got)
	}
}

func TestExecutablesNormalises(t *testing.T) {
	for _, nom := range []string{"a.exe", "A.EXE.  ", "x.msi", "a.bat", "a.cmd", "a.ps1", "a.vbs", "a.js", "a.lnk", "a.scr", "a.reg",
		"a.com", "a.cpl", "a.hta", "a.jar", "a.msp", "a.pif", "a.vbe", "a.jse", "a.ws", "a.wsf", "a.wsh", "a.msc", "a.chm",
		"a.url", "a.scf", "a.inf", "a.appref-ms", "a.application", "a.msix", "a.appx", "a.psm1", "fichier.PsM1 . ."} {
		if !Executable(nom) {
			t.Fatalf("Executable(%q) = false", nom)
		}
	}
	for _, nom := range []string{"facture.pdf", "photo.jpg", "notes.txt", "archive.zip", "sans_extension"} {
		if Executable(nom) {
			t.Fatalf("Executable(%q) = true", nom)
		}
	}
}

func TestCopierSansEcrasementSilencieuxEtEchecPropre(t *testing.T) {
	dir := t.TempDir()
	r := NouveauRegistre()
	src := filepath.Join(dir, "devis été.pdf")
	contenu := []byte("contenu original")
	ecrire(t, src, contenu)
	id, err := r.MarquerVu(src)
	if err != nil {
		t.Fatal(err)
	}
	// destination identique refusée, original intact
	if err := r.CopierVers(id, src); err == nil {
		t.Fatal("copie vers le fichier d'origine acceptée")
	}
	got, _ := os.ReadFile(src)
	if !bytes.Equal(got, contenu) {
		t.Fatal("original modifié")
	}
	// copie normale avec accents/espaces
	dest := filepath.Join(dir, "copie été.pdf")
	if err := r.CopierVers(id, dest); err != nil {
		t.Fatalf("copie : %v", err)
	}
	got, _ = os.ReadFile(dest)
	if !bytes.Equal(got, contenu) {
		t.Fatal("copie incorrecte")
	}
	// échec : destination est un dossier -> aucun temporaire ni fichier vide
	dossierDest := filepath.Join(dir, "dossier-dest")
	if err := os.Mkdir(dossierDest, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := r.CopierVers(id, dossierDest); err == nil {
		t.Fatal("copie vers un dossier acceptée")
	}
	entrees, _ := os.ReadDir(dir)
	for _, e := range entrees {
		if strings.HasPrefix(e.Name(), ".marexgen-copie-") {
			t.Fatalf("temporaire laissé : %s", e.Name())
		}
	}
	got, _ = os.ReadFile(src)
	if !bytes.Equal(got, contenu) {
		t.Fatal("original abîmé après échec")
	}
}

func TestRelitTailleEtDroitsAChaqueOuverture(t *testing.T) {
	dir := t.TempDir()
	r := NouveauRegistre()
	f := filepath.Join(dir, "gros.txt")
	ecrire(t, f, []byte("petit"))
	id, err := r.MarquerVu(f)
	if err != nil {
		t.Fatal(err)
	}
	if a := r.Apercu(id); a.Texte != "petit" || a.TropGrand {
		t.Fatalf("aperçu initial = %+v", a)
	}
	// le fichier grandit après enregistrement : refus à la lecture suivante
	ecrire(t, f, bytes.Repeat([]byte("b"), MaxOctets+1))
	if a := r.Apercu(id); !a.TropGrand {
		t.Fatalf("aperçu après croissance = %+v, veux TropGrand", a)
	}
	w := httptest.NewRecorder()
	r.Servir(w, httptest.NewRequest("GET", "/fichier/"+id, nil), id)
	if w.Code != http.StatusRequestEntityTooLarge {
		t.Fatalf("HTTP après croissance : code %d", w.Code)
	}
	// droits retirés (non-root) : illisible, jamais servi
	ecrire(t, f, []byte("ok"))
	_ = os.Chmod(f, 0)
	defer os.Chmod(f, 0o600)
	if os.Geteuid() != 0 {
		w = httptest.NewRecorder()
		r.Servir(w, httptest.NewRequest("GET", "/fichier/"+id, nil), id)
		if w.Code == 200 {
			t.Fatal("fichier sans droit de lecture servi")
		}
	}
}

func TestReseauJointSansIdentifiant(t *testing.T) {
	r := NouveauRegistre()
	r.MarquerChoisi(`\\nas\partage\devis.pdf`)
	if !r.ReseauChoisi(`\\nas\partage\devis.pdf`) || r.ReseauChoisi(`\\autre\partage\devis.pdf`) {
		t.Fatal("seul le chemin réseau choisi doit être joignable")
	}
	if _, ok := r.IDPourChemin(`\\nas\partage\devis.pdf`); ok {
		t.Fatal("un chemin réseau ne doit pas avoir d'identifiant")
	}
	r.MarquerChoisi(`\\nas\partage\coffre.enc`)
	if r.ReseauChoisi(`\\nas\partage\coffre.enc`) {
		t.Fatal("fichier protégé du réseau accepté")
	}
}

func TestBlocJointSansTexte(t *testing.T) {
	// Fichiers envoyés seuls : le pont retire les retours à la ligne du début.
	contenu := strings.TrimSpace(marqueurJoints+"- \"/tmp/a.txt\"\n- \"/tmp/dossier\" (dossier)") + "]"
	if got := ExtraireJoints(contenu); len(got) != 2 || got[0] != "/tmp/a.txt" || got[1] != "/tmp/dossier" {
		t.Fatalf("bloc seul : %q", got)
	}
}

func TestExtraireCartesFichierEtReparationBackslashes(t *testing.T) {
	texte := `Voici le rapport.
:::carte {"type":"fichier","chemin":"C:\Users\SAV\rapport.pdf"} :::
Puis un autre :
:::carte {"type":"fichier","chemin":"C:\\temp\\tableau.csv"} :::
:::carte {"type":"fichier","chemin":"C:\\temp\\tableau.csv"} :::
:::carte {"type":"fiche","titre":"X"} :::`
	got := ExtraireCartesFichier(texte)
	if len(got) != 2 || got[0] != `C:\Users\SAV\rapport.pdf` || got[1] != `C:\temp\tableau.csv` {
		t.Fatalf("ExtraireCartesFichier = %#v", got)
	}
	// 10 fichiers au plus par réponse
	var beaucoup []string
	for i := 0; i < 15; i++ {
		beaucoup = append(beaucoup, `:::carte {"type":"fichier","chemin":"C:\\temp\\f`+string(rune('a'+i))+`.txt"} :::`)
	}
	if n := len(ExtraireCartesFichier(strings.Join(beaucoup, "\n"))); n != 10 {
		t.Fatalf("limite = %d, veux 10", n)
	}
}

func TestProtegesPythonEtGoMemeListe(t *testing.T) {
	python, err := exec.LookPath("python3")
	if err != nil {
		python, err = exec.LookPath("python")
	}
	if err != nil {
		t.Skip("python absent pour comparer les règles")
	}
	noms := []string{
		`C:\temp\coffre.enc.`,
		`C:\temp\facture.envoi.pdf`, `C:\temp\.env`, `C:\temp\.env.local`,
		`C:\temp\a.key`, `C:\temp\a.pem`, `C:\temp\secrets\x`, `C:\temp\coffre.enc`,
		`C:\temp\printenv`, `C:\temp\mon.env.txt`, `C:\temp\marexgen_cle_x`,
	}
	code := "import sys, json; sys.path.insert(0, '../../src'); import fichiers; " +
		"print(json.dumps([fichiers.est_protege(n) for n in " + fmtStrList(noms) + "]))"
	cmd := exec.Command(python, "-c", code)
	cmd.Dir = "."
	sortie, err := cmd.Output()
	if err != nil {
		t.Fatalf("python : %v", err)
	}
	var verifs []bool
	if err := json.Unmarshal(bytes.TrimSpace(sortie), &verifs); err != nil {
		t.Fatalf("sortie python = %q : %v", sortie, err)
	}
	for i, nom := range noms {
		if verifs[i] != NomProtege(nom) {
			t.Fatalf("désaccord Go/Python pour %q : Go=%v Python=%v", nom, NomProtege(nom), verifs[i])
		}
	}
}

func fmtStrList(liste []string) string {
	out := "["
	for i, s := range liste {
		if i > 0 {
			out += ","
		}
		out += "r'" + strings.ReplaceAll(s, "'", "") + "'"
	}
	return out + "]"
}

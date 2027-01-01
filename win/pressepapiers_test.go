package main

import (
	"bytes"
	"encoding/binary"
	"errors"
	"image/png"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// dib : fabrique un DIB (en-tête 40 octets, + masques éventuels) puis les
// lignes données (déjà avec leur bourrage).
func dib(largeur, hauteur int32, bits uint16, compression uint32, masques []uint32, lignes ...[]byte) []byte {
	var b bytes.Buffer
	en := binary.LittleEndian
	binary.Write(&b, en, uint32(40))
	binary.Write(&b, en, largeur)
	binary.Write(&b, en, hauteur)
	binary.Write(&b, en, uint16(1))
	binary.Write(&b, en, bits)
	binary.Write(&b, en, compression)
	b.Write(make([]byte, 20)) // taille image, résolutions, couleurs
	for _, m := range masques {
		binary.Write(&b, en, m)
	}
	for _, l := range lignes {
		b.Write(l)
	}
	return b.Bytes()
}

func TestDIB24BitsBasEnHautAvecBourrage(t *testing.T) {
	// 2×2 : ligne du BAS d'abord. Pas de 6 octets → bourrage à 8.
	bas := []byte{0, 0, 255 /*rouge*/, 0, 255, 0 /*vert*/, 0, 0}
	haut := []byte{255, 0, 0 /*bleu*/, 255, 255, 255 /*blanc*/, 0, 0}
	img, err := dibVersImage(dib(2, 2, 24, biRGB, nil, bas, haut))
	if err != nil {
		t.Fatal(err)
	}
	verifier := func(x, y int, r, g, b uint32) {
		t.Helper()
		cr, cg, cb, ca := img.At(x, y).RGBA()
		if cr>>8 != r || cg>>8 != g || cb>>8 != b || ca>>8 != 255 {
			t.Errorf("pixel (%d,%d) = %d,%d,%d,%d", x, y, cr>>8, cg>>8, cb>>8, ca>>8)
		}
	}
	verifier(0, 0, 0, 0, 255)
	verifier(1, 0, 255, 255, 255)
	verifier(0, 1, 255, 0, 0)
	verifier(1, 1, 0, 255, 0)
}

func TestDIB32BitsAlphaNulRenduOpaqueEtHautEnBas(t *testing.T) {
	ligne1 := []byte{10, 20, 30, 0}
	ligne2 := []byte{40, 50, 60, 0}
	img, err := dibVersImage(dib(1, -2, 32, biRGB, nil, ligne1, ligne2))
	if err != nil {
		t.Fatal(err)
	}
	r, g, b, a := img.At(0, 0).RGBA()
	if r>>8 != 30 || g>>8 != 20 || b>>8 != 10 || a>>8 != 255 {
		t.Fatalf("haut-en-bas : 1re ligne = %d,%d,%d,%d", r>>8, g>>8, b>>8, a>>8)
	}
	if _, g, _, _ := img.At(0, 1).RGBA(); g>>8 != 50 {
		t.Fatal("2e ligne mal placée")
	}
}

func TestDIB32BitsMasquesApresEnteteCourt(t *testing.T) {
	// Masques inversés (R dans l'octet de poids faible) : 0x000000FF = R.
	px := []byte{200, 100, 50, 0}
	img, err := dibVersImage(dib(1, 1, 32, biBitfields, []uint32{0x000000FF, 0x0000FF00, 0x00FF0000}, px))
	if err != nil {
		t.Fatal(err)
	}
	if r, g, b, _ := img.At(0, 0).RGBA(); r>>8 != 200 || g>>8 != 100 || b>>8 != 50 {
		t.Fatalf("masques : %d,%d,%d", r>>8, g>>8, b>>8)
	}
}

func TestDIBRefuseLesFormatsNonGeres(t *testing.T) {
	cas := map[string][]byte{
		"8 bits":      dib(1, 1, 8, biRGB, nil, []byte{0, 0, 0, 0}),
		"tronqué":     dib(4, 4, 24, biRGB, nil, []byte{1, 2, 3}),
		"court":       {1, 2, 3},
		"RLE":         dib(1, 1, 24, 1, nil, []byte{0, 0, 0, 0}),
		"dimensions":  dib(0, 1, 24, biRGB, nil),
		"masques 24b": dib(1, 1, 24, biBitfields, []uint32{1, 2, 3}, []byte{0, 0, 0, 0}),
	}
	for nom, donnees := range cas {
		if _, err := dibVersImage(donnees); err == nil {
			t.Errorf("%s : erreur attendue", nom)
		}
	}
}

func appPressePapiers(t *testing.T, contenu contenuPressePapiers, err error) *App {
	t.Helper()
	app, _, _, _ := nouvelleAppDeTest(t)
	app.dossierApp = t.TempDir()
	app.lirePressePapiers = func() (contenuPressePapiers, error) { return contenu, err }
	return app
}

func TestPressePapiersTexteEtTroncature(t *testing.T) {
	r := appPressePapiers(t, contenuPressePapiers{Texte: "Erreur : accès refusé\nligne 2"}, nil).LirePressePapiers()
	if r.Genre != "texte" || r.Texte != "Erreur : accès refusé\nligne 2" || r.Tronque {
		t.Fatalf("texte : %+v", r)
	}
	long := strings.Repeat("é", textePressePapiersMax+5)
	r = appPressePapiers(t, contenuPressePapiers{Texte: long}, nil).LirePressePapiers()
	if !r.Tronque || len([]rune(r.Texte)) != textePressePapiersMax {
		t.Fatalf("troncature : %d caractères, tronqué=%v", len([]rune(r.Texte)), r.Tronque)
	}
}

func TestPressePapiersVideEtErreur(t *testing.T) {
	if r := appPressePapiers(t, contenuPressePapiers{Texte: "  \n"}, nil).LirePressePapiers(); r.Genre != "vide" {
		t.Fatalf("vide : %+v", r)
	}
	if r := appPressePapiers(t, contenuPressePapiers{}, errors.New("occupé")).LirePressePapiers(); !strings.Contains(r.Erreur, "occupé") {
		t.Fatalf("erreur : %+v", r)
	}
	if r := appPressePapiers(t, contenuPressePapiers{DIB: []byte{1, 2}}, nil).LirePressePapiers(); r.Erreur == "" {
		t.Fatalf("image abîmée : erreur attendue, eu %+v", r)
	}
}

func TestPressePapiersImageEnregistreeEnPNG(t *testing.T) {
	app := appPressePapiers(t, contenuPressePapiers{DIB: dib(1, 1, 24, biRGB, nil, []byte{1, 2, 3, 0})}, nil)
	r := app.LirePressePapiers()
	if r.Genre != "image" || r.Erreur != "" || filepath.Dir(r.Fichier) != filepath.Join(app.dossierApp, "captures") {
		t.Fatalf("image : %+v", r)
	}
	f, err := os.Open(r.Fichier)
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	img, err := png.Decode(f)
	if err != nil {
		t.Fatalf("PNG illisible : %v", err)
	}
	if rr, _, _, _ := img.At(0, 0).RGBA(); rr>>8 != 3 {
		t.Fatalf("pixel PNG = %d", rr>>8)
	}
	if st, _ := os.Stat(r.Fichier); st.Size() != r.Taille || !strings.HasPrefix(r.Nom, "capture-") {
		t.Fatalf("taille/nom : %+v", r)
	}
}

func TestPurgeDesVieillesCaptures(t *testing.T) {
	dossier := t.TempDir()
	vieille := filepath.Join(dossier, "capture-vieille.png")
	recente := filepath.Join(dossier, "capture-recente.png")
	autre := filepath.Join(dossier, "autre.png")
	for _, f := range []string{vieille, recente, autre} {
		if err := os.WriteFile(f, []byte("x"), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	ancien := time.Now().AddDate(0, 0, -(capturesJours + 1))
	os.Chtimes(vieille, ancien, ancien)
	os.Chtimes(autre, ancien, ancien)
	purgerCaptures(dossier, time.Now())
	if _, err := os.Stat(vieille); !os.IsNotExist(err) {
		t.Error("vieille capture non supprimée")
	}
	for _, f := range []string{recente, autre} {
		if _, err := os.Stat(f); err != nil {
			t.Errorf("%s supprimé à tort", f)
		}
	}
}

func TestDecrireFichiers(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	dossier := t.TempDir()
	fichier := filepath.Join(dossier, "devis été.pdf")
	if err := os.WriteFile(fichier, []byte("12345"), 0o644); err != nil {
		t.Fatal(err)
	}
	// Lot 14j-1 : seuls les chemins déjà vus par Go reçoivent un identifiant.
	app.marquerFichiersChoisis([]string{fichier, dossier})
	infos := app.DecrireFichiers([]string{fichier, dossier, "relatif.txt", filepath.Join(dossier, "absent.txt"), ""})
	if len(infos) != 4 {
		t.Fatalf("infos = %+v", infos)
	}
	if infos[0].Nom != "devis été.pdf" || infos[0].Taille != 5 || infos[0].Chemin != fichier || infos[0].Erreur != "" || infos[0].ID == "" {
		t.Errorf("fichier : %+v", infos[0])
	}
	if !infos[1].Dossier || infos[1].Erreur != "" || infos[1].Chemin != dossier || infos[1].ID != "" {
		t.Errorf("dossier joint : %+v", infos[1])
	}
	if infos[2].Erreur == "" || infos[2].Chemin != "" || infos[3].Erreur == "" {
		t.Errorf("erreurs : %+v %+v", infos[2], infos[3])
	}
	beaucoup := make([]string, 30)
	for i := range beaucoup {
		beaucoup[i] = fichier
	}
	if got := app.DecrireFichiers(beaucoup); len(got) != fichiersJointsMax+1 || got[fichiersJointsMax].Erreur == "" {
		t.Fatalf("limite : %d entrées", len(got))
	}
	if got := app.DecrireFichiers(nil); got == nil {
		t.Fatal("jamais nil")
	}
}

func TestChoisirFichiers(t *testing.T) {
	app, _, _, _ := nouvelleAppDeTest(t)
	if got := app.ChoisirFichiers(); len(got) != 1 || got[0].Erreur == "" {
		t.Fatalf("sans dialogue : %+v", got)
	}
	f := filepath.Join(t.TempDir(), "a.txt")
	os.WriteFile(f, []byte("a"), 0o644)
	app.dialogueFichiers = func() ([]string, error) { return []string{f}, nil }
	if got := app.ChoisirFichiers(); len(got) != 1 || got[0].Chemin != f {
		t.Fatalf("choix : %+v", got)
	}
	app.dialogueFichiers = func() ([]string, error) { return nil, nil } // annulé
	if got := app.ChoisirFichiers(); len(got) != 0 {
		t.Fatalf("annulé : %+v", got)
	}
	app.dialogueFichiers = func() ([]string, error) { return nil, errors.New("boum") }
	if got := app.ChoisirFichiers(); len(got) != 1 || !strings.Contains(got[0].Erreur, "boum") {
		t.Fatalf("erreur : %+v", got)
	}
}

func TestJoindreContenu(t *testing.T) {
	app := appPressePapiers(t, contenuPressePapiers{}, nil)
	info := app.JoindreContenu(`C:\x\..\ma:capture?.png`, "aGVsbG8=")
	if info.Erreur != "" || info.Nom != "ma_capture_.png" || info.Taille != 5 || info.ID == "" ||
		filepath.Dir(info.Chemin) != filepath.Join(app.dossierApp, "captures") {
		t.Fatalf("joint : %+v", info)
	}
	if b, err := os.ReadFile(info.Chemin); err != nil || string(b) != "hello" {
		t.Fatalf("contenu : %q %v", b, err)
	}
	if infos := app.DecrireFichiers([]string{info.Chemin}); len(infos) != 1 || infos[0].Erreur != "" {
		t.Fatalf("chemin non reconnu : %+v", infos)
	}
	for nom, contenu := range map[string]string{
		"a.exe": "aGVsbG8=", "vide.png": "", "abime.png": "***",
		"lourd.png": strings.Repeat("A", (contenuJointMax+1024)/3*4),
	} {
		if r := app.JoindreContenu(nom, contenu); r.Erreur == "" || r.Chemin != "" {
			t.Errorf("%s : refus attendu, eu %+v", nom, r.Erreur)
		}
	}
	vieux := time.Now().AddDate(0, 0, -capturesJours-1)
	if err := os.Chtimes(info.Chemin, vieux, vieux); err != nil {
		t.Fatal(err)
	}
	app.JoindreContenu("b.png", "aGVsbG8=")
	if _, err := os.Stat(info.Chemin); !os.IsNotExist(err) {
		t.Fatal("vieux fichier joint non purgé")
	}
}

package main

import (
	"crypto/ed25519"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"

	"marexgen/win/outils"
)

// Lot 19-2 : page Outils — état des 9 outils, ouverture de
// MarexGen-Tools résolue côté Go (nom fermé), message si absent.
func TestOutilsEtatEtOuvrirTools(t *testing.T) {
	app := &App{}
	app.etatOutilsFn = func() []outils.EtatOutil {
		return []outils.EtatOutil{
			{ID: "vlc", Nom: "VLC", Usage: "lire les vidéos et la musique",
				Pret: true, Etat: "Prêt", Chemin: `C:\Outils\vlc\vlc.exe`},
			{ID: "hex", Nom: "Hex", Usage: "écrire ce que tu dis au micro",
				Pret: false, Etat: "Manque"},
		}
	}
	rep := app.OutilsEtat()
	if len(rep.Outils) != 2 || rep.Outils[0].Etat != "Prêt" ||
		rep.Outils[1].Etat != "Manque" {
		t.Fatalf("OutilsEtat = %+v", rep)
	}

	// Absent partout : phrase exacte, rien de lancé.
	app.dossiersToolsFn = func() []string { return []string{t.TempDir()} }
	lance := ""
	app.lancerToolsFn = func(c string) error { lance = c; return nil }
	r := app.OuvrirMarexGenTools()
	if r.Erreur != "Demande le fichier MarexGen-Tools à la personne "+
		"qui t'a donné MarexGen." || lance != "" {
		t.Fatalf("absent : %+v, lancé %q", r, lance)
	}

	// À côté de l'exe (premier dossier) : lancé par son chemin complet.
	dossier := t.TempDir()
	tools := filepath.Join(dossier, "MarexGen-Tools.exe")
	if err := os.WriteFile(tools, []byte("faux"), 0o755); err != nil {
		t.Fatal(err)
	}
	app.dossiersToolsFn = func() []string { return []string{dossier} }
	r = app.OuvrirMarexGenTools()
	if r.Erreur != "" || lance != tools {
		t.Fatalf("présent : %+v, lancé %q", r, lance)
	}
}

// ── Lot 19-6 : carte « J'installe tes applis » et déclenchement ────

func oublierLancements() {
	applisLanceesMu.Lock()
	applisLancees = map[string]bool{}
	applisLanceesMu.Unlock()
}

// appChoixTest : licence active, choix écrit, Tools faux dans le
// dossier noté par l'installateur et dans le dossier habituel.
func appChoixTest(t *testing.T, choix string) (*App, *[]string, string, string) {
	t.Helper()
	oublierLancements()
	dossier := t.TempDir()
	cheminChoix := filepath.Join(dossier, "choix-installation.json")
	if choix != "" {
		if err := os.WriteFile(cheminChoix, []byte(choix), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	dossierChoisi := filepath.Join(dossier, "usb")
	dossierHabituel := filepath.Join(dossier, "installe")
	for _, d := range []string{dossierChoisi, dossierHabituel} {
		if err := os.MkdirAll(d, 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(d, "MarexGen-Tools.exe"),
			[]byte("faux"), 0o755); err != nil {
			t.Fatal(err)
		}
	}
	// Le choix note le dossier « usb » (Tools complet de la clé).
	choixNote := strings.Replace(choix, `"dossier":""`,
		`"dossier":`+strconv.Quote(dossierChoisi), 1)
	if choixNote != choix {
		if err := os.WriteFile(cheminChoix, []byte(choixNote), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	lances := &[]string{}
	app := &App{
		licenceActive:     true,
		licenceChemin:     filepath.Join(dossier, "licence.json"),
		licenceDateChemin: filepath.Join(dossier, "licence-date.bin"),
		licenceNumeroPC:   numeroTest,
		vendeurChemin:     filepath.Join(dossier, "cle-licence.enc"),
	}
	app.dossiersToolsFn = func() []string { return []string{dossierHabituel} }
	app.lancerToolsFn = func(c string) error {
		*lances = append(*lances, c)
		return nil
	}
	app.etatOutilsFn = func() []outils.EtatOutil {
		return []outils.EtatOutil{
			{ID: "vlc", Nom: "VLC"}, {ID: "hex", Nom: "Hex"},
			{ID: "browse", Nom: "Browse"}, {ID: "filee", Nom: "Filee"},
			{ID: "ffmpeg", Nom: "ffmpeg"},
		}
	}
	return app, lances, cheminChoix, dossierChoisi
}

func activerLicenceTest(t *testing.T, app *App) {
	t.Helper()
	publique, privee, err := ed25519.GenerateKey(nil)
	if err != nil {
		t.Fatal(err)
	}
	app.licenceClePublique = publique
	maintenant := time.Now()
	texte := creerLicenceTest(t, privee, numeroTest, "vie",
		maintenant, time.Time{})
	if verdict := app.LicenceActiver(texte); verdict.Etat != "valable" {
		t.Fatalf("licence de test refusée : %+v", verdict)
	}
}

const choixCinq = `{"version":1,"profil":"complet","modules":{"documents":true},` +
	`"applis":["hex","browse","vlc","filee","ffmpeg"],` +
	`"applis_a_installer":["vlc","filee","ffmpeg"],"dossier":""}`

// Carte réelle « 2 sur 5 », sans licence rien ne se lance, licence
// mise Tools du dossier noté (clé USB) part en premier, une seule
// fois en automatique, reprise au clic, fichier jamais écrit par win.
func TestApplisChoisiesCarteEtDeclenchement(t *testing.T) {
	app, lances, cheminChoix, dossierChoisi := appChoixTest(t, choixCinq)

	carte := app.ApplisChoisiesCarte()
	if !carte.Visible || carte.Titre != "J'installe tes applis : 2 sur 5" ||
		carte.Faites != 2 || carte.Total != 5 ||
		strings.Join(carte.NomsRestantes, ",") != "VLC,Filee,ffmpeg" {
		t.Fatalf("carte : %+v", carte)
	}
	// Sans licence : carte visible, bouton inerte, rien lancé.
	if carte.PeutReprendre {
		t.Fatalf("reprise possible sans licence : %+v", carte)
	}
	app.LancerApplisChoisies(false)
	app.LancerApplisChoisies(true)
	if len(*lances) != 0 {
		t.Fatalf("Tools lancé sans licence : %v", *lances)
	}

	avant, err := os.ReadFile(cheminChoix)
	if err != nil {
		t.Fatal(err)
	}
	activerLicenceTest(t, app)
	carte = app.LancerApplisChoisies(false)
	if !carte.PeutReprendre || len(*lances) != 1 ||
		(*lances)[0] != filepath.Join(dossierChoisi, "MarexGen-Tools.exe") {
		t.Fatalf("après licence : carte %+v, lancés %v", carte, *lances)
	}
	// Automatique répété (démarrage + activation) : pas de boucle.
	app.LancerApplisChoisies(false)
	if len(*lances) != 1 {
		t.Fatalf("Tools relancé en automatique : %v", *lances)
	}
	// Tools a fini vlc (attente réduite) : toujours pas de relance
	// automatique pour les échecs restants.
	reduit := strings.Replace(string(avant),
		`"applis_a_installer":["vlc","filee","ffmpeg"]`,
		`"applis_a_installer":["filee","ffmpeg"]`, 1)
	if err := os.WriteFile(cheminChoix, []byte(reduit), 0o644); err != nil {
		t.Fatal(err)
	}
	carte = app.LancerApplisChoisies(false)
	if carte.Titre != "J'installe tes applis : 3 sur 5" || len(*lances) != 1 {
		t.Fatalf("progression relue : %+v, lancés %v", carte, *lances)
	}
	// Reprise au clic : relance.
	app.LancerApplisChoisies(true)
	if len(*lances) != 2 {
		t.Fatalf("reprise au clic : %v", *lances)
	}
	// Win n'écrit jamais le fichier de choix.
	apres, err := os.ReadFile(cheminChoix)
	if err != nil || string(apres) != reduit {
		t.Fatalf("fichier de choix modifié par win : %v", err)
	}
	// Tout fait : carte invisible, rien lancé.
	fini := strings.Replace(reduit,
		`"applis_a_installer":["filee","ffmpeg"]`, `"applis_a_installer":[]`, 1)
	if err := os.WriteFile(cheminChoix, []byte(fini), 0o644); err != nil {
		t.Fatal(err)
	}
	if carte = app.LancerApplisChoisies(true); carte.Visible || len(*lances) != 2 {
		t.Fatalf("tout fait : %+v, lancés %v", carte, *lances)
	}
}

// Pas de fichier de choix (PC d'avant ce lot) : pas de carte.
func TestApplisChoisiesSansFichier(t *testing.T) {
	app, lances, _, _ := appChoixTest(t, "")
	activerLicenceTest(t, app)
	if carte := app.LancerApplisChoisies(true); carte.Visible || len(*lances) != 0 {
		t.Fatalf("sans fichier : %+v, lancés %v", carte, *lances)
	}
}

// Tools absent partout : message simple, pas de reprise.
func TestApplisChoisiesToolsAbsent(t *testing.T) {
	app, lances, _, dossierChoisi := appChoixTest(t, choixCinq)
	activerLicenceTest(t, app)
	os.Remove(filepath.Join(dossierChoisi, "MarexGen-Tools.exe"))
	app.dossiersToolsFn = func() []string { return []string{t.TempDir()} }
	carte := app.LancerApplisChoisies(true)
	if len(*lances) != 0 || carte.PeutReprendre ||
		!strings.Contains(carte.Message, "Demande le fichier MarexGen-Tools") {
		t.Fatalf("Tools absent : %+v, lancés %v", carte, *lances)
	}
}

package main

import (
	"image"
	"image/color"
	"strings"
	"sync"
	"testing"
	"time"
)

// Lot 18-2 (correction 7) : icônes Windows — testées avec un faux
// Windows (fournisseur injecté) ; le vrai SHGetFileInfo se vérifie sur
// le PC de l'utilisateur.

func TestIconeFichierCacheEtPaliers(t *testing.T) {
	ancien := fournisseurIcone
	defer func() { fournisseurIcone = ancien }()
	cacheIcones = map[string]string{}
	var appels []string
	fournisseurIcone = func(extension string, taille int) (image.Image, error) {
		appels = append(appels, extension)
		img := image.NewRGBA(image.Rect(0, 0, taille, taille))
		img.Set(0, 0, color.RGBA{255, 0, 0, 255})
		return img, nil
	}
	app := &App{}
	// 100 % (18 px), 150 % (27 px), 200 % (36 px) : paliers 32 puis 48.
	url100 := app.IconeFichier(".docx", 18)
	url150 := app.IconeFichier("docx", 27)
	url200 := app.IconeFichier(".docx", 36)
	for _, url := range []string{url100, url150, url200} {
		if !strings.HasPrefix(url, "data:image/png;base64,") {
			t.Fatalf("icône non rendue en PNG : %q", url[:min(40, len(url))])
		}
	}
	if url100 != url150 {
		t.Fatal("même palier 32 : cache attendu")
	}
	if len(appels) != 2 {
		t.Fatalf("cache par extension/taille : %d appels, 2 attendus", len(appels))
	}
	if app.IconeFichier("dossier", 18) == "" {
		t.Fatal("icône dossier manquante")
	}
	if app.IconeFichier("../../etc/passwd", 18) != "" {
		t.Fatal("extension suspecte acceptée")
	}
	if app.IconeFichier(".docx;rm", 18) != "" {
		t.Fatal("extension suspecte acceptée")
	}
}

func TestIconeFichierSansIconeRepli(t *testing.T) {
	ancien := fournisseurIcone
	defer func() { fournisseurIcone = ancien }()
	cacheIcones = map[string]string{}
	fournisseurIcone = func(extension string, taille int) (image.Image, error) {
		return nil, errIconeAbsente
	}
	if url := iconeFichier(".pdf", 18); url != "" {
		t.Fatalf("sans icône, chaîne vide attendue (repli frontend) : %q", url)
	}
}

// Lot 18-2 B : extraction sérialisée, nouvel essai, échec jamais caché.
func TestIconeFichierConcurrenceSerialisee(t *testing.T) {
	ancien := fournisseurIcone
	defer func() { fournisseurIcone = ancien }()
	cacheIcones = map[string]string{}
	var mu sync.Mutex
	enCours, maxEnCours := 0, 0
	fournisseurIcone = func(extension string, taille int) (image.Image, error) {
		mu.Lock()
		enCours++
		if enCours > maxEnCours {
			maxEnCours = enCours
		}
		mu.Unlock()
		time.Sleep(5 * time.Millisecond)
		mu.Lock()
		enCours--
		mu.Unlock()
		return image.NewRGBA(image.Rect(0, 0, taille, taille)), nil
	}
	extensions := []string{"dossier", ".xlsx", ".docx", ".pdf", ".txt"}
	var groupe sync.WaitGroup
	urls := make([]string, len(extensions))
	for i, ext := range extensions {
		groupe.Add(1)
		go func() {
			defer groupe.Done()
			urls[i] = iconeFichier(ext, 18)
		}()
	}
	groupe.Wait()
	if maxEnCours != 1 {
		t.Fatalf("extractions en parallèle : %d à la fois, 1 attendu", maxEnCours)
	}
	for i, url := range urls {
		if url == "" {
			t.Fatalf("icône %s manquante", extensions[i])
		}
	}
}

func TestIconeFichierNouvelEssaiPuisSucces(t *testing.T) {
	ancien := fournisseurIcone
	ancienDelai := delaiNouvelEssaiIcone
	defer func() {
		fournisseurIcone = ancien
		delaiNouvelEssaiIcone = ancienDelai
	}()
	delaiNouvelEssaiIcone = 0
	cacheIcones = map[string]string{}
	appels := 0
	fournisseurIcone = func(extension string, taille int) (image.Image, error) {
		appels++
		if appels < 3 {
			return nil, errIconeAbsente
		}
		return image.NewRGBA(image.Rect(0, 0, taille, taille)), nil
	}
	if url := iconeFichier(".docx", 18); url == "" {
		t.Fatal("le 3e essai devait réussir dans la même demande")
	}
	if appels != 3 {
		t.Fatalf("%d appels, 3 attendus", appels)
	}
}

func TestIconeFichierEchecNonCachePuisSucces(t *testing.T) {
	ancien := fournisseurIcone
	ancienDelai := delaiNouvelEssaiIcone
	defer func() {
		fournisseurIcone = ancien
		delaiNouvelEssaiIcone = ancienDelai
	}()
	delaiNouvelEssaiIcone = 0
	cacheIcones = map[string]string{}
	appels := 0
	enPanne := true
	fournisseurIcone = func(extension string, taille int) (image.Image, error) {
		appels++
		if enPanne {
			return nil, errIconeAbsente
		}
		return image.NewRGBA(image.Rect(0, 0, taille, taille)), nil
	}
	if url := iconeFichier(".pdf", 18); url != "" {
		t.Fatalf("échec : chaîne vide attendue, %q", url[:min(40, len(url))])
	}
	if len(cacheIcones) != 0 {
		t.Fatalf("échec mis en cache : %v", cacheIcones)
	}
	enPanne = false
	url := iconeFichier(".pdf", 18)
	if url == "" {
		t.Fatal("demande suivante : l'icône devait être retentée et réussie")
	}
	// Succès caché : plus aucun appel fournisseur.
	avant := appels
	if iconeFichier(".pdf", 18) != url || appels != avant {
		t.Fatal("succès non servi depuis le cache")
	}
}

var errIconeAbsente = &erreurIconeTest{}

type erreurIconeTest struct{}

func (*erreurIconeTest) Error() string { return "absente" }

func TestImageDepuisBGRATransparence(t *testing.T) {
	// 2x1 : pixel opaque BGRA + pixel transparent (alpha présent).
	img := imageDepuisBGRA(2, 1,
		[]byte{30, 20, 10, 255, 0, 0, 0, 0}, nil)
	rgba := img.(*image.NRGBA)
	if rgba.Pix[0] != 10 || rgba.Pix[1] != 20 || rgba.Pix[2] != 30 ||
		rgba.Pix[3] != 255 {
		t.Fatalf("conversion BGRA fausse : %v", rgba.Pix[:4])
	}
	if rgba.Pix[7] != 0 {
		t.Fatal("transparence perdue")
	}
	// Vieille icône sans alpha : le masque décide.
	img = imageDepuisBGRA(2, 1,
		[]byte{30, 20, 10, 0, 30, 20, 10, 0},
		[]byte{0, 0, 0, 0, 255, 255, 255, 0})
	rgba = img.(*image.NRGBA)
	if rgba.Pix[3] != 255 || rgba.Pix[7] != 0 {
		t.Fatalf("masque ignoré : %v", rgba.Pix)
	}
}

func TestDocumentsOutilListeBlanche(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	var appels [][]string
	app.executerDocumentsFn = func(stdin []byte, args ...string) (map[string]any, error) {
		appels = append(appels, args)
		return map[string]any{"documents": []any{}}, nil
	}
	rep := app.DocumentsOutil("liste", map[string]any{})
	if rep["erreur"] != nil {
		t.Fatalf("liste refusée : %v", rep)
	}
	rep = app.DocumentsOutil("formulaire", map[string]any{"type": "devis"})
	if rep["erreur"] != nil {
		t.Fatalf("formulaire refusé : %v", rep)
	}
	for _, interdite := range []string{"logo", "importer-theme",
		"suivi-importer-apercu", "rm", ""} {
		rep = app.DocumentsOutil(interdite, map[string]any{})
		if rep["erreur"] == nil {
			t.Fatalf("commande %q acceptée hors liste blanche", interdite)
		}
	}
	if len(appels) != 2 || appels[1][0] != "formulaire" ||
		appels[1][1] != "devis" {
		t.Fatalf("appels inattendus : %v", appels)
	}
}

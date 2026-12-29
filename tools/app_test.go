package main

import (
	"encoding/json"
	"strings"
	"testing"

	"marexgen/tools/internal/outils"
)

// Contrat de l'événement « progression » : {id, pourcent, etape}, rien d'autre.
func TestEvenementProgression(t *testing.T) {
	brut, err := json.Marshal(evenementProgression("hex", -1, "installation"))
	if err != nil {
		t.Fatal(err)
	}
	if got := string(brut); got != `{"etape":"installation","id":"hex","pourcent":-1}` {
		t.Fatalf("événement progression : %s", got)
	}
}

// Contrat de LicenceOutil : {id, nom, version, editeur, licence, enClair,
// source, texte}, texte officiel complet inchangé.
func TestLicencesContrat(t *testing.T) {
	app := &App{service: &outils.Service{Catalogue: []outils.Outil{{
		ID: "vlc", Nom: "VLC", Version: "3.0.24", Editeur: "VideoLAN",
		Licence: "GPLv2", EnClair: "Gratuit, même au travail.",
		Source:  "https://download.videolan.org/pub/videolan/vlc/3.0.24/",
		Adresse: "https://download.videolan.org/pub/videolan/vlc/3.0.24/win64/vlc-3.0.24-win64.zip",
		SHA256:  "fcf30850371ad10c9373cc4f0f4501e7dee49e3e9ae9f20c72fb2661a1ca6323",
	}}}}
	licences := app.Licences()
	if len(licences) != 1 {
		t.Fatalf("licences : %d", len(licences))
	}
	brut, err := json.Marshal(licences[0])
	if err != nil {
		t.Fatal(err)
	}
	var champs map[string]any
	if err := json.Unmarshal(brut, &champs); err != nil {
		t.Fatal(err)
	}
	attendus := []string{"id", "nom", "version", "editeur", "licence", "enClair", "source", "texte"}
	if len(champs) != len(attendus) {
		t.Fatalf("champs LicenceOutil : %v", champs)
	}
	for _, champ := range attendus {
		if _, ok := champs[champ]; !ok {
			t.Errorf("champ absent : %s", champ)
		}
	}
	if champs["id"] != "vlc" || champs["editeur"] != "VideoLAN" ||
		champs["licence"] != "GPLv2" || champs["enClair"] != "Gratuit, même au travail." ||
		champs["source"] != "https://download.videolan.org/pub/videolan/vlc/3.0.24/" {
		t.Fatalf("valeurs LicenceOutil : %v", champs)
	}
	texte, _ := champs["texte"].(string)
	if texte != outils.TexteLicence(app.service.Catalogue[0]) ||
		!strings.Contains(texte, "GNU GENERAL PUBLIC LICENSE") {
		t.Fatalf("texte officiel modifié ou incomplet : %.80q", texte)
	}
}

package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// Lot 14b : aller-retour des clés par moteur — NWS garde nws.cle, les
// autres utilisent recherche-<moteur>.cle, jamais la clé dans une réponse.
func TestCleMoteurAllerRetourEtStatut(t *testing.T) {
	dossier := t.TempDir()
	a := &App{}
	a.dossierApp = dossier

	// NWS : fichier historique conservé (jamais déplacé ni renommé).
	statut := a.MoteurEnregistrer("nws", "cle-nws-1234wxyz")
	if statut["indice"] != "••••wxyz" {
		t.Fatalf("indice = %v", statut["indice"])
	}
	if a.lireCleMoteur("nws") != "cle-nws-1234wxyz" {
		t.Fatal("aller-retour clé nws")
	}
	nwsChemin := filepath.Join(dossier, "secrets", "nws.cle")
	if _, err := os.Stat(nwsChemin); err != nil {
		t.Fatalf("nws.cle absent : %v", err)
	}

	// Un autre moteur : son propre fichier, le nws.cle reste en place.
	autre := a.MoteurEnregistrer("tavily", "cle-tvly-9999abcd")
	if autre["indice"] != "••••abcd" {
		t.Fatalf("indice tavily = %v", autre["indice"])
	}
	if _, err := os.Stat(filepath.Join(dossier, "secrets", "recherche-tavily.cle")); err != nil {
		t.Fatalf("recherche-tavily.cle absent : %v", err)
	}
	if _, err := os.Stat(nwsChemin); err != nil {
		t.Fatalf("nws.cle ne doit pas bouger : %v", err)
	}

	// Jamais la clé dans une réponse destinée au front.
	for _, rep := range []map[string]any{statut, autre, a.MoteurStatut("nws")} {
		for _, v := range rep {
			if s, ok := v.(string); ok &&
				(strings.Contains(s, "cle-nws-1234") || strings.Contains(s, "cle-tvly-9999")) {
				t.Fatalf("clé dans la réponse : %v", rep)
			}
		}
	}

	// Moteur inconnu refusé.
	if _, ok := a.MoteurStatut("google")["erreur"]; !ok {
		t.Fatal("moteur inconnu accepté")
	}

	// Suppression : fichier retiré, état « non enregistrée ».
	a.MoteurSupprimer("tavily")
	if _, err := os.Stat(filepath.Join(dossier, "secrets", "recherche-tavily.cle")); !os.IsNotExist(err) {
		t.Fatal("fichier tavily toujours là après suppression")
	}
	if en, _ := a.MoteurStatut("tavily")["enregistree"].(bool); en {
		t.Fatal("tavily encore enregistrée")
	}
}

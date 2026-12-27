package main

import (
	"strings"
	"testing"
)

// Lot 18-2 B : relais tableur allowlisté, ouverture PC par sélecteur.
func TestTableurBindingsRelayent(t *testing.T) {
	app := &App{dossierApp: t.TempDir()}
	var appels [][]string
	app.executerTableurFn = func(stdin []byte, args ...string) (map[string]any, error) {
		appels = append(appels, args)
		return map[string]any{"ok": true}, nil
	}
	if rep := app.TableurOutil("liste", map[string]any{}); rep["ok"] != true {
		t.Fatalf("liste non relayée : %v", rep)
	}
	if rep := app.TableurOutil("commande-interdite", nil); rep["erreur"] == nil {
		t.Fatalf("commande hors liste blanche acceptée : %v", rep)
	}
	app.dialogueDocument = func(titre string) (string, error) {
		return "/tmp/exemple.xlsx", nil
	}
	if rep := app.TableurOuvrirPC(); rep["ok"] != true {
		t.Fatalf("ouverture PC non relayée : %v", rep)
	}
	if len(appels) != 2 || appels[1][0] != "ouvrir" {
		t.Fatalf("appels inattendus : %v", appels)
	}
	// Original : chemin connu de Go seul, remis au service sur identifiant.
	app.executerTableurFn = func(stdin []byte, args ...string) (map[string]any, error) {
		if args[0] == "ouvrir" {
			return map[string]any{"reinscriptible": true}, nil
		}
		return map[string]any{"recu": string(stdin)}, nil
	}
	id, _ := app.TableurOuvrirPC()["origine"].(string)
	rep := app.TableurOutil("enregistrer-original", map[string]any{"origine": id, "chemin": "/etc/autre"})
	if recu, _ := rep["recu"].(string); !strings.Contains(recu, `"chemin":"/tmp/exemple.xlsx"`) {
		t.Fatalf("chemin de l'original : %v", rep)
	}
	if rep := app.TableurOutil("enregistrer-original", map[string]any{"origine": "x", "chemin": "/etc/autre"}); rep["erreur"] == nil {
		t.Fatalf("original inconnu accepté : %v", rep)
	}
	// Annulation du sélecteur : rien, pas d'erreur.
	app.dialogueDocument = func(titre string) (string, error) { return "", nil }
	if rep := app.TableurOuvrirPC(); len(rep) != 0 {
		t.Fatalf("annulation non silencieuse : %v", rep)
	}
}

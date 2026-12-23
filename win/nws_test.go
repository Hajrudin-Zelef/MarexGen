package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestCleNWSAllerRetourEtStatut(t *testing.T) {
	dossier := t.TempDir()
	a := &App{}
	a.dossierApp = dossier
	statut := a.NWSEnregistrer("cle-nws-1234wxyz", "https://nws.neva-ci.pro")
	if statut["indice"] != "••••wxyz" {
		t.Fatalf("indice = %v", statut["indice"])
	}
	if a.lireCleNWS() != "cle-nws-1234wxyz" {
		t.Fatal("aller-retour clé")
	}
	for _, v := range statut {
		if s, ok := v.(string); ok && strings.Contains(s, "cle-nws-1234") {
			t.Fatal("clé dans la réponse frontend")
		}
	}
	if _, err := os.Stat(filepath.Join(dossier, "parametres.json")); !os.IsNotExist(err) {
		t.Fatal("parametres.json ne doit pas être créé par la clé")
	}
}

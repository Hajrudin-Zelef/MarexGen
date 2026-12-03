package main

import (
	"encoding/base64"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// RED Vocal-1 : l'audio part en fichier, le tour demande à SAM de le
// transcrire lui-même (hex transcribe) — jamais d'hallucination silencieuse.

func petitWavBase64() string {
	// 44 octets d'en-tête WAV vide + 100 octets de silence : valide à décoder.
	b := append([]byte("RIFF----WAVEfmt "), make([]byte, 100)...)
	return base64.StdEncoding.EncodeToString(b)
}

func TestVocalSauveEtEnvoieTour(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.dossierVocaux = t.TempDir()
	res := app.EnvoyerVocal(petitWavBase64(), "webm", 7)
	if res.Erreur != "" {
		t.Fatalf("vocal valide : %+v", res)
	}
	if res.Fichier == "" {
		t.Fatal("chemin du fichier attendu")
	}
	contenu, err := os.ReadFile(res.Fichier)
	if err != nil {
		t.Fatalf("fichier non lisible : %v", err)
	}
	if base64.StdEncoding.EncodeToString(contenu) != petitWavBase64() {
		t.Fatal("contenu altéré à l'écriture")
	}
	cmd := pont.dernier()
	if cmd["name"] != "send" {
		t.Fatalf("un tour doit partir : %v", cmd)
	}
	texte, _ := cmd["texte"].(string)
	if !strings.Contains(texte, "hex transcribe") || !strings.Contains(texte, res.Fichier) {
		t.Fatalf("le tour doit ordonner la transcription du fichier : %q", texte)
	}
	if !strings.Contains(texte, "encoding") {
		t.Fatalf("la consigne doit imposer l'UTF-8 explicite (mojibake Windows sinon) : %q", texte)
	}
	if !strings.Contains(texte, "dis-le au lieu d'inventer") {
		t.Fatalf("repli honnête exigé : %q", texte)
	}
	if filepath.Ext(res.Fichier) != ".webm" {
		t.Fatalf("extension conservée : %q", res.Fichier)
	}
}

func TestVocalBase64Invalide(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.dossierVocaux = t.TempDir()
	avant := pont.compte()
	if res := app.EnvoyerVocal("!!!pas-du-base64!!!", "webm", 3); res.Erreur == "" {
		t.Fatalf("base64 invalide : erreur attendue, %+v", res)
	}
	if pont.compte() != avant {
		t.Fatal("aucun tour ne doit partir sur entrée invalide")
	}
}

func TestVocalVideOuTropGros(t *testing.T) {
	app, pont, _, _ := nouvelleAppDeTest(t)
	app.dossierVocaux = t.TempDir()
	avant := pont.compte()
	if res := app.EnvoyerVocal("", "webm", 0); res.Erreur == "" {
		t.Fatal("audio vide : erreur attendue")
	}
	// 21 Mo encodés → ~15,75 Mo décodés > plafond 15 Mo de données.
	gros := strings.Repeat("A", 21*1024*1024)
	if res := app.EnvoyerVocal(gros, "webm", 600); res.Erreur == "" {
		t.Fatal("audio trop gros : erreur attendue")
	}
	if res := app.EnvoyerVocal(petitWavBase64(), "exe", 3); res.Erreur == "" {
		t.Fatal("extension non audio : erreur attendue")
	}
	if pont.compte() != avant {
		t.Fatal("aucun tour ne doit partir sur entrée invalide")
	}
}

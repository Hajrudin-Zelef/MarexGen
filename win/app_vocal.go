package main

import (
	"crypto/rand"
	"encoding/base64"
	"fmt"
	"os"
	"path/filepath"
	"time"
)

// Vocal-1 : message audio transcrit par SAM lui-même pendant son tour.
//
// Le navigateur enregistre (webm/opus le plus souvent — la compatibilité exacte
// avec `hex transcribe` se vérifie sur la machine Windows ; le repli honnête
// ci-dessous couvre le cas contraire) ; Go sauve le fichier et envoie un tour
// qui ordonne la transcription. SAM ne doit jamais inventer le contenu d'un
// fichier illisible : la consigne l'exige explicitement.

// extensionsVocal : formats acceptés (refus du reste — jamais un .exe).
var extensionsVocal = map[string]bool{
	"webm": true, "ogg": true, "oga": true, "mp4": true,
	"m4a": true, "mp3": true, "wav": true, "flac": true,
}

// plafondVocalOctets : 15 Mo de données décodées (un vocal, pas une réunion —
// `hex meetings` couvre ce besoin).
const plafondVocalOctets = 15 * 1024 * 1024

// ResultatVocal : retour synchrone d'EnvoyerVocal.
type ResultatVocal struct {
	Fichier string `json:"fichier,omitempty"`
	Erreur  string `json:"erreur,omitempty"`
}

// EnvoyerVocal sauve l'audio (base64) dans dossierVocaux puis envoie un tour
// qui demande à SAM de le transcrire avec `hex transcribe` avant de répondre.
func (a *App) EnvoyerVocal(audioBase64, extension string, dureeSec int) ResultatVocal {
	if refus := a.refusLicence("travail"); refus != "" { // lot 19-3 : micro
		return ResultatVocal{Erreur: refus}
	}
	if !extensionsVocal[extension] {
		return ResultatVocal{Erreur: fmt.Sprintf("format audio refusé : %q", extension)}
	}
	donnees, err := base64.StdEncoding.DecodeString(audioBase64)
	if err != nil || len(donnees) == 0 {
		return ResultatVocal{Erreur: "audio illisible ou vide"}
	}
	if len(donnees) > plafondVocalOctets {
		return ResultatVocal{Erreur: "vocal trop long (plafond 15 Mo)"}
	}
	dossier := a.dossierVocaux
	if dossier == "" {
		dossier = "data/vocaux"
	}
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		return ResultatVocal{Erreur: "dossier vocaux inaccessible"}
	}
	var alea [4]byte
	if _, err := rand.Read(alea[:]); err != nil {
		return ResultatVocal{Erreur: "entropie indisponible"}
	}
	chemin := filepath.Join(dossier, fmt.Sprintf("vocal-%s-%x.%s",
		time.Now().Format("20060102-150405"), alea, extension))
	if err := os.WriteFile(chemin, donnees, 0o600); err != nil {
		return ResultatVocal{Erreur: "écriture du vocal impossible"}
	}
	absolu, err := filepath.Abs(chemin)
	if err != nil {
		absolu = chemin
	}
	a.envoyer(map[string]any{
		"name": "send",
		"texte": fmt.Sprintf("[message vocal joint : %s (%ds, .%s) — transcris-le avec "+
			"`hex transcribe \"%s\"` en précisant text=True, encoding='utf-8', errors='replace' "+
			"(sans ça, Windows décode en cp1252 et les accents deviennent du mojibake) "+
			"puis traite la transcription comme mon message. "+
			"Si le fichier est illisible, dis-le au lieu d'inventer.]",
			absolu, dureeSec, extension, absolu),
	})
	return ResultatVocal{Fichier: absolu}
}

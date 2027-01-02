package main

// Lot 18-9 : prix fournisseurs. Go ne fait que relayer vers
// src/prix.py (moteur unique : sites où l'on achète, recherche,
// historique, prix de vente), sur le modèle de DocumentsOutil.
// La clé de l'appli (clePourDocuments) prouve que l'appel vient de
// l'écran : « fournisseurs-ecrire » et « oublier » sont réservés à
// l'appli, le code de SAM ne peut pas les lancer par ce chemin.
// Le prix d'achat, la marge et le bénéfice ne sortent jamais d'ici
// vers un document : l'écran n'envoie au devis que désignation,
// détail, quantité et prix de vente.

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

// Les 9 commandes de prix.py, rien d'autre.
var commandesPrix = map[string]bool{
	"fournisseurs-lire":   true,
	"fournisseurs-ecrire": true, // appli seulement
	"chercher":            true,
	"lire":                true,
	"noter":               true,
	"historique":          true,
	"calculer":            true,
	"oublier":             true, // appli seulement
	"logos":               true,
}

// executerPrix lance src/prix.py (à côté de documents.py), données
// JSON sur stdin, une ligne JSON sur stdout, sans console Windows.
// Délai de 45 s : « chercher » lit plusieurs sites (35 s au plus
// côté prix.py).
func (a *App) executerPrix(stdin []byte, args ...string) (map[string]any, error) {
	defer chronoScript("prix.py", args)()
	if rep, fait, err := a.repondreVite("prix.py", stdin, args); fait {
		return rep, err
	}
	python := a.pythonMedia
	if python == "" {
		python = "python"
	}
	script := filepath.Join("src", "prix.py")
	if a.scriptMedia != "" {
		script = filepath.Join(filepath.Dir(a.scriptMedia), "prix.py")
	}
	ctx, annuler := context.WithTimeout(context.Background(), 45*time.Second)
	defer annuler()
	cmd := exec.CommandContext(ctx, python, append([]string{script}, args...)...)
	env := append(os.Environ(), "PYTHONIOENCODING=utf-8")
	if a.dossierApp != "" {
		env = append(env, "MAREXGEN_APP="+a.dossierApp)
	} else {
		env = append(env, a.envMedia...)
	}
	if cle := a.clePourDocuments(); cle != "" {
		env = append(env, "MAREXGEN_CLE_APPLI="+cle)
	}
	cmd.Env = env
	cmd.Dir = a.dirMedia
	if stdin != nil {
		cmd.Stdin = bytes.NewReader(stdin)
	}
	sansConsole(cmd)
	var errSortie bytes.Buffer
	sortie := sortieSuivie{relais: func(ligne map[string]any) {
		if a.emetteur != nil {
			a.emetteur.Emit("prix:suivi", ligne)
		}
	}}
	cmd.Stdout = &sortie
	cmd.Stderr = &errSortie
	err := cmd.Run()
	var rep map[string]any
	ligne := strings.TrimSpace(sortie.String())
	if i := strings.LastIndexByte(ligne, '\n'); i >= 0 {
		ligne = ligne[i+1:]
	}
	if ligne != "" {
		_ = json.Unmarshal([]byte(ligne), &rep)
	}
	if rep == nil {
		if ctx.Err() == context.DeadlineExceeded {
			return map[string]any{"erreur": "la recherche de prix a pris trop de temps, réessaie"},
				ctx.Err()
		}
		if err != nil {
			return map[string]any{"erreur": "prix.py indisponible"}, err
		}
		return map[string]any{"erreur": "réponse illisible de prix.py"},
			errors.New("réponse illisible")
	}
	return rep, nil
}

// sortieSuivie garde toute la sortie de prix.py et relaie chaque ligne
// « suivi » dès qu'elle est complète : l'écran se remplit site par site.
type sortieSuivie struct {
	bytes.Buffer
	lu     int
	relais func(map[string]any)
}

func (s *sortieSuivie) Write(p []byte) (int, error) {
	n, err := s.Buffer.Write(p)
	for {
		reste := s.Buffer.Bytes()[s.lu:]
		fin := bytes.IndexByte(reste, '\n')
		if fin < 0 {
			return n, err
		}
		s.lu += fin + 1
		var ligne map[string]any
		if json.Unmarshal(reste[:fin], &ligne) == nil && ligne["suivi"] != nil {
			s.relais(ligne)
		}
	}
}

// PrixOutil relaie une commande prix.py (liste blanche ci-dessus,
// données JSON sur stdin).
func (a *App) PrixOutil(commande string, donnees map[string]any) map[string]any {
	if !commandesPrix[commande] {
		return map[string]any{"erreur": "commande prix inconnue"}
	}
	// Lot 19-3 : lire/calculer permis licence finie, noter refusé,
	// réglages fournisseurs = réglages.
	categorie := "travail"
	switch commande {
	case "fournisseurs-lire", "chercher", "lire", "historique", "calculer", "logos":
		categorie = "lecture"
	case "fournisseurs-ecrire", "oublier":
		categorie = "reglages"
	}
	if refus := a.refusLicence(categorie); refus != "" {
		return map[string]any{"erreur": refus}
	}
	if donnees == nil {
		donnees = map[string]any{}
	}
	brut, err := json.Marshal(donnees)
	if err != nil {
		return map[string]any{"erreur": "données illisibles"}
	}
	rep, _ := a.executerPrix(brut, commande)
	return rep
}

package main

// Lot 13 : clé de recherche web — chiffrée DPAPI sous Windows
// (<données>/secrets/nws.cle), fichier 0600 ailleurs (dev/CI).
// La clé n'est jamais renvoyée au frontend ni journalisée.

import (
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"
)

func (a *App) cheminCleNWS() string {
	return filepath.Join(a.dossierDonnees(), "secrets", "nws.cle")
}

func (a *App) lireCleNWS() string {
	brut, err := os.ReadFile(a.cheminCleNWS())
	if err != nil {
		return ""
	}
	clair, err := dechiffrerDPAPI(brut)
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(clair))
}

// transmettreCleNWS : au démarrage du pont et après changement.
func (a *App) transmettreCleNWS(url string) {
	if a.pont == nil {
		return
	}
	a.envoyer(map[string]any{"name": "nws_cle", "cle": a.lireCleNWS(), "url": url})
}

// NWSStatut : seulement l'indice ••••XXXX, jamais la clé.
func (a *App) NWSStatut() map[string]any {
	cle := a.lireCleNWS()
	if cle == "" {
		return map[string]any{"enregistree": false}
	}
	indice := cle
	if len(cle) > 4 {
		indice = cle[len(cle)-4:]
	}
	return map[string]any{"enregistree": true, "indice": "••••" + indice}
}

func (a *App) NWSEnregistrer(cle, url string) map[string]any {
	cle = strings.TrimSpace(cle)
	if cle == "" {
		return map[string]any{"erreur": "clé vide"}
	}
	chiffre, err := chiffrerDPAPI([]byte(cle))
	if err != nil {
		return map[string]any{"erreur": "chiffrement impossible"}
	}
	if err := os.MkdirAll(filepath.Dir(a.cheminCleNWS()), 0o700); err != nil {
		return map[string]any{"erreur": "dossier secrets inaccessible"}
	}
	if err := os.WriteFile(a.cheminCleNWS(), chiffre, 0o600); err != nil {
		return map[string]any{"erreur": "écriture impossible"}
	}
	a.transmettreCleNWS(url)
	return a.NWSStatut()
}

func (a *App) NWSSupprimer(url string) map[string]any {
	_ = os.Remove(a.cheminCleNWS())
	a.transmettreCleNWS(url)
	return map[string]any{"enregistree": false}
}

// NWSTester : GET /health (sans clé) puis GET /rag/status (avec clé).
func (a *App) NWSTester(url, cle string) map[string]any {
	if url == "" {
		url = "https://nws.neva-ci.pro"
	}
	url = strings.TrimRight(url, "/")
	if cle == "" {
		cle = a.lireCleNWS()
	}
	client := &http.Client{Timeout: 15 * time.Second}
	for _, etape := range []struct {
		chemin string
		avec   bool
	}{{"/health", false}, {"/rag/status", true}} {
		req, err := http.NewRequest(http.MethodGet, url+etape.chemin, nil)
		if err != nil {
			return map[string]any{"ok": false, "message": "URL invalide"}
		}
		if etape.avec {
			req.Header.Set("Authorization", "Bearer "+cle)
		}
		rep, err := client.Do(req)
		if err != nil {
			return map[string]any{"ok": false, "message": "service injoignable"}
		}
		_, _ = io.Copy(io.Discard, rep.Body)
		rep.Body.Close()
		if rep.StatusCode < 200 || rep.StatusCode >= 300 {
			return map[string]any{"ok": false,
				"message": fmt.Sprintf("%s : erreur HTTP %d", etape.chemin, rep.StatusCode)}
		}
	}
	return map[string]any{"ok": true, "message": "OK — service joignable, clé acceptée"}
}

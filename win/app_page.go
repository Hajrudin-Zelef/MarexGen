package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
)

// Lot 14d : écran direct de page.py. Le service local écrit son état dans
// <données>/page/service.json {port, jeton, pid} ; le front ouvre ensuite un
// WebSocket binaire DIRECT vers le service (frames jpeg, aucun passage par
// le pont, le modèle ou les événements Wails). Ce binding est le seul canal
// par lequel le jeton atteint le front ; il n'est jamais journalisé.

// EcranPage : coordonnées du flux écran du service page.py. Champs vides =
// service absent (ou coffre verrouillé) : le front garde alors le
// comportement actuel (image data URL du direct browse).
type EcranPage struct {
	URL   string `json:"url"`
	Jeton string `json:"jeton"`
}

// etatServicePage : miroir du fichier écrit par le service.
type etatServicePage struct {
	Port  int    `json:"port"`
	Jeton string `json:"jeton"`
	Pid   int    `json:"pid"`
}

// EcranPageInfo lit <données>/page/service.json (dossierApp, le même dossier
// de données que le pont : MAREXGEN_APP) et rend l'URL WebSocket locale et
// le jeton. Coffre verrouillé, fichier absent/illisible/invalide : résultat
// vide, sans erreur — le repli est le comportement normal, pas une panne.
func (a *App) EcranPageInfo() EcranPage {
	if a.coffreVerrouille() || a.dossierApp == "" {
		return EcranPage{}
	}
	brut, err := os.ReadFile(filepath.Join(a.dossierApp, "page", "service.json"))
	if err != nil {
		return EcranPage{}
	}
	var etat etatServicePage
	if json.Unmarshal(brut, &etat) != nil {
		return EcranPage{}
	}
	if etat.Port < 1 || etat.Port > 65535 || etat.Jeton == "" {
		return EcranPage{}
	}
	return EcranPage{
		URL:   fmt.Sprintf("ws://127.0.0.1:%d/ecran", etat.Port),
		Jeton: etat.Jeton,
	}
}

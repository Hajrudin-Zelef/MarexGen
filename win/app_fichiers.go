package main

import (
	"net/http"
	"strings"

	"marexgen/win/fichiers"
)

// Lot 14j-1 : accès aux fichiers locaux par identifiant (jamais de chemin libre
// depuis le frontend), aperçu, téléchargement, « Ouvrir avec » et « Afficher
// dans le dossier ».

func (a *App) registreFichiers() *fichiers.Registre {
	if a.regFichiers == nil {
		a.regFichiers = fichiers.NouveauRegistre()
	}
	return a.regFichiers
}

// marquerFichiersChoisis : fichiers choisis ou déposés par l'utilisateur
// (sélecteur Windows, dépôt runtime.OnFileDrop).
func (a *App) marquerFichiersChoisis(chemins []string) {
	reg := a.registreFichiers()
	for _, chemin := range chemins {
		reg.MarquerChoisi(chemin)
	}
}

// observerFichiers : Go enregistre les chemins de confiance venant du pont
// (session rouverte : bloc joint utilisateur + cartes fichier des réponses
// assistant ; tour_fin : liste "fichiers" de la réponse finale de SAM).
// Jamais les cartes d'un message utilisateur, jamais un chemin du frontend.
func (a *App) observerFichiers(nom string, ev map[string]any) {
	reg := a.registreFichiers()
	switch nom {
	case "tour_fin":
		switch liste := ev["fichiers"].(type) {
		case []string:
			for _, chemin := range liste {
				_, _ = reg.MarquerVu(chemin)
			}
		case []any:
			for _, item := range liste {
				if chemin, ok := item.(string); ok {
					_, _ = reg.MarquerVu(chemin)
				}
			}
		}
	case "session_chargee":
		var messages []map[string]any
		switch v := ev["messages"].(type) {
		case []map[string]any:
			messages = v
		case []any:
			for _, item := range v {
				if m, ok := item.(map[string]any); ok {
					messages = append(messages, m)
				}
			}
		}
		for _, m := range messages {
			contenu, _ := m["content"].(string)
			role, _ := m["role"].(string)
			if role == "assistant" {
				for _, chemin := range fichiers.ExtraireCartesFichier(contenu) {
					_, _ = reg.MarquerVu(chemin)
				}
				continue
			}
			if role != "user" {
				continue
			}
			for _, chemin := range fichiers.ExtraireJoints(contenu) {
				_, _ = reg.MarquerVu(chemin)
			}
		}
	}
}

// fichierHandler : GET /fichier/<identifiant>, servi par l'AssetServer de
// Wails. Aucune autre route n'est ouverte ici.
func (a *App) fichierHandler() http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		const prefixe = "/fichier/"
		if !strings.HasPrefix(r.URL.Path, prefixe) {
			http.NotFound(w, r)
			return
		}
		id := strings.TrimPrefix(r.URL.Path, prefixe)
		if id == "" || strings.Contains(id, "/") {
			http.NotFound(w, r)
			return
		}
		a.registreFichiers().Servir(w, r, id)
	})
}

// ApercuFichier : métadonnées + texte éventuellement décodé (UTF-8, UTF-16,
// Windows-1252). Les images et PDF restent servis par /fichier/<id>.
func (a *App) ApercuFichier(id string) fichiers.Apercu {
	return a.registreFichiers().Apercu(id)
}

// TelechargerFichier : fenêtre Windows « Enregistrer sous » (dialogue posé par
// main), puis copie réelle via temporaire du même dossier. La confirmation
// d'écrasement est celle du dialogue Windows natif.
func (a *App) TelechargerFichier(id string) Resultat {
	reg := a.registreFichiers()
	if _, _, err := reg.Resoudre(id); err != nil {
		return Resultat{Erreur: "fichier introuvable"}
	}
	if a.dialogueEnregistrement == nil {
		return Resultat{Erreur: "dialogue d'enregistrement indisponible"}
	}
	dest, err := a.dialogueEnregistrement(reg.Nom(id))
	if err != nil {
		return Resultat{Erreur: "enregistrement impossible : " + err.Error()}
	}
	if strings.TrimSpace(dest) == "" {
		return Resultat{}
	}
	if err := reg.CopierVers(id, dest); err != nil {
		return Resultat{Erreur: err.Error()}
	}
	return Resultat{Valeur: dest}
}

// OuvrirAvec : uniquement sur clic utilisateur. Refusé pour les extensions
// exécutables (seul « Afficher dans le dossier » reste possible).
func (a *App) OuvrirAvec(id string) Resultat {
	reg := a.registreFichiers()
	chemin, _, err := reg.Resoudre(id)
	if err != nil {
		return Resultat{Erreur: "fichier introuvable"}
	}
	// Le nom affiché ET le fichier réel (un lien peut mener à un exécutable).
	if fichiers.Executable(reg.Nom(id)) || fichiers.Executable(chemin) {
		return Resultat{Erreur: "fichier exécutable : pas d'Ouvrir avec"}
	}
	fn := a.ouvrirAvecFichier
	if fn == nil {
		fn = fichiers.OuvrirAvecPlateforme
	}
	if err := fn(chemin); err != nil {
		return Resultat{Erreur: err.Error()}
	}
	return Resultat{Valeur: chemin}
}

// AfficherDansDossier : explorer.exe /select,<chemin> sans fenêtre console.
func (a *App) AfficherDansDossier(id string) Resultat {
	reg := a.registreFichiers()
	chemin, _, err := reg.Resoudre(id)
	if err != nil {
		return Resultat{Erreur: "fichier introuvable"}
	}
	fn := a.afficherFichier
	if fn == nil {
		fn = fichiers.AfficherDansDossierPlateforme
	}
	if err := fn(chemin); err != nil {
		return Resultat{Erreur: err.Error()}
	}
	return Resultat{Valeur: chemin}
}

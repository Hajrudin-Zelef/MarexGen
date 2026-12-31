package main

// Lot 19-20 : volet Mémoire > Classeur. Go relaie seulement les commandes
// au pont (src/bridge.py) ; le code Python valide et écrit les fiches.
// Aucun chemin de fichier ne vient du frontend : seulement une clé
// "<rayon>/<nom>" et un identifiant de corbeille, tous deux validés côté pont.

func (a *App) reponseClasseur(cmd map[string]any) map[string]any {
	rep := a.appeler(cmd)
	if rep == nil {
		return map[string]any{"erreur": "Le classeur ne répond pas pour le moment."}
	}
	if nom, _ := rep["name"].(string); nom == "erreur" {
		message, _ := rep["message"].(string)
		if message == "" {
			message = "Le classeur n'a pas pu répondre."
		}
		return map[string]any{"erreur": message}
	}
	return rep
}

// ClasseurLister : fiches filtrées (recherche, rayon) + comptages + corbeille.
func (a *App) ClasseurLister(recherche string, rayon string) map[string]any {
	return a.reponseClasseur(map[string]any{
		"name": "classeur_lister", "recherche": recherche, "rayon": rayon,
	})
}

// ClasseurLire : une fiche complète avec ses faits numérotés.
func (a *App) ClasseurLire(cle string) map[string]any {
	return a.reponseClasseur(map[string]any{"name": "classeur_lire", "cle": cle})
}

// ClasseurCorriger : corrige un fait (texte, origine, date facultative).
func (a *App) ClasseurCorriger(cle string, index int, texte string,
	origine string, date string) map[string]any {
	return a.reponseClasseur(map[string]any{
		"name": "classeur_corriger", "cle": cle, "index": index,
		"texte": texte, "origine": origine, "date": date,
	})
}

// ClasseurFaitSupprimer : efface un fait de la fiche.
func (a *App) ClasseurFaitSupprimer(cle string, index int) map[string]any {
	return a.reponseClasseur(map[string]any{
		"name": "classeur_fait_supprimer", "cle": cle, "index": index,
	})
}

// ClasseurRenommer : change le titre affiché de la fiche.
func (a *App) ClasseurRenommer(cle string, titre string) map[string]any {
	return a.reponseClasseur(map[string]any{
		"name": "classeur_renommer", "cle": cle, "titre": titre,
	})
}

// ClasseurPrivee : « Privée : jamais envoyée à l'IA ».
func (a *App) ClasseurPrivee(cle string, privee bool) map[string]any {
	return a.reponseClasseur(map[string]any{
		"name": "classeur_privee", "cle": cle, "privee": privee,
	})
}

// ClasseurSupprimer : met la fiche à la corbeille (30 jours).
func (a *App) ClasseurSupprimer(cle string) map[string]any {
	return a.reponseClasseur(map[string]any{"name": "classeur_supprimer", "cle": cle})
}

// ClasseurRestaurer : récupère une fiche de la corbeille.
func (a *App) ClasseurRestaurer(corbeille string) map[string]any {
	return a.reponseClasseur(map[string]any{
		"name": "classeur_restaurer", "corbeille": corbeille,
	})
}

// ClasseurAnnulerNote : annule une note prise par SAM (ligne « Annuler »).
func (a *App) ClasseurAnnulerNote(noteID string) map[string]any {
	return a.reponseClasseur(map[string]any{
		"name": "classeur_annuler_note", "note_id": noteID,
	})
}

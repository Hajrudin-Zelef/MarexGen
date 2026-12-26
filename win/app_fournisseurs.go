package main

// Lot 15 : clés des fournisseurs d'IA saisies dans l'appli — chiffrées DPAPI
// sous Windows (<données>/secrets/fournisseur-<id>.cle, 0600), même mécanisme
// que les clés de recherche (recherche.go). Go stocke et transmet au pont
// (RAM seulement, jamais sur disque côté pont) ; une clé d'appli passe avant
// celle du coffre, et supprimer le fichier revient à la clé du coffre.
// coffre.enc n'est jamais lu ni réécrit ici.
//
// La clé ne ressort JAMAIS vers le front : seul l'indice ••••XXXX (4 derniers
// caractères au plus). Aucune clé dans les journaux ni les erreurs.

import (
	"os"
	"path/filepath"
	"strings"
	"time"
	"unicode"
)

// Liste fermée des fournisseurs (brief lot 15 §2-3) : 5 en ligne, 5 locaux.
var fournisseursConnus = []string{
	"deepseek", "openrouter", "opencode", "freeai", "freellmapi",
	"llamacpp", "ollama", "lmstudio", "strata", "basalt",
}

func fournisseurConnu(id string) bool {
	for _, f := range fournisseursConnus {
		if f == id {
			return true
		}
	}
	return false
}

// Taille bornée : une vraie clé fait quelques dizaines de caractères ; au-delà
// c'est un collage accidentel, refusé sans écho de la valeur.
const tailleMaxCleFournisseur = 1024

// Délais des relais vers le pont (variables : tests).
var (
	delaiFournisseursEtat = 30 * time.Second
	// Tester peut attendre une IA locale lente (première réponse).
	delaiFournisseurTester = 90 * time.Second
)

func (a *App) cheminCleFournisseur(id string) string {
	return filepath.Join(a.dossierDonnees(), "secrets", "fournisseur-"+id+".cle")
}

func (a *App) lireCleFournisseur(id string) string {
	cle, _ := a.lireCleEtHote(id)
	return cle
}

// Le fichier contient la clé puis, sur la 2e ligne, l'hôte pour lequel elle a
// été saisie : après un redémarrage, elle ne peut toujours pas partir ailleurs.
func (a *App) lireCleEtHote(id string) (string, string) {
	brut, err := os.ReadFile(a.cheminCleFournisseur(id))
	if err != nil {
		return "", ""
	}
	clair, err := dechiffrerDPAPI(brut)
	if err != nil {
		return "", ""
	}
	cle, hote, _ := strings.Cut(strings.TrimSpace(string(clair)), "\n")
	return strings.TrimSpace(cle), strings.TrimSpace(hote)
}

// transmettreFournisseur : vers le pont (RAM seulement) — sans pont, sans effet.
// cle vide = revenir à la clé du coffre côté pont.
func (a *App) transmettreFournisseur(id, cle, hote string) {
	if a.pont == nil {
		return
	}
	a.envoyer(map[string]any{"name": "fournisseurs_cles",
		"cles": map[string]any{id: map[string]any{"cle": cle, "hote": hote}}})
}

// FournisseursCles : après auth et réauth (pont relancé = environnement
// vierge), transmet TOUTES les clés d'appli déchiffrables au pont — en RAM
// seulement. Branché aux mêmes endroits que RechercheCles (app.go).
func (a *App) FournisseursCles() {
	cles := map[string]any{}
	for _, id := range fournisseursConnus {
		if c, hote := a.lireCleEtHote(id); c != "" {
			cles[id] = map[string]any{"cle": c, "hote": hote}
		}
	}
	if len(cles) == 0 || a.pont == nil {
		return
	}
	a.envoyer(map[string]any{"name": "fournisseurs_cles", "cles": cles})
}

// FournisseurCleStatut : seulement l'indice ••••XXXX, jamais la clé.
func (a *App) FournisseurCleStatut(id string) map[string]any {
	if !fournisseurConnu(id) {
		return map[string]any{"erreur": "fournisseur inconnu"}
	}
	cle := a.lireCleFournisseur(id)
	if cle == "" {
		return map[string]any{"enregistree": false, "indice": "", "source": ""}
	}
	return map[string]any{"enregistree": true, "indice": indiceCle(cle),
		"source": "appli"}
}

// FournisseurCleEnregistrer : chiffre (DPAPI) dans
// secrets/fournisseur-<id>.cle (0600, écriture atomique) puis transmet au
// pont pour la RAM. Renvoie le statut (indice seul) ou {erreur}.
// hote : hôte de l'URL affichée au moment de la saisie.
func (a *App) FournisseurCleEnregistrer(id, cle, hote string) map[string]any {
	if !fournisseurConnu(id) {
		return map[string]any{"erreur": "fournisseur inconnu"}
	}
	cle = strings.TrimSpace(cle)
	if cle == "" {
		return map[string]any{"erreur": "clé vide"}
	}
	if len(cle) > tailleMaxCleFournisseur {
		return map[string]any{"erreur": "clé trop longue"}
	}
	// Une clé ne contient ni espace ni caractère de contrôle : un collage
	// multiligne est une erreur de saisie, pas une clé.
	if strings.ContainsFunc(cle, func(r rune) bool {
		return unicode.IsSpace(r) || unicode.IsControl(r)
	}) {
		return map[string]any{"erreur": "clé invalide"}
	}
	hote = strings.ToLower(strings.TrimSpace(hote))
	if hote == "" || len(hote) > 253 || strings.ContainsFunc(hote, func(r rune) bool {
		return unicode.IsSpace(r) || unicode.IsControl(r)
	}) {
		return map[string]any{"erreur": "adresse du fournisseur illisible"}
	}
	chiffre, err := chiffrerDPAPI([]byte(cle + "\n" + hote))
	if err != nil {
		return map[string]any{"erreur": "chiffrement impossible"}
	}
	chemin := a.cheminCleFournisseur(id)
	dossier := filepath.Dir(chemin)
	if err := os.MkdirAll(dossier, 0o700); err != nil {
		return map[string]any{"erreur": "dossier secrets inaccessible"}
	}
	// Écriture atomique : temporaire 0600 dans le même dossier, puis renommage
	// — un arrêt en pleine écriture ne laisse jamais une clé tronquée.
	tmp, err := os.CreateTemp(dossier, ".fournisseur-*.tmp")
	if err != nil {
		return map[string]any{"erreur": "écriture impossible"}
	}
	nomTmp := tmp.Name()
	defer os.Remove(nomTmp) // sans effet après renommage réussi
	if err := tmp.Chmod(0o600); err != nil {
		tmp.Close()
		return map[string]any{"erreur": "écriture impossible"}
	}
	if _, err := tmp.Write(chiffre); err != nil {
		tmp.Close()
		return map[string]any{"erreur": "écriture impossible"}
	}
	if err := tmp.Close(); err != nil {
		return map[string]any{"erreur": "écriture impossible"}
	}
	if err := os.Rename(nomTmp, chemin); err != nil {
		return map[string]any{"erreur": "écriture impossible"}
	}
	// Transmise au pont pour la RAM (elle passe avant celle du coffre).
	a.transmettreFournisseur(id, cle, hote)
	return a.FournisseurCleStatut(id)
}

// FournisseurCleSupprimer : retire le fichier d'appli — le fournisseur
// retombe sur la clé du coffre (jamais touché). Transmet "" au pont.
func (a *App) FournisseurCleSupprimer(id string) map[string]any {
	if !fournisseurConnu(id) {
		return map[string]any{"erreur": "fournisseur inconnu"}
	}
	_ = os.Remove(a.cheminCleFournisseur(id))
	a.transmettreFournisseur(id, "", "")
	return map[string]any{"enregistree": false, "indice": "", "source": ""}
}

// champsCleInterdits : défense en profondeur — si le pont renvoyait un jour
// une clé par erreur, elle est retirée avant le front.
var champsCleInterdits = []string{
	"cle", "key", "api_key", "apiKey", "token", "secret", "password",
	"motDePasse",
}

func retirerCles(m map[string]any) {
	for _, champ := range champsCleInterdits {
		delete(m, champ)
	}
}

// fusionnerIndiceAppli complète une entrée fournisseur du pont avec
// l'indice/source de la clé d'appli (fichier DPAPI) quand le pont ne les a
// pas : on remplit les vides, on n'écrase jamais une valeur présente, et
// jamais avec du vide. La clé elle-même n'est jamais ajoutée.
func (a *App) fusionnerIndiceAppli(entree map[string]any, id string) {
	retirerCles(entree)
	if !fournisseurConnu(id) {
		return
	}
	cle := a.lireCleFournisseur(id)
	if cle == "" {
		return
	}
	if s, _ := entree["indice"].(string); s == "" {
		entree["indice"] = indiceCle(cle)
	}
	if s, _ := entree["source"].(string); s == "" {
		entree["source"] = "appli"
	}
	// Une clé d'appli existe : le fait est certain côté Go.
	entree["enregistree"] = true
}

// FournisseursEtat : relaie la commande fournisseurs_etat du pont (états,
// URL, modèles, indice/source connus du pont) et complète indice/source
// depuis les fichiers DPAPI. Pont absent ou muet : {fournisseurs: []}.
func (a *App) FournisseursEtat() map[string]any {
	if a.pont == nil {
		return map[string]any{"fournisseurs": []any{}}
	}
	rep := a.appelerAvecDelai(
		map[string]any{"name": "fournisseurs_etat"}, delaiFournisseursEtat)
	if rep == nil {
		return map[string]any{"fournisseurs": []any{}}
	}
	retirerCles(rep)
	switch fournisseurs := rep["fournisseurs"].(type) {
	case []any:
		for _, brut := range fournisseurs {
			entree, ok := brut.(map[string]any)
			if !ok {
				continue
			}
			id, _ := entree["id"].(string)
			if id == "" {
				id, _ = entree["fournisseur"].(string)
			}
			a.fusionnerIndiceAppli(entree, id)
		}
	case map[string]any:
		for id, brut := range fournisseurs {
			if entree, ok := brut.(map[string]any); ok {
				a.fusionnerIndiceAppli(entree, id)
			}
		}
	default:
		rep["fournisseurs"] = []any{}
	}
	return rep
}

// FournisseurTester : relaie le test au pont (catalogue + très courte demande,
// brief §4) avec un délai long pour les IA locales lentes. Pont absent ou
// muet : état Injoignable, message explicite.
func (a *App) FournisseurTester(id string) map[string]any {
	if !fournisseurConnu(id) {
		return map[string]any{"fournisseur": id, "statut": "injoignable",
			"etat": "Injoignable", "message": "fournisseur inconnu"}
	}
	if a.pont == nil {
		return map[string]any{"fournisseur": id, "statut": "injoignable",
			"etat": "Injoignable", "message": "pont indisponible"}
	}
	rep := a.appelerAvecDelai(
		map[string]any{"name": "fournisseur_tester", "fournisseur": id},
		delaiFournisseurTester)
	if rep == nil {
		return map[string]any{"fournisseur": id, "statut": "injoignable",
			"etat": "Injoignable", "message": "pont indisponible"}
	}
	retirerCles(rep)
	if _, ok := rep["fournisseur"]; !ok {
		rep["fournisseur"] = id
	}
	return rep
}

package main

// Lot 17 : actualités — bindings de l'écran et des paramètres vers le
// moteur win/actualites. Le réglage vit côté Go (<données>/actualites/,
// écriture atomique), pas dans parametres.json du pont : le moteur doit
// le lire même pont arrêté, et l'interrupteur coupe le relevé sans
// dépendre de Python.
//
// Coffre verrouillé (motDePasse == "") : ni relevé, ni affichage — tous
// les bindings refusent. Les adresses d'images servies à l'écran sont
// locales à jeton (serveur média) ; aucune adresse distante d'image ne
// part vers le frontend.

import (
	"context"
	"path/filepath"
	"time"

	"marexgen/win/actualites"
)

// actualitesMoteur : moteur créé à la première demande (dossierApp est
// posé par main avant OnStartup).
func (a *App) actualitesMoteur() *actualites.Moteur {
	a.actualitesMu.Lock()
	defer a.actualitesMu.Unlock()
	if a.moteurActualites == nil {
		dossier := filepath.Join(a.dossierApp, "actualites")
		moteur := actualites.NouveauMoteur(dossier, func(nom string, donnees ...any) {
			if a.emetteur != nil {
				a.emetteur.Emit(nom, donnees...)
			}
		})
		moteur.Deverrouille = func() bool {
			a.mu.Lock()
			defer a.mu.Unlock()
			return a.motDePasse != ""
		}
		moteur.FenetreCachee = func() bool {
			return a.fenetre != nil && a.fenetre.estCache()
		}
		a.moteurActualites = moteur
	}
	return a.moteurActualites
}

// demarrerActualites : boucle de relevé, lancée par main à OnStartup
// (pas à la création paresseuse : les tests ne relèvent aucun vrai flux).
func (a *App) demarrerActualites() {
	moteur := a.actualitesMoteur()
	a.actualitesMu.Lock()
	if a.stopActualites != nil {
		a.actualitesMu.Unlock()
		return
	}
	a.stopActualites = make(chan struct{})
	stop := a.stopActualites
	a.actualitesMu.Unlock()
	moteur.Demarrer(stop)
}

func (a *App) arreterActualites() {
	a.actualitesMu.Lock()
	stop := a.stopActualites
	a.stopActualites = nil
	moteur := a.moteurActualites
	a.actualitesMu.Unlock()
	if stop != nil {
		close(stop)
	}
	if moteur != nil {
		// Attend les travaux de fond et écrit l'état différé
		// (lot 17, corrections 6 et 14).
		moteur.Fermer()
	}
}

func (a *App) coffreVerrouille() bool {
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.motDePasse == ""
}

// etatActualitesDTO : état du moteur nettoyé pour l'écran — images et
// logos en adresses locales à jeton, champs internes retirés.
func (a *App) etatActualitesDTO() actualites.Etat {
	etat := a.actualitesMoteur().Etat()
	if etat.Verrouille {
		return etat
	}
	moteur := a.actualitesMoteur()
	for i := range etat.Articles {
		article := &etat.Articles[i]
		if article.ImageFichier != "" {
			if adresse, err := a.serveurMedia().URLActualite(moteur.CheminImage(article.ImageFichier), article.ImageType); err == nil {
				article.Image = adresse
			}
		}
		article.ImagesCandidates = nil
		article.ImageFichier = ""
		article.ImageType = ""
		article.OgEssayee = false
		article.ImageEchec = time.Time{}
		article.PremierVu = time.Time{}
	}
	for i := range etat.Sources {
		source := &etat.Sources[i]
		if source.LogoFichier != "" {
			if adresse, err := a.serveurMedia().URLActualite(moteur.CheminImage(source.LogoFichier), source.LogoType); err == nil {
				source.Logo = adresse
			}
		}
		source.ETag = ""
		source.Modifie = ""
		source.Echecs = 0
		source.ProchainEssai = time.Time{}
		source.LogoFichier = ""
		source.LogoType = ""
		source.LogoDate = time.Time{}
		source.LogoEchec = time.Time{}
	}
	if etat.Articles == nil {
		etat.Articles = []actualites.Article{}
	}
	if etat.Sources == nil {
		etat.Sources = []actualites.Source{}
	}
	return etat
}

// ActualitesEtat : photographie pour l'écran (cache disque d'abord, donc
// aussi sans internet) et la pastille de la barre latérale.
func (a *App) ActualitesEtat() actualites.Etat {
	return a.etatActualitesDTO()
}

// ActualitesActualiser : bouton Actualiser (au plus 1 fois par 30 s,
// borné côté moteur). Vrai si un relevé part.
func (a *App) ActualitesActualiser() bool {
	if a.coffreVerrouille() {
		return false
	}
	return a.actualitesMoteur().Actualiser()
}

// ActualitesMarquerVues : ouverture de l'écran, pastille à zéro.
func (a *App) ActualitesMarquerVues() {
	if a.coffreVerrouille() {
		return
	}
	a.actualitesMoteur().MarquerVues()
}

// ActualitesOuvrir : clic sur une carte — article marqué ouvert (titre
// grisé) et ouvert dans le navigateur par OuvrirLien. L'adresse vient du
// moteur, jamais de l'écran.
func (a *App) ActualitesOuvrir(id string) {
	if a.coffreVerrouille() {
		return
	}
	if adresse := a.actualitesMoteur().MarquerOuvert(id); adresse != "" {
		a.OuvrirLien(adresse)
	}
}

// ActualitesMasquer : « Pas intéressé » et son Annuler.
func (a *App) ActualitesMasquer(id string, masque bool) {
	if a.coffreVerrouille() {
		return
	}
	a.actualitesMoteur().Masquer(id, masque)
}

// ActualitesImage : carte devenue visible sans image — téléchargement
// par Go (candidates du flux, sinon og:image une seule fois), adresse
// locale à jeton en retour, erreur vide si pas d'image.
func (a *App) ActualitesImage(id string) Resultat {
	if a.coffreVerrouille() {
		return Resultat{Erreur: "coffre verrouillé"}
	}
	moteur := a.actualitesMoteur()
	nom, typeImage := moteur.ImageArticle(context.Background(), id)
	if nom == "" {
		return Resultat{}
	}
	adresse, err := a.serveurMedia().URLActualite(moteur.CheminImage(nom), typeImage)
	if err != nil {
		return Resultat{}
	}
	return Resultat{Valeur: adresse}
}

// ── Paramètres > Actualités ─────────────────────────────────────────────────

// ActualitesDefinirActif : interrupteur général.
func (a *App) ActualitesDefinirActif(actif bool) actualites.Etat {
	if !a.coffreVerrouille() {
		a.actualitesMoteur().DefinirActif(actif)
	}
	return a.etatActualitesDTO()
}

// ActualitesSourceActif : case d'une source.
func (a *App) ActualitesSourceActif(id string, actif bool) actualites.Etat {
	if !a.coffreVerrouille() {
		a.actualitesMoteur().DefinirSourceActif(id, actif)
	}
	return a.etatActualitesDTO()
}

// ResultatAjoutSource : état après ajout, ou erreur à afficher.
type ResultatAjoutSource struct {
	Etat   actualites.Etat `json:"etat"`
	Erreur string          `json:"erreur,omitempty"`
}

// ActualitesAjouterSource : adresse + sujet, flux testé avant d'être gardé.
func (a *App) ActualitesAjouterSource(adresse, categorie string) ResultatAjoutSource {
	if a.coffreVerrouille() {
		return ResultatAjoutSource{Etat: a.etatActualitesDTO(), Erreur: "coffre verrouillé"}
	}
	ctx, annuler := context.WithTimeout(context.Background(), 15*time.Second)
	defer annuler()
	if err := a.actualitesMoteur().AjouterSource(ctx, adresse, categorie); err != nil {
		return ResultatAjoutSource{Etat: a.etatActualitesDTO(), Erreur: err.Error()}
	}
	return ResultatAjoutSource{Etat: a.etatActualitesDTO()}
}

// ActualitesRetirerSource : seulement les flux ajoutés à la main.
func (a *App) ActualitesRetirerSource(id string) ResultatAjoutSource {
	if a.coffreVerrouille() {
		return ResultatAjoutSource{Etat: a.etatActualitesDTO(), Erreur: "coffre verrouillé"}
	}
	if err := a.actualitesMoteur().RetirerSource(id); err != nil {
		return ResultatAjoutSource{Etat: a.etatActualitesDTO(), Erreur: err.Error()}
	}
	return ResultatAjoutSource{Etat: a.etatActualitesDTO()}
}

// ActualitesReinitialiserSources : « Remettre la liste d'origine ».
func (a *App) ActualitesReinitialiserSources() actualites.Etat {
	if !a.coffreVerrouille() {
		a.actualitesMoteur().ReinitialiserSources()
	}
	return a.etatActualitesDTO()
}

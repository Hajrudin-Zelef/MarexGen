package main

// Lot 16C, partie backend : bindings « Présence de SAM » vers le
// moteur win/presence. Le moteur décide quand un message part ;
// fenêtre visible = événement Wails « presence:message », fenêtre
// cachée = bulle Windows silencieuse (jamais de son, jamais de
// vol de focus, une seule en attente — voir win/presence).
//
//   - PresenceReglages() presence.Reglages
//   - PresenceDefinirReglages(r presence.Reglages) presence.Reglages
//   - PresencePause(mode string) presence.Reglages ("1h"|"demain"|"reprendre")
//   - PresenceFermer(id string)
//   - PresencePasInteresse(id string)
//   - PresenceEtatSam(actif bool)
//
// Coffre verrouillé : aucun message (garde dans le moteur) et
// aucune écriture de réglages ; la lecture des réglages reste
// possible (ce ne sont pas des données personnelles, et l'écran
// des paramètres ne doit pas écraser les vrais réglages avec des
// défauts après le déverrouillage).
//
// SAM occupé : le signal le plus fiable est l'état remonté par
// l'écran (PresenceEtatSam : répond, écoute, parle — la synthèse
// vocale et la dictée vivent côté écran), cumulé avec le tour en
// cours côté Go (tour_debut/tour_fin du pont, borné à 10 min).

import (
	"path/filepath"
	"strings"
	"time"

	"marexgen/win/presence"
)

// presenceMoteur : moteur créé à la première demande, dossier
// <données>/presence.
func (a *App) presenceMoteur() *presence.Moteur {
	a.presenceMu.Lock()
	defer a.presenceMu.Unlock()
	if a.moteurPresence == nil {
		a.moteurPresence = presence.NouveauMoteur(
			filepath.Join(a.dossierDonnees(), "presence"),
			presence.Dependances{
				Articles:      a.articlesPresence,
				Afficher:      a.afficherPresence,
				Notifier:      a.notifierPresence,
				FenetreCachee: func() bool { return a.fenetre != nil && a.fenetre.estCache() },
				Deverrouille:  func() bool { return !a.coffreVerrouille() },
				PleinEcran:    func() (bool, error) { return a.monPC().PleinEcran() },
				MicroCamera:   microOuCameraUtilises,
				Inactivite:    dureeInactivite,
				AppliOuverte:  processusPremierPlan,
				AlerteRecente: a.alerteRecentePresence,
				SamActif:      a.tourEnCoursPresence,
			})
	}
	return a.moteurPresence
}

// demarrerPresence : boucle du moteur, lancée par main à OnStartup
// avec le même canal d'arrêt que la collecte système.
func (a *App) demarrerPresence(stop <-chan struct{}) {
	a.presenceMoteur().Demarrer(stop)
}

// PresenceReglages : préférences en vigueur pour Paramètres.
func (a *App) PresenceReglages() presence.Reglages {
	return a.presenceMoteur().Reglages()
}

// PresenceDefinirReglages : persiste les préférences (coffre
// verrouillé : rien n'est écrit, réglages en vigueur rendus).
func (a *App) PresenceDefinirReglages(r presence.Reglages) presence.Reglages {
	if a.coffreVerrouille() {
		return a.PresenceReglages()
	}
	return a.presenceMoteur().DefinirReglages(r)
}

// PresencePause : "1h", "demain" ou "reprendre".
func (a *App) PresencePause(mode string) presence.Reglages {
	if a.coffreVerrouille() {
		return a.PresenceReglages()
	}
	return a.presenceMoteur().Pause(mode)
}

// PresenceFermer : bulle fermée à l'écran.
func (a *App) PresenceFermer(id string) {
	a.presenceMoteur().Fermer(id)
}

// PresencePasInteresse : ferme et ne repropose plus ce message.
func (a *App) PresencePasInteresse(id string) {
	if a.coffreVerrouille() {
		return
	}
	a.presenceMoteur().PasInteresse(id)
}

// PresenceEtatSam : SAM répond, écoute ou parle (remonté par
// l'écran, cumulé avec le tour Go). Toujours accepté, même coffre
// verrouillé : c'est un signal, pas une donnée.
func (a *App) PresenceEtatSam(actif bool) {
	a.presenceMoteur().DefinirSamActif(actif)
}

// afficherPresence : fenêtre visible → événement Wails, sans
// voler le focus (l'écran montre une bulle dans la fenêtre).
func (a *App) afficherPresence(msg presence.Message) {
	if a.emetteur != nil {
		a.emetteur.Emit("presence:message", msg)
	}
}

// notifierPresence : fenêtre cachée → bulle Windows silencieuse,
// cible de clic « presence:<id> » (main réaffiche la fenêtre et
// émet « presence:ouvrir »). Faux si la plateforme ne sait pas
// notifier en silence : le message n'est alors pas marqué vu.
func (a *App) notifierPresence(msg presence.Message) bool {
	if a.notifieur == nil {
		return false
	}
	n, ok := a.notifieur.(interface {
		NotifierSilencieux(titre, corps, cible string) bool
	})
	if !ok {
		return false
	}
	titre := "SAM — " + msg.Titre
	corps := msg.Texte
	if msg.Sorte == presence.SorteInfo {
		// Le titre de l'article porte l'info ; la source en corps.
		titre = msg.Titre
		corps = msg.Source
		if corps == "" {
			corps = msg.Texte
		}
	}
	return n.NotifierSilencieux(titre, corps, "presence:"+msg.ID)
}

// articlesPresence : articles déjà chargés par le moteur
// actualités (aucune requête web), images en adresses locales à
// jeton via etatActualitesDTO. Articles déjà ouverts écartés,
// liste bornée.
func (a *App) articlesPresence() []presence.ArticleInfo {
	if a.coffreVerrouille() {
		return nil
	}
	etat := a.etatActualitesDTO()
	articles := make([]presence.ArticleInfo, 0, len(etat.Articles))
	for _, article := range etat.Articles {
		if article.Ouvert {
			continue
		}
		texte, _ := tronquerTexte(strings.TrimSpace(article.Description), 240)
		articles = append(articles, presence.ArticleInfo{
			ID:     article.ID,
			Titre:  article.Titre,
			Texte:  texte,
			Source: article.Source,
			Image:  article.Image,
			Sujet:  article.Sujet,
			Lien:   article.URL,
		})
		if len(articles) >= 200 {
			break
		}
	}
	return articles
}

// alerteRecentePresence : priorité Gardien/rappel — alerte du
// Gardien en attente d'envoi, bulle d'alerte système ou rappel
// affichés il y a moins de 15 minutes : la présence se tait.
func (a *App) alerteRecentePresence() bool {
	if a.gardienMoteur().AlerteEnCours() {
		return true
	}
	maintenant := time.Now()
	if derniere := a.monPC().DerniereAlerte(); !derniere.IsZero() &&
		maintenant.Sub(derniere) < 15*time.Minute {
		return true
	}
	if a.rappels != nil {
		if dernier := a.rappels.dernierAffiche(); !dernier.IsZero() &&
			maintenant.Sub(dernier) < 15*time.Minute {
			return true
		}
	}
	return false
}

// tourEnCoursPresence : un tour du pont est en cours (réponse en
// train de s'écrire), borné comme la barre mini : un tour sans
// tour_fin ne bloque pas au-delà de tourMaxBlocage.
func (a *App) tourEnCoursPresence() bool {
	s := &a.inactivite
	s.mu.Lock()
	defer s.mu.Unlock()
	return !s.tourDepuis.IsZero() && time.Since(s.tourDepuis) < tourMaxBlocage
}

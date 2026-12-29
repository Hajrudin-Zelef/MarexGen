package main

import (
	"fmt"
	"regexp"
	"strings"
	"time"

	"marexgen/win/partage"
)

// Tunnel-1 : partage du chat vers le téléphone via OpenTunnel.
//
// Principe : l'App expose un mini-serveur HTTP loopback (127.0.0.1, port
// éphémère, token Bearer régénéré à chaque partage) et demande au binaire
// `opentunnel` d'y router une URL publique E2E (`route add`). Le téléphone
// affiche une page chat minimale (servie par le binaire, sans CDN) ; chaque
// message est injecté comme un tour normal (send + attente du tour_fin) et la
// réponse du tour lui revient.
//
// Sécurité (docs OpenTunnel, trust-boundary) :
// - l'URL n'est PAS une authentification (route devinable) : sans token, 401
//   avant tout contact avec le pont ;
// - le serveur n'écoute que 127.0.0.1 : seul le relais local (qui termine TLS)
//   le joint — jamais le réseau ;
// - `route remove` (pas `down`) à l'arrêt : on ne coupe que notre route ;
// - le binaire n'existe pas pour Windows (amont v0.7.0 Unix-only, vérifié
//   2026-12-04) : Disponible() faux, l'UI affiche le repli honnête (rien ne
//   part, rien ne plante). Code conservé (décision propriétaire).

// nomRoutePartage : route fixe du partage (un seul partage à la fois).
const nomRoutePartage = "marexgen"

// delaiTourDefaut : un tour dure des minutes (LLM + exécutions) — bien au-delà
// de delaiAppel (10 s, réponses IPC immédiates).
const delaiTourDefaut = 10 * time.Minute

// tunnelPartage : contrat réduit de *partage.Tunnel (faux injecté en tests).
type tunnelPartage interface {
	Disponible() bool
	Partager(portLocal, nom string) (string, error)
	Retirer(nom string) error
}

// ResultatPartage : état sérialisé vers le frontend (section Remote).
type ResultatPartage struct {
	Disponible bool   `json:"disponible"`
	Actif      bool   `json:"actif"`
	URL        string `json:"url,omitempty"`
	Jeton      string `json:"jeton,omitempty"`
	Erreur     string `json:"erreur,omitempty"`
}

// reponseTour : texte accumulé d'un tour + erreur éventuelle (timeout, tour
// refusé, second message pendant un tour — le téléphone est séquentiel).
type reponseTour struct {
	texte string
	err   error
}

// attenteTour : destinataire unique du tour demandé par le téléphone.
// `tour` = id de la commande send (le pont le recopie dans tour_debut,
// tour_fin et l'erreur de CE tour via le champ `tour`) — jamais le `id` de
// corrélation (distribuer livre tout message à `id` aux waiters : collision
// garantie). `amorce` : le tour_debut tagué a été vu — seuls les deltas reçus
// après sont accumulés (ceux d'un tour précédent, encore en vol à l'envoi, sont
// ignorés ; le pont sérialise les tours, donc tout delta post-début est le sien).
type attenteTour struct {
	tour   int
	amorce bool
	buf    strings.Builder
	fini   chan reponseTour
}

// tourDe : le tour revendiqué par un événement (float64 du JSON décodé en
// prod, int des messages construits en tests).
func tourDe(ev map[string]any) (int, bool) {
	switch v := ev["tour"].(type) {
	case float64:
		return int(v), true
	case int:
		return v, true
	default:
		return 0, false
	}
}

// L'App porte l'état du partage (champs ajoutés ici, pas dans app.go pour ne
// pas noyer la structure) :
//   - partageMu protège tout ce bloc ;
//   - serveurPartage + ecoutePartage : HTTP loopback actif ou nil ;
//   - urlPartage/jetonPartage : à afficher une fois dans l'UI ;
//   - tourTel : attente en cours du téléphone (nil hors tour téléphone).

// Partager démarre le serveur local + la route publique. Idempotent : un
// partage actif est rendu tel quel (même URL, même jeton). Sans binaire :
// {Disponible:false}, aucune erreur technique — l'UI explique.
func (a *App) Partager() ResultatPartage {
	if refus := a.refusLicence("travail"); refus != "" { // action SAM
		return ResultatPartage{Disponible: true, Erreur: refus}
	}
	a.partageMu.Lock()
	defer a.partageMu.Unlock()
	if a.serveurPartage != nil {
		return ResultatPartage{Disponible: true, Actif: true, URL: a.urlPartage, Jeton: a.jetonPartage}
	}
	if !a.tunnelPartage.Disponible() {
		return ResultatPartage{}
	}
	serveur := partage.NouveauServeur(a.repondreTelephone)
	adresse, err := serveur.Demarrer()
	if err != nil {
		return ResultatPartage{Disponible: true, Erreur: "serveur local : " + err.Error()}
	}
	url, err := a.tunnelPartage.Partager(adresse, nomRoutePartage)
	if err != nil {
		serveur.Arreter()
		return ResultatPartage{Disponible: true, Erreur: err.Error()}
	}
	a.serveurPartage = serveur
	a.urlPartage = url
	a.jetonPartage = serveur.Jeton()
	return ResultatPartage{Disponible: true, Actif: true, URL: url, Jeton: a.jetonPartage}
}

// ArreterPartage coupe la route puis le serveur local. Idempotent.
func (a *App) ArreterPartage() {
	a.partageMu.Lock()
	defer a.partageMu.Unlock()
	if a.serveurPartage == nil {
		return
	}
	_ = a.tunnelPartage.Retirer(nomRoutePartage)
	a.serveurPartage.Arreter()
	a.serveurPartage = nil
	a.urlPartage = ""
	a.jetonPartage = ""
}

// StatutPartage : état courant (le jeton n'est visible que pendant un partage
// actif — le propriétaire recopie sur son téléphone).
func (a *App) StatutPartage() ResultatPartage {
	a.partageMu.Lock()
	defer a.partageMu.Unlock()
	res := ResultatPartage{Disponible: a.tunnelPartage.Disponible()}
	if a.serveurPartage != nil {
		res.Actif = true
		res.URL = a.urlPartage
		res.Jeton = a.jetonPartage
	}
	return res
}

// repondreTelephone : branché au Serveur — envoie le texte comme un tour
// normal puis attend son texte (deltas accumulés jusqu'à tour_fin) ou
// l'erreur, avec delaiTour. Un seul tour téléphone à la fois.
func (a *App) repondreTelephone(texte string) (string, error) {
	if refus := a.refusLicence("travail"); refus != "" { // lot 19-3
		return "", fmt.Errorf("%s", refus)
	}
	a.partageMu.Lock()
	if a.tourTel != nil {
		a.partageMu.Unlock()
		return "", fmt.Errorf("un message du téléphone est déjà en cours")
	}
	// L'id est réservé AVANT l'envoi et l'attente est armée avec, dans la même
	// section critique : aucun tour_debut ne peut arriver entre les deux
	// (fenêtre de course fermée par construction, pas par timing). Le pont
	// recopie cet id dans tour_debut/tour_fin/l'erreur du tour (champ `tour`).
	cmd := map[string]any{"name": "send", "texte": texte}
	id := a.poserID(cmd) // compteur : verrou propre, jamais l'inverse → pas d'interblocage
	attente := &attenteTour{tour: id, fini: make(chan reponseTour, 1)}
	a.tourTel = attente
	a.partageMu.Unlock()

	a.pont.Envoyer(cmd)

	delai := a.delaiTour
	if delai == 0 {
		delai = delaiTourDefaut
	}
	select {
	case rep := <-attente.fini:
		return rep.texte, rep.err
	case <-time.After(delai):
		a.partageMu.Lock()
		if a.tourTel == attente {
			a.tourTel = nil
		}
		a.partageMu.Unlock()
		return "", fmt.Errorf("SAM ne répond pas (délai dépassé)")
	}
}

// nourrirTourTelephone : appelé par distribuer sur le chemin chaud des
// événements — ne fait rien hors tour téléphone (un test de pointeur), et ne
// touche QUE son propre tour (champ `tour`) : le tour_fin d'un tour du bureau
// est ignoré, sinon le téléphone recevrait la réponse d'un autre.
func (a *App) nourrirTourTelephone(nom string, ev map[string]any) {
	a.partageMu.Lock()
	attente := a.tourTel
	if attente == nil {
		a.partageMu.Unlock()
		return
	}
	// `tour` est toujours posé à l'armement (même section critique que
	// `tourTel`, voir repondreTelephone) : pas de cas « en attente d'id ».
	mien := false
	if t, ok := tourDe(ev); ok && t == attente.tour {
		mien = true
	}
	// Erreur de COMMANDE corrélée (send refusé : non authentifié, texte vide…)
	// : échec immédiat au lieu d'attendre le délai.
	if !mien && nom == "erreur" {
		if id, ok := idDeCorrelation(ev); ok && id == attente.tour {
			mien = true
		}
	}
	if nom == "tour_debut" {
		// Le début de MON tour : j'accumule désormais. Les débuts
		// d'autres tours sont ignorés.
		if mien {
			attente.amorce = true
		}
		a.partageMu.Unlock()
		return
	}
	if !mien && (nom != "texte_delta" || !attente.amorce) {
		a.partageMu.Unlock()
		return
	}
	if nom == "texte_delta" {
		if t, ok := tourDe(ev); ok && t != attente.tour && t != 0 {
			a.partageMu.Unlock() // tagué pour un autre tour : pas à moi
			return
		}
	}
	switch nom {
	case "texte_delta":
		if attente.amorce {
			if texte, _ := ev["texte"].(string); texte != "" {
				attente.buf.WriteString(texte)
			}
		}
		a.partageMu.Unlock()
	case "tour_fin":
		a.tourTel = nil
		a.partageMu.Unlock()
		attente.fini <- reponseTour{texte: sansChoix(attente.buf.String())}
	case "erreur":
		a.tourTel = nil
		a.partageMu.Unlock()
		message, _ := ev["message"].(string)
		attente.fini <- reponseTour{err: fmt.Errorf("tour en erreur : %s", message)}
	default:
		a.partageMu.Unlock()
	}
}

// Lot 14e : la page du téléphone n'a pas de boutons, la ligne « CHOIX : a | b »
// n'y sert à rien. Même règle que choix.ts : dernière ligne, avec un « | ».
var ligneChoix = regexp.MustCompile(`(?i)(?:^|\n)[\s>*_#•-]*choix[\s*_]*:[^\n]*\|[^\n]*\s*$`)

func sansChoix(texte string) string {
	return ligneChoix.ReplaceAllString(texte, "")
}

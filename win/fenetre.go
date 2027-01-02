package main

import (
	"strings"
	"sync"
	"time"
)

// Lot icône de notification : état de la fenêtre (cachée / focus), bulles
// Windows et démarrage automatique. Ce fichier est commun à toutes les
// plateformes ; le spécifique Windows vit dans tray_windows.go,
// autostart_windows.go et notifieur_windows.go (versions vides ailleurs).

// etatFenetre : ce que l'App sait de la fenêtre pour décider d'une bulle.
// Wails v2 ne rapporte ni la visibilité ni le focus : l'état caché est tenu
// par le code qui montre/cache (icône, 2e lancement, --cache), le focus est
// signalé par le frontend (DefinirFocus, écoute focus/blur/visibilitychange).
// Focus jamais signalé = sans focus : on préfère une bulle de trop à une
// bulle manquée.
type etatFenetre struct {
	mu         sync.Mutex
	cache      bool
	focus      bool
	focusConnu bool
	mode       string // "" = complet
	// Lot 19-51 : résultats d'agents déjà notifiés (discussion+titre
	// -> quand), pour une seule bulle par résultat.
	notifsAgents map[string]time.Time
}

// dejaNotifieAgents : vrai si ce résultat a déjà eu sa bulle ; sinon
// il est noté. Borné : les entrées de plus d'une heure partent.
func (e *etatFenetre) dejaNotifieAgents(cle string) bool {
	e.mu.Lock()
	defer e.mu.Unlock()
	if e.notifsAgents == nil {
		e.notifsAgents = map[string]time.Time{}
	}
	maintenant := time.Now()
	for k, quand := range e.notifsAgents {
		if maintenant.Sub(quand) > time.Hour {
			delete(e.notifsAgents, k)
		}
	}
	if _, deja := e.notifsAgents[cle]; deja {
		return true
	}
	if len(e.notifsAgents) >= 50 {
		e.notifsAgents = map[string]time.Time{}
	}
	e.notifsAgents[cle] = maintenant
	return false
}

func (e *etatFenetre) definirCache(cache bool) {
	e.mu.Lock()
	e.cache = cache
	e.mu.Unlock()
}

func (e *etatFenetre) definirFocus(focus bool) {
	e.mu.Lock()
	e.focus = focus
	e.focusConnu = true
	if focus {
		e.cache = false // une fenêtre qui prend le focus est visible
	}
	e.mu.Unlock()
}

func (e *etatFenetre) definirMode(mode string) {
	e.mu.Lock()
	e.mode = mode
	e.mu.Unlock()
}

func (e *etatFenetre) modeActuel() string {
	e.mu.Lock()
	defer e.mu.Unlock()
	if e.mode == "" {
		return modeComplet
	}
	return e.mode
}

// estCompact : compact ou mini (fenêtre réduite, toujours devant).
func (e *etatFenetre) estCompact() bool {
	return e.modeActuel() != modeComplet
}

func (e *etatFenetre) estCache() bool {
	e.mu.Lock()
	defer e.mu.Unlock()
	return e.cache
}

// auPremierPlan : visible ET (focus connu et présent, OU compact/mini —
// il voit déjà la réponse ou la barre : pas de bulle). Sinon, bulle.
func (e *etatFenetre) auPremierPlan() bool {
	e.mu.Lock()
	defer e.mu.Unlock()
	reduit := e.mode != "" && e.mode != modeComplet
	return !e.cache && (reduit || (e.focusConnu && e.focus))
}

// Notifieur : bulle de notification système. Injectable pour les tests ;
// en prod, toast Windows (notifieur_windows.go), rien ailleurs.
type Notifieur interface {
	Notifier(titre, corps string)
}

// DefinirFocus : binding frontend — focus/blur de window.
// ActionBulle : action d'un bouton de bulle (lot 16d, plans PC).
func (a *App) ActionBulle(args string) bool {
	// Lot 18-4 A : boutons Ouvrir / Fait / Reporter des alertes agenda.
	if strings.HasPrefix(args, "agenda:") {
		parties := strings.SplitN(args, ":", 3)
		if len(parties) == 3 && a.rappels != nil {
			action := parties[1]
			if action == "reporter" {
				// Reporter ouvre l'appli sur la bannière (choix 10 min,
				// 1 h, demain matin) ; la fenêtre est déjà réaffichée.
				if a.emetteur != nil {
					a.emetteur.Emit("agenda:reporter", parties[2])
				}
				return true
			}
			a.AgendaAlerteAction(parties[2], action)
			return true
		}
		return false
	}
	if a.actionBulle == nil {
		return false
	}
	return a.actionBulle(args)
}

func (a *App) DefinirFocus(focus bool) {
	a.fenetre.definirFocus(focus)
}

// DefinirCache : binding frontend — visibilitychange de document. C'est le
// seul signal quand la fenêtre est cachée par le bouton X
// (HideWindowOnClose contourne OnBeforeClose sous Windows).
func (a *App) DefinirCache(cache bool) {
	a.fenetre.definirCache(cache)
	if cache {
		a.suspendreDirect("fenêtre cachée")
	}
}

// EstAuto : binding frontend — « Lancer au démarrage de Windows » coché ?
func (a *App) EstAuto() bool {
	return estAuto()
}

// PoserAuto : binding frontend — pose ou retire le démarrage automatique.
func (a *App) PoserAuto(actif bool) error {
	return poserAuto(actif)
}

// noterEvenementFenetre : appelé par distribuer, sans changer le relais.
//   - tour_debut : accumulateur de 1re ligne remis à zéro, infobulle « en
//     train d'écrire… » (via surTour, posé par main) ;
//   - texte_delta : accumulation bornée (ligne complète ou 120 caractères) ;
//   - tour_fin : bulle « MarexGen a fini » + 1re ligne, si la fenêtre n'est
//     pas au premier plan ; infobulle restaurée ;
//   - autorisation_demandee : bulle « MarexGen attend ton accord », même
//     condition.
//
// Accumulateur séparé de nourrirTourTelephone, qui n'est pas touché.
func (a *App) noterEvenementFenetre(nom string, ev map[string]any) {
	switch nom {
	case "tour_debut":
		a.majTourEnCours.Store(true) // lot 19-4 : ne jamais couper SAM
		a.mu.Lock()
		a.ligneReponse = ""
		a.ligneComplete = false
		a.reponseBulle.Reset()
		a.mu.Unlock()
		if a.surTour != nil {
			a.surTour(true)
		}
		a.inactivite.tour(true, time.Now()) // pas de barre mini pendant un tour
		// Bascule automatique : fenêtre cachée + tour qui démarre →
		// afficher en compact (callback posé par main). Sauf le résumé du
		// matin (lot 9) : il tourne souvent PC inoccupé, seule la bulle
		// de fin prévient (aucune fenêtre qui surgit à 6 h).
		resume, _ := ev["resume_matin"].(bool)
		// Message écrit dans une bulle : la fenêtre reste où elle est.
		_, deBulle := a.tourDeBulle(ev)
		if !resume && !deBulle && a.fenetre.estCache() && a.surAfficherCompact != nil {
			a.surAfficherCompact()
		}
	case "texte_delta":
		texte, _ := ev["texte"].(string)
		if texte == "" {
			return
		}
		a.mu.Lock()
		if len(a.toursBulle) > 0 && a.reponseBulle.Len() < 4000 {
			a.reponseBulle.WriteString(texte)
		}
		if !a.ligneComplete {
			a.ligneReponse += texte
			if i := strings.IndexByte(a.ligneReponse, '\n'); i >= 0 {
				a.ligneReponse = a.ligneReponse[:i]
				a.ligneComplete = true
			} else if len([]rune(a.ligneReponse)) >= 120 {
				a.ligneComplete = true
			}
		}
		a.mu.Unlock()
	case "tour_fin":
		a.majTourTermine() // lot 19-4 : mise à jour en attente de SAM
		if a.surTour != nil {
			a.surTour(false)
		}
		a.inactivite.tour(false, time.Now())
		a.fermerAccord()
		resultat, souris := a.souris.finDeTour()
		a.mu.Lock()
		ligne := nettoyerLigne(a.ligneReponse)
		reponse := a.reponseBulle.String()
		a.mu.Unlock()
		titre := "MarexGen a fini"
		if id, deBulle := a.tourDeBulle(ev); deBulle {
			a.oublierTourBulle(id)
			titre = titreReponseSAM
			if ligne = texteBulle(reponse); ligne == "" {
				ligne = "C'est fait. Le détail est dans MarexGen."
			}
		}
		if souris {
			titre, ligne = titreSourisFinie, resultat
		}
		if resume, _ := ev["resume_matin"].(bool); resume {
			titre = "Ton résumé du matin est prêt"
		}
		// Lot 19-51 : résultat des agents — bulle « Résultat : titre »,
		// une seule, fenêtre pas au premier plan. Le tour discret
		// (autre discussion) ne rend pas de tour_fin : agents_resultat_pret
		// ci-dessous prend le relais, dédoublonné par discussion+titre.
		notificationAgents := false
		if titreAgents, _ := ev["notification_titre"].(string); titreAgents != "" {
			titre = titreAgents
			notificationAgents = true
			if ligne == titre || strings.HasPrefix(ligne, titre) {
				ligne = ""
			}
		}
		// À la souris, il regarde l'autre appli, pas MarexGen : toujours prévenu.
		if (souris || !a.fenetre.auPremierPlan()) && a.notifieur != nil {
			if notificationAgents {
				session, _ := ev["session"].(string)
				if !a.fenetre.dejaNotifieAgents(session + "|" + titre) {
					a.notifieur.Notifier(titre, ligne)
				}
			} else {
				a.notifieur.Notifier(titre, ligne)
			}
		}
		// Lot 18-4 A : alerte téléphone « travail terminé » (case dans
		// Réglages > Alertes, coupée par défaut, sans détail).
		// Comme la bulle : seulement si l'utilisateur ne regarde pas.
		if resume, _ := ev["resume_matin"].(bool); !resume &&
			!a.fenetre.auPremierPlan() {
			a.alerteTelephone(ntfyTravailTermine)
		}
	case "agents_resultat_pret":
		// Lot 19-51 : même bulle que tour_fin, pour le tour discret
		// dont tour_fin ne sort pas du pont. Une seule des deux.
		if a.notifieur != nil && !a.fenetre.auPremierPlan() {
			titreResultat, _ := ev["titre"].(string)
			session, _ := ev["session"].(string)
			titre := "Résultat : " + titreResultat
			if titreResultat != "" && !a.fenetre.dejaNotifieAgents(session+"|"+titre) {
				a.notifieur.Notifier(titre, "")
			}
		}
	case "resume_pret":
		// Résumé automatique : son tour est invisible, seule cette bulle l'annonce.
		if discret, _ := ev["discret"].(bool); discret && a.notifieur != nil &&
			!a.fenetre.auPremierPlan() {
			a.notifieur.Notifier("Ton résumé du matin est prêt", "")
		}
	case "erreur":
		a.erreurBulle(ev)
	case "attente_expiree":
		a.fermerAccord()
	case "autorisation_demandee":
		a.demanderAccord(ev)
		// Lot 18-4 A : l'alerte prévient, l'accord se donne sur le PC.
		if !a.fenetre.auPremierPlan() {
			a.alerteTelephone(ntfyAccord)
		}
	}
}

// nettoyerLigne : 1re ligne présentable en bulle — symboles markdown de
// début retirés (#, *, -, > et espaces), 120 caractères max.
func nettoyerLigne(ligne string) string {
	ligne = strings.TrimSpace(ligne)
	ligne = strings.TrimLeft(ligne, "#*-> ")
	ligne = strings.NewReplacer("**", "", "__", "", "`", "").Replace(ligne)
	ligne = strings.TrimSpace(ligne)
	if r := []rune(ligne); len(r) > 120 {
		ligne = string(r[:120])
	}
	return ligne
}

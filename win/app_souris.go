package main

// SAM prend la souris (src/souris.py) : la fenêtre MarexGen devient une petite
// carte avec le robot, sa bulle, la saisie et Stop, puis reprend sa place.
// pc.py écrit souris.json, l'app écrit souris-ordre.json : un seul écrivain
// par fichier, aucun processus de plus.

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"marexgen/win/socle"
)

const (
	cadenceSouris  = 250 * time.Millisecond
	resteApresFin  = 6 * time.Second
	pauseMaxSaisie = 60 * time.Second // au-delà, pc.py repart de toute façon
)

type etatSouris struct {
	Prise   string  `json:"prise"`
	Actif   bool    `json:"actif"`
	Etape   string  `json:"etape"`
	Fenetre string  `json:"fenetre"`
	Fin     float64 `json:"fin"`
	Lu      int     `json:"lu"`
	Cible   []int   `json:"cible"`
}

type ordreSouris struct {
	Prise   string `json:"prise"`
	Stop    bool   `json:"stop,omitempty"`
	Pause   bool   `json:"pause,omitempty"`
	Message string `json:"message,omitempty"`
	Numero  int    `json:"numero,omitempty"`
}

type suiviSouris struct {
	app     *App
	dossier string

	mu         sync.Mutex
	vu         time.Time // date du dernier souris.json lu
	etat       etatSouris
	ordre      ordreSouris
	texteBrut  string
	ouverte    bool // la carte est à l'écran
	utilisee   bool // SAM a pris la souris pendant ce tour
	terminee   time.Time
	pauseDebut time.Time
	modeAvant  string
	cacheAvant bool
	montrer    func() // affiche sans prendre le focus ; posé par main
}

func nouveauSuiviSouris(app *App, montrer func()) *suiviSouris {
	return &suiviSouris{app: app, dossier: filepath.Join(app.dossierApp, "pc"), montrer: montrer}
}

func (s *suiviSouris) Demarrer(stop <-chan struct{}) {
	// Ni prise ni accord d'une séance précédente.
	_ = os.Remove(s.fichier("souris.json"))
	go func() {
		defer socle.Rattraper("suivi de la souris")
		horloge := time.NewTicker(cadenceSouris)
		defer horloge.Stop()
		for {
			select {
			case <-stop:
				return
			case t := <-horloge.C:
				socle.Proteger("suivi de la souris", func() { s.battre(t) })
			}
		}
	}()
}

func (s *suiviSouris) fichier(nom string) string { return filepath.Join(s.dossier, nom) }

// battre : un regard sur l'état (une date de fichier quand rien ne bouge).
func (s *suiviSouris) battre(maintenant time.Time) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if info, err := os.Stat(s.fichier("souris.json")); err == nil && !info.ModTime().Equal(s.vu) {
		var e etatSouris
		if brut, err := os.ReadFile(s.fichier("souris.json")); err == nil &&
			json.Unmarshal(brut, &e) == nil && e.Prise != "" {
			s.vu = info.ModTime()
			s.recevoir(e, maintenant)
		}
	}
	if s.etat.Actif && float64(maintenant.Unix()) > s.etat.Fin+200 {
		s.terminer("Temps écoulé", maintenant) // SAM n'est jamais revenu
	}
	saisie := s.ordre.Pause && maintenant.Sub(s.pauseDebut) < pauseMaxSaisie
	if s.ouverte && !s.etat.Actif && !saisie && maintenant.Sub(s.terminee) > resteApresFin {
		s.ranger()
	}
}

func (s *suiviSouris) recevoir(e etatSouris, maintenant time.Time) {
	nouvelle := e.Prise != s.etat.Prise
	if !nouvelle && s.ordre.Stop {
		return // arrêtée ici : ce qu'écrit un geste en cours ne la rouvre pas
	}
	etaitActive := s.etat.Actif && !nouvelle
	s.etat = e
	if nouvelle {
		s.ordre = ordreSouris{Prise: e.Prise}
	}
	s.utilisee = s.utilisee || e.Actif || nouvelle
	if e.Actif && !s.ouverte {
		s.ouvrir()
	}
	if e.Actif && s.ouverte && len(e.Cible) == 2 {
		if rt := s.app.fenetreRuntime; rt != nil {
			if x, y, ok := placeGuide(rt, e.Cible); ok {
				if ax, ay := rt.Position(); ax != x || ay != y {
					rt.DefinirPosition(x, y)
				}
			}
		}
	}
	if !e.Actif && etaitActive {
		s.terminer(e.Etape, maintenant)
		return
	}
	s.emettre()
}

func (s *suiviSouris) ouvrir() {
	s.modeAvant, s.cacheAvant = s.app.fenetre.modeActuel(), s.app.fenetre.estCache()
	if rt := s.app.fenetreRuntime; rt != nil && s.cacheAvant {
		if reduite, _ := rt.Reduite(); reduite {
			// Réduite n'est pas cachée : elle doit garder son bouton dans
			// la barre des tâches, donc elle revient à l'écran à la fin.
			s.cacheAvant = false
			s.app.fenetre.definirCache(false)
		}
	}
	s.ouverte = true
	s.app.changerMode(modeGuide)
	if s.cacheAvant && s.montrer != nil {
		s.montrer()
		s.app.fenetre.definirCache(false)
	}
}

// ranger rend la fenêtre comme elle était, sauf s'il l'a changée entre-temps.
func (s *suiviSouris) ranger() {
	s.ouverte = false
	if s.app.fenetre.modeActuel() != modeGuide {
		return
	}
	if s.cacheAvant && s.app.surCacher != nil {
		s.app.surCacher() // cacher d'abord : pas d'éclair plein écran
	}
	s.app.changerMode(s.modeAvant)
}

func (s *suiviSouris) terminer(texte string, maintenant time.Time) {
	s.etat.Actif, s.etat.Etape, s.etat.Cible = false, texte, nil
	s.terminee = maintenant
	s.emettre()
	if s.ordre.Message != "" && s.etat.Lu < s.ordre.Numero {
		// SAM a fini sans l'avoir lu : il part comme un message normal.
		message := s.texteBrut
		s.ordre.Message = ""
		go socle.Proteger("message pendant la souris", func() {
			s.app.envoyer(map[string]any{"name": "send", "texte": message})
		})
	}
}

func (s *suiviSouris) emettre() {
	if s.app.emetteur != nil {
		s.app.emetteur.Emit("souris:etat", map[string]any{
			"actif": s.etat.Actif, "etape": s.etat.Etape, "fenetre": s.etat.Fenetre})
	}
}

func (s *suiviSouris) ecrireOrdre() {
	brut, err := json.Marshal(s.ordre)
	if err != nil {
		return
	}
	cible := s.fichier("souris-ordre.json")
	if os.WriteFile(cible+".tmp", brut, 0o600) == nil {
		_ = os.Rename(cible+".tmp", cible)
	}
}

// finDeTour : la carte laisse sa place, au même coin, à la notification de
// fin. Rend le résultat et vrai si SAM a tenu la souris sans être arrêté.
// L'accord, lui, vaut pour la suite dans cette appli (tenu par souris.py).
func (s *suiviSouris) finDeTour() (string, bool) {
	if s == nil {
		return "", false
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.etat.Actif {
		s.terminer("C'est fini", time.Now())
	}
	utilisee := s.utilisee && !s.ordre.Stop
	s.utilisee = false
	if utilisee && s.ouverte && !s.ordre.Pause { // Pause : il y écrit encore
		s.ranger()
	}
	return couper(s.etat.Etape, maxTexteBulle), utilisee
}

// arreter : Stop, d'où qu'il vienne. La souris s'arrête et l'accord tombe.
func (s *suiviSouris) arreter() {
	if s == nil {
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.etat.Prise == "" || s.ordre.Stop {
		return
	}
	s.ordre.Stop, s.ordre.Message = true, ""
	s.ecrireOrdre()
	if s.etat.Actif {
		s.terminer("Je te rends la souris", time.Now())
	}
}

// SourisStop : bouton Stop de la carte. Coupe la souris ET le tour.
func (a *App) SourisStop() { a.Arreter() }

// SourisPause : il écrit dans la carte, SAM attend.
func (a *App) SourisPause(pause bool) {
	s := a.souris
	if s == nil {
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.ordre.Pause == pause {
		return
	}
	s.ordre.Pause, s.pauseDebut = pause, time.Now()
	if s.etat.Actif {
		s.ecrireOrdre()
	}
}

// SourisMessage : lu par SAM avant son prochain geste, dans le même tour.
func (a *App) SourisMessage(texte string) {
	if a.refusLicence("travail") != "" { // lot 19-3 : action SAM
		return
	}
	texte = couper(strings.TrimSpace(texte), maxTexteReponse)
	s := a.souris
	if texte == "" || s == nil {
		return
	}
	s.mu.Lock()
	s.ordre.Pause = false
	if !s.etat.Actif {
		s.mu.Unlock()
		a.envoyerBulle(texte, texte)
		return
	}
	if s.ordre.Message != "" && s.etat.Lu < s.ordre.Numero {
		s.texteBrut += "\n" + texte // le précédent n'est pas encore lu : les deux
	} else {
		s.texteBrut = texte
	}
	s.ordre.Message = s.texteBrut
	s.ordre.Numero++
	s.ecrireOrdre()
	s.mu.Unlock()
	if a.emetteur != nil {
		a.emetteur.Emit("bulle:message", map[string]any{"texte": texte})
	}
}

// placeGuide : en bas à droite ; à gauche si SAM doit cliquer dessous.
func placeGuide(rt FenetreRuntime, cible []int) (int, int, bool) {
	zx, zy, zl, zh, ok := rt.ZoneTravail()
	if !ok {
		return 0, 0, false
	}
	e := echelleSure(rt)
	l, h, m := phys(largeurGuide, e), phys(hauteurGuide, e), phys(margeCompacte, e)
	x, y := zx+zl-l-m, zy+zh-h-m
	if len(cible) == 2 && cible[0] > x-m && cible[1] > y-m && cible[0] < x+l+m && cible[1] < y+h+m {
		x = zx + m
	}
	return x, y, true
}

package main

import (
	"encoding/json"
	"log"
	"os"
	"path/filepath"
)

// Mode compact : la même fenêtre Wails bascule entre complet et compact
// (380×180, toujours au premier plan, coin bas-droit de la zone de travail
// ou dernière position mémorisée). Le frontend ne change que sa mise en
// page (classe .compact) : Chat reste monté, aucun abonnement perdu.

const (
	largeurCompacte = 380
	hauteurCompacte = 180
	margeCompacte   = 12
)

// FenetreRuntime : opérations fenêtre dont le mode compact a besoin.
// Injectable pour les tests ; en prod, enveloppe du runtime Wails (main.go).
type FenetreRuntime interface {
	Taille() (int, int)
	Position() (int, int)
	DefinirTaille(largeur, hauteur int)
	DefinirPosition(x, y int)
	DefinirTailleMin(largeur, hauteur int)
	ToujoursDevant(devant bool)
	Maximisee() bool
	Maximiser()
	DeMaximiser()
	// Echelle : facteur DPI (1 à 100 %, 1.5 à 150 %). Taille() et
	// DefinirTaille() sont en pixels logiques, Position()/DefinirPosition()
	// et ZoneTravail() en pixels physiques absolus.
	Echelle() float64
	// ZoneTravail : rectangle utile de l'écran principal (hors barre des
	// tâches). ok=false si inconnu (repli coin bas-droit impossible :
	// la fenêtre reste où elle est).
	ZoneTravail() (x, y, largeur, hauteur int, ok bool)
}

// BasculerCompact : binding frontend + menu de l'icône + bascule auto.
func (a *App) BasculerCompact(compact bool) {
	// Appels concurrents possibles (bouton, menu de l'icône, tour_debut) :
	// sans ce verrou, deux bascules simultanées mémoriseraient la taille
	// compacte comme taille « complète ».
	a.basculeMu.Lock()
	defer a.basculeMu.Unlock()
	if a.fenetre.estCompact() == compact {
		return
	}
	rt := a.fenetreRuntime
	if compact {
		if rt != nil {
			a.mu.Lock()
			a.tailleComplete = [2]int{}
			a.tailleComplete[0], a.tailleComplete[1] = rt.Taille()
			a.positionComplete = [2]int{}
			a.positionComplete[0], a.positionComplete[1] = rt.Position()
			a.maximiseComplete = rt.Maximisee()
			maximise := a.maximiseComplete
			a.mu.Unlock()
			if maximise {
				// SetSize sur une fenêtre agrandie ne la dés-agrandit pas.
				rt.DeMaximiser()
			}
			rt.DefinirTailleMin(300, 140)
			rt.DefinirTaille(largeurCompacte, hauteurCompacte)
			rt.ToujoursDevant(true)
			if x, y, ok := a.positionCompacteCible(rt); ok {
				rt.DefinirPosition(x, y)
			}
		}
	} else {
		if rt != nil {
			// Position compacte actuelle mémorisée (déplacement libre).
			x, y := rt.Position()
			a.mu.Lock()
			a.positionCompacte = &[2]int{x, y}
			a.mu.Unlock()
			a.sauverPositionCompacte()
			rt.ToujoursDevant(false)
			rt.DefinirTailleMin(0, 0) // MinSize d'origine : aucune
			a.mu.Lock()
			taille, position, maximise := a.tailleComplete, a.positionComplete, a.maximiseComplete
			a.mu.Unlock()
			if taille[0] > 0 && taille[1] > 0 {
				rt.DefinirTaille(taille[0], taille[1])
				rt.DefinirPosition(position[0], position[1])
			}
			if maximise {
				rt.Maximiser()
			}
		}
	}
	a.fenetre.definirCompact(compact)
	a.emetteur.Emit("fenetre:compact", map[string]any{"compact": compact})
}

// positionCompacteCible : dernière position mémorisée si elle est encore
// dans la zone de travail, sinon coin bas-droit avec marge.
func (a *App) positionCompacteCible(rt FenetreRuntime) (int, int, bool) {
	zx, zy, zl, zh, ok := rt.ZoneTravail()
	if !ok {
		return 0, 0, false
	}
	// Positions et zone en pixels physiques : la taille compacte (logique)
	// est convertie avec l'échelle DPI, sinon à 150 % la fenêtre déborde
	// de l'écran d'un tiers.
	e := rt.Echelle()
	if e <= 0 {
		e = 1
	}
	l := int(float64(largeurCompacte)*e + 0.5)
	h := int(float64(hauteurCompacte)*e + 0.5)
	m := int(float64(margeCompacte)*e + 0.5)
	a.mu.Lock()
	memo := a.positionCompacte
	a.mu.Unlock()
	if memo != nil &&
		memo[0] >= zx && memo[1] >= zy &&
		memo[0]+l <= zx+zl && memo[1]+h <= zy+zh {
		return memo[0], memo[1], true
	}
	return zx + zl - l - m, zy + zh - h - m, true
}

// CacherFenetre : binding frontend (bouton Réduire du mode compact).
// Passe par le même cacher() que l'icône : état caché toujours juste.
func (a *App) CacherFenetre() {
	if a.surCacher != nil {
		a.surCacher()
	}
}

type positionFenetre struct {
	X int `json:"x"`
	Y int `json:"y"`
}

// chargerPositionCompacte : relit <données>/fenetre.json au démarrage.
// Absent ou illisible : pas de position mémorisée, coin bas-droit.
func (a *App) chargerPositionCompacte() {
	if a.dossierFenetre == "" {
		return
	}
	brut, err := os.ReadFile(filepath.Join(a.dossierFenetre, "fenetre.json"))
	if err != nil {
		return
	}
	var pos positionFenetre
	if err := json.Unmarshal(brut, &pos); err != nil {
		return
	}
	a.mu.Lock()
	a.positionCompacte = &[2]int{pos.X, pos.Y}
	a.mu.Unlock()
}

// sauverPositionCompacte : écriture atomique (tmp + rename) de la position
// compacte mémorisée. Appelée en quittant le compact et à la fermeture.
func (a *App) sauverPositionCompacte() {
	if a.dossierFenetre == "" {
		return
	}
	// Fermeture de l'app en mode compact : la position actuelle fait foi.
	if a.fenetre.estCompact() && a.fenetreRuntime != nil {
		x, y := a.fenetreRuntime.Position()
		a.mu.Lock()
		a.positionCompacte = &[2]int{x, y}
		a.mu.Unlock()
	}
	a.mu.Lock()
	memo := a.positionCompacte
	a.mu.Unlock()
	if memo == nil {
		return
	}
	brut, err := json.Marshal(positionFenetre{X: memo[0], Y: memo[1]})
	if err != nil {
		return
	}
	cible := filepath.Join(a.dossierFenetre, "fenetre.json")
	tmp := cible + ".tmp"
	if err := os.WriteFile(tmp, brut, 0o600); err != nil {
		log.Printf("fenetre.json : %v", err)
		return
	}
	if err := os.Rename(tmp, cible); err != nil {
		log.Printf("fenetre.json : %v", err)
	}
}

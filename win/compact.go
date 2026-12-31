package main

import (
	"encoding/json"
	"log"
	"os"
	"path/filepath"
)

// Modes de la fenêtre unique Wails : complet (fenêtre normale), compact
// (panneau latéral toujours devant, plein contenu du chat) et mini (barre
// au-dessus de la barre des tâches quand le compact n'est pas utilisé).
// Le frontend ne change que sa mise en page (événement fenetre:mode) : Chat
// reste monté dans les trois modes, aucun abonnement perdu.
//
// Unités : Taille()/DefinirTaille() en pixels logiques ; Position(),
// DefinirPosition() et ZoneTravail() en pixels physiques absolus (Wails v2
// sous Windows). Echelle() convertit.

const (
	modeComplet = "complet"
	modeCompact = "compact"
	modeMini    = "mini"
	modeGuide   = "guide" // SAM tient la souris : son robot, sa bulle, la saisie

	largeurCompacte = 420 // panneau latéral par défaut (logique)
	margeCompacte   = 12
	minCompactL     = 320
	minCompactH     = 300
	largeurMini     = 300
	hauteurMini     = 56
	largeurGuide    = 476
	hauteurGuide    = 254 // barre de titre Windows comprise
	opaciteMin      = 30
	largeurComplete = 1200
	hauteurComplete = 800
	horsEcran       = -30000 // Windows range une fenêtre réduite à -32000
)

// FenetreRuntime : opérations fenêtre dont les modes ont besoin.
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
	// Reduite : dans la barre des tâches ; agrandie = elle l'était avant.
	// Windows donne alors une position hors écran (-32000).
	Reduite() (reduite, agrandie bool)
	// Derouler la remet à sa place sans prendre le focus.
	Derouler()
	Echelle() float64
	// ZoneTravail : rectangle utile de l'écran principal (hors barre des
	// tâches), en pixels physiques. ok=false si inconnu.
	ZoneTravail() (x, y, largeur, hauteur int, ok bool)
	// Opacite : 30..100 % (100 = opaque, transparence retirée).
	Opacite(pourcent int)
}

// geometrieCompacte : position (physique) + taille (logique) du compact.
type geometrieCompacte struct {
	X int `json:"x"`
	Y int `json:"y"`
	L int `json:"l,omitempty"`
	H int `json:"h,omitempty"`
}

// fichierFenetre : contenu de <données>/fenetre.json. Les anciens fichiers
// {x,y} (lot 7) se relisent tels quels : taille absente = défaut.
type fichierFenetre struct {
	geometrieCompacte
	Opacite int `json:"opacite,omitempty"`
}

// DefinirMode : binding frontend (« complet », « compact », « mini »).
func (a *App) DefinirMode(mode string) {
	switch mode {
	case modeComplet, modeCompact, modeMini:
		a.changerMode(mode)
	}
}

// BasculerCompact : compatibilité (menu de l'icône, bascule auto, frontend).
func (a *App) BasculerCompact(compact bool) {
	if compact {
		a.changerMode(modeCompact)
	} else {
		a.changerMode(modeComplet)
	}
}

// changerMode : une seule fonction de bascule, sérialisée. Sans le verrou,
// deux bascules simultanées (bouton, menu, tour_debut, inactivité)
// mémoriseraient la géométrie d'un mode comme celle d'un autre.
func (a *App) changerMode(mode string) {
	a.basculeMu.Lock()
	defer a.basculeMu.Unlock()
	avant := a.fenetre.modeActuel()
	if avant == mode {
		return
	}
	if rt := a.fenetreRuntime; rt != nil {
		a.quitterMode(rt, avant)
		a.entrerMode(rt, avant, mode)
	}
	a.fenetre.definirMode(mode)
	a.mu.Lock()
	opacite := a.opacite
	a.mu.Unlock()
	a.emetteur.Emit("fenetre:mode", map[string]any{"mode": mode, "opacite": opacite})
}

// quitterMode mémorise la géométrie du mode qu'on quitte.
func (a *App) quitterMode(rt FenetreRuntime, avant string) {
	reduite, agrandie := rt.Reduite()
	if reduite {
		rt.Derouler() // sinon c'est la position hors écran qu'on mémorise
	}
	switch avant {
	case modeComplet:
		l, h := rt.Taille()
		x, y := rt.Position()
		max := rt.Maximisee() || (reduite && agrandie)
		a.mu.Lock()
		a.tailleComplete = [2]int{l, h}
		a.positionComplete = [2]int{x, y}
		a.maximiseComplete = max
		a.mu.Unlock()
		if max {
			// SetSize sur une fenêtre agrandie ne la dés-agrandit pas.
			rt.DeMaximiser()
		}
	case modeCompact:
		x, y := rt.Position()
		l, h := rt.Taille()
		a.mu.Lock()
		a.geoCompacte = &geometrieCompacte{X: x, Y: y, L: l, H: h}
		a.mu.Unlock()
		a.sauverFenetre()
	}
}

func (a *App) entrerMode(rt FenetreRuntime, avant, mode string) {
	switch mode {
	case modeComplet:
		rt.ToujoursDevant(false)
		rt.Opacite(100)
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
	case modeCompact:
		rt.DefinirTailleMin(minCompactL, minCompactH)
		if g, ok := a.geometrieCompacteCible(rt); ok {
			rt.DefinirTaille(g.L, g.H)
			rt.DefinirPosition(g.X, g.Y)
		}
		rt.ToujoursDevant(true)
		a.mu.Lock()
		op := a.opacite
		a.mu.Unlock()
		rt.Opacite(op)
	case modeGuide:
		rt.DefinirTailleMin(0, 0)
		rt.DefinirTaille(largeurGuide, hauteurGuide)
		if x, y, ok := placeGuide(rt, nil); ok {
			rt.DefinirPosition(x, y)
		}
		rt.ToujoursDevant(true)
		rt.Opacite(100)
	case modeMini:
		rt.DefinirTailleMin(0, 0) // sinon le minimum du compact bloque la barre
		rt.DefinirTaille(largeurMini, hauteurMini)
		if zx, zy, zl, zh, ok := rt.ZoneTravail(); ok {
			e := echelleSure(rt)
			l, h, m := phys(largeurMini, e), phys(hauteurMini, e), phys(margeCompacte, e)
			rt.DefinirPosition(zx+zl-l-m, zy+zh-h-m)
		}
		rt.ToujoursDevant(true)
		rt.Opacite(100) // la barre doit rester lisible
	}
}

// ramener : appelé quand il rouvre MarexGen. Une fenêtre hors écran ou
// minuscule en mode complet revient au milieu : l'icône doit toujours marcher.
func (a *App) ramener() {
	rt := a.fenetreRuntime
	// Bascule en cours : elle place la fenêtre elle-même. Attendre ici
	// pourrait bloquer le fil de la fenêtre dont elle a besoin.
	if rt == nil || !a.basculeMu.TryLock() {
		return
	}
	defer a.basculeMu.Unlock()
	if reduite, _ := rt.Reduite(); reduite || a.fenetre.modeActuel() != modeComplet {
		return
	}
	x, y := rt.Position()
	l, h := rt.Taille()
	if x > horsEcran && y > horsEcran && l >= minCompactL && h >= minCompactH {
		return
	}
	zx, zy, zl, zh, ok := rt.ZoneTravail()
	if !ok {
		return
	}
	e := echelleSure(rt)
	l, h = min(largeurComplete, int(float64(zl)/e)), min(hauteurComplete, int(float64(zh)/e))
	rt.DefinirTailleMin(0, 0)
	rt.DefinirTaille(l, h)
	rt.DefinirPosition(zx+(zl-phys(l, e))/2, zy+(zh-phys(h, e))/2)
}

func echelleSure(rt FenetreRuntime) float64 {
	if e := rt.Echelle(); e > 0 {
		return e
	}
	return 1
}

func phys(logique int, e float64) int { return int(float64(logique)*e + 0.5) }

// geometrieCompacteCible : géométrie mémorisée si elle tient encore dans la
// zone de travail, sinon panneau latéral par défaut (420 de large, toute la
// hauteur utile moins les marges, collé à droite).
func (a *App) geometrieCompacteCible(rt FenetreRuntime) (geometrieCompacte, bool) {
	zx, zy, zl, zh, ok := rt.ZoneTravail()
	if !ok {
		return geometrieCompacte{}, false
	}
	e := echelleSure(rt)
	a.mu.Lock()
	memo := a.geoCompacte
	a.mu.Unlock()
	if memo != nil && memo.L >= minCompactL && memo.H >= minCompactH {
		l, h := phys(memo.L, e), phys(memo.H, e)
		if memo.X >= zx && memo.Y >= zy && memo.X+l <= zx+zl && memo.Y+h <= zy+zh {
			return *memo, true
		}
	}
	m := phys(margeCompacte, e)
	hl := int(float64(zh-2*m) / e) // hauteur utile en logique
	if hl < minCompactH {
		hl = minCompactH
	}
	return geometrieCompacte{
		X: zx + zl - phys(largeurCompacte, e) - m,
		Y: zy + m,
		L: largeurCompacte,
		H: hl,
	}, true
}

// DefinirOpacite : binding frontend (jauge du mode compact), 30..100 %.
func (a *App) DefinirOpacite(pourcent int) {
	if pourcent < opaciteMin {
		pourcent = opaciteMin
	}
	if pourcent > 100 {
		pourcent = 100
	}
	a.mu.Lock()
	a.opacite = pourcent
	a.mu.Unlock()
	if a.fenetre.modeActuel() == modeCompact && a.fenetreRuntime != nil {
		a.fenetreRuntime.Opacite(pourcent)
	}
	a.sauverFenetre()
}

// Opacite : binding frontend (valeur initiale de la jauge).
func (a *App) Opacite() int {
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.opacite
}

// CacherFenetre : binding frontend (bouton Réduire du mode compact).
// Passe par le même cacher() que l'icône : état caché toujours juste.
func (a *App) CacherFenetre() {
	if a.surCacher != nil {
		a.surCacher()
	}
}

// chargerFenetre : relit <données>/fenetre.json au démarrage.
func (a *App) chargerFenetre() {
	if a.dossierFenetre == "" {
		return
	}
	brut, err := os.ReadFile(filepath.Join(a.dossierFenetre, "fenetre.json"))
	if err != nil {
		return
	}
	var f fichierFenetre
	if err := json.Unmarshal(brut, &f); err != nil {
		return
	}
	a.mu.Lock()
	g := f.geometrieCompacte
	a.geoCompacte = &g
	if f.Opacite >= opaciteMin && f.Opacite <= 100 {
		a.opacite = f.Opacite
	}
	a.mu.Unlock()
}

// sauverFenetre : écriture atomique (tmp + rename). Appelée en quittant le
// compact, au changement d'opacité et à la fermeture de l'app.
func (a *App) sauverFenetre() {
	if a.dossierFenetre == "" {
		return
	}
	// Fermeture de l'app en mode compact : la géométrie actuelle fait foi.
	if a.fenetre.modeActuel() == modeCompact && a.fenetreRuntime != nil {
		x, y := a.fenetreRuntime.Position()
		l, h := a.fenetreRuntime.Taille()
		a.mu.Lock()
		a.geoCompacte = &geometrieCompacte{X: x, Y: y, L: l, H: h}
		a.mu.Unlock()
	}
	a.mu.Lock()
	f := fichierFenetre{Opacite: a.opacite}
	if a.geoCompacte != nil {
		f.geometrieCompacte = *a.geoCompacte
	}
	a.mu.Unlock()
	brut, err := json.Marshal(f)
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

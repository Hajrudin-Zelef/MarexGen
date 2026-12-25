package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"strings"
	"unicode"

	"marexgen/win/systeme"
)

// Lot 12 : raccourci clavier global (afficher/cacher le panneau compact
// depuis n'importe quelle application). Réglable ; "" = désactivé.
// Enregistré dans <données>/raccourci.json.

const raccourciDefaut = "Ctrl+Espace"
const raccourciParlerDefaut = "Ctrl+Maj+F9"

// Modificateurs RegisterHotKey.
const (
	modAlt     = 0x0001
	modControl = 0x0002
	modShift   = 0x0004
	modWin     = 0x0008
)

// RaccourciGlobal : enregistrement système (Windows : RegisterHotKey sur
// un thread dédié). Injectable pour les tests.
type RaccourciGlobal interface {
	Enregistrer(modificateurs, touche uint32, rappel func()) error
	Retirer()
}

// analyserRaccourci : « Ctrl+Alt+M », « ctrl + espace », « Win+Maj+F5 »…
// → modificateurs, code de touche virtuelle et forme canonique. Au moins
// Ctrl, Alt ou Win (Maj seul volerait des lettres ordinaires).
func analyserRaccourci(texte string) (uint32, uint32, string, error) {
	morceaux := strings.Split(texte, "+")
	var mods, touche uint32
	var nomTouche string
	for i, m := range morceaux {
		m = strings.TrimSpace(m)
		if m == "" {
			return 0, 0, "", fmt.Errorf("raccourci incomplet : %q", texte)
		}
		cle := strings.ToLower(m)
		derniere := i == len(morceaux)-1
		switch {
		case !derniere && (cle == "ctrl" || cle == "control" || cle == "contrôle"):
			mods |= modControl
		case !derniere && cle == "alt":
			mods |= modAlt
		case !derniere && (cle == "maj" || cle == "shift"):
			mods |= modShift
		case !derniere && (cle == "win" || cle == "windows"):
			mods |= modWin
		case derniere:
			vk, nom, err := codeTouche(cle)
			if err != nil {
				return 0, 0, "", err
			}
			touche, nomTouche = vk, nom
		default:
			return 0, 0, "", fmt.Errorf("modificateur inconnu : %q (Ctrl, Alt, Maj, Win)", m)
		}
	}
	if touche == 0 {
		return 0, 0, "", errors.New("touche manquante")
	}
	if mods&(modControl|modAlt|modWin) == 0 {
		return 0, 0, "", errors.New("ajoute Ctrl, Alt ou Win à la touche")
	}
	var parts []string
	for _, m := range []struct {
		bit uint32
		nom string
	}{{modControl, "Ctrl"}, {modAlt, "Alt"}, {modShift, "Maj"}, {modWin, "Win"}} {
		if mods&m.bit != 0 {
			parts = append(parts, m.nom)
		}
	}
	return mods, touche, strings.Join(append(parts, nomTouche), "+"), nil
}

func codeTouche(cle string) (uint32, string, error) {
	switch cle {
	case "espace", "space":
		return 0x20, "Espace", nil
	}
	if len(cle) == 1 {
		r := rune(strings.ToUpper(cle)[0])
		if (r >= 'A' && r <= 'Z') || unicode.IsDigit(r) {
			return uint32(r), string(r), nil
		}
	}
	if (len(cle) == 2 || len(cle) == 3) && cle[0] == 'f' {
		var n int
		if _, err := fmt.Sscanf(cle[1:], "%d", &n); err == nil && n >= 1 && n <= 12 && fmt.Sprint(n) == cle[1:] {
			return uint32(0x70 + n - 1), fmt.Sprintf("F%d", n), nil
		}
	}
	return 0, "", fmt.Errorf("touche non prise en charge : %q (lettre, chiffre, F1 à F12 ou Espace)", cle)
}

type fichierRaccourci struct {
	Raccourci *string `json:"raccourci"`
	Parler    *string `json:"parler,omitempty"`
}

func (a *App) lireFichierRaccourci() fichierRaccourci {
	brut, err := os.ReadFile(filepath.Join(a.dossierDonnees(), "raccourci.json"))
	if err != nil {
		return fichierRaccourci{}
	}
	var f fichierRaccourci
	if json.Unmarshal(brut, &f) != nil {
		return fichierRaccourci{}
	}
	return f
}

func (a *App) ecrireFichierRaccourci(f fichierRaccourci) {
	brut, _ := json.Marshal(f)
	if err := systeme.EcrireAtomique(filepath.Join(a.dossierDonnees(), "raccourci.json"), brut); err != nil {
		log.Printf("raccourci.json : %v", err)
	}
}

// raccourciEnregistre : valeur de raccourci.json, défaut si absent/illisible.
func (a *App) raccourciEnregistre() string {
	f := a.lireFichierRaccourci()
	if f.Raccourci == nil {
		return raccourciDefaut
	}
	return *f.Raccourci
}

// raccourciParlerEnregistre : ancien fichier sans « parler » = défaut.
func (a *App) raccourciParlerEnregistre() string {
	f := a.lireFichierRaccourci()
	if f.Parler == nil {
		return raccourciParlerDefaut
	}
	return *f.Parler
}

// appliquerRaccourci : (ré)enregistre auprès du système. Texte vide =
// désactivé. Rend la forme canonique.
func appliquerRaccourciSur(instance RaccourciGlobal, texte string, rappel func()) (string, error) {
	if instance == nil {
		return "", errors.New("raccourci global indisponible sur ce système")
	}
	texte = strings.TrimSpace(texte)
	if texte == "" {
		instance.Retirer()
		return "", nil
	}
	mods, touche, canon, err := analyserRaccourci(texte)
	if err != nil {
		return "", err
	}
	if err := instance.Enregistrer(mods, touche, func() {
		if rappel != nil {
			rappel()
		}
	}); err != nil {
		return "", err
	}
	return canon, nil
}

func (a *App) appliquerRaccourci(texte string) (string, error) {
	return appliquerRaccourciSur(a.raccourci, texte, func() {
		if a.surRaccourci != nil {
			a.surRaccourci()
		}
	})
}

func (a *App) appliquerRaccourciParler(texte string) (string, error) {
	return appliquerRaccourciSur(a.raccourciParler, texte, func() {
		if a.surParler != nil {
			a.surParler()
		}
	})
}

// demarrerRaccourci : au démarrage (main) — échec journalisé et gardé
// pour l'écran (raccourci déjà pris par une autre application).
func (a *App) demarrerRaccourci() {
	canon, err := a.appliquerRaccourci(a.raccourciEnregistre())
	a.mu.Lock()
	a.raccourciActif, a.erreurRaccourci = canon, ""
	if err != nil {
		a.erreurRaccourci = err.Error()
		log.Printf("raccourci global : %v", err)
	}
	a.mu.Unlock()
	enregistreParler := a.raccourciParlerEnregistre()
	canonParler, errParler := a.appliquerRaccourciParler(enregistreParler)
	if errParler != nil {
		canonParler = enregistreParler // pour nommer le raccourci refusé
	}
	a.mu.Lock()
	a.raccourciParlerActif, a.erreurRaccourciParler = canonParler, ""
	if errParler != nil {
		a.erreurRaccourciParler = errParler.Error()
		log.Printf("raccourci parler : %v", errParler)
	}
	a.mu.Unlock()
}

// Raccourci : binding — raccourci actif (Valeur) ou erreur du démarrage.
func (a *App) Raccourci() Resultat {
	a.mu.Lock()
	defer a.mu.Unlock()
	if a.erreurRaccourci != "" {
		return Resultat{Valeur: a.raccourciActif, Erreur: a.erreurRaccourci}
	}
	return Resultat{Valeur: a.raccourciActif}
}

// DefinirRaccourci : binding — change (ou désactive avec "") le raccourci.
// En cas d'échec, l'ancien est remis en place.
func (a *App) DefinirRaccourci(texte string) Resultat {
	a.raccourciMu.Lock()
	defer a.raccourciMu.Unlock()
	a.mu.Lock()
	ancien := a.raccourciActif
	actifParler := a.raccourciParlerActif
	a.mu.Unlock()
	if texte != "" {
		if _, _, canonVise, errAnalyse := analyserRaccourci(texte); errAnalyse == nil &&
			canonVise != "" && canonVise == actifParler {
			return Resultat{Valeur: ancien, Erreur: "ce raccourci est déjà celui de « Parler à SAM »"}
		}
	}
	canon, err := a.appliquerRaccourci(texte)
	if err != nil {
		if ancien != "" {
			if _, errRetour := a.appliquerRaccourci(ancien); errRetour != nil {
				ancien = ""
			}
		}
		a.mu.Lock()
		a.raccourciActif = ancien
		a.mu.Unlock()
		return Resultat{Valeur: ancien, Erreur: err.Error()}
	}
	f := a.lireFichierRaccourci()
	f.Raccourci = &canon
	a.ecrireFichierRaccourci(f)
	a.mu.Lock()
	a.raccourciActif, a.erreurRaccourci = canon, ""
	a.mu.Unlock()
	return Resultat{Valeur: canon}
}

// RaccourciParler : binding — raccourci « Parler à SAM » actif ou erreur.
func (a *App) RaccourciParler() Resultat {
	a.mu.Lock()
	defer a.mu.Unlock()
	if a.erreurRaccourciParler != "" {
		return Resultat{Valeur: a.raccourciParlerActif, Erreur: a.erreurRaccourciParler}
	}
	return Resultat{Valeur: a.raccourciParlerActif}
}

// DefinirRaccourciParler : change (ou désactive avec "") le raccourci
// « Parler à SAM ». Refus s'il est identique au premier ou déjà pris.
func (a *App) DefinirRaccourciParler(texte string) Resultat {
	a.raccourciMu.Lock()
	defer a.raccourciMu.Unlock()
	a.mu.Lock()
	ancien := a.raccourciParlerActif
	actifPremier := a.raccourciActif
	a.mu.Unlock()
	if texte != "" {
		if _, _, canonVise, errAnalyse := analyserRaccourci(texte); errAnalyse == nil &&
			canonVise != "" && canonVise == actifPremier {
			return Resultat{Valeur: ancien, Erreur: "ce raccourci est déjà celui du panneau compact"}
		}
	}
	canon, err := a.appliquerRaccourciParler(texte)
	if err != nil {
		if ancien != "" {
			if _, errRetour := a.appliquerRaccourciParler(ancien); errRetour != nil {
				ancien = ""
			}
		}
		a.mu.Lock()
		a.raccourciParlerActif = ancien
		a.mu.Unlock()
		return Resultat{Valeur: ancien, Erreur: err.Error()}
	}
	f := a.lireFichierRaccourci()
	f.Parler = &canon
	a.ecrireFichierRaccourci(f)
	a.mu.Lock()
	a.raccourciParlerActif, a.erreurRaccourciParler = canon, ""
	a.mu.Unlock()
	return Resultat{Valeur: canon}
}

// ParlerTermine : binding frontend — remet la fenêtre comme avant l'appui
// « Parler à SAM » (cachée si elle l'était, mode d'origine restauré).
func (a *App) ParlerTermine(cacheAvant bool, modeAvant string) {
	if a.surParlerTermine != nil {
		a.surParlerTermine(cacheAvant, modeAvant)
	}
}

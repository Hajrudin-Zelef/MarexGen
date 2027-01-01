//go:build windows

package main

import (
	_ "embed"
	"log"
	"runtime"
	"sync"
	"time"

	"github.com/energye/systray"

	"marexgen/win/socle"
)

// Icône de notification Windows (zone de notification, près de l'horloge).
// energye/systray : Go pur, pas de cgo. Sa boucle tourne dans sa propre
// goroutine, sans bloquer la boucle Wails.
//
//go:embed build/windows/icon.ico
var iconeTray []byte

// actionsTray : ce que l'icône peut demander à l'app (posé par main).
type actionsTray struct {
	afficher        func() // montrer la fenêtre + premier plan
	cacher          func() // cacher la fenêtre (l'app continue)
	quitter         func() // vrai arrêt : retirer l'icône puis runtime.Quit
	basculerCompact func() // bascule complet/compact + afficher
	parler          func() // « Parler à SAM »
	estCache        func() bool
	estAuto         func() bool
	poserAuto       func(bool) error
}

// demarrerTray lance l'icône. Clic gauche : afficher/cacher. Clic droit :
// menu Ouvrir / Lancer au démarrage (case) / Quitter.
func demarrerTray(actions actionsTray) {
	go func() {
		defer socle.Rattraper("icône")
		// La fenêtre de l'icône et sa boucle GetMessage doivent rester sur le
		// MÊME thread système : sans verrou, la goroutine peut changer de
		// thread entre la création de la fenêtre et la boucle, et l'icône ne
		// reçoit plus aucun clic.
		runtime.LockOSThread()
		systray.Run(func() { surTrayPret(actions) }, surTrayFini)
	}()
}

// Les clics sont appelés DANS la procédure de fenêtre de l'icône : chaque
// action part dans sa goroutine pour ne jamais bloquer la boucle de l'icône
// (Quitter attend justement que cette boucle traite WM_CLOSE).
func surTrayPret(actions actionsTray) {
	systray.SetIcon(iconeTray)
	systray.SetTooltip("MarexGen")
	systray.SetOnClick(func(menu systray.IMenu) {
		if actions.estCache() {
			go socle.Proteger("icône", func() { actions.afficher() })
		} else {
			go socle.Proteger("icône", func() { actions.cacher() })
		}
	})
	systray.SetOnRClick(func(menu systray.IMenu) {
		if menu != nil {
			menu.ShowMenu()
		}
	})
	systray.CreateMenu()
	ouvrir := systray.AddMenuItem("Ouvrir MarexGen", "Afficher la fenêtre")
	ouvrir.Click(func() { go socle.Proteger("icône", func() { actions.afficher() }) })
	compact := systray.AddMenuItem("Mode compact", "Petite fenêtre toujours au premier plan")
	compact.Click(func() { go socle.Proteger("icône", func() { actions.basculerCompact() }) })
	parler := systray.AddMenuItem("Parler à SAM", "Lui parler à la voix")
	parler.Click(func() {
		if actions.parler != nil {
			go socle.Proteger("icône", func() { actions.parler() })
		}
	})
	auto := systray.AddMenuItemCheckbox(
		"Lancer au démarrage de Windows",
		"Démarrer MarexGen (caché) à l'ouverture de session",
		actions.estAuto())
	auto.Click(func() {
		actif := !auto.Checked()
		if err := actions.poserAuto(actif); err != nil {
			log.Printf("démarrage automatique : %v", err)
			return
		}
		if actif {
			auto.Check()
		} else {
			auto.Uncheck()
		}
	})
	systray.AddSeparator()
	quitter := systray.AddMenuItem("Quitter", "Fermer MarexGen complètement")
	quitter.Click(func() { go socle.Proteger("icône", func() { actions.quitter() }) })
}

// Fin de l'icône : WM_DESTROY de la fenêtre de l'icône, une fois l'icône
// réellement retirée (systray appelle alors onExit).
var (
	trayFiniMu sync.Mutex
	trayFini   = make(chan struct{})
	trayFerme  bool
)

func surTrayFini() {
	trayFiniMu.Lock()
	defer trayFiniMu.Unlock()
	if !trayFerme {
		trayFerme = true
		close(trayFini)
	}
}

// definirInfobulleTray : « MarexGen — en train d'écrire… » pendant un tour.
func definirInfobulleTray(texte string) {
	systray.SetTooltip(texte)
}

// arreterTray retire l'icône avant de quitter (sinon elle reste fantôme
// dans la zone de notification jusqu'au survol de la souris). systray.Quit
// ne fait que poster WM_CLOSE : on attend que la boucle de l'icône l'ait
// traité (1 s max, au cas où l'icône n'a jamais démarré).
func arreterTray() {
	systray.Quit()
	select {
	case <-trayFini:
	case <-time.After(time.Second):
	}
}

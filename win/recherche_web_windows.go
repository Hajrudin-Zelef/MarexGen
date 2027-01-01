//go:build windows

package main

// Seconde WebView2 (lot 19-42). Elle vit dans son propre fil : une page
// lourde ne ralentit pas MarexGen, et une erreur du composant se rattrape ici
// au lieu de fermer l'app. Sa fenêtre est une fille de celle de MarexGen, donc
// elle bouge, se réduit et se cache avec elle.

import (
	"errors"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"runtime"
	"sync"
	"time"
	"unsafe"

	"github.com/wailsapp/go-webview2/pkg/edge"
	"golang.org/x/sys/windows"

	"marexgen/win/socle"
)

var (
	procCreateWindowExW  = user32.NewProc("CreateWindowExW")
	procDestroyWindow    = user32.NewProc("DestroyWindow")
	procSetWindowPosWeb  = user32.NewProc("SetWindowPos")
	procTranslateMessage = user32.NewProc("TranslateMessage")
	procDispatchMessageW = user32.NewProc("DispatchMessageW")
	procRegisterClassExW = user32.NewProc("RegisterClassExW")
	procDefWindowProcW   = user32.NewProc("DefWindowProcW")
)

const (
	wsChild          = 0x40000000
	wsClipSiblings   = 0x04000000
	wsClipChildren   = 0x02000000
	wsExNoParentNote = 0x00000004
	swpNoActivate    = 0x0010
	swpShowWindow    = 0x0040
	swpHideWindow    = 0x0080
	swpNoMove        = 0x0002
	swpNoSize        = 0x0001
	swpNoZOrder      = 0x0004
	wmReveil         = wmUser + 42

	// Un lien « nouvel onglet » ouvrirait une fenêtre hors de MarexGen : il
	// s'ouvre à la place de la page, « Retour » y ramène.
	memeFenetre = `(()=>{if(window.top!==window)return;
window.open=u=>{if(u)location.href=u;return null};
addEventListener('click',e=>{const a=e.target instanceof Element&&e.target.closest('a[target]');if(a)a.target='_self'},true);
addEventListener('submit',e=>{if(e.target.target)e.target.target='_self'},true)})()`
)

const classeWeb = "MarexGenRechercheWeb"

// classeFenetreWin : WNDCLASSEXW.
type classeFenetreWin struct {
	taille, style             uint32
	procedure                 uintptr
	extraClasse, extraFenetre int32
	instance, icone, curseur  uintptr
	fond                      uintptr
	menu, nom                 *uint16
	petiteIcone               uintptr
}

// enregistrerClasse : une seule fois, la fenêtre hôte n'a rien à faire
// d'autre que porter la page.
var enregistrerClasse = sync.OnceValue(func() error {
	nom, err := windows.UTF16PtrFromString(classeWeb)
	if err != nil {
		return err
	}
	const couleurFenetre = 5 // COLOR_WINDOW
	c := classeFenetreWin{procedure: procDefWindowProcW.Addr(), nom: nom, fond: couleurFenetre + 1}
	c.taille = uint32(unsafe.Sizeof(c))
	if r, _, err := procRegisterClassExW.Call(uintptr(unsafe.Pointer(&c))); r == 0 {
		return err
	}
	return nil
})

type vueWebWindows struct {
	surEtat func(etatWeb)

	mu     sync.Mutex
	ordres []func()
	tid    uint32
	fini   chan struct{} // fermé quand le fil s'arrête ; nil : pas de fil

	// Le reste n'est lu et écrit que dans le fil.
	hote       uintptr
	chromium   *edge.Chromium
	controleur *edge.ICoreWebView2Controller
	echelle    *edge.ICoreWebView2Controller3 // nil : WebView2 ancien
	page       *edge.ICoreWebView2
	cadre      CadreWeb
	affichee   bool // une page est demandée (pas « Fermer »)
	arreter    bool
}

func nouvelleVueWeb(surEtat func(etatWeb)) vueWeb { return &vueWebWindows{surEtat: surEtat} }

func (v *vueWebWindows) poster(ordre func()) {
	v.mu.Lock()
	defer v.mu.Unlock()
	if v.fini == nil {
		return // pas de page à l'écran : rien à faire
	}
	v.ordres = append(v.ordres, ordre)
	if v.tid != 0 {
		procPostThreadMessageW.Call(uintptr(v.tid), wmReveil, 0, 0)
	}
}

// demarrer lance le fil s'il ne tourne pas ; vrai s'il vient d'être lancé.
func (v *vueWebWindows) demarrer() bool {
	v.mu.Lock()
	defer v.mu.Unlock()
	if v.fini != nil {
		return false
	}
	fini := make(chan struct{})
	v.fini = fini
	go socle.Proteger("page web", func() { v.fil(fini) })
	return true
}

func (v *vueWebWindows) Preparer() {
	if v.demarrer() {
		v.poster(func() { _ = v.page.Navigate(accueilWeb) })
	}
}

func (v *vueWebWindows) Ouvrir(adresse string, cadre CadreWeb) {
	v.demarrer()
	v.poster(func() {
		v.affichee, v.cadre = true, cadre
		if err := v.page.Navigate(adresse); err != nil {
			v.surEtat(etatWeb{Erreur: "La page ne s'ouvre pas."})
			log.Printf("recherche web : %v", err)
		}
		v.appliquer()
	})
}

func (v *vueWebWindows) Placer(cadre CadreWeb) {
	v.poster(func() {
		v.cadre = cadre
		v.appliquer()
	})
}

func (v *vueWebWindows) Retour(estDepart func(string) bool, auDepart func()) {
	v.poster(func() {
		if adresse, err := v.page.GetSource(); err == nil && estDepart(adresse) {
			auDepart()
			return
		}
		v.executer("history.back()")
	})
}

func (v *vueWebWindows) Avancer() { v.poster(func() { v.executer("history.forward()") }) }

func (v *vueWebWindows) Actualiser() { v.poster(func() { v.executer("location.reload()") }) }

func (v *vueWebWindows) Vider() {
	v.poster(func() {
		v.affichee = false
		v.appliquer()
		_ = v.page.Navigate(accueilWeb)
	})
}

func (v *vueWebWindows) Fermer() {
	v.mu.Lock()
	fini := v.fini
	v.mu.Unlock()
	if fini == nil {
		return
	}
	v.poster(func() { v.arreter = true })
	select {
	case <-fini:
	case <-time.After(time.Second): // ne jamais retenir la fermeture de l'app
	}
}

func (v *vueWebWindows) executer(script string) {
	// La réponse « en cours » n'est pas une erreur (même règle que Wails).
	if err := v.page.ExecuteScript(script, nil); err != nil && !errors.Is(err, windows.ERROR_IO_PENDING) {
		log.Printf("recherche web : %v", err)
	}
}

// appliquer pose la fenêtre à sa place. Le bord gauche caché par un menu est
// rogné, la page garde sa largeur : rien ne se redessine.
func (v *vueWebWindows) appliquer() {
	c := v.cadre
	if !v.affichee || !c.Visible {
		procSetWindowPosWeb.Call(v.hote, 0, 0, 0, 0, 0,
			swpNoActivate|swpNoMove|swpNoSize|swpNoZOrder|swpHideWindow)
		_ = v.controleur.PutIsVisible(false)
		return
	}
	if v.echelle != nil {
		_ = v.echelle.PutRasterizationScale(c.Echelle)
	}
	_ = v.controleur.PutBounds(edge.Rect{
		Left: int32(-c.Gauche), Top: 0,
		Right: int32(c.Largeur - c.Gauche), Bottom: int32(c.Hauteur),
	})
	// 0 = HWND_TOP : au-dessus de l'interface, qui est aussi une fille.
	procSetWindowPosWeb.Call(v.hote, 0, uintptr(c.X+c.Gauche), uintptr(c.Y),
		uintptr(c.Largeur-c.Gauche), uintptr(c.Hauteur), swpNoActivate|swpShowWindow)
	_ = v.controleur.PutIsVisible(true)
}

func (v *vueWebWindows) fil(fini chan struct{}) {
	runtime.LockOSThread() // jamais déverrouillé : le fil meurt avec la goroutine
	defer func() {
		v.mu.Lock()
		v.tid, v.fini, v.ordres = 0, nil, nil
		v.mu.Unlock()
		close(fini)
	}()
	const appartement = 2 // COINIT_APARTMENTTHREADED, exigé par WebView2
	if r, _, _ := procCoInitializeEx.Call(0, appartement); int32(r) < 0 {
		v.surEtat(etatWeb{Erreur: "La recherche web n'a pas pu démarrer."})
		return
	}
	defer procCoUninitialize.Call()
	err := v.creer()
	defer func() {
		if v.hote != 0 {
			procDestroyWindow.Call(v.hote)
		}
		v.hote, v.chromium, v.controleur, v.echelle, v.page = 0, nil, nil, nil, nil
		v.affichee, v.arreter = false, false
	}()
	if err != nil {
		log.Printf("recherche web : %v", err)
		v.surEtat(etatWeb{Erreur: "La recherche web n'a pas pu démarrer."})
		return
	}
	var m msgWin
	procPeekMessageW.Call(uintptr(unsafe.Pointer(&m)), 0, wmUser, wmUser, pmNoRemove)
	v.mu.Lock()
	v.tid = windows.GetCurrentThreadId()
	v.mu.Unlock()
	for {
		if !v.faire() {
			return
		}
		ret, _, _ := procGetMessageW.Call(uintptr(unsafe.Pointer(&m)), 0, 0, 0)
		if int32(ret) <= 0 {
			return
		}
		v.distribuer(&m)
	}
}

// faire exécute les ordres en attente ; faux : il faut s'arrêter.
func (v *vueWebWindows) faire() bool {
	for {
		v.mu.Lock()
		ordres := v.ordres
		v.ordres = nil
		v.mu.Unlock()
		if len(ordres) == 0 {
			return true
		}
		for _, ordre := range ordres {
			v.lancer(ordre)
			if v.arreter {
				return false
			}
		}
	}
}

func (v *vueWebWindows) lancer(ordre func()) {
	defer v.rattraper(nil)
	ordre()
}

func (v *vueWebWindows) distribuer(m *msgWin) {
	defer v.rattraper(nil)
	procTranslateMessage.Call(uintptr(unsafe.Pointer(m)))
	procDispatchMessageW.Call(uintptr(unsafe.Pointer(m)))
}

// rattraper : le composant ferme le programme après une erreur. La fonction
// posée dans SetErrorCallback panique avant, et l'erreur s'arrête ici.
func (v *vueWebWindows) rattraper(err *error) {
	if r := recover(); r != nil {
		if err != nil {
			*err = fmt.Errorf("%v", r)
			return
		}
		log.Printf("recherche web : %v", r)
	}
}

func (v *vueWebWindows) creer() (err error) {
	defer v.rattraper(&err)
	parent, err := notreFenetre()
	if err != nil {
		return err
	}
	if err := enregistrerClasse(); err != nil {
		return err
	}
	classe, err := windows.UTF16PtrFromString(classeWeb)
	if err != nil {
		return err
	}
	hote, _, errHote := procCreateWindowExW.Call(wsExNoParentNote, uintptr(unsafe.Pointer(classe)), 0,
		wsChild|wsClipSiblings|wsClipChildren, 0, 0, 10, 10, parent, 0, 0, 0)
	if hote == 0 {
		return fmt.Errorf("fenêtre de la page : %w", errHote)
	}
	v.hote = hote

	c := edge.NewChromium()
	c.SetErrorCallback(func(err error) { panic(err) })
	// Dossier à part : ni les cookies ni les réglages de l'interface.
	c.DataPath = filepath.Join(dossierLicence(), "recherche-web")
	if err := os.MkdirAll(c.DataPath, 0o700); err != nil {
		return err
	}
	c.AdditionalBrowserArgs = []string{regleSansPisteurs()}
	c.SetGlobalPermission(edge.CoreWebView2PermissionStateDeny) // micro, caméra, position…
	c.NavigationCompletedCallback = func(sender *edge.ICoreWebView2, _ *edge.ICoreWebView2NavigationCompletedEventArgs) {
		if adresse, err := sender.GetSource(); err == nil && v.affichee {
			v.surEtat(etatWeb{Adresse: adresse})
		}
	}
	c.ProcessFailedCallback = func(_ *edge.ICoreWebView2, args *edge.ICoreWebView2ProcessFailedEventArgs) {
		// Les autres pannes se réparent seules ou montrent une page d'erreur.
		if genre, err := args.GetProcessFailedKind(); err != nil || genre != edge.COREWEBVIEW2_PROCESS_FAILED_KIND_BROWSER_PROCESS_EXITED {
			return
		}
		v.surEtat(etatWeb{Erreur: "La page s'est arrêtée."})
		v.arreter = true // la prochaine recherche repart de zéro
		v.poster(func() {})
	}
	if !c.Embed(hote) || c.GetController() == nil {
		return errors.New("WebView2 indisponible")
	}
	v.chromium, v.controleur = c, c.GetController()
	v.echelle = v.controleur.GetICoreWebView2Controller3()
	if v.page, err = v.controleur.GetCoreWebView2(); err != nil {
		return err
	}
	reglages, err := v.page.GetSettings()
	if err != nil {
		return err
	}
	// Sans ces deux refus, une page ne doit pas s'afficher : ce sont eux qui
	// l'empêchent de parler à MarexGen.
	if err := errors.Join(reglages.PutIsWebMessageEnabled(false), reglages.PutAreHostObjectsAllowed(false)); err != nil {
		return err
	}
	_ = reglages.PutAreDevToolsEnabled(false)
	if s4 := reglages.GetICoreWebView2Settings4(); s4 != nil {
		_ = s4.PutIsPasswordAutosaveEnabled(false)
		_ = s4.PutIsGeneralAutofillEnabled(false)
	}
	_ = c.AllowExternalDrag(false)
	return v.page.AddScriptToExecuteOnDocumentCreated(memeFenetre, nil)
}

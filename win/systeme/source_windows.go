//go:build windows

package systeme

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	"sync"
	"syscall"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"
	"golang.org/x/sys/windows/registry"
)

// Source Windows : API Win32 en lecture seule. Aucun appel ne demande de
// droits d'administrateur (gestionnaire de services ouvert en simple
// énumération, processus ouverts en « informations limitées »).

var (
	kernel32 = windows.NewLazySystemDLL("kernel32.dll")
	user32   = windows.NewLazySystemDLL("user32.dll")
	dwmapi   = windows.NewLazySystemDLL("dwmapi.dll")

	procGetSystemTimes          = kernel32.NewProc("GetSystemTimes")
	procGlobalMemoryStatusEx    = kernel32.NewProc("GlobalMemoryStatusEx")
	procGetSystemPowerStatus    = kernel32.NewProc("GetSystemPowerStatus")
	procK32GetProcessMemoryInfo = kernel32.NewProc("K32GetProcessMemoryInfo")
	procGetWindowTextW          = user32.NewProc("GetWindowTextW")
	procGetWindowTextLengthW    = user32.NewProc("GetWindowTextLengthW")
	procGetWindowLongPtrW       = user32.NewProc("GetWindowLongPtrW")
	procDwmGetWindowAttribute   = dwmapi.NewProc("DwmGetWindowAttribute")
)

const (
	gwlExStyle      = ^uintptr(19) // GWL_EXSTYLE = -20
	wsExToolWindow  = 0x00000080
	dwmwaCloaked    = 14
	fenetresMax     = 60
	titreFenetreMax = 300
	applicationsMax = 1000
)

type sourceWindows struct{}

// NouvelleSource : source réelle (Windows).
func NouvelleSource() Source { return sourceWindows{} }

func (sourceWindows) NombreCPU() int { return runtime.NumCPU() }

func filetime(ft windows.Filetime) uint64 {
	return uint64(ft.HighDateTime)<<32 | uint64(ft.LowDateTime)
}

// ── processus ────────────────────────────────────────────────────────────────

type compteursMemoire struct {
	Cb                         uint32
	PageFaultCount             uint32
	PeakWorkingSetSize         uintptr
	WorkingSetSize             uintptr
	QuotaPeakPagedPoolUsage    uintptr
	QuotaPagedPoolUsage        uintptr
	QuotaPeakNonPagedPoolUsage uintptr
	QuotaNonPagedPoolUsage     uintptr
	PagefileUsage              uintptr
	PeakPagefileUsage          uintptr
}

func (sourceWindows) Processus() ([]ProcessusBrut, error) {
	snap, err := windows.CreateToolhelp32Snapshot(windows.TH32CS_SNAPPROCESS, 0)
	if err != nil {
		return nil, fmt.Errorf("liste des processus : %w", err)
	}
	defer windows.CloseHandle(snap)
	var e windows.ProcessEntry32
	e.Size = uint32(unsafe.Sizeof(e))
	if err := windows.Process32First(snap, &e); err != nil {
		return nil, fmt.Errorf("liste des processus : %w", err)
	}
	var liste []ProcessusBrut
	for {
		p := ProcessusBrut{PID: e.ProcessID, Nom: windows.UTF16ToString(e.ExeFile[:])}
		if p.PID > 4 { // 0 = inactif, 4 = System : non ouvrables
			lireProcessus(&p)
		}
		liste = append(liste, p)
		if err := windows.Process32Next(snap, &e); err != nil {
			if errors.Is(err, windows.ERROR_NO_MORE_FILES) {
				break
			}
			return liste, fmt.Errorf("liste des processus : %w", err)
		}
	}
	return liste, nil
}

// lireProcessus : temps CPU et mémoire (working set). Un processus protégé
// ou d'un autre utilisateur peut refuser : il reste listé, à 0.
func lireProcessus(p *ProcessusBrut) {
	h, err := windows.OpenProcess(windows.PROCESS_QUERY_LIMITED_INFORMATION|windows.PROCESS_VM_READ, false, p.PID)
	if err != nil {
		h, err = windows.OpenProcess(windows.PROCESS_QUERY_LIMITED_INFORMATION, false, p.PID)
		if err != nil {
			return
		}
	}
	defer windows.CloseHandle(h)
	var creation, sortie, noyau, utilisateur windows.Filetime
	if windows.GetProcessTimes(h, &creation, &sortie, &noyau, &utilisateur) == nil {
		p.TempsCPU = filetime(noyau) + filetime(utilisateur)
		p.TempsCPUValide = true
	}
	var m compteursMemoire
	m.Cb = uint32(unsafe.Sizeof(m))
	if r, _, _ := procK32GetProcessMemoryInfo.Call(uintptr(h), uintptr(unsafe.Pointer(&m)), uintptr(m.Cb)); r != 0 {
		p.MemoireOctets = uint64(m.WorkingSetSize)
	}
}

// ── services ─────────────────────────────────────────────────────────────────

func (sourceWindows) Services() ([]Service, error) {
	h, err := windows.OpenSCManager(nil, nil, windows.SC_MANAGER_CONNECT|windows.SC_MANAGER_ENUMERATE_SERVICE)
	if err != nil {
		return nil, fmt.Errorf("gestionnaire de services : %w", err)
	}
	defer windows.CloseServiceHandle(h)
	var besoin, rendus uint32
	var buf []byte
	for {
		var p *byte
		if len(buf) > 0 {
			p = &buf[0]
		}
		err = windows.EnumServicesStatusEx(h, windows.SC_ENUM_PROCESS_INFO, windows.SERVICE_WIN32,
			windows.SERVICE_STATE_ALL, p, uint32(len(buf)), &besoin, &rendus, nil, nil)
		if err == nil {
			break
		}
		if !errors.Is(err, syscall.ERROR_MORE_DATA) || besoin <= uint32(len(buf)) {
			return nil, fmt.Errorf("liste des services : %w", err)
		}
		buf = make([]byte, besoin)
	}
	if rendus == 0 {
		return []Service{}, nil
	}
	bruts := unsafe.Slice((*windows.ENUM_SERVICE_STATUS_PROCESS)(unsafe.Pointer(&buf[0])), int(rendus))
	services := make([]Service, 0, len(bruts))
	for _, b := range bruts {
		s := Service{
			Nom:       windows.UTF16PtrToString(b.ServiceName),
			Affichage: windows.UTF16PtrToString(b.DisplayName),
		}
		switch b.ServiceStatusProcess.CurrentState {
		case windows.SERVICE_RUNNING:
			s.Etat = "en cours"
		case windows.SERVICE_STOPPED:
			s.Etat = "arrêté"
		default:
			s.Etat = "autre"
		}
		s.Demarrage = typeDemarrage(h, b.ServiceName)
		services = append(services, s)
	}
	sort.Slice(services, func(i, j int) bool { return services[i].Nom < services[j].Nom })
	return services, nil
}

// typeDemarrage : "" si la configuration n'est pas lisible (droits).
func typeDemarrage(gestionnaire windows.Handle, nom *uint16) string {
	s, err := windows.OpenService(gestionnaire, nom, windows.SERVICE_QUERY_CONFIG)
	if err != nil {
		return ""
	}
	defer windows.CloseServiceHandle(s)
	var besoin uint32
	err = windows.QueryServiceConfig(s, nil, 0, &besoin)
	if !errors.Is(err, windows.ERROR_INSUFFICIENT_BUFFER) || besoin == 0 {
		return ""
	}
	buf := make([]byte, besoin)
	cfg := (*windows.QUERY_SERVICE_CONFIG)(unsafe.Pointer(&buf[0]))
	if windows.QueryServiceConfig(s, cfg, besoin, &besoin) != nil {
		return ""
	}
	switch cfg.StartType {
	case windows.SERVICE_AUTO_START:
		// Différé ou « sur déclencheur » : Windows les arrête lui-même
		// quand ils n'ont plus rien à faire (ex. sppsvc) → jamais d'alerte.
		if b := configService2(s, windows.SERVICE_CONFIG_DELAYED_AUTO_START_INFO); len(b) >= 4 &&
			(*windows.SERVICE_DELAYED_AUTO_START_INFO)(unsafe.Pointer(&b[0])).IsDelayedAutoStartUp != 0 {
			return "auto différé"
		}
		// SERVICE_TRIGGER_INFO commence par cTriggers (DWORD).
		if b := configService2(s, windows.SERVICE_CONFIG_TRIGGER_INFO); len(b) >= 4 &&
			*(*uint32)(unsafe.Pointer(&b[0])) > 0 {
			return "auto déclencheur"
		}
		return "auto"
	case windows.SERVICE_DEMAND_START:
		return "manuel"
	case windows.SERVICE_DISABLED:
		return "désactivé"
	default:
		return "autre"
	}
}

// configService2 : QueryServiceConfig2 (taille demandée puis lecture) ;
// nil si illisible.
func configService2(s windows.Handle, niveau uint32) []byte {
	var besoin uint32
	err := windows.QueryServiceConfig2(s, niveau, nil, 0, &besoin)
	if !errors.Is(err, windows.ERROR_INSUFFICIENT_BUFFER) || besoin == 0 {
		return nil
	}
	buf := make([]byte, besoin)
	if windows.QueryServiceConfig2(s, niveau, &buf[0], besoin, &besoin) != nil {
		return nil
	}
	return buf
}

// ── disques ──────────────────────────────────────────────────────────────────

func (sourceWindows) Disques() ([]Disque, error) {
	buf := make([]uint16, 512)
	n, err := windows.GetLogicalDriveStrings(uint32(len(buf)), &buf[0])
	if err != nil {
		return nil, fmt.Errorf("lecteurs : %w", err)
	}
	if int(n) > len(buf) {
		buf = make([]uint16, n)
		if n, err = windows.GetLogicalDriveStrings(uint32(len(buf)), &buf[0]); err != nil {
			return nil, fmt.Errorf("lecteurs : %w", err)
		}
	}
	var disques []Disque
	for _, racine := range strings.Split(windows.UTF16ToString(nulEnSep(buf[:n])), "|") {
		if racine == "" {
			continue
		}
		p, err := windows.UTF16PtrFromString(racine)
		if err != nil || windows.GetDriveType(p) != windows.DRIVE_FIXED {
			continue
		}
		var libreAppelant, total, libre uint64
		if windows.GetDiskFreeSpaceEx(p, &libreAppelant, &total, &libre) != nil || total == 0 {
			continue
		}
		disques = append(disques, Disque{
			Lecteur:    strings.TrimSuffix(racine, `\`),
			TotalGo:    arrondi(float64(total) / (1 << 30)),
			LibreGo:    arrondi(float64(libreAppelant) / (1 << 30)),
			LibrePourc: arrondi(100 * float64(libreAppelant) / float64(total)),
		})
	}
	return disques, nil
}

// nulEnSep : "C:\␀D:\␀␀" → "C:\|D:\|" (liste de chaînes séparées par NUL).
func nulEnSep(b []uint16) []uint16 {
	out := make([]uint16, len(b))
	for i, c := range b {
		if c == 0 {
			out[i] = '|'
		} else {
			out[i] = c
		}
	}
	return out
}

// ── programmes au démarrage ──────────────────────────────────────────────────

func (sourceWindows) Demarrage() ([]ProgrammeDemarrage, error) {
	const run = `Software\Microsoft\Windows\CurrentVersion\Run`
	cles := []struct {
		racine registry.Key
		nom    string
		chemin string
	}{
		{registry.CURRENT_USER, `HKCU\Run`, run},
		{registry.LOCAL_MACHINE, `HKLM\Run`, run},
		{registry.LOCAL_MACHINE, `HKLM\Run (32 bits)`, `Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run`},
	}
	var liste []ProgrammeDemarrage
	var erreurs []string
	for _, c := range cles {
		k, err := registry.OpenKey(c.racine, c.chemin, registry.QUERY_VALUE)
		if err != nil {
			if !errors.Is(err, registry.ErrNotExist) {
				erreurs = append(erreurs, c.nom+" : "+err.Error())
			}
			continue
		}
		noms, err := k.ReadValueNames(-1)
		if err != nil {
			erreurs = append(erreurs, c.nom+" : "+err.Error())
		}
		for _, nom := range noms {
			valeur, _, err := k.GetStringValue(nom)
			if err != nil {
				continue // valeur non texte : pas un programme
			}
			liste = append(liste, ProgrammeDemarrage{Nom: nom, Commande: valeur, Source: c.nom})
		}
		k.Close()
	}
	dossiers := []struct{ nom, chemin string }{
		{"Dossier Démarrage", filepath.Join(os.Getenv("APPDATA"), `Microsoft\Windows\Start Menu\Programs\Startup`)},
		{"Dossier Démarrage (tous)", filepath.Join(os.Getenv("ProgramData"), `Microsoft\Windows\Start Menu\Programs\Startup`)},
	}
	for _, d := range dossiers {
		entrees, err := os.ReadDir(d.chemin)
		if err != nil {
			if !errors.Is(err, os.ErrNotExist) {
				erreurs = append(erreurs, d.nom+" : "+err.Error())
			}
			continue
		}
		for _, e := range entrees {
			if e.IsDir() || strings.EqualFold(e.Name(), "desktop.ini") {
				continue
			}
			liste = append(liste, ProgrammeDemarrage{
				Nom:      strings.TrimSuffix(e.Name(), filepath.Ext(e.Name())),
				Commande: filepath.Join(d.chemin, e.Name()),
				Source:   d.nom,
			})
		}
	}
	if len(erreurs) > 0 {
		// Liste partielle : on la refuse en entier, sinon les programmes
		// illisibles « disparaîtraient » de la référence et reviendraient
		// plus tard comme « nouveaux » (fausses alertes).
		return nil, errors.New(strings.Join(erreurs, " ; "))
	}
	return liste, nil
}

// ── applications installées ─────────────────────────────────────────────────

func (sourceWindows) Applications() ([]Application, error) {
	const desinstall = `Software\Microsoft\Windows\CurrentVersion\Uninstall`
	cles := []struct {
		racine registry.Key
		chemin string
	}{
		{registry.LOCAL_MACHINE, desinstall},
		{registry.LOCAL_MACHINE, `Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall`},
		{registry.CURRENT_USER, desinstall},
	}
	vues := map[string]bool{}
	var applis []Application
	lues := 0
	for _, c := range cles {
		k, err := registry.OpenKey(c.racine, c.chemin, registry.ENUMERATE_SUB_KEYS)
		if err != nil {
			continue
		}
		lues++
		sous, _ := k.ReadSubKeyNames(-1)
		k.Close()
		for _, nom := range sous {
			sk, err := registry.OpenKey(c.racine, c.chemin+`\`+nom, registry.QUERY_VALUE)
			if err != nil {
				continue
			}
			affiche, _, _ := sk.GetStringValue("DisplayName")
			systeme, _, _ := sk.GetIntegerValue("SystemComponent")
			parent, _, _ := sk.GetStringValue("ParentKeyName")
			version, _, _ := sk.GetStringValue("DisplayVersion")
			editeur, _, _ := sk.GetStringValue("Publisher")
			date, _, _ := sk.GetStringValue("InstallDate")
			sk.Close()
			affiche = strings.TrimSpace(affiche)
			if affiche == "" || systeme == 1 || parent != "" {
				continue // composant système ou mise à jour : pas une appli
			}
			cle := strings.ToLower(affiche + "|" + version)
			if vues[cle] {
				continue
			}
			vues[cle] = true
			applis = append(applis, Application{Nom: affiche, Version: version, Editeur: editeur, Date: date})
		}
	}
	if lues == 0 {
		return nil, errors.New("aucune clé de désinstallation lisible")
	}
	sort.Slice(applis, func(i, j int) bool { return strings.ToLower(applis[i].Nom) < strings.ToLower(applis[j].Nom) })
	if len(applis) > applicationsMax {
		applis = applis[:applicationsMax]
	}
	return applis, nil
}

// ── fichiers récents ─────────────────────────────────────────────────────────

func (sourceWindows) FichiersRecents(n int) ([]FichierRecent, error) {
	dossier := filepath.Join(os.Getenv("APPDATA"), `Microsoft\Windows\Recent`)
	entrees, err := os.ReadDir(dossier)
	if err != nil {
		return nil, fmt.Errorf("dossier Récent : %w", err)
	}
	var recents []FichierRecent
	for _, e := range entrees {
		if e.IsDir() || !strings.EqualFold(filepath.Ext(e.Name()), ".lnk") {
			continue
		}
		info, err := e.Info()
		if err != nil {
			continue
		}
		recents = append(recents, FichierRecent{
			Nom:  strings.TrimSuffix(e.Name(), filepath.Ext(e.Name())),
			Date: info.ModTime(),
		})
	}
	sort.Slice(recents, func(i, j int) bool { return recents[i].Date.After(recents[j].Date) })
	if len(recents) > n {
		recents = recents[:n]
	}
	return recents, nil
}

// ── fenêtres ─────────────────────────────────────────────────────────────────

// Le rappel d'EnumWindows est créé UNE fois (windows.NewCallback a un
// nombre limité d'emplacements par processus) ; l'énumération est
// sérialisée par fenetresMu, qui protège aussi fenetresTrouvees.
var (
	fenetresMu       sync.Mutex
	fenetresTrouvees []windows.HWND
	rappelOnce       sync.Once
	rappelFenetres   uintptr
)

func (sourceWindows) Fenetres() ([]Fenetre, error) {
	rappelOnce.Do(func() {
		rappelFenetres = windows.NewCallback(func(h windows.HWND, _ uintptr) uintptr {
			fenetresTrouvees = append(fenetresTrouvees, h)
			return 1 // continuer
		})
	})
	fenetresMu.Lock()
	fenetresTrouvees = fenetresTrouvees[:0]
	err := windows.EnumWindows(rappelFenetres, nil)
	poignees := append([]windows.HWND(nil), fenetresTrouvees...)
	fenetresMu.Unlock()
	if err != nil {
		return nil, fmt.Errorf("liste des fenêtres : %w", err)
	}
	premier := windows.GetForegroundWindow()
	nomsProcessus := map[uint32]string{}
	var fenetres []Fenetre
	moi := uint32(os.Getpid())
	for _, h := range poignees {
		if !windows.IsWindowVisible(h) || estCachee(h) {
			continue
		}
		var pid uint32
		windows.GetWindowThreadProcessId(h, &pid)
		// Nos propres fenêtres sont ignorées : lire leur titre enverrait un
		// message au thread de l'interface depuis ce thread de collecte.
		if pid == moi {
			continue
		}
		titre := titreFenetre(h)
		if titre == "" {
			continue
		}
		nom, ok := nomsProcessus[pid]
		if !ok {
			nom = nomProcessus(pid)
			nomsProcessus[pid] = nom
		}
		f := Fenetre{Titre: titre, Processus: nom, PremierPlan: h == premier}
		if f.PremierPlan {
			fenetres = append([]Fenetre{f}, fenetres...)
		} else {
			fenetres = append(fenetres, f)
		}
		if len(fenetres) >= fenetresMax {
			break
		}
	}
	return fenetres, nil
}

// estCachee : fenêtre d'outil ou « masquée » par le gestionnaire de bureau
// (applis UWP en arrière-plan, autres bureaux virtuels).
func estCachee(h windows.HWND) bool {
	style, _, _ := procGetWindowLongPtrW.Call(uintptr(h), gwlExStyle)
	if style&wsExToolWindow != 0 {
		return true
	}
	if procDwmGetWindowAttribute.Find() != nil {
		return false
	}
	var masquee uint32
	r, _, _ := procDwmGetWindowAttribute.Call(uintptr(h), dwmwaCloaked,
		uintptr(unsafe.Pointer(&masquee)), unsafe.Sizeof(masquee))
	return r == 0 && masquee != 0
}

func titreFenetre(h windows.HWND) string {
	n, _, _ := procGetWindowTextLengthW.Call(uintptr(h))
	if n == 0 {
		return ""
	}
	if n > titreFenetreMax {
		n = titreFenetreMax
	}
	buf := make([]uint16, n+1)
	copie, _, _ := procGetWindowTextW.Call(uintptr(h), uintptr(unsafe.Pointer(&buf[0])), uintptr(len(buf)))
	return strings.TrimSpace(windows.UTF16ToString(buf[:copie]))
}

func nomProcessus(pid uint32) string {
	h, err := windows.OpenProcess(windows.PROCESS_QUERY_LIMITED_INFORMATION, false, pid)
	if err != nil {
		return ""
	}
	defer windows.CloseHandle(h)
	buf := make([]uint16, windows.MAX_PATH)
	taille := uint32(len(buf))
	if windows.QueryFullProcessImageName(h, 0, &buf[0], &taille) != nil {
		return ""
	}
	return filepath.Base(windows.UTF16ToString(buf[:taille]))
}

// ── machine, mémoire, processeur ─────────────────────────────────────────────

type etatAlimentation struct {
	ACLineStatus        byte
	BatteryFlag         byte
	BatteryLifePercent  byte
	SystemStatusFlag    byte
	BatteryLifeTime     uint32
	BatteryFullLifeTime uint32
}

func (sourceWindows) Machine() (Machine, error) {
	m := Machine{}
	m.Nom, _ = os.Hostname()
	v := windows.RtlGetVersion()
	nom := "Windows 10"
	if v.MajorVersion == 10 && v.BuildNumber >= 22000 {
		nom = "Windows 11"
	} else if v.MajorVersion != 10 {
		nom = fmt.Sprintf("Windows %d.%d", v.MajorVersion, v.MinorVersion)
	}
	m.Windows = fmt.Sprintf("%s (build %d)", nom, v.BuildNumber)
	if k, err := registry.OpenKey(registry.LOCAL_MACHINE, `SOFTWARE\Microsoft\Windows NT\CurrentVersion`, registry.QUERY_VALUE); err == nil {
		if dv, _, err := k.GetStringValue("DisplayVersion"); err == nil && dv != "" {
			m.Windows = fmt.Sprintf("%s %s (build %d)", nom, dv, v.BuildNumber)
		}
		k.Close()
	}
	allume := windows.DurationSinceBoot()
	m.AllumeSecondes = int64(allume / time.Second)
	m.AllumeDepuis = dureeLisible(allume)
	var a etatAlimentation
	if r, _, _ := procGetSystemPowerStatus.Call(uintptr(unsafe.Pointer(&a))); r != 0 {
		m.Batterie = batterie(a)
	}
	return m, nil
}

func batterie(a etatAlimentation) string {
	if a.BatteryFlag == 128 || a.BatteryFlag == 255 || a.BatteryLifePercent == 255 {
		return "" // pas de batterie (PC fixe) ou état inconnu
	}
	secteur := ""
	if a.ACLineStatus == 1 {
		secteur = " (sur secteur)"
	}
	return fmt.Sprintf("%d %%%s", a.BatteryLifePercent, secteur)
}

type etatMemoire struct {
	Length               uint32
	MemoryLoad           uint32
	TotalPhys            uint64
	AvailPhys            uint64
	TotalPageFile        uint64
	AvailPageFile        uint64
	TotalVirtual         uint64
	AvailVirtual         uint64
	AvailExtendedVirtual uint64
}

func (sourceWindows) Memoire() (Memoire, error) {
	var e etatMemoire
	e.Length = uint32(unsafe.Sizeof(e))
	if r, _, err := procGlobalMemoryStatusEx.Call(uintptr(unsafe.Pointer(&e))); r == 0 {
		return Memoire{}, fmt.Errorf("mémoire : %w", err)
	}
	return Memoire{TotaleOctets: e.TotalPhys, LibreOctets: e.AvailPhys}, nil
}

func (sourceWindows) TempsSysteme() (uint64, uint64, error) {
	var inactif, noyau, utilisateur windows.Filetime
	r, _, err := procGetSystemTimes.Call(uintptr(unsafe.Pointer(&inactif)),
		uintptr(unsafe.Pointer(&noyau)), uintptr(unsafe.Pointer(&utilisateur)))
	if r == 0 {
		return 0, 0, fmt.Errorf("temps processeur : %w", err)
	}
	return filetime(inactif), filetime(noyau) + filetime(utilisateur), nil
}

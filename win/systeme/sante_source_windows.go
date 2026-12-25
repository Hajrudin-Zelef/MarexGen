//go:build windows

package systeme

// Lot 16A : source « Mon PC » Windows. Scripts PowerShell fixes
// (sante_scripts.go), winget en lecture seule, powercfg pour la
// capacité d'origine de la batterie. Aucun appel ne demande de
// droits d'administrateur ; l'usure disque refusée est notée, pas
// contournée.

import (
	"context"
	"encoding/json"
	"errors"
	"io/fs"
	"os"
	"os/exec"
	"syscall"
	"unsafe"

	"golang.org/x/sys/windows"
)

var (
	shell32                          = windows.NewLazySystemDLL("shell32.dll")
	procSHQueryUserNotificationState = shell32.NewProc("SHQueryUserNotificationState")
)

// preparerCommandeSante : pas de fenêtre de console (CREATE_NO_WINDOW,
// comme le pont) et priorité basse (BELOW_NORMAL_PRIORITY_CLASS) : le
// relevé ne doit jamais gêner l'utilisateur.
func preparerCommandeSante(cmd *exec.Cmd) {
	const createNoWindow = 0x08000000
	const belowNormalPriorityClass = 0x00004000
	cmd.SysProcAttr = &syscall.SysProcAttr{
		HideWindow:    true,
		CreationFlags: createNoWindow | belowNormalPriorityClass,
	}
}

// estLienOuJonction : lien symbolique ou jonction (point de
// réanalyse) — le parcours de place ne les suit jamais.
func estLienOuJonction(d fs.DirEntry) bool {
	if d.Type()&fs.ModeSymlink != 0 {
		return true
	}
	info, err := d.Info()
	if err != nil {
		return false
	}
	if attrs, ok := info.Sys().(*syscall.Win32FileAttributeData); ok {
		const fileAttributeReparsePoint = 0x400
		return attrs.FileAttributes&fileAttributeReparsePoint != 0
	}
	return false
}

func (sourceWindows) MajWindows(ctx context.Context) ([]byte, error) {
	return executerPowerShell(ctx, scriptMajWindows)
}

func (sourceWindows) Securite(ctx context.Context) ([]byte, error) {
	return executerPowerShell(ctx, scriptSecurite)
}

func (sourceWindows) DisquesPhysiques(ctx context.Context) ([]byte, error) {
	return executerPowerShell(ctx, scriptDisques)
}

func (sourceWindows) Plantages(ctx context.Context) ([]byte, error) {
	return executerPowerShell(ctx, scriptPlantages)
}

// ApplisWinget : « winget upgrade --disable-interactivity », jamais
// --accept-source-agreements. winget absent = ErrWingetAbsent (dit à
// l'écran). Si winget répond un tableau ou une demande d'accord avec
// un code d'erreur, la sortie est quand même rendue à l'analyse.
func (sourceWindows) ApplisWinget(ctx context.Context) ([]byte, error) {
	if _, err := exec.LookPath("winget.exe"); err != nil {
		if _, err2 := exec.LookPath("winget"); err2 != nil {
			return nil, ErrWingetAbsent
		}
	}
	brut, err := executerFixe(ctx, "winget.exe", argumentsWinget...)
	if err != nil && len(brut) > 0 && ctx.Err() == nil {
		// winget rend souvent un code non nul avec une sortie
		// lisible (demande d'accord, « aucune mise à niveau »…) :
		// l'analyseur décide, et une sortie non comprise devient
		// une section non lue, jamais un faux vert.
		return brut, nil
	}
	return brut, err
}

// Batterie : capacité actuelle par PowerShell ; capacité d'origine
// par powercfg /batteryreport /xml dans un fichier temporaire à
// nous, lu puis effacé. powercfg en échec = origine inconnue (0),
// pas une erreur de section. À confirmer sur Windows.
func (sourceWindows) Batterie(ctx context.Context) ([]byte, error) {
	brut, err := executerPowerShell(ctx, scriptBatterie)
	if err != nil {
		return nil, err
	}
	var sortie batterieSortie
	if err := json.Unmarshal(brut, &sortie); err != nil {
		return nil, errors.New("réponse batterie illisible")
	}
	if !sortie.Presente {
		return brut, nil
	}
	if origine, actuelle, err := capacitesPowercfgWindows(ctx); err == nil {
		sortie.CapaciteOrigine = origine
		if sortie.CapaciteActuelle <= 0 {
			sortie.CapaciteActuelle = actuelle
		}
	}
	return json.Marshal(sortie)
}

func capacitesPowercfgWindows(ctx context.Context) (origine, actuelle int, err error) {
	fichier, err := os.CreateTemp("", "marexgen-batterie-*.xml")
	if err != nil {
		return 0, 0, err
	}
	chemin := fichier.Name()
	fichier.Close()
	defer os.Remove(chemin) // fichier temporaire à nous, effacé après lecture
	// Le seul argument variable est notre propre fichier temporaire.
	if _, err := executerFixe(ctx, "powercfg.exe",
		"/batteryreport", "/xml", "/output", chemin); err != nil {
		return 0, 0, err
	}
	brut, err := os.ReadFile(chemin)
	if err != nil {
		return 0, 0, err
	}
	return capacitesPowercfg(brut)
}

// PleinEcran : SHQueryUserNotificationState. QUNS_BUSY (2),
// QUNS_RUNNING_D3D_FULL_SCREEN (3) et QUNS_PRESENTATION_MODE (4) =
// ne pas déranger : le relevé automatique est reporté. (Aucune
// détection plein écran n'existait dans l'app avant ce lot.)
func (sourceWindows) PleinEcran() (bool, error) {
	var etat uint32
	r, _, err := procSHQueryUserNotificationState.Call(uintptr(unsafe.Pointer(&etat)))
	if r != 0 { // S_OK = 0
		return false, err
	}
	return etat == 2 || etat == 3 || etat == 4, nil
}

// BatterieCharge : charge et secteur (GetSystemPowerStatus, déjà
// utilisé pour la machine). lisible=false si pas de batterie.
func (sourceWindows) BatterieCharge() (int, bool, bool) {
	var a etatAlimentation
	if r, _, _ := procGetSystemPowerStatus.Call(uintptr(unsafe.Pointer(&a))); r == 0 {
		return 0, false, false
	}
	if a.BatteryFlag == 128 || a.BatteryFlag == 255 || a.BatteryLifePercent == 255 {
		return 0, false, false
	}
	return int(a.BatteryLifePercent), a.ACLineStatus == 1, true
}

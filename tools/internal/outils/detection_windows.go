//go:build windows

package outils

import (
	"os"
	"path/filepath"
	"strings"
	"syscall"
	"unsafe"
)

func estWindows() bool { return true }

// DetecteurSysteme (Windows) : registre des programmes installés,
// Program Files, %LOCALAPPDATA%\Programs, puis PATH. Lecture seulement :
// aucun réglage de sécurité, de pare-feu, d'antivirus ou de PATH n'est touché.
// Registre lu par syscall (advapi32) : pas de dépendance nouvelle.
type DetecteurSysteme struct{}

func (DetecteurSysteme) Chercher(o Outil) (string, bool) {
	if chemin := o.CheminNormal(); chemin != "" && programmeValide(chemin, o.Programme) {
		return chemin, true
	}
	if chemin, ok := chercherRegistre(o); ok {
		return chemin, true
	}
	bases := []string{
		`C:\Outils`, // copie rangée là par la personne
		os.Getenv("ProgramFiles"),
		os.Getenv("ProgramFiles(x86)"),
	}
	if local := os.Getenv("LOCALAPPDATA"); local != "" {
		bases = append(bases, filepath.Join(local, "Programs", "Outils"), filepath.Join(local, "Programs"), local)
	}
	if chemin, ok := chercherDansDossiers(o, bases); ok {
		return chemin, true
	}
	return chercherDansPath(o)
}

// --- registre Windows, lecture seule, via advapi32 ---

const (
	hkeyLocalMachine = 0x80000002
	hkeyCurrentUser  = 0x80000001
	keyRead          = 0x20019
	keyWow64_64      = 0x0100
	keyWow64_32      = 0x0200
	regSz            = 1
	regExpandSz      = 2
	cleDesinstalles  = `SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall`
)

var (
	advapi32          = syscall.NewLazyDLL("advapi32.dll")
	procRegOpenKeyEx  = advapi32.NewProc("RegOpenKeyExW")
	procRegEnumKeyEx  = advapi32.NewProc("RegEnumKeyExW")
	procRegQueryValue = advapi32.NewProc("RegQueryValueExW")
	procRegCloseKey   = advapi32.NewProc("RegCloseKey")
)

func ouvrirCle(racine uintptr, nom string, acces uint32) (uintptr, bool) {
	nomW, err := syscall.UTF16PtrFromString(nom)
	if err != nil {
		return 0, false
	}
	var cle uintptr
	ret, _, _ := procRegOpenKeyEx.Call(racine, uintptr(unsafe.Pointer(nomW)),
		0, uintptr(acces), uintptr(unsafe.Pointer(&cle)))
	return cle, ret == 0
}

func fermerCle(cle uintptr) { procRegCloseKey.Call(cle) }

// lireValeurTexte lit une valeur REG_SZ / REG_EXPAND_SZ d'une clé ouverte.
func lireValeurTexte(cle uintptr, nom string) string {
	nomW, err := syscall.UTF16PtrFromString(nom)
	if err != nil {
		return ""
	}
	var typeValeur uint32
	var taille uint32
	ret, _, _ := procRegQueryValue.Call(cle, uintptr(unsafe.Pointer(nomW)), 0,
		uintptr(unsafe.Pointer(&typeValeur)), 0, uintptr(unsafe.Pointer(&taille)))
	if ret != 0 || taille == 0 || (typeValeur != regSz && typeValeur != regExpandSz) {
		return ""
	}
	tampon := make([]uint16, taille/2+1)
	ret, _, _ = procRegQueryValue.Call(cle, uintptr(unsafe.Pointer(nomW)), 0,
		uintptr(unsafe.Pointer(&typeValeur)),
		uintptr(unsafe.Pointer(&tampon[0])), uintptr(unsafe.Pointer(&taille)))
	if ret != 0 {
		return ""
	}
	return os.ExpandEnv(syscall.UTF16ToString(tampon))
}

// chercherRegistre parcourt les clés « programmes installés » (machine et
// utilisateur, 64 et 32 bits) à la recherche du nom de l'outil, puis
// vérifie le programme dans le dossier d'installation annoncé.
func chercherRegistre(o Outil) (string, bool) {
	for _, racine := range []uintptr{hkeyLocalMachine, hkeyCurrentUser} {
		for _, acces := range []uint32{keyRead | keyWow64_64, keyRead | keyWow64_32} {
			cle, ok := ouvrirCle(racine, cleDesinstalles, acces)
			if !ok {
				continue
			}
			for i := uint32(0); ; i++ {
				nom := make([]uint16, 256)
				taille := uint32(len(nom))
				ret, _, _ := procRegEnumKeyEx.Call(cle, uintptr(i),
					uintptr(unsafe.Pointer(&nom[0])), uintptr(unsafe.Pointer(&taille)),
					0, 0, 0, 0)
				if ret != 0 {
					break
				}
				sous, ok := ouvrirCle(cle, syscall.UTF16ToString(nom), keyRead)
				if !ok {
					continue
				}
				affichage := lireValeurTexte(sous, "DisplayName")
				emplacement := strings.Trim(lireValeurTexte(sous, "InstallLocation"), `" `)
				fermerCle(sous)
				if affichage == "" || emplacement == "" {
					continue
				}
				if !strings.Contains(strings.ToLower(affichage), strings.ToLower(o.Nom)) {
					continue
				}
				if chemin, ok := chercherProgramme(emplacement, o.Programme); ok {
					fermerCle(cle)
					return chemin, true
				}
			}
			fermerCle(cle)
		}
	}
	return "", false
}

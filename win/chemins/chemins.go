// Package chemins résout les deux bases du mode portable :
//   - dossier-exe : le dossier contenant le binaire (lecture seule, bundle) ;
//   - dossier-data : %APPDATA%/MarexGen (écriture), sauf fallback dev quand un
//     coffre.enc ou un dossier data/ existe à côté de l'exe.
package chemins

import (
	"os"
	"path/filepath"
)

// DossierExe : dossier contenant le binaire courant.
func DossierExe() string {
	exe, err := os.Executable()
	if err != nil {
		return "."
	}
	return filepath.Dir(exe)
}

// ChoisirDossierData : base d'écriture. Priorité au dossier dev (coffre.enc ou
// data/ à côté de l'exe — usage actuel), sinon AppData/MarexGen.
func ChoisirDossierData(dossierExe, appData string) string {
	if _, err := os.Stat(filepath.Join(dossierExe, "coffre.enc")); err == nil {
		return dossierExe
	}
	if st, err := os.Stat(filepath.Join(dossierExe, "data")); err == nil && st.IsDir() {
		return dossierExe
	}
	return filepath.Join(appData, "MarexGen")
}

// EstBundle : vrai quand src/bridge.py est à côté de l'exe (dossier portable).
// Sinon (wails dev, go run, exe seul) : historiques verbatim, le dev ne bouge pas.
func EstBundle(dossierExe string) bool {
	st, err := os.Stat(filepath.Join(dossierExe, "src", "bridge.py"))
	return err == nil && !st.IsDir()
}

// DossierData : ChoisirDossierData avec les vrais dossiers système (crée
// AppData/MarexGen si c'est lui le choisi).
func DossierData() (string, error) {
	app, err := os.UserConfigDir()
	if err != nil {
		return "", err
	}
	choisi := ChoisirDossierData(DossierExe(), app)
	if err := os.MkdirAll(choisi, 0o755); err != nil {
		return "", err
	}
	return choisi, nil
}

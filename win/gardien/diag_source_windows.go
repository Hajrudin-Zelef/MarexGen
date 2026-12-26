//go:build windows

package gardien

// Lot 16E, partie A : lecteur réel Windows des diagnostics.
// Scripts PowerShell fixes (diag_scripts.go), lecture seule, lancés
// par le chemin complet de PowerShell dans le dossier système rendu
// par Windows, jamais par le PATH. -NoProfile -NonInteractive,
// fenêtre cachée, priorité basse, un seul script à la fois, délai
// maximal par domaine, sortie bornée. Aucune valeur extérieure
// n'est collée dans un script, rien ne demande de droits
// d'administrateur.
//
// win/systeme a son propre exécuteur privé (executerPowerShell) :
// le Gardien a le sien, même forme, sans toucher à systeme.

import (
	"bytes"
	"context"
	"fmt"
	"log"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"syscall"
	"time"
)

// fileLecturesDiag : un seul script de diagnostic à la fois.
var fileLecturesDiag sync.Mutex

const (
	sortieMaxDiag = 4 << 20 // 4 Mio : très au-dessus des sorties réelles
	erreurMaxDiag = 64 << 10
)

// delaiLectureDiag : délai maximal par domaine. Le Wi-Fi mesure la
// box et internet, et c'est quand le réseau est en panne que chaque
// essai va au bout de son attente ; la liste des pilotes est lente ; les
// plantages lisent six journaux : tous bornés.
func delaiLectureDiag(domaine string) time.Duration {
	switch domaine {
	case DomaineMaj:
		return 20 * time.Second
	case DomaineWifi, DomainePilote, DomainePlantage:
		return 75 * time.Second
	default:
		return 45 * time.Second
	}
}

type lecteurWindowsDiag struct{}

// NouveauLecteur : lecteur réel des diagnostics. Sous Windows, les
// scripts fixes de lecture ; hors Windows, chaque lecture rend une
// erreur « pas pu vérifier » (diag_source_autres.go).
func NouveauLecteur() Lecteur {
	return lecteurWindowsDiag{}
}

func (lecteurWindowsDiag) Lire(domaine string) (SortieDomaine, error) {
	script := scriptDuDomaine(domaine)
	if script == "" {
		return SortieDomaine{}, fmt.Errorf("pas pu vérifier : domaine inconnu")
	}
	// La file d'abord, le délai ensuite : attendre son tour ne doit pas
	// user le temps de lecture.
	fileLecturesDiag.Lock()
	defer fileLecturesDiag.Unlock()
	ctx, annuler := context.WithTimeout(context.Background(), delaiLectureDiag(domaine))
	defer annuler()
	sortie, err := executerLectureDiag(ctx, script)
	if err != nil {
		return SortieDomaine{}, err
	}
	resultat := SortieDomaine{Principal: string(sortie)}
	if domaine == DomainePlantage {
		resultat.Minidumps = lireInfosMinidumps()
	}
	return resultat, nil
}

type tamponBorneDiag struct {
	buf bytes.Buffer
	max int
}

func (t *tamponBorneDiag) Write(p []byte) (int, error) {
	if reste := t.max - t.buf.Len(); reste > 0 {
		if len(p) > reste {
			t.buf.Write(p[:reste])
		} else {
			t.buf.Write(p)
		}
	}
	return len(p), nil // toujours tout accepter : le processus ne bloque pas
}

// executerLectureDiag : lance un script fixe de lecture et rend sa
// sortie bornée. Le message d'erreur est en français et sans chemin ;
// le détail technique va au journal local seulement.
func executerLectureDiag(ctx context.Context, script string) ([]byte, error) {
	chemin, err := cheminPowerShell()
	if err != nil {
		return nil, err
	}
	cmd := exec.CommandContext(ctx, chemin,
		"-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
		"-Command", script)
	cmd.WaitDelay = 5 * time.Second
	const createNoWindow = 0x08000000
	const belowNormalPriorityClass = 0x00004000
	cmd.SysProcAttr = &syscall.SysProcAttr{
		HideWindow:    true,
		CreationFlags: createNoWindow | belowNormalPriorityClass,
	}
	sortie := &tamponBorneDiag{max: sortieMaxDiag}
	erreurs := &tamponBorneDiag{max: erreurMaxDiag}
	cmd.Stdout = sortie
	cmd.Stderr = erreurs
	if err := cmd.Run(); err != nil {
		if ctx.Err() != nil {
			return nil, fmt.Errorf("pas pu vérifier : délai dépassé")
		}
		detail := strings.TrimSpace(erreurs.buf.String())
		if len(detail) > 500 {
			detail = detail[:500]
		}
		log.Printf("gardien : lecture PowerShell : %v : %s", err, detail)
		return nil, fmt.Errorf("pas pu vérifier : la lecture Windows a échoué")
	}
	return sortie.buf.Bytes(), nil
}

// lireInfosMinidumps : compte les fichiers de plantage et lit
// l'en-tête borné du plus récent, si Windows laisse lire le dossier.
// Aucun nom de fichier ni chemin ne sort d'ici. Dossier illisible =
// fichiers protégés par Windows, dit simplement par l'analyse.
func lireInfosMinidumps() *InfosMinidumps {
	infos := &InfosMinidumps{}
	racine := os.Getenv("SystemRoot")
	if racine == "" {
		racine = `C:\Windows`
	}
	dossier := filepath.Join(racine, "Minidump")
	entrees, err := os.ReadDir(dossier)
	if os.IsNotExist(err) {
		infos.Lisible = true // pas de dossier : aucun fichier de plantage
		return infos
	}
	if err != nil {
		return infos // Lisible faux : protégé par Windows
	}
	infos.Lisible = true
	var plusRecent os.DirEntry
	var datePlusRecent time.Time
	for i, entree := range entrees {
		if i >= 1000 {
			break
		}
		if entree.IsDir() || !strings.EqualFold(filepath.Ext(entree.Name()), ".dmp") {
			continue
		}
		info, err := entree.Info()
		if err != nil {
			continue
		}
		infos.Nombre++
		if info.ModTime().After(datePlusRecent) {
			datePlusRecent = info.ModTime()
			plusRecent = entree
		}
	}
	if plusRecent == nil {
		return infos
	}
	infos.PlusRecent = datePlusRecent
	fichier, err := os.Open(filepath.Join(dossier, plusRecent.Name()))
	if err != nil {
		return infos
	}
	defer fichier.Close()
	info, err := fichier.Stat()
	if err != nil {
		return infos
	}
	entete, err := LireEnteteMinidump(fichier, info.Size())
	if err == nil {
		infos.EnteteLue = true
		infos.CodeEcranBleu = entete.Code
		infos.Parametres = entete.Parametres
	}
	return infos
}

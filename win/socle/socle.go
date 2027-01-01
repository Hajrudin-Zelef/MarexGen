// Package socle porte les règles communes de la partie Windows (lot 19-45) :
// une panne reste où elle est, un fichier n'est jamais écrit à moitié, et ce
// qui casse ou traîne laisse une trace. Voir Docs publics/ARCHITECTURE.md.
package socle

import (
	"io"
	"log"
	"os"
	"path/filepath"
	"runtime/debug"
	"sync"
	"time"
)

// ── pannes ──────────────────────────────────────────────────────────────────

// Rattraper, en defer au début d'une goroutine : sans lui, une seule panique
// ferme toute l'app. À poser en premier : les autres defer ont alors déjà
// rendu leurs verrous et leurs canaux.
func Rattraper(tache string) {
	if r := recover(); r != nil {
		log.Printf("panne rattrapée (%s) : %v\n%s", tache, r, debug.Stack())
	}
}

// Proteger exécute f ; une panique y reste. Pour le corps d'une boucle : le
// tour est perdu, pas la boucle.
func Proteger(tache string, f func()) {
	defer Rattraper(tache)
	f()
}

// ── journal ─────────────────────────────────────────────────────────────────

const tailleJournalMax = 1 << 20

// OuvrirJournal envoie les messages de l'app dans marexgen.log : sans console,
// ils se perdaient. Un seul ancien fichier est gardé. Une panique que rien ne
// rattrape y laisse aussi sa trace, écrite par Go juste avant l'arrêt.
func OuvrirJournal(dossier string) (io.Closer, error) {
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		return nil, err
	}
	chemin := filepath.Join(dossier, "marexgen.log")
	if st, err := os.Stat(chemin); err == nil && st.Size() > tailleJournalMax {
		_ = os.Remove(chemin + ".1")
		_ = os.Rename(chemin, chemin+".1")
	}
	f, err := os.OpenFile(chemin, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o600)
	if err != nil {
		return nil, err
	}
	// Le fichier d'abord : sous Windows sans console, stderr refuse l'écriture.
	log.SetOutput(io.MultiWriter(f, os.Stderr))
	_ = debug.SetCrashOutput(f, debug.CrashOptions{})
	return fermerJournal{f}, nil
}

type fermerJournal struct{ f *os.File }

func (j fermerJournal) Close() error {
	log.SetOutput(os.Stderr)
	_ = debug.SetCrashOutput(nil, debug.CrashOptions{})
	return j.f.Close()
}

// Chrono note une action qui dépasse le seuil : defer socle.Chrono(nom, s)().
// Le nom seulement, jamais ce que la personne a écrit ou ouvert.
func Chrono(nom string, seuil time.Duration) func() {
	debut := time.Now()
	return func() {
		if d := time.Since(debut); d >= seuil {
			Lenteur(nom, d)
		}
	}
}

var (
	lenteurMu sync.Mutex
	lenteurVu = map[string]time.Time{}
)

// Lenteur : une ligne par minute et par nom au plus, le journal reste lisible.
func Lenteur(nom string, duree time.Duration) {
	lenteurMu.Lock()
	defer lenteurMu.Unlock()
	if time.Since(lenteurVu[nom]) < time.Minute {
		return
	}
	if len(lenteurVu) > 200 {
		clear(lenteurVu)
	}
	lenteurVu[nom] = time.Now()
	log.Printf("lent : %s, %.1f s", nom, duree.Seconds())
}

// ── écriture ────────────────────────────────────────────────────────────────

const (
	essaisRenommage = 5
	pauseRenommage  = 100 * time.Millisecond
)

// EcrireAtomique : l'ancien fichier ou le nouveau, jamais un mélange, même si
// le courant saute. Temporaire unique du même dossier, vidé sur le disque,
// puis renommé ; Windows refuse le renommage tant qu'un lecteur ou l'antivirus
// tient le fichier, d'où quelques essais.
func EcrireAtomique(chemin string, contenu []byte, droits os.FileMode) (err error) {
	dossier := filepath.Dir(chemin)
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		return err
	}
	tmp, err := os.CreateTemp(dossier, ".marexgen-*.tmp")
	if err != nil {
		return err
	}
	defer func() {
		if err != nil {
			_ = os.Remove(tmp.Name())
		}
	}()
	if _, err = tmp.Write(contenu); err == nil {
		err = tmp.Sync()
	}
	if errDroits := tmp.Chmod(droits); err == nil {
		err = errDroits
	}
	if errFin := tmp.Close(); err == nil {
		err = errFin
	}
	if err != nil {
		return err
	}
	for essai := 1; ; essai++ {
		if err = os.Rename(tmp.Name(), chemin); err == nil || essai == essaisRenommage {
			return err
		}
		time.Sleep(pauseRenommage)
	}
}

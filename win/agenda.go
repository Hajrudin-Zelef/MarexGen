package main

// Lot 18-4 A : bindings Agenda / Notes / Alertes.
// - AgendaOutil / NotesOutil : relais allowlisté vers src/agenda.py et
//   src/notes.py (moteur unique), clé de l'appli passée comme pour les
//   documents — SAM ne peut pas écrire par ce chemin.
// - AgendaProposition / AgendaPropositionAction : la carte de SAM ne
//   contient qu'un numéro court ; l'écran lit le contenu dans l'appli,
//   le clic écrit la preuve d'accord, puis agenda.py applique.
// - AlertesReglages / AlertesDefinirReglages / AlertesTester : Réglages
//   > Alertes (ntfy, rappels par défaut, échéances automatiques). Le
//   jeton n'est jamais rendu à l'écran.

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"time"
)

var commandesAgenda = map[string]bool{
	"lister": true, "ecrire": true, "supprimer": true, "restaurer": true,
	"pas-besoin": true, "rythme-refuser": true,
}

var commandesNotes = map[string]bool{
	"lister": true, "lire": true, "ecrire": true, "supprimer": true,
}

func (a *App) executerAgendaNotes(script string, stdin []byte,
	args ...string) (map[string]any, error) {
	defer chronoScript(script, args)()
	if rep, fait, err := a.repondreVite(script, stdin, args); fait {
		return rep, err
	}
	python := a.pythonMedia
	if python == "" {
		python = "python"
	}
	chemin := filepath.Join("src", script)
	if a.scriptMedia != "" {
		chemin = filepath.Join(filepath.Dir(a.scriptMedia), script)
	}
	ctx, annuler := context.WithTimeout(context.Background(), 20*time.Second)
	defer annuler()
	cmd := exec.CommandContext(ctx, python, append([]string{chemin}, args...)...)
	env := append(os.Environ(), "PYTHONIOENCODING=utf-8")
	if a.dossierApp != "" {
		env = append(env, "MAREXGEN_APP="+a.dossierApp)
	} else {
		env = append(env, a.envMedia...)
	}
	if cle := a.clePourDocuments(); cle != "" {
		env = append(env, "MAREXGEN_CLE_APPLI="+cle)
	}
	cmd.Env = env
	cmd.Dir = a.dirMedia
	if stdin != nil {
		cmd.Stdin = bytes.NewReader(stdin)
	}
	sansConsole(cmd)
	var sortie bytes.Buffer
	cmd.Stdout = &sortie
	err := cmd.Run()
	var rep map[string]any
	ligne := strings.TrimSpace(sortie.String())
	if i := strings.LastIndexByte(ligne, '\n'); i >= 0 {
		ligne = ligne[i+1:]
	}
	if ligne != "" {
		_ = json.Unmarshal([]byte(ligne), &rep)
	}
	if rep == nil {
		if err != nil {
			return map[string]any{"erreur": script + " indisponible"}, err
		}
		return map[string]any{"erreur": "réponse illisible de " + script},
			errors.New("réponse illisible")
	}
	return rep, nil
}

func (a *App) outilAgendaNotes(script, commande string,
	donnees map[string]any, permises map[string]bool) map[string]any {
	if !permises[commande] {
		return map[string]any{"erreur": "commande inconnue"}
	}
	// Lot 19-3 : lire l'agenda permis licence finie, écrire refusé.
	categorie := "travail"
	if commande == "lister" || commande == "lire" {
		categorie = "lecture"
	}
	if refus := a.refusLicence(categorie); refus != "" {
		return map[string]any{"erreur": refus}
	}
	brut, err := json.Marshal(donnees)
	if err != nil {
		return map[string]any{"erreur": "données illisibles"}
	}
	rep, _ := a.executerAgendaNotes(script, brut, commande)
	return rep
}

// AgendaOutil : lister / ecrire / supprimer (écran seulement).
func (a *App) AgendaOutil(commande string,
	donnees map[string]any) map[string]any {
	return a.outilAgendaNotes("agenda.py", commande, donnees, commandesAgenda)
}

// NotesOutil : lister / lire / ecrire / supprimer (écran seulement).
func (a *App) NotesOutil(commande string,
	donnees map[string]any) map[string]any {
	return a.outilAgendaNotes("notes.py", commande, donnees, commandesNotes)
}

var rePropositionAgenda = regexp.MustCompile(`^[A-Z0-9]{6}$`)

// AgendaProposition rend la carte gardée par agenda.py : l'écran montre
// la date complète calculée par le code, jamais un texte recopié par SAM.
func (a *App) AgendaProposition(numero string) map[string]any {
	absente := map[string]any{"erreur": "Proposition trop ancienne : redemande à SAM."}
	if a.dossierApp == "" || !rePropositionAgenda.MatchString(numero) {
		return absente
	}
	brut, err := os.ReadFile(filepath.Join(a.dossierApp, "agenda",
		"propositions", numero+".json"))
	if err != nil {
		return absente
	}
	var carte map[string]any
	if json.Unmarshal(brut, &carte) != nil {
		return absente
	}
	return carte
}

// AgendaPropositionAction : clic Ajouter / Corriger / Annuler sur la
// carte. La preuve d'accord est écrite ici (agenda/accords-agenda/), puis
// agenda.py applique ; sans ce clic, rien n'est écrit.
func (a *App) AgendaPropositionAction(numero, action string,
	corrections map[string]any) map[string]any {
	if refus := a.refusLicence("travail"); refus != "" {
		return map[string]any{"erreur": refus}
	}
	if !rePropositionAgenda.MatchString(numero) {
		return map[string]any{"erreur": "proposition illisible"}
	}
	if action != "ajouter" && action != "annuler" {
		return map[string]any{"erreur": "action inconnue"}
	}
	if a.dossierApp == "" {
		return map[string]any{"erreur": "dossier de données inconnu"}
	}
	dossier := filepath.Join(a.dossierApp, "agenda", "accords-agenda")
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		return map[string]any{"erreur": "accord impossible à noter"}
	}
	brut, _ := json.Marshal(map[string]any{
		"action": action, "corrections": corrections})
	if err := os.WriteFile(filepath.Join(dossier, numero+".json"),
		brut, 0o600); err != nil {
		return map[string]any{"erreur": "accord impossible à noter"}
	}
	donnees, _ := json.Marshal(map[string]any{"numero": numero})
	rep, _ := a.executerAgendaNotes("agenda.py", donnees,
		"appliquer-proposition")
	return rep
}

// AgendaAlerteAction : Ouvrir / Fait / Reporter depuis la bannière
// d'alerte dans l'appli (même moteur que les bulles Windows).
func (a *App) AgendaAlerteAction(id, action string) {
	if a.rappels != nil {
		a.rappels.actionAlerte(id, action)
	}
	if action == "ouvrir" && a.emetteur != nil {
		if estAlerteLiens(id) {
			a.emetteur.Emit("actualites:liens", id)
		} else {
			a.emetteur.Emit("agenda:ouvrir", id)
		}
	}
}

// ── Réglages > Alertes ──────────────────────────────────────────────────────

func (a *App) reglagesAlertesEcran() ReglagesAlertes {
	reglages := lireReglagesAlertes(a.dossierApp)
	reglages.JetonPresent = lireJetonNtfy(a.dossierApp) != ""
	reglages.Avertissement = avertissementCanal(reglages,
		reglages.JetonPresent)
	return reglages
}

// AlertesReglages : réglages en vigueur (jamais le jeton).
func (a *App) AlertesReglages() ReglagesAlertes {
	return a.reglagesAlertesEcran()
}

// AlertesDefinirReglages : persiste les réglages ; le jeton saisi est
// chiffré DPAPI à part, « __effacer__ » le retire, vide = inchangé.
func (a *App) AlertesDefinirReglages(
	reglages ReglagesAlertes) map[string]any {
	if a.dossierApp == "" {
		return map[string]any{"erreur": "dossier de données inconnu"}
	}
	if reglages.NtfyActif {
		serveur, err := validerServeurNtfy(reglages.NtfyServeur,
			reglages.NtfyCanal)
		if err != nil {
			return map[string]any{"erreur": err.Error()}
		}
		reglages.NtfyServeur = serveur
	}
	avant := lireReglagesAlertes(a.dossierApp)
	jetonAvant := lireJetonNtfy(a.dossierApp)
	// Changer de serveur/canal invalide la programmation vérifiée.
	if reglages.NtfyServeur != avant.NtfyServeur ||
		reglages.NtfyCanal != avant.NtfyCanal {
		reglages.ProgrammationOK = false
		reglages.ProgrammationVerifiee = false
	} else {
		reglages.ProgrammationOK = avant.ProgrammationOK
		reglages.ProgrammationVerifiee = avant.ProgrammationVerifiee
	}
	if reglages.Jeton == "__effacer__" {
		if err := ecrireJetonNtfy(a.dossierApp, ""); err != nil {
			return map[string]any{"erreur": "jeton impossible à retirer"}
		}
	} else if strings.TrimSpace(reglages.Jeton) != "" {
		if err := ecrireJetonNtfy(a.dossierApp,
			strings.TrimSpace(reglages.Jeton)); err != nil {
			return map[string]any{"erreur": "jeton impossible à chiffrer"}
		}
	}
	if err := ecrireReglagesAlertes(a.dossierApp, reglages); err != nil {
		return map[string]any{"erreur": "réglages impossibles à enregistrer"}
	}
	if a.rappels != nil {
		if avant.NtfyActif && (!reglages.NtfyActif ||
			reglages.NtfyServeur != avant.NtfyServeur ||
			reglages.NtfyCanal != avant.NtfyCanal) {
			a.rappels.annulerProgrammees(avant, jetonAvant)
		}
		a.rappels.reprogrammerTelephone()
	}
	return map[string]any{"reglages": a.reglagesAlertesEcran()}
}

// AlertesTester : envoie un test et vérifie programmation + annulation.
// S'il ne sait pas annuler : rien ne sera programmé d'avance, et les
// réglages le disent.
func (a *App) AlertesTester() map[string]any {
	reglages := lireReglagesAlertes(a.dossierApp)
	ctx, annuler := context.WithTimeout(context.Background(), 30*time.Second)
	defer annuler()
	programmation, err := testerNtfy(ctx, reglages,
		lireJetonNtfy(a.dossierApp), nil)
	if err != nil {
		return map[string]any{"erreur": "Test impossible : " + err.Error()}
	}
	reglages.ProgrammationOK = programmation
	reglages.ProgrammationVerifiee = true
	_ = ecrireReglagesAlertes(a.dossierApp, reglages)
	if a.rappels != nil {
		a.rappels.reprogrammerTelephone()
	}
	message := "Test envoyé. La programmation est vérifiée : les alertes " +
		"des 3 prochains jours partiront même PC éteint."
	if !programmation {
		message = "Test envoyé, mais ce serveur ne sait pas annuler une " +
			"alerte programmée : rien ne sera programmé d'avance, les " +
			"alertes partiront seulement quand le PC est allumé."
	}
	return map[string]any{"ok": true, "programmation": programmation,
		"message": message, "reglages": a.reglagesAlertesEcran()}
}

// alerteTelephone : travail de SAM terminé / SAM attend un accord.
// Court, sans détail, jamais bloquant (3 essais en arrière-plan).
func (a *App) alerteTelephone(typeAlerte string) {
	if a.rappels == nil || a.dossierApp == "" {
		return
	}
	a.rappels.envoyerTelephoneSimple(typeAlerte)
}

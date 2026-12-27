package main

// Lot 18-4 A : alertes sur le téléphone avec ntfy (facultatif, coupé par
// défaut). Une simple requête HTTP faite par Go, aucune dépendance.
// Documentation : https://docs.ntfy.sh/publish/ (en-tête At pour
// programmer, X-Sequence-ID pour republier/annuler, DELETE
// /<canal>/<identifiant> pour annuler une alerte programmée).
//
// Le jeton est chiffré avec chiffrerDPAPI dans agenda/ntfy-jeton.bin :
// jamais dans parametres.json, un journal, un export ou un message à
// l'IA, et l'alerte part même coffre verrouillé. Messages courts écrits
// par le code : SAM ne peut pas envoyer un texte libre par ce canal.
// Aucun accord depuis le téléphone ; rien de ce que renvoie le serveur
// n'est exécuté.

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"

	"marexgen/win/systeme"
)

// Types d'alertes téléphone (une case par type dans Réglages > Alertes).
const (
	ntfyRendezVous     = "rendez_vous"
	ntfyEcheances      = "echeances"
	ntfyTravailTermine = "travail_termine"
	ntfyAccord         = "accord"
)

// ReglagesAlertes : agenda/alertes.json (sans le jeton). Lu par Go
// (surveillance) et par agenda.py (rappels par défaut, échéances auto).
type ReglagesAlertes struct {
	NtfyActif         bool            `json:"ntfy_actif"`
	NtfyServeur       string          `json:"ntfy_serveur"`
	NtfyCanal         string          `json:"ntfy_canal"`
	NtfyAvecTitre     bool            `json:"ntfy_avec_titre"`
	Types             map[string]bool `json:"types"`
	RappelsDefaut     []RappelSpec    `json:"rappels_defaut"`
	AutoDevis         *bool           `json:"auto_devis,omitempty"`
	AutoTravail       *bool           `json:"auto_travail,omitempty"`
	AutoCertification *bool           `json:"auto_certification,omitempty"`
	AutoRapport       *bool           `json:"auto_rapport,omitempty"`
	// Lot 18-5 B : contrats (allumé au départ) et jours d'alerte.
	AutoContrats          *bool `json:"auto_contrats,omitempty"`
	ContratsVisiteJours   *int  `json:"contrats_visite_jours,omitempty"`
	ContratsPreavisJours  *int  `json:"contrats_preavis_jours,omitempty"`
	ContratsEcheanceJours *int  `json:"contrats_echeance_jours,omitempty"`
	ContratsReleveJours   *int  `json:"contrats_releve_jours,omitempty"`
	// Programmation vérifiée par Tester (le serveur sait annuler).
	ProgrammationOK       bool `json:"programmation_ok"`
	ProgrammationVerifiee bool `json:"programmation_verifiee"`
	// Rendus à l'écran seulement, jamais persistés tels quels.
	JetonPresent  bool   `json:"jeton_present,omitempty"`
	Avertissement string `json:"avertissement,omitempty"`
	Jeton         string `json:"jeton,omitempty"` // saisie, écriture seule
}

type RappelSpec struct {
	Genre   string `json:"genre,omitempty"`
	Heure   string `json:"heure,omitempty"`
	Minutes *int   `json:"minutes,omitempty"`
	// Lot 18-5 B : alerte N jours avant, à 9 h (genre "jours").
	Jours *int `json:"jours,omitempty"`
}

func reglagesAlertesDefaut() ReglagesAlertes {
	soixante := 60
	vrai := true
	return ReglagesAlertes{
		Types: map[string]bool{
			ntfyRendezVous: true, ntfyEcheances: true,
			ntfyTravailTermine: true, ntfyAccord: true,
		},
		RappelsDefaut: []RappelSpec{
			{Genre: "veille", Heure: "18:00"}, {Minutes: &soixante},
		},
		AutoDevis: &vrai, AutoTravail: &vrai, AutoCertification: &vrai,
		AutoRapport: &vrai, AutoContrats: &vrai,
	}
}

func (r ReglagesAlertes) autoActive(cle string) bool {
	var v *bool
	switch cle {
	case "devis":
		v = r.AutoDevis
	case "travail":
		v = r.AutoTravail
	case "certification":
		v = r.AutoCertification
	case "rapport":
		v = r.AutoRapport
	case "contrats":
		v = r.AutoContrats
	}
	return v == nil || *v
}

func (r ReglagesAlertes) typeActif(typeAlerte string) bool {
	if r.Types == nil {
		return true
	}
	actif, ok := r.Types[typeAlerte]
	return !ok || actif
}

func cheminAlertes(dossier string) string {
	return filepath.Join(dossier, "agenda", "alertes.json")
}

func cheminJetonNtfy(dossier string) string {
	return filepath.Join(dossier, "agenda", "ntfy-jeton.bin")
}

func lireReglagesAlertes(dossier string) ReglagesAlertes {
	reglages := reglagesAlertesDefaut()
	brut, err := os.ReadFile(cheminAlertes(dossier))
	if err != nil {
		return reglages
	}
	var lu ReglagesAlertes
	if json.Unmarshal(brut, &lu) != nil {
		return reglages
	}
	// Les cases absentes valent « activées », jamais coupées en silence.
	for cle, defaut := range reglages.Types {
		if _, ok := lu.Types[cle]; !ok {
			if lu.Types == nil {
				lu.Types = map[string]bool{}
			}
			lu.Types[cle] = defaut
		}
	}
	if lu.RappelsDefaut == nil { // liste vide : choix « aucun rappel »
		lu.RappelsDefaut = reglages.RappelsDefaut
	}
	lu.Jeton = ""
	return lu
}

func ecrireReglagesAlertes(dossier string, reglages ReglagesAlertes) error {
	reglages.Jeton = ""
	reglages.JetonPresent = false
	reglages.Avertissement = ""
	brut, err := json.MarshalIndent(reglages, "", " ")
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Join(dossier, "agenda"), 0o755); err != nil {
		return err
	}
	return systeme.EcrireAtomique(cheminAlertes(dossier), append(brut, '\n'))
}

func lireJetonNtfy(dossier string) string {
	brut, err := os.ReadFile(cheminJetonNtfy(dossier))
	if err != nil || len(brut) == 0 {
		return ""
	}
	clair, err := dechiffrerDPAPI(brut)
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(clair))
}

func ecrireJetonNtfy(dossier, jeton string) error {
	chemin := cheminJetonNtfy(dossier)
	if jeton == "" {
		err := os.Remove(chemin)
		if errors.Is(err, os.ErrNotExist) {
			return nil
		}
		return err
	}
	chiffre, err := chiffrerDPAPI([]byte(jeton))
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		return err
	}
	if err := systeme.EcrireAtomique(chemin, chiffre); err != nil {
		return err
	}
	return os.Chmod(chemin, 0o600)
}

var reCanalNtfy = regexp.MustCompile(`^[A-Za-z0-9_-]{1,64}$`)

// adresseLocale : réseau local (HTTPS non exigé) — localhost, IP privée,
// nom .local ou nom sans point.
func adresseLocale(hote string) bool {
	hote = strings.ToLower(strings.Trim(hote, "[]"))
	if hote == "localhost" || strings.HasSuffix(hote, ".local") {
		return true
	}
	if ip := net.ParseIP(hote); ip != nil {
		return ip.IsLoopback() || ip.IsPrivate() || ip.IsLinkLocalUnicast()
	}
	return !strings.Contains(hote, ".")
}

// validerServeurNtfy : HTTPS obligatoire sauf réseau local, pas
// d'identifiants dans l'adresse, canal simple.
func validerServeurNtfy(serveur, canal string) (string, error) {
	serveur = strings.TrimSpace(strings.TrimSuffix(serveur, "/"))
	if serveur == "" {
		return "", errors.New("adresse du serveur ntfy manquante")
	}
	u, err := url.Parse(serveur)
	if err != nil || u.Host == "" || (u.Scheme != "https" && u.Scheme != "http") {
		return "", errors.New("adresse du serveur ntfy illisible (ex. https://ntfy.exemple.fr)")
	}
	if u.User != nil {
		return "", errors.New("mets le jeton dans le champ jeton, pas dans l'adresse")
	}
	if u.Scheme != "https" && !adresseLocale(u.Hostname()) {
		return "", errors.New("HTTPS obligatoire, sauf pour une adresse du réseau local")
	}
	if !reCanalNtfy.MatchString(canal) {
		return "", errors.New("canal : lettres, chiffres, tirets et soulignés seulement")
	}
	return serveur, nil
}

func avertissementCanal(reglages ReglagesAlertes, jetonPresent bool) string {
	if reglages.NtfyActif && len(reglages.NtfyCanal) < 12 && !jetonPresent {
		return "Canal facile à deviner et sans jeton : n'importe qui peut lire tes alertes. " +
			"Choisis un canal long et imprévisible, ou mets un jeton."
	}
	return ""
}

// clientNtfy : aucune redirection suivie, certificat toujours vérifié.
func clientNtfy() *http.Client {
	return &http.Client{
		Timeout: 10 * time.Second,
		CheckRedirect: func(req *http.Request, via []*http.Request) error {
			return http.ErrUseLastResponse
		},
	}
}

type envoiNtfy struct {
	Serveur string
	Canal   string
	Jeton   string
	Message string
	// At : programmation sur le serveur (zéro = tout de suite).
	At         time.Time
	SequenceID string
	Client     *http.Client // injectable (tests)
}

func (e envoiNtfy) publier(ctx context.Context) error {
	adresse := e.Serveur + "/" + url.PathEscape(e.Canal)
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, adresse,
		bytes.NewBufferString(e.Message))
	if err != nil {
		return err
	}
	req.Header.Set("Title", "MarexGen")
	req.Header.Set("Content-Type", "text/plain; charset=utf-8")
	if e.Jeton != "" {
		req.Header.Set("Authorization", "Bearer "+e.Jeton)
	}
	if !e.At.IsZero() {
		req.Header.Set("At", fmt.Sprintf("%d", e.At.Unix()))
	}
	if e.SequenceID != "" {
		req.Header.Set("X-Sequence-ID", e.SequenceID)
	}
	client := e.Client
	if client == nil {
		client = clientNtfy()
	}
	rep, err := client.Do(req)
	if err != nil {
		return err
	}
	defer rep.Body.Close()
	_, _ = io.Copy(io.Discard, io.LimitReader(rep.Body, 4096))
	if rep.StatusCode < 200 || rep.StatusCode >= 300 {
		return &erreurNtfy{code: rep.StatusCode}
	}
	return nil
}

// erreurNtfy : refus du serveur (code HTTP), à distinguer d'une panne.
type erreurNtfy struct{ code int }

func (e *erreurNtfy) Error() string {
	switch e.code {
	case http.StatusUnauthorized, http.StatusForbidden:
		return "jeton ou canal refusé par le serveur ntfy"
	case http.StatusTooManyRequests:
		return "trop de messages pour le serveur ntfy"
	}
	return fmt.Sprintf("serveur ntfy : réponse %d", e.code)
}

func annulerNtfy(ctx context.Context, serveur, canal, jeton, sequenceID string,
	client *http.Client) error {
	adresse := serveur + "/" + url.PathEscape(canal) + "/" +
		url.PathEscape(sequenceID)
	req, err := http.NewRequestWithContext(ctx, http.MethodDelete, adresse, nil)
	if err != nil {
		return err
	}
	if jeton != "" {
		req.Header.Set("Authorization", "Bearer "+jeton)
	}
	if client == nil {
		client = clientNtfy()
	}
	rep, err := client.Do(req)
	if err != nil {
		return err
	}
	defer rep.Body.Close()
	_, _ = io.Copy(io.Discard, io.LimitReader(rep.Body, 4096))
	if rep.StatusCode < 200 || rep.StatusCode >= 300 {
		return &erreurNtfy{code: rep.StatusCode}
	}
	return nil
}

// testerNtfy : message immédiat, puis programmation + annulation d'une
// alerte d'essai. Rend si le serveur sait programmer ET annuler ; sinon
// rien ne sera programmé d'avance (envoi seulement PC allumé).
func testerNtfy(ctx context.Context, reglages ReglagesAlertes, jeton string,
	client *http.Client) (programmation bool, err error) {
	serveur, err := validerServeurNtfy(reglages.NtfyServeur, reglages.NtfyCanal)
	if err != nil {
		return false, err
	}
	base := envoiNtfy{Serveur: serveur, Canal: reglages.NtfyCanal,
		Jeton: jeton, Client: client}
	essai := base
	essai.Message = "Test MarexGen : les alertes arrivent sur ton téléphone."
	if err := essai.publier(ctx); err != nil {
		return false, err
	}
	programme := base
	programme.Message = "Test MarexGen (programmation)"
	programme.At = time.Now().Add(3 * time.Minute)
	programme.SequenceID = "marexgen-test"
	if err := programme.publier(ctx); err != nil {
		return false, nil // envoi immédiat OK, programmation non
	}
	if err := annulerNtfy(ctx, serveur, reglages.NtfyCanal, jeton,
		"marexgen-test", client); err != nil {
		return false, nil
	}
	return true, nil
}

// momentFr : « à 14 h », « demain à 14 h », « le 5/01 à 14 h », vu du
// moment où l'alerte arrive.
func momentFr(alerte AlerteAgenda, vu time.Time) string {
	jour := func(t time.Time) time.Time {
		return time.Date(t.Year(), t.Month(), t.Day(), 0, 0, 0, 0, time.UTC)
	}
	debut := alerte.debut
	heure := fmt.Sprintf("à %d h", debut.Hour())
	if debut.Minute() != 0 {
		heure = fmt.Sprintf("à %d h %02d", debut.Hour(), debut.Minute())
	}
	var quel string
	switch jour(debut).Sub(jour(vu.In(debut.Location()))) {
	case 0:
		if alerte.journee {
			return "aujourd'hui"
		}
		return heure
	case 24 * time.Hour:
		quel = "demain"
	default:
		quel = fmt.Sprintf("le %d/%02d", debut.Day(), int(debut.Month()))
	}
	if alerte.journee {
		return quel
	}
	return quel + " " + heure
}

// messageAlerte : court, sans détail. Jamais de client, montant, mot de
// passe ni contenu de document ; le titre seulement si la case est
// cochée. Écrit par le code, jamais un texte libre de SAM.
func messageAlerte(alerte AlerteAgenda, vu time.Time, avecTitre bool) string {
	if alerte.Source == "liens" {
		// Comptes seulement, jamais un titre d'article sur le téléphone.
		return alerte.Titre
	}
	message := "Échéance à voir dans MarexGen"
	if alerte.Genre == "rendez-vous" {
		message = "Rendez-vous " + momentFr(alerte, vu)
	} else if alerte.typeNtfy == ntfyRendezVous {
		message = "Rappel à voir dans MarexGen"
	}
	if avecTitre && alerte.Titre != "" {
		message += " : " + alerte.Titre
	}
	return message
}

// messageTelephone : travail de SAM, jamais de détail.
func messageTelephone(typeAlerte string) string {
	switch typeAlerte {
	case ntfyTravailTermine:
		return "SAM a fini son travail"
	case ntfyAccord:
		return "SAM attend ton accord"
	}
	return "Alerte MarexGen"
}

// joursContrats : jours d'alerte des contrats, bornés comme agenda.py.
func (r ReglagesAlertes) joursContrats() (visite, preavis, echeance, releve int) {
	borner := func(v *int, defaut int) int {
		if v == nil {
			return defaut
		}
		return min(365, max(0, *v))
	}
	return borner(r.ContratsVisiteJours, 7),
		borner(r.ContratsPreavisJours, 30),
		borner(r.ContratsEcheanceJours, 30),
		borner(r.ContratsReleveJours, 0)
}

package main

// Lot 19-1 : fichier d'activation — préparer un autre PC et premier
// lancement simple (brief §5-6). Go ne fait que relayer vers le pont
// (chiffrement, dates et coffre côté Python) et, au premier lancement,
// ranger dans le stockage DPAPI existant les clés que le pont lui rend
// pour l'appli (freeai/freellmapi, recherche web).
//
// La clé préparée n'est jamais prise automatiquement dans le coffre ou les
// réglages de celui qui prépare : elle est collée à l'écran et ne transite
// que par le canal IPC. Elle n'apparaît ni dans les retours au front, ni
// dans les erreurs, ni dans les journaux. Même règle pour le code et pour
// les clés rendues par le pont au premier lancement (voir distribuer,
// app.go : cle_appli, cle_recherche et contenu ne sont jamais réémis).
//
// Limite à connaître (aussi écrite dans la page) : la personne qui reçoit
// une clé peut l'utiliser ; c'est la limite de dépense qui protège.

import (
	"encoding/base64"
	"io"
	"os"
	"path/filepath"
	"strings"
	"unicode"
)

// Taille maximale d'un fichier d'activation lu au premier lancement : le
// contenu réel fait quelques centaines d'octets, au-delà ce n'est pas une
// activation.
const tailleMaxActivation = 64 * 1024

// champsPontJamaisFront : champs des réponses du pont réservés à Go —
// jamais réémis au front par le relais direct (distribuer, app.go).
// cle_appli/cle_recherche : clés à ranger en DPAPI. contenu : fichier
// d'activation chiffré, écrit sur disque par Go seul. Le champ « code »
// n'y est pas : l'autorisation_demandee s'en sert, et le code
// d'activation est de toute façon affiché une fois à l'écran.
var champsPontJamaisFront = []string{"cle_appli", "cle_recherche", "contenu"}

// copiePourFront : la copie à émettre au front si le message porte un
// champ réservé ou un message citant une clé connue de Go, sinon le
// message tel quel (aucune copie dans le cas courant). Le message
// d'origine, lui, part intact au destinataire corrélé par id.
func (a *App) copiePourFront(ev map[string]any) map[string]any {
	a.mu.Lock()
	secrets := append([]string{}, a.secretsMasques...)
	a.mu.Unlock()
	message, _ := ev["message"].(string)
	masque := masquerSecrets(message, secrets...)
	reserve := masque != message
	for _, champ := range champsPontJamaisFront {
		if _, present := ev[champ]; present {
			reserve = true
			break
		}
	}
	if !reserve {
		return ev
	}
	copie := make(map[string]any, len(ev))
	for k, v := range ev {
		copie[k] = v
	}
	for _, champ := range champsPontJamaisFront {
		delete(copie, champ)
	}
	if masque != message {
		copie["message"] = masque
	}
	return copie
}

// retenirSecretMasque : une clé saisie pour une activation ne doit
// ressortir dans aucun message réémis au front, même répété par le pont
// dans une erreur. Gardée en RAM pour la session, comme le mot de passe
// validé ; jamais journalisée ni rendue.
func (a *App) retenirSecretMasque(secrets ...string) {
	a.mu.Lock()
	defer a.mu.Unlock()
	for _, secret := range secrets {
		if len(secret) < 4 {
			continue
		}
		connu := false
		for _, deja := range a.secretsMasques {
			if deja == secret {
				connu = true
				break
			}
		}
		if !connu {
			a.secretsMasques = append(a.secretsMasques, secret)
		}
	}
}

// masquerSecrets : défense en profondeur — un message d'erreur du pont ne
// doit jamais rapporter la clé ou le code saisis, même si le pont les
// répétait un jour par erreur.
func masquerSecrets(message string, secrets ...string) string {
	for _, secret := range secrets {
		if len(secret) >= 4 {
			message = strings.ReplaceAll(message, secret, "••••")
		}
	}
	return message
}

// nomActivationAssaini : le nom de la personne réduit à ce qu'un nom de
// fichier Windows accepte (lettres, chiffres, espaces, tirets) — jamais de
// séparateur de chemin ni de caractère interdit. Vide si rien ne reste.
func nomActivationAssaini(nom string) string {
	var b strings.Builder
	for _, r := range strings.TrimSpace(nom) {
		switch {
		case unicode.IsLetter(r) || unicode.IsDigit(r) || r == '-' || r == '_':
			b.WriteRune(r)
		case unicode.IsSpace(r):
			b.WriteRune(' ')
		default:
			b.WriteRune('-')
		}
	}
	// Espaces et tirets répétés réduits, bords nettoyés, longueur bornée.
	assaini := strings.Join(strings.Fields(b.String()), " ")
	for strings.Contains(assaini, "--") {
		assaini = strings.ReplaceAll(assaini, "--", "-")
	}
	assaini = strings.Trim(assaini, " -_")
	if runes := []rune(assaini); len(runes) > 60 {
		assaini = strings.Trim(string(runes[:60]), " -_")
	}
	return assaini
}

// ActivationPreparer (« Préparer un autre PC ») : dialogue « Enregistrer
// sous » d'abord (annulé : rien n'est demandé au pont), puis commande
// activation_creer au pont, puis écriture du fichier décodé (0600). Le
// retour ne porte que le code à transmettre autrement et le nom du
// fichier — jamais la clé, jamais le contenu.
func (a *App) ActivationPreparer(nom, fournisseur, cle, moteurRecherche, cleRecherche, numeroPC, typeLicence string) map[string]any {
	if a.dialogueEnregistrement == nil {
		return map[string]any{"erreur": "dialogue d'enregistrement indisponible"}
	}
	propose := "Activation.marexgen"
	if assaini := nomActivationAssaini(nom); assaini != "" {
		propose = "Activation-" + assaini + ".marexgen"
	}
	dest, err := a.dialogueEnregistrement(propose)
	if err != nil {
		return map[string]any{"erreur": "enregistrement impossible : " + err.Error()}
	}
	if strings.TrimSpace(dest) == "" {
		return map[string]any{"erreur": "enregistrement annulé"}
	}
	a.retenirSecretMasque(cle, cleRecherche)
	rep := a.reessayer(map[string]any{
		"name":             "activation_creer",
		"nom":              nom,
		"fournisseur":      fournisseur,
		"cle":              cle,
		"moteur_recherche": moteurRecherche,
		"cle_recherche":    cleRecherche,
		// Lot 19-3 : numéro du PC + type → licence dans le fichier.
		"numero_pc":    numeroPC,
		"type_licence": typeLicence,
	})
	if rep == nil {
		return map[string]any{"erreur": "le pont ne répond pas encore (démarrage en cours ?)"}
	}
	if nomRep, _ := rep["name"].(string); nomRep != "ok" {
		message, _ := rep["message"].(string)
		if message == "" {
			message = "activation impossible"
		}
		return map[string]any{"erreur": masquerSecrets(message, cle, cleRecherche)}
	}
	code, _ := rep["code"].(string)
	contenuB64, _ := rep["contenu"].(string)
	contenu, err := base64.StdEncoding.DecodeString(contenuB64)
	if code == "" || err != nil || len(contenu) == 0 {
		return map[string]any{"erreur": "activation illisible, rien n'a été enregistré"}
	}
	if err := ecrireActivation(dest, contenu); err != nil {
		return map[string]any{"erreur": "écriture du fichier d'activation impossible"}
	}
	return map[string]any{"code": code, "fichier": filepath.Base(dest)}
}

// ecrireActivation : écriture atomique 0600 (temporaire du même dossier
// puis renommage) — un arrêt en pleine écriture ne laisse jamais un
// fichier d'activation tronqué à la place choisie.
func ecrireActivation(dest string, contenu []byte) error {
	tmp, err := os.CreateTemp(filepath.Dir(dest), ".activation-*.tmp")
	if err != nil {
		return err
	}
	nomTmp := tmp.Name()
	defer os.Remove(nomTmp) // sans effet après renommage réussi
	if err := tmp.Chmod(0o600); err != nil {
		tmp.Close()
		return err
	}
	if _, err := tmp.Write(contenu); err != nil {
		tmp.Close()
		return err
	}
	if err := tmp.Close(); err != nil {
		return err
	}
	return os.Rename(nomTmp, dest)
}

// ActivationChoisir : sélecteur Windows du fichier d'activation. Le chemin
// reste côté Go (champ privé) ; le front ne reçoit que le nom du fichier.
// Annuler garde le choix précédent éventuel.
func (a *App) ActivationChoisir() map[string]any {
	if a.dialogueDocument == nil {
		return map[string]any{"erreur": "sélecteur de fichier indisponible"}
	}
	chemin, err := a.dialogueDocument("Fichier d'activation")
	if err != nil {
		return map[string]any{"erreur": "sélection impossible : " + err.Error()}
	}
	if strings.TrimSpace(chemin) == "" {
		return map[string]any{"annule": true}
	}
	a.mu.Lock()
	a.cheminActivation = chemin
	a.mu.Unlock()
	return map[string]any{"nom": filepath.Base(chemin)}
}

// PremierLancementActivation : mot de passe choisi + fichier gardé par
// ActivationChoisir + code reçu → commande premier_lancement (mode
// activation) au pont, qui crée le coffre. Le contenu part en base64 par
// le canal IPC ; l'appli ne l'envoie nulle part ailleurs.
func (a *App) PremierLancementActivation(motDePasse, code, licence string) map[string]any {
	a.mu.Lock()
	chemin := a.cheminActivation
	a.mu.Unlock()
	if chemin == "" {
		return map[string]any{"nom": "erreur",
			"message": "choisis d'abord le fichier d'activation"}
	}
	contenu, message := lireActivation(chemin)
	if message != "" {
		return map[string]any{"nom": "erreur", "message": message}
	}
	rep := a.premierLancement(map[string]any{
		"name":     "premier_lancement",
		"password": motDePasse,
		"mode":     "activation",
		"contenu":  base64.StdEncoding.EncodeToString(contenu),
		"code":     code,
		"licence":  licence,
	}, "", code)
	if rep["nom"] == "ok" {
		// Fichier consommé : un second premier lancement repart d'un choix.
		a.mu.Lock()
		a.cheminActivation = ""
		a.mu.Unlock()
	}
	return rep
}

// lireActivation : lecture bornée du fichier choisi (64 Ko au plus).
// Retourne le contenu, ou un message d'erreur en français simple.
func lireActivation(chemin string) ([]byte, string) {
	f, err := os.Open(chemin)
	if err != nil {
		return nil, "le fichier d'activation est introuvable, choisis-le à nouveau"
	}
	defer f.Close()
	contenu, err := io.ReadAll(io.LimitReader(f, tailleMaxActivation+1))
	if err != nil {
		return nil, "le fichier d'activation est illisible"
	}
	if len(contenu) > tailleMaxActivation {
		return nil, "ce fichier est trop gros pour être une activation"
	}
	if len(contenu) == 0 {
		return nil, "le fichier d'activation est vide"
	}
	return contenu, ""
}

// PremierLancementCle (« J'ai ma propre clé ») : mot de passe choisi +
// fournisseur + une seule clé → commande premier_lancement (mode cle).
func (a *App) PremierLancementCle(motDePasse, fournisseur, cle, licence string) map[string]any {
	return a.premierLancement(map[string]any{
		"name":        "premier_lancement",
		"password":    motDePasse,
		"mode":        "cle",
		"fournisseur": fournisseur,
		"cle":         cle,
		"licence":     licence,
	}, fournisseur, cle)
}

// premierLancement : envoi commun des deux modes, puis rangement DPAPI des
// clés rendues par le pont pour l'appli. Le retour ne porte aucune clé :
// {nom:"ok", fournisseur} ou {nom:"erreur", message}. Le mot de passe
// n'est pas retenu : l'écran enchaîne avec Authentifier, comme après
// CreerCoffre (les clés DPAPI partiront alors avant authenticate, app.go).
func (a *App) premierLancement(cmd map[string]any, fournisseurSaisi, secretSaisi string) map[string]any {
	if cmd["mode"] == "cle" {
		a.retenirSecretMasque(secretSaisi)
	}
	rep := a.reessayer(cmd)
	if rep == nil {
		return map[string]any{"nom": "erreur",
			"message": "le pont ne répond pas encore (démarrage en cours ?)"}
	}
	if nomRep, _ := rep["name"].(string); nomRep != "ok" {
		message, _ := rep["message"].(string)
		if message == "" {
			message = "activation impossible"
		}
		return map[string]any{"nom": "erreur",
			"message": masquerSecrets(message, secretSaisi)}
	}
	fournisseur, _ := rep["fournisseur"].(string)
	if fournisseur == "" {
		fournisseur = fournisseurSaisi
	}
	// Clé d'appli (freeai/freellmapi seulement) : DPAPI, jamais le front.
	// FournisseurCleEnregistrer la transmet aussi au pont (RAM).
	if cleAppli, _ := rep["cle_appli"].(string); strings.TrimSpace(cleAppli) != "" {
		a.retenirSecretMasque(cleAppli)
		hote, _ := rep["hote"].(string)
		if statut := a.FournisseurCleEnregistrer(fournisseur, cleAppli, hote); statut["erreur"] != nil {
			return map[string]any{"nom": "erreur",
				"message": "le coffre est créé, mais la clé n'a pas pu être enregistrée sur ce PC"}
		}
	}
	// Clé de recherche web en option : même rangement DPAPI existant.
	moteur, _ := rep["moteur_recherche"].(string)
	cleRecherche, _ := rep["cle_recherche"].(string)
	if moteur != "" && strings.TrimSpace(cleRecherche) != "" {
		a.retenirSecretMasque(cleRecherche)
		if statut := a.MoteurEnregistrer(moteur, cleRecherche); statut["erreur"] != nil {
			return map[string]any{"nom": "erreur",
				"message": "le coffre est créé, mais la clé de recherche n'a pas pu être enregistrée sur ce PC"}
		}
	}
	licencePresente, _ := rep["licence_presente"].(bool)
	return map[string]any{"nom": "ok", "fournisseur": fournisseur,
		"licence_presente": licencePresente}
}

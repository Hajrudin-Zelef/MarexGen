package main

// Lot 19-3 : licence obligatoire — un PC, deux applis, sans internet.
//
// Signature Ed25519 (crypto/ed25519), clé publique embarquée depuis
// cle_publique.txt (copies identiques win/, tools/, src/). Le texte
// MGX1-… contient version, identifiant, numéro du PC, type (annuelle
// 365 jours ou à vie), création, fin, signature ; pas de nom dedans.
// Rangé dans %LOCALAPPDATA%\MarexGen\licence.json (atomique, pas un
// secret), vérifié à chaque lecture. Le même calcul existe en Python
// (src/licence.py) et dans tools/, valeurs de référence communes.
//
// Refus côté Go (tableau section 6) : pas de licence = écran de
// licence seulement ; annuelle finie = ouvrir/lire/exporter/réglages
// oui, écrire à SAM, tâches planifiées, micro, actions, créer ou
// modifier non. Le pont Python refuse aussi, avant tout modèle.
// Aucune donnée n'est jamais effacée, chiffrée ou cachée à cause de
// la licence. Aucune variable d'environnement, option cachée ou date
// spéciale ne contourne : les tests injectent clé publique et numéro.

import (
	"crypto/ed25519"
	"crypto/sha256"
	_ "embed"
	"encoding/base64"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"math/big"
	"os"
	"path/filepath"
	"strings"
	"time"

	"marexgen/win/socle"
)

//go:embed cle_publique.txt
var clePubliqueLicenceBrute string

const clePubliqueARemplir = "A_REMPLACER_PAR_LA_CLE_PUBLIQUE"

const alphabetLicence = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

const (
	messageLicenceAutrePC     = "Cette licence est pour un autre PC. Vérifie le numéro."
	messageLicenceIncomplete  = "Il manque un morceau. Copie toute la licence, puis réessaie."
	messageLicenceInvalide    = "Cette licence n'est pas valable. Demande-en une autre."
	messageLicenceDate        = "La date de ce PC n'est pas bonne. Corrige-la, puis réessaie."
	messageNumeroIntrouvable  = "Je ne trouve pas le numéro de ce PC. Redémarre le PC, puis réessaie."
	messageClePubliqueAbsente = "Cette copie de MarexGen n'a pas encore sa clé de licence. " +
		"Demande une copie à jour à la personne qui te l'a donnée."
	messageLicencePlusCourte = "Cette licence finit avant celle déjà en place : je garde l'ancienne."
)

// VerdictLicence : état relu à chaque fois, pour l'écran.
type VerdictLicence struct {
	Etat           string `json:"etat"`
	Message        string `json:"message"`
	Type           string `json:"type"`
	Creation       string `json:"creation"`
	Fin            string `json:"fin"`
	Numero         string `json:"numero"`
	Identifiant    string `json:"identifiant"`
	NumeroPC       string `json:"numero_pc"`
	JoursRestants  int    `json:"jours_restants"`
	Avertissement  string `json:"avertissement"`
	Vendeur        bool   `json:"vendeur"`
	PeutTravailler bool   `json:"peut_travailler"`
}

// activerLicenceReelle : posé par main (production). Les tests
// injectent leurs chemins, leur clé publique et leur numéro de PC.
func (a *App) activerLicenceReelle() {
	a.licenceActive = true
	if a.licenceChemin == "" {
		a.licenceChemin = filepath.Join(dossierLicence(), "licence.json")
	}
	if a.licenceDateChemin == "" {
		a.licenceDateChemin = filepath.Join(dossierLicence(), "licence-date.bin")
	}
	if a.vendeurChemin == "" {
		a.vendeurChemin = filepath.Join(dossierVendeur(), "cle-licence.enc")
	}
}

func dossierLicence() string {
	if local := strings.TrimSpace(os.Getenv("LOCALAPPDATA")); local != "" {
		return filepath.Join(local, "MarexGen")
	}
	cache, err := os.UserCacheDir()
	if err != nil {
		return filepath.Join(".", "MarexGen")
	}
	return filepath.Join(cache, "MarexGen")
}

func dossierVendeur() string {
	if appdata := strings.TrimSpace(os.Getenv("APPDATA")); appdata != "" {
		return filepath.Join(appdata, "MarexGen-Licences")
	}
	config, err := os.UserConfigDir()
	if err != nil {
		return filepath.Join(".", "MarexGen-Licences")
	}
	return filepath.Join(config, "MarexGen-Licences")
}

func (a *App) licenceMaintenant() time.Time {
	if a.licenceMaintenantFn != nil {
		return a.licenceMaintenantFn()
	}
	return time.Now()
}

func (a *App) licencePublique() []byte {
	if a.licenceClePublique != nil {
		return a.licenceClePublique
	}
	texte := strings.TrimSpace(clePubliqueLicenceBrute)
	if texte == "" || texte == clePubliqueARemplir {
		return nil
	}
	brut, err := base64.StdEncoding.DecodeString(texte)
	if err != nil || len(brut) != ed25519.PublicKeySize {
		return nil
	}
	return brut
}

func (a *App) numeroPC() (string, error) {
	if a.licenceNumeroPC != "" {
		return a.licenceNumeroPC, nil
	}
	guid, err := machineGuid()
	if err != nil || strings.TrimSpace(guid) == "" {
		return "", fmt.Errorf("%s", messageNumeroIntrouvable)
	}
	return numeroPCDepuisGuid(guid), nil
}

// numeroPCDepuisGuid : MachineGuid haché avec un préfixe propre à
// MarexGen, format XXXX-XXXX-XXXX-XXXX, caractère de contrôle.
// Même calcul que src/licence.py et tools/.
func numeroPCDepuisGuid(guid string) string {
	normalise := strings.ToLower(strings.Trim(strings.TrimSpace(guid), "{}"))
	empreinte := sha256.Sum256(append([]byte("MarexGen-PC-v1\x00"),
		[]byte(normalise)...))
	indices := make([]int, 16)
	for i := 0; i < 15; i++ {
		indices[i] = int(empreinte[i]) % len(alphabetLicence)
	}
	indices[15] = caractereControleLicence(indices[:15])
	var b strings.Builder
	for i, indice := range indices {
		if i > 0 && i%4 == 0 {
			b.WriteByte('-')
		}
		b.WriteByte(alphabetLicence[indice])
	}
	return b.String()
}

func caractereControleLicence(indices []int) int {
	somme := 0
	for i, v := range indices {
		somme += (i + 1) * v
	}
	return somme % len(alphabetLicence)
}

func validerNumeroPC(texte string) (string, bool) {
	brut := strings.ToUpper(strings.ReplaceAll(
		strings.Join(strings.Fields(texte), ""), "-", ""))
	if len(brut) != 16 {
		return "", false
	}
	indices := make([]int, 16)
	for i := 0; i < 16; i++ {
		indice := strings.IndexByte(alphabetLicence, brut[i])
		if indice < 0 {
			return "", false
		}
		indices[i] = indice
	}
	if caractereControleLicence(indices[:15]) != indices[15] {
		return "", false
	}
	return brut[0:4] + "-" + brut[4:8] + "-" + brut[8:12] + "-" + brut[12:16], true
}

// analyserLicence : verdict sur un texte, sans rien écrire. Espaces,
// retours à la ligne et tirets perdus sont acceptés.
func analyserLicence(texte string, clePublique []byte, numeroAttendu string,
	maintenant time.Time, dateRecente time.Time) VerdictLicence {
	verdict := VerdictLicence{Etat: "invalide", Message: messageLicenceInvalide}
	brut := strings.ToUpper(strings.ReplaceAll(
		strings.Join(strings.Fields(texte), ""), "-", ""))
	const longueurCorps = 149 // 92 octets en base 31, longueur fixe
	if brut == "" {
		verdict.Etat, verdict.Message = "incomplete", messageLicenceIncomplete
		return verdict
	}
	if !strings.HasPrefix(brut, "MGX1") {
		if len(brut) < 4+longueurCorps {
			verdict.Etat, verdict.Message = "incomplete", messageLicenceIncomplete
		}
		return verdict
	}
	corps := brut[4:]
	if len(corps) < longueurCorps {
		verdict.Etat, verdict.Message = "incomplete", messageLicenceIncomplete
		return verdict
	}
	if len(corps) > longueurCorps {
		return verdict
	}
	valeur := big.NewInt(0)
	base := big.NewInt(int64(len(alphabetLicence)))
	for i := 0; i < len(corps); i++ {
		indice := strings.IndexByte(alphabetLicence, corps[i])
		if indice < 0 {
			return verdict
		}
		valeur.Mul(valeur, base)
		valeur.Add(valeur, big.NewInt(int64(indice)))
	}
	if valeur.BitLen() > 92*8 {
		return verdict
	}
	donnees := make([]byte, 92)
	valeur.FillBytes(donnees)
	if len(clePublique) != ed25519.PublicKeySize {
		verdict.Message = messageClePubliqueAbsente
		return verdict
	}
	charge, signature := donnees[:28], donnees[28:]
	if !ed25519.Verify(ed25519.PublicKey(clePublique), charge, signature) {
		return verdict
	}
	if charge[0] != 1 || (charge[19] != 1 && charge[19] != 2) {
		return verdict
	}
	creationJours := binary.BigEndian.Uint32(charge[20:24])
	finJours := binary.BigEndian.Uint32(charge[24:28])
	epoque := time.Date(1970, 1, 1, 0, 0, 0, 0, time.UTC)
	creation := epoque.AddDate(0, 0, int(creationJours))
	if creation.Year() < 2020 || creation.Year() > 2100 {
		return verdict
	}
	typeLicence := "annuelle"
	if charge[19] == 2 {
		typeLicence = "vie"
		if finJours != 0 {
			return verdict
		}
	} else if finJours <= creationJours {
		return verdict
	}
	numero, ok := numeroDepuisOctets(charge[9:19])
	if !ok {
		return verdict
	}
	var fin time.Time
	if finJours != 0 {
		fin = epoque.AddDate(0, 0, int(finJours))
	}
	verdict.Type = typeLicence
	verdict.Creation = creation.Format("2006-01-02")
	if finJours != 0 {
		verdict.Fin = fin.Format("2006-01-02")
	}
	verdict.Numero = numero
	verdict.Identifiant = fmt.Sprintf("%x", charge[1:9])
	if numeroAttendu != "" {
		attendu, ok := validerNumeroPC(numeroAttendu)
		if !ok || numero != attendu {
			verdict.Etat, verdict.Message = "autre_pc", messageLicenceAutrePC
			return verdict
		}
	}
	aujourdhui := time.Date(maintenant.Year(), maintenant.Month(),
		maintenant.Day(), 0, 0, 0, 0, time.UTC)
	if typeLicence == "annuelle" && !dateRecente.IsZero() &&
		dateRecente.Sub(maintenant) > 48*time.Hour {
		verdict.Etat, verdict.Message = "date_fausse", messageLicenceDate
		return verdict
	}
	if finJours != 0 {
		verdict.JoursRestants = int(fin.Sub(aujourdhui).Hours() / 24)
		if !aujourdhui.Before(fin) {
			verdict.Etat = "finie"
			verdict.Message = fmt.Sprintf(
				"Ta licence est finie depuis le %s. Tes documents sont toujours là.",
				fin.Format("02/01/2006"))
			return verdict
		}
	}
	verdict.Etat, verdict.Message = "valable", ""
	verdict.PeutTravailler = true
	return verdict
}

func numeroDepuisOctets(brut []byte) (string, bool) {
	valeur := new(big.Int).SetBytes(brut)
	indices := make([]int, 16)
	masque := big.NewInt(31)
	for i := 0; i < 16; i++ {
		decale := new(big.Int).Rsh(valeur, uint(5*(15-i)))
		indice := int(new(big.Int).And(decale, masque).Int64())
		if indice >= len(alphabetLicence) {
			return "", false
		}
		indices[i] = indice
	}
	var b strings.Builder
	for i, indice := range indices {
		if i > 0 && i%4 == 0 {
			b.WriteByte('-')
		}
		b.WriteByte(alphabetLicence[indice])
	}
	return b.String(), true
}

// ── fichier licence.json + date récente vue (DPAPI) ──────────────────────────

type fichierLicence struct {
	Version              int    `json:"version"`
	Licence              string `json:"licence"`
	AvertissementDernier string `json:"avertissement_dernier,omitempty"`
}

func (a *App) lireFichierLicence() (fichierLicence, bool, bool) {
	// (contenu, présent, lisible)
	brut, err := os.ReadFile(a.licenceChemin)
	if err != nil {
		return fichierLicence{}, false, false
	}
	var fichier fichierLicence
	if json.Unmarshal(brut, &fichier) != nil || fichier.Licence == "" {
		return fichierLicence{}, true, false
	}
	return fichier, true, true
}

func (a *App) ecrireFichierLicence(fichier fichierLicence) error {
	brut, err := json.Marshal(fichier)
	if err != nil {
		return err
	}
	return ecrireAtomiqueLicence(a.licenceChemin, brut)
}

func ecrireAtomiqueLicence(chemin string, contenu []byte) error {
	return socle.EcrireAtomique(chemin, contenu, 0o600)
}

// Un saut en avant de plus de sautSuspect n'est retenu que si l'horloge
// le confirme encore attenteSaut plus tard : une date fausse un soir,
// puis corrigée, ne bloque pas la licence.
const (
	sautSuspect = 7 * 24 * time.Hour
	attenteSaut = 3 * 24 * time.Hour
	oubliSaut   = 60 * 24 * time.Hour
)

// lireDatesVues : date retenue, puis saut en attente (2e ligne, facultative).
func (a *App) lireDatesVues() (recente, attente time.Time) {
	brut, err := os.ReadFile(a.licenceDateChemin)
	if err != nil || len(brut) == 0 {
		return
	}
	clair, err := dechiffrerDPAPI(brut)
	if err != nil {
		return
	}
	lignes := strings.Fields(string(clair))
	if len(lignes) > 0 {
		recente, _ = time.Parse(time.RFC3339, lignes[0])
	}
	if len(lignes) > 1 {
		attente, _ = time.Parse(time.RFC3339, lignes[1])
	}
	return
}

func (a *App) ecrireDatesVues(recente, attente time.Time) {
	texte := recente.Format(time.RFC3339)
	if !attente.IsZero() {
		texte += "\n" + attente.Format(time.RFC3339)
	}
	if chiffre, err := chiffrerDPAPI([]byte(texte)); err == nil {
		_ = ecrireAtomiqueLicence(a.licenceDateChemin, chiffre)
	}
}

// dateRecenteVue : date la plus récente déjà vue, protégée par DPAPI.
// Met à jour si l'horloge a avancé (au plus une écriture par heure).
// Zéro : rien de confirmé, donc rien à comparer.
func (a *App) dateRecenteVue(maintenant time.Time) time.Time {
	recente, attente := a.lireDatesVues()
	avance := maintenant.Sub(recente)
	if recente.IsZero() || avance > sautSuspect {
		depuis := maintenant.Sub(attente)
		switch {
		case attente.IsZero() || depuis < 0 || depuis > oubliSaut:
			a.ecrireDatesVues(recente, maintenant)
		case depuis >= attenteSaut:
			a.ecrireDatesVues(maintenant, time.Time{})
			return maintenant
		}
		return recente
	}
	if avance > time.Hour {
		a.ecrireDatesVues(maintenant, time.Time{})
	}
	return recente
}

// licenceProuveDate : une licence signée ces jours-ci, plus neuve que celle
// déjà rangée, prouve que l'horloge est bonne et que la date retenue est
// fausse. Recoller une ancienne licence ne prouve rien.
func (a *App) licenceProuveDate(nouveau VerdictLicence, numero string,
	maintenant time.Time) bool {
	creation, err := time.Parse("2006-01-02", nouveau.Creation)
	if err != nil {
		return false
	}
	if age := maintenant.Sub(creation); age < -24*time.Hour || age > 72*time.Hour {
		return false
	}
	fichier, present, lisible := a.lireFichierLicence()
	if !present || !lisible {
		return true
	}
	ancien := analyserLicence(fichier.Licence, a.licencePublique(), numero,
		maintenant, time.Time{})
	return nouveau.Creation > ancien.Creation
}

// verdictLicenceActuel : relu à chaque fois, jamais mis en cache —
// dès que la licence arrive d'un côté, l'autre appli la voit.
func (a *App) verdictLicenceActuel() VerdictLicence {
	if !a.licenceActive {
		return VerdictLicence{Etat: "valable", Type: "vie", PeutTravailler: true}
	}
	maintenant := a.licenceMaintenant()
	numero, err := a.numeroPC()
	verdict := VerdictLicence{NumeroPC: numero, Vendeur: a.vendeurVisible()}
	if err != nil {
		verdict.Etat, verdict.Message = "numero_introuvable", err.Error()
		return verdict
	}
	fichier, present, lisible := a.lireFichierLicence()
	if !present {
		verdict.Etat = "absente"
		verdict.Message = "Il te faut une licence pour utiliser MarexGen."
		return verdict
	}
	if !lisible {
		verdict.Etat, verdict.Message = "invalide", messageLicenceInvalide
		return verdict
	}
	recente := a.dateRecenteVue(maintenant)
	lu := analyserLicence(fichier.Licence, a.licencePublique(), numero,
		maintenant, recente)
	lu.NumeroPC, lu.Vendeur = numero, verdict.Vendeur
	return lu
}

func (a *App) vendeurVisible() bool {
	chemin := a.vendeurChemin
	if chemin == "" {
		chemin = filepath.Join(dossierVendeur(), "cle-licence.enc")
	}
	_, err := os.Stat(chemin)
	return err == nil
}

// LicenceEtat : état pour l'écran, avec l'avertissement discret de fin :
// une fois sous 30 jours, une fois sous 7, une fois le dernier jour — même
// si le PC était éteint le jour exact.
func (a *App) LicenceEtat() VerdictLicence {
	verdict := a.verdictLicenceActuel()
	if !a.licenceActive || verdict.Etat != "valable" ||
		verdict.Type != "annuelle" {
		return verdict
	}
	seuil := 0
	for _, s := range []int{30, 7, 1} {
		if verdict.JoursRestants <= s {
			seuil = s
		}
	}
	marque := fmt.Sprintf("%s/%d", verdict.Fin, seuil)
	fichier, present, lisible := a.lireFichierLicence()
	if seuil == 0 || !present || !lisible || fichier.AvertissementDernier == marque {
		return verdict
	}
	fichier.AvertissementDernier = marque
	_ = a.ecrireFichierLicence(fichier)
	if verdict.JoursRestants == 1 {
		verdict.Avertissement = "Ta licence se termine demain."
	} else {
		verdict.Avertissement = fmt.Sprintf(
			"Ta licence se termine dans %d jours.", verdict.JoursRestants)
	}
	return verdict
}

// LicenceActiver : colle une licence. Une nouvelle ne remplace
// l'ancienne que si elle est valable et finit plus tard.
func (a *App) LicenceActiver(texte string) VerdictLicence {
	if !a.licenceActive {
		return a.verdictLicenceActuel()
	}
	maintenant := a.licenceMaintenant()
	numero, err := a.numeroPC()
	if err != nil {
		return VerdictLicence{Etat: "numero_introuvable", Message: err.Error(),
			Vendeur: a.vendeurVisible()}
	}
	nouveau := analyserLicence(texte, a.licencePublique(), numero,
		maintenant, a.dateRecenteVue(maintenant))
	if nouveau.Etat == "date_fausse" && a.licenceProuveDate(nouveau, numero, maintenant) {
		a.ecrireDatesVues(maintenant, time.Time{})
		nouveau = analyserLicence(texte, a.licencePublique(), numero,
			maintenant, maintenant)
	}
	nouveau.NumeroPC, nouveau.Vendeur = numero, a.vendeurVisible()
	if nouveau.Etat != "valable" {
		return nouveau
	}
	ancien := a.verdictLicenceActuel()
	if ancien.Etat == "valable" || ancien.Etat == "finie" ||
		ancien.Etat == "date_fausse" {
		if !finLicence(nouveau).After(finLicence(ancien)) {
			ancien.Message = messageLicencePlusCourte
			return ancien
		}
	}
	if err := a.ecrireFichierLicence(fichierLicence{
		Version: 1, Licence: strings.TrimSpace(texte)}); err != nil {
		nouveau.Etat = "invalide"
		nouveau.Message = "La licence n'a pas pu être enregistrée sur ce PC. Réessaie."
		nouveau.PeutTravailler = false
		return nouveau
	}
	return a.LicenceEtat()
}

func finLicence(verdict VerdictLicence) time.Time {
	if verdict.Type == "vie" {
		return time.Date(9999, 12, 31, 0, 0, 0, 0, time.UTC)
	}
	fin, _ := time.Parse("2006-01-02", verdict.Fin)
	return fin
}

// ── refus par catégorie (tableau section 6) ──────────────────────────────────
// toujours : licence, connexion, premier lancement, vendeur.
// lecture/réglages : permis licence finie, refusés sans licence.
// travail : écrire à SAM, planifiées, micro, actions, créer/modifier.

func (a *App) refusLicence(categorie string) string {
	if categorie == "toujours" || !a.licenceActive {
		return ""
	}
	verdict := a.verdictLicenceActuel()
	if verdict.Etat == "valable" {
		return ""
	}
	if verdict.Etat == "finie" &&
		(categorie == "lecture" || categorie == "reglages") {
		return ""
	}
	if verdict.Message != "" {
		return verdict.Message
	}
	return messageLicenceInvalide
}

var commandesPontToujours = map[string]bool{
	"ping": true, "authenticate": true, "coffre_statut": true,
	"coffre_creer": true, "premier_lancement": true,
	"activation_creer": true, "licence_vendeur_etat": true,
	"licence_vendeur_deverrouiller": true, "licence_vendeur_creer": true,
	"licence_vendeur_registre": true, "licence_vendeur_renouveler": true,
	"fournisseurs_cles": true, "recherche_cles": true, "nws_cle": true,
	"stop": true, "autorisation_reponse": true, "continue": true,
	// Lot 19-51 : arrêter les agents est toujours permis ;
	// signaler fenêtre/discussion lue ne fait aucun travail.
	"agents_arreter": true, "agents_repondre_maintenant": true,
	"fenetre_etat": true, "discussion_lue": true,
}

var commandesPontLecture = map[string]bool{
	"list_sessions": true, "open_session": true, "memory_list": true,
	"memory_count": true, "skills_list": true, "depenses": true,
	"navigateurs": true, "browse_statut": true, "context_info": true,
	"list_models": true, "settings_get": true, "taches_lister": true,
	"corpus_statut": true, "corpus_chercher": true,
	"rappels_lister": true, "moteurs_statut": true,
	"fournisseurs_etat": true,
	"classeur_lister":   true, "classeur_lire": true, // lot 19-20
	"resume_lire": true, // lot 19-35 : page Résumés du matin, lecture seule
	"agents_etat": true, // lot 19-51 : blocs des agents, lecture seule
	"new_session": true, // page vide : rien n'est écrit avant un envoi
}

var commandesPontReglages = map[string]bool{
	"settings_set": true, "set_model": true, "cache_statut": true,
	"cache_vider": true, "moteur_tester": true,
	"fournisseur_tester": true, "godmode_definir": true,
	"godmode_deverrouiller": true, "godmode_verrouiller": true,
	"godmode_statut": true,
	// Lot 19-20 : corriger/effacer ses fiches reste permis licence finie.
	"classeur_corriger": true, "classeur_fait_supprimer": true,
	"classeur_renommer": true, "classeur_supprimer": true,
	"classeur_privee": true, "classeur_restaurer": true,
	"classeur_annuler_note": true,
}

func categorieCommandePont(nom string) string {
	switch {
	case commandesPontToujours[nom]:
		return "toujours"
	case commandesPontLecture[nom]:
		return "lecture"
	case commandesPontReglages[nom]:
		return "reglages"
	default:
		return "travail"
	}
}

// categorieSousCommande : lecture si la sous-commande est dans la
// liste de lecture, réglages si préfixe réglage, sinon travail.
func categorieSousCommande(commande string, lectures map[string]bool) string {
	if lectures[commande] {
		return "lecture"
	}
	return "travail"
}

// ── « Donner une licence » : relais vers le pont ─────────────────────────────
// La clé secrète et son mot de passe ne reviennent jamais ici : le
// pont répond licence créée et registre, rien d'autre.

func (a *App) LicenceVendeurEtat() map[string]any {
	visible := a.vendeurVisible()
	etat := map[string]any{"visible": visible, "deverrouille": false}
	if !visible {
		return etat
	}
	if rep := a.appeler(map[string]any{"name": "licence_vendeur_etat"}); rep != nil {
		if deverrouille, ok := rep["deverrouille"].(bool); ok {
			etat["deverrouille"] = deverrouille
		}
		if registre, ok := rep["registre"]; ok {
			etat["registre"] = registre
		}
	}
	return etat
}

func (a *App) relayerVendeur(cmd map[string]any) map[string]any {
	rep := a.reessayer(cmd)
	if rep == nil {
		return map[string]any{"erreur": "le pont ne répond pas encore (démarrage en cours ?)"}
	}
	if nom, _ := rep["name"].(string); nom != "ok" {
		message, _ := rep["message"].(string)
		if message == "" {
			message = "licence impossible"
		}
		return map[string]any{"erreur": message}
	}
	sortie := map[string]any{"visible": true, "deverrouille": true}
	for _, champ := range []string{"licence", "registre"} {
		if valeur, ok := rep[champ]; ok {
			sortie[champ] = valeur
		}
	}
	return sortie
}

func (a *App) LicenceVendeurDeverrouiller(motDePasse string) map[string]any {
	a.retenirSecretMasque(motDePasse)
	return a.relayerVendeur(map[string]any{
		"name": "licence_vendeur_deverrouiller", "password": motDePasse})
}

func (a *App) LicenceVendeurCreer(nom, numeroPC, typeLicence string) map[string]any {
	return a.relayerVendeur(map[string]any{
		"name": "licence_vendeur_creer", "nom": nom,
		"numero_pc": numeroPC, "type_licence": typeLicence})
}

func (a *App) LicenceVendeurRegistre() map[string]any {
	return a.relayerVendeur(map[string]any{"name": "licence_vendeur_registre"})
}

func (a *App) LicenceVendeurRenouveler(id string) map[string]any {
	return a.relayerVendeur(map[string]any{
		"name": "licence_vendeur_renouveler", "id": id})
}

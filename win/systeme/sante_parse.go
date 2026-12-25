package systeme

// Lot 16A : interprétation des sorties brutes (scripts fixes et
// winget) en sections « Mon PC ». Go commun, sans Windows : testé
// avec les sorties réelles du PC cible (winget en français avec
// accents et noms coupés, 18 pilotes, Defender actif + Kaspersky
// inactif, usure refusée, 6008/41 du même démarrage, 1001 d'une autre
// source). Jamais de cause inventée : constaté d'abord, causes
// possibles présentées comme telles.

import (
	"encoding/json"
	"encoding/xml"
	"fmt"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"
	"unicode"
)

// listeBrute : tableau JSON qui accepte aussi l'objet unique et null
// (ConvertTo-Json de PowerShell 5.1 déplie les tableaux d'un élément).
type listeBrute[T any] []T

func (l *listeBrute[T]) UnmarshalJSON(brut []byte) error {
	s := strings.TrimSpace(string(brut))
	if s == "null" || s == "" {
		*l = nil
		return nil
	}
	if strings.HasPrefix(s, "[") {
		var tableau []T
		if err := json.Unmarshal(brut, &tableau); err != nil {
			return err
		}
		*l = tableau
		return nil
	}
	var seul T
	if err := json.Unmarshal(brut, &seul); err != nil {
		return err
	}
	*l = []T{seul}
	return nil
}

func dateISO(s string) time.Time {
	s = strings.TrimSpace(s)
	if s == "" {
		return time.Time{}
	}
	for _, format := range []string{time.RFC3339Nano, "2006-01-02T15:04:05", "2006-01-02 15:04:05"} {
		if t, err := time.ParseInLocation(format, s, time.Local); err == nil {
			return t
		}
	}
	return time.Time{}
}

// propre : texte venu du système, nettoyé pour l'écran et sante.json
// (contrôles retirés, longueur bornée). Un chemin complet devient son
// nom de fichier seul : ni nom d'utilisateur ni chemin personnel ne
// doit finir dans l'état.
func propre(s string) string {
	s = strings.Map(func(r rune) rune {
		if unicode.IsControl(r) {
			return -1
		}
		return r
	}, s)
	s = strings.TrimSpace(s)
	if i := strings.LastIndexAny(s, `\/`); i >= 0 && strings.Contains(s, ":") {
		s = s[i+1:]
	}
	if r := []rune(s); len(r) > 200 {
		s = string(r[:200]) + "…"
	}
	return s
}

func joursDepuis(depuis, maintenant time.Time) int {
	if depuis.IsZero() || maintenant.Before(depuis) {
		return 0
	}
	return int(maintenant.Sub(depuis) / (24 * time.Hour))
}

// ── 1. Mises à jour Windows ──────────────────────────────────────────────────

type majBrute struct {
	Titre      string             `json:"titre"`
	Type       int                `json:"type"`
	Categories listeBrute[string] `json:"categories"`
	Severite   string             `json:"severite"`
	Date       string             `json:"date"`
	KB         listeBrute[string] `json:"kb"`
}

type majSortie struct {
	MisesAJour           listeBrute[majBrute] `json:"misesAJour"`
	RedemarrageRequis    bool                 `json:"redemarrageRequis"`
	RedemarrageEnAttente bool                 `json:"redemarrageEnAttente"`
}

// estPilote : type COM 2 = pilote ; repli sur la catégorie (nommée en
// anglais par Windows Update, quelle que soit la langue du PC).
func (m majBrute) estPilote() bool {
	if m.Type == 2 {
		return true
	}
	for _, c := range m.Categories {
		if strings.EqualFold(strings.TrimSpace(c), "Drivers") {
			return true
		}
	}
	return false
}

// estSecurite : sévérité MSRC présente, ou catégorie Security Updates.
func (m majBrute) estSecurite() bool {
	if strings.TrimSpace(m.Severite) != "" {
		return true
	}
	for _, c := range m.Categories {
		if strings.EqualFold(strings.TrimSpace(c), "Security Updates") {
			return true
		}
	}
	return false
}

// analyserMaj : classe les mises à jour. premiereVue (titre → date)
// sert à dater une mise à jour de sécurité sans date lisible ;
// redemarrageDepuis est géré par l'appelant (mémoire entre relevés).
func analyserMaj(brut []byte, maintenant time.Time, premiereVue map[string]time.Time) (SectionMaj, bool, error) {
	var sortie majSortie
	if err := json.Unmarshal(brut, &sortie); err != nil {
		return SectionMaj{}, false, fmt.Errorf("réponse Windows Update illisible")
	}
	sec := SectionMaj{Securite: []MajItem{}, Autres: []MajItem{}, Pilotes: []MajItem{}}
	for _, m := range sortie.MisesAJour {
		item := MajItem{Titre: propre(m.Titre), Date: dateISO(m.Date),
			Severite: propre(m.Severite)}
		for _, kb := range m.KB {
			if kb = propre(kb); kb != "" {
				item.KB = append(item.KB, kb)
			}
		}
		depuis := item.Date
		if depuis.IsZero() {
			depuis = premiereVue[item.Titre]
		}
		item.DepuisJours = joursDepuis(depuis, maintenant)
		switch {
		case m.estPilote():
			sec.Pilotes = append(sec.Pilotes, item)
		case m.estSecurite():
			sec.Securite = append(sec.Securite, item)
		default:
			sec.Autres = append(sec.Autres, item)
		}
	}
	// Plus anciennes d'abord (celles qui attendent depuis longtemps).
	tri := func(items []MajItem) {
		sort.SliceStable(items, func(i, j int) bool {
			return items[i].DepuisJours > items[j].DepuisJours
		})
	}
	tri(sec.Securite)
	tri(sec.Autres)
	sort.SliceStable(sec.Pilotes, func(i, j int) bool { return sec.Pilotes[i].Titre < sec.Pilotes[j].Titre })
	sec.RedemarrageEnAttente = sortie.RedemarrageRequis || sortie.RedemarrageEnAttente
	return sec, sec.RedemarrageEnAttente, nil
}

// phraseMaj : niveau et phrase, redémarrage compris. Pilotes seuls =
// vert, jamais orange ni alerte.
func phraseMaj(sec *SectionMaj) {
	var morceaux []string
	niveau := "vert"
	if n := len(sec.Securite); n > 0 {
		niveau = "orange"
		morceaux = append(morceaux, pluriel(n, "mise à jour de sécurité en attente", "mises à jour de sécurité en attente"))
	}
	if n := len(sec.Autres); n > 0 {
		niveau = "orange"
		morceaux = append(morceaux, pluriel(n, "autre mise à jour en attente", "autres mises à jour en attente"))
	}
	if n := len(sec.Pilotes); n > 0 {
		morceaux = append(morceaux, pluriel(n, "pilote facultatif proposé", "pilotes facultatifs proposés"))
	}
	if sec.RedemarrageEnAttente {
		niveau = "orange"
		if sec.RedemarrageJours > 0 {
			morceaux = append(morceaux, fmt.Sprintf("redémarrage en attente depuis %s",
				pluriel(sec.RedemarrageJours, "jour", "jours")))
		} else {
			morceaux = append(morceaux, "redémarrage en attente")
		}
	}
	sec.Niveau = niveau
	if len(morceaux) == 0 {
		sec.Phrase = "Windows est à jour."
		return
	}
	sec.Phrase = majuscule(joindreFr(morceaux)) + "."
	if len(sec.Securite) == 0 && len(sec.Autres) == 0 && !sec.RedemarrageEnAttente {
		sec.Phrase += " Rien d'obligatoire."
	}
}

func pluriel(n int, singulier, pluriel string) string {
	if n == 1 {
		return "1 " + singulier
	}
	return fmt.Sprintf("%d %s", n, pluriel)
}

func majuscule(s string) string {
	r := []rune(s)
	if len(r) == 0 {
		return s
	}
	r[0] = unicode.ToUpper(r[0])
	return string(r)
}

// ── 2. Applications (winget) ─────────────────────────────────────────────────

var ansi = regexp.MustCompile("\x1b\\[[0-9;]*[A-Za-z]")

// analyserWinget : découpe la sortie de « winget upgrade » par la
// position des colonnes de l'en-tête, jamais par mots français (la
// sortie est dans la langue du PC, les noms sont parfois coupés avec
// « … »). Positions en runes, pas en octets : les accents comptent
// pour un caractère, comme dans le tableau de winget.
//
// État rendu : "ok", "accord-demande" (winget veut l'acceptation de
// ses conditions — on ne la donne jamais à la place de l'utilisateur,
// et on le dit à l'écran). winget absent est signalé par la source
// (ErrWingetAbsent), pas ici.
// messagesRienWinget : winget dit clairement qu'il n'y a rien à
// mettre à jour (français ou anglais). C'est la SEULE sortie sans
// tableau qui vaut vert, même avec un code de sortie non nul.
var messagesRienWinget = []string{
	"aucune mise à niveau disponible", "aucune mise a niveau disponible",
	"aucune version plus récente", "aucune version plus recente",
	"aucun package installé", "aucun package installe",
	"no available upgrade found", "no newer package versions are available",
	"no installed package found",
}

func wingetDitRien(texte string) bool {
	bas := strings.ToLower(texte)
	for _, m := range messagesRienWinget {
		if strings.Contains(bas, m) {
			return true
		}
	}
	return false
}

func analyserWinget(brut []byte) ([]AppliMaj, string, error) {
	texte := ansi.ReplaceAllString(string(brut), "")
	texte = strings.TrimPrefix(texte, "\ufeff")
	if strings.Contains(texte, "--accept-source-agreements") {
		return nil, "accord-demande", nil
	}
	// Roue de progression : winget réécrit la ligne avec des \r
	// (« \r   - \r   \\ \r        \rNom   ID ... »). Ne garder que
	// ce qui suit le dernier \r de chaque ligne, sinon les colonnes
	// sont décalées.
	lignesBrutes := strings.Split(strings.ReplaceAll(texte, "\r\n", "\n"), "\n")
	lignes := make([]string, len(lignesBrutes))
	for i, ligne := range lignesBrutes {
		if j := strings.LastIndex(ligne, "\r"); j >= 0 {
			ligne = ligne[j+1:]
		}
		lignes[i] = ligne
	}
	// En-tête : la ligne juste avant le trait de séparation.
	entete := -1
	separateur := false
	var colonnes []int
	for i := 0; i+1 < len(lignes); i++ {
		if !estSeparateur(lignes[i+1]) {
			continue
		}
		separateur = true
		colonnes = debutsDeColonnes(lignes[i])
		if len(colonnes) >= 4 {
			entete = i
			break
		}
	}
	if entete < 0 {
		if wingetDitRien(texte) {
			return []AppliMaj{}, "ok", nil
		}
		if separateur {
			return nil, "", fmt.Errorf("tableau winget non compris")
		}
		return nil, "", fmt.Errorf("sortie winget non comprise")
	}
	// 5 colonnes attendues (nom, id, version, disponible, source) ;
	// si l'en-tête en a plus (libellé en plusieurs mots), les 4
	// dernières sont id/version/disponible/source.
	if len(colonnes) > 5 {
		colonnes = append([]int{colonnes[0]}, colonnes[len(colonnes)-4:]...)
	}
	var applis []AppliMaj
	vues := map[string]bool{}
	for _, ligne := range lignes[entete+2:] {
		if strings.TrimSpace(ligne) == "" {
			if len(applis) > 0 {
				break // ligne vide puis pied de tableau (« 64 mises à niveau… »)
			}
			continue
		}
		champs := decouperColonnes(ligne, colonnes)
		for len(champs) < 5 {
			champs = append(champs, "")
		}
		nom, id, version, disponible, source := champs[0], champs[1], champs[2], champs[3], champs[4]
		if nom == "" || id == "" || version == "" || disponible == "" {
			continue // pied de tableau ou ligne de progression
		}
		if vues[strings.ToLower(id)] {
			continue
		}
		vues[strings.ToLower(id)] = true
		applis = append(applis, AppliMaj{
			Nom: propre(nom), ID: propre(id), Version: propre(version),
			Disponible: propre(disponible), Source: propre(source),
		})
	}
	if len(applis) == 0 {
		// Séparateur présent mais aucune ligne lue : jamais vert.
		if wingetDitRien(texte) {
			return []AppliMaj{}, "ok", nil
		}
		return nil, "", fmt.Errorf("tableau winget sans ligne lisible")
	}
	return applis, "ok", nil
}

func estSeparateur(ligne string) bool {
	ligne = strings.TrimSpace(ligne)
	if len([]rune(ligne)) < 10 {
		return false
	}
	for _, r := range ligne {
		if r != '-' && r != '─' && r != '=' {
			return false
		}
	}
	return true
}

// debutsDeColonnes : positions (en runes) des mots de l'en-tête.
// En-tête de exactement 5 mots (« Nom ID Version Disponible
// Source ») : chaque mot commence une colonne, quel que soit le
// nombre d'espaces — le cas courant est mixte, doubles espaces à un
// endroit et un seul ailleurs. Sinon : tableau large, colonnes
// séparées par plusieurs espaces ; tableau court, un seul espace.
// On décide d'après l'en-tête : s'il contient un double espace,
// seuls les écarts >= 2 séparent (un libellé peut contenir un
// espace simple) ; sinon chaque mot sépare.
func debutsDeColonnes(entete string) []int {
	runes := []rune(entete)
	var mots []int
	for i, r := range runes {
		if r != ' ' && r != '\t' && (i == 0 || runes[i-1] == ' ' || runes[i-1] == '\t') {
			mots = append(mots, i)
		}
	}
	if len(mots) == 5 {
		return mots
	}
	doubleEspace := strings.Contains(entete, "  ")
	var debuts []int
	espaces := 0
	for i, r := range runes {
		if r == ' ' || r == '\t' {
			espaces++
			continue
		}
		if i == 0 || espaces >= 2 || (!doubleEspace && espaces >= 1) {
			debuts = append(debuts, i)
		}
		espaces = 0
	}
	return debuts
}

func decouperColonnes(ligne string, colonnes []int) []string {
	runes := []rune(ligne)
	champs := make([]string, len(colonnes))
	for i, debut := range colonnes {
		if debut >= len(runes) {
			continue
		}
		fin := len(runes)
		if i+1 < len(colonnes) {
			fin = colonnes[i+1]
			if fin > len(runes) {
				fin = len(runes)
			}
		}
		champs[i] = strings.TrimSpace(string(runes[debut:fin]))
	}
	return champs
}

// applisPrioritaires : petite liste fixe des applis exposées, « à
// faire en premier » (navigateurs, WinRAR, 7-Zip, VLC, lecteurs PDF,
// VNC, PuTTY, VPN). Motifs cherchés dans l'id winget et le nom, en
// minuscules.
var motifsPrioritaires = []string{
	// navigateurs
	"google.chrome", "google chrome", "mozilla.firefox", "mozilla firefox",
	"microsoft.edge", "microsoft edge", "brave.brave", "brave browser",
	"opera.opera", "opera browser", "vivaldi", "arc.arc", "tor browser",
	// archives et lecteurs exposés aux fichiers reçus
	"winrar", "rarlab", "7-zip", "7zip", "videolan.vlc", "vlc media player",
	// lecteurs PDF
	"adobe.acrobat", "acrobat reader", "foxit", "sumatrapdf", "sumatra pdf",
	// accès distant et VPN
	"vnc", "putty", "openvpn", "wireguard", "nordvpn", "expressvpn",
	"protonvpn", "proton vpn", "anyconnect", "globalprotect", "forticlient",
	"tailscale", "zerotier",
}

func estPrioritaire(a AppliMaj) bool {
	texte := strings.ToLower(a.ID + " " + a.Nom)
	for _, motif := range motifsPrioritaires {
		if strings.Contains(texte, motif) {
			return true
		}
	}
	return false
}

func analyserApplis(brut []byte) (SectionApplis, error) {
	applis, etat, err := analyserWinget(brut)
	if err != nil {
		return SectionApplis{}, err
	}
	sec := SectionApplis{Etat: etat, Prioritaires: []AppliMaj{}, Autres: []AppliMaj{}}
	switch etat {
	case "accord-demande":
		sec.Niveau = "inconnu"
		sec.Phrase = "winget demande d'accepter ses conditions avant de répondre."
		sec.Erreur = "Ouvre un terminal, lance « winget upgrade » une fois et réponds à sa question ; ensuite, revérifie ici. MarexGen n'accepte rien à ta place."
		return sec, nil
	}
	for _, a := range applis {
		if estPrioritaire(a) {
			sec.Prioritaires = append(sec.Prioritaires, a)
		} else {
			sec.Autres = append(sec.Autres, a)
		}
	}
	sec.Total = len(applis)
	triNom := func(items []AppliMaj) {
		sort.SliceStable(items, func(i, j int) bool {
			return strings.ToLower(items[i].Nom) < strings.ToLower(items[j].Nom)
		})
	}
	triNom(sec.Prioritaires)
	triNom(sec.Autres)
	switch {
	case sec.Total == 0:
		sec.Niveau = "vert"
		sec.Phrase = "Toutes les applications connues de winget sont à jour."
	case len(sec.Prioritaires) > 0:
		sec.Niveau = "orange"
		sec.Phrase = fmt.Sprintf("%s peuvent être mises à jour, dont %s à faire en premier.",
			pluriel(sec.Total, "application", "applications"),
			pluriel(len(sec.Prioritaires), "exposée", "exposées"))
	default:
		sec.Niveau = "vert"
		sec.Phrase = fmt.Sprintf("%s peuvent être mises à jour, aucune d'exposée.",
			pluriel(sec.Total, "application", "applications"))
	}
	return sec, nil
}

// ── 3. Sécurité ──────────────────────────────────────────────────────────────

type securiteSortie struct {
	Antivirus listeBrute[struct {
		Nom      string `json:"nom"`
		EtatBrut int64  `json:"etatBrut"`
	}] `json:"antivirus"`
	AntivirusErreur bool `json:"antivirusErreur"`
	Defender        *struct {
		Actif          bool   `json:"actif"`
		TempsReel      bool   `json:"tempsReel"`
		SignaturesDate string `json:"signaturesDate"`
	} `json:"defender"`
	DefenderErreur bool `json:"defenderErreur"`
	PareFeu        listeBrute[struct {
		Nom   string `json:"nom"`
		Actif bool   `json:"actif"`
	}] `json:"pareFeu"`
	PareFeuErreur bool `json:"pareFeuErreur"`
}

// antivirusActif : décodage de productState (SecurityCenter2) :
// (productState >> 12) & 0xF vaut 1 si l'antivirus est actif, autre
// chose sinon. Mesurés : Defender 397568 actif, Kaspersky 266240
// actif, Kaspersky 262144 inactif, 393472 inactif.
func antivirusActif(productState int64) bool {
	return (productState>>12)&0xF == 1
}

func estDefender(nom string) bool {
	n := strings.ToLower(nom)
	return strings.Contains(n, "defender") || strings.Contains(n, "windows security") ||
		strings.Contains(n, "sécurité windows") || strings.Contains(n, "microsoft")
}

// analyserSecurite : rouge seulement si aucun antivirus actif ou
// pare-feu coupé. Defender actif + autre inactif = vert, avec la
// phrase qui l'explique. Signatures Defender de plus de 3 jours =
// orange (seulement si Defender est l'antivirus actif).
func analyserSecurite(brut []byte, maintenant time.Time) (SectionSecurite, error) {
	var sortie securiteSortie
	if err := json.Unmarshal(brut, &sortie); err != nil {
		return SectionSecurite{}, fmt.Errorf("réponse sécurité illisible")
	}
	sec := SectionSecurite{Antivirus: []Antivirus{}, PareFeu: []ProfilPareFeu{}}
	defenderActif := false
	for _, av := range sortie.Antivirus {
		nom := propre(av.Nom)
		if nom == "" {
			continue
		}
		actif := antivirusActif(av.EtatBrut)
		if estDefender(nom) && sortie.Defender != nil {
			// Get-MpComputerStatus fait foi pour Defender.
			actif = sortie.Defender.Actif && sortie.Defender.TempsReel
		}
		if estDefender(nom) && actif {
			defenderActif = true
		}
		sec.Antivirus = append(sec.Antivirus, Antivirus{Nom: nom, Actif: actif})
	}
	if sortie.Defender != nil {
		sec.SignaturesDate = dateISO(sortie.Defender.SignaturesDate)
		sec.SignaturesAgeJours = joursDepuis(sec.SignaturesDate, maintenant)
		if defenderActif == false && sortie.Defender.Actif && sortie.Defender.TempsReel {
			// Defender actif mais absent de SecurityCenter2 (rare) :
			// on le montre quand même, c'est lui qui protège.
			sec.Antivirus = append(sec.Antivirus, Antivirus{Nom: "Microsoft Defender", Actif: true})
			defenderActif = true
		}
	}
	for _, p := range sortie.PareFeu {
		sec.PareFeu = append(sec.PareFeu, ProfilPareFeu{Nom: propre(p.Nom), Actif: p.Actif})
	}

	var actifs, inactifs []string
	for _, av := range sec.Antivirus {
		if av.Actif {
			actifs = append(actifs, av.Nom)
		} else {
			inactifs = append(inactifs, av.Nom)
		}
	}
	pareFeuCoupe := []string{}
	for _, p := range sec.PareFeu {
		if !p.Actif {
			pareFeuCoupe = append(pareFeuCoupe, p.Nom)
		}
	}
	// « Illisible » n'est pas « rien » : liste des antivirus ET
	// Defender illisibles = on ne sait pas, ni rouge ni alerte.
	// Une lecture en échec ne cache pas les autres : un pare-feu
	// coupé reste rouge même si l'antivirus est illisible.
	avIllisible := sortie.AntivirusErreur && (sortie.DefenderErreur || sortie.Defender == nil)
	// Liste illisible mais Defender lisible et arrêté : un autre
	// antivirus actif a pu échapper à la lecture, on ne conclut pas.
	if sortie.AntivirusErreur && sortie.Defender != nil && !defenderActif {
		avIllisible = true
	}
	sec.AntivirusIllisible = avIllisible
	pareFeuIllisible := sortie.PareFeuErreur || len(sec.PareFeu) == 0
	sec.PareFeuIllisible = pareFeuIllisible
	var notes []string
	if avIllisible {
		notes = append(notes, "je n'ai pas pu vérifier l'antivirus")
	} else if sortie.AntivirusErreur {
		notes = append(notes, "la liste des antivirus est illisible")
	}
	if pareFeuIllisible && len(pareFeuCoupe) == 0 {
		notes = append(notes, "je n'ai pas pu vérifier le pare-feu")
	}
	if len(notes) > 0 {
		sec.Avertissement = majuscule(joindreFr(notes)) + "."
	}
	switch {
	case len(pareFeuCoupe) > 0:
		sec.Niveau = "rouge"
		sec.Phrase = "Pare-feu coupé (profil " + joindreFr(pareFeuCoupe) + ")."
	case !avIllisible && len(actifs) == 0:
		sec.Niveau = "rouge"
		sec.Phrase = "Aucun antivirus actif : ce PC n'est pas protégé."
	case defenderActif && sec.SignaturesAgeJours > 3:
		sec.Niveau = "orange"
		sec.Phrase = fmt.Sprintf("Defender te protège, mais ses signatures datent de %s.",
			pluriel(sec.SignaturesAgeJours, "jour", "jours"))
	case avIllisible || pareFeuIllisible:
		sec.Niveau = "inconnu"
		if len(actifs) > 0 {
			sec.Phrase = joindreFr(actifs) + " te protège, mais " + joindreFr(notes) + "."
		} else {
			sec.Phrase = majuscule(joindreFr(notes)) + "."
		}
	case defenderActif && len(inactifs) > 0:
		sec.Niveau = "vert"
		sec.Phrase = joindreFr(inactifs) + " est installé mais inactif, Defender te protège."
	default:
		sec.Niveau = "vert"
		sec.Phrase = joindreFr(actifs) + " te protège, pare-feu actif."
	}
	return sec, nil
}

// ── 4. Disque ────────────────────────────────────────────────────────────────

type disqueBrut struct {
	Nom            string `json:"nom"`
	Media          string `json:"media"`
	Etat           string `json:"etat"`
	Fonctionnement string `json:"fonctionnement"`
	TailleOctets   int64  `json:"tailleOctets"`
	Usure          *int   `json:"usure"`
	UsureRefusee   bool   `json:"usureRefusee"`
}

func analyserDisques(brut []byte) (SectionDisque, error) {
	// Forme actuelle {disques, erreur} ; l'ancien tableau nu reste lu.
	var objet struct {
		Disques listeBrute[disqueBrut] `json:"disques"`
		Erreur  bool                   `json:"erreur"`
	}
	var sortie listeBrute[disqueBrut]
	if err := json.Unmarshal(brut, &objet); err == nil && (objet.Disques != nil || objet.Erreur) {
		if objet.Erreur {
			return SectionDisque{}, fmt.Errorf("liste des disques illisible")
		}
		sortie = objet.Disques
	} else if err := json.Unmarshal(brut, &sortie); err != nil {
		return SectionDisque{}, fmt.Errorf("réponse disque illisible")
	}
	sec := SectionDisque{Disques: []DisquePhysique{}}
	niveau := "vert"
	var problemes []string
	for _, d := range sortie {
		disque := DisquePhysique{
			Nom: propre(d.Nom), Media: propre(d.Media), Etat: propre(d.Etat),
			TailleOctets: d.TailleOctets, Usure: d.Usure,
		}
		if d.Usure == nil && d.UsureRefusee {
			disque.UsureNote = "usure non lisible sans droits administrateur"
		}
		switch strings.ToLower(disque.Etat) {
		case "healthy":
		case "warning":
			if niveau == "vert" {
				niveau = "orange"
			}
			problemes = append(problemes, disque.Nom+" signale un avertissement")
		case "unhealthy":
			niveau = "rouge"
			problemes = append(problemes, disque.Nom+" n'est pas sain")
		default:
			if niveau == "vert" {
				niveau = "inconnu"
			}
			problemes = append(problemes, "état de "+disque.Nom+" non reconnu ("+disque.Etat+")")
		}
		sec.Disques = append(sec.Disques, disque)
	}
	if len(sec.Disques) == 0 {
		sec.Niveau = "inconnu"
		sec.Phrase = "Aucun disque physique lu."
		sec.Erreur = "Windows n'a rendu aucun disque physique."
		return sec, nil
	}
	sec.Niveau = niveau
	if len(problemes) > 0 {
		sec.Phrase = majuscule(joindreFr(problemes)) + "."
	} else if len(sec.Disques) == 1 {
		sec.Phrase = "Le disque est sain."
	} else {
		sec.Phrase = fmt.Sprintf("Les %d disques sont sains.", len(sec.Disques))
	}
	return sec, nil
}

// ── 5. Batterie ──────────────────────────────────────────────────────────────

type batterieSortie struct {
	Presente         bool `json:"presente"`
	PresenteErreur   bool `json:"presenteErreur"`
	CapaciteActuelle int  `json:"capaciteActuelle"`
	CapaciteErreur   bool `json:"capaciteErreur"`
	CapaciteOrigine  int  `json:"capaciteOrigine"`
}

// analyserBatterie : vert dès 80 %, orange 50-79, rouge sous 50.
// Pas de batterie = section absente. Origine inconnue = niveau
// inconnu, dit tel quel.
func analyserBatterie(brut []byte) (SectionBatterie, error) {
	var sortie batterieSortie
	if err := json.Unmarshal(brut, &sortie); err != nil {
		return SectionBatterie{}, fmt.Errorf("réponse batterie illisible")
	}
	if sortie.PresenteErreur {
		return SectionBatterie{}, fmt.Errorf("présence de la batterie illisible")
	}
	sec := SectionBatterie{
		CapaciteActuelleMWh: sortie.CapaciteActuelle,
		CapaciteOrigineMWh:  sortie.CapaciteOrigine,
	}
	if !sortie.Presente {
		sec.Present = false
		sec.Niveau = "absent"
		sec.Phrase = "Pas de batterie sur ce PC."
		return sec, nil
	}
	sec.Present = true
	if sortie.CapaciteOrigine <= 0 || sortie.CapaciteActuelle <= 0 {
		sec.Niveau = "inconnu"
		sec.Phrase = "Capacité d'origine inconnue : je ne peux pas calculer l'usure de la batterie."
		return sec, nil
	}
	sante := int(float64(sortie.CapaciteActuelle)*100/float64(sortie.CapaciteOrigine) + 0.5)
	if sante > 100 {
		sante = 100
	}
	sec.SantePourcent = &sante
	switch {
	case sante >= 80:
		sec.Niveau = "vert"
	case sante >= 50:
		sec.Niveau = "orange"
	default:
		sec.Niveau = "rouge"
	}
	sec.Phrase = fmt.Sprintf("La batterie garde %d %% de sa capacité d'origine.", sante)
	return sec, nil
}

// capacitesPowercfg : DesignCapacity et FullChargeCapacity du rapport
// XML de powercfg /batteryreport /xml (fichier temporaire à nous, lu
// puis effacé côté source). Seules les capacités sont lues, jamais
// l'identifiant de batterie.
func capacitesPowercfg(brut []byte) (origine, actuelle int, err error) {
	var rapport struct {
		Batteries struct {
			Liste []struct {
				DesignCapacity     int `xml:"DesignCapacity"`
				FullChargeCapacity int `xml:"FullChargeCapacity"`
			} `xml:"Battery"`
		} `xml:"Batteries"`
	}
	if err := xml.Unmarshal(brut, &rapport); err != nil {
		return 0, 0, err
	}
	for _, b := range rapport.Batteries.Liste {
		origine += b.DesignCapacity
		actuelle += b.FullChargeCapacity
	}
	return origine, actuelle, nil
}

// ── 6. Plantages ─────────────────────────────────────────────────────────────

type plantageBrut struct {
	Nom    string `json:"nom"`
	Module string `json:"module"`
	Code   string `json:"code"`
	Genre  string `json:"genre"`
	Date   string `json:"date"`
}

type systemeBrut struct {
	Genre      string `json:"genre"` // 6008 | 41 | 1001
	Source     string `json:"source"`
	Date       string `json:"date"`       // écriture de l'événement (redémarrage)
	HeureArret string `json:"heureArret"` // 6008 seulement, si lisible
	Bugcheck   int64  `json:"bugcheck"`   // 41 seulement
}

type plantagesSortie struct {
	Applis        listeBrute[plantageBrut] `json:"applis"`
	ApplisErreur  bool                     `json:"applisErreur"`
	Systeme       listeBrute[systemeBrut]  `json:"systeme"`
	SystemeErreur bool                     `json:"systemeErreur"`
}

// phrasesCodes : petite table fixe, en français simple. Code inconnu =
// dit comme tel, jamais de cause inventée.
var phrasesCodes = map[string]string{
	"0xc0000005": "a tenté de lire une zone mémoire interdite",
	"0xc00000fd": "a saturé sa pile (boucle sans fin probable)",
	"0xc0000374": "a corrompu sa mémoire (tas)",
	"0xc0000409": "s'est arrêtée sur un contrôle de sécurité interne",
	"0xc0000135": "n'a pas trouvé une bibliothèque (DLL) nécessaire",
	"0xc0000142": "n'a pas pu initialiser une bibliothèque (DLL)",
	"0xc000001d": "a rencontré une instruction illégale",
	"0xc0000094": "a divisé par zéro",
	"0x80000003": "s'est arrêtée sur un point d'arrêt",
	"0xc0000006": "n'a pas pu relire ses données depuis le disque",
	"0xc0000008": "a utilisé un descripteur invalide",
	"0xe06d7363": "a levé une erreur non rattrapée (C++)",
}

func phraseCode(code, genre string) string {
	if genre == "Application Hang" {
		return "ne répondait plus, Windows l'a fermée"
	}
	c := codeHex(code)
	if p, ok := phrasesCodes[c]; ok {
		return p
	}
	if c == "" {
		return "s'est arrêtée sans code lisible"
	}
	return "s'est arrêtée sur le code " + c + " (cause non déterminée)"
}

// analyserPlantages : applis groupées ; arrêts brutaux dédupliqués
// (41 et 6008 du même démarrage = un seul arrêt ; 1001 WER du même
// démarrage marque l'écran bleu sans compter double). Écran bleu =
// 41 avec BugcheckCode non nul, ou 1001 de
// Microsoft-Windows-WER-SystemErrorReporting
// seulement (toute autre source 1001 est ignorée, même si le script
// la laissait passer).
func analyserPlantages(brut []byte, maintenant time.Time) (SectionPlantages, error) {
	var sortie plantagesSortie
	if err := json.Unmarshal(brut, &sortie); err != nil {
		return SectionPlantages{}, fmt.Errorf("réponse plantages illisible")
	}
	sec := SectionPlantages{Applis: []AppliPlantee{}, Arrets: []ArretBrutal{}}
	limite7 := maintenant.AddDate(0, 0, -7)

	parAppli := map[string]*AppliPlantee{}
	var ordre []string
	for _, p := range sortie.Applis {
		nom := propre(p.Nom)
		date := dateISO(p.Date)
		if nom == "" || date.IsZero() {
			continue
		}
		cle := strings.ToLower(nom)
		g := parAppli[cle]
		if g == nil {
			g = &AppliPlantee{Nom: nom}
			parAppli[cle] = g
			ordre = append(ordre, cle)
		}
		g.Nombre++
		if !date.Before(limite7) {
			g.Nombre7Jours++
		}
		if date.After(g.DerniereDate) {
			g.DerniereDate = date
			g.Module = propre(p.Module)
			g.Code = codeHex(p.Code)
			g.PhraseCode = phraseCode(p.Code, p.Genre)
		}
	}
	for _, cle := range ordre {
		sec.Applis = append(sec.Applis, *parAppli[cle])
	}
	sort.SliceStable(sec.Applis, func(i, j int) bool {
		if sec.Applis[i].Nombre != sec.Applis[j].Nombre {
			return sec.Applis[i].Nombre > sec.Applis[j].Nombre
		}
		return sec.Applis[i].DerniereDate.After(sec.Applis[j].DerniereDate)
	})

	// Arrêts : d'abord les 41 et 6008, appariés par démarrage
	// (événements écrits à moins de 15 min l'un de l'autre au
	// redémarrage), puis les 1001 WER.
	type evenement struct {
		genre      string
		ecriture   time.Time
		heureArret time.Time
		ecranBleu  bool
		utilise    bool
	}
	var e6008, e41, e1001 []*evenement
	for _, s := range sortie.Systeme {
		ecriture := dateISO(s.Date)
		if ecriture.IsZero() {
			continue
		}
		switch s.Genre {
		case "6008":
			e6008 = append(e6008, &evenement{genre: "6008", ecriture: ecriture, heureArret: dateISO(s.HeureArret)})
		case "41":
			e41 = append(e41, &evenement{genre: "41", ecriture: ecriture, ecranBleu: s.Bugcheck != 0})
		case "1001":
			if s.Source != "Microsoft-Windows-WER-SystemErrorReporting" {
				continue // d'autres sources utilisent 1001 : pas un écran bleu
			}
			e1001 = append(e1001, &evenement{genre: "1001", ecriture: ecriture, ecranBleu: true})
		}
	}
	const memeDemarrage = 15 * time.Minute
	proches := func(a, b time.Time) bool {
		d := a.Sub(b)
		if d < 0 {
			d = -d
		}
		return d <= memeDemarrage
	}
	var arrets []ArretBrutal
	var ecritures []time.Time // heure d'écriture de chaque arrêt, pour apparier les 1001
	ajouter := func(date, ecriture time.Time, approx, ecranBleu bool) {
		arrets = append(arrets, ArretBrutal{Date: date, Approximative: approx, EcranBleu: ecranBleu})
		ecritures = append(ecritures, ecriture)
	}
	for _, a := range e6008 {
		ecranBleu := false
		for _, b := range e41 {
			if !b.utilise && proches(a.ecriture, b.ecriture) {
				b.utilise = true
				ecranBleu = b.ecranBleu
				break
			}
		}
		if !a.heureArret.IsZero() {
			ajouter(a.heureArret, a.ecriture, false, ecranBleu)
		} else {
			ajouter(a.ecriture, a.ecriture, true, ecranBleu)
		}
	}
	for _, b := range e41 {
		if !b.utilise {
			ajouter(b.ecriture, b.ecriture, true, b.ecranBleu)
		}
	}
	for _, w := range e1001 {
		apparie := false
		for i := range arrets {
			if proches(w.ecriture, ecritures[i]) {
				arrets[i].EcranBleu = true
				apparie = true
				break
			}
		}
		if !apparie {
			ajouter(w.ecriture, w.ecriture, true, true)
		}
	}
	sort.SliceStable(arrets, func(i, j int) bool { return arrets[i].Date.After(arrets[j].Date) })
	sec.Arrets = arrets
	sec.Arrets30Jours = len(arrets)
	for _, a := range arrets {
		if !a.Date.Before(limite7) {
			sec.Arrets7Jours++
		}
		if a.EcranBleu {
			sec.EcransBleus++
		}
	}

	// Niveau et phrases : constaté, puis causes possibles comme telles.
	appliFrequente := ""
	for _, a := range sec.Applis {
		if a.Nombre7Jours >= 5 {
			appliFrequente = a.Nom
			break
		}
	}
	ecranBleuRecent := false
	for _, a := range arrets {
		if a.EcranBleu && !a.Date.Before(limite7) {
			ecranBleuRecent = true
		}
	}
	// Journal illisible : jamais « aucun plantage ». Ce qui a pu
	// être lu reste montré ; le niveau ne descend pas à vert.
	journalIllisible := sortie.ApplisErreur || sortie.SystemeErreur
	sec.ApplisIllisible = sortie.ApplisErreur
	sec.SystemeIllisible = sortie.SystemeErreur
	if journalIllisible {
		sec.Avertissement = "Une partie du journal des événements est illisible : " +
			"je ne peux pas tout vérifier."
	}
	switch {
	case ecranBleuRecent || sec.Arrets7Jours >= 3:
		sec.Niveau = "rouge"
	case sec.Arrets30Jours > 0 || appliFrequente != "" || sec.EcransBleus > 0:
		sec.Niveau = "orange"
	case len(sec.Applis) > 0:
		sec.Niveau = "orange"
	case journalIllisible:
		sec.Niveau = "inconnu"
	default:
		sec.Niveau = "vert"
	}
	var morceaux []string
	if sec.Arrets30Jours > 0 {
		morceaux = append(morceaux, pluriel(sec.Arrets30Jours, "arrêt brutal en 30 jours", "arrêts brutaux en 30 jours"))
		if sec.Arrets7Jours > 0 {
			morceaux = append(morceaux, fmt.Sprintf("dont %d cette semaine", sec.Arrets7Jours))
		}
	}
	if sec.EcransBleus > 0 {
		morceaux = append(morceaux, pluriel(sec.EcransBleus, "écran bleu", "écrans bleus"))
	}
	if n := len(sec.Applis); n > 0 {
		total := 0
		for _, a := range sec.Applis {
			total += a.Nombre
		}
		morceaux = append(morceaux, fmt.Sprintf("%s (%s)",
			pluriel(total, "plantage d'application en 30 jours", "plantages d'applications en 30 jours"),
			pluriel(n, "application", "applications")))
	}
	if len(morceaux) == 0 && journalIllisible {
		sec.Phrase = "Je n'ai pas pu lire le journal des événements."
	} else if len(morceaux) == 0 {
		sec.Phrase = "Aucun plantage ni arrêt brutal en 30 jours."
	} else {
		sec.Phrase = majuscule(joindreFr(morceaux)) + "."
	}
	if sec.Arrets30Jours > 0 {
		sec.Constat = "Constaté : Windows s'est arrêté sans s'éteindre proprement. " +
			"La cause n'est pas écrite dans le journal."
		sec.CausesPossibles = []string{
			"coupure ou baisse de courant, alimentation fatiguée",
			"surchauffe",
			"pilote qui plante le noyau",
			"mémoire ou disque défaillant",
		}
	}
	return sec, nil
}

// codeHex : normalise un code d'exception lu en décimal ou en hex.
func codeHex(s string) string {
	s = strings.TrimSpace(strings.ToLower(s))
	if strings.HasPrefix(s, "0x") {
		return s
	}
	if n, err := strconv.ParseInt(s, 10, 64); err == nil && n != 0 {
		return fmt.Sprintf("0x%x", uint64(n))
	}
	return s
}

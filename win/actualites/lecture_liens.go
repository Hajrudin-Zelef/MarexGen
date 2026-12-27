package actualites

// Liens du jour, corpus des articles lus et réglages de lecture.
// Les fichiers .md des liens ne sont jamais effacés par l'appli ;
// l'état « envoyé » vit à côté, dans etat-liens.json.

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net/url"
	"os"
	"path/filepath"
	"slices"
	"sort"
	"strings"
	"time"

	"marexgen/win/systeme"
)

// ReglagesLecture : réglages de la lecture (persistés côté Go).
type ReglagesLecture struct {
	GarderCorpus   bool   `json:"garderCorpus"`
	CorpusConfirme bool   `json:"corpusConfirme,omitempty"`
	CorpusRefuse   bool   `json:"corpusRefuse,omitempty"`
	DemandeCorpus  bool   `json:"demandeCorpus,omitempty"`
	CorpusNombre   int    `json:"corpusNombre,omitempty"`
	CorpusTaille   int64  `json:"corpusTaille,omitempty"`
	RappelSoir     bool   `json:"rappelSoir"`
	RappelHeure    string `json:"rappelHeure,omitempty"` // "18:00"
	LiensEnAttente int    `json:"liensEnAttente,omitempty"`
	JoursEnAttente int    `json:"joursEnAttente,omitempty"`
}

// JourLiens : un jour de la liste « Liens du jour ».
type JourLiens struct {
	Jour    string       `json:"jour"` // 2027-01-05
	Libelle string       `json:"libelle"`
	Nombre  int          `json:"nombre"`
	Envoye  bool         `json:"envoye"`
	Entrees []EntreeLien `json:"entrees"`
}

// EntreeLien : un article ouvert, tel qu'écrit dans le fichier du jour.
type EntreeLien struct {
	URL         string `json:"url"`
	Titre       string `json:"titre"`
	Source      string `json:"source"`
	Sujet       string `json:"sujet,omitempty"`
	Langue      string `json:"langue,omitempty"`
	Publie      string `json:"publie,omitempty"`
	Ouvert      string `json:"ouvert"`
	Texte       string `json:"texte"` // complet|partiel|non disponible
	Description string `json:"description,omitempty"`
	Envoye      bool   `json:"envoye,omitempty"`
}

type etatLiens struct {
	// Entrees par jour (miroir structuré des fichiers .md : les .md
	// restent la fiche lisible, cet état porte envoyé/retiré).
	Jours map[string][]EntreeLien `json:"jours"`
	// Toutes les adresses déjà notées, pour ne pas remettre un article
	// rouvert un autre jour.
	Notees map[string]bool `json:"notees"`
	// Dernier marquage « envoyé » : jour -> adresses, pour l'annuler
	// sans remettre en attente ce qui était parti avant.
	DernierEnvoi map[string][]string `json:"dernierEnvoi,omitempty"`
}

var joursSemaine = []string{"dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"}
var moisFR = []string{"", "janvier", "février", "mars", "avril", "mai", "juin",
	"juillet", "août", "septembre", "octobre", "novembre", "décembre"}

func libelleJour(t time.Time) string {
	return fmt.Sprintf("%s %d %s %d", joursSemaine[int(t.Weekday())], t.Day(), moisFR[int(t.Month())], t.Year())
}

// adresseSansSuivi : vraie adresse, paramètres de suivi retirés, les
// autres gardés.
func adresseSansSuivi(adresse string) string {
	u, err := url.Parse(strings.TrimSpace(adresse))
	if err != nil || u.Host == "" {
		return strings.TrimSpace(adresse)
	}
	q := u.Query()
	for cle := range q {
		bas := strings.ToLower(cle)
		if strings.HasPrefix(bas, "utm_") || bas == "fbclid" || bas == "gclid" ||
			bas == "mc_cid" || bas == "mc_eid" || bas == "igshid" || bas == "ref_src" {
			q.Del(cle)
		}
	}
	u.RawQuery = q.Encode()
	u.Fragment = ""
	u.RawFragment = ""
	return u.String()
}

// neutraliserMarkdown : titre/description d'un site ne cassent pas le
// fichier (retours à la ligne et caractères Markdown neutralisés).
func neutraliserMarkdown(texte string) string {
	texte = strings.Join(strings.Fields(texte), " ")
	r := strings.NewReplacer("\\", "\\\\", "#", "\\#", "*", "\\*", "_", "\\_",
		"[", "\\[", "]", "\\]", "`", "\\`", "<", "\\<", ">", "\\>")
	return r.Replace(texte)
}

func (m *Moteur) cheminEtatLiens() string {
	return filepath.Join(m.dossier, "etat-liens.json")
}

func (m *Moteur) chargerLiens() etatLiens {
	etat := etatLiens{Jours: map[string][]EntreeLien{}, Notees: map[string]bool{}}
	brut, err := os.ReadFile(m.cheminEtatLiens())
	if err == nil && json.Unmarshal(brut, &etat) != nil {
		// Fichier abîmé : mis de côté, jamais écrasé en silence.
		_ = os.Rename(m.cheminEtatLiens(), m.cheminEtatLiens()+".illisible")
		etat = etatLiens{}
	}
	if etat.Jours == nil {
		etat.Jours = map[string][]EntreeLien{}
	}
	if etat.Notees == nil {
		etat.Notees = map[string]bool{}
	}
	return etat
}

func (m *Moteur) sauverLiens(etat etatLiens) {
	brut, err := json.Marshal(etat)
	if err != nil {
		return
	}
	_ = os.MkdirAll(m.dossier, 0o755)
	_ = systeme.EcrireAtomique(m.cheminEtatLiens(), brut)
}

func (m *Moteur) cheminFichierLiens(jour time.Time) string {
	nom := fmt.Sprintf("%s-%s.md", jour.Format("2006-01-02"), joursSemaine[int(jour.Weekday())])
	return filepath.Join(m.dossier, "liens", jour.Format("2006"), jour.Format("01"), nom)
}

func ficheEntree(e EntreeLien) string {
	var b strings.Builder
	fmt.Fprintf(&b, "## %s\n", neutraliserMarkdown(e.Titre))
	fmt.Fprintf(&b, "- url: %s\n", e.URL)
	fmt.Fprintf(&b, "- source: %s\n", neutraliserMarkdown(e.Source))
	if e.Sujet != "" {
		fmt.Fprintf(&b, "- sujet: %s\n", neutraliserMarkdown(e.Sujet))
	}
	if e.Langue != "" {
		fmt.Fprintf(&b, "- langue: %s\n", e.Langue)
	}
	if e.Publie != "" {
		fmt.Fprintf(&b, "- publie: %s\n", e.Publie)
	}
	fmt.Fprintf(&b, "- ouvert: %s\n", e.Ouvert)
	fmt.Fprintf(&b, "- texte: %s\n", e.Texte)
	if e.Description != "" {
		fmt.Fprintf(&b, "- description: %s\n", neutraliserMarkdown(e.Description))
	}
	return b.String()
}

func (m *Moteur) ecrireFichierLiens(jourCle string, entrees []EntreeLien) {
	jour, err := time.ParseInLocation("2006-01-02", jourCle, time.Local)
	if err != nil {
		return
	}
	var b strings.Builder
	fmt.Fprintf(&b, "# Articles lus le %s\n", libelleJour(jour))
	for _, e := range entrees {
		b.WriteString("\n")
		b.WriteString(ficheEntree(e))
	}
	chemin := m.cheminFichierLiens(jour)
	_ = os.MkdirAll(filepath.Dir(chemin), 0o755)
	_ = systeme.EcrireAtomique(chemin, []byte(b.String()))
}

// noterLienDuJour : chaque article ouvert est noté une fois, même si
// le texte n'a pas pu être lu ici.
func (m *Moteur) noterLienDuJour(lecture ArticleLecture, article Article) {
	adresse := adresseSansSuivi(firstNonEmpty(lecture.URL, article.URL))
	if adresse == "" {
		return
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	etat := m.chargerLiens()
	if etat.Notees[cleURL(adresse)] {
		return
	}
	maintenant := m.maintenant()
	jourCle := maintenant.Format("2006-01-02")
	texte := "non disponible"
	switch lecture.Statut {
	case "complet":
		texte = "complet"
	case "partiel":
		texte = "partiel"
	}
	langue := lecture.Langue
	if langue == "" {
		if article.EN {
			langue = "en"
		} else {
			langue = "fr"
		}
	}
	sujet := Libelles[firstNonEmpty(article.SousSujet, article.Sujet)]
	entree := EntreeLien{
		URL: adresse, Titre: article.Titre, Source: article.Source,
		Sujet: sujet, Langue: langue,
		Ouvert: maintenant.Format("2006-01-02 15:04"), Texte: texte,
		Description: article.Description,
	}
	if !article.Date.IsZero() {
		entree.Publie = article.Date.Format("2006-01-02")
	}
	etat.Jours[jourCle] = append(etat.Jours[jourCle], entree)
	etat.Notees[cleURL(adresse)] = true
	m.sauverLiens(etat)
	m.ecrireFichierLiens(jourCle, etat.Jours[jourCle])
}

// NoterOuvertureNavigateur : « Ouvrir dans le navigateur » compte aussi.
func (m *Moteur) NoterOuvertureNavigateur(id string) string {
	article, ok := m.ArticleParID(id)
	if !ok {
		return ""
	}
	m.MarquerOuvert(id)
	lecture := ArticleLecture{URL: article.URL, Statut: "non-disponible"}
	if cache, ok := m.lireCacheLecture(id); ok {
		lecture = cache
	}
	m.noterLienDuJour(lecture, article)
	return article.URL
}

// LiensJours : liste des jours, récent d'abord.
func (m *Moteur) LiensJours() []JourLiens {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.liensJours()
}

func (m *Moteur) liensJours() []JourLiens {
	etat := m.chargerLiens()
	jours := make([]JourLiens, 0, len(etat.Jours))
	for cle, entrees := range etat.Jours {
		if len(entrees) == 0 {
			continue
		}
		jour, _ := time.ParseInLocation("2006-01-02", cle, time.Local)
		envoye := true
		for _, e := range entrees {
			if !e.Envoye {
				envoye = false
			}
		}
		copie := append([]EntreeLien{}, entrees...)
		jours = append(jours, JourLiens{
			Jour: cle, Libelle: libelleJour(jour), Nombre: len(entrees),
			Envoye: envoye, Entrees: copie,
		})
	}
	sort.Slice(jours, func(i, j int) bool { return jours[i].Jour > jours[j].Jour })
	return jours
}

// LiensEnAttente : jours et articles pas encore envoyés.
func (m *Moteur) LiensEnAttente() (int, int) {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.liensEnAttente()
}

func (m *Moteur) liensEnAttente() (int, int) {
	jours, articles := 0, 0
	for _, j := range m.liensJours() {
		attente := 0
		for _, e := range j.Entrees {
			if !e.Envoye {
				attente++
			}
		}
		if attente > 0 {
			jours++
			articles += attente
		}
	}
	return jours, articles
}

// CopieLiens : texte à copier. jour = "2027-01-05" ou "tout" (tous les
// jours en attente, nouveaux liens seulement, sans doublon) ;
// format = "liens" ou "fiche".
func (m *Moteur) CopieLiens(jour, format string) string {
	etat := m.chargerLiens()
	var entrees []EntreeLien
	var jours []string
	if jour == "tout" {
		for cle := range etat.Jours {
			jours = append(jours, cle)
		}
		sort.Strings(jours)
	} else {
		jours = []string{jour}
	}
	vues := map[string]bool{}
	reste := false
	for _, cle := range jours {
		for _, e := range etat.Jours[cle] {
			reste = reste || !e.Envoye
		}
	}
	for _, cle := range jours {
		for _, e := range etat.Jours[cle] {
			// Nouveaux liens seulement ; un jour déjà tout envoyé peut
			// être recopié en entier.
			if e.Envoye && (jour == "tout" || reste) {
				continue
			}
			if vues[cleURL(e.URL)] {
				continue
			}
			vues[cleURL(e.URL)] = true
			entrees = append(entrees, e)
		}
	}
	if format == "fiche" {
		parties := make([]string, 0, len(entrees))
		for _, e := range entrees {
			parties = append(parties, strings.TrimSpace(ficheEntree(e)))
		}
		return strings.Join(parties, "\n\n")
	}
	adresses := make([]string, 0, len(entrees))
	for _, e := range entrees {
		adresses = append(adresses, e.URL)
	}
	return strings.Join(adresses, "\n")
}

// MarquerLiensEnvoyes : marque les entrées copiées (jour ou tout).
// envoye=false annule seulement le dernier marquage.
func (m *Moteur) MarquerLiensEnvoyes(jour string, envoye bool) {
	m.mu.Lock()
	defer m.mu.Unlock()
	etat := m.chargerLiens()
	envoi := map[string][]string{}
	for cle, entrees := range etat.Jours {
		if jour != "tout" && cle != jour {
			continue
		}
		for i := range entrees {
			if envoye && !entrees[i].Envoye {
				entrees[i].Envoye = true
				envoi[cle] = append(envoi[cle], entrees[i].URL)
			}
			if !envoye && slices.Contains(etat.DernierEnvoi[cle], entrees[i].URL) {
				entrees[i].Envoye = false
			}
		}
	}
	etat.DernierEnvoi = envoi
	m.sauverLiens(etat)
}

// RetirerLien : article ouvert par erreur. Le fichier du jour est
// réécrit sans lui ; l'adresse peut être renotée plus tard.
func (m *Moteur) RetirerLien(jour, adresse string) {
	m.mu.Lock()
	defer m.mu.Unlock()
	etat := m.chargerLiens()
	entrees := etat.Jours[jour]
	gardees := entrees[:0]
	for _, e := range entrees {
		if cleURL(e.URL) != cleURL(adresse) {
			gardees = append(gardees, e)
		}
	}
	etat.Jours[jour] = gardees
	delete(etat.Notees, cleURL(adresse))
	m.sauverLiens(etat)
	m.ecrireFichierLiens(jour, gardees)
}

// DossierLiens : dossier des fichiers du jour (bouton Ouvrir).
func (m *Moteur) DossierLiens() string {
	dossier := filepath.Join(m.dossier, "liens")
	_ = os.MkdirAll(dossier, 0o755)
	return dossier
}

// ── réglages + corpus ───────────────────────────────────────────────────────

type reglagesLectureFichier struct {
	GarderCorpus   *bool  `json:"garderCorpus,omitempty"`
	CorpusConfirme bool   `json:"corpusConfirme,omitempty"`
	CorpusRefuse   bool   `json:"corpusRefuse,omitempty"`
	RappelSoir     *bool  `json:"rappelSoir,omitempty"`
	RappelHeure    string `json:"rappelHeure,omitempty"`
	// Rappel : dernier jour où le rappel du soir est parti, et report.
	RappelDernierJour string    `json:"rappelDernierJour,omitempty"`
	RappelReporteA    time.Time `json:"rappelReporteA,omitempty"`
	RappelManque      bool      `json:"rappelManque,omitempty"`
}

func (m *Moteur) cheminReglagesLecture() string {
	return filepath.Join(m.dossier, "lecture-reglages.json")
}

func (m *Moteur) chargerReglagesLecture() reglagesLectureFichier {
	var r reglagesLectureFichier
	if brut, err := os.ReadFile(m.cheminReglagesLecture()); err == nil {
		_ = json.Unmarshal(brut, &r)
	}
	return r
}

func (m *Moteur) sauverReglagesLecture(r reglagesLectureFichier) {
	brut, err := json.Marshal(r)
	if err != nil {
		return
	}
	_ = os.MkdirAll(m.dossier, 0o755)
	_ = systeme.EcrireAtomique(m.cheminReglagesLecture(), brut)
}

// dossierCorpus : dossier du corpus du PC. Celui choisi par
// l'utilisateur (parametres.json) sinon <données>/rag.
func (m *Moteur) dossierCorpus() (string, bool) {
	donnees := filepath.Dir(m.dossier)
	if brut, err := os.ReadFile(filepath.Join(donnees, "parametres.json")); err == nil {
		var parametres map[string]any
		if json.Unmarshal(brut, &parametres) == nil {
			if choisi, ok := parametres["corpus_dossier"].(string); ok && strings.TrimSpace(choisi) != "" {
				return strings.TrimSpace(choisi), true
			}
		}
	}
	return filepath.Join(donnees, "rag"), false
}

func (m *Moteur) dossierCorpusActualites() string {
	dossier, _ := m.dossierCorpus()
	return filepath.Join(dossier, "actualites")
}

func (m *Moteur) statsCorpus() (int, int64) {
	nombre := 0
	var taille int64
	_ = filepath.Walk(m.dossierCorpusActualites(), func(_ string, info os.FileInfo, err error) error {
		if err == nil && info.Mode().IsRegular() && strings.HasSuffix(info.Name(), ".md") {
			nombre++
			taille += info.Size()
		}
		return nil
	})
	return nombre, taille
}

// ReglagesLecture : réglages + compteurs pour l'écran.
func (m *Moteur) ReglagesLecture() ReglagesLecture {
	r := m.chargerReglagesLecture()
	sortie := ReglagesLecture{
		GarderCorpus:   r.GarderCorpus == nil || *r.GarderCorpus,
		CorpusConfirme: r.CorpusConfirme,
		CorpusRefuse:   r.CorpusRefuse,
		RappelSoir:     r.RappelSoir == nil || *r.RappelSoir,
		RappelHeure:    firstNonEmpty(r.RappelHeure, "18:00"),
	}
	if _, choisi := m.dossierCorpus(); choisi && !r.CorpusConfirme && !r.CorpusRefuse {
		if _, err := os.Stat(m.dossierCorpusActualites()); err != nil {
			sortie.DemandeCorpus = true
		}
	}
	sortie.CorpusNombre, sortie.CorpusTaille = m.statsCorpus()
	sortie.JoursEnAttente, sortie.LiensEnAttente = m.liensEnAttente()
	return sortie
}

// DefinirReglagesLecture : depuis les réglages de l'écran.
func (m *Moteur) DefinirReglagesLecture(garderCorpus, rappelSoir bool, rappelHeure string) ReglagesLecture {
	r := m.chargerReglagesLecture()
	r.GarderCorpus = &garderCorpus
	r.RappelSoir = &rappelSoir
	if len(rappelHeure) == 5 {
		r.RappelHeure = rappelHeure
	}
	m.sauverReglagesLecture(r)
	return m.ReglagesLecture()
}

// RepondreDemandeCorpus : réponse unique avant de créer actualites/
// dans le dossier choisi par l'utilisateur.
func (m *Moteur) RepondreDemandeCorpus(accepte bool) {
	r := m.chargerReglagesLecture()
	if accepte {
		r.CorpusConfirme = true
		_ = os.MkdirAll(m.dossierCorpusActualites(), 0o755)
		// Les articles complets déjà en cache entrent maintenant.
		if entrees, err := os.ReadDir(m.dossierLecture()); err == nil {
			for _, e := range entrees {
				if strings.HasSuffix(e.Name(), ".json") {
					if article, ok := m.lireCacheLecture(strings.TrimSuffix(e.Name(), ".json")); ok && article.Statut == "complet" {
						m.sauverReglagesLecture(r)
						m.enregistrerCorpus(article)
					}
				}
			}
		}
	} else {
		r.CorpusRefuse = true
	}
	m.sauverReglagesLecture(r)
}

func nomFichierCorpus(article ArticleLecture) string {
	somme := sha256Hex(cleURL(article.URL))
	return somme[:16] + ".md"
}

func sha256Hex(texte string) string {
	somme := sha256.Sum256([]byte(texte))
	return hex.EncodeToString(somme[:])
}

// enregistrerCorpus : article lu en entier → Markdown dans le corpus.
// Même adresse : même fichier, jamais doublé. Autre source, même
// titre et même jour : pas enregistré deux fois.
func (m *Moteur) enregistrerCorpus(article ArticleLecture) {
	reglages := m.ReglagesLecture()
	if !reglages.GarderCorpus || article.Statut != "complet" {
		return
	}
	if reglages.DemandeCorpus {
		return // en attente de la réponse unique
	}
	mois := article.OuvertLe
	if mois.IsZero() {
		mois = m.maintenant()
	}
	dossier := filepath.Join(m.dossierCorpusActualites(), mois.Format("2006-01"))
	_ = os.MkdirAll(dossier, 0o755)
	chemin := filepath.Join(dossier, nomFichierCorpus(article))
	// Déjà enregistré un autre mois : ce fichier-là est mis à jour.
	if existant := m.cheminCorpus(article); existant != "" {
		chemin = existant
	}
	// Même article sur une autre source : un fichier du même mois avec
	// le même titre et la même date de publication suffit à renoncer.
	if _, err := os.Stat(chemin); err != nil {
		if entrees, err := os.ReadDir(dossier); err == nil {
			for _, e := range entrees {
				brut, err := os.ReadFile(filepath.Join(dossier, e.Name()))
				if err != nil {
					continue // fichier abîmé : on continue le reste
				}
				texte := string(brut)
				if strings.Contains(texte, "Titre : "+article.Titre) &&
					(article.Date.IsZero() || strings.Contains(texte, article.Date.Format("2006-01-02"))) {
					return
				}
			}
		}
	}
	var b strings.Builder
	fmt.Fprintf(&b, "# %s\n\n", article.Titre)
	fmt.Fprintf(&b, "Titre : %s\n", article.Titre)
	fmt.Fprintf(&b, "Source : %s\n", article.Source)
	if article.Auteur != "" {
		fmt.Fprintf(&b, "Auteur : %s\n", article.Auteur)
	}
	if !article.Date.IsZero() {
		fmt.Fprintf(&b, "Date de publication : %s\n", article.Date.Format("2006-01-02"))
	}
	fmt.Fprintf(&b, "Date de lecture : %s\n", mois.Format("2006-01-02"))
	fmt.Fprintf(&b, "Adresse : %s\n\n", adresseSansSuivi(article.URL))
	b.WriteString(blocsEnMarkdown(article.Blocs))
	if len(article.Traduction) > 0 {
		b.WriteString("\n\n## Traduction\n\n")
		b.WriteString(blocsEnMarkdown(article.Traduction))
	}
	_ = systeme.EcrireAtomique(chemin, []byte(b.String()))
}

func blocsEnMarkdown(blocs []BlocLecture) string {
	var parties []string
	for _, bloc := range blocs {
		switch bloc.Type {
		case "titre":
			niveau := bloc.Niveau
			if niveau < 2 {
				niveau = 2
			}
			if niveau > 6 {
				niveau = 6
			}
			parties = append(parties, strings.Repeat("#", niveau)+" "+bloc.Texte)
		case "liste":
			var lignes []string
			for i, e := range bloc.Elements {
				puce := "- "
				if bloc.Numerotee {
					puce = fmt.Sprintf("%d. ", i+1)
				}
				lignes = append(lignes, puce+texteSegments(e))
			}
			parties = append(parties, strings.Join(lignes, "\n"))
		case "citation":
			parties = append(parties, "> "+bloc.Texte)
		case "code":
			parties = append(parties, "```\n"+bloc.Texte+"\n```")
		case "tableau":
			var lignes []string
			for _, ligne := range bloc.Lignes {
				lignes = append(lignes, "| "+strings.Join(ligne, " | ")+" |")
			}
			parties = append(parties, strings.Join(lignes, "\n"))
		case "paragraphe":
			parties = append(parties, bloc.Texte)
		}
	}
	return strings.Join(parties, "\n\n")
}

// CheminCorpusArticle : « Pas intéressé » ou « Retirer du corpus ».
// Rend le chemin à mettre à la corbeille (l'app s'en charge), "" si rien.
func (m *Moteur) CheminCorpusArticle(id string) string {
	article, ok := m.lireCacheLecture(id)
	if !ok {
		// Sorti du petit cache : retrouvé par son adresse.
		connu, present := m.ArticleParID(id)
		if !present {
			return ""
		}
		article = ArticleLecture{URL: connu.URL}
	}
	return m.cheminCorpus(article)
}

// RemettreAuCorpus : « Annuler » après « Pas intéressé ».
func (m *Moteur) RemettreAuCorpus(id string) bool {
	article, ok := m.lireCacheLecture(id)
	if !ok || article.Statut != "complet" {
		return false
	}
	m.enregistrerCorpus(article)
	return true
}

// cheminCorpus : fichier de cet article dans le corpus, "" s'il n'y est pas.
func (m *Moteur) cheminCorpus(article ArticleLecture) string {
	mois := article.OuvertLe
	if mois.IsZero() {
		mois = m.maintenant()
	}
	chemin := filepath.Join(m.dossierCorpusActualites(), mois.Format("2006-01"), nomFichierCorpus(article))
	if _, err := os.Stat(chemin); err != nil {
		// Chercher dans les autres mois (relu un autre mois).
		if moisDossiers, err := os.ReadDir(m.dossierCorpusActualites()); err == nil {
			for _, d := range moisDossiers {
				candidat := filepath.Join(m.dossierCorpusActualites(), d.Name(), nomFichierCorpus(article))
				if _, err := os.Stat(candidat); err == nil {
					return candidat
				}
			}
		}
		return ""
	}
	return chemin
}

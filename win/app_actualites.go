package main

// Lot 17 : actualités — bindings de l'écran et des paramètres vers le
// moteur win/actualites. Le réglage vit côté Go (<données>/actualites/,
// écriture atomique), pas dans parametres.json du pont : le moteur doit
// le lire même pont arrêté, et l'interrupteur coupe le relevé sans
// dépendre de Python.
//
// Coffre verrouillé (motDePasse == "") : ni relevé, ni affichage — tous
// les bindings refusent. Les adresses d'images servies à l'écran sont
// locales à jeton (serveur média) ; aucune adresse distante d'image ne
// part vers le frontend.

import (
	"context"
	"path/filepath"
	"time"

	"marexgen/win/actualites"
)

// actualitesMoteur : moteur créé à la première demande (dossierApp est
// posé par main avant OnStartup).
func (a *App) actualitesMoteur() *actualites.Moteur {
	a.actualitesMu.Lock()
	defer a.actualitesMu.Unlock()
	if a.moteurActualites == nil {
		dossier := filepath.Join(a.dossierApp, "actualites")
		moteur := actualites.NouveauMoteur(dossier, func(nom string, donnees ...any) {
			if a.emetteur != nil {
				a.emetteur.Emit(nom, donnees...)
			}
		})
		moteur.Deverrouille = func() bool {
			a.mu.Lock()
			defer a.mu.Unlock()
			return a.motDePasse != ""
		}
		moteur.FenetreCachee = func() bool {
			return a.fenetre != nil && a.fenetre.estCache()
		}
		a.moteurActualites = moteur
	}
	return a.moteurActualites
}

// demarrerActualites : boucle de relevé, lancée par main à OnStartup
// (pas à la création paresseuse : les tests ne relèvent aucun vrai flux).
func (a *App) demarrerActualites() {
	moteur := a.actualitesMoteur()
	a.actualitesMu.Lock()
	if a.stopActualites != nil {
		a.actualitesMu.Unlock()
		return
	}
	a.stopActualites = make(chan struct{})
	stop := a.stopActualites
	a.actualitesMu.Unlock()
	moteur.Demarrer(stop)
}

func (a *App) arreterActualites() {
	a.actualitesMu.Lock()
	stop := a.stopActualites
	a.stopActualites = nil
	moteur := a.moteurActualites
	a.actualitesMu.Unlock()
	if stop != nil {
		close(stop)
	}
	if moteur != nil {
		// Attend les travaux de fond et écrit l'état différé
		// (lot 17, corrections 6 et 14).
		moteur.Fermer()
	}
}

func (a *App) coffreVerrouille() bool {
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.motDePasse == ""
}

// etatActualitesDTO : état du moteur nettoyé pour l'écran — images et
// logos en adresses locales à jeton, champs internes retirés.
func (a *App) etatActualitesDTO() actualites.Etat {
	etat := a.actualitesMoteur().Etat()
	if etat.Verrouille {
		return etat
	}
	moteur := a.actualitesMoteur()
	for i := range etat.Articles {
		article := &etat.Articles[i]
		if article.ImageFichier != "" {
			if adresse, err := a.serveurMedia().URLActualite(moteur.CheminImage(article.ImageFichier), article.ImageType); err == nil {
				article.Image = adresse
			}
		}
		article.ImagesCandidates = nil
		article.ImageFichier = ""
		article.ImageType = ""
		article.OgEssayee = false
		article.ImageEchec = time.Time{}
		article.PremierVu = time.Time{}
		article.ContenuFlux = ""
	}
	for i := range etat.Sources {
		source := &etat.Sources[i]
		if source.LogoFichier != "" {
			if adresse, err := a.serveurMedia().URLActualite(moteur.CheminImage(source.LogoFichier), source.LogoType); err == nil {
				source.Logo = adresse
			}
		}
		source.ETag = ""
		source.Modifie = ""
		source.Echecs = 0
		source.ProchainEssai = time.Time{}
		source.LogoFichier = ""
		source.LogoType = ""
		source.LogoDate = time.Time{}
		source.LogoEchec = time.Time{}
	}
	if etat.Articles == nil {
		etat.Articles = []actualites.Article{}
	}
	if etat.Sources == nil {
		etat.Sources = []actualites.Source{}
	}
	return etat
}

// ActualitesEtat : photographie pour l'écran (cache disque d'abord, donc
// aussi sans internet) et la pastille de la barre latérale.
func (a *App) ActualitesEtat() actualites.Etat {
	return a.etatActualitesDTO()
}

// ActualitesActualiser : bouton Actualiser (au plus 1 fois par 30 s,
// borné côté moteur). Vrai si un relevé part.
func (a *App) ActualitesActualiser() bool {
	if a.coffreVerrouille() {
		return false
	}
	return a.actualitesMoteur().Actualiser()
}

// ActualitesMarquerVues : ouverture de l'écran, pastille à zéro.
func (a *App) ActualitesMarquerVues() {
	if a.coffreVerrouille() {
		return
	}
	a.actualitesMoteur().MarquerVues()
}

// ActualitesOuvrir : clic sur une carte — article marqué ouvert (titre
// grisé) et ouvert dans le navigateur par OuvrirLien. L'adresse vient du
// moteur, jamais de l'écran.
func (a *App) ActualitesOuvrir(id string) {
	if a.coffreVerrouille() {
		return
	}
	if adresse := a.actualitesMoteur().MarquerOuvert(id); adresse != "" {
		a.OuvrirLien(adresse)
	}
}

// ActualitesMasquer : « Pas intéressé » et son Annuler.
func (a *App) ActualitesMasquer(id string, masque bool) {
	if a.coffreVerrouille() {
		return
	}
	a.actualitesMoteur().Masquer(id, masque)
	if masque {
		// « Pas intéressé » retire aussi du corpus (corbeille).
		if chemin := a.actualitesMoteur().CheminCorpusArticle(id); chemin != "" {
			if versCorbeille(chemin) == nil {
				a.CorpusIndexer()
			}
		}
	} else if a.actualitesMoteur().RemettreAuCorpus(id) {
		a.CorpusIndexer()
	}
}

// ActualitesImage : carte devenue visible sans image — téléchargement
// par Go (candidates du flux, sinon og:image une seule fois), adresse
// locale à jeton en retour, erreur vide si pas d'image.
func (a *App) ActualitesImage(id string) Resultat {
	if a.coffreVerrouille() {
		return Resultat{Erreur: "coffre verrouillé"}
	}
	moteur := a.actualitesMoteur()
	nom, typeImage := moteur.ImageArticle(context.Background(), id)
	if nom == "" {
		return Resultat{}
	}
	adresse, err := a.serveurMedia().URLActualite(moteur.CheminImage(nom), typeImage)
	if err != nil {
		return Resultat{}
	}
	return Resultat{Valeur: adresse}
}

// ── Paramètres > Actualités ─────────────────────────────────────────────────

// ActualitesDefinirActif : interrupteur général.
func (a *App) ActualitesDefinirActif(actif bool) actualites.Etat {
	if !a.coffreVerrouille() {
		a.actualitesMoteur().DefinirActif(actif)
	}
	return a.etatActualitesDTO()
}

// ActualitesSourceActif : case d'une source.
func (a *App) ActualitesSourceActif(id string, actif bool) actualites.Etat {
	if !a.coffreVerrouille() {
		a.actualitesMoteur().DefinirSourceActif(id, actif)
	}
	return a.etatActualitesDTO()
}

// ResultatAjoutSource : état après ajout, ou erreur à afficher.
type ResultatAjoutSource struct {
	Etat   actualites.Etat `json:"etat"`
	Erreur string          `json:"erreur,omitempty"`
}

// ActualitesAjouterSource : adresse + sujet, flux testé avant d'être gardé.
func (a *App) ActualitesAjouterSource(adresse, categorie string) ResultatAjoutSource {
	if a.coffreVerrouille() {
		return ResultatAjoutSource{Etat: a.etatActualitesDTO(), Erreur: "coffre verrouillé"}
	}
	ctx, annuler := context.WithTimeout(context.Background(), 15*time.Second)
	defer annuler()
	if err := a.actualitesMoteur().AjouterSource(ctx, adresse, categorie); err != nil {
		return ResultatAjoutSource{Etat: a.etatActualitesDTO(), Erreur: err.Error()}
	}
	return ResultatAjoutSource{Etat: a.etatActualitesDTO()}
}

// ActualitesRetirerSource : seulement les flux ajoutés à la main.
func (a *App) ActualitesRetirerSource(id string) ResultatAjoutSource {
	if a.coffreVerrouille() {
		return ResultatAjoutSource{Etat: a.etatActualitesDTO(), Erreur: "coffre verrouillé"}
	}
	if err := a.actualitesMoteur().RetirerSource(id); err != nil {
		return ResultatAjoutSource{Etat: a.etatActualitesDTO(), Erreur: err.Error()}
	}
	return ResultatAjoutSource{Etat: a.etatActualitesDTO()}
}

// ResultatImportBlogs : état après import d'une liste de sites.
type ResultatImportBlogs struct {
	Etat     actualites.Etat `json:"etat"`
	Ajoutes  int             `json:"ajoutes"`
	Presents int             `json:"presents"`
	Erreur   string          `json:"erreur,omitempty"`
}

// ActualitesImporterBlogs : contenu d'un fichier OPML choisi à l'écran.
func (a *App) ActualitesImporterBlogs(contenu string) ResultatImportBlogs {
	if a.coffreVerrouille() {
		return ResultatImportBlogs{Etat: a.etatActualitesDTO(), Erreur: "coffre verrouillé"}
	}
	ajoutes, presents, err := a.actualitesMoteur().ImporterOPML(contenu)
	r := ResultatImportBlogs{Ajoutes: ajoutes, Presents: presents}
	if err != nil {
		r.Erreur = err.Error()
	}
	r.Etat = a.etatActualitesDTO()
	return r
}

// ActualitesReinitialiserSources : « Remettre la liste d'origine ».
func (a *App) ActualitesReinitialiserSources() actualites.Etat {
	if !a.coffreVerrouille() {
		a.actualitesMoteur().ReinitialiserSources()
	}
	return a.etatActualitesDTO()
}

// ── Lecture dans l'appli, liens du jour, corpus ─────────────────────────────

// ActualitesLire : clic sur un article — lecture dans la page, blocs
// préparés par Go, image principale en adresse locale.
func (a *App) ActualitesLire(id string) actualites.ArticleLecture {
	if a.coffreVerrouille() {
		return actualites.ArticleLecture{ID: id, Statut: "non-disponible",
			Message: "Ce site ne permet pas la lecture ici.", Blocs: []actualites.BlocLecture{}}
	}
	moteur := a.actualitesMoteur()
	lecture := moteur.LireArticle(context.Background(), id)
	if lecture.ImageFichier != "" {
		if adresse, err := a.serveurMedia().URLActualite(moteur.CheminImage(lecture.ImageFichier), lecture.ImageType); err == nil {
			lecture.Image = adresse
		}
	}
	moteur.RangerLecture(lecture, a.CorpusIndexer)
	a.compteurLiensChange()
	return lecture.DTO()
}

// compteurLiensChange : l'écran relit l'état (nombre de liens à envoyer).
func (a *App) compteurLiensChange() {
	if a.emetteur != nil {
		a.emetteur.Emit("actualites:maj", map[string]any{})
	}
}

// ActualitesOuvrirNavigateur : bouton navigateur (compte dans les
// liens du jour, comme une ouverture).
func (a *App) ActualitesOuvrirNavigateur(id string) {
	if a.coffreVerrouille() {
		return
	}
	if adresse := a.actualitesMoteur().NoterOuvertureNavigateur(id); adresse != "" {
		a.compteurLiensChange()
		a.OuvrirLien(adresse)
	}
}

// ActualitesImageLecture : image d'un bloc devenue visible.
func (a *App) ActualitesImageLecture(idArticle, idImage string) Resultat {
	if a.coffreVerrouille() {
		return Resultat{Erreur: "coffre verrouillé"}
	}
	moteur := a.actualitesMoteur()
	nom, typeImage := moteur.ImageLecture(context.Background(), idArticle, idImage)
	if nom == "" {
		return Resultat{}
	}
	adresse, err := a.serveurMedia().URLActualite(moteur.CheminImage(nom), typeImage)
	if err != nil {
		return Resultat{}
	}
	return Resultat{Valeur: adresse}
}

// ActualitesRetirerCorpus : « Retirer du corpus » — corbeille Windows.
func (a *App) ActualitesRetirerCorpus(id string) Resultat {
	if a.coffreVerrouille() {
		return Resultat{Erreur: "coffre verrouillé"}
	}
	chemin := a.actualitesMoteur().CheminCorpusArticle(id)
	if chemin == "" {
		return Resultat{}
	}
	if err := versCorbeille(chemin); err != nil {
		return Resultat{Erreur: err.Error()}
	}
	a.CorpusIndexer()
	return Resultat{Valeur: "retire"}
}

// ActualitesLiensJours : liste des jours de liens.
func (a *App) ActualitesLiensJours() []actualites.JourLiens {
	if a.coffreVerrouille() {
		return []actualites.JourLiens{}
	}
	jours := a.actualitesMoteur().LiensJours()
	if jours == nil {
		return []actualites.JourLiens{}
	}
	return jours
}

// ActualitesLiensCopie : texte à copier (jour ou "tout", liens ou fiche).
func (a *App) ActualitesLiensCopie(jour, format string) Resultat {
	if a.coffreVerrouille() {
		return Resultat{Erreur: "coffre verrouillé"}
	}
	return Resultat{Valeur: a.actualitesMoteur().CopieLiens(jour, format)}
}

// ActualitesLiensMarquer : marquer envoyé (ou annuler).
func (a *App) ActualitesLiensMarquer(jour string, envoye bool) []actualites.JourLiens {
	if !a.coffreVerrouille() {
		a.actualitesMoteur().MarquerLiensEnvoyes(jour, envoye)
		a.annulerRappelLiensSiRien()
		a.compteurLiensChange()
	}
	return a.ActualitesLiensJours()
}

// ActualitesLiensRetirer : retirer un article de la liste du jour.
func (a *App) ActualitesLiensRetirer(jour, adresse string) []actualites.JourLiens {
	if !a.coffreVerrouille() {
		a.actualitesMoteur().RetirerLien(jour, adresse)
		a.annulerRappelLiensSiRien()
		a.compteurLiensChange()
	}
	return a.ActualitesLiensJours()
}

// ActualitesLiensDossier : ouvrir le dossier des liens.
func (a *App) ActualitesLiensDossier() Resultat {
	if a.coffreVerrouille() {
		return Resultat{Erreur: "coffre verrouillé"}
	}
	return a.OuvrirDossierCorpus(a.actualitesMoteur().DossierLiens())
}

// ActualitesDefinirReglagesLecture : corpus + rappel du soir.
func (a *App) ActualitesDefinirReglagesLecture(garderCorpus, rappelSoir bool, rappelHeure string) actualites.Etat {
	if !a.coffreVerrouille() {
		a.actualitesMoteur().DefinirReglagesLecture(garderCorpus, rappelSoir, rappelHeure)
		a.programmerRappelLiens()
	}
	return a.etatActualitesDTO()
}

// ActualitesRepondreCorpus : réponse unique sur le dossier choisi.
func (a *App) ActualitesRepondreCorpus(accepte bool) actualites.Etat {
	if !a.coffreVerrouille() {
		a.actualitesMoteur().RepondreDemandeCorpus(accepte)
		if accepte {
			a.CorpusIndexer()
		}
		a.compteurLiensChange()
	}
	return a.etatActualitesDTO()
}

// ── Traduction (clic seulement, modèle de SAM, hors conversation) ────────────

// texteBlocLecture : texte traduisible d'un bloc ("" = rien à traduire :
// code et images restent tels quels).
func texteBlocLecture(b actualites.BlocLecture) string {
	switch b.Type {
	case "titre", "paragraphe", "citation":
		return b.Texte
	case "liste":
		var lignes []string
		for _, e := range b.Elements {
			var t string
			for _, seg := range e {
				t += seg.Texte
			}
			lignes = append(lignes, t)
		}
		return joinLignes(lignes)
	case "tableau":
		var lignes []string
		for _, l := range b.Lignes {
			lignes = append(lignes, joinCellules(l))
		}
		return joinLignes(lignes)
	}
	return ""
}

func joinLignes(lignes []string) string {
	sortie := ""
	for i, l := range lignes {
		if i > 0 {
			sortie += "\n"
		}
		sortie += l
	}
	return sortie
}

func joinCellules(cellules []string) string {
	sortie := ""
	for i, c := range cellules {
		if i > 0 {
			sortie += " | "
		}
		sortie += c
	}
	return sortie
}

func appliquerTraduction(b actualites.BlocLecture, texte string) actualites.BlocLecture {
	switch b.Type {
	case "titre", "paragraphe", "citation":
		b.Texte = texte
		b.Segments = []actualites.SegmentLecture{{Texte: texte}}
	case "liste":
		lignes := splitLignes(texte)
		if len(lignes) == len(b.Elements) {
			b.Elements = make([][]actualites.SegmentLecture, len(lignes))
			for i := range b.Elements {
				b.Elements[i] = []actualites.SegmentLecture{{Texte: lignes[i]}}
			}
		} else {
			b.Elements = [][]actualites.SegmentLecture{{{Texte: texte}}}
		}
	case "tableau":
		lignes := splitLignes(texte)
		if len(lignes) == len(b.Lignes) {
			b.Lignes = append([][]string{}, b.Lignes...)
			for i := range b.Lignes {
				cellules := splitCellules(lignes[i])
				if len(cellules) == len(b.Lignes[i]) {
					b.Lignes[i] = cellules
				}
			}
		}
	}
	return b
}

func splitLignes(texte string) []string {
	var lignes []string
	debut := 0
	for i := 0; i < len(texte); i++ {
		if texte[i] == '\n' {
			lignes = append(lignes, texte[debut:i])
			debut = i + 1
		}
	}
	return append(lignes, texte[debut:])
}

func splitCellules(ligne string) []string {
	var cellules []string
	debut := 0
	for i := 0; i+2 < len(ligne); i++ {
		if ligne[i:i+3] == " | " {
			cellules = append(cellules, ligne[debut:i])
			debut = i + 3
			i += 2
		}
	}
	return append(cellules, ligne[debut:])
}

// ActualitesTraduire : traduit les blocs par morceaux (avancement émis
// à l'écran), garde le résultat ; déjà traduit = aucun appel. Échec ou
// Arrêter : les morceaux faits sont gardés, l'original reste là.
func (a *App) ActualitesTraduire(id string) actualites.ArticleLecture {
	if refus := a.refusLicence("travail"); refus != "" { // appel modèle
		return actualites.ArticleLecture{ID: id, Statut: "non-disponible",
			Message: refus, Blocs: []actualites.BlocLecture{}}
	}
	if a.coffreVerrouille() {
		return actualites.ArticleLecture{ID: id, Statut: "non-disponible",
			Message: "Ce site ne permet pas la lecture ici.", Blocs: []actualites.BlocLecture{}}
	}
	moteur := a.actualitesMoteur()
	article, ok := moteur.LectureEnCache(id)
	if !ok || len(article.Blocs) == 0 {
		return a.ActualitesLire(id)
	}
	reprise := article.TraductionJusqua
	if len(article.Traduction) != len(article.Blocs) {
		reprise = 0
	} else if reprise == 0 {
		return article.DTO()
	}
	stop := make(chan struct{})
	a.traductionsMu.Lock()
	if a.traductionsStop == nil {
		a.traductionsStop = map[string]chan struct{}{}
	}
	a.traductionsStop[id] = stop
	a.traductionsMu.Unlock()
	defer func() {
		a.traductionsMu.Lock()
		delete(a.traductionsStop, id)
		a.traductionsMu.Unlock()
	}()

	// Morceaux d'environ 3 000 caractères de blocs entiers.
	type morceau struct{ debut, fin int }
	var morceaux []morceau
	debut, taille := reprise, 0
	for i, b := range article.Blocs {
		if i < reprise {
			continue
		}
		taille += len(texteBlocLecture(b))
		if taille >= 3000 && i+1 < len(article.Blocs) {
			morceaux = append(morceaux, morceau{debut, i + 1})
			debut, taille = i+1, 0
		}
	}
	morceaux = append(morceaux, morceau{debut, len(article.Blocs)})

	traduction := append([]actualites.BlocLecture{}, article.Blocs...)
	if reprise > 0 {
		traduction = append([]actualites.BlocLecture{}, article.Traduction...)
	}
	// Arrêt ou échec : ce qui est fait est gardé, la suite reprendra ici.
	faits := reprise
	arreter := func() actualites.ArticleLecture {
		if faits > 0 {
			return moteur.SauverTraduction(id, traduction, faits).DTO()
		}
		return article.DTO()
	}
	for mi, m := range morceaux {
		select {
		case <-stop:
			return arreter()
		default:
		}
		var textes []string
		var indices []int
		for i := m.debut; i < m.fin; i++ {
			if t := texteBlocLecture(article.Blocs[i]); t != "" {
				textes = append(textes, t)
				indices = append(indices, i)
			}
		}
		if len(textes) == 0 {
			continue
		}
		// Séparateur numéroté : le modèle rend les mêmes numéros.
		demande := ""
		for i, t := range textes {
			demande += "[[" + itoa(i+1) + "]]\n" + t + "\n\n"
		}
		rep := a.appelerAvecDelai(map[string]any{
			"name": "traduire_texte", "texte": demande,
		}, 3*time.Minute)
		texteTraduit, _ := rep["traduction"].(string)
		if texteTraduit == "" {
			return arreter()
		}
		parties := decouperNumerote(texteTraduit, len(textes))
		if parties == nil {
			return arreter()
		}
		for i, indice := range indices {
			traduction[indice] = appliquerTraduction(article.Blocs[indice], parties[i])
		}
		faits = m.fin
		if a.emetteur != nil {
			a.emetteur.Emit("actualites:traduction", map[string]any{
				"id": id, "fait": mi + 1, "total": len(morceaux)})
		}
	}
	sauve := moteur.SauverTraduction(id, traduction, 0)
	a.CorpusIndexer()
	return sauve.DTO()
}

// ActualitesTraductionArreter : Arrêter — les morceaux faits restent.
func (a *App) ActualitesTraductionArreter(id string) {
	a.traductionsMu.Lock()
	stop := a.traductionsStop[id]
	a.traductionsMu.Unlock()
	if stop != nil {
		select {
		case <-stop:
		default:
			close(stop)
		}
	}
}

func itoa(n int) string {
	if n == 0 {
		return "0"
	}
	var chiffres []byte
	for n > 0 {
		chiffres = append([]byte{byte('0' + n%10)}, chiffres...)
		n /= 10
	}
	return string(chiffres)
}

// decouperNumerote : "[[1]]\n…\n\n[[2]]\n…" → parties, nil si illisible.
func decouperNumerote(texte string, attendu int) []string {
	parties := make([]string, attendu)
	for i := 0; i < attendu; i++ {
		marqueur := "[[" + itoa(i+1) + "]]"
		debut := indexChaine(texte, marqueur)
		if debut < 0 {
			return nil
		}
		reste := texte[debut+len(marqueur):]
		fin := len(reste)
		if i+1 < attendu {
			suivant := indexChaine(reste, "[["+itoa(i+2)+"]]")
			if suivant < 0 {
				return nil
			}
			fin = suivant
		}
		partie := reste[:fin]
		for len(partie) > 0 && (partie[0] == '\n' || partie[0] == ' ' || partie[0] == '\r') {
			partie = partie[1:]
		}
		for len(partie) > 0 && (partie[len(partie)-1] == '\n' || partie[len(partie)-1] == ' ' || partie[len(partie)-1] == '\r') {
			partie = partie[:len(partie)-1]
		}
		if partie == "" {
			return nil
		}
		parties[i] = partie
	}
	return parties
}

func indexChaine(texte, cherche string) int {
	for i := 0; i+len(cherche) <= len(texte); i++ {
		if texte[i:i+len(cherche)] == cherche {
			return i
		}
	}
	return -1
}

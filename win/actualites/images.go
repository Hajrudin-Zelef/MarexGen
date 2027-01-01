package actualites

// Images des cartes et logos des sites (lot 17, §2 + ajout logo) :
// téléchargés par Go via le même client sûr, type vérifié par le contenu
// (magic bytes — jpeg, png, gif, webp ; pas de SVG ; .ico en plus pour
// les logos), cache disque borné (100 Mo, plus anciennes effacées),
// servis par le serveur local existant avec jeton. L'écran ne charge
// jamais une image directement du site.
//
// og:image : seulement pour une carte visible sans image, une seule
// tentative par article, 2 Mo de page lus au plus.

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"html"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"

	"marexgen/win/socle"
)

// typeImageParContenu : type MIME et extension d'après les magic bytes.
// "" si ce n'est pas une image acceptée (SVG compris : refusé).
func typeImageParContenu(corps []byte, logo bool) (string, string) {
	switch {
	case len(corps) >= 3 && corps[0] == 0xFF && corps[1] == 0xD8 && corps[2] == 0xFF:
		return "image/jpeg", ".jpg"
	case len(corps) >= 8 && bytes.Equal(corps[:8], []byte{0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A}):
		return "image/png", ".png"
	case len(corps) >= 6 && (string(corps[:6]) == "GIF87a" || string(corps[:6]) == "GIF89a"):
		return "image/gif", ".gif"
	case len(corps) >= 12 && string(corps[:4]) == "RIFF" && string(corps[8:12]) == "WEBP":
		return "image/webp", ".webp"
	case logo && len(corps) >= 4 && corps[0] == 0x00 && corps[1] == 0x00 && corps[2] == 0x01 && corps[3] == 0x00:
		return "image/x-icon", ".ico"
	}
	return "", ""
}

// telechargerImage : GET sûr borné + vérification du contenu.
func (m *Moteur) telechargerImage(ctx context.Context, adresse string, maxOctets int64, logo bool) ([]byte, string, string, error) {
	rep, err := m.client.obtenir(ctx, adresse, map[string]string{
		"Accept": "image/jpeg, image/png, image/gif, image/webp, image/x-icon, */*;q=0.5",
	}, maxOctets, false)
	if err != nil {
		return nil, "", "", err
	}
	if rep.Statut != http.StatusOK {
		return nil, "", "", fmt.Errorf("le site répond %d", rep.Statut)
	}
	typeImage, extension := typeImageParContenu(rep.Corps, logo)
	if typeImage == "" {
		return nil, "", "", errors.New("contenu qui n'est pas une image acceptée")
	}
	corps := rep.Corps
	if !logo {
		corps, typeImage, extension = alleger(corps, typeImage, extension)
	}
	return corps, typeImage, extension, nil
}

// ecrireCache : fichier du cache images/ (nom = empreinte de l'adresse),
// écriture atomique, date touchée (LRU), borne 100 Mo appliquée.
func (m *Moteur) ecrireCache(adresse string, corps []byte, extension string) (string, error) {
	somme := sha256.Sum256([]byte(adresse))
	nom := hex.EncodeToString(somme[:16]) + extension
	dossier := filepath.Join(m.dossier, "images")
	if err := os.MkdirAll(dossier, 0o755); err != nil {
		return "", err
	}
	chemin := filepath.Join(dossier, nom)
	tmp, err := os.CreateTemp(dossier, ".tmp-*")
	if err != nil {
		return "", err
	}
	nomTmp := tmp.Name()
	if _, err := tmp.Write(corps); err != nil {
		tmp.Close()
		os.Remove(nomTmp)
		return "", err
	}
	if err := tmp.Close(); err != nil {
		os.Remove(nomTmp)
		return "", err
	}
	if err := os.Rename(nomTmp, chemin); err != nil {
		os.Remove(nomTmp)
		return "", err
	}
	maintenant := m.maintenant()
	_ = os.Chtimes(chemin, maintenant, maintenant)
	m.bornerCache()
	return nom, nil
}

// bornerCache : au-delà de 100 Mo, les images les plus anciennes partent.
func (m *Moteur) bornerCache() {
	dossier := filepath.Join(m.dossier, "images")
	entrees, err := os.ReadDir(dossier)
	if err != nil {
		return
	}
	type fichier struct {
		chemin string
		taille int64
		date   time.Time
	}
	var fichiers []fichier
	var total int64
	for _, entree := range entrees {
		if entree.IsDir() || strings.HasPrefix(entree.Name(), ".tmp-") {
			continue
		}
		info, err := entree.Info()
		if err != nil {
			continue
		}
		fichiers = append(fichiers, fichier{filepath.Join(dossier, entree.Name()), info.Size(), info.ModTime()})
		total += info.Size()
	}
	if total <= cacheImagesMax {
		return
	}
	sort.Slice(fichiers, func(i, j int) bool { return fichiers[i].date.Before(fichiers[j].date) })
	for _, f := range fichiers {
		if total <= cacheImagesMax {
			break
		}
		if os.Remove(f.chemin) == nil {
			total -= f.taille
		}
	}
}

// verrouImage : singleflight par clé (article ou logo) — dix cartes
// visibles du même article ne téléchargent qu'une fois.
func (m *Moteur) verrouImage(cle string) func() {
	for {
		m.mu.Lock()
		if attente, ok := m.imagesEnCours[cle]; ok {
			m.mu.Unlock()
			<-attente
			continue
		}
		fini := make(chan struct{})
		m.imagesEnCours[cle] = fini
		m.mu.Unlock()
		return func() {
			m.mu.Lock()
			delete(m.imagesEnCours, cle)
			m.mu.Unlock()
			close(fini)
		}
	}
}

// ImageArticle : image d'une carte devenue visible. Ordre : cache,
// candidates du flux, puis og:image de la page (une seule tentative).
// Rend le nom du fichier du cache et son type, "" sans image.
func (m *Moteur) ImageArticle(ctx context.Context, id string) (string, string) {
	if m.ferme.Load() || !m.deverrouille() {
		return "", ""
	}
	// Correction v3-1 : lié au contexte du moteur (y compris via le
	// binding ActualitesImage) — Fermer arrête le téléchargement.
	ctx, annuler := m.contexteLie(ctx)
	defer annuler()
	m.debutTravail()
	defer m.finTravail()
	liberer := m.verrouImage("article:" + id)
	defer liberer()

	m.mu.Lock()
	m.charger()
	var article *Article
	for i := range m.etat.Articles {
		if m.etat.Articles[i].ID == id {
			article = &m.etat.Articles[i]
			break
		}
	}
	if article == nil {
		m.mu.Unlock()
		return "", ""
	}
	if article.ImageFichier != "" && m.imageExiste(article.ImageFichier) {
		nom, typeImage := article.ImageFichier, article.ImageType
		m.mu.Unlock()
		maintenant := m.maintenant()
		_ = os.Chtimes(m.CheminImage(nom), maintenant, maintenant)
		return nom, typeImage
	}
	candidates := append([]string{}, article.ImagesCandidates...)
	adresseArticle := article.URL
	ogDejaEssayee := article.OgEssayee
	if !article.ImageEchec.IsZero() && m.maintenant().Sub(article.ImageEchec) < 24*time.Hour {
		m.mu.Unlock()
		return "", ""
	}
	m.mu.Unlock()

	essayer := func(adresse string) (string, string, bool) {
		if ctx.Err() != nil {
			return "", "", false
		}
		ctxImage, annuler := context.WithTimeout(ctx, delaiFlux)
		defer annuler()
		corps, typeImage, extension, err := m.telechargerImage(ctxImage, adresse, tailleImageMax, false)
		if err != nil || ctx.Err() != nil {
			return "", "", false
		}
		nom, err := m.ecrireCache(adresse, corps, extension)
		if err != nil {
			return "", "", false
		}
		return nom, typeImage, true
	}

	nom, typeImage, ok := "", "", false
	for _, candidate := range candidates {
		if nom, typeImage, ok = essayer(candidate); ok {
			break
		}
	}
	if !ok && !ogDejaEssayee && ctx.Err() == nil {
		// Une seule tentative og:image, mémorisée avant l'essai.
		m.mu.Lock()
		m.charger()
		for i := range m.etat.Articles {
			if m.etat.Articles[i].ID == id {
				m.etat.Articles[i].OgEssayee = true
			}
		}
		m.sauverDifferee()
		m.mu.Unlock()
		og := m.ogImage(ctx, adresseArticle)
		if ctx.Err() != nil {
			// Annulation : OgEssayee ne compte pas (v3-1).
			m.mu.Lock()
			m.charger()
			for i := range m.etat.Articles {
				if m.etat.Articles[i].ID == id {
					m.etat.Articles[i].OgEssayee = false
				}
			}
			m.sauverDifferee()
			m.mu.Unlock()
			return "", ""
		}
		if og != "" {
			nom, typeImage, ok = essayer(og)
			if ok {
				// Candidate gardée : si le cache l'efface un jour, on
				// retélécharge l'image, pas la page.
				m.mu.Lock()
				m.charger()
				for i := range m.etat.Articles {
					if m.etat.Articles[i].ID == id && len(m.etat.Articles[i].ImagesCandidates) == 0 {
						m.etat.Articles[i].ImagesCandidates = []string{og}
					}
				}
				m.sauverDifferee()
				m.mu.Unlock()
			}
		}
	}
	if !ok {
		if ctx.Err() != nil {
			return "", "" // annulation : pas d'ImageEchec (v3-1)
		}
		m.mu.Lock()
		m.charger()
		for i := range m.etat.Articles {
			if m.etat.Articles[i].ID == id {
				m.etat.Articles[i].ImageEchec = m.maintenant()
			}
		}
		m.sauverDifferee()
		m.mu.Unlock()
		return "", ""
	}
	if ctx.Err() != nil {
		return "", ""
	}
	m.mu.Lock()
	m.charger()
	for i := range m.etat.Articles {
		if m.etat.Articles[i].ID == id {
			m.etat.Articles[i].ImageFichier = nom
			m.etat.Articles[i].ImageType = typeImage
		}
	}
	m.sauverDifferee()
	m.mu.Unlock()
	return nom, typeImage
}

var (
	reMetaOg1 = regexp.MustCompile(`(?is)<meta[^>]+(?:property|name)\s*=\s*["']og:image(?::url)?["'][^>]*>`)
	reMetaOg2 = regexp.MustCompile(`(?is)<meta[^>]+content\s*=\s*["'][^"']*["'][^>]+(?:property|name)\s*=\s*["']og:image(?::url)?["'][^>]*>`)
	reContent = regexp.MustCompile(`(?is)content\s*=\s*(?:"([^"]+)"|'([^']+)')`)
)

// ogImage : og:image de la page de l'article (2 Mo lus au plus, même
// client sûr). "" si absent ou page injoignable.
func (m *Moteur) ogImage(ctx context.Context, adresseArticle string) string {
	ctxPage, annuler := context.WithTimeout(ctx, delaiFlux)
	defer annuler()
	rep, err := m.client.obtenir(ctxPage, adresseArticle, map[string]string{
		"Accept": "text/html,application/xhtml+xml",
	}, taillePageOgMax, true)
	if err != nil || rep.Statut != http.StatusOK {
		return ""
	}
	page := string(rep.Corps)
	balise := reMetaOg1.FindString(page)
	if balise == "" {
		balise = reMetaOg2.FindString(page)
	}
	if balise == "" {
		return ""
	}
	mContent := reContent.FindStringSubmatch(balise)
	if mContent == nil {
		return ""
	}
	valeur := mContent[1]
	if valeur == "" {
		valeur = mContent[2]
	}
	base, _ := url.Parse(rep.URLFinale)
	adresse := resoudre(base, html.UnescapeString(valeur))
	if adresse == "" || estSVG(adresse) {
		return ""
	}
	return adresse
}

// ── logos des sites ─────────────────────────────────────────────────────────

var reBaliseLink = regexp.MustCompile(`(?is)<link[^>]+>`)
var reAttrHTML = regexp.MustCompile(`(?is)([a-zA-Z-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))`)

// iconesDeclarees : <link rel="…icon…"> d'une page — apple-touch-icon
// d'abord, sinon la plus grande icône déclarée (sizes), sinon "".
func iconesDeclarees(page string, base *url.URL) string {
	type icone struct {
		adresse string
		taille  int
		apple   bool
	}
	var icones []icone
	for _, balise := range reBaliseLink.FindAllString(page, -1) {
		attrs := map[string]string{}
		for _, m := range reAttrHTML.FindAllStringSubmatch(balise, -1) {
			valeur := m[2]
			if valeur == "" {
				valeur = m[3]
			}
			if valeur == "" {
				valeur = m[4]
			}
			attrs[strings.ToLower(m[1])] = html.UnescapeString(valeur)
		}
		rel := strings.ToLower(attrs["rel"])
		if !strings.Contains(rel, "icon") || attrs["href"] == "" {
			continue
		}
		adresse := resoudre(base, attrs["href"])
		if adresse == "" || estSVG(adresse) {
			continue
		}
		taille := 0
		if sizes := strings.Fields(attrs["sizes"]); len(sizes) > 0 {
			if morceaux := strings.Split(strings.ToLower(sizes[0]), "x"); len(morceaux) == 2 {
				taille, _ = strconv.Atoi(morceaux[0])
			}
			if strings.EqualFold(sizes[0], "any") {
				taille = 1 << 20
			}
		}
		icones = append(icones, icone{adresse, taille, strings.Contains(rel, "apple-touch-icon")})
	}
	if len(icones) == 0 {
		return ""
	}
	// apple-touch-icon d'abord (la plus grande), sinon la plus grande.
	sort.SliceStable(icones, func(i, j int) bool {
		if icones[i].apple != icones[j].apple {
			return icones[i].apple
		}
		return icones[i].taille > icones[j].taille
	})
	return icones[0].adresse
}

// logoSource : logo d'une source — page d'accueil du domaine, icônes
// déclarées, sinon /favicon.ico. Jamais de service tiers. Gardé 30
// jours ; échec mémorisé, une tentative par jour. Correction 11 : si
// aucun logo sur le domaine du flux (dwh.lequipe.fr,
// feeds.bbci.co.uk…), essayer le site du dernier article de la
// source, mêmes règles, même tentative par jour.
func (m *Moteur) logoSource(ctx context.Context, source Source) {
	if m.ferme.Load() {
		return
	}
	ctx, annuler := m.contexteLie(ctx)
	defer annuler()
	m.debutTravail()
	defer m.finTravail()
	maintenant := m.maintenant()
	if source.LogoFichier != "" && m.imageExiste(source.LogoFichier) &&
		maintenant.Sub(source.LogoDate) < 30*24*time.Hour {
		return
	}
	if !source.LogoEchec.IsZero() && maintenant.Sub(source.LogoEchec) < 24*time.Hour {
		return
	}
	liberer := m.verrouImage("logo:" + source.ID)
	defer liberer()

	u, err := url.Parse(source.URL)
	if err != nil || u.Host == "" {
		if ctx.Err() == nil {
			m.noterEchecLogo(source.ID)
		}
		return
	}
	accueils := []string{u.Scheme + "://" + u.Host + "/"}
	// Site du dernier article, si son domaine diffère de celui du flux.
	m.mu.Lock()
	m.charger()
	var dernier *Article
	for i := range m.etat.Articles {
		a := &m.etat.Articles[i]
		if a.SourceID == source.ID && (dernier == nil || a.Date.After(dernier.Date)) {
			dernier = a
		}
	}
	adresseDernier := ""
	if dernier != nil {
		adresseDernier = dernier.URL
	}
	m.mu.Unlock()
	if au, err := url.Parse(adresseDernier); err == nil && au.Host != "" &&
		!strings.EqualFold(au.Host, u.Host) {
		accueils = append(accueils, au.Scheme+"://"+au.Host+"/")
	}

	for _, accueil := range accueils {
		if ctx.Err() != nil {
			return // annulation : pas de LogoEchec (v3-1)
		}
		if m.essayerLogoSite(ctx, source, accueil) {
			return
		}
	}
	if ctx.Err() == nil {
		m.noterEchecLogo(source.ID)
	}
}

// essayerLogoSite : icônes déclarées de la page d'accueil, sinon
// /favicon.ico. Vrai si un logo a été gardé.
func (m *Moteur) essayerLogoSite(ctx context.Context, source Source, accueil string) bool {
	candidates := []string{}
	ctxPage, annuler := context.WithTimeout(ctx, delaiFlux)
	rep, err := m.client.obtenir(ctxPage, accueil, map[string]string{
		"Accept": "text/html,application/xhtml+xml",
	}, taillePageOgMax, true)
	annuler()
	if err == nil && rep.Statut == http.StatusOK {
		base, _ := url.Parse(rep.URLFinale)
		if icone := iconesDeclarees(string(rep.Corps), base); icone != "" {
			candidates = append(candidates, icone)
		}
	}
	candidates = append(candidates, accueil+"favicon.ico")

	for _, candidate := range candidates {
		if ctx.Err() != nil {
			return false
		}
		ctxImage, annuler := context.WithTimeout(ctx, delaiFlux)
		corps, typeImage, extension, err := m.telechargerImage(ctxImage, candidate, tailleLogoMax, true)
		annuler()
		if err != nil || ctx.Err() != nil {
			continue
		}
		nom, err := m.ecrireCache("logo:"+source.ID+":"+candidate, corps, extension)
		if err != nil {
			continue
		}
		m.mu.Lock()
		m.charger()
		for i := range m.etat.Sources {
			if m.etat.Sources[i].ID == source.ID {
				m.etat.Sources[i].LogoFichier = nom
				m.etat.Sources[i].LogoType = typeImage
				m.etat.Sources[i].LogoDate = m.maintenant()
				m.etat.Sources[i].LogoEchec = time.Time{}
			}
		}
		m.sauverDifferee()
		m.mu.Unlock()
		return true
	}
	return false
}

func (m *Moteur) noterEchecLogo(id string) {
	m.mu.Lock()
	m.charger()
	for i := range m.etat.Sources {
		if m.etat.Sources[i].ID == id {
			m.etat.Sources[i].LogoEchec = m.maintenant()
		}
	}
	m.sauverDifferee()
	m.mu.Unlock()
}

// lancerPrefetch : préchargement en arrière-plan séparé du relevé
// (correction 5), un seul à la fois — un second demandé pendant le
// premier part juste après, jamais en parallèle.
func (m *Moteur) lancerPrefetch() {
	if m.ferme.Load() {
		return
	}
	m.mu.Lock()
	if m.prefetchEnCours {
		m.prefetchEnAttente = true
		m.mu.Unlock()
		return
	}
	m.prefetchEnCours = true
	m.mu.Unlock()
	m.lancerTravail(func() {
		for {
			m.prefetch()
			m.mu.Lock()
			if !m.prefetchEnAttente {
				m.prefetchEnCours = false
				m.mu.Unlock()
				return
			}
			m.prefetchEnAttente = false
			m.mu.Unlock()
		}
	})
}

// prefetch : après un relevé — images des articles les plus récents et
// logos manquants/expirés, en arrière-plan borné. L'écran reste fluide :
// ce qui n'est pas préchargé se charge quand la carte devient visible.
func (m *Moteur) prefetch() {
	if m.ferme.Load() || !m.deverrouille() {
		return
	}
	m.mu.Lock()
	m.charger()
	if !m.etat.Actif {
		m.mu.Unlock()
		return
	}
	articles := append([]Article{}, m.etat.Articles...)
	sources := append([]Source{}, m.etat.Sources...)
	m.mu.Unlock()

	sort.SliceStable(articles, func(i, j int) bool { return articles[i].Date.After(articles[j].Date) })
	var aCharger []string
	for _, a := range articles {
		if len(aCharger) >= prefetchImages {
			break
		}
		if len(a.ImagesCandidates) > 0 && (a.ImageFichier == "" || !m.imageExiste(a.ImageFichier)) {
			aCharger = append(aCharger, a.ID)
		}
	}
	semaphore := make(chan struct{}, 4)
	var groupe sync.WaitGroup
	for _, id := range aCharger {
		groupe.Add(1)
		go func(id string) {
			defer socle.Rattraper("image d'article")
			defer groupe.Done()
			semaphore <- struct{}{}
			defer func() { <-semaphore }()
			m.ImageArticle(m.ctx, id)
		}(id)
	}
	for _, source := range sources {
		if !source.Actif {
			continue
		}
		groupe.Add(1)
		go func(source Source) {
			defer socle.Rattraper("logo de site")
			defer groupe.Done()
			semaphore <- struct{}{}
			defer func() { <-semaphore }()
			m.logoSource(m.ctx, source)
		}(source)
	}
	groupe.Wait()
	if !m.ferme.Load() {
		m.notifierMaj()
	}
}

package actualites

// Catalogue de l'onglet « Blogs » : sites proposés, rangés par
// catégorie. Seuls les vrais blogs sont allumés au départ ; les autres
// attendent un clic et ne sont jamais relevés d'ici là.

import (
	"bytes"
	"encoding/xml"
	"errors"
	"io"
	"net/url"
	"strings"
	"time"
)

const (
	// SujetBlogs : onglet à part, jamais mêlé à « Tout ».
	SujetBlogs = "blogs"
	// CategorieGeneral : blogs sans catégorie plus précise.
	CategorieGeneral = "general"

	retentionBlogs = 60 * 24 * time.Hour // un blog publie peu
	opmlTailleMax  = 2 << 20
	opmlFluxMax    = 1000
	blogsTotalMax  = 2000
)

// blogsDejaSuivis : blogs présents dans la liste d'origine, montrés aussi
// dans l'onglet « Blogs » (un seul relevé, une seule case).
var blogsDejaSuivis = map[string]bool{"Korben": true, "IT-Connect": true}

func sourcesBlogs() []Source {
	entrees := []struct {
		nom, url, categorie string
		allume              bool
	}{
		{"Be Geek", "https://www.begeek.fr/feed", "tech", false},
		{"Blog du Modérateur", "https://www.blogdumoderateur.com/feed/", "tech", false},
		{"CLUSIF", "https://clusif.fr/feed/", "tech", false},
		{"CNIL", "https://www.cnil.fr/fr/rss.xml", "tech", false},
		{"Comment Ça Marche", "https://www.commentcamarche.net/rss/", "tech", false},
		{"Comptoir du Hardware", "https://www.comptoir-hardware.com/home.xml", "tech", true},
		{"Framablog", "https://framablog.org/feed/", "tech", true},
		{"FrenchWeb", "https://frenchweb.fr/feed", "tech", false},
		{"Geekzone", "https://www.geekzone.fr/feed/", "tech", true},
		{"GinjFo", "https://www.ginjfo.com/actualites/feed", "tech", false},
		{"Global Security Mag", "https://www.globalsecuritymag.fr/spip.php?page=backend", "tech", false},
		{"Génération NT", "https://www.generation-nt.com/export/rss.xml", "tech", false},
		{"Hackable", "https://hackable.fr/rss.xml", "tech", false},
		{"iGeneration", "https://feed.igeneration.fr/igeneration", "tech", false},
		{"Journal du Net", "https://www.journaldunet.com/rss/", "tech", false},
		{"Le Blog du Hacker", "https://www.leblogduhacker.fr/feed/", "tech", true},
		{"Le Monde Informatique", "https://www.lemondeinformatique.fr/rss/actualites.xml", "tech", false},
		{"LeMagIT", "https://www.lemagit.fr/rss/ContentSyndication.xml", "tech", false},
		{"LinuxFr.org", "https://linuxfr.org/news.atom", "tech", false},
		{"Mac4Ever", "https://www.mac4ever.com/flux/rss/content/actu", "tech", false},
		{"MacGeneration", "https://rss.macgeneration.com/", "tech", false},
		{"MacPlus", "https://www.macplus.net/feed", "tech", false},
		{"MiniMachines", "https://www.minimachines.net/feed", "tech", true},
		{"Phonandroid", "https://www.phonandroid.com/feed", "tech", false},
		{"Presse-citron", "https://www.presse-citron.net/feed/", "tech", false},
		{"Programmez!", "https://www.programmez.com/rss/rss_actu.php", "tech", false},
		{"Rotek", "https://rotek.fr/feed", "tech", false},
		{"SecurityVibes", "https://www.securityvibes.fr/feed/", "tech", false},
		{"Silicon.fr", "https://www.silicon.fr/feed", "tech", false},
		{"Sécurité Info", "https://www.securiteinfo.com/rss/news.xml", "tech", false},
		{"Tom's Guide", "https://www.tomsguide.fr/feed/", "tech", false},
		{"ZDNet France", "https://www.zdnet.fr/feeds/rss/actualites/", "tech", false},
		{"20 Minutes", "https://www.20minutes.fr/feeds/rss-une.xml", "ia", false},
		{"BFM Business", "https://www.bfmtv.com/rss/economie/", "ia", false},
		{"Brief IA", "https://www.briefia.fr/rss.xml", "ia", false},
		{"Courrier International", "https://www.courrierinternational.com/feed/all/rss.xml", "ia", false},
		{"Euronews en français", "https://fr.euronews.com/rss?level=theme&name=news", "ia", false},
		{"franceinfo - Intelligence artificielle", "https://www.francetvinfo.fr/internet/intelligence-artificielle.rss", "ia", false},
		{"Inria", "https://www.inria.fr/fr/news_events/rss.xml", "ia", false},
		{"L'Express", "https://www.lexpress.fr/rss/alaune.xml", "ia", false},
		{"Le Figaro", "https://www.lefigaro.fr/rss/figaro_actualites.xml", "ia", false},
		{"Le HuffPost", "https://www.huffingtonpost.fr/rss/all_headline.xml", "ia", false},
		{"Le Monde - Intelligence artificielle", "https://www.lemonde.fr/intelligence-artificielle/rss_full.xml", "ia", false},
		{"Le Monde Informatique - Données et IA", "https://www.lemondeinformatique.fr/flux/donnees-ia.xml", "ia", false},
		{"Libération", "https://www.liberation.fr/arc/outboundfeeds/rss/?outputType=xml", "ia", false},
		{"Numerama - Intelligence artificielle", "https://www.numerama.com/tag/intelligence-artificielle/feed/", "ia", false},
		{"Pour la Science", "https://www.pourlascience.fr/rss.xml", "ia", false},
		{"Science & Vie", "https://www.science-et-vie.com/feed", "ia", false},
		{"Slate.fr", "https://www.slate.fr/rss.xml", "ia", false},
		{"Usbek & Rica", "https://usbeketrica.com/fr/rss", "ia", false},
		{"Agence Science-Presse", "https://www.sciencepresse.qc.ca/rss.xml", "sciences", false},
		{"Bon Pote", "https://bonpote.com/feed/", "sciences", true},
		{"Ciel & Espace", "https://www.cieletespace.fr/rss.xml", "sciences", false},
		{"CNES", "https://cnes.fr/rss/actualites", "sciences", false},
		{"Daily Science", "https://dailyscience.be/feed/", "sciences", false},
		{"Les Champs Libres Le Mag", "https://www.leschampslibres.fr/le-mag/a-lire/rss", "sciences", false},
		{"Magazine de l'Acfas", "https://www.acfas.ca/rss/decouvrir.xml", "sciences", false},
		{"Notre-Planète.info", "https://www.notre-planete.info/news/news.xml", "sciences", false},
		{"Novethic", "https://www.novethic.fr/feed", "sciences", false},
		{"Open Science Institut Pasteur", "https://openscience.pasteur.fr/feed/", "sciences", true},
		{"Québec Science", "https://www.quebecscience.qc.ca/feed/", "sciences", false},
		{"Reporterre", "https://reporterre.net/spip.php?page=backend", "sciences", false},
		{"Université de Genève", "https://www.unige.ch/actualites/rss", "sciences", false},
		{"Vert", "https://vert.eco/feed/", "sciences", false},
		{"Afrik-Foot", "https://www.afrik-foot.com/feed", "sport", false},
		{"Clause Foot", "https://clausefoot.com/feed/", "sport", false},
		{"Foot Mercato", "https://www.footmercato.net/flux-rss", "sport", false},
		{"France 3 Régions Sport", "https://france3-regions.franceinfo.fr/sport/rss", "sport", false},
		{"L'Équipe", "https://dwh.lequipe.fr/api/edito/rss?path=/", "sport", false},
		{"Le Figaro Football", "https://www.lefigaro.fr/rss/figaro_football.xml", "sport", false},
		{"Le Monde Sport", "https://www.lemonde.fr/sport/rss_full.xml", "sport", false},
		{"Midi Olympique", "https://www.midi-olympique.fr/rss.xml", "sport", false},
		{"RFI Sports", "https://www.rfi.fr/fr/sports/rss", "sport", false},
		{"RMC Sport", "https://rmcsport.bfmtv.com/rss/fil-sport/", "sport", false},
		{"RTBF Sport", "https://rss.rtbf.be/article/rss/highlight_rtbf_sport.xml?source=internal", "sport", false},
		{"RTS Sport", "https://www.rts.ch/sport/tout-le-sport/?format=rss/news", "sport", false},
		{"Rugbyrama", "https://www.rugbyrama.fr/rss.xml", "sport", false},
		{"Sports.fr", "https://www.sports.fr/feed", "sport", false},
		{"Sud Ouest Sport", "https://www.sudouest.fr/unes/sports/rss.xml", "sport", false},
		{"Turbo.fr", "https://www.turbo.fr/rss/news.xml", "sport", false},
		{"7info", "https://www.7info.ci/tag/cote-d-ivoire/feed/", "ci-afrique", false},
		{"Actualité.cd", "https://actualite.cd/feed", "ci-afrique", false},
		{"Agence Ecofin", "https://www.agenceecofin.com/component/obrss/agence-rss", "ci-afrique", false},
		{"Business News Tunisie", "https://businessnews.com.tn/feed/", "ci-afrique", false},
		{"Fraternité Matin", "https://www.fratmat.info/rss", "ci-afrique", false},
		{"Hespress Français", "https://fr.hespress.com/feed", "ci-afrique", false},
		{"Journal du Cameroun", "https://fr.journalducameroun.com/feed", "ci-afrique", false},
		{"L'Union Gabon", "https://www.union.sonapresse.com/rss.xml", "ci-afrique", false},
		{"Le Patriote", "https://lepatriote.ci/rss/category/actu-politique", "ci-afrique", false},
		{"Médias24", "https://www.medias24.com/rss", "ci-afrique", false},
		{"Pulse Côte d'Ivoire", "https://www.pulse.ci/rss-articles.xml", "ci-afrique", false},
		{"Rwanda News Agency", "https://www.rnanews.com/feed/", "ci-afrique", false},
		{"Sika Finance", "https://www.sikafinance.com/RSS/actualites_bourse_brvm.aspx", "ci-afrique", false},
		{"Socialnetlink", "https://www.socialnetlink.org/feed/", "ci-afrique", false},
		{"TelQuel", "https://telquel.ma/feed", "ci-afrique", false},
		{"TSA Algérie", "https://www.tsa-algerie.com/feed/", "ci-afrique", false},
		{"TV5Monde Afrique", "https://information.tv5monde.com/rsstaxo/all", "ci-afrique", false},
		{"Actu.fr - Monde", "https://actu.fr/monde/rss.xml", "monde-eco", false},
		{"Alternatives Économiques", "https://www.alternatives-economiques.fr/rss.xml", "monde-eco", false},
		{"Basta!", "https://basta.media/spip.php?page=backend", "monde-eco", false},
		{"BFMTV - International", "https://www.bfmtv.com/rss/international/", "monde-eco", false},
		{"Blast", "https://api.blast-info.fr/rss.xml", "monde-eco", false},
		{"Capital", "https://feed.prismamediadigital.com/v1/cap/rss?sources=capital,management,capital-avec-agence-france-presse,capital-avec-aof,capital-avec-reuters,capital-avec-optimaretraite", "monde-eco", false},
		{"CFNews", "https://www.cfnews.net/rss/feed/actualite", "monde-eco", false},
		{"Challenges", "https://feeds.feedburner.com/challenges/Jk2yE9irzqn", "monde-eco", false},
		{"Cryptoast", "https://cryptoast.fr/feed/", "monde-eco", false},
		{"Cryptonaute", "https://cryptonaute.fr/feed/", "monde-eco", false},
		{"Cryptonews FR", "https://fr.cryptonews.com/news/feed/", "monde-eco", false},
		{"Euronews français - Business", "https://fr.euronews.com/rss?level=theme&name=business", "monde-eco", false},
		{"franceinfo", "https://www.franceinfo.fr/titres.rss", "monde-eco", false},
		{"GEO", "https://feed.prismamediadigital.com/v1/geo/rss?limit=20", "monde-eco", false},
		{"Investing.com FR", "https://fr.investing.com/rss/news_285.rss", "monde-eco", false},
		{"Journal du Coin", "https://journalducoin.com/feed/", "monde-eco", false},
		{"L'Humanité", "https://www.humanite.fr/feed", "monde-eco", false},
		{"L'Opinion", "https://www.lopinion.fr/index.rss", "monde-eco", false},
		{"La Croix", "https://www.la-croix.com/feeds/rss/site.xml", "monde-eco", false},
		{"La Dépêche", "https://www.ladepeche.fr/actu/france/rss.xml", "monde-eco", false},
		{"Le Grand Continent", "https://legrandcontinent.eu/fr/feed/", "monde-eco", false},
		{"Le Monde", "https://www.lemonde.fr/rss/une.xml", "monde-eco", false},
		{"Le Monde diplomatique", "https://www.monde-diplomatique.fr/spip.php?page=backend", "monde-eco", false},
		{"Le Nouvel Obs - Monde", "https://www.nouvelobs.com/monde/rss.xml", "monde-eco", false},
		{"Le Parisien - International", "https://feeds.leparisien.fr/leparisien/rss/international", "monde-eco", false},
		{"Marianne", "https://www.marianne.net/rss.xml", "monde-eco", false},
		{"Mediapart", "https://www.mediapart.fr/articles/feed", "monde-eco", false},
		{"ONU Info", "https://news.un.org/feed/subscribe/fr/news/all/rss.xml", "monde-eco", false},
		{"Ouest-France - Monde", "https://www.ouest-france.fr/rss/monde", "monde-eco", false},
		{"Paris Match", "https://www.parismatch.com/rss.xml", "monde-eco", false},
		{"Que Choisir", "https://www.quechoisir.org/utils/flux", "monde-eco", false},
		{"RFI", "https://www.rfi.fr/fr/rss", "monde-eco", false},
		{"Sud Ouest", "https://www.sudouest.fr/france/rss.xml", "monde-eco", false},
		{"60 Millions de consommateurs", "https://www.60millions-mag.com/feed/", "general", false},
		{"Allociné", "https://www.allocine.fr/rss/news-cine.xml", "general", false},
		{"Arrêt sur images", "https://api.arretsurimages.net/api/public/rss/all-content", "general", false},
		{"Les Jours", "https://lesjours.fr/rss.xml", "general", false},
		{"Ouest-France", "https://www.ouest-france.fr/rss/france", "general", false},
		{"Public Sénat", "https://www.publicsenat.fr/feed", "general", false},
		{"StreetPress", "https://www.streetpress.com/rss.xml", "general", false},
		{"Sénat", "https://www.senat.fr/rss/presse.rss", "general", false},
		{"Télérama", "https://www.telerama.fr/rss/une.xml", "general", false},
	}
	sources := make([]Source, 0, len(entrees))
	for _, e := range entrees {
		sources = append(sources, Source{
			ID: idSource(e.url), Nom: e.nom, URL: e.url, Blog: true,
			Sujet: SujetBlogs, SousSujet: e.categorie, Actif: e.allume,
		})
	}
	return sources
}

type outlineOPML struct {
	Texte   string        `xml:"text,attr"`
	Titre   string        `xml:"title,attr"`
	Flux    string        `xml:"xmlUrl,attr"`
	Enfants []outlineOPML `xml:"outline"`
}

// categorieDepuisTitre : dossier du fichier OPML → catégorie de l'appli.
func categorieDepuisTitre(titre string) string {
	mots := " " + normaliserTitre(titre) + " "
	for _, regle := range []struct {
		mot, categorie string
	}{
		{" ia ", SousIA}, {" intelligence artificielle ", SousIA},
		{" tech", SujetTech}, {" informatique ", SujetTech},
		{" science", SujetSciences}, {" sport", SujetSport},
		{" afrique ", SujetAfrique}, {" ivoire ", SujetAfrique},
		{" monde ", SujetMonde}, {" econom", SujetMonde},
	} {
		if strings.Contains(mots, regle.mot) {
			return regle.categorie
		}
	}
	return CategorieGeneral
}

// ImporterOPML : sites d'une liste exportée, ajoutés éteints (rien n'est
// relevé avant un clic). Rend le nombre ajouté et déjà présent.
func (m *Moteur) ImporterOPML(contenu string) (ajoutes, presents int, err error) {
	if m.ferme.Load() {
		return 0, 0, errors.New("application en cours de fermeture")
	}
	if len(contenu) > opmlTailleMax {
		return 0, 0, errors.New("fichier trop gros")
	}
	var doc struct {
		XMLName  xml.Name      `xml:"opml"`
		Outlines []outlineOPML `xml:"body>outline"`
	}
	decodeur := xml.NewDecoder(bytes.NewReader([]byte(contenu)))
	// L'écran donne déjà du texte UTF-8, quel que soit l'en-tête.
	decodeur.CharsetReader = func(_ string, entree io.Reader) (io.Reader, error) { return entree, nil }
	if decodeur.Decode(&doc) != nil {
		return 0, 0, errors.New("ce fichier n'est pas une liste OPML lisible")
	}
	var trouves []Source
	var marcher func([]outlineOPML, string, int)
	marcher = func(outlines []outlineOPML, categorie string, profondeur int) {
		for _, o := range outlines {
			if len(trouves) >= opmlFluxMax || profondeur > 8 {
				return
			}
			nom := texteBrut(firstNonEmpty(o.Titre, o.Texte), 120)
			adresse := strings.TrimSpace(o.Flux)
			if adresse == "" {
				marcher(o.Enfants, categorieDepuisTitre(nom), profondeur+1)
				continue
			}
			u, erreur := url.Parse(adresse)
			if erreur != nil || u.Host == "" ||
				m.client.validerURL(u, strings.EqualFold(u.Scheme, "http")) != nil {
				continue
			}
			if nom == "" {
				nom = nomDepuisHote(u.Hostname())
			}
			trouves = append(trouves, Source{
				ID: idSource(adresse), Nom: nom, URL: adresse, Blog: true,
				Sujet: SujetBlogs, SousSujet: categorie, Manuel: true,
			})
		}
	}
	marcher(doc.Outlines, CategorieGeneral, 0)
	if len(trouves) == 0 {
		return 0, 0, errors.New("aucun site trouvé dans ce fichier")
	}
	m.mu.Lock()
	m.charger()
	connues := map[string]bool{}
	for _, s := range m.etat.Sources {
		connues[cleURL(s.URL)] = true
	}
	dansFichier := map[string]bool{}
	for _, s := range trouves {
		cle := cleURL(s.URL)
		if dansFichier[cle] {
			continue
		}
		dansFichier[cle] = true
		if connues[cle] {
			presents++
			continue
		}
		if len(m.etat.Sources) >= blogsTotalMax {
			break
		}
		m.etat.Sources = append(m.etat.Sources, s)
		ajoutes++
	}
	if ajoutes > 0 {
		m.sauver()
	}
	m.mu.Unlock()
	if ajoutes > 0 {
		m.notifierMaj()
	}
	return ajoutes, presents, nil
}

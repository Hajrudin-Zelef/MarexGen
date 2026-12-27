// Package actualites (lot 17) : lecteur de flux RSS/Atom intégré à
// MarexGen. Moteur séparé de l'interface : relevé périodique des sources,
// dédoublonnage, rétention, cache disque des images, persistance atomique
// dans <données>/actualites/. Aucun modèle n'est appelé pour afficher les
// nouvelles : tout vient des flux, traité comme une DONNÉE (texte brut,
// HTML retiré, jamais exécuté, jamais mis dans un prompt système).
package actualites

import "time"

// Sujets (onglets de l'écran) et sous-sujets (pastilles de filtre).
const (
	SujetTech     = "tech"
	SujetSciences = "sciences"
	SujetSport    = "sport"
	SujetAfrique  = "ci-afrique"
	SujetMonde    = "monde-eco"
	SujetCopieurs = "copieurs"

	SousIA       = "ia"
	SousSecurite = "securite"
	SousPeople   = "people-tech"
	SousFoot     = "foot"
	SousBasket   = "basket"
	SousEnergies = "energies"
)

// Libelles des sujets et sous-sujets (écran + paramètres).
var Libelles = map[string]string{
	SujetTech:     "Tech",
	SujetSciences: "Sciences et R&D",
	SujetSport:    "Sport",
	SujetAfrique:  "Côte d'Ivoire et Afrique",
	SujetMonde:    "Monde et économie",
	SujetCopieurs: "Copieurs et imprimantes",
	SousIA:        "IA",
	SousSecurite:  "Sécurité",
	SousPeople:    "People tech",
	SousFoot:      "Foot",
	SousBasket:    "Basket",
	SousEnergies:  "Énergies",

	SujetBlogs:       "Blogs",
	CategorieGeneral: "Généraliste",
}

// OrdreSujets : ordre des onglets (sans « Tout », ajouté par l'écran).
var OrdreSujets = []string{SujetTech, SujetSciences, SujetSport, SujetAfrique, SujetMonde, SujetCopieurs}

// sujetDuSous : sujet parent d'un sous-sujet ("" si ce n'en est pas un).
func sujetDuSous(sous string) string {
	switch sous {
	case SousIA, SousSecurite, SousPeople:
		return SujetTech
	case SousFoot, SousBasket:
		return SujetSport
	case SousEnergies:
		return SujetMonde
	}
	return ""
}

// retentionLongue : Sécurité, IA et Copieurs gardent 30 jours (7 sinon).
func retentionLongue(sujet, sous string) bool {
	return sujet == SujetCopieurs || sous == SousSecurite || sous == SousIA
}

// Source : un flux suivi (d'origine ou ajouté à la main).
type Source struct {
	ID        string `json:"id"`
	Nom       string `json:"nom"`
	URL       string `json:"url"`
	Sujet     string `json:"sujet"`
	SousSujet string `json:"sousSujet,omitempty"`
	Manuel    bool   `json:"manuel,omitempty"`
	Blog      bool   `json:"blog,omitempty"` // montrée dans l'onglet « Blogs »
	Actif     bool   `json:"actif"`
	EN        bool   `json:"en,omitempty"` // source en anglais (mention « EN »)
	// Lecteur (lot 17-bis) : "" = flux RSS/Atom ; sinon lecteur spécial
	// (voir lecteurs.go) pour les sources sans RSS.
	Lecteur string `json:"lecteur,omitempty"`

	// delai : délai de relevé propre à la source (0 = délai normal).
	// Interne, jamais persisté ni envoyé à l'écran : reposé depuis la
	// liste d'origine à chaque chargement (charger).
	delai time.Duration

	// État du dernier relevé (persisté, affiché dans les paramètres).
	ETag           string    `json:"etag,omitempty"`
	Modifie        string    `json:"modifie,omitempty"` // Last-Modified brut
	DernierSucces  time.Time `json:"dernierSucces,omitempty"`
	DernierArticle time.Time `json:"dernierArticle,omitempty"`
	Echecs         int       `json:"echecs,omitempty"`
	ProchainEssai  time.Time `json:"prochainEssai,omitempty"`
	EnPanne        bool      `json:"enPanne,omitempty"`
	// RaisonPanne (lot 17-bis) : raison courte du dernier échec
	// (« 403 », « délai dépassé », « adresse refusée »…), affichée à
	// côté de « ne répond pas » ; effacée au premier succès.
	RaisonPanne string `json:"raisonPanne,omitempty"`

	// Logo du site (ajout lot 17) : adresse locale à jeton remplie par
	// l'app ; le moteur ne connaît que le fichier du cache.
	Logo        string    `json:"logo,omitempty"`
	LogoFichier string    `json:"logoFichier,omitempty"`
	LogoType    string    `json:"logoType,omitempty"`
	LogoDate    time.Time `json:"logoDate,omitempty"`  // gardé 30 jours
	LogoEchec   time.Time `json:"logoEchec,omitempty"` // une tentative par jour
}

// Article : une nouvelle prête à afficher. Image (adresse locale à jeton)
// est remplie par l'app au moment de servir l'état ; le moteur ne connaît
// que le fichier du cache (ImageFichier, nom de base dans images/).
type Article struct {
	ID          string    `json:"id"`
	Titre       string    `json:"titre"`
	Description string    `json:"description,omitempty"`
	URL         string    `json:"url"`
	SourceID    string    `json:"sourceId"`
	Source      string    `json:"source"`
	Sujet       string    `json:"sujet"`
	SousSujet   string    `json:"sousSujet,omitempty"`
	Date        time.Time `json:"date"`
	AussiSur    []string  `json:"aussiSur,omitempty"`
	Ouvert      bool      `json:"ouvert,omitempty"`
	EN          bool      `json:"en,omitempty"`
	Auteur      string    `json:"auteur,omitempty"`
	Image       string    `json:"image,omitempty"`

	// Interne (persisté, jamais envoyé tel quel à l'écran : l'app copie
	// l'article et ne garde que les champs ci-dessus + Image locale).
	ImagesCandidates []string  `json:"imagesCandidates,omitempty"`
	ImageFichier     string    `json:"imageFichier,omitempty"`
	ImageType        string    `json:"imageType,omitempty"`
	OgEssayee        bool      `json:"ogEssayee,omitempty"`
	ImageEchec       time.Time `json:"imageEchec,omitempty"` // réessai après 24 h
	PremierVu        time.Time `json:"premierVu,omitempty"`
	// ContenuFlux : article complet donné par le flux (content:encoded),
	// gardé en mémoire seulement (etat.json est réécrit à chaque clic).
	ContenuFlux string `json:"-"`

	// Caches de dédoublonnage (jamais persistés ni envoyés) : mots du
	// titre calculés une seule fois par article (lot 17, correction 3).
	cleCache     string   `json:"-"`
	titreCache   string   `json:"-"`
	motsCache    []string `json:"-"`
	nombresCache string   `json:"-"`
	titreCalcule bool     `json:"-"`
}

// Etat : photographie servie à l'écran (articles triés du plus récent au
// plus ancien, sources désactivées exclues des articles).
type Etat struct {
	Actif           bool             `json:"actif"`
	Articles        []Article        `json:"articles"`
	Sources         []Source         `json:"sources"`
	Nouveautes      int              `json:"nouveautes"`
	DernierReleve   time.Time        `json:"dernierReleve,omitempty"`
	EnCours         bool             `json:"enCours"`
	Verrouille      bool             `json:"verrouille,omitempty"`
	ReglagesLecture *ReglagesLecture `json:"reglagesLecture,omitempty"`
}

// anciennesAdresses : adresses précédentes d'une source d'origine dont
// l'adresse a changé (clé = adresse actuelle). Sert à la migration de
// l'état enregistré : la source garde sa case et son état, l'ancienne
// adresse ne reste pas en double (voir charger, moteur.go).
var anciennesAdresses = map[string][]string{
	"https://www.usine-digitale.fr/arc/outboundfeeds/rss/": {
		"https://www.usine-digitale.fr/rss", // lot 17, remplacée au lot 17-bis
	},
}

// sourcesOrigine : actualités puis catalogue des blogs.
func sourcesOrigine() []Source {
	return append(sourcesActualites(), sourcesBlogs()...)
}

// sourcesActualites : les 57 sources des lots 17 et 17-bis (testées depuis
// la Côte d'Ivoire le 25/12/2026). L'ordre est celui de l'écran des
// paramètres.
func sourcesActualites() []Source {
	type entree struct {
		nom, url, sujet, sous string
		en                    bool
	}
	entrees := []entree{
		// Tech
		{"01net", "https://www.01net.com/feed/", SujetTech, "", false},
		{"Numerama", "https://www.numerama.com/feed/", SujetTech, "", false},
		{"Frandroid", "https://www.frandroid.com/feed", SujetTech, "", false},
		{"Next", "https://next.ink/feed/", SujetTech, "", false},
		{"Les Numériques", "https://www.lesnumeriques.com/rss.xml", SujetTech, "", false},
		{"Siècle Digital", "https://siecledigital.fr/feed/", SujetTech, "", false},
		{"Journal du Geek", "https://www.journaldugeek.com/feed/", SujetTech, "", false},
		{"Developpez.com", "https://www.developpez.com/index/rss", SujetTech, "", false},
		{"Korben", "https://korben.info/feed", SujetTech, "", false},
		{"Clubic", "https://www.clubic.com/feed/rss", SujetTech, "", false},
		{"Tom's Hardware", "https://www.tomshardware.fr/feed/", SujetTech, "", false},
		{"Hardware Cooking", "https://www.hardwarecooking.fr/feed/", SujetTech, "", false},
		// Tech > IA
		{"ActuIA", "https://www.actuia.com/feed/", SujetTech, SousIA, false},
		{"L'Usine Digitale", "https://www.usine-digitale.fr/arc/outboundfeeds/rss/", SujetTech, SousIA, false},
		{"Hugging Face", "https://huggingface.co/blog/feed.xml", SujetTech, SousIA, true},
		// Tech > IA, sans RSS : lecteurs spéciaux (lecteurs.go).
		{"Hugging Face Papers", "https://huggingface.co/api/daily_papers?limit=15", SujetTech, SousIA, true},
		{"Artificial Analysis", "https://artificialanalysis.ai/articles", SujetTech, SousIA, true},
		// Tech > Sécurité
		{"CERT-FR", "https://www.cert.ssi.gouv.fr/feed/", SujetTech, SousSecurite, false},
		{"IT-Connect", "https://www.it-connect.fr/feed/", SujetTech, SousSecurite, false},
		{"ZATAZ", "https://www.zataz.com/feed/", SujetTech, SousSecurite, false},
		{"UnderNews", "https://www.undernews.fr/feed", SujetTech, SousSecurite, false},
		// Tech > People tech
		{"Maddyness", "https://www.maddyness.com/feed/", SujetTech, SousPeople, false},
		// Sciences et R&D
		{"Futura Sciences", "https://www.futura-sciences.com/rss/actualites.xml", SujetSciences, "", false},
		{"Sciences et Avenir", "https://www.sciencesetavenir.fr/rss.xml", SujetSciences, "", false},
		{"Trust My Science", "https://trustmyscience.com/feed/", SujetSciences, "", false},
		{"CNRS Le Journal", "https://lejournal.cnrs.fr/rss", SujetSciences, "", false},
		{"Techno-Science", "https://www.techno-science.net/include/news.xml", SujetSciences, "", false},
		{"The Conversation", "https://theconversation.com/fr/articles.atom", SujetSciences, "", false},
		// Sport > Foot
		{"L'Équipe Foot", "https://dwh.lequipe.fr/api/edito/rss?path=/Football/", SujetSport, SousFoot, false},
		{"RMC Sport Foot", "https://rmcsport.bfmtv.com/rss/football/", SujetSport, SousFoot, false},
		{"So Foot", "https://www.sofoot.com/rss", SujetSport, SousFoot, false},
		// Sport > Basket
		{"L'Équipe Basket", "https://dwh.lequipe.fr/api/edito/rss?path=/Basket/", SujetSport, SousBasket, false},
		{"RMC Sport Basket", "https://rmcsport.bfmtv.com/rss/basket/", SujetSport, SousBasket, false},
		{"Basket USA", "https://www.basketusa.com/feed/", SujetSport, SousBasket, false},
		// Sport
		{"Franceinfo Sport", "https://www.francetvinfo.fr/sports.rss", SujetSport, "", false},
		// Côte d'Ivoire et Afrique
		{"Linfodrome", "https://www.linfodrome.com/rss", SujetAfrique, "", false},
		{"AIP", "https://www.aip.ci/feed/", SujetAfrique, "", false},
		{"Yeclo", "https://www.yeclo.com/feed/", SujetAfrique, "", false},
		{"RFI Afrique", "https://www.rfi.fr/fr/afrique/rss", SujetAfrique, "", false},
		{"France 24 Afrique", "https://www.france24.com/fr/afrique/rss", SujetAfrique, "", false},
		{"Jeune Afrique", "https://www.jeuneafrique.com/feed/", SujetAfrique, "", false},
		{"Financial Afrik", "https://www.financialafrik.com/feed/", SujetAfrique, "", false},
		{"Le Monde Afrique", "https://www.lemonde.fr/afrique/rss_full.xml", SujetAfrique, "", false},
		{"BBC Afrique", "https://feeds.bbci.co.uk/afrique/rss.xml", SujetAfrique, "", false},
		// Monde et économie
		{"France 24", "https://www.france24.com/fr/rss", SujetMonde, "", false},
		{"RFI Monde", "https://www.rfi.fr/fr/monde/rss", SujetMonde, "", false},
		{"Le Monde International", "https://www.lemonde.fr/international/rss_full.xml", SujetMonde, "", false},
		{"Le Monde Économie", "https://www.lemonde.fr/economie/rss_full.xml", SujetMonde, "", false},
		{"France 24 Éco-Tech", "https://www.france24.com/fr/%C3%A9co-tech/rss", SujetMonde, "", false},
		{"La Tribune", "https://www.latribune.fr/feed.xml", SujetMonde, "", false},
		// Monde et économie > Énergies
		{"Révolution Énergétique", "https://www.revolution-energetique.com/feed/", SujetMonde, SousEnergies, false},
		{"Connaissance des Énergies", "https://www.connaissancedesenergies.org/rss.xml", SujetMonde, SousEnergies, false},
		{"pv magazine France", "https://www.pv-magazine.fr/feed/", SujetMonde, SousEnergies, false},
		{"Enerzine", "https://www.enerzine.com/feed", SujetMonde, SousEnergies, false},
		// Copieurs et imprimantes (en anglais)
		{"The Recycler", "https://www.therecycler.com/feed/", SujetCopieurs, "", true},
		{"RTM World", "https://www.rtmworld.com/feed/", SujetCopieurs, "", true},
		{"Tonernews", "https://tonernews.com/feed/", SujetCopieurs, "", true},
	}
	sources := make([]Source, 0, len(entrees))
	for _, e := range entrees {
		source := Source{
			ID: idSource(e.url), Nom: e.nom, URL: e.url,
			Sujet: e.sujet, SousSujet: e.sous, Actif: true, EN: e.en,
			Blog: blogsDejaSuivis[e.nom],
		}
		// Cas particuliers (lot 17-bis) : lecteurs spéciaux et délai
		// allongé. Repérés par le nom, vérifiés par les tests.
		switch e.nom {
		case "Hugging Face Papers":
			source.Lecteur = lecteurHuggingFacePapers
		case "Artificial Analysis":
			source.Lecteur = lecteurArtificialAnalysis
		case "Tonernews":
			// Gros flux lent (1 000 articles, 1,4 Mo) : 25 s au lieu
			// de 10, pour cette source seulement.
			source.delai = 25 * time.Second
		}
		sources = append(sources, source)
	}
	return sources
}

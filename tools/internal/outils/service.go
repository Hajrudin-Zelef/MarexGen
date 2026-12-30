package outils

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"time"
)

// États affichés sur les cartes (mêmes mots côté écran).
const (
	EtatNonInstalle = "non-installe"
	EtatPret        = "pret"
	EtatProbleme    = "probleme"
	EtatARelier     = "a-relier"    // Browse copié, extension pas encore reliée
	EtatDejaPC      = "deja-sur-pc" // déjà présent, on n'y touche pas
	EtatCopie       = "copie"       // copie choisie par la personne
)

// Étapes de progression envoyées à l'écran (événement « progression » :
// {id, pourcent, etape}). PourcentInconnu : la barre ondule sans chiffre,
// jamais de pourcentage inventé. Étape vide : plus rien en cours (échec).
const (
	EtapeTelechargement = "telechargement" // paquet absent ou mise à jour (lot 19-4)
	EtapeVerification   = "verification"   // place libre et empreinte du paquet
	EtapeInstallation   = "installation"   // extraction, ou installateur de Hex
	EtapeControle       = "controle"       // le programme répond
	EtapePret           = "pret"           // terminé, pourcent 100
	PourcentInconnu     = -1
)

// Lanceur lance un programme et attend sa fin. Sa sortie n'est jamais
// journalisée : le code de liaison de Browse ne doit apparaître nulle part.
type Lanceur interface {
	Lancer(chemin string, args ...string) error
}

// Detecteur cherche un outil déjà présent sur le PC (registre, dossiers
// habituels, PATH). Renvoie le chemin du programme, ou false.
type Detecteur interface {
	Chercher(o Outil) (string, bool)
}

// Service : toute la logique d'installation, dépendances injectables.
type Service struct {
	Catalogue  []Outil
	Racine     string // C:\Outils, ou le repli %LOCALAPPDATA%\Programs\Outils
	EtatChemin string // %LOCALAPPDATA%\MarexGen\outils.json
	Paquets    SourcePaquets
	// Lot 19-6 : choix de l'installateur (choix.go). Vide = à côté
	// de l'état partagé, choix-installation.json.
	ChoixChemin string

	// PlaceLibre renvoie les octets libres du disque qui porte dossier.
	PlaceLibre func(dossier string) (uint64, error)
	Lanceur    Lanceur
	Detecteur  Detecteur
	// VerifVersion lance « programme --version » (Browse, ffmpeg).
	// Nil : contrôle d'existence et de taille seulement.
	VerifVersion func(chemin string) error
	// Ouvrir ouvre un programme sans attendre (Hex, au premier usage).
	Ouvrir  func(chemin string, args ...string) error
	Journal func(ligne string)
	// Progression : étape en cours et pourcentage réel (0 à 100), ou
	// PourcentInconnu quand il n'est pas mesurable (installateur de Hex,
	// contrôle du programme).
	Progression func(id string, pourcent int, etape string)
	Maintenant  func() time.Time
	// Lot 19-3 : licence. RefusLicence rend le message de refus
	// ("" = permis), relu à chaque installation — dès que la licence
	// arrive de MarexGen, Tools la voit sans être relancé.
	RefusLicence func() string

	// Lot 19-4 : mises à jour (maj.go). AdresseMAJ vide = constante
	// de production ; ClientHTTP nil = client par défaut ;
	// ClePubliqueMAJ = même clé que les licences ;
	// DossierTelechargements vide = à côté de l'état.
	AdresseMAJ             string
	ClientHTTP             *http.Client
	ClePubliqueMAJ         []byte
	DossierTelechargements string
	manifesteMu            sync.Mutex
	manifeste              *ManifesteMAJ

	etatMu sync.Mutex // une seule écriture de l'état à la fois
}

func (s *Service) journal(format string, args ...any) {
	if s.Journal != nil {
		s.Journal(fmt.Sprintf(format, args...))
	}
}

func (s *Service) progression(id string, pourcent int, etape string) {
	if s.Progression != nil {
		s.Progression(id, pourcent, etape)
	}
}

func (s *Service) maintenant() time.Time {
	if s.Maintenant != nil {
		return s.Maintenant()
	}
	return time.Now()
}

// VueOutil : ce que l'écran affiche pour un outil.
type VueOutil struct {
	ID          string `json:"id"`
	Nom         string `json:"nom"`
	Usage       string `json:"usage"`
	Version     string `json:"version"`
	Place       int64  `json:"place"`
	Coche       bool   `json:"coche"`
	Remarque    string `json:"remarque"`
	Etat        string `json:"etat"`
	Raison      string `json:"raison"`  // français simple, si problème
	Chemin      string `json:"chemin"`  // programme, si connu
	Dossier     string `json:"dossier"` // dossier à ouvrir, si connu
	Supprimable bool   `json:"supprimable"`
	// Lot 19-4 (maj.go) : paquet collé présent, mise à jour seule
	// (Hex, Browse), origine et version installée, version publiée
	// du manifeste signé (0/vide si pas encore vérifié ou hors ligne),
	// et mise à jour proposée (installé par Tools, plus récente,
	// jamais Hex/Browse, jamais copie ni déjà-sur-PC).
	PaquetPresent    bool   `json:"paquetPresent"`
	AutoMaj          bool   `json:"autoMaj"`
	Origine          string `json:"origine"`
	VersionInstallee string `json:"versionInstallee"`
	DistantVersion   string `json:"distantVersion"`
	DistantTaille    int64  `json:"distantTaille"`
	MajVersion       string `json:"majVersion"`
	MajTaille        int64  `json:"majTaille"`
}

// Vues renvoie l'état de chaque outil du catalogue, dans l'ordre.
func (s *Service) Vues() []VueOutil {
	etat, err := LireEtat(s.EtatChemin)
	if err != nil {
		s.journal("état illisible, reparti de zéro : %v", err)
	}
	vues := make([]VueOutil, 0, len(s.Catalogue))
	for _, o := range s.Catalogue {
		vues = append(vues, s.vue(o, etat))
	}
	return vues
}

func (s *Service) vue(o Outil, etat Etat) VueOutil {
	v := VueOutil{
		ID: o.ID, Nom: o.Nom, Usage: o.Usage, Version: o.Version,
		Place: o.Place, Coche: o.Coche, Remarque: o.Remarque,
		Etat: EtatNonInstalle,
	}
	v.AutoMaj = SeMetAJourSeul(o.ID)
	if s.Paquets != nil {
		if e, ok := s.Paquets.Entree(o.ID); ok {
			v.PaquetPresent = true
			if e.Place > 0 {
				v.Place = e.Place
			}
		}
	}
	if manifeste := s.manifesteRetenu(); manifeste != nil {
		if distant, fichier, ok := manifeste.OutilDistant(o.ID); ok {
			v.DistantVersion = distant.Version
			v.DistantTaille = fichier.Taille
		}
	}
	if entree, ok := etat.Outils[o.ID]; ok && entree.Chemin != "" {
		v.Chemin = entree.Chemin
		v.Dossier = filepath.Dir(entree.Chemin)
		v.Origine = entree.Origine
		v.VersionInstallee = entree.Version
		if programmeValide(entree.Chemin, o.Programme) {
			if entree.Version != "" {
				// Version réellement installée (après une mise à
				// jour, le catalogue embarqué est plus ancien).
				v.Version = entree.Version
			}
			if entree.Origine == OrigineTools && !v.AutoMaj && !entree.ARelier &&
				versionPlusRecente(v.DistantVersion, entree.Version) {
				v.MajVersion = v.DistantVersion
				v.MajTaille = v.DistantTaille
			}
			switch {
			case entree.ARelier:
				v.Etat = EtatARelier
			case entree.Origine == OrigineCopie:
				v.Etat = EtatCopie
			default:
				v.Etat = EtatPret
				if o.ID == "browse" {
					// Relié : la remarque « il reste à le relier » du
					// catalogue n'a plus lieu d'être (défaut du lot 19-2b).
					// L'état vient du disque : ça tient au redémarrage.
					v.Remarque = ""
				}
			}
			v.Supprimable = entree.Origine == OrigineTools && (o.ID == "browse" || s.sousRacine(entree.Chemin))
			return v
		}
		v.Etat = EtatProbleme
		v.Raison = "Je ne trouve plus " + o.Nom + " là où il était. Réinstalle-le, ça prend une minute."
		v.Supprimable = entree.Origine == OrigineTools && (o.ID == "browse" || s.sousRacine(entree.Chemin))
		return v
	}
	if s.Detecteur != nil {
		if chemin, ok := s.Detecteur.Chercher(o); ok && programmeValide(chemin, o.Programme) {
			v.Etat = EtatDejaPC
			// La version et la taille du catalogue sont celles du paquet,
			// pas celles de l'outil présent : on n'affiche ni l'une ni
			// l'autre dans ce cas (défaut du lot 19-2b).
			v.Version = ""
			v.Place = 0
			v.Chemin = chemin
			v.Dossier = filepath.Dir(chemin)
			return v
		}
	}
	return v
}

// programmeValide : chemin absolu, bon nom de programme, fichier non vide.
func programmeValide(chemin, programme string) bool {
	if !filepath.IsAbs(chemin) {
		return false
	}
	if !strings.EqualFold(filepath.Base(chemin), programme) {
		return false
	}
	info, err := os.Stat(chemin)
	return err == nil && !info.IsDir() && info.Size() > 0
}

// sousRacine : le chemin est-il dans le dossier des outils ?
func (s *Service) sousRacine(chemin string) bool {
	rel, err := filepath.Rel(filepath.Clean(s.Racine), filepath.Clean(chemin))
	return err == nil && rel != ".." && !strings.HasPrefix(rel, ".."+string(filepath.Separator))
}

// Resultat d'une installation (ou d'une suppression).
type Resultat struct {
	ID      string `json:"id"`
	OK      bool   `json:"ok"`
	Etat    string `json:"etat"`
	Message string `json:"message"` // français simple, tutoyé
	// Lot 19-4 : seulement pour EtatAConfirmer, la version et la
	// taille signées à montrer avant le téléchargement.
	Version string `json:"version,omitempty"`
	Taille  int64  `json:"taille,omitempty"`
}

// Installer installe (ou met à jour) un outil depuis son paquet collé.
// Ordre imposé par le brief : place libre, empreinte, dossier provisoire,
// renommage, contrôle du programme, état. Un arrêt au milieu ne laisse
// jamais un outil à moitié installé.
func (s *Service) Installer(id string) Resultat {
	// Lot 19-3 : sans licence valable, installer est refusé côté Go,
	// pas seulement caché à l'écran. Licence finie : même refus ;
	// ouvrir le dossier et supprimer restent possibles.
	if s.RefusLicence != nil {
		if refus := s.RefusLicence(); refus != "" {
			s.progression(id, PourcentInconnu, "")
			return Resultat{ID: id, Etat: EtatProbleme, Message: refus}
		}
	}
	resultat := s.installer(id)
	if resultat.Etat == EtatProbleme {
		// Plus rien en cours : l'écran enlève la barre, le message dit le souci.
		s.progression(id, PourcentInconnu, "")
	}
	return resultat
}

func (s *Service) installer(id string) Resultat {
	o, ok := Trouver(s.Catalogue, id)
	if !ok {
		return Resultat{ID: id, Etat: EtatProbleme, Message: "Je ne connais pas cet outil."}
	}
	echec := func(message string, err error) Resultat {
		if err != nil {
			s.journal("%s : %v", o.Nom, err)
		}
		return Resultat{ID: id, Etat: EtatProbleme, Message: message}
	}
	if s.Paquets == nil {
		return echec(o.Nom+" n'est pas dans ce fichier. Utilise « Télécharger et installer » sur sa carte.", nil)
	}
	entree, ok := s.Paquets.Entree(id)
	if !ok {
		return echec(o.Nom+" n'est pas dans ce fichier. Utilise « Télécharger et installer » sur sa carte.", nil)
	}
	return s.installerPaquet(o, s.Paquets, entree, false)
}

// installerPaquet : le pipeline commun au paquet collé et au paquet
// téléchargé (lot 19-4). signee : le paquet vient du manifeste signé,
// son SHA-256 signé est l'ancre ; l'empreinte de l'éditeur du
// catalogue (version embarquée) ne s'applique pas. Sinon, paquet
// collé : l'empreinte source doit être celle du catalogue.
func (s *Service) installerPaquet(o Outil, source SourcePaquets, entree EntreeIndex, signee bool) Resultat {
	id := o.ID
	echec := func(message string, err error) Resultat {
		if err != nil {
			s.journal("%s : %v", o.Nom, err)
		}
		return Resultat{ID: id, Etat: EtatProbleme, Message: message}
	}
	// Vérification : empreinte source, place libre, empreinte du paquet
	// (pourcentage réel pendant sa lecture, mesurée ci-dessous).
	s.progression(id, PourcentInconnu, EtapeVerification)
	// L'empreinte du fichier de l'éditeur doit être celle du catalogue.
	if !signee && entree.SHA256Source != o.SHA256 {
		return echec("Ce fichier ne correspond pas à la liste des outils. Rien n'a été installé.",
			fmt.Errorf("empreinte source %s, catalogue %s", entree.SHA256Source, o.SHA256))
	}
	// 1. Place libre : la taille de l'éditeur plus une marge.
	if s.PlaceLibre != nil {
		libre, err := s.PlaceLibre(s.Racine)
		if err != nil {
			s.journal("%s : place libre inconnue : %v", o.Nom, err)
		} else if besoin := uint64(max(o.Place, entree.Place)) + 100<<20; libre < besoin {
			return echec("Il n'y a pas assez de place sur ce disque pour "+o.Nom+". Libère un peu de place, puis réessaie.",
				fmt.Errorf("libre %d, besoin %d", libre, besoin))
		}
	}
	// 2. Empreinte du paquet, avant toute écriture.
	if err := verifierPaquetSuivi(source, entree, s.suivre(o, entree, EtapeVerification)); err != nil {
		return echec("Le paquet de "+o.Nom+" est abîmé. Rien n'a été installé ; demande un nouveau fichier MarexGen-Tools.", err)
	}
	s.journal("%s %s : paquet vérifié (%d octets compressés)", o.Nom, o.Version, entree.Taille)

	switch {
	case o.Installateur:
		return s.installerHex(o, source, entree, signee)
	case o.Dossier == "":
		return s.installerBrowse(o, source, entree)
	}
	return s.installerDossier(o, source, entree)
}

// installerDossier : le cas normal (copie dans C:\Outils\<dossier>).
func (s *Service) installerDossier(o Outil, source SourcePaquets, entree EntreeIndex) Resultat {
	echec := func(message string, err error) Resultat {
		if err != nil {
			s.journal("%s : %v", o.Nom, err)
		}
		return Resultat{ID: o.ID, Etat: EtatProbleme, Message: message}
	}
	if err := os.MkdirAll(s.Racine, 0o755); err != nil {
		return echec("Je n'arrive pas à créer le dossier des outils sur ce PC.", err)
	}
	destination := filepath.Join(s.Racine, o.Dossier)

	// Un dossier inconnu à la place : on n'y touche pas.
	etat, _ := LireEtat(s.EtatChemin)
	ancienne, connue := etat.Outils[o.ID]
	if _, err := os.Stat(destination); err == nil {
		if !connue || ancienne.Origine != OrigineTools || !s.sousRacine(ancienne.Chemin) {
			return echec("Un dossier « "+o.Dossier+" » existe déjà et je ne sais pas d'où il vient. Je n'y touche pas ; renomme-le ou choisis « Utiliser ma copie… ».", nil)
		}
	}

	// 3. Dossier provisoire à côté, puis renommage.
	provisoire, err := os.MkdirTemp(s.Racine, ".provisoire-"+o.ID+"-")
	if err != nil {
		return echec("Je n'arrive pas à préparer l'installation de "+o.Nom+".", err)
	}
	defer os.RemoveAll(provisoire) // sans effet après le renommage réussi

	if err := ExtrairePaquet(source, entree, provisoire, s.suivre(o, entree, EtapeInstallation)); err != nil {
		return echec("L'installation de "+o.Nom+" s'est arrêtée en route. Rien n'a été gardé ; réessaie.", err)
	}

	// 4. Le programme attendu est là et répond (contrôle sans pourcentage).
	s.progression(o.ID, PourcentInconnu, EtapeControle)
	programme, ok := chercherProgramme(provisoire, o.Programme)
	if !ok {
		return echec("Le paquet de "+o.Nom+" ne contient pas le programme attendu. Rien n'a été installé.", nil)
	}
	if err := s.controlerProgramme(o, programme); err != nil {
		return echec(o.Nom+" est copié mais ne répond pas sur ce PC. Rien n'a été gardé.", err)
	}

	if err := ecrireListe(provisoire); err != nil {
		return echec("L'installation de "+o.Nom+" n'a pas pu se terminer.", err)
	}

	// Réglages gardés lors d'une mise à jour, version simple : les fichiers
	// de l'ancien dossier absents du nouveau sont recopiés (jamais l'inverse).
	if _, err := os.Stat(destination); err == nil {
		if err := recopierAbsents(destination, provisoire, lireListe(destination)); err != nil {
			s.journal("%s : réglages non recopiés : %v", o.Nom, err)
		}
		// Bascule : ancien de côté, nouveau en place, ancien effacé.
		ancien := provisoire + "-ancien"
		if err := renommer(destination, ancien); err != nil {
			return echec(o.Nom+" semble ouvert. Ferme-le, puis réessaie : je ne ferme rien à ta place.", err)
		}
		if err := renommer(provisoire, destination); err != nil {
			renommer(ancien, destination) // on remet l'ancien en place
			return echec("L'installation de "+o.Nom+" n'a pas pu se terminer. L'ancien est toujours là.", err)
		}
		if err := os.RemoveAll(ancien); err != nil {
			s.journal("%s : ancien dossier non effacé (%s) : %v", o.Nom, ancien, err)
		}
	} else if err := renommer(provisoire, destination); err != nil {
		return echec("L'installation de "+o.Nom+" n'a pas pu se terminer.", err)
	}

	rel, _ := filepath.Rel(provisoire, programme)
	cheminFinal := filepath.Join(destination, rel)

	// 5. État.
	if err := s.ecrireEntree(o, cheminFinal, OrigineTools); err != nil {
		return echec(o.Nom+" est installé, mais je n'ai pas pu l'écrire dans la liste. Réessaie.", err)
	}
	s.journal("%s %s installé dans %s", o.Nom, o.Version, destination)
	s.progression(o.ID, 100, EtapePret)

	return Resultat{ID: o.ID, OK: true, Etat: EtatPret, Message: o.Nom + " est prêt."}
}

// installerHex : l'installateur officiel (Inno Setup, sans droits
// administrateur, packaging/windows/hex.iss chez l'éditeur), avec son option
// silencieuse : une barre, aucune question. Hex est ensuite ouvert une
// fois, pour que la personne choisisse sa voix.
func (s *Service) installerHex(o Outil, source SourcePaquets, entree EntreeIndex, signee bool) Resultat {
	echec := func(message string, err error) Resultat {
		if err != nil {
			s.journal("%s : %v", o.Nom, err)
		}
		return Resultat{ID: o.ID, Etat: EtatProbleme, Message: message}
	}
	provisoire, err := os.MkdirTemp("", "marexgen-tools-hex-")
	if err != nil {
		return echec("Je n'arrive pas à préparer l'installation de Hex.", err)
	}
	defer os.RemoveAll(provisoire)
	if err := ExtrairePaquet(source, entree, provisoire, s.suivre(o, entree, EtapeInstallation)); err != nil {
		return echec("Le paquet de Hex est abîmé. Rien n'a été installé.", err)
	}
	installateur, ok := chercherInstallateur(provisoire)
	if !ok {
		return echec("Le paquet de Hex ne contient pas son installateur. Rien n'a été installé.", nil)
	}
	// L'installateur est stocké tel quel : son empreinte est celle du
	// catalogue, sauf paquet téléchargé (ancre : le manifeste signé,
	// l'empreinte du paquet entier a déjà été vérifiée).
	empreinte, err := empreinteFichier(installateur)
	if err != nil || (!signee && empreinte != o.SHA256) {
		return echec("L'installateur de Hex ne correspond pas à l'original. Je ne le lance pas.",
			fmt.Errorf("empreinte %s, catalogue %s", empreinte, o.SHA256))
	}
	s.journal("Hex : installateur vérifié, lancé")
	if s.Lanceur == nil {
		return echec("Je ne peux pas lancer l'installateur de Hex depuis ici.", nil)
	}
	// L'installateur ne dit pas où il en est : barre ondulante, sans chiffre.
	s.progression(o.ID, PourcentInconnu, EtapeInstallation)
	if err := s.Lanceur.Lancer(installateur, "/SILENT", "/SP-", "/NORESTART"); err != nil {
		return echec("L'installateur de Hex ne s'est pas terminé. Réessaie quand tu veux.", err)
	}
	// Hex s'installe à son emplacement normal : on le retrouve (contrôle).
	s.progression(o.ID, PourcentInconnu, EtapeControle)
	if s.Detecteur != nil {
		if chemin, ok := s.Detecteur.Chercher(o); ok && programmeValide(chemin, o.Programme) {
			if err := s.ecrireEntree(o, chemin, OrigineTools); err != nil {
				s.journal("Hex : état non écrit : %v", err)
			}
			s.journal("Hex installé : %s", chemin)
			if s.Ouvrir != nil {
				if err := s.Ouvrir(fenetreHex(chemin), "app"); err != nil {
					s.journal("Hex : ouverture impossible : %v", err)
				}
			}
			s.progression(o.ID, 100, EtapePret)
			return Resultat{ID: o.ID, OK: true, Etat: EtatPret,
				Message: "Hex est prêt. " + o.Remarque}
		}
	}
	return Resultat{ID: o.ID, OK: true, Etat: EtatProbleme,
		Message: "L'installateur de Hex s'est terminé, mais je ne trouve pas Hex. Si tu l'as annulé, réessaie ; sinon, choisis « Utiliser ma copie… »."}
}

// installerBrowse : posé à son emplacement normal (~\.local\bin), le seul
// où il se met à jour seul. Lancé d'ailleurs, il s'y recopierait lui-même
// et laisserait deux exemplaires sur le PC.
func (s *Service) installerBrowse(o Outil, source SourcePaquets, entree EntreeIndex) Resultat {
	echec := func(message string, err error) Resultat {
		if err != nil {
			s.journal("%s : %v", o.Nom, err)
		}
		return Resultat{ID: o.ID, Etat: EtatProbleme, Message: message}
	}
	cible := o.CheminNormal()
	if cible == "" {
		return echec("Je ne sais pas où ranger Browse sur ce PC.", nil)
	}
	if !programmeValide(cible, o.Programme) {
		if err := os.MkdirAll(filepath.Dir(cible), 0o755); err != nil {
			return echec("Je n'arrive pas à créer le dossier de Browse sur ce PC.", err)
		}
		provisoire, err := os.MkdirTemp(filepath.Dir(cible), ".provisoire-browse-")
		if err != nil {
			return echec("Je n'arrive pas à préparer l'installation de Browse.", err)
		}
		defer os.RemoveAll(provisoire)
		if err := ExtrairePaquet(source, entree, provisoire, s.suivre(o, entree, EtapeInstallation)); err != nil {
			return echec("L'installation de Browse s'est arrêtée en route. Rien n'a été gardé ; réessaie.", err)
		}
		s.progression(o.ID, PourcentInconnu, EtapeControle)
		programme, ok := chercherProgramme(provisoire, o.Programme)
		if !ok {
			return echec("Le paquet de Browse ne contient pas le programme attendu. Rien n'a été installé.", nil)
		}
		if err := s.controlerProgramme(o, programme); err != nil {
			return echec("Browse est copié mais ne répond pas sur ce PC. Rien n'a été gardé.", err)
		}
		if err := renommer(programme, cible); err != nil {
			return echec("L'installation de Browse n'a pas pu se terminer.", err)
		}
	}
	if err := s.ecrireEntree(o, cible, OrigineTools); err != nil {
		return echec("Browse est installé, mais je n'ai pas pu l'écrire dans la liste. Réessaie.", err)
	}
	if err := s.marquerARelier(o.ID, true); err != nil {
		s.journal("Browse : liaison à faire non notée : %v", err)
	}
	s.journal("Browse %s installé : %s", o.Version, cible)
	s.progression(o.ID, 100, EtapePret)
	return Resultat{ID: o.ID, OK: true, Etat: EtatARelier,
		Message: "Browse est installé. Il reste à le relier à ton navigateur."}
}

// Relier ouvre la page de l'extension dans le navigateur et attend que la
// personne l'ajoute (3 minutes au plus). La commande officielle rend 0
// seulement quand le navigateur est relié. Sa sortie n'est jamais gardée.
func (s *Service) Relier(id string) bool {
	if s.RefusLicence != nil && s.RefusLicence() != "" {
		return false
	}
	chemin := mustEtat(s).Outils[id].Chemin
	o, ok := Trouver(s.Catalogue, id)
	if !ok || s.Lanceur == nil || !programmeValide(chemin, o.Programme) {
		return false
	}
	if err := s.Lanceur.Lancer(chemin, "install", "--agent", "none", "--no-modify-path", "--wait-seconds", "180"); err != nil {
		s.journal("%s : pas encore relié", o.Nom)
		return false
	}
	s.ConfirmerLiaison(id)
	return true
}

func (s *Service) marquerARelier(id string, oui bool) error {
	s.etatMu.Lock()
	defer s.etatMu.Unlock()
	etat, err := LireEtat(s.EtatChemin)
	if err != nil {
		return err
	}
	entree, ok := etat.Outils[id]
	if !ok || entree.ARelier == oui {
		return nil
	}
	entree.ARelier = oui
	etat.Outils[id] = entree
	return EcrireEtat(s.EtatChemin, etat)
}

// ConfirmerLiaison : le navigateur est relié.
func (s *Service) ConfirmerLiaison(id string) {
	if err := s.marquerARelier(id, false); err != nil {
		s.journal("%s : liaison non notée : %v", id, err)
		return
	}
	s.journal("%s : relié", id)
}

// NoterTools retient où est MarexGen-Tools, pour que MarexGen puisse l'ouvrir.
func (s *Service) NoterTools(chemin string) {
	s.etatMu.Lock()
	defer s.etatMu.Unlock()
	etat, err := LireEtat(s.EtatChemin)
	if err != nil || etat.Tools == chemin {
		return
	}
	etat.Tools = chemin
	if err := EcrireEtat(s.EtatChemin, etat); err != nil {
		s.journal("emplacement de MarexGen-Tools non noté : %v", err)
	}
}

// suivre : progression en pour-cent réel pendant la lecture d'un paquet
// (vérification de l'empreinte, puis extraction), à l'étape donnée.
func (s *Service) suivre(o Outil, entree EntreeIndex, etape string) func(int64) {
	dernier := -1
	return func(lus int64) {
		if s.Progression == nil || entree.Taille <= 0 {
			return
		}
		if pct := int(min(lus*100/entree.Taille, 100)); pct != dernier {
			dernier = pct
			s.Progression(o.ID, pct, etape)
		}
	}
}

// renommer réessaie quelques secondes : un antivirus qui examine un
// programme tout juste écrit bloque souvent le premier renommage.
func renommer(de, vers string) error {
	var err error
	for essai := 0; essai < 12; essai++ {
		if err = os.Rename(de, vers); err == nil || !os.IsPermission(err) || !estWindows() {
			return err
		}
		time.Sleep(500 * time.Millisecond)
	}
	return err
}

// ToutInstaller installe les outils cochés, dans l'ordre du catalogue.
// L'échec d'un outil n'arrête pas les autres.
func (s *Service) ToutInstaller() []Resultat {
	var resultats []Resultat
	for _, o := range s.Catalogue {
		if !o.Coche {
			continue
		}
		vue := s.vue(o, mustEtat(s))
		if vue.Etat == EtatPret || vue.Etat == EtatDejaPC || vue.Etat == EtatCopie {
			resultats = append(resultats, Resultat{ID: o.ID, OK: true, Etat: vue.Etat,
				Message: o.Nom + " est déjà là."})
			continue
		}
		resultats = append(resultats, s.Installer(o.ID))
	}
	return resultats
}

func mustEtat(s *Service) Etat {
	etat, _ := LireEtat(s.EtatChemin)
	return etat
}

// Supprimer n'enlève que ce que MarexGen-Tools a installé lui-même,
// d'après son état, dans le dossier des outils. Jamais un dossier inconnu,
// jamais une copie choisie, jamais un outil déjà sur le PC, jamais Hex
// (installé à son emplacement normal par son propre installateur).
func (s *Service) Supprimer(id string) Resultat {
	o, ok := Trouver(s.Catalogue, id)
	if !ok {
		return Resultat{ID: id, Etat: EtatProbleme, Message: "Je ne connais pas cet outil."}
	}
	echec := func(message string, err error) Resultat {
		if err != nil {
			s.journal("%s : %v", o.Nom, err)
		}
		return Resultat{ID: id, Etat: EtatProbleme, Message: message}
	}
	etat, err := LireEtat(s.EtatChemin)
	if err != nil {
		return echec("Je n'arrive pas à lire la liste des outils. Je ne supprime rien.", err)
	}
	entree, ok := etat.Outils[id]
	if !ok || entree.Origine != OrigineTools {
		return echec("Je n'ai pas installé "+o.Nom+" moi-même, donc je n'y touche pas.", nil)
	}
	if o.ID == "browse" {
		return s.supprimerBrowse(o, entree)
	}
	dossier := filepath.Join(s.Racine, o.Dossier)
	if o.Dossier == "" || !s.sousRacine(entree.Chemin) ||
		!strings.HasPrefix(filepath.Clean(entree.Chemin), filepath.Clean(dossier)+string(filepath.Separator)) {
		return echec(o.Nom+" n'est pas dans le dossier des outils : je le laisse tranquille.", nil)
	}
	// Renommage d'abord : si l'outil est ouvert, ça échoue et rien n'est tué.
	poubelle := dossier + ".a-effacer"
	os.RemoveAll(poubelle) // reste d'une suppression précédente, à nous
	if err := renommer(dossier, poubelle); err != nil {
		if os.IsNotExist(err) {
			// Déjà parti : on nettoie juste la liste.
			delete(etat.Outils, id)
			EcrireEtat(s.EtatChemin, etat)
			return Resultat{ID: id, OK: true, Etat: EtatNonInstalle, Message: o.Nom + " n'était déjà plus là."}
		}
		return echec(o.Nom+" semble ouvert. Ferme-le, puis réessaie : je ne ferme rien à ta place.", err)
	}
	if err := os.RemoveAll(poubelle); err != nil {
		s.journal("%s : dossier renommé mais non effacé (%s) : %v", o.Nom, poubelle, err)
	}
	delete(etat.Outils, id)
	if err := EcrireEtat(s.EtatChemin, etat); err != nil {
		return echec(o.Nom+" est supprimé, mais je n'ai pas pu mettre la liste à jour.", err)
	}
	s.journal("%s supprimé (%s)", o.Nom, dossier)
	return Resultat{ID: id, OK: true, Etat: EtatNonInstalle, Message: o.Nom + " est supprimé."}
}

// supprimerBrowse passe par sa propre commande, qui arrête aussi son relais.
func (s *Service) supprimerBrowse(o Outil, entree EntreeEtat) Resultat {
	if s.Lanceur != nil && programmeValide(entree.Chemin, o.Programme) {
		if err := s.Lanceur.Lancer(entree.Chemin, "uninstall"); err != nil {
			s.journal("Browse : désinstallation incomplète : %v", err)
		}
	}
	if programmeValide(entree.Chemin, o.Programme) {
		return Resultat{ID: o.ID, Etat: EtatProbleme,
			Message: "Browse est encore utilisé. Ferme MarexGen, puis réessaie."}
	}
	etat := mustEtat(s)
	delete(etat.Outils, o.ID)
	if err := EcrireEtat(s.EtatChemin, etat); err != nil {
		s.journal("Browse : liste non mise à jour : %v", err)
	}
	return Resultat{ID: o.ID, OK: true, Etat: EtatNonInstalle,
		Message: "Browse est supprimé. Retire aussi son extension dans ton navigateur."}
}

// fenetreHex : la fenêtre de Hex, à partir de sa commande bin\hex.com.
func fenetreHex(commande string) string {
	base := filepath.Dir(filepath.Dir(commande))
	version, err := os.ReadFile(filepath.Join(base, "current-version"))
	if err == nil {
		fenetre := filepath.Join(base, "versions", filepath.Base(strings.TrimSpace(string(version))), "hex.exe")
		if programmeValide(fenetre, "hex.exe") {
			return fenetre
		}
	}
	return commande
}

// nomListe : les fichiers livrés avec l'outil. Lors d'une mise à jour, tout
// ce qui n'y est pas appartient à la personne (ses réglages) et est gardé.
const nomListe = ".marexgen-tools.txt"

func ecrireListe(dossier string) error {
	var lignes []string
	err := filepath.WalkDir(dossier, func(chemin string, d os.DirEntry, err error) error {
		if err != nil || d.IsDir() {
			return err
		}
		rel, err := filepath.Rel(dossier, chemin)
		lignes = append(lignes, filepath.ToSlash(rel))
		return err
	})
	if err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(dossier, nomListe), []byte(strings.Join(lignes, "\n")), 0o644)
}

func lireListe(dossier string) map[string]bool {
	livres := map[string]bool{nomListe: true}
	brut, _ := os.ReadFile(filepath.Join(dossier, nomListe))
	for _, ligne := range strings.Split(string(brut), "\n") {
		livres[ligne] = true
	}
	return livres
}

// UtiliserCopie enregistre une copie déjà présente, choisie par la
// personne. Vérifiée, jamais déplacée, jamais supprimée par nous.
func (s *Service) UtiliserCopie(id, dossierChoisi string) Resultat {
	if s.RefusLicence != nil {
		if refus := s.RefusLicence(); refus != "" {
			return Resultat{ID: id, Etat: EtatProbleme, Message: refus}
		}
	}
	o, ok := Trouver(s.Catalogue, id)
	if !ok {
		return Resultat{ID: id, Etat: EtatProbleme, Message: "Je ne connais pas cet outil."}
	}
	programme, trouve := chercherProgramme(dossierChoisi, o.Programme)
	if !trouve {
		// La personne a peut-être choisi le programme lui-même.
		if programmeValide(dossierChoisi, o.Programme) {
			programme, trouve = dossierChoisi, true
		}
	}
	if !trouve {
		return Resultat{ID: id, Etat: EtatProbleme,
			Message: "Je ne trouve pas " + o.Nom + " dans ce dossier. Choisis le dossier où il est installé."}
	}
	absolu, err := filepath.Abs(programme)
	if err != nil {
		absolu = programme
	}
	if err := s.controlerProgramme(o, absolu); err != nil {
		s.journal("%s : copie refusée : %v", o.Nom, err)
		return Resultat{ID: id, Etat: EtatProbleme,
			Message: "Cette copie de " + o.Nom + " ne répond pas. Je ne l'enregistre pas."}
	}
	if err := s.ecrireEntree(o, absolu, OrigineCopie); err != nil {
		return Resultat{ID: id, Etat: EtatProbleme, Message: "Je n'ai pas pu écrire la liste des outils."}
	}
	s.journal("%s : copie choisie %s (jamais déplacée)", o.Nom, absolu)
	return Resultat{ID: id, OK: true, Etat: EtatCopie, Message: "C'est noté : MarexGen utilisera ta copie de " + o.Nom + "."}
}

func (s *Service) ecrireEntree(o Outil, chemin, origine string) error {
	s.etatMu.Lock()
	defer s.etatMu.Unlock()
	etat, err := LireEtat(s.EtatChemin)
	if err != nil {
		etat = Etat{Outils: map[string]EntreeEtat{}}
	}
	etat.Outils[o.ID] = EntreeEtat{
		Chemin: chemin, Version: o.Version, Origine: origine,
		Date: s.maintenant().UTC().Format(time.RFC3339),
	}
	return EcrireEtat(s.EtatChemin, etat)
}

// controlerProgramme : existence et taille, plus « --version » pour
// Browse et ffmpeg quand le lanceur de contrôle est fourni.
func (s *Service) controlerProgramme(o Outil, chemin string) error {
	if !programmeValide(chemin, o.Programme) {
		// Dans le dossier provisoire le chemin est absolu aussi ; ce contrôle
		// couvre l'existence, le nom et la taille.
		info, err := os.Stat(chemin)
		if err != nil {
			return err
		}
		if info.IsDir() || info.Size() == 0 {
			return fmt.Errorf("programme vide ou dossier : %s", chemin)
		}
		if !strings.EqualFold(filepath.Base(chemin), o.Programme) {
			return fmt.Errorf("programme inattendu : %s", chemin)
		}
	}
	if (o.ID == "browse" || o.ID == "ffmpeg") && s.VerifVersion != nil {
		return s.VerifVersion(chemin)
	}
	return nil
}

// chercherProgramme cherche le programme dans dossier, au plus près de la
// racine (ffmpeg le range dans bin\, par exemple).
func chercherProgramme(dossier, programme string) (string, bool) {
	var meilleur string
	meilleureProfondeur := 1 << 30
	filepath.WalkDir(dossier, func(chemin string, d os.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		if d.IsDir() {
			return nil
		}
		if strings.EqualFold(d.Name(), programme) {
			rel, err := filepath.Rel(dossier, chemin)
			if err == nil {
				profondeur := strings.Count(rel, string(filepath.Separator))
				if profondeur < meilleureProfondeur {
					meilleureProfondeur = profondeur
					meilleur = chemin
				}
			}
		}
		return nil
	})
	return meilleur, meilleur != ""
}

// chercherInstallateur : le .exe du paquet Hex.
func chercherInstallateur(dossier string) (string, bool) {
	entrees, err := os.ReadDir(dossier)
	if err != nil {
		return "", false
	}
	for _, e := range entrees {
		if !e.IsDir() && strings.HasSuffix(strings.ToLower(e.Name()), ".exe") {
			return filepath.Join(dossier, e.Name()), true
		}
	}
	return "", false
}

func empreinteFichier(chemin string) (string, error) {
	f, err := os.Open(chemin)
	if err != nil {
		return "", err
	}
	defer f.Close()
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return "", err
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

// recopierAbsents recopie dans nouveau les fichiers de ancien qui n'y sont
// pas (réglages gardés lors d'une mise à jour, version simple du lot 19-2).
func recopierAbsents(ancien, nouveau string, livres map[string]bool) error {
	return filepath.WalkDir(ancien, func(chemin string, d os.DirEntry, err error) error {
		if err != nil || d.IsDir() {
			return nil
		}
		rel, err := filepath.Rel(ancien, chemin)
		if err != nil {
			return nil
		}
		if livres[filepath.ToSlash(rel)] {
			return nil // fichier de l'ancienne version, pas un réglage
		}
		cible := filepath.Join(nouveau, rel)
		if _, err := os.Stat(cible); err == nil {
			return nil // présent dans le nouveau : on ne touche pas
		}
		if err := os.MkdirAll(filepath.Dir(cible), 0o755); err != nil {
			return err
		}
		entree, err := os.Open(chemin)
		if err != nil {
			return nil
		}
		defer entree.Close()
		sortie, err := os.Create(cible)
		if err != nil {
			return err
		}
		_, err = io.Copy(sortie, entree)
		if cerr := sortie.Close(); err == nil {
			err = cerr
		}
		return err
	})
}

// ChoisirRacine essaie les dossiers candidats dans l'ordre : le premier
// qu'on peut créer et où l'on peut écrire gagne.
func ChoisirRacine(candidats []string) string {
	for _, candidat := range candidats {
		if candidat == "" {
			continue
		}
		if err := os.MkdirAll(candidat, 0o755); err != nil {
			continue
		}
		temoin := filepath.Join(candidat, ".marexgen-tools-temoin")
		if err := os.WriteFile(temoin, []byte("ok"), 0o644); err != nil {
			continue
		}
		os.Remove(temoin)
		return candidat
	}
	if len(candidats) > 0 {
		return candidats[len(candidats)-1]
	}
	return "Outils"
}

// RacineParDefaut : C:\Outils, sinon %LOCALAPPDATA%\Programs\Outils.
func RacineParDefaut() string {
	if runtime.GOOS == "windows" {
		repli := ""
		if local := os.Getenv("LOCALAPPDATA"); local != "" {
			repli = filepath.Join(local, "Programs", "Outils")
		}
		return ChoisirRacine([]string{`C:\Outils`, repli})
	}
	maison, _ := os.UserHomeDir()
	return ChoisirRacine([]string{filepath.Join(maison, "Outils")})
}

// EtatParDefaut : %LOCALAPPDATA%\MarexGen\outils.json.
func EtatParDefaut() string {
	if local := os.Getenv("LOCALAPPDATA"); local != "" {
		return filepath.Join(local, "MarexGen", "outils.json")
	}
	maison, _ := os.UserHomeDir()
	return filepath.Join(maison, ".local", "share", "MarexGen", "outils.json")
}

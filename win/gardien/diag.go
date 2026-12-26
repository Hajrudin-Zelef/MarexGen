package gardien

// Lot 16E, partie A : orchestration des diagnostics en lecture
// seule. Chaque domaine est lu et analysé séparément : une panne
// dans un diagnostic n'arrête pas les autres. Une lecture ratée, un
// JSON coupé ou vide, un accès refusé : le domaine part en
// « pas pu vérifier », jamais en panne, jamais en « tout va bien ».
//
// Les scripts fixes de lecture sont dans diag_scripts.go, le
// lecteur réel Windows dans diag_source_windows.go. L'analyse ne
// recopie jamais de nom de Wi-Fi, d'adresse IP ou MAC, de titre de
// document imprimé ni de chemin personnel.

import (
	"encoding/json"
	"fmt"
	"hash/fnv"
	"regexp"
	"sort"
	"strings"
	"time"
	"unicode"
)

// libellesDomaines : nom du domaine en français simple, pour les
// « pas pu vérifier ».
var libellesDomaines = map[string]string{
	DomaineWifi:       "Wi-Fi",
	DomaineImprimante: "Imprimantes",
	DomainePilote:     "Pilotes",
	DomaineSon:        "Son",
	DomainePlantage:   "Plantages",
	DomaineMaj:        "Mises à jour Windows",
}

// ordreDomaines : ordre d'affichage à gravité égale.
var ordreDomaines = map[string]int{
	DomaineWifi: 0, DomaineImprimante: 1, DomainePilote: 2,
	DomaineSon: 3, DomainePlantage: 4,
}

// Diagnostiquer : lance les diagnostics demandés (liste vide = tous
// les domaines, pause des mises à jour comprise) et rend les pannes
// trouvées, les domaines pas pu vérifier et la pause des mises à
// jour. Lecture seule : rien n'est changé sur le PC, aucune
// réparation n'est lancée. Un domaine inconnu est dit pas pu
// vérifier, sans arrêter les autres.
func Diagnostiquer(lecteur Lecteur, domaines []string, maintenant time.Time) ResultatDiagnostic {
	if len(domaines) == 0 {
		domaines = []string{DomaineWifi, DomaineImprimante, DomainePilote,
			DomaineSon, DomainePlantage, DomaineMaj}
	}
	resultat := ResultatDiagnostic{Pannes: []Panne{}, Inconnus: []string{}}
	vus := map[string]bool{}
	for _, domaine := range domaines {
		if vus[domaine] {
			continue
		}
		vus[domaine] = true
		libelle, connu := libellesDomaines[domaine]
		if !connu || lecteur == nil {
			nom := libelle
			if nom == "" {
				nom = "Domaine inconnu"
			}
			resultat.Inconnus = append(resultat.Inconnus, nom+" : pas pu vérifier")
			continue
		}
		sortie, err := lireDomaine(lecteur, domaine)
		if err != nil {
			resultat.Inconnus = append(resultat.Inconnus, libelle+" : pas pu vérifier")
			if domaine == DomaineMaj {
				resultat.PauseMaj = PauseMaj{
					Phrase: "Je n'ai pas pu vérifier si les mises à jour Windows sont en pause.",
				}
			}
			continue
		}
		if domaine == DomaineMaj {
			pause, err := analyserPauseMaj(sortie.Principal, maintenant)
			if err != nil {
				resultat.Inconnus = append(resultat.Inconnus, libelle+" : pas pu vérifier")
				resultat.PauseMaj = PauseMaj{
					Phrase: "Je n'ai pas pu vérifier si les mises à jour Windows sont en pause.",
				}
			} else {
				resultat.PauseMaj = pause
			}
			continue
		}
		pannes, partiel, err := analyserDomaine(domaine, sortie, maintenant)
		if err != nil {
			resultat.Inconnus = append(resultat.Inconnus, libelle+" : pas pu vérifier")
			continue
		}
		resultat.Pannes = append(resultat.Pannes, pannes...)
		if partiel {
			// Une partie du domaine n'a pas pu être lue : le dire,
			// même si des pannes ont été trouvées à côté.
			resultat.Inconnus = append(resultat.Inconnus, libelle+" : pas pu vérifier en partie")
		}
	}
	trierPannes(resultat.Pannes)
	return resultat
}

// lireDomaine : une lecture qui panique ou rend du vide est une
// lecture ratée, pas un « tout va bien ».
func lireDomaine(lecteur Lecteur, domaine string) (sortie SortieDomaine, err error) {
	defer func() {
		if r := recover(); r != nil {
			sortie = SortieDomaine{}
			err = fmt.Errorf("lecture %s en échec", domaine)
		}
	}()
	sortie, err = lecteur.Lire(domaine)
	if err == nil && strings.TrimSpace(sortie.Principal) == "" {
		err = fmt.Errorf("lecture %s vide", domaine)
	}
	return sortie, err
}

// analyserDomaine : dispatch vers l'analyse du domaine. partiel =
// une partie de la lecture a échoué (le reste est analysé quand
// même). err = rien n'a pu être lu de façon fiable.
func analyserDomaine(domaine string, sortie SortieDomaine, maintenant time.Time) (pannes []Panne, partiel bool, err error) {
	defer func() {
		if r := recover(); r != nil {
			pannes, partiel = nil, false
			err = fmt.Errorf("analyse %s en échec", domaine)
		}
	}()
	switch domaine {
	case DomaineWifi:
		return analyserWifi(sortie.Principal, maintenant)
	case DomaineImprimante:
		return analyserImprimantesDiag(sortie.Principal, maintenant)
	case DomainePilote:
		return analyserPilotes(sortie.Principal, maintenant)
	case DomaineSon:
		return analyserSon(sortie.Principal, maintenant)
	case DomainePlantage:
		return analyserPlantages(sortie, maintenant)
	}
	return nil, false, fmt.Errorf("domaine inconnu")
}

// trierPannes : plus graves d'abord (rouge, orange, info), puis
// ordre des domaines, puis titre. Tri stable et déterministe.
func trierPannes(pannes []Panne) {
	rangGravite := map[string]int{"rouge": 0, "orange": 1, "info": 2}
	sort.SliceStable(pannes, func(i, j int) bool {
		a, b := pannes[i], pannes[j]
		if rangGravite[a.Gravite] != rangGravite[b.Gravite] {
			return rangGravite[a.Gravite] < rangGravite[b.Gravite]
		}
		if ordreDomaines[a.Domaine] != ordreDomaines[b.Domaine] {
			return ordreDomaines[a.Domaine] < ordreDomaines[b.Domaine]
		}
		return a.Titre < b.Titre
	})
}

// nouvellePanne : construit une panne et attache la réparation du
// catalogue (copie) si reparationID n'est pas vide. Un identifiant
// de réparation inconnu ne donne aucune réparation.
func nouvellePanne(p Panne, reparationID string, cible Cible) Panne {
	p.cible = cible
	if reparationID != "" {
		if r, ok := ReparationParID(reparationID); ok {
			copie := r
			p.Reparation = &copie
		}
	}
	return p
}

// listeJSON : liste PowerShell qui peut arriver en tableau, en objet
// seul (ConvertTo-Json aplatit parfois) ou en null. Même forme que
// listeBrute du lot 16A, réécrite ici car systeme est privé.
type listeJSON[T any] []T

func (l *listeJSON[T]) UnmarshalJSON(brut []byte) error {
	texte := strings.TrimSpace(string(brut))
	if texte == "" || texte == "null" {
		*l = nil
		return nil
	}
	if strings.HasPrefix(texte, "[") {
		var liste []T
		if err := json.Unmarshal(brut, &liste); err != nil {
			return err
		}
		*l = liste
		return nil
	}
	var seul T
	if err := json.Unmarshal(brut, &seul); err != nil {
		return err
	}
	*l = []T{seul}
	return nil
}

// signaturePresente : fait à dire une fois, tant qu'il dure.
const signaturePresente = "present"

var (
	reAdresseIP  = regexp.MustCompile(`\b\d{1,3}(?:\.\d{1,3}){3}\b`)
	reAdresseMAC = regexp.MustCompile(`(?i)\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b`)
	reChemin     = regexp.MustCompile(`(?i)(?:^\\\\|[a-z]:[\\/])`)
)

// textePropre : texte venu du système, nettoyé pour l'écran. Un chemin
// complet ou un partage réseau devient son dernier nom ; une adresse IP
// ou MAC mise dans un nom d'imprimante est masquée. Pour l'écran
// seulement : une cible garde toujours le nom exact de Windows, sinon la
// réparation viserait un nom qui n'existe pas.
func textePropre(s string) string {
	s = texteBorne(s)
	if i := strings.LastIndexAny(s, `\/`); i >= 0 && reChemin.MatchString(s) {
		s = s[i+1:]
	}
	return reAdresseMAC.ReplaceAllString(reAdresseIP.ReplaceAllString(s, "(adresse)"), "(adresse)")
}

// texteBorne : caractères de contrôle retirés, longueur bornée. Sert seul
// aux versions de pilote, qui ressemblent à une adresse (10.0.1.2).
func texteBorne(s string) string {
	s = strings.Map(func(r rune) rune {
		if unicode.IsControl(r) {
			return -1
		}
		return r
	}, s)
	s = strings.TrimSpace(s)
	if r := []rune(s); len(r) > 120 {
		s = string(r[:120]) + "…"
	}
	return s
}

// dateLue : date ISO rendue par les scripts (ToString('o')), lue
// sans dépendre de la langue du PC. Illisible = zéro.
func dateLue(s string) time.Time {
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

var moisFrancais = []string{
	"janvier", "février", "mars", "avril", "mai", "juin",
	"juillet", "août", "septembre", "octobre", "novembre", "décembre",
}

// dateEnFrancais : « 26 décembre 2026 », sans dépendre de la langue
// du PC.
func dateEnFrancais(t time.Time) string {
	if t.IsZero() {
		return "date inconnue"
	}
	return fmt.Sprintf("%d %s %d", t.Day(), moisFrancais[int(t.Month())-1], t.Year())
}

// preuveDatee : preuve + date du relevé, comme le demande le modèle
// (« ce qui a été lu, avec la date »).
func preuveDatee(preuve string, maintenant time.Time) string {
	preuve = strings.TrimSpace(preuve)
	if !strings.HasSuffix(preuve, ".") {
		preuve += "."
	}
	return fmt.Sprintf("%s Relevé le %s à %dh%02d.", preuve,
		dateEnFrancais(maintenant), maintenant.Hour(), maintenant.Minute())
}

// hashCourt : 8 caractères hexadécimaux déterministes, pour un
// identifiant de panne stable sans exposer l'identifiant brut
// d'un appareil ou le nom d'une imprimante.
func hashCourt(valeur string) string {
	h := fnv.New32a()
	_, _ = h.Write([]byte(valeur))
	return fmt.Sprintf("%08x", h.Sum32())
}

// serviceArrete : état de service rendu par PowerShell, en anglais
// (enum) ou en français selon la source. Inconnu = ni démarré ni
// arrêté de façon sûre.
func serviceArrete(etat string) (arrete bool, connu bool) {
	switch strings.ToLower(strings.TrimSpace(etat)) {
	case "running", "en cours", "started", "démarré", "demarre":
		return false, true
	case "stopped", "arrêté", "arrete", "arrêtée", "arretee":
		return true, true
	}
	return false, false
}

// plurielDiag : « 1 appareil », « 3 appareils ».
func plurielDiag(n int, singulier, pluriel string) string {
	if n <= 1 {
		return fmt.Sprintf("%d %s", n, singulier)
	}
	return fmt.Sprintf("%d %s", n, pluriel)
}

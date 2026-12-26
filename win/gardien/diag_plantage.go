package gardien

// Lot 16E, partie A : diagnostic des écrans bleus et noirs, lecture
// seule, journaux Windows seulement :
//   - Système : Microsoft-Windows-WER-SystemErrorReporting 1001
//     (code et paramètres), Kernel-Power 41, EventLog 6008,
//     Display 4101, Microsoft-Windows-WHEA-Logger (matériel) ;
//   - Application : Windows Error Reporting 1001 de type
//     LiveKernelEvent (141, 117… : souvent la carte graphique).
//
// Les événements sont lus par NOM DE CHAMP dans le XML
// (System/Provider, EventID, TimeCreated, EventData/Data Name=…,
// UserData pour Kernel-Power 41), jamais par le texte affiché, qui
// change avec la langue du PC. Aucune réparation automatique :
// seulement des vérifications à faire et la page Windows Update.
// On n'accuse jamais un pilote sans preuve.

import (
	"bytes"
	"encoding/json"
	"encoding/xml"
	"fmt"
	"sort"
	"strconv"
	"strings"
	"time"
)

// plantagesBrut : sortie du script fixe du domaine plantage. Les
// événements arrivent en XML brut, un par chaîne.
type plantagesBrut struct {
	Evenements listeJSON[string] `json:"evenements"`
	Erreur     bool              `json:"erreur"`
	Partiel    bool              `json:"partiel"`
}

// evenementLu : champs utiles d'un événement, lus par nom.
type evenementLu struct {
	Source string
	ID     int
	Niveau int
	Date   time.Time
	Champs map[string]string
	// SansNom : valeurs Data sans attribut Name, dans l'ordre. Selon la
	// version de Windows, « Windows Error Reporting » ne nomme pas ses champs.
	SansNom []string
}

// champ : valeur nommée, sinon valeur à sa position connue.
func (e evenementLu) champ(nom string, position int) string {
	if v, ok := e.Champs[nom]; ok {
		return v
	}
	if position >= 0 && position < len(e.SansNom) {
		return e.SansNom[position]
	}
	return ""
}

// maxEvenementsDiag : boucle bornée, quel que soit ce que rend le script.
const maxEvenementsDiag = 400

// fenetrePlantages : seuls les 30 derniers jours comptent.
const fenetrePlantages = 30 * 24 * time.Hour

func analyserPlantages(sortie SortieDomaine, maintenant time.Time) ([]Panne, bool, error) {
	var brut plantagesBrut
	if err := json.Unmarshal([]byte(sortie.Principal), &brut); err != nil {
		return nil, false, fmt.Errorf("réponse plantages illisible")
	}
	if brut.Erreur {
		return nil, false, fmt.Errorf("lecture des journaux de plantage en échec")
	}

	limite := maintenant.Add(-fenetrePlantages)
	var evenements []evenementLu
	for i, texte := range brut.Evenements {
		if i >= maxEvenementsDiag {
			break
		}
		ev, ok := lireEvenementXML(texte)
		if !ok || ev.Date.IsZero() || ev.Date.Before(limite) || ev.Date.After(maintenant.Add(24*time.Hour)) {
			continue
		}
		evenements = append(evenements, ev)
	}
	sort.SliceStable(evenements, func(i, j int) bool {
		return evenements[i].Date.After(evenements[j].Date)
	})

	var pannes []Panne
	pannes = append(pannes, pannesEcransBleus(evenements, sortie.Minidumps, maintenant)...)
	if panne, ok := panneArretBrutal(evenements, maintenant); ok {
		pannes = append(pannes, panne)
	}
	if panne, ok := panneDisplay4101(evenements, maintenant); ok {
		pannes = append(pannes, panne)
	}
	if panne, ok := panneWhea(evenements, maintenant); ok {
		pannes = append(pannes, panne)
	}
	pannes = append(pannes, pannesLiveKernel(evenements, maintenant)...)
	return pannes, brut.Partiel, nil
}

// lireEvenementXML : lit un événement par nom de champ. System donne
// la source, l'identifiant, le niveau et la date ; EventData/Data
// Name=… et UserData (Kernel-Power 41) donnent les champs nommés.
// Le texte affiché (message localisé) n'est jamais lu.
func lireEvenementXML(texte string) (evenementLu, bool) {
	ev := evenementLu{Champs: map[string]string{}}
	decodeur := xml.NewDecoder(bytes.NewReader([]byte(texte)))
	var pile []string
	var champEnCours string
	var texteEnCours strings.Builder
	dansSystem := false
	for {
		jeton, err := decodeur.Token()
		if err != nil {
			break
		}
		switch t := jeton.(type) {
		case xml.StartElement:
			nom := t.Name.Local
			pile = append(pile, nom)
			if nom == "System" {
				dansSystem = true
			}
			if nom == "Provider" && dansSystem {
				for _, a := range t.Attr {
					if a.Name.Local == "Name" {
						ev.Source = a.Value
					}
				}
			}
			if nom == "TimeCreated" && dansSystem {
				for _, a := range t.Attr {
					if a.Name.Local == "SystemTime" {
						ev.Date = dateLue(a.Value).Local() // écrite en UTC : jour du PC
					}
				}
			}
			// Champ nommé : EventData/Data Name="…" ou élément de
			// UserData/EventXML (ex. BugcheckCode de Kernel-Power 41).
			champEnCours = ""
			if nom == "Data" && contient(pile, "EventData") {
				for _, a := range t.Attr {
					if a.Name.Local == "Name" && a.Value != "" {
						champEnCours = a.Value
					}
				}
				if champEnCours == "" {
					champEnCours = "\x00data"
				}
			} else if contient(pile, "UserData") && nom != "UserData" && nom != "EventXML" {
				champEnCours = nom
			}
			if dansSystem && (nom == "EventID" || nom == "Level") {
				champEnCours = "\x00system:" + nom
			}
			texteEnCours.Reset()
		case xml.CharData:
			if champEnCours != "" {
				texteEnCours.Write([]byte(t))
			}
		case xml.EndElement:
			nom := t.Name.Local
			if champEnCours != "" {
				valeur := strings.TrimSpace(texteEnCours.String())
				switch champEnCours {
				case "\x00system:EventID":
					ev.ID, _ = strconv.Atoi(valeur)
				case "\x00system:Level":
					ev.Niveau, _ = strconv.Atoi(valeur)
				case "\x00data":
					if len(ev.SansNom) < 32 {
						ev.SansNom = append(ev.SansNom, valeur)
					}
				default:
					if _, existe := ev.Champs[champEnCours]; !existe {
						ev.Champs[champEnCours] = valeur
					}
				}
				champEnCours = ""
			}
			if nom == "System" {
				dansSystem = false
			}
			if len(pile) > 0 {
				pile = pile[:len(pile)-1]
			}
		}
	}
	if ev.Source == "" || ev.ID == 0 {
		return evenementLu{}, false
	}
	return ev, true
}

func contient(pile []string, nom string) bool {
	for _, n := range pile {
		if n == nom {
			return true
		}
	}
	return false
}

// codeHexa : code d'écran bleu lu en hexadécimal (« 0x0000009f »,
// « 141 » pour LiveKernelEvent) ou en décimal selon la source.
//
// Windows met souvent tout dans le même champ :
// « 0x0000009f (0x0000000000000003, 0xffff…, …) ». Seul le premier
// morceau est le code.
func codeHexa(valeur string) (uint32, bool) {
	morceaux := strings.Fields(valeur)
	if len(morceaux) == 0 {
		return 0, false
	}
	valeur = morceaux[0]
	if strings.HasPrefix(strings.ToLower(valeur), "0x") {
		n, err := strconv.ParseUint(valeur[2:], 16, 32)
		return uint32(n), err == nil
	}
	n, err := strconv.ParseUint(valeur, 16, 32)
	return uint32(n), err == nil
}

func codeDecimal(valeur string) (uint32, bool) {
	n, err := strconv.ParseUint(strings.TrimSpace(valeur), 10, 32)
	return uint32(n), err == nil
}

// ecranBleuLu : un écran bleu daté, avec son code.
type ecranBleuLu struct {
	code uint32
	date time.Time
}

// memePlantage : un écran bleu laisse deux traces au redémarrage (1001 et
// 41). Même code à moins de 10 minutes = un seul plantage.
const memePlantage = 10 * time.Minute

func ajouterEcranBleu(liste []ecranBleuLu, code uint32, date time.Time) []ecranBleuLu {
	for _, e := range liste {
		if ecart := e.date.Sub(date); e.code == code && ecart < memePlantage && ecart > -memePlantage {
			return liste
		}
	}
	return append(liste, ecranBleuLu{code: code, date: date})
}

// ecransBleusLus : codes lus dans WER-SystemErrorReporting 1001
// (param1, hexadécimal) et Kernel-Power 41 (BugcheckCode, décimal,
// seulement s'il n'est pas 0).
func ecransBleusLus(evenements []evenementLu) []ecranBleuLu {
	var liste []ecranBleuLu
	for _, ev := range evenements {
		switch {
		case ev.Source == "Microsoft-Windows-WER-SystemErrorReporting" && ev.ID == 1001:
			if code, ok := codeHexa(ev.champ("param1", 0)); ok && code != 0 {
				liste = ajouterEcranBleu(liste, code, ev.Date)
			}
		case ev.Source == "Microsoft-Windows-Kernel-Power" && ev.ID == 41:
			if code, ok := codeDecimal(ev.Champs["BugcheckCode"]); ok && code != 0 {
				liste = ajouterEcranBleu(liste, code, ev.Date)
			}
		}
	}
	return liste
}

// pannesEcransBleus : une panne par code distinct (5 au plus),
// preuve = nombre et dernière date, plus ce que disent les fichiers
// de plantage quand ils sont lisibles.
func pannesEcransBleus(evenements []evenementLu, minidumps *InfosMinidumps, maintenant time.Time) []Panne {
	liste := ecransBleusLus(evenements)
	// Fichier de plantage récent sans événement correspondant :
	// l'en-tête donne le code, on le dit avec sa date.
	if minidumps != nil && minidumps.Lisible && minidumps.EnteteLue &&
		minidumps.CodeEcranBleu != 0 && !minidumps.PlusRecent.IsZero() &&
		!minidumps.PlusRecent.Before(maintenant.Add(-fenetrePlantages)) {
		dejaVu := false
		for _, e := range liste {
			if e.code == minidumps.CodeEcranBleu &&
				e.date.Sub(minidumps.PlusRecent) < 24*time.Hour &&
				minidumps.PlusRecent.Sub(e.date) < 24*time.Hour {
				dejaVu = true
			}
		}
		if !dejaVu {
			liste = append(liste, ecranBleuLu{code: minidumps.CodeEcranBleu, date: minidumps.PlusRecent})
		}
	}

	parCode := map[uint32][]time.Time{}
	var ordre []uint32
	for _, e := range liste {
		if _, existe := parCode[e.code]; !existe {
			ordre = append(ordre, e.code)
		}
		parCode[e.code] = append(parCode[e.code], e.date)
	}
	// Codes les plus récents d'abord.
	sort.SliceStable(ordre, func(i, j int) bool {
		return plusRecente(parCode[ordre[i]]).After(plusRecente(parCode[ordre[j]]))
	})

	var pannes []Panne
	for i, code := range ordre {
		if i >= 5 {
			break
		}
		dates := parCode[code]
		derniere := plusRecente(dates)
		nom, causes, verifications, _ := TraduireCodeBleu(code)
		gravite := "orange"
		if maintenant.Sub(derniere) <= 7*24*time.Hour {
			gravite = "rouge"
		}
		preuve := fmt.Sprintf("%s en 30 jours, le dernier le %s (code 0x%X, %s)",
			plurielDiag(len(dates), "écran bleu", "écrans bleus"),
			dateEnFrancais(derniere), code, nom)
		preuve += phraseMinidumps(minidumps)
		pannes = append(pannes, nouvellePanne(Panne{
			ID: fmt.Sprintf("plantage-ecran-bleu-%x", code), signature: signerDate(derniere), fait16B: "sante-ecran-bleu", Domaine: DomainePlantage,
			Gravite:   gravite,
			Titre:     "Écran bleu : " + explicationCodeBleu(code),
			Cause:     "Causes possibles : " + causes,
			Certitude: "probable",
			Preuve:    preuveDatee(preuve, maintenant),
			Solution: "Vérifications à faire : " + verifications +
				" MarexGen ne répare pas les écrans bleus tout seul.",
			PageWindows: "windows-update",
		}, "", Cible{Genre: "plantage"}))
	}

	// Fichiers de plantage récents lisibles, mais ni événement ni
	// en-tête lisible : on dit qu'il y a eu plantage, sans inventer
	// de code.
	if len(pannes) == 0 && minidumps != nil && minidumps.Lisible &&
		minidumps.Nombre > 0 && !minidumps.PlusRecent.IsZero() &&
		!minidumps.PlusRecent.Before(maintenant.Add(-fenetrePlantages)) {
		pannes = append(pannes, nouvellePanne(Panne{
			ID: "plantage-fichiers", signature: signerDate(minidumps.PlusRecent), Domaine: DomainePlantage, Gravite: "orange",
			Titre:     "Des fichiers de plantage récents sont présents",
			Cause:     "Windows a enregistré un plantage récent, mais son code n'a pas pu être lu.",
			Certitude: "probable",
			Preuve: preuveDatee(fmt.Sprintf("%s, le plus récent du %s",
				plurielDiag(minidumps.Nombre, "fichier de plantage", "fichiers de plantage"),
				dateEnFrancais(minidumps.PlusRecent)), maintenant),
			Solution: "Installer les mises à jour Windows et les pilotes proposés par Windows " +
				"Update, tester la mémoire, noter ce que faisait le PC au moment du plantage.",
			PageWindows: "windows-update",
		}, "", Cible{Genre: "plantage"}))
	}
	return pannes
}

// phraseMinidumps : ce qu'on peut dire des fichiers de plantage,
// ajouté à la preuve d'un écran bleu. Dossier illisible = fichiers
// protégés par Windows (cas normal), dit simplement.
func phraseMinidumps(minidumps *InfosMinidumps) string {
	if minidumps == nil {
		return ""
	}
	if !minidumps.Lisible {
		return " ; les fichiers de plantage sont protégés par Windows, je n'ai pas pu les lire"
	}
	if minidumps.Nombre == 0 {
		return " ; aucun fichier de plantage n'a été trouvé"
	}
	return fmt.Sprintf(" ; %s, le plus récent du %s",
		plurielDiag(minidumps.Nombre, "fichier de plantage", "fichiers de plantage"),
		dateEnFrancais(minidumps.PlusRecent))
}

func signerDate(t time.Time) string { return t.UTC().Format(time.RFC3339) }

func plusRecente(dates []time.Time) time.Time {
	var derniere time.Time
	for _, d := range dates {
		if d.After(derniere) {
			derniere = d
		}
	}
	return derniere
}

// panneArretBrutal : Kernel-Power 41 sans code d'écran bleu (coupure,
// bouton, gel), ou EventLog 6008 seul. Un 41 avec code est déjà dit
// comme écran bleu, pas en double.
func panneArretBrutal(evenements []evenementLu, maintenant time.Time) (Panne, bool) {
	var dates41, dates6008 []time.Time
	avecCode := false
	for _, ev := range evenements {
		switch {
		case ev.Source == "Microsoft-Windows-Kernel-Power" && ev.ID == 41:
			if code, ok := codeDecimal(ev.Champs["BugcheckCode"]); ok && code != 0 {
				avecCode = true
			} else {
				dates41 = append(dates41, ev.Date)
			}
		case ev.Source == "EventLog" && ev.ID == 6008:
			dates6008 = append(dates6008, ev.Date)
		}
	}
	if len(dates41) == 0 && (len(dates6008) == 0 || avecCode) {
		return Panne{}, false
	}
	dates := dates41
	if len(dates) == 0 {
		dates = dates6008
	}
	derniere := plusRecente(dates)
	gravite := "orange"
	if len(dates) == 1 && maintenant.Sub(derniere) > 7*24*time.Hour {
		gravite = "info"
	}
	preuve := fmt.Sprintf("%s en 30 jours, le dernier le %s",
		plurielDiag(len(dates), "arrêt brutal sans écran bleu", "arrêts brutaux sans écran bleu"),
		dateEnFrancais(derniere))
	if len(dates41) > 0 && len(dates6008) > 0 {
		preuve += fmt.Sprintf(", confirmé par %s du journal",
			plurielDiag(len(dates6008), "signalement", "signalements"))
	}
	return nouvellePanne(Panne{
		ID: "plantage-arret-brutal", signature: signerDate(derniere), fait16B: "sante-arrets-brutaux", Domaine: DomainePlantage, Gravite: gravite,
		Titre: "Le PC s'est arrêté d'un coup, sans écran bleu",
		Cause: "Causes possibles : coupure de courant, batterie vide, bouton d'alimentation, " +
			"ou PC complètement gelé qu'il a fallu forcer.",
		Certitude: "probable",
		Preuve:    preuveDatee(preuve, maintenant),
		Solution: "Vérifier l'alimentation et la batterie. Si le PC gèle avant l'arrêt, " +
			"installer les mises à jour Windows et vérifier la température.",
		PageWindows: "windows-update",
	}, "", Cible{Genre: "plantage"}), true
}

// panneDisplay4101 : le pilote graphique a cessé de répondre et
// Windows l'a relancé (écran noir bref, puis retour).
func panneDisplay4101(evenements []evenementLu, maintenant time.Time) (Panne, bool) {
	var dates []time.Time
	for _, ev := range evenements {
		if ev.Source == "Display" && ev.ID == 4101 {
			dates = append(dates, ev.Date)
		}
	}
	if len(dates) == 0 {
		return Panne{}, false
	}
	derniere := plusRecente(dates)
	gravite := "info"
	if len(dates) >= 3 || maintenant.Sub(derniere) <= 7*24*time.Hour {
		gravite = "orange"
	}
	return nouvellePanne(Panne{
		ID: "plantage-pilote-graphique", signature: signerDate(derniere), Domaine: DomainePlantage, Gravite: gravite,
		Titre: "L'écran noir bref : le pilote graphique a cessé de répondre",
		Cause: "Windows a relancé le pilote graphique après un blocage. Causes possibles : " +
			"pilote graphique défectueux, carte graphique qui chauffe ou trop chargée.",
		Certitude: "probable",
		Preuve: preuveDatee(fmt.Sprintf("%s en 30 jours, le dernier le %s",
			plurielDiag(len(dates), "blocage du pilote graphique signalé par Windows",
				"blocages du pilote graphique signalés par Windows"),
			dateEnFrancais(derniere)), maintenant),
		Solution: "Mettre le pilote graphique à jour par Windows Update et vérifier la " +
			"température. MarexGen ne répare pas cela tout seul.",
		PageWindows: "windows-update",
	}, "", Cible{Genre: "plantage"}), true
}

// panneWhea : erreurs matérielles signalées par WHEA-Logger.
// Niveau 1 ou 2 (critique/erreur) = orange ; avertissement
// (erreur corrigée par le matériel) = info.
func panneWhea(evenements []evenementLu, maintenant time.Time) (Panne, bool) {
	var dates []time.Time
	grave := false
	for _, ev := range evenements {
		// Niveau 4 = simple information (démarrage du suivi) : pas une erreur.
		if ev.Source == "Microsoft-Windows-WHEA-Logger" && ev.Niveau >= 1 && ev.Niveau <= 3 {
			dates = append(dates, ev.Date)
			if ev.Niveau == 1 || ev.Niveau == 2 {
				grave = true
			}
		}
	}
	if len(dates) == 0 {
		return Panne{}, false
	}
	derniere := plusRecente(dates)
	gravite := "info"
	cause := "Le matériel a signalé des erreurs qu'il a pu corriger (processeur, mémoire ou bus). " +
		"À surveiller : si cela se répète souvent, un composant fatigue."
	if grave {
		gravite = "orange"
		cause = "Le matériel a signalé une erreur grave (processeur, mémoire ou bus). " +
			"Causes possibles : composant défaillant, surchauffe, surcadençage, alimentation instable."
	}
	return nouvellePanne(Panne{
		ID: "plantage-materiel-whea", signature: signerDate(derniere), Domaine: DomainePlantage, Gravite: gravite,
		Titre:     "Le matériel a signalé des erreurs (WHEA)",
		Cause:     cause,
		Certitude: "probable",
		Preuve: preuveDatee(fmt.Sprintf("%s en 30 jours, le dernier le %s",
			plurielDiag(len(dates), "signalement matériel WHEA", "signalements matériels WHEA"),
			dateEnFrancais(derniere)), maintenant),
		Solution: "Vérifier la température et la ventilation, retirer tout surcadençage, " +
			"tester la mémoire. Si cela se répète, faire vérifier le matériel.",
		PageWindows: "windows-update",
	}, "", Cible{Genre: "plantage"}), true
}

// pannesLiveKernel : Windows Error Reporting 1001 de type
// LiveKernelEvent (141, 117…), lus par les champs EventName et P1.
func pannesLiveKernel(evenements []evenementLu, maintenant time.Time) []Panne {
	parCode := map[uint32][]time.Time{}
	var ordre []uint32
	for _, ev := range evenements {
		if ev.Source != "Windows Error Reporting" || ev.ID != 1001 {
			continue
		}
		if !strings.EqualFold(ev.champ("EventName", 2), "LiveKernelEvent") {
			continue
		}
		code, ok := codeHexa(ev.champ("P1", 5))
		if !ok || code == 0 {
			continue
		}
		if _, existe := parCode[code]; !existe {
			ordre = append(ordre, code)
		}
		parCode[code] = append(parCode[code], ev.Date)
	}
	sort.SliceStable(ordre, func(i, j int) bool {
		return plusRecente(parCode[ordre[i]]).After(plusRecente(parCode[ordre[j]]))
	})
	var pannes []Panne
	for i, code := range ordre {
		if i >= 3 {
			break
		}
		dates := parCode[code]
		derniere := plusRecente(dates)
		nom, causes, verifications, _ := TraduireCodeBleu(code)
		gravite := "info"
		if len(dates) >= 3 || maintenant.Sub(derniere) <= 7*24*time.Hour {
			gravite = "orange"
		}
		pannes = append(pannes, nouvellePanne(Panne{
			ID: fmt.Sprintf("plantage-ecran-noir-%x", code), signature: signerDate(derniere), Domaine: DomainePlantage,
			Gravite:   gravite,
			Titre:     "Écran noir récupéré par Windows : " + explicationCodeBleu(code),
			Cause:     "Causes possibles : " + causes,
			Certitude: "probable",
			Preuve: preuveDatee(fmt.Sprintf("%s en 30 jours, le dernier le %s (code 0x%X, %s)",
				plurielDiag(len(dates), "plantage récupéré signalé par Windows",
					"plantages récupérés signalés par Windows"),
				dateEnFrancais(derniere), code, nom), maintenant),
			Solution: "Vérifications à faire : " + verifications +
				" MarexGen ne répare pas cela tout seul.",
			PageWindows: "windows-update",
		}, "", Cible{Genre: "plantage"}))
	}
	return pannes
}

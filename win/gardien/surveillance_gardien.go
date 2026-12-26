package gardien

// Surveillance légère (section 3 du brief) : contrôle toutes les
// 2 minutes, en Go pur, sans PowerShell — les 4 services et la
// présence d'une connexion. Panne confirmée par 2 contrôles de suite
// → diagnostic complet du domaine. Attente 3 minutes après le
// démarrage et après une sortie de veille avant d'alerter ; plein
// écran = l'alerte attend. Une alerte par cause et par jour via le
// collecteur système (AlerterGardien), sans doublon 16B. La bulle
// n'a jamais de bouton Appliquer ; son clic ouvre Mon PC sur la
// panne (cible « gardien:<id> »).

import "time"

const (
	intervalleSurveillance = 2 * time.Minute
	silenceApresDemarrage  = 3 * time.Minute
	silenceApresVeille     = 3 * time.Minute
	margeVeille            = 90 * time.Second
	confirmationsRequises  = 2
)

// Services surveillés et leur domaine de diagnostic.
var servicesSurveilles = map[string]string{
	"WlanSvc":              "wifi",
	"Spooler":              "imprimante",
	"Audiosrv":             "son",
	"AudioEndpointBuilder": "son",
}

// EtatServiceLeger : inconnu hors Windows ou lecture impossible —
// jamais « tout va bien », jamais une panne.
type EtatServiceLeger int

const (
	ServiceInconnu EtatServiceLeger = iota
	ServiceEnCours
	ServiceArrete
)

// EtatConnexionLeger : présence d'une connexion (interface active
// avec passerelle), sans aucun nom de réseau ni adresse relevés.
type EtatConnexionLeger int

const (
	ConnexionInconnue EtatConnexionLeger = iota
	ConnexionPresente
	ConnexionAbsente
)

// ReleveLeger : un contrôle léger.
type ReleveLeger struct {
	Services  map[string]EtatServiceLeger
	Connexion EtatConnexionLeger
}

// SondeLegere : contrôle léger injectable (Windows : API services +
// adaptateurs en syscall ; hors Windows : tout inconnu).
type SondeLegere func() ReleveLeger

// surveillant : machine à états pure (testée sans Windows).
type surveillant struct {
	confirmations map[string]int  // clé service/connexion → contrôles en panne de suite
	signales      map[string]bool // déjà diagnostiqué pour cette panne continue
	silenceJusqua time.Time
}

func nouveauSurveillant(depart time.Time) *surveillant {
	return &surveillant{
		confirmations: map[string]int{},
		signales:      map[string]bool{},
		silenceJusqua: depart.Add(silenceApresDemarrage),
	}
}

// observer : un contrôle léger. veille = le PC sort de veille (ou
// l'horloge a sauté, même prudence). Rend les domaines à diagnostiquer
// en complet : panne confirmée par 2 contrôles (une fois par panne
// continue), ou panne finie, pour ne pas laisser une panne périmée à
// l'écran.
func (s *surveillant) observer(r ReleveLeger, maintenant time.Time, veille bool) []string {
	if veille {
		// Silence 3 min, confirmations à refaire : les services et la
		// connexion reviennent peu à peu.
		s.silenceJusqua = maintenant.Add(silenceApresVeille)
		s.confirmations = map[string]int{}
	}

	domaines := map[string]bool{}
	observerCle := func(cle, domaine string, enPanne, connu bool) {
		switch {
		case !connu:
			s.confirmations[cle] = 0
		case enPanne:
			s.confirmations[cle]++
			if s.confirmations[cle] >= confirmationsRequises && !s.signales[cle] {
				s.signales[cle] = true
				domaines[domaine] = true
			}
		default:
			s.confirmations[cle] = 0
			if s.signales[cle] {
				s.signales[cle] = false
				domaines[domaine] = true
			}
		}
	}
	for nom, domaine := range servicesSurveilles {
		etat, ok := r.Services[nom]
		if !ok {
			etat = ServiceInconnu
		}
		observerCle("service:"+nom, domaine,
			etat == ServiceArrete, etat != ServiceInconnu)
	}
	observerCle("connexion", "wifi",
		r.Connexion == ConnexionAbsente, r.Connexion != ConnexionInconnue)

	sortie := []string{}
	for _, d := range []string{"wifi", "imprimante", "son"} {
		if domaines[d] {
			sortie = append(sortie, d)
		}
	}
	return sortie
}

// peutAlerter : silence démarrage/veille écoulé ?
func (s *surveillant) peutAlerter(maintenant time.Time) bool {
	return !maintenant.Before(s.silenceJusqua)
}

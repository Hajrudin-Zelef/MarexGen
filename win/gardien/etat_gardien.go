package gardien

// Lot 16E, partie B : état exposé à l'écran (bindings app_gardien.go)
// et résultats de réparation. Le diagnostic (types Panne, catalogue,
// Lecteur, Diagnostiquer) est la partie A du même paquet ; ici le
// moteur, la surveillance, Appliquer, l'admin et le journal.
//
// Règle absolue du lot : rien n'est changé sur le PC sans un clic sur
// « Appliquer ». Aucun diagnostic ni aucune alerte ne lance de
// réparation (testé avec un faux exécuteur compteur).

import "time"

// Résultats de réparation : textes exacts du contrat écran.
const (
	ResultatRepare   = "Réparé et vérifié"
	ResultatToujours = "Fait, mais la panne est toujours là"
	ResultatRefuse   = "Refusé, rien n'a changé"
	ResultatPasVerif = "Pas pu vérifier"
	ResultatAnnule   = "Annulé et vérifié"
	ResultatRienFait = "Rien fait"
)

// Etat : photographie du Gardien pour l'écran. Coffre verrouillé :
// Verrouille vrai et aucune donnée (même garde que Mon PC).
type Etat struct {
	Verrouille           bool            `json:"verrouille"`
	EnCours              bool            `json:"enCours"`
	DiagnosticLe         time.Time       `json:"diagnosticLe,omitzero"` // zéro tant que tout n'a pas été cherché
	Pannes               []Panne         `json:"pannes"`
	Inconnus             []string        `json:"inconnus"`
	DernieresReparations []EntreeJournal `json:"dernieresReparations"`
	ReparationEnCours    *EnCours        `json:"reparationEnCours,omitempty"`
	PauseMaj             PauseMaj        `json:"pauseMaj"`
}

// EnCours : réparation en train de se faire (l'écran peut se fermer
// et revenir : l'état vient de Go).
type EnCours struct {
	PanneID      string `json:"panneId"`
	ReparationID string `json:"reparationId"`
	Titre        string `json:"titre"`
}

// EntreeJournal : une ligne du journal local, montrée à l'écran
// (dernières réparations). Aucune donnée personnelle : date, panne,
// réparation, résultat.
type EntreeJournal struct {
	Date         time.Time `json:"date"`
	PanneID      string    `json:"panneId"`
	Titre        string    `json:"titre"`
	ReparationID string    `json:"reparationId"`
	Resultat     string    `json:"resultat"`
	Annulable    bool      `json:"annulable"`
}

// ResultatReparation : retour d'Appliquer / Annuler. Resultat est un
// des textes exacts ci-dessus ; Message précise en français simple ;
// Etat est l'état relu après coup.
type ResultatReparation struct {
	Resultat string `json:"resultat"`
	Message  string `json:"message"`
	Etat     Etat   `json:"etat"`
}

// ReponsePanne : carte SAM / clic sur la bulle. Panne inconnue ou
// finie : Trouvee faux (« Cette panne n'est plus là » côté écran).
type ReponsePanne struct {
	Trouvee bool   `json:"trouvee"`
	Panne   *Panne `json:"panne,omitempty"`
	Etat    Etat   `json:"etat"`
}

// etatVide : état sans donnée, listes jamais nulles côté JSON.
func etatVide(verrouille bool) Etat {
	return Etat{
		Verrouille:           verrouille,
		Pannes:               []Panne{},
		Inconnus:             []string{},
		DernieresReparations: []EntreeJournal{},
	}
}

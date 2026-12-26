package gardien

// Lot 16E, partie A : tests du diagnostic imprimantes. Jamais de
// titre de document, états en codes numériques.

import (
	"fmt"
	"strings"
	"testing"
)

func pannesImprimanteDiag(t *testing.T, sortie string) []Panne {
	t.Helper()
	lecteur := lecteurFauxDiag{sorties: map[string]SortieDomaine{
		DomaineImprimante: {Principal: sortie}}}
	resultat := Diagnostiquer(lecteur, []string{DomaineImprimante}, maintenantDiag)
	if len(resultat.Inconnus) != 0 {
		t.Fatalf("inconnus inattendus : %v", resultat.Inconnus)
	}
	return resultat.Pannes
}

func idsPannesDiag(pannes []Panne) []string {
	ids := make([]string, len(pannes))
	for i, p := range pannes {
		ids[i] = p.ID
	}
	return ids
}

const imprimanteSaineDiag = `{"nom":"Imprimante Bureau","port":"USB001",
	"pilote":"Pilote Exemple","parDefaut":true,"printerStatus":3,
	"detectedErrorState":2,"etatImprimante":0,"workOffline":false,
	"reseau":false,"portTeste":false,"portRepond":null}`

func TestDiagImprimanteSpoolerArrete(t *testing.T) {
	pannes := pannesImprimanteDiag(t, `{"service":{"nom":"Spooler","etat":"Stopped"},
		"imprimantes":[],"travaux":[],"travauxErreur":false,"erreur":true}`)
	if len(pannes) != 1 || pannes[0].ID != "imprimante-spooler" ||
		pannes[0].Reparation == nil || pannes[0].Reparation.ID != "imprimante-spooler" ||
		pannes[0].Gravite != "rouge" {
		t.Fatalf("spooler arrêté : %+v", pannes)
	}
	if pannes[0].CibleInterne().Service != "Spooler" {
		t.Errorf("cible service : %+v", pannes[0].CibleInterne())
	}
	// En français aussi.
	pannes = pannesImprimanteDiag(t, `{"service":{"nom":"Spooler","etat":"Arrêté"},
		"imprimantes":[],"travaux":[],"travauxErreur":false,"erreur":false}`)
	if len(pannes) != 1 || pannes[0].ID != "imprimante-spooler" {
		t.Fatalf("spooler arrêté FR : %+v", pannes)
	}
}

func TestDiagImprimanteTravailBloque(t *testing.T) {
	// Un travail bloqué depuis 2 heures : supprimer le seul travail,
	// avec confirmation, sans titre de document.
	pannes := pannesImprimanteDiag(t, `{"service":{"nom":"Spooler","etat":"Running"},
		"imprimantes":[`+imprimanteSaineDiag+`],
		"travaux":[{"imprimante":"Imprimante Bureau","id":12,
			"soumis":"2026-12-26T12:05:00","statutMasque":16}],
		"travauxErreur":false,"erreur":false}`)
	if len(pannes) != 1 || !strings.HasPrefix(pannes[0].ID, "imprimante-travail-bloque-") {
		t.Fatalf("travail bloqué : %+v", pannes)
	}
	if pannes[0].Reparation.ID != "imprimante-supprimer-travail" ||
		!pannes[0].Reparation.Confirmation {
		t.Errorf("réparation travail bloqué : %+v", pannes[0].Reparation)
	}
	if pannes[0].CibleInterne().TravailID != 12 {
		t.Errorf("cible travail : %+v", pannes[0].CibleInterne())
	}
	if !strings.Contains(pannes[0].Preuve, "120 minutes") {
		t.Errorf("preuve avec âge : %q", pannes[0].Preuve)
	}

	// Deux travaux bloqués : vider toute la file.
	pannes = pannesImprimanteDiag(t, `{"service":{"nom":"Spooler","etat":"Running"},
		"imprimantes":[`+imprimanteSaineDiag+`],
		"travaux":[
			{"imprimante":"Imprimante Bureau","id":12,"soumis":"2026-12-26T12:05:00","statutMasque":16},
			{"imprimante":"Imprimante Bureau","id":13,"soumis":"2026-12-26T12:10:00","statutMasque":16}],
		"travauxErreur":false,"erreur":false}`)
	if len(pannes) != 1 || pannes[0].Reparation.ID != "imprimante-vider-file" {
		t.Fatalf("deux travaux bloqués : %+v", pannes)
	}

	// Travail récent en cours : aucune panne.
	pannes = pannesImprimanteDiag(t, `{"service":{"nom":"Spooler","etat":"Running"},
		"imprimantes":[`+imprimanteSaineDiag+`],
		"travaux":[{"imprimante":"Imprimante Bureau","id":14,
			"soumis":"2026-12-26T14:03:00","statutMasque":16}],
		"travauxErreur":false,"erreur":false}`)
	if len(pannes) != 0 {
		t.Fatalf("travail récent : %+v", pannes)
	}

	// Travail en erreur selon Windows, même récent : bloqué.
	pannes = pannesImprimanteDiag(t, `{"service":{"nom":"Spooler","etat":"Running"},
		"imprimantes":[`+imprimanteSaineDiag+`],
		"travaux":[{"imprimante":"Imprimante Bureau","id":15,
			"soumis":"2026-12-26T14:03:00","statutMasque":2}],
		"travauxErreur":false,"erreur":false}`)
	if len(pannes) != 1 {
		t.Fatalf("travail en erreur : %+v", pannes)
	}
}

func TestDiagImprimantePauseHorsLignePortMuet(t *testing.T) {
	// En pause (PrinterState bit 0).
	pannes := pannesImprimanteDiag(t, `{"service":{"nom":"Spooler","etat":"Running"},
		"imprimantes":[{"nom":"Imprimante Bureau","port":"USB001","pilote":"Pilote Exemple",
			"parDefaut":true,"printerStatus":3,"detectedErrorState":2,"etatImprimante":1,
			"workOffline":false,"reseau":false,"portTeste":false,"portRepond":null}],
		"travaux":[],"travauxErreur":false,"erreur":false}`)
	if len(pannes) != 1 || !strings.HasPrefix(pannes[0].ID, "imprimante-en-pause-") ||
		pannes[0].Reparation.ID != "imprimante-reprendre" {
		t.Fatalf("en pause : %+v", pannes)
	}
	if pannes[0].CibleInterne().AncienEtat["etat"] != "pause" {
		t.Errorf("ancien état pause : %+v", pannes[0].CibleInterne())
	}

	// Hors connexion.
	pannes = pannesImprimanteDiag(t, `{"service":{"nom":"Spooler","etat":"Running"},
		"imprimantes":[{"nom":"Imprimante Bureau","port":"USB001","pilote":"Pilote Exemple",
			"parDefaut":true,"printerStatus":7,"detectedErrorState":9,"etatImprimante":128,
			"workOffline":true,"reseau":false,"portTeste":false,"portRepond":null}],
		"travaux":[],"travauxErreur":false,"erreur":false}`)
	if len(pannes) != 1 || !strings.HasPrefix(pannes[0].ID, "imprimante-hors-ligne-") {
		t.Fatalf("hors ligne : %+v", pannes)
	}

	// Port réseau muet : cause réseau, pas de réparation, et pas de
	// doublon hors ligne.
	pannes = pannesImprimanteDiag(t, `{"service":{"nom":"Spooler","etat":"Running"},
		"imprimantes":[{"nom":"Imprimante Réseau","port":"IP_exemple","pilote":"Pilote Exemple",
			"parDefaut":true,"printerStatus":7,"detectedErrorState":9,"etatImprimante":128,
			"workOffline":true,"reseau":true,"portTeste":true,"portRepond":false}],
		"travaux":[],"travauxErreur":false,"erreur":false}`)
	if len(pannes) != 1 || !strings.HasPrefix(pannes[0].ID, "imprimante-port-muet-") ||
		pannes[0].Reparation != nil {
		t.Fatalf("port muet : %+v", pannes)
	}
}

func TestDiagImprimanteDefautVirtuelleEtEtats(t *testing.T) {
	// Défaut virtuelle alors qu'une vraie existe.
	pannes := pannesImprimanteDiag(t, `{"service":{"nom":"Spooler","etat":"Running"},
		"imprimantes":[
			{"nom":"Microsoft Print to PDF","port":"PORTPROMPT:","pilote":"Microsoft Print To PDF",
			 "parDefaut":true,"printerStatus":3,"detectedErrorState":2,"etatImprimante":0,
			 "workOffline":false,"reseau":false,"portTeste":false,"portRepond":null},
			{"nom":"Imprimante Bureau","port":"USB001","pilote":"Pilote Exemple",
			 "parDefaut":false,"printerStatus":3,"detectedErrorState":2,"etatImprimante":0,
			 "workOffline":false,"reseau":false,"portTeste":false,"portRepond":null}],
		"travaux":[],"travauxErreur":false,"erreur":false}`)
	if len(pannes) != 1 || pannes[0].ID != "imprimante-defaut-virtuelle" ||
		pannes[0].Reparation.ID != "imprimante-defaut" ||
		pannes[0].CibleInterne().Imprimante != "Imprimante Bureau" ||
		pannes[0].CibleInterne().AncienEtat["defaut"] != "Microsoft Print to PDF" {
		t.Fatalf("défaut virtuelle : %+v", pannes)
	}

	// Défaut virtuelle sans vraie imprimante : aucune panne.
	pannes = pannesImprimanteDiag(t, `{"service":{"nom":"Spooler","etat":"Running"},
		"imprimantes":[{"nom":"Microsoft Print to PDF","port":"PORTPROMPT:",
			"pilote":"Microsoft Print To PDF","parDefaut":true,"printerStatus":3,
			"detectedErrorState":2,"etatImprimante":0,"workOffline":false,
			"reseau":false,"portTeste":false,"portRepond":null}],
		"travaux":[],"travauxErreur":false,"erreur":false}`)
	if len(pannes) != 0 {
		t.Fatalf("virtuelle seule : %+v", pannes)
	}

	// Papier, encre, bourrage si Windows le dit.
	for code, prefixe := range map[int]string{
		3: "imprimante-papier-bientot-vide-", 4: "imprimante-plus-de-papier-",
		5: "imprimante-encre-bientot-vide-", 6: "imprimante-plus-dencre-",
		7: "imprimante-capot-ouvert-", 8: "imprimante-bourrage-",
		11: "imprimante-bac-plein-",
	} {
		sortie := fmt.Sprintf(`{"service":{"nom":"Spooler","etat":"Running"},
			"imprimantes":[{"nom":"Imprimante Bureau","port":"USB001","pilote":"Pilote Exemple",
				"parDefaut":true,"printerStatus":3,"detectedErrorState":%d,
				"etatImprimante":0,"workOffline":false,"reseau":false,
				"portTeste":false,"portRepond":null}],
			"travaux":[],"travauxErreur":false,"erreur":false}`, code)
		pannes := pannesImprimanteDiag(t, sortie)
		if len(pannes) != 1 || !strings.HasPrefix(pannes[0].ID, prefixe) || pannes[0].Reparation != nil {
			t.Errorf("état %d : %+v", code, pannes)
		}
	}
}

func TestDiagImprimanteSaineEtPartiel(t *testing.T) {
	pannes := pannesImprimanteDiag(t, `{"service":{"nom":"Spooler","etat":"Running"},
		"imprimantes":[`+imprimanteSaineDiag+`],"travaux":[],
		"travauxErreur":false,"erreur":false}`)
	if len(pannes) != 0 {
		t.Fatalf("imprimante saine : %+v", pannes)
	}
	// Travaux illisibles : pas pu vérifier en partie, pas « tout va bien ».
	lecteur := lecteurFauxDiag{sorties: map[string]SortieDomaine{
		DomaineImprimante: {Principal: `{"service":{"nom":"Spooler","etat":"Running"},
			"imprimantes":[` + imprimanteSaineDiag + `],"travaux":[],
			"travauxErreur":true,"erreur":false}`}}}
	resultat := Diagnostiquer(lecteur, []string{DomaineImprimante}, maintenantDiag)
	if len(resultat.Inconnus) != 1 || !strings.Contains(resultat.Inconnus[0], "en partie") {
		t.Fatalf("travaux illisibles : %+v", resultat)
	}
	// Objet seul au lieu d'une liste d'imprimantes.
	pannes = pannesImprimanteDiag(t, `{"service":{"nom":"Spooler","etat":"Running"},
		"imprimantes":`+imprimanteSaineDiag+`,"travaux":[],
		"travauxErreur":false,"erreur":false}`)
	if len(pannes) != 0 {
		t.Fatalf("objet seul : %+v", pannes)
	}
}

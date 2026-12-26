package gardien

// Lot 16E, partie A : tests du diagnostic son. Muet et volume à 0
// en gravité info, sans alerte.

import "testing"

func pannesSonDiag(t *testing.T, sortie string) []Panne {
	t.Helper()
	lecteur := lecteurFauxDiag{sorties: map[string]SortieDomaine{
		DomaineSon: {Principal: sortie}}}
	resultat := Diagnostiquer(lecteur, []string{DomaineSon}, maintenantDiag)
	if len(resultat.Inconnus) != 0 {
		t.Fatalf("inconnus inattendus : %v", resultat.Inconnus)
	}
	return resultat.Pannes
}

func TestDiagSonServicesArretes(t *testing.T) {
	pannes := pannesSonDiag(t, `{"serviceAudio":"Stopped","servicePoints":"Running",
		"sortiesActives":0,"appareils":[],"muet":null,"volume":null,"erreur":false}`)
	if len(pannes) != 1 || pannes[0].ID != "son-services-arretes" ||
		pannes[0].Reparation.ID != "son-services" || pannes[0].Gravite != "rouge" {
		t.Fatalf("Audiosrv arrêté : %+v", pannes)
	}
	pannes = pannesSonDiag(t, `{"serviceAudio":"Running","servicePoints":"Arrêté",
		"sortiesActives":1,"appareils":[],"muet":false,"volume":50,"erreur":false}`)
	if len(pannes) != 1 || pannes[0].ID != "son-services-arretes" {
		t.Fatalf("AudioEndpointBuilder arrêté FR : %+v", pannes)
	}
}

func TestDiagSonMuetInfoSansAlerte(t *testing.T) {
	// Muet : info, réparation son-muet-volume, ancien état gardé.
	pannes := pannesSonDiag(t, `{"serviceAudio":"Running","servicePoints":"Running",
		"sortiesActives":1,"appareils":[],"muet":true,"volume":40,"erreur":false}`)
	if len(pannes) != 1 || pannes[0].ID != "son-muet" || pannes[0].Gravite != "info" ||
		pannes[0].Reparation.ID != "son-muet-volume" {
		t.Fatalf("muet info : %+v", pannes)
	}
	if pannes[0].CibleInterne().AncienEtat["volume"] != "40" ||
		pannes[0].CibleInterne().AncienEtat["muet"] != "oui" {
		t.Errorf("ancien état son : %+v", pannes[0].CibleInterne())
	}
	// Volume à 0 sans muet : info aussi.
	pannes = pannesSonDiag(t, `{"serviceAudio":"Running","servicePoints":"Running",
		"sortiesActives":1,"appareils":[],"muet":false,"volume":0,"erreur":false}`)
	if len(pannes) != 1 || pannes[0].ID != "son-muet" || pannes[0].Gravite != "info" {
		t.Fatalf("volume 0 info : %+v", pannes)
	}
	// Muet/volume illisibles : aucune panne devinée.
	pannes = pannesSonDiag(t, `{"serviceAudio":"Running","servicePoints":"Running",
		"sortiesActives":1,"appareils":[],"muet":null,"volume":null,"erreur":false}`)
	if len(pannes) != 0 {
		t.Fatalf("muet illisible : %+v", pannes)
	}
	// Son normal : aucune panne.
	pannes = pannesSonDiag(t, `{"serviceAudio":"Running","servicePoints":"Running",
		"sortiesActives":2,"appareils":[{"nom":"Haut-parleurs exemple","code":0,
		"instanceId":"HDAUDIO\\1"}],"muet":false,"volume":55,"erreur":false}`)
	if len(pannes) != 0 {
		t.Fatalf("son normal : %+v", pannes)
	}
}

func TestDiagSonAucuneSortieEtPilote(t *testing.T) {
	pannes := pannesSonDiag(t, `{"serviceAudio":"Running","servicePoints":"Running",
		"sortiesActives":0,"appareils":[],"muet":null,"volume":null,"erreur":false}`)
	if len(pannes) != 1 || pannes[0].ID != "son-aucune-sortie" || pannes[0].Reparation != nil {
		t.Fatalf("aucune sortie : %+v", pannes)
	}
	// Pilote audio en erreur : redémarrer l'appareil.
	pannes = pannesSonDiag(t, `{"serviceAudio":"Running","servicePoints":"Running",
		"sortiesActives":0,"appareils":[{"nom":"Carte son exemple","code":10,
		"instanceId":"HDAUDIO\\FUNC_01"}],"muet":null,"volume":null,"erreur":false}`)
	if len(pannes) != 1 || pannes[0].Reparation.ID != "pilote-redemarrer" ||
		pannes[0].CibleInterne().Classe != "MEDIA" {
		t.Fatalf("pilote audio : %+v", pannes)
	}
	// Appareil son désactivé volontairement (22) : pas une panne.
	pannes = pannesSonDiag(t, `{"serviceAudio":"Running","servicePoints":"Running",
		"sortiesActives":1,"appareils":[{"nom":"Carte son exemple","code":22,
		"instanceId":"HDAUDIO\\FUNC_01"}],"muet":false,"volume":50,"erreur":false}`)
	if len(pannes) != 0 {
		t.Fatalf("son désactivé 22 : %+v", pannes)
	}
}

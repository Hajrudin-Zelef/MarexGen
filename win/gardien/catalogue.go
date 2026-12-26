package gardien

// Lot 16E, partie A : catalogue fermé des réparations autorisées
// (tableau de la section 4 du brief). Liste fixe dans le code :
// l'écran ne peut demander que ces identifiants-là, et la cible
// vient toujours du dernier diagnostic côté Go.
//
// Confirmation (deuxième clic) seulement pour les deux actions
// irréversibles : supprimer un travail d'impression et vider la
// file. Aucune réparation n'exige de redémarrer le PC.

var catalogueReparations = []ReparationInfo{
	{
		ID: "wifi-radio", Description: "Rallumer la radio Wi-Fi",
		DureeSecondes: 10, Admin: false, Redemarrage: false,
		RetourArriere: "oui", Confirmation: false,
	},
	{
		ID: "wifi-service", Description: "Démarrer le service Wi-Fi de Windows",
		DureeSecondes: 15, Admin: true, Redemarrage: false,
		RetourArriere: "oui", Confirmation: false,
	},
	{
		ID: "wifi-activer-carte", Description: "Activer la carte Wi-Fi désactivée",
		DureeSecondes: 20, Admin: true, Redemarrage: false,
		RetourArriere: "oui", Confirmation: false,
	},
	{
		ID: "wifi-redemarrer-carte", Description: "Redémarrer la carte Wi-Fi",
		DureeSecondes: 30, Admin: true, Redemarrage: false,
		RetourArriere: "sans-objet", Confirmation: false,
	},
	{
		ID: "wifi-vider-dns", Description: "Vider le cache DNS",
		DureeSecondes: 5, Admin: false, Redemarrage: false,
		RetourArriere: "sans-objet", Confirmation: false,
	},
	{
		ID: "imprimante-spooler", Description: "Démarrer ou redémarrer le service d'impression",
		DureeSecondes: 20, Admin: true, Redemarrage: false,
		RetourArriere: "sans-objet", Confirmation: false,
	},
	{
		ID: "imprimante-supprimer-travail", Description: "Supprimer le travail d'impression bloqué",
		DureeSecondes: 10, Admin: false, AdminSelonWindows: true, Redemarrage: false,
		RetourArriere: "non", Confirmation: true,
	},
	{
		ID: "imprimante-vider-file", Description: "Vider la file d'impression de toutes les imprimantes",
		DureeSecondes: 15, Admin: true, Redemarrage: false,
		RetourArriere: "non", Confirmation: true,
	},
	{
		ID: "imprimante-reprendre", Description: "Reprendre l'impression ou remettre l'imprimante en ligne",
		DureeSecondes: 10, Admin: false, AdminSelonWindows: true, Redemarrage: false,
		RetourArriere: "oui", Confirmation: false,
	},
	{
		ID: "imprimante-defaut", Description: "Choisir la vraie imprimante comme imprimante par défaut",
		DureeSecondes: 5, Admin: false, Redemarrage: false,
		RetourArriere: "oui", Confirmation: false,
	},
	{
		ID: "son-muet-volume", Description: "Enlever le muet et remettre le volume à 30",
		DureeSecondes: 5, Admin: false, Redemarrage: false,
		RetourArriere: "oui", Confirmation: false,
	},
	{
		ID: "son-services", Description: "Redémarrer les services du son",
		DureeSecondes: 20, Admin: true, Redemarrage: false,
		RetourArriere: "sans-objet", Confirmation: false,
	},
	{
		ID: "pilote-redemarrer", Description: "Redémarrer l'appareil",
		DureeSecondes: 30, Admin: true, Redemarrage: false,
		RetourArriere: "sans-objet", Confirmation: false,
	},
	{
		ID: "pilote-reinstaller", Description: "Réinstaller le pilote de l'appareil (point de restauration d'abord)",
		DureeSecondes: 60, Admin: true, Redemarrage: false,
		RetourArriere: "point-restauration", Confirmation: false,
	},
}

// Catalogue : copie du catalogue fermé des réparations.
func Catalogue() []ReparationInfo {
	copie := make([]ReparationInfo, len(catalogueReparations))
	copy(copie, catalogueReparations)
	return copie
}

// ReparationParID : une réparation du catalogue par son identifiant.
// Identifiant inconnu : faux, rien n'est lancé.
func ReparationParID(id string) (ReparationInfo, bool) {
	for _, r := range catalogueReparations {
		if r.ID == id {
			return r, true
		}
	}
	return ReparationInfo{}, false
}

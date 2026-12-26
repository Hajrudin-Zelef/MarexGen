// Package systeme : collecte de l'état du PC, en LECTURE SEULE (lot 8).
//
// Rien ici ne modifie Windows : on lit des listes (processus, services,
// disques, programmes au démarrage, applis installées, fichiers récents,
// fenêtres ouvertes, machine) et on les écrit dans le dossier de données de
// MarexGen, pour que l'agent puisse les lire. Tout reste sur le PC.
//
// Les accès Windows passent par l'interface Source (source_windows.go) ; le
// reste (calculs, fichiers, alertes) est commun et testé avec une fausse
// source sur n'importe quelle plateforme.
package systeme

import "time"

// Processus : une ligne du top mémoire ou du top CPU. Les processus de même
// nom sont regroupés (Chrome en lance des dizaines) : mémoire et CPU
// additionnés, Instances = combien.
type Processus struct {
	Nom         string  `json:"nom"`
	Instances   int     `json:"instances"`
	MemoireMo   float64 `json:"memoire_mo"`
	CPUPourcent float64 `json:"cpu_pourcent"`
}

// ProcessusBrut : ce que la source rend pour chaque processus. TempsCPU est
// le temps processeur cumulé (noyau + utilisateur) en unités de 100 ns ;
// le pourcentage se calcule par différence entre deux collectes.
type ProcessusBrut struct {
	PID            uint32
	Nom            string
	MemoireOctets  uint64
	TempsCPU       uint64
	TempsCPUValide bool // faux si le processus n'a pas pu être ouvert
}

// Service : service Windows (Win32) et son état.
type Service struct {
	Nom       string `json:"nom"`
	Affichage string `json:"affichage"`
	Etat      string `json:"etat"`      // "en cours", "arrêté", "autre"
	Demarrage string `json:"demarrage"` // "auto", "auto différé", "auto déclencheur", "manuel", "désactivé", "autre", "" (inconnu) ; seul "auto" donne une alerte
}

// Disque : lecteur fixe.
type Disque struct {
	Lecteur    string  `json:"lecteur"`
	TotalGo    float64 `json:"total_go"`
	LibreGo    float64 `json:"libre_go"`
	LibrePourc float64 `json:"libre_pourcent"`
}

// ProgrammeDemarrage : entrée lancée à l'ouverture de session.
type ProgrammeDemarrage struct {
	Nom      string `json:"nom"`
	Commande string `json:"commande"`
	Source   string `json:"source"` // clé de registre ou dossier Démarrage
}

// Cle : identifiant stable d'un programme au démarrage (détection des
// nouveaux).
func (p ProgrammeDemarrage) Cle() string { return p.Source + "|" + p.Nom }

// Application : logiciel installé (clés Uninstall).
type Application struct {
	Nom     string `json:"nom"`
	Version string `json:"version,omitempty"`
	Editeur string `json:"editeur,omitempty"`
	Date    string `json:"date_installation,omitempty"`
}

// FichierRecent : entrée du dossier « Récent » de Windows (nom du fichier
// ouvert, sans le chemin complet : le raccourci n'est pas résolu).
type FichierRecent struct {
	Nom  string    `json:"nom"`
	Date time.Time `json:"date"`
}

// Fenetre : fenêtre visible avec un titre.
type Fenetre struct {
	Titre       string `json:"titre"`
	Processus   string `json:"processus"`
	PremierPlan bool   `json:"premier_plan,omitempty"`
}

// Machine : informations générales.
type Machine struct {
	Nom            string  `json:"nom"`
	Windows        string  `json:"windows"`
	AllumeDepuis   string  `json:"allume_depuis"`
	AllumeSecondes int64   `json:"allume_secondes"`
	RAMTotaleGo    float64 `json:"ram_totale_go"`
	RAMLibreGo     float64 `json:"ram_libre_go"`
	RAMLibrePourc  float64 `json:"ram_libre_pourcent"`
	Batterie       string  `json:"batterie,omitempty"` // "" = pas de batterie
	CPUPourcent    float64 `json:"cpu_pourcent"`
}

// Instantane : tout l'état du PC à un instant (instantane.json).
type Instantane struct {
	Date        time.Time            `json:"date"`
	Machine     Machine              `json:"machine"`
	TopMemoire  []Processus          `json:"top_memoire"`
	TopCPU      []Processus          `json:"top_cpu"`
	Services    []Service            `json:"services"`
	Disques     []Disque             `json:"disques"`
	Demarrage   []ProgrammeDemarrage `json:"demarrage"`
	Applis      []Application        `json:"applications"`
	Recents     []FichierRecent      `json:"fichiers_recents"`
	Fenetres    []Fenetre            `json:"fenetres"`
	PremierPlan *Fenetre             `json:"premier_plan,omitempty"`
	// Erreurs : section → message. Une section en échec n'empêche jamais
	// les autres, mais l'échec est écrit (jamais avalé en silence).
	Erreurs map[string]string `json:"erreurs,omitempty"`
}

// Activite : une ligne de activite/AAAA-MM-JJ.jsonl (toutes les 60 s).
type Activite struct {
	Date          time.Time `json:"t"`
	Titre         string    `json:"titre,omitempty"`
	Processus     string    `json:"processus,omitempty"`
	CPUPourcent   float64   `json:"cpu"`
	RAMLibrePourc float64   `json:"ram_libre"`
}

// Alerte : une bulle envoyée (alertes.jsonl), une fois par cause et par jour.
type Alerte struct {
	Date  time.Time `json:"t"`
	Jour  string    `json:"jour"`
	Cause string    `json:"cause"`
	Titre string    `json:"titre"`
	Corps string    `json:"corps"`
	// Fait : cause « Mon PC » du même fait, quand la bulle vient du
	// Gardien (lot 16E). Relue au démarrage : pas de bulle en double.
	Fait string `json:"fait,omitempty"`
}

// Memoire : RAM et charge processeur globales.
type Memoire struct {
	TotaleOctets uint64
	LibreOctets  uint64
}

// Source : accès au système. Chaque méthode peut échouer seule.
type Source interface {
	Processus() ([]ProcessusBrut, error)
	Services() ([]Service, error)
	Disques() ([]Disque, error)
	Demarrage() ([]ProgrammeDemarrage, error)
	Applications() ([]Application, error)
	FichiersRecents(n int) ([]FichierRecent, error)
	Fenetres() ([]Fenetre, error)
	Machine() (Machine, error) // sans CPU ni RAM : calculés à part
	Memoire() (Memoire, error)
	// TempsSysteme : temps processeur cumulés (inactif, total = noyau +
	// utilisateur, noyau incluant l'inactif) en 100 ns.
	TempsSysteme() (inactif, total uint64, err error)
	NombreCPU() int
}

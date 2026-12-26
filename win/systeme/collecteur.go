package systeme

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"
)

// Réglages de la collecte (lot 8).
const (
	IntervalleActivite   = 60 * time.Second
	IntervalleInstantane = 5 * time.Minute
	DelaiPremiereCollect = 15 * time.Second // laisse l'app démarrer d'abord
	JoursActivite        = 7
	TailleTop            = 15
	NombreRecents        = 30

	SeuilDisqueLibre = 10.0 // % libre en dessous duquel on alerte
	SeuilRAMLibre    = 10.0
	SeuilCPU         = 80.0
	EchantillonsCPU  = 5 // 5 échantillons de 60 s d'affilée = 5 min
)

// Notifier : bulle Windows (titre, corps).
type Notifier func(titre, corps string)

// Collecteur : collecte périodique + fichiers + alertes. Sûr en concurrence
// (un seul verrou, les accès système se font hors verrou).
type Collecteur struct {
	source     Source
	dossier    string // <données>/systeme
	notifier   Notifier
	maintenant func() time.Time

	intervalleActivite   time.Duration
	intervalleInstantane time.Duration
	delaiPremiere        time.Duration

	mu sync.Mutex
	// CPU par processus (différence entre deux instantanés).
	precTemps map[uint32]uint64
	precDate  time.Time
	// CPU global (différence entre deux échantillons).
	precInactif, precTotal uint64
	precSysOK              bool
	dernierCPU             float64
	// Alertes.
	cpuHautes       int
	servicesEnCours map[string]bool
	alertes         map[string]bool // "jour|cause"
	alertesChargees bool
	derniereAlerte  time.Time       // dernière bulle d'alerte partie (lot 16C)
	faitsGardien    map[string]bool // faits « Mon PC » déjà dits par le Gardien
	dernierePurge   string          // jour de la dernière purge de l'activité

	// Lot 16A : moteur « Mon PC » (sante.go), même collecteur.
	champsSante
}

// NouveauCollecteur : dossier = <données>/systeme (créé au besoin).
func NouveauCollecteur(source Source, dossier string, notifier Notifier) *Collecteur {
	return &Collecteur{
		source:               source,
		dossier:              dossier,
		notifier:             notifier,
		maintenant:           time.Now,
		intervalleActivite:   IntervalleActivite,
		intervalleInstantane: IntervalleInstantane,
		delaiPremiere:        DelaiPremiereCollect,
		precTemps:            map[uint32]uint64{},
		servicesEnCours:      map[string]bool{},
		alertes:              map[string]bool{},
		faitsGardien:         map[string]bool{},
	}
}

// Demarrer lance la boucle de collecte dans une goroutine ; elle s'arrête à
// la fermeture de stop. Une panique dans une collecte (bug, API Windows
// inattendue) est journalisée et n'arrête ni la boucle ni l'app.
func (c *Collecteur) Demarrer(stop <-chan struct{}) {
	go c.boucle(stop)
	go c.boucleSante(stop) // lot 16A : relevés « Mon PC »
}

func (c *Collecteur) boucle(stop <-chan struct{}) {
	select {
	case <-stop:
		return
	case <-time.After(c.delaiPremiere):
	}
	c.sansPanique("activité", func() { c.Echantillon() })
	c.sansPanique("instantané", func() { c.Instantane() })
	dernier := time.Now()
	ticker := time.NewTicker(c.intervalleActivite)
	defer ticker.Stop()
	for {
		select {
		case <-stop:
			return
		case <-ticker.C:
		}
		c.sansPanique("activité", func() { c.Echantillon() })
		if time.Since(dernier) >= c.intervalleInstantane-time.Second {
			c.sansPanique("instantané", func() { c.Instantane() })
			dernier = time.Now()
		}
	}
}

func (c *Collecteur) sansPanique(quoi string, f func()) {
	defer func() {
		if r := recover(); r != nil {
			log.Printf("collecte système (%s) : panique récupérée : %v", quoi, r)
		}
	}()
	f()
}

// ── activité (toutes les 60 s) ───────────────────────────────────────────────

// Echantillon : CPU global, RAM libre, fenêtre au premier plan → une ligne
// dans activite/AAAA-MM-JJ.jsonl ; alertes CPU et RAM.
func (c *Collecteur) Echantillon() Activite {
	maintenant := c.maintenant()
	a := Activite{Date: maintenant}

	if inactif, total, err := c.source.TempsSysteme(); err == nil {
		c.mu.Lock()
		if c.precSysOK && total > c.precTotal {
			dt := total - c.precTotal
			di := uint64(0)
			if inactif > c.precInactif {
				di = inactif - c.precInactif
			}
			if di > dt {
				di = dt
			}
			c.dernierCPU = arrondi(100 * float64(dt-di) / float64(dt))
		}
		c.precInactif, c.precTotal, c.precSysOK = inactif, total, true
		a.CPUPourcent = c.dernierCPU
		c.mu.Unlock()
	} else {
		log.Printf("collecte système : temps processeur : %v", err)
	}
	if m, err := c.source.Memoire(); err == nil && m.TotaleOctets > 0 {
		a.RAMLibrePourc = arrondi(100 * float64(m.LibreOctets) / float64(m.TotaleOctets))
	} else if err != nil {
		log.Printf("collecte système : mémoire : %v", err)
	}
	if fenetres, err := c.source.Fenetres(); err == nil {
		for _, f := range fenetres {
			if f.PremierPlan {
				a.Titre, a.Processus = f.Titre, f.Processus
				break
			}
		}
	}

	jour := maintenant.Format("2006-01-02")
	if err := c.ajouterLigne(filepath.Join(c.dossier, "activite", jour+".jsonl"), a); err != nil {
		log.Printf("collecte système : activité : %v", err)
	}
	c.purgerActivite(maintenant)

	// Alertes CPU (5 min d'affilée) et RAM.
	c.mu.Lock()
	if a.CPUPourcent > SeuilCPU {
		c.cpuHautes++
	} else {
		c.cpuHautes = 0
	}
	cpuLongue := c.cpuHautes >= EchantillonsCPU
	c.mu.Unlock()
	if cpuLongue {
		c.alerter("cpu", "Processeur très chargé",
			fmt.Sprintf("Le processeur est au-dessus de %d %% depuis 5 minutes (%s %%).",
				int(SeuilCPU), nombre(a.CPUPourcent)))
	}
	if a.RAMLibrePourc > 0 && a.RAMLibrePourc < SeuilRAMLibre {
		c.alerter("ram", "Mémoire presque pleine",
			fmt.Sprintf("Il reste %s %% de mémoire vive libre.", nombre(a.RAMLibrePourc)))
	}
	return a
}

// purgerActivite : une fois par jour, supprime les fichiers d'activité de
// plus de JoursActivite jours.
func (c *Collecteur) purgerActivite(maintenant time.Time) {
	jour := maintenant.Format("2006-01-02")
	c.mu.Lock()
	deja := c.dernierePurge == jour
	c.dernierePurge = jour
	c.mu.Unlock()
	if deja {
		return
	}
	limite := maintenant.AddDate(0, 0, -JoursActivite).Format("2006-01-02")
	entrees, err := os.ReadDir(filepath.Join(c.dossier, "activite"))
	if err != nil {
		return
	}
	for _, e := range entrees {
		nom := e.Name()
		if e.IsDir() || !strings.HasSuffix(nom, ".jsonl") {
			continue
		}
		if strings.TrimSuffix(nom, ".jsonl") < limite {
			if err := os.Remove(filepath.Join(c.dossier, "activite", nom)); err != nil {
				log.Printf("collecte système : purge %s : %v", nom, err)
			}
		}
	}
}

// ── instantané (toutes les 5 min) ────────────────────────────────────────────

// Instantane : collecte complète, écrite dans instantane.json (écriture
// atomique), puis alertes disque, services et programmes au démarrage.
func (c *Collecteur) Instantane() Instantane {
	maintenant := c.maintenant()
	inst := Instantane{Date: maintenant, Erreurs: map[string]string{}}
	echec := func(section string, err error) {
		inst.Erreurs[section] = err.Error()
	}

	if m, err := c.source.Machine(); err == nil {
		inst.Machine = m
	} else {
		echec("machine", err)
	}
	if mem, err := c.source.Memoire(); err == nil && mem.TotaleOctets > 0 {
		inst.Machine.RAMTotaleGo = arrondi(float64(mem.TotaleOctets) / (1 << 30))
		inst.Machine.RAMLibreGo = arrondi(float64(mem.LibreOctets) / (1 << 30))
		inst.Machine.RAMLibrePourc = arrondi(100 * float64(mem.LibreOctets) / float64(mem.TotaleOctets))
	} else if err != nil {
		echec("memoire", err)
	}
	c.mu.Lock()
	inst.Machine.CPUPourcent = c.dernierCPU
	c.mu.Unlock()

	if procs, err := c.source.Processus(); err == nil {
		inst.TopMemoire, inst.TopCPU = c.tops(procs, maintenant)
	} else {
		echec("processus", err)
	}
	services, errServices := c.source.Services()
	if errServices == nil {
		inst.Services = services
	} else {
		echec("services", errServices)
	}
	if d, err := c.source.Disques(); err == nil {
		inst.Disques = d
	} else {
		echec("disques", err)
	}
	demarrage, errDemarrage := c.source.Demarrage()
	if errDemarrage == nil {
		inst.Demarrage = demarrage
	} else {
		echec("demarrage", errDemarrage)
	}
	if a, err := c.source.Applications(); err == nil {
		inst.Applis = a
	} else {
		echec("applications", err)
	}
	if r, err := c.source.FichiersRecents(NombreRecents); err == nil {
		inst.Recents = r
	} else {
		echec("fichiers_recents", err)
	}
	if f, err := c.source.Fenetres(); err == nil {
		inst.Fenetres = f
		for i := range f {
			if f[i].PremierPlan {
				p := f[i]
				inst.PremierPlan = &p
				break
			}
		}
	} else {
		echec("fenetres", err)
	}
	if len(inst.Erreurs) == 0 {
		inst.Erreurs = nil
	}
	for section, msg := range inst.Erreurs {
		log.Printf("collecte système : %s : %s", section, msg)
	}

	if brut, err := json.MarshalIndent(inst, "", " "); err == nil {
		if err := EcrireAtomique(filepath.Join(c.dossier, "instantane.json"), brut); err != nil {
			log.Printf("collecte système : instantane.json : %v", err)
		}
	} else {
		log.Printf("collecte système : encodage : %v", err)
	}

	c.alertesDisques(inst.Disques)
	if errServices == nil {
		c.alertesServices(services)
	}
	if errDemarrage == nil {
		c.alertesDemarrage(demarrage)
	}
	return inst
}

// tops : regroupe par nom, calcule le CPU par différence avec l'instantané
// précédent (0 au premier), garde les TailleTop premiers de chaque tri.
func (c *Collecteur) tops(procs []ProcessusBrut, maintenant time.Time) (memoire, cpu []Processus) {
	c.mu.Lock()
	prec, precDate := c.precTemps, c.precDate
	nouveaux := make(map[uint32]uint64, len(procs))
	for _, p := range procs {
		if p.TempsCPUValide {
			nouveaux[p.PID] = p.TempsCPU
		}
	}
	c.precTemps, c.precDate = nouveaux, maintenant
	c.mu.Unlock()

	ncpu := c.source.NombreCPU()
	if ncpu < 1 {
		ncpu = 1
	}
	ecoule := maintenant.Sub(precDate)
	parNom := map[string]*Processus{}
	var ordre []string
	for _, p := range procs {
		nom := p.Nom
		if nom == "" {
			nom = fmt.Sprintf("pid %d", p.PID)
		}
		g := parNom[strings.ToLower(nom)]
		if g == nil {
			g = &Processus{Nom: nom}
			parNom[strings.ToLower(nom)] = g
			ordre = append(ordre, strings.ToLower(nom))
		}
		g.Instances++
		g.MemoireMo += float64(p.MemoireOctets) / (1 << 20)
		if avant, ok := prec[p.PID]; ok && p.TempsCPUValide && !precDate.IsZero() && ecoule > 0 && p.TempsCPU >= avant {
			// 100 ns par unité ; capacité = durée × nombre de cœurs.
			g.CPUPourcent += 100 * float64(p.TempsCPU-avant) * 100 / (float64(ecoule.Nanoseconds()) * float64(ncpu))
		}
	}
	tous := make([]Processus, 0, len(ordre))
	for _, cle := range ordre {
		g := *parNom[cle]
		g.MemoireMo = arrondi(g.MemoireMo)
		if g.CPUPourcent > 100 {
			g.CPUPourcent = 100
		}
		g.CPUPourcent = arrondi(g.CPUPourcent)
		tous = append(tous, g)
	}
	memoire = append([]Processus(nil), tous...)
	sort.SliceStable(memoire, func(i, j int) bool { return memoire[i].MemoireMo > memoire[j].MemoireMo })
	cpu = append([]Processus(nil), tous...)
	sort.SliceStable(cpu, func(i, j int) bool { return cpu[i].CPUPourcent > cpu[j].CPUPourcent })
	if len(memoire) > TailleTop {
		memoire = memoire[:TailleTop]
	}
	if len(cpu) > TailleTop {
		cpu = cpu[:TailleTop]
	}
	return memoire, cpu
}

func (c *Collecteur) alertesDisques(disques []Disque) {
	for _, d := range disques {
		if d.TotalGo > 0 && d.LibrePourc < SeuilDisqueLibre {
			c.alerter("disque:"+strings.ToUpper(d.Lecteur), "Disque "+d.Lecteur+" presque plein",
				fmt.Sprintf("Il reste %s Go libres (%s %%).", nombre(d.LibreGo), nombre(d.LibrePourc)))
		}
	}
}

// alertesServices : seul un service en démarrage automatique qu'on a VU
// tourner puis s'arrêter déclenche une alerte. Beaucoup de services « auto »
// sont arrêtés normalement (démarrage différé, sur déclencheur) : alerter
// dessus au lancement noierait les vraies pannes.
func (c *Collecteur) alertesServices(services []Service) {
	var arretes []Service
	c.mu.Lock()
	for _, s := range services {
		if s.Demarrage != "auto" {
			continue
		}
		switch s.Etat {
		case "en cours":
			c.servicesEnCours[s.Nom] = true
		case "arrêté":
			if c.servicesEnCours[s.Nom] {
				delete(c.servicesEnCours, s.Nom)
				arretes = append(arretes, s)
			}
		}
	}
	c.mu.Unlock()
	for _, s := range arretes {
		nom := s.Affichage
		if nom == "" {
			nom = s.Nom
		}
		c.alerter("service:"+s.Nom, "Service arrêté",
			fmt.Sprintf("Le service « %s » (démarrage automatique) s'est arrêté.", nom))
	}
}

// alertesDemarrage : compare avec demarrage-connu.json. Premier passage :
// la liste devient la référence, sans alerte. MarexGen lui-même est ignoré.
func (c *Collecteur) alertesDemarrage(programmes []ProgrammeDemarrage) {
	chemin := filepath.Join(c.dossier, "demarrage-connu.json")
	var connus []string
	brut, err := os.ReadFile(chemin)
	premier := errors.Is(err, os.ErrNotExist)
	if err == nil {
		if err := json.Unmarshal(brut, &connus); err != nil {
			log.Printf("collecte système : demarrage-connu.json illisible (%v) : référence refaite", err)
			premier = true
		}
	} else if !premier {
		log.Printf("collecte système : demarrage-connu.json : %v", err)
		return // ne jamais écraser une référence qu'on n'a pas pu lire
	}
	dejaVus := map[string]bool{}
	for _, cle := range connus {
		dejaVus[cle] = true
	}
	cles := make([]string, 0, len(programmes))
	for _, p := range programmes {
		cles = append(cles, p.Cle())
		if premier || dejaVus[p.Cle()] || strings.EqualFold(p.Nom, "MarexGen") {
			continue
		}
		c.alerter("demarrage:"+p.Cle(), "Nouveau programme au démarrage",
			fmt.Sprintf("« %s » se lance maintenant à l'ouverture de Windows (%s).", p.Nom, p.Source))
	}
	sort.Strings(cles)
	if sortie, err := json.MarshalIndent(cles, "", " "); err == nil {
		if err := EcrireAtomique(chemin, sortie); err != nil {
			log.Printf("collecte système : demarrage-connu.json : %v", err)
		}
	}
}

// ── alertes : une bulle par cause et par jour, mémorisées dans alertes.jsonl ──

// alerter : vrai si l'alerte est vraiment partie, faux si la limite
// d'une par cause et par jour l'a bloquée.
func (c *Collecteur) alerter(cause, titre, corps string) bool {
	return c.alerterCible(cause, "", titre, corps, "")
}

// alerterCible : comme alerter, avec cible de clic de la bulle
// (lot 16E : « gardien:<id> » ouvre Mon PC sur la panne ; la bulle
// n'a jamais de bouton Appliquer). Cible vide ou NotifierCible nil :
// bulle simple, comme avant.
func (c *Collecteur) alerterCible(cause, fait, titre, corps, cible string) bool {
	maintenant := c.maintenant()
	jour := maintenant.Format("2006-01-02")
	c.chargerAlertes(maintenant)
	c.mu.Lock()
	cle := jour + "|" + cause
	deja := c.alertes[cle]
	c.alertes[cle] = true
	if !deja {
		c.derniereAlerte = maintenant
	}
	c.mu.Unlock()
	if deja {
		return false
	}
	a := Alerte{Date: maintenant, Jour: jour, Cause: cause, Titre: titre, Corps: corps, Fait: fait}
	if err := c.ajouterLigne(filepath.Join(c.dossier, "alertes.jsonl"), a); err != nil {
		log.Printf("collecte système : alertes.jsonl : %v", err)
	}
	if cible != "" && c.NotifierCible != nil {
		c.NotifierCible(titre, corps, cible)
	} else if c.notifier != nil {
		c.notifier(titre, corps)
	}
	return true
}

// DerniereAlerte (lot 16C) : date de la dernière bulle d'alerte
// partie (zéro si aucune, alertes.jsonl relu au besoin). Sert à la
// priorité Gardien/rappel de la présence de SAM.
func (c *Collecteur) DerniereAlerte() time.Time {
	c.chargerAlertes(c.maintenant())
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.derniereAlerte
}

// dejaAlerteAujourdhui : cette cause a-t-elle déjà alerté aujourd'hui
// (mémoire + alertes.jsonl relu une fois) ?
func (c *Collecteur) dejaAlerteAujourdhui(cause string) bool {
	maintenant := c.maintenant()
	c.chargerAlertes(maintenant)
	c.mu.Lock()
	defer c.mu.Unlock()
	jour := maintenant.Format("2006-01-02") + "|"
	if c.alertes[jour+cause] {
		return true
	}
	// Cause terminée par « : » = famille (ex. « sante-appareil: » du
	// Gardien, qui ne connaît pas le nom utilisé par le 16B) : vraie
	// si une cause de la famille a déjà alerté aujourd'hui.
	if strings.HasSuffix(cause, ":") {
		for cle := range c.alertes {
			if strings.HasPrefix(cle, jour+cause) {
				return true
			}
		}
	}
	return false
}

// marquerAlerteAujourdhui : marque une cause comme alertée sans bulle
// (suppression de doublon 16B/Gardien, lot 16E).
func (c *Collecteur) marquerAlerteAujourdhui(cause string) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.alertes == nil {
		c.alertes = map[string]bool{}
	}
	c.alertes[c.maintenant().Format("2006-01-02")+"|"+cause] = true
}

// AlerterGardien (lot 16E) : alerte du Gardien par le même canal
// (une par cause et par jour, alertes.jsonl, cible de clic), sans
// doublon avec le 16B : fait16B est la cause 16B du même fait
// (« sante-imprimante-service », « sante-impression-bloquee »,
// « sante-appareil:<nom> », « sante-ecran-bleu ») ou "" si le 16B ne
// couvre pas ce fait. Si le 16B a déjà alerté ce fait aujourd'hui,
// pas de seconde bulle ; si le Gardien alerte le premier, la cause
// 16B est marquée pour qu'evaluerAlertesSante ne ré-alerte pas le
// même fait, y compris le lendemain et après un redémarrage (champ
// « fait » d'alertes.jsonl).
func (c *Collecteur) AlerterGardien(cause, fait16B, titre, corps, cible string) bool {
	if fait16B != "" && c.dejaAlerteAujourdhui(fait16B) {
		c.marquerAlerteAujourdhui(cause)
		return false
	}
	if !c.alerterCible(cause, fait16B, titre, corps, cible) {
		return false
	}
	if fait16B != "" {
		c.marquerAlerteAujourdhui(fait16B)
		c.mu.Lock()
		c.faitsGardien[fait16B] = true
		c.mu.Unlock()
	}
	return true
}

// dejaDitParGardien : ce fait daté a déjà eu sa bulle du Gardien. Vrai
// une seule fois : le prochain fait de même cause alertera de nouveau.
func (c *Collecteur) dejaDitParGardien(cause string) bool {
	c.chargerAlertes(c.maintenant())
	c.mu.Lock()
	defer c.mu.Unlock()
	deja := c.faitsGardien[cause]
	delete(c.faitsGardien, cause)
	return deja
}

// chargerAlertes : une fois, relit les alertes des 7 derniers jours (pas de
// seconde bulle le même jour après un redémarrage) et réécrit le fichier
// sans les plus anciennes.
func (c *Collecteur) chargerAlertes(maintenant time.Time) {
	c.mu.Lock()
	if c.alertesChargees {
		c.mu.Unlock()
		return
	}
	c.alertesChargees = true
	c.mu.Unlock()
	chemin := filepath.Join(c.dossier, "alertes.jsonl")
	f, err := os.Open(chemin)
	if err != nil {
		if !errors.Is(err, os.ErrNotExist) {
			log.Printf("collecte système : alertes.jsonl : %v", err)
		}
		return
	}
	limite := maintenant.AddDate(0, 0, -JoursActivite).Format("2006-01-02")
	var gardees [][]byte
	retirees := 0
	lecteur := bufio.NewScanner(f)
	lecteur.Buffer(make([]byte, 64*1024), 1<<20)
	c.mu.Lock()
	for lecteur.Scan() {
		ligne := append([]byte(nil), lecteur.Bytes()...)
		var a Alerte
		if json.Unmarshal(ligne, &a) != nil || a.Jour == "" {
			retirees++
			continue
		}
		if a.Jour < limite {
			retirees++
			continue
		}
		c.alertes[a.Jour+"|"+a.Cause] = true
		if a.Date.After(c.derniereAlerte) {
			c.derniereAlerte = a.Date
		}
		if a.Fait != "" {
			c.alertes[a.Jour+"|"+a.Fait] = true
			c.faitsGardien[a.Fait] = true
		}
		gardees = append(gardees, ligne)
	}
	c.mu.Unlock()
	errLecture := lecteur.Err()
	f.Close()
	if errLecture != nil || retirees == 0 {
		return
	}
	var tout []byte
	for _, l := range gardees {
		tout = append(tout, l...)
		tout = append(tout, '\n')
	}
	if err := EcrireAtomique(chemin, tout); err != nil {
		log.Printf("collecte système : alertes.jsonl : %v", err)
	}
}

// ── fichiers ─────────────────────────────────────────────────────────────────

var verrouFichiers sync.Mutex

// ajouterLigne : une ligne JSON en fin de fichier (dossier créé au besoin).
func (c *Collecteur) ajouterLigne(chemin string, v any) error {
	brut, err := json.Marshal(v)
	if err != nil {
		return err
	}
	verrouFichiers.Lock()
	defer verrouFichiers.Unlock()
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		return err
	}
	f, err := os.OpenFile(chemin, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644)
	if err != nil {
		return err
	}
	if _, err := f.Write(append(brut, '\n')); err != nil {
		f.Close()
		return err
	}
	return f.Close()
}

// EcrireAtomique : fichier .tmp puis renommage. Sous Windows le renommage
// échoue si un lecteur (l'agent, le pont) tient le fichier ouvert à cet
// instant : quelques essais espacés, comme le pont Python.
func EcrireAtomique(chemin string, donnees []byte) error {
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		return err
	}
	tmp := chemin + ".tmp"
	if err := os.WriteFile(tmp, donnees, 0o644); err != nil {
		return err
	}
	var err error
	for essai := 0; essai < 5; essai++ {
		if err = os.Rename(tmp, chemin); err == nil {
			return nil
		}
		time.Sleep(100 * time.Millisecond)
	}
	os.Remove(tmp)
	return err
}

func arrondi(x float64) float64 {
	if x < 0 {
		return 0
	}
	return float64(int64(x*10+0.5)) / 10
}

// nombre : écriture française (virgule décimale, 1 chiffre après).
func nombre(x float64) string {
	return strings.Replace(fmt.Sprintf("%.1f", x), ".", ",", 1)
}

// dureeLisible : « 3 j 4 h », « 2 h 15 min », « 12 min ».
func dureeLisible(d time.Duration) string {
	if d < 0 {
		d = 0
	}
	minutes := int64(d / time.Minute)
	jours, heures, mins := minutes/(24*60), (minutes/60)%24, minutes%60
	switch {
	case jours > 0:
		return fmt.Sprintf("%d j %d h", jours, heures)
	case heures > 0:
		return fmt.Sprintf("%d h %d min", heures, mins)
	default:
		return fmt.Sprintf("%d min", mins)
	}
}

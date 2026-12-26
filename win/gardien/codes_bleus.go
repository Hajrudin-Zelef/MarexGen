package gardien

// Lot 16E, partie A : traduction en français simple des codes
// d'écran bleu courants (au moins 20), avec les causes possibles et
// les vérifications à faire. Aucune réparation automatique pour les
// plantages, et on n'accuse jamais un pilote sans preuve : les
// causes sont des pistes, pas des certitudes.

import "fmt"

// codeBleuTraduit : nom technique Windows, explication, causes
// possibles et vérifications, en français simple.
type codeBleuTraduit struct {
	nom           string
	explication   string
	causes        string
	verifications string
}

var codesBleusConnus = map[uint32]codeBleuTraduit{
	0x0000000A: {
		nom:           "IRQL_NOT_LESS_OR_EQUAL",
		explication:   "Un pilote ou un composant a touché une zone mémoire interdite.",
		causes:        "Pilote défectueux ou incompatible, mémoire vive instable, matériel qui chauffe.",
		verifications: "Mettre les pilotes à jour par Windows Update, tester la mémoire avec l'outil de diagnostic mémoire de Windows, vérifier la température.",
	},
	0x0000001A: {
		nom:           "MEMORY_MANAGEMENT",
		explication:   "Windows a trouvé une erreur grave dans la gestion de la mémoire.",
		causes:        "Barrette de mémoire défectueuse, pilote qui abîme la mémoire, disque système en mauvais état.",
		verifications: "Tester la mémoire avec l'outil de diagnostic mémoire de Windows, vérifier l'état du disque, mettre les pilotes à jour.",
	},
	0x0000001E: {
		nom:           "KMODE_EXCEPTION_NOT_HANDLED",
		explication:   "Un programme du noyau de Windows a planté sans pouvoir se rattraper.",
		causes:        "Pilote défectueux, mémoire vive instable, antivirus ou logiciel de sécurité incompatible.",
		verifications: "Mettre les pilotes et l'antivirus à jour, tester la mémoire, noter si le plantage suit l'installation d'un logiciel.",
	},
	0x00000024: {
		nom:           "NTFS_FILE_SYSTEM",
		explication:   "Le système de fichiers du disque a rencontré une erreur grave.",
		causes:        "Disque en mauvais état, câble ou contrôleur de disque défaillant, mémoire vive instable.",
		verifications: "Sauvegarder les fichiers importants, vérifier l'état du disque, lancer une vérification du disque depuis Windows.",
	},
	0x0000003B: {
		nom:           "SYSTEM_SERVICE_EXCEPTION",
		explication:   "Un service du système a planté pendant un travail demandé par un programme.",
		causes:        "Pilote graphique ou réseau défectueux, mémoire vive instable, logiciel de sécurité incompatible.",
		verifications: "Mettre les pilotes à jour par Windows Update, tester la mémoire, vérifier si un logiciel récent est en cause.",
	},
	0x00000050: {
		nom:           "PAGE_FAULT_IN_NONPAGED_AREA",
		explication:   "Windows a cherché des données mémoire qui n'existaient pas.",
		causes:        "Mémoire vive défectueuse, pilote défectueux, antivirus incompatible, disque en mauvais état.",
		verifications: "Tester la mémoire avec l'outil de diagnostic mémoire de Windows, mettre les pilotes à jour, vérifier l'état du disque.",
	},
	0x0000007B: {
		nom:           "INACCESSIBLE_BOOT_DEVICE",
		explication:   "Windows n'a pas pu accéder au disque de démarrage.",
		causes:        "Réglage du contrôleur de disque changé, pilote de stockage manquant ou abîmé, disque défaillant.",
		verifications: "Vérifier que le disque est bien branché, ne pas changer les réglages du BIOS sans aide, faire vérifier le disque.",
	},
	0x0000007E: {
		nom:           "SYSTEM_THREAD_EXCEPTION_NOT_HANDLED",
		explication:   "Un fil d'exécution du système a planté sans pouvoir se rattraper.",
		causes:        "Pilote défectueux (souvent graphique, réseau ou audio), mémoire vive instable.",
		verifications: "Mettre les pilotes à jour par Windows Update, tester la mémoire, noter quel appareil était utilisé au moment du plantage.",
	},
	0x0000007F: {
		nom:           "UNEXPECTED_KERNEL_MODE_TRAP",
		explication:   "Le processeur a signalé une erreur que Windows n'a pas pu traiter.",
		causes:        "Mémoire vive défectueuse, processeur qui chauffe ou surcadencé, carte mère instable.",
		verifications: "Tester la mémoire, vérifier la température et la ventilation, retirer tout surcadençage.",
	},
	0x0000009F: {
		nom:           "DRIVER_POWER_STATE_FAILURE",
		explication:   "Un pilote n'a pas répondu pendant un changement d'état d'alimentation (veille, réveil, arrêt).",
		causes:        "Pilote d'un appareil qui gère mal la veille, appareil USB ou réseau qui bloque le réveil.",
		verifications: "Mettre les pilotes à jour par Windows Update, débrancher les appareils USB non indispensables pour tester, vérifier si le plantage arrive au réveil.",
	},
	0x000000BE: {
		nom:           "ATTEMPTED_WRITE_TO_READONLY_MEMORY",
		explication:   "Un pilote a essayé d'écrire dans une mémoire en lecture seule.",
		causes:        "Pilote défectueux ou incompatible, mémoire vive instable.",
		verifications: "Mettre les pilotes à jour par Windows Update, tester la mémoire.",
	},
	0x000000C2: {
		nom:           "BAD_POOL_CALLER",
		explication:   "Un pilote a mal utilisé la mémoire partagée du noyau.",
		causes:        "Pilote défectueux, logiciel de sécurité ou de réseau incompatible.",
		verifications: "Mettre les pilotes à jour, vérifier les logiciels de sécurité et de réseau installés récemment.",
	},
	0x000000D1: {
		nom:           "DRIVER_IRQL_NOT_LESS_OR_EQUAL",
		explication:   "Un pilote a touché une zone mémoire interdite pendant un traitement urgent.",
		causes:        "Pilote défectueux (souvent réseau ou graphique), mémoire vive instable.",
		verifications: "Mettre les pilotes à jour par Windows Update, tester la mémoire.",
	},
	0x000000EF: {
		nom:           "CRITICAL_PROCESS_DIED",
		explication:   "Un processus indispensable de Windows s'est arrêté.",
		causes:        "Fichiers système abîmés, disque en mauvais état, pilote ou logiciel qui a corrompu le système.",
		verifications: "Vérifier l'état du disque, installer les mises à jour Windows, sauvegarder les fichiers importants.",
	},
	0x000000F4: {
		nom:           "CRITICAL_OBJECT_TERMINATION",
		explication:   "Un élément indispensable de Windows s'est arrêté d'un coup.",
		causes:        "Disque système qui ne répond plus, fichiers système abîmés, mémoire vive défectueuse.",
		verifications: "Sauvegarder les fichiers importants, vérifier l'état du disque, tester la mémoire.",
	},
	0x00000101: {
		nom:           "CLOCK_WATCHDOG_TIMEOUT",
		explication:   "Un cœur du processeur n'a pas répondu à temps.",
		causes:        "Processeur qui chauffe ou surcadencé, pilote qui bloque le processeur, carte mère instable.",
		verifications: "Vérifier la température et la ventilation, retirer tout surcadençage, mettre les pilotes à jour.",
	},
	0x00000109: {
		nom:           "CRITICAL_STRUCTURE_CORRUPTION",
		explication:   "Une structure indispensable du noyau de Windows a été abîmée.",
		causes:        "Pilote qui écrit là où il ne faut pas, mémoire vive défectueuse.",
		verifications: "Mettre les pilotes à jour par Windows Update, tester la mémoire.",
	},
	0x00000116: {
		nom:           "VIDEO_TDR_FAILURE",
		explication:   "La carte graphique n'a pas répondu et Windows n'a pas pu la relancer.",
		causes:        "Pilote graphique défectueux, carte graphique qui chauffe, alimentation insuffisante.",
		verifications: "Mettre le pilote graphique à jour par Windows Update, vérifier la température et la ventilation.",
	},
	0x00000117: {
		nom:           "VIDEO_TDR_TIMEOUT_DETECTED",
		explication:   "La carte graphique a mis trop longtemps à répondre ; Windows l'a relancée (écran noir bref).",
		causes:        "Pilote graphique défectueux, carte graphique qui chauffe ou trop chargée.",
		verifications: "Mettre le pilote graphique à jour par Windows Update, vérifier la température, réduire la charge graphique pour tester.",
	},
	0x00000119: {
		nom:           "VIDEO_SCHEDULER_INTERNAL_ERROR",
		explication:   "Le planificateur graphique de Windows a rencontré une erreur interne.",
		causes:        "Pilote graphique défectueux, carte graphique instable.",
		verifications: "Mettre le pilote graphique à jour par Windows Update, vérifier la température de la carte graphique.",
	},
	0x00000124: {
		nom:           "WHEA_UNCORRECTABLE_ERROR",
		explication:   "Le matériel a signalé une erreur grave que Windows n'a pas pu corriger.",
		causes:        "Processeur, mémoire vive ou carte mère défaillant, surchauffe, surcadençage, alimentation instable.",
		verifications: "Vérifier la température et la ventilation, retirer tout surcadençage, tester la mémoire, faire vérifier le matériel si cela se répète.",
	},
	0x00000133: {
		nom:           "DPC_WATCHDOG_VIOLATION",
		explication:   "Un pilote a gardé le processeur trop longtemps sans le rendre.",
		causes:        "Pilote de stockage ou réseau défectueux, disque lent ou en mauvais état.",
		verifications: "Mettre les pilotes à jour par Windows Update, vérifier l'état du disque.",
	},
	0x00000139: {
		nom:           "KERNEL_SECURITY_CHECK_FAILURE",
		explication:   "Un contrôle de sécurité du noyau a détecté une donnée abîmée.",
		causes:        "Pilote défectueux, mémoire vive instable, logiciel incompatible.",
		verifications: "Mettre les pilotes à jour par Windows Update, tester la mémoire.",
	},
	0x00000141: {
		nom:           "VIDEO_ENGINE_TIMEOUT_DETECTED",
		explication:   "Un moteur de la carte graphique n'a pas répondu à temps ; Windows l'a relancé (écran noir bref).",
		causes:        "Pilote graphique défectueux, carte graphique qui chauffe ou trop chargée.",
		verifications: "Mettre le pilote graphique à jour par Windows Update, vérifier la température, réduire la charge graphique pour tester.",
	},
	0x00000154: {
		nom:           "UNEXPECTED_STORE_EXCEPTION",
		explication:   "Le magasin de données du noyau a rencontré une erreur inattendue.",
		causes:        "Disque système en mauvais état ou qui se déconnecte, pilote de stockage défectueux.",
		verifications: "Sauvegarder les fichiers importants, vérifier l'état et le branchement du disque, mettre les pilotes à jour.",
	},
	0xC000021A: {
		nom:           "STATUS_SYSTEM_PROCESS_TERMINATED",
		explication:   "Un processus indispensable de Windows s'est arrêté pendant le démarrage ou l'arrêt.",
		causes:        "Fichiers système abîmés, disque en mauvais état, logiciel de sécurité incompatible.",
		verifications: "Installer les mises à jour Windows, vérifier l'état du disque, sauvegarder les fichiers importants.",
	},
}

// TraduireCodeBleu : nom technique, causes possibles et
// vérifications pour un code d'écran bleu. Code inconnu : connu
// faux et textes génériques prudents (jamais accuser un pilote sans
// preuve).
func TraduireCodeBleu(code uint32) (nom, causes, verifications string, connu bool) {
	if t, ok := codesBleusConnus[code]; ok {
		return t.nom, t.causes, t.verifications, true
	}
	return fmt.Sprintf("code 0x%X", code),
		"Ce code n'est pas dans la liste des plantages courants : pilote, mémoire ou matériel peuvent être en cause.",
		"Installer les mises à jour Windows et les pilotes proposés par Windows Update, tester la mémoire, noter ce que faisait le PC au moment du plantage.",
		false
}

// explicationCodeBleu : phrase d'explication simple, ou générique.
func explicationCodeBleu(code uint32) string {
	if t, ok := codesBleusConnus[code]; ok {
		return t.explication
	}
	return "Windows s'est arrêté d'un coup pour se protéger (écran bleu)."
}

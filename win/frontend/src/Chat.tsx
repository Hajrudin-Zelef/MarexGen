// Écran de chat MarexGen (spec §4.2) : SEUL propriétaire des souscriptions
// « pont:* ». Contrat wails.ts : EventsOff retire TOUS les listeners d'un nom
// — un callback par nom et par écran — donc aucun autre composant ne
// s'abonne ; tout le monde reçoit ses données par props. Les événements
// conversationnels alimentent le réducteur Task 9 ; les réponses de commandes
// (pont:ok corrélées, routées par leur clé de charge : modeles, items, file,
// compacte, modele, session…) alimentent les panneaux et la barre de saisie.
//
// Rappel mécanisme ListerModeles (décision documentée, Task 10) : le binding
// Go ListerModeles() est un envoi sec (Promise<void>, win/app.go envoyer) ;
// la réponse du pont arrive en événement pont:ok {modeles: [{label,
// fournisseur, prioritaire}]} — le frontend consomme donc souscrire, jamais
// la valeur de retour (idem mémoire/contexte/compact/set_model/send).
import { useLayoutEffect, useCallback, useEffect, useReducer, useRef, useState } from 'react'
import { app, souscrire } from './wails'
import type { CarteApplisChoisies, EtatMiseAJour } from './wails'
import { modulesEteints as listeModulesEteints, type EtatModules } from './modules'
import { EVENEMENT_LICENCE } from './Licence'
import { ETAT_MAJ_VIDE, formaterTailleMAJ, lireEtatMAJ } from './mise-a-jour'
import type { SessionInfo } from './wails'
import type { Parametres as Reglages } from './parametres'
import {
  cyclePermission,
  memoriserPalette,
  memoriserTheme,
  parametresAmorce,
} from './parametres'
import type { PartageInfo } from './parametres'
import { etatInitial, scrollbackReducer } from './scrollback/reducteur'
import { commandeMedia } from './commandeMedia'
import { arreterTousMedias, piloterMedia } from './media'
import {
  MEMOIRE_PLEINE, basculerReflexion, etatReflexion, lireMode, lireSamagent, modeleDeLAlias, nomAlias,
  type ReglagesSession, type Samagent,
} from './samagent'
import ColonneReglages, { type ResultatCompactage } from './components/ColonneReglages'
import { arreter as arreterVoix, abonnerEtatVoix, lire as lireVoix, pause as pauseVoix, reprendre as reprendreVoix, texteALire, aUnMediaAutomatique, LECTURE_DIRECTE, type EtatVoix } from './voix'
import { viserPanne } from './gardien-cible'
import { texteSansEtapes } from './components/Etapes'
import { DetecteurSilence, estCommandeSlash, estStopOuMerci } from './parler'
import type { EvenementScrollback, MetaTour } from './scrollback/reducteur'
import type { EffetAutorisation } from './components/VoletAutorisation'

// Lot 19-5 : étape reportée (« Plus tard » ou volet sans réponse),
// représentée en carte à la fin du travail.
interface EtapeReportee { id: string; phrase: string; effets: EffetAutorisation[] }
// Lot 19-5 : recherche spontanée de SAM, carte sur l'accueil.
interface RechercheSpontanee {
  id: string
  sujet: string
  texte: string
  sources: Array<{ titre: string; url: string }>
}

function lireEffets(brut: unknown): EffetAutorisation[] {
  if (!Array.isArray(brut)) return []
  return brut.flatMap((e) => {
    if (!e || typeof e !== 'object') return []
    const o = e as Record<string, unknown>
    const phrase = typeof o.phrase === 'string' ? o.phrase : ''
    if (!phrase) return []
    return [{
      genre: typeof o.genre === 'string' ? o.genre : '',
      phrase,
      cibles: Array.isArray(o.cibles)
        ? o.cibles.filter((c): c is string => typeof c === 'string' && c !== '')
        : [],
    }]
  })
}
import Gel from './components/Gel'
import Sidebar from './components/Sidebar'
import PageAccueil, { ACCUEIL_VIDE, type DiscussionAReprendre } from './components/PageAccueil'
import ColonneDiscussions, { groupeDe, LISTE_LARGEUR, vraiesDiscussions } from './components/Discussions'
import ResumesMatin from './components/panneaux/ResumesMatin'
import PanneauOnglets from './components/PanneauOnglets'
import {
  ONGLETS_AGENDA,
  ONGLETS_MEMOIRE,
  ecrireOnglet,
  lireOnglet,
  nombreRetardAgenda,
} from './navigation'
import type { OngletAgenda, OngletMemoire, PageMenu } from './navigation'
import PoigneeRedim from './components/PoigneeRedim'
import Conversation from './components/Conversation'
import BarreSaisie from './components/BarreSaisie'
import Accueil from './components/Accueil'
import { SaisieVivante, creerSaisie } from './saisie'
import {
  activiteDe, humeurDe, sortieEnEchec, useEclair, useSommeil, type ActiviteRobot,
} from './etat-robot'
import VoletAutorisation from './components/VoletAutorisation'
import Guide, { type EtatSouris } from './components/Guide'
import Apercu from './components/Apercu'
import NavigateurDirect, { type DirectEtat } from './components/NavigateurDirect'
import PresenceBulle from './components/PresenceBulle'
import type { DemandeAutorisation } from './components/VoletAutorisation'
import type { BrowseStatut, CacheInfo, Competence, Depenses, ResultatDictee, ResultatVocal, SectionParametres, StatutDictee } from './parametres'
import { lireContenus } from './contenus'
import { ajouterFichiers, composerMessage, estCarteVoix, extraireBlocFichiers, extraireCartesFichier } from './pieces'
import type { Collage, Fichier } from './pieces'
import type { InfoFichier } from './wails'
import Memoire from './components/panneaux/Memoire'
import { normaliserNoteEvenement, type GroupeNotesClasseur } from './classeur'
import Parametres from './components/panneaux/Parametres'
import Aide from './components/panneaux/Aide'
import { analyserSlash } from './slash'
import type { AnalyseSlash } from './slash'
import type { Modele } from './components/panneaux/Modeles'
import Contexte from './components/panneaux/Contexte'
import Taches from './components/panneaux/Taches'
import Corpus from './components/panneaux/Corpus'
import { lireEtatCorpus, lireResultatsCorpus } from './corpus'
import type { EtatCorpus, ResultatCorpus } from './corpus'
import { extrairePropositions, libelleMessageUtilisateur, lireTaches } from './taches'
import type { Tache } from './taches'
import Rappels from './components/panneaux/Rappels'
import Agenda from './components/panneaux/Agenda'
import Notes from './components/panneaux/Notes'
import { lireAlertes, signalerAgenda } from './agenda'
import type { AlerteAgenda } from './agenda'
import Actualites from './components/panneaux/Actualites'
import MonPC from './components/panneaux/MonPC'
import Documents from './components/panneaux/Documents'
import { extrairePropositionDocument } from './documents'
import { joursResumes, normaliserResumePage, type ResumePage } from './resumes'
import { ETAT_MONPC_VIDE } from './monpc'
import type { EtatSante } from './monpc'
import { ETAT_ACTU_VIDE, compterNouvelles, fusionnerEtatActu, texteResume } from './actualites'
import type { ArticleActu, EtatActu } from './actualites'
import { fusionnerRappels, heureRappel, lireRappels } from './rappels'
import type { Rappel } from './rappels'
import type { InfoContexte } from './components/panneaux/Contexte'
import { Fond } from './components/panneaux/monpc-dessins'
import { useEffetsMonPC, useEntree } from './components/panneaux/monpc-effets'
import './chat.css'
import './menus.css'

export type Panneau = 'vitrine' | 'memoire' | 'contexte' | 'agenda' | 'taches' | 'corpus' | 'rappels' | 'notes' | 'actualites' | 'monpc' | 'resumes' | 'documents' | 'parametres' | 'profil' | 'preferences' | 'apropos' | 'aide' | null

const TITRES: Record<Exclude<Panneau, null>, string> = {
  vitrine: 'Accueil',
  memoire: 'Mémoire',
  contexte: 'Contexte',
  agenda: 'Agenda',
  taches: 'Tâches',
  corpus: 'Corpus',
  rappels: 'Rappels',
  notes: 'Notes',
  actualites: 'Actualités',
  monpc: 'Mon PC',
  resumes: 'Résumés du matin',
  documents: 'Documents',
  parametres: 'Paramètres',
  profil: 'Profil',
  preferences: 'Préférences',
  apropos: 'À propos de MarexGen',
  aide: 'Aide',
}

// lireBinding : un binding Go qui lève (runtime absent) ou ne renvoie pas de
// promesse devient une promesse — jamais d'exception dans un effet.
function lireBinding<T>(appel: () => Promise<T> | T): Promise<T> {
  try {
    return Promise.resolve(appel())
  } catch (e) {
    return Promise.reject(e)
  }
}

// séquences ANSI du backend (Sortie.write Brut : ligne/ligne_propre/statut
// partent avec DIM/BYELLOW… — RenduBrut, lui, envoie du markdown sans ANSI).
// oxlint-disable-next-line no-control-regex : \u001b est le but même de ce filtre
const ANSI = /\u001b\[[0-9;]*[A-Za-z]/g

function propre(texte: string): string {
  return texte.replace(ANSI, '')
}

export type ModeFenetre = 'complet' | 'compact' | 'mini' | 'guide'

// Zoom du mode compact : 70 à 160 %, pas de 10, mémorisé.
const CLE_ZOOM = 'marexgen:zoom-compact'
const CLE_ZOOM_TEXTE = 'marexgen:zoom-texte' // lot 19-39 : chat en grande fenêtre
const ZOOM_MIN = 70
const ZOOM_MAX = 160
function lireZoom(cle = CLE_ZOOM): number {
  try {
    const n = Number(localStorage.getItem(cle))
    if (Number.isFinite(n) && n >= ZOOM_MIN && n <= ZOOM_MAX) return n
  } catch {
    /* stockage indisponible */
  }
  return 100
}
function bornerZoom(n: number): number {
  return Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, Math.round(n / 10) * 10))
}
function pageDe(volet: Panneau): string {
  if (volet === null) return 'chat'
  if (volet === 'taches' || volet === 'rappels' || volet === 'notes') return 'agenda'
  return volet === 'contexte' || volet === 'corpus' ? 'memoire' : volet
}
const RETOUR_VERS: Record<string, string> = {
  chat: 'à la discussion', vitrine: 'à l’Accueil', agenda: 'à l’Agenda', memoire: 'à la Mémoire',
  documents: 'aux Documents', actualites: 'aux Actualités', monpc: 'à Mon PC', resumes: 'aux Résumés',
}
// Fenêtre complète plus étroite que ça : marges réduites.
const LARGEUR_ETROITE = 900
// Sous cette largeur, la liste des discussions laisse la place au chat.
const LARGEUR_LISTE = 1060
const CLE_LISTE_REPLIEE = 'marexgen:discussions-repliees'

// Lot 10 : fichiers lâchés sur la fenêtre (App.tsx tient l'unique abonnement
// Wails) ; n change à chaque dépôt, même pour les mêmes chemins.
export interface DepotFichiers {
  chemins: string[]
  contenus?: File[] // lus seulement si aucun chemin n'est utilisable
  n: number
}

interface ProprietesChat {
  surDeconnexion: () => void
  // true uniquement en reprise après actualisation (App) : un login frais
  // n'ouvre pas la dernière session, on reste sur l'accueil.
  reprise?: boolean
  depot?: DepotFichiers | null
  modeFenetre?: ModeFenetre
  opacite?: number
  surOpacite?: (n: number) => void
}

export default function Chat({ surDeconnexion, reprise = false, modeFenetre = 'complet', opacite = 100, surOpacite, depot = null }: ProprietesChat) {
  const compact = modeFenetre !== 'complet'
  const mini = modeFenetre === 'mini'
  const [etat, reduire] = useReducer(scrollbackReducer, undefined, etatInitial)
  // Lot 19-43 : SAM peut envoyer plus de 100 morceaux par seconde. Ils sont
  // réunis toutes les 32 ms, et toujours posés avant l'événement suivant.
  const tampon = useRef({ texte: '', pensee: {} as Record<string, string>, minuteur: 0, pose: 0 })
  const poser = useCallback(() => {
    const t = tampon.current
    window.clearTimeout(t.minuteur)
    const { texte: recu, pensee } = t
    Object.assign(t, { texte: '', pensee: {}, minuteur: 0, pose: performance.now() })
    if (recu) reduire({ type: 'texteDelta', texte: recu })
    if (Object.keys(pensee).length > 0) {
      setRaisonnements((avant) => {
        const suite = { ...avant }
        for (const [cle, plus] of Object.entries(pensee)) {
          suite[cle] = { texte: (avant[cle]?.texte ?? '') + plus, duree: avant[cle]?.duree }
        }
        return suite
      })
    }
  }, [])
  const poserBientot = useCallback(() => {
    const t = tampon.current
    if (t.minuteur) return
    const attente = t.pose + 32 - performance.now()
    if (attente <= 0) poser()
    else t.minuteur = window.setTimeout(poser, attente)
  }, [poser])
  const envoyer = useCallback((evenement: EvenementScrollback) => {
    if (evenement.type === 'texteDelta') {
      tampon.current.texte += evenement.texte
      poserBientot()
      return
    }
    poser()
    reduire(evenement)
  }, [poser, poserBientot])
  useEffect(() => () => window.clearTimeout(tampon.current.minuteur), [])
  const [enTour, setEnTour] = useState(false)
  // Lot 19-30 : humeur du robot (barre et accueil).
  const [activiteRobot, setActiviteRobot] = useState<ActiviteRobot>('reflechit')
  const [eclairRobot, montrerRobot] = useEclair('bonjour')
  const sortieEtape = useRef('')
  // Lot 19-4 : mise à jour — état tenu par Go (pastille, bandeau,
  // message « MarexGen est à jour » une fois). Aucun clic = rien.
  const [etatMaj, setEtatMaj] = useState<EtatMiseAJour>(ETAT_MAJ_VIDE)
  useEffect(() => {
    let vivant = true
    const relire = () => void lireEtatMAJ().then((e) => {
      if (vivant) setEtatMaj(e)
    })
    relire()
    let desabonner: (() => void) | undefined
    try {
      desabonner = souscrire('maj:etat', (d: EtatMiseAJour) => {
        if (vivant && d) setEtatMaj({ ...ETAT_MAJ_VIDE, ...d })
      })
    } catch {
      desabonner = undefined // hors WebView2 (tests)
    }
    const minuteur = window.setInterval(relire, 60_000)
    return () => {
      vivant = false
      desabonner?.()
      window.clearInterval(minuteur)
    }
  }, [])
  const [ouvrirLiensSignal, setOuvrirLiensSignal] = useState(0)
  // Lot 14c : navigateur en direct — état éphémère du tour, jamais dans le
  // scrollback, la session ni le transcript rechargé.
  const [direct, setDirect] = useState<DirectEtat | null>(null)
  const directMasque = useRef(false)
  // Lot 14d : page.py cité par SAM dans le flux du tour (queue pour un
  // « page.py » coupé entre deux texte_delta) — condition du sondage
  // EcranPageInfo ci-dessous, remis à zéro à chaque tour/session.
  const pageUtilisee = useRef(false)
  const queueTextePage = useRef('')
  const [godmodeAttente, setGodmodeAttente] = useState(false)
  const [godmodeActif, setGodmodeActif] = useState(false)
  const [bulleSysteme, setBulleSysteme] = useState<string | null>(null)
  const dernierEnvoiBrut = useRef('')
  const [zoom, setZoom] = useState(() => lireZoom())
  const [zoomTexte, setZoomTexte] = useState(() => lireZoom(CLE_ZOOM_TEXTE))
  const [zoomMontre, setZoomMontre] = useState(0) // change à chaque réglage : « 110 % » un instant
  useEffect(() => {
    if (zoomMontre === 0) return
    const minuteur = window.setTimeout(() => setZoomMontre(0), 1200)
    return () => window.clearTimeout(minuteur)
  }, [zoomMontre])
  const changerZoom = useCallback((n: number) => {
    const z = bornerZoom(n)
    setZoom(z)
    try {
      localStorage.setItem(CLE_ZOOM, String(z))
    } catch {
      /* stockage indisponible */
    }
  }, [])
  const [etroit, setEtroit] = useState(() => window.innerWidth < LARGEUR_ETROITE)
  const [listeSansPlace, setListeSansPlace] = useState(() => window.innerWidth < LARGEUR_LISTE)
  // Barre mini : notifications arrivées pendant la mise en barre.
  const [notifsMini, setNotifsMini] = useState(0)
  const [derniereNotif, setDerniereNotif] = useState('')
  const modeRef = useRef<ModeFenetre>(modeFenetre)
  useEffect(() => {
    modeRef.current = modeFenetre
  }, [modeFenetre])
  // Sortie du mode mini : compteur remis à zéro (ajustement pendant le
  // rendu, sans effet en cascade).
  const [modePrecedent, setModePrecedent] = useState<ModeFenetre>(modeFenetre)
  if (modePrecedent !== modeFenetre) {
    setModePrecedent(modeFenetre)
    if (modeFenetre !== 'mini') {
      setNotifsMini(0)
      setDerniereNotif('')
    }
  }
  const [souris, setSouris] = useState<EtatSouris | null>(null)
  const [suiteProposee, setSuiteProposee] = useState(false)
  const [file, setFile] = useState(0)
  const [relance, setRelance] = useState<number | null>(null) // tentative du dernier crash
  const [pontEpuise, setPontEpuise] = useState(false) // superviseur épuisé : bouton Relancer
  const [sessions, setSessions] = useState<SessionInfo[]>([])
  const [resumeNouveau, setResumeNouveau] = useState(false) // point sur « Résumés du matin »
  const [resumePage, setResumePage] = useState<ResumePage | null>(null)
  const [resumePageId, setResumePageId] = useState<string | null>(null)
  const [resumeChargement, setResumeChargement] = useState(false)
  const [resumeErreur, setResumeErreur] = useState('')
  const resumeAttenteRef = useRef(false)
  // Lot 19-37 : l'appli s'ouvre sur l'Accueil (la vitrine). Une actualisation
  // revient dans la discussion qui était ouverte.
  const [departChat] = useState(() => compact || (reprise && sessionMemorisee() !== null))
  const [panneau, setPanneau] = useState<Panneau>(departChat ? null : 'vitrine')
  const [resumeDemande, setResumeDemande] = useState(false) // « Refaire » cliqué, pas encore prêt
  // Point 12 : menu 6 entrées ; Agenda et Mémoire regroupent les
  // anciens volets en onglets, dernier onglet retrouvé après
  // redémarrage. ouvrirVolet est le chemin unique : menu, raccourcis,
  // notifications, résumé du matin, liens du chat, commandes SAM et
  // aide ouvrent tous le bon onglet par ici.
  const panneauRef = useRef<Panneau>(panneau) // M3 : lu dans les souscriptions (pas de stale)
  const [pageMenu, setPageMenu] = useState<PageMenu>(departChat ? 'chat' : 'accueil')
  const memoireAccueil = useRef(ACCUEIL_VIDE)
  // Lot 19-6 : modules au choix. État tenu par Go (modules.json liste
  // unique), relu au démarrage et à chaque modules:maj. Inconnu = tout
  // allumé. La carte des applis choisies suit la même mécanique.
  const [etatModules, setEtatModules] = useState<EtatModules | null>(null)
  const modulesEteints = listeModulesEteints(etatModules)
  const modulesEteintsRef = useRef<string[]>([])
  // Lot 19-42b : la page de recherche web est gardée prête en mémoire, une
  // fois MarexGen ouvert et calme.
  useEffect(() => {
    const attente = window.setTimeout(() => {
      if (modulesEteintsRef.current.includes('actualites')) return
      void app.RechercheWebPreparer?.().catch(() => undefined)
    }, 5000)
    return () => window.clearTimeout(attente)
  }, [])
  modulesEteintsRef.current = modulesEteints
  const [carteApplis, setCarteApplis] = useState<CarteApplisChoisies | null>(null)
  useEffect(() => {
    let vivant = true
    void app.ModulesEtat().then((e) => { if (vivant) setEtatModules(e) })
      .catch(() => undefined)
    // Applis choisies à l'installation : licence valable = Tools part
    // tout seul (une fois par session, côté Go) ; la carte le dit.
    void app.LancerApplisChoisies(false).then((c) => { if (vivant) setCarteApplis(c) })
      .catch(() => undefined)
    let desabonner: (() => void) | undefined
    try {
      desabonner = souscrire('modules:maj', (e: EtatModules) => {
        if (e && Array.isArray(e.modules)) setEtatModules(e)
      })
    } catch { /* hors WebView2 (tests) */ }
    // Licence activée depuis Paramètres > Ma licence : les applis
    // choisies partent et la carte apparaît sans redémarrer.
    const surLicence = () => {
      void app.LancerApplisChoisies(false).then((c) => { if (vivant) setCarteApplis(c) })
        .catch(() => undefined)
    }
    window.addEventListener(EVENEMENT_LICENCE, surLicence)
    return () => {
      vivant = false
      desabonner?.()
      window.removeEventListener(EVENEMENT_LICENCE, surLicence)
    }
  }, [])
  // Sondage de la carte des applis pendant l'installation (~2 s) ;
  // arrêté dès qu'elle n'est plus visible.
  const carteApplisVisible = carteApplis?.visible === true
  useEffect(() => {
    if (!carteApplisVisible) return
    const minuteur = window.setInterval(() => {
      void app.ApplisChoisiesCarte().then(setCarteApplis).catch(() => undefined)
    }, 2000)
    return () => window.clearInterval(minuteur)
  }, [carteApplisVisible])
  const [ongletAgenda, setOngletAgenda] = useState<OngletAgenda>(() =>
    lireOnglet('agenda', ONGLETS_AGENDA, 'agenda'),
  )
  const [ongletMemoire, setOngletMemoire] = useState<OngletMemoire>(() =>
    lireOnglet('memoire', ONGLETS_MEMOIRE, 'memoire'),
  )
  const [agendaMontee, setAgendaMontee] = useState(false)
  const [memoireMontee, setMemoireMontee] = useState(false)
  if ((panneau === 'agenda' || panneau === 'taches' || panneau === 'rappels' || panneau === 'notes') && !agendaMontee) {
    setAgendaMontee(true)
  }
  if (
    (panneau === 'memoire' || panneau === 'contexte' || panneau === 'corpus') &&
    !memoireMontee
  ) {
    setMemoireMontee(true)
  }
  // Lot 19-40 : pages visitées, pour « Retour ». Les onglets d'une même page
  // comptent pour une ; l'Accueil est le départ, il vide la pile.
  const [pile, setPile] = useState<Panneau[]>([])
  const montrerVolet = useCallback((volet: Panneau) => {
    // Lot 19-6 : un module éteint n'a pas de page (menu, raccourcis,
    // notifications, liens du chat passent tous par ici).
    const moduleDuVolet: Partial<Record<Exclude<Panneau, null>, string>> = {
      documents: 'documents',
      agenda: 'agenda', taches: 'agenda', rappels: 'agenda', notes: 'agenda',
      actualites: 'actualites', monpc: 'monpc', resumes: 'agenda',
    }
    if (volet && moduleDuVolet[volet] &&
        modulesEteintsRef.current.includes(moduleDuVolet[volet] as string)) {
      setPageMenu('chat')
      setPanneau(null)
      return
    }
    if (volet === 'agenda' || volet === 'taches' || volet === 'rappels' || volet === 'notes') {
      setOngletAgenda(volet)
      ecrireOnglet('agenda', volet)
      setPageMenu('agenda')
    } else if (volet === 'memoire' || volet === 'contexte' || volet === 'corpus') {
      setOngletMemoire(volet)
      ecrireOnglet('memoire', volet)
      setPageMenu('memoire')
    } else if (volet === 'documents' || volet === 'actualites' || volet === 'monpc' || volet === 'resumes') {
      setPageMenu(volet)
      if (volet === 'resumes') {
        setResumePage(null)
        setResumePageId(null)
        setResumeChargement(false)
        setResumeErreur('')
        resumeAttenteRef.current = false
      }
    } else if (volet === 'vitrine') {
      setPageMenu('accueil')
    } else if (volet === null) {
      setPageMenu('chat')
    }
    // Paramètres/Profil/Préférences/À propos/Aide : la page du menu
    // derrière ne change pas.
    setPanneau(volet)
  }, [])
  const ouvrirVolet = useCallback((volet: Panneau) => {
    const depuis = panneauRef.current
    if (volet === 'vitrine') setPile([])
    else if (pageDe(depuis) !== pageDe(volet)) setPile((avant) => [...avant.slice(-19), depuis])
    panneauRef.current = volet
    montrerVolet(volet)
  }, [montrerVolet])
  const reculer = useCallback(() => {
    const avant = pile[pile.length - 1] ?? null
    setPile(pile.slice(0, -1))
    panneauRef.current = avant
    montrerVolet(avant)
  }, [pile, montrerVolet])
  // Chat choisi dans la barre ou la liste : un nouveau départ, sans Retour.
  const allerAuChat = useCallback(() => {
    ouvrirVolet(null)
    setPile([])
  }, [ouvrirVolet])
  const ouvrirPage = useCallback(
    (page: PageMenu) => {
      if (page === 'accueil') ouvrirVolet('vitrine')
      else if (page === 'chat') ouvrirVolet(null)
      else if (page === 'agenda') ouvrirVolet(ongletAgenda)
      else if (page === 'memoire') ouvrirVolet(ongletMemoire)
      else ouvrirVolet(page)
    },
    [ongletAgenda, ongletMemoire, ouvrirVolet],
  )
  const demanderResume = useCallback((id: string) => {
    if (!id) return
    setResumePageId(id)
    setResumePage(null)
    setResumeChargement(true)
    setResumeErreur('')
    resumeAttenteRef.current = true
    try {
      void Promise.resolve(app.LireResume(id)).catch(() => {
        resumeAttenteRef.current = false
        setResumeChargement(false)
        setResumeErreur("Le résumé n'a pas pu être demandé.")
      })
    } catch {
      resumeAttenteRef.current = false
      setResumeChargement(false)
      setResumeErreur("Le résumé n'a pas pu être demandé.")
    }
  }, [])
  useEffect(() => {
    if (panneau !== 'resumes' || resumePageId) return
    const premier = joursResumes(sessions)[0]
    if (premier) demanderResume(premier.session.id)
  }, [panneau, sessions, resumePageId, demanderResume])

  const [sectionParametres, setSectionParametres] = useState<SectionParametres>('apparence')
  useEffect(() => {
    const moduleDeSection: Partial<Record<SectionParametres, string>> = {
      actualites: 'actualites', monpc: 'monpc',
      documents: 'documents', alertes: 'agenda',
    }
    const module = moduleDeSection[sectionParametres]
    if (module && modulesEteints.includes(module)) {
      setSectionParametres('modules')
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [etatModules])
  // Historique des sections visitées (pile bornée) : Retour revient à la
  // précédente sans toucher à la disposition en onglets.
  const [historiqueSections, setHistoriqueSections] = useState<SectionParametres[]>([])

  const allerSection = useCallback(
    (section: SectionParametres, raz = false) => {
      if (raz) {
        setHistoriqueSections([])
      } else if (sectionParametres !== section) {
        setHistoriqueSections((h) => [...h.slice(-19), sectionParametres])
      }
      setSectionParametres(section)
    },
    [sectionParametres],
  )

  const retourSection = useCallback(() => {
    const precedent = historiqueSections[historiqueSections.length - 1]
    if (precedent === undefined) return
    setSectionParametres(precedent)
    setHistoriqueSections(historiqueSections.slice(0, -1))
  }, [historiqueSections])
  const [modeles, setModeles] = useState<Modele[] | null>(null)
  const [memoire, setMemoire] = useState<string[]>([])
  // Lot 9 : tâches + propositions de l'agent (ajoutées seulement au clic).
  const [taches, setTaches] = useState<Tache[]>([])
  const tachesRef = useRef<Tache[]>([])
  const [propositions, setPropositions] = useState<string[]>([])
  const texteTour = useRef('') // réponse du tour en cours (détection des propositions)
  // Lot 11 : corpus de documents.
  const [corpus, setCorpus] = useState<EtatCorpus | null>(null)
  const [resultatsCorpus, setResultatsCorpus] = useState<ResultatCorpus[] | null>(null)
  // Lot 12 : rappels (liste du panneau + bandeau des rappels arrivés) et
  // raccourci global (réglé dans le panneau Rappels).
  const [rappels, setRappels] = useState<Rappel[]>([])
  // Lot 17 : actualités — état affiché, état en attente pendant la
  // lecture (bouton « N nouvelles », la liste ne saute jamais).
  const [actuEtat, setActuEtat] = useState<EtatActu>(ETAT_ACTU_VIDE)
  const [actuEnAttente, setActuEnAttente] = useState<EtatActu | null>(null)
  // Lot 17-bis : la page Actualités, une fois ouverte, reste montée
  // (cachée) quand on revient au chat — onglet, sous-filtre et position
  // de défilement retrouvés au retour, dans la même ouverture de l'app.
  const [actuMontee, setActuMontee] = useState(false)
  if (panneau === 'actualites' && !actuMontee) setActuMontee(true)
  // Lot 16A : même mécanique pour la page « Mon PC » (montée une fois,
  // cachée derrière le chat, sections dépliées et position retrouvées).
  const [monpcEtat, setMonpcEtat] = useState<EtatSante>(ETAT_MONPC_VIDE)
  const [monpcMontee, setMonpcMontee] = useState(false)
  if (panneau === 'monpc' && !monpcMontee) setMonpcMontee(true)
  // Lot 18-2 : volet Documents (formulaire, suivi), même mécanique
  // page pleine montée une fois. Proposition de texte de SAM pour un
  // champ du document, montrée dans le volet avant acceptation.
  const [documentsMontee, setDocumentsMontee] = useState(false)
  if (panneau === 'documents' && !documentsMontee) setDocumentsMontee(true)
  const [propositionDocument, setPropositionDocument] = useState<string | null>(null)
  // Lot 18-4 B : document à ouvrir depuis une échéance de l'agenda
  // (prérempli, ou brouillon du rapport de la semaine préparé).
  const [demandeDocument, setDemandeDocument] = useState<{
    cle: number; type: string; donnees?: Record<string, unknown>; brouillonId?: string
    document?: Record<string, unknown>
  } | null>(null)
  // Lot 18-5 B : rendez-vous prérempli depuis une visite de contrat.
  const [demandeAgenda, setDemandeAgenda] = useState<{
    cle: number; visite: Record<string, unknown>
  } | null>(null)
  const [reponseSam, setReponseSam] = useState('') // dernière réponse, pour la colonne SAM du Tableur
  // Pages pleines (Actualités, Mon PC) : le chat est caché et inerte
  // derrière, l'entrée de la page est active à la place d'« Accueil ».
  // L'Agenda aussi : une semaine ne tient pas dans un volet. En fenêtre
  // compacte il reste un volet, sinon il n'y serait plus accessible.
  const enVitrine = panneau === 'vitrine'
  const agendaPlein = !compact && (panneau === 'agenda' || panneau === 'taches'
    || panneau === 'rappels' || panneau === 'notes')
  // Lot 18-4 B : Mémoire en page entière comme l'Agenda ; en fenêtre
  // compacte elle reste un volet.
  const memoirePleine = !compact && (panneau === 'memoire'
    || panneau === 'contexte' || panneau === 'corpus')
  const pagePleine = panneau === 'vitrine' || panneau === 'actualites' || panneau === 'monpc'
    || panneau === 'resumes' || panneau === 'documents' || agendaPlein || memoirePleine
  // En fenêtre compacte, pas de barre latérale donc pas de retour depuis
  // une page pleine — on la quitte (le chat compact reprend).
  if (compact && pagePleine) {
    setPanneau(null)
    setPile([])
    if (pageMenu !== 'chat') setPageMenu('chat')
  }
  const actuEtatRef = useRef<EtatActu>(ETAT_ACTU_VIDE)
  const [rappelsDus, setRappelsDus] = useState<Rappel[]>([])
  // Lot 18-4 A : alertes agenda (bannière Ouvrir/Fait/Reporter) et
  // nombre d'échéances en retard pour la pastille.
  const [alertesAgenda, setAlertesAgenda] = useState<AlerteAgenda[]>([])
  const [retardsAgenda, setRetardsAgenda] = useState(0)
  const montrerAlertes = useCallback((brut: unknown) => {
    const nouvelles = lireAlertes(brut)
    if (nouvelles.length === 0) return
    setAlertesAgenda((avant) => {
      const ids = new Set(avant.map((a) => a.id))
      return [...avant, ...nouvelles.filter((a) => !ids.has(a.id))]
    })
  }, [])
  const [raccourci, setRaccourci] = useState({ valeur: '', erreur: '' })
  const [contexte, setContexte] = useState<InfoContexte | null>(null)
  const [saisie] = useState(creerSaisie)
  const setTexteSaisi = saisie.ecrire
  const [parametres, setParametres] = useState<Reglages>(parametresAmorce)
  const [webSearch, setWebSearch] = useState(parametres.web_defaut)
  const [permission, setPermission] = useState(parametres.permission)
  const parametresInitialises = useRef(false)
  const actionUtilisateur = useRef(false) // une action précède une réponse de lecture
  const lectureInitiale = useRef(true)    // ParametresLire pas encore résolu
  const ecritureParametres = useRef<Promise<unknown>>(Promise.resolve())
  // Lot 19-33 : colonne de la clé à molette et réglages de cette discussion.
  const [reglagesOuverts, setReglagesOuverts] = useState(false)
  const [reglagesSession, setReglagesSession] = useState<ReglagesSession>({})
  const [compactage, setCompactage] = useState<ResultatCompactage | 'en-cours' | null>(null)
  const [numeroDiscussion, setNumeroDiscussion] = useState(0)
  const [memoireVue, setMemoireVue] = useState(false) // « presque pleine » fermé
  const [fichiers, setFichiers] = useState<Fichier[]>([])
  // Lot 14j-1 : identifiants Go des fichiers déjà joints/vus, par chemin ; et
  // aperçu ouvert (état éphémère, jamais dans la session).
  const [fichiersConnus, setFichiersConnus] = useState<Record<string, Fichier>>({})
  const [apercu, setApercu] = useState<{ fichier: Fichier; images?: Fichier[] } | null>(null)
  // Lot 14k : VLC présent (bouton « Lire dans VLC ») et lecture automatique
  // seulement après un tour fini dans cette fenêtre (jamais à la réouverture).
  const [vlcDispo, setVlcDispo] = useState(false)
  const [lectureAuto, setLectureAuto] = useState(false)
  // Lot 14l : état du moteur vocal, erreur affichée, et repères du tour.
  const [voixEtat, setVoixEtat] = useState<EtatVoix>({ id: null, etat: 'arret', erreur: null })
  const [erreurVoix, setErreurVoix] = useState<string | null>(null)
  const [reactions, setReactions] = useState<Record<string, 1 | -1>>({})
  // Lot 19-20 : notes du classeur prises après une réponse (ligne
  // « 📝 Noté dans : … » + Annuler), limite une fois, fiche à ouvrir.
  const [notesClasseur, setNotesClasseur] = useState<GroupeNotesClasseur[]>([])
  const [limiteClasseur, setLimiteClasseur] = useState('')
  const [ficheClasseurDemandee, setFicheClasseurDemandee] = useState<string | null>(null)
  const [classeurVersion, setClasseurVersion] = useState(0)
  // Lot 14m-bis : colonne Raisonnement (texte à part, jamais dans la réponse).
  const [metas, setMetas] = useState<Record<string, MetaTour>>({}) // « Données » des réponses relues
  const [raisonnements, setRaisonnements] = useState<Record<string, { texte: string; duree?: number }>>({})
  const [colonneRaisonnement, setColonneRaisonnement] = useState<string | null>(null)
  const colonneAuto = useRef(false)
  const colonneFermeeTour = useRef(false)
  const debutRaisonnement = useRef<number | null>(null)
  const [dureeRaisonnement, setDureeRaisonnement] = useState(0)
  const zoneRaisonnementRef = useRef<HTMLDivElement | null>(null)
  const suiviRaisonnement = useRef(true)
  const fermerColonneRaisonnement = useCallback((manuelle: boolean) => {
    if (manuelle) colonneFermeeTour.current = true
    colonneAuto.current = false
    setColonneRaisonnement(null)
  }, [])
  const reactionsRef = useRef<Record<string, 1 | -1>>({})
  const parametresRef = useRef(parametres)
  const erreurTourRef = useRef(false)
  useEffect(() => {
    parametresRef.current = parametres
  }, [parametres])
  const memoriserFichiersConnus = useCallback((liste: Fichier[]) => {
    setFichiersConnus((avant) => {
      const suite = { ...avant }
      for (const f of liste) {
        if (f.chemin) suite[f.chemin] = { ...f }
      }
      return suite
    })
  }, [])
  // Lot 14j-2 : résout des chemins déjà enregistrés par Go (cartes fichier
  // de tour_fin / session rouverte) en identifiants d'aperçu.
  const resoudreFichiers = useCallback((chemins: string[]) => {
    const uniques = [...new Set(chemins.filter((c) => typeof c === 'string' && c))]
    for (let i = 0; i < uniques.length; i += 20) {
      const lot = uniques.slice(i, i + 20)
      void Promise.resolve()
        .then(() => app.DecrireFichiers(lot))
        .then((infos) => {
          if (!Array.isArray(infos)) return
          memoriserFichiersConnus(infos.slice(0, lot.length).map((info, k) => ({
            nom: info.nom,
            taille: info.taille,
            chemin: lot[k],
            erreur: info.erreur ?? (info.id ? undefined : 'chemin non autorisé'),
            id: info.id,
            dossier: info.dossier,
            executable: info.executable,
          })))
        })
        .catch(() => undefined)
    }
  }, [memoriserFichiersConnus])
  const [collage, setCollage] = useState<Collage | null>(null) // lot 10 : texte copié
  const [avisSaisie, setAvisSaisie] = useState<string | null>(null)
  const [skillsActifs, setSkillsActifs] = useState<string[]>([])
  const skillsRef = useRef<string[]>([]) // M5 : valeur fraîche synchrone (double-clic)
  const [competences, setCompetences] = useState<Competence[] | null>(null)
  const [autorisation, setAutorisation] = useState<DemandeAutorisation | null>(null)
  // Lot 19-5 : cartes de fin (étapes reportées), cartes accueil
  // (recherche spontanée), bandeau de migration Plan → Auto.
  const [etapesReportees, setEtapesReportees] = useState<EtapeReportee[]>([])
  const [recherchesSpontanees, setRecherchesSpontanees] = useState<RechercheSpontanee[]>([])
  const [migrationFermee, setMigrationFermee] = useState(false)
  const [depenses, setDepenses] = useState<Depenses | null>(null)
  const [coffre, setCoffre] = useState<boolean | null>(null)
  const [cache, setCache] = useState<CacheInfo | null>(null)
  const [navigateurs, setNavigateurs] = useState<string[] | null>(null)
  const [browse, setBrowse] = useState<BrowseStatut | null>(null)
  const [partage, setPartage] = useState<PartageInfo | null>(null)
  const [statutDictee, setStatutDictee] = useState<StatutDictee | null>(null)
  const [dicteeEnCours, setDicteeEnCours] = useState(false)
  // Lot 14n : « Parler à SAM ».
  const [etatParler, setEtatParler] = useState<'repos' | 'ecoute' | 'transcription' | 'reflexion' | 'reponse' | 'accord'>('repos')
  const [messageParler, setMessageParler] = useState('')
  const [niveauMicro, setNiveauMicro] = useState(0)
  const etatParlerRef = useRef(etatParler)
  const fenetreAvantParler = useRef<{ cacheAvant: boolean; modeAvant: string } | null>(null)
  const parlerTourRef = useRef(false)
  const fluxMicroRef = useRef<{ arreter: () => void } | null>(null)
  const minuteursParler = useRef<number[]>([])
  const minuteurMessageParler = useRef<number | null>(null)
  const enTourRef = useRef(false)
  const autorisationRef = useRef<DemandeAutorisation | null>(null)
  const godmodeAttenteRef = useRef(false)
  const suiteProposeeRef = useRef(false)
  const dicteeEnCoursRef = useRef(false)
  const voixEtatRef = useRef('arret')
  const demarrerEcouteParlerRef = useRef<() => void>(() => undefined)
  const [debutDictee, setDebutDictee] = useState<number | null>(null)
  const [erreurDictee, setErreurDictee] = useState<string | null>(null)
  const [sessionActive, setSessionActive] = useState<string | null>(null)
  const [suppression, setSuppression] = useState<{
    id: string
    titre: string
    nombre: number | null
  } | null>(null)
  // M4 : ref stable + focus à l'ouverture seulement (une callback-ref inline
  // rejouerait focus() à chaque rendu : texte_delta, tour_fin, refresh…).
  const refCarteModale = useRef<HTMLDivElement | null>(null)
  useEffect(() => {
    if (panneau === 'parametres') refCarteModale.current?.focus()
  }, [panneau])

  const rafraichirSessions = useCallback(async () => {
    try {
      setSessions(await app.ListerSessions())
    } catch {
      // Pont momentanément indisponible (démarrage, crash, mock en panne) :
      // on garde la dernière liste connue et on ne propage surtout pas un
      // rejet non géré (les erreurs de tour/commande sont déjà signalées
      // par leurs propres handlers).
    }
  }, [])

  const ouvrirSession = useCallback((id: string) => {
    arreterTousMedias()
    arreterVoix()
    setLectureAuto(false)
    memoriserSession(id)
    app.OuvrirSession(id)
  }, [])

  // ── largeurs redimensionnables (persistées) : colonne + panneau latéral ──
  function lireLargeur(cle: string, defaut: number, min: number, max: number): number {
    try {
      const brut = localStorage.getItem(cle)
      if (brut === null || brut.trim() === '') return defaut
      const v = Number(brut)
      return Number.isFinite(v) ? Math.min(max, Math.max(min, v)) : defaut
    } catch {
      return defaut
    }
  }

  function ecrireLargeur(cle: string, valeur: number, min: number, max: number): number {
    const bornee = Math.min(max, Math.max(min, Math.round(valeur)))
    try {
      localStorage.setItem(cle, String(bornee))
    } catch {
      // Stockage indisponible : largeur de session seulement.
    }
    return bornee
  }

  const [largeurPanneau, setLargeurPanneau] = useState(() =>
    lireLargeur('marexgen:panneau-largeur', 340, 260, 640),
  )
  const [largeurListe, setLargeurListe] = useState(() =>
    lireLargeur('marexgen:discussions-largeur', LISTE_LARGEUR.defaut, LISTE_LARGEUR.min, LISTE_LARGEUR.max),
  )
  const changerLargeurListe = useCallback((n: number) => {
    setLargeurListe(ecrireLargeur('marexgen:discussions-largeur', n, LISTE_LARGEUR.min, LISTE_LARGEUR.max))
  }, [])
  const [listeRepliee, setListeRepliee] = useState(() => {
    try {
      return localStorage.getItem(CLE_LISTE_REPLIEE) === '1'
    } catch {
      return false
    }
  })
  const replierListe = useCallback((repliee: boolean) => {
    setListeRepliee(repliee)
    try {
      localStorage.setItem(CLE_LISTE_REPLIEE, repliee ? '1' : '0')
    } catch {
      // Stockage indisponible : pour cette fois seulement.
    }
  }, [])
  const changerLargeurPanneau = useCallback((n: number) => {
    setLargeurPanneau(ecrireLargeur('marexgen:panneau-largeur', n, 260, 640))
  }, [])

  // ── reprise après actualisation : la session active est mémorisée en local
  // (id seul, jamais de contenu) et rouverte au montage — avec la connexion
  // retenue côté Go (App.tsx), l'actualisation reste sur la page en cours.
  function memoriserSession(id: string | null) {
    try {
      if (id) localStorage.setItem('marexgen:session_active', id)
      else localStorage.removeItem('marexgen:session_active')
    } catch {
      // Stockage indisponible : pas de reprise, sans crash.
    }
  }

  function sessionMemorisee(): string | null {
    try {
      return localStorage.getItem('marexgen:session_active')
    } catch {
      return null
    }
  }

  // ── paramètres (socle lot 1) ──
  // appliquerParametres : recale l'UI sur l'objet validé par le pont ; les
  // bascules de session (web/permission) ne prennent leur valeur qu'à la
  // PREMIÈRE application — ensuite elles suivent les actions de l'utilisateur.
  // Le miroir localStorage du thème/palette n'est écrit QUE par une action
  // utilisateur (une lecture en timeout renvoyant les défauts ne l'écrase pas).
  const appliquerParametres = useCallback((p: Reglages) => {
    setParametres(p)
    // Mirroirs locaux : uniquement depuis une VRAIE réponse du pont (jamais
    // les défauts de timeout — ParametresLire rend null en cas d'échec).
    memoriserTheme(p.theme)
    memoriserPalette(p.palette)
    setSkillsActifs(Array.isArray(p.skills_actifs) ? [...p.skills_actifs] : [])
    skillsRef.current = Array.isArray(p.skills_actifs) ? [...p.skills_actifs] : []
    if (!parametresInitialises.current) {
      parametresInitialises.current = true
      setWebSearch(Boolean(p.web_defaut))
      setPermission(String(p.permission || 'auto'))
    }
  }, [])

  // changerParametre : application optimiste immédiate (thème/palette sans
  // attendre l'aller-retour) puis persistance pont SÉRIALISÉE (deux clics
  // rapides ne peuvent pas arriver dans le désordre : chaque écriture attend
  // la précédente). La réponse settings_set recale sur la vérité validée.
  const changerParametre = useCallback((cle: string, valeur: unknown) => {
    actionUtilisateur.current = true
    setParametres((prec) => (prec ? ({ ...prec, [cle]: valeur } as Reglages) : prec))
    if (cle === 'web_defaut' && typeof valeur === 'boolean') setWebSearch(valeur)
    if (cle === 'permission' && typeof valeur === 'string') setPermission(valeur)
    if (cle === 'skills_actifs' && Array.isArray(valeur)) {
      const noms = (valeur as unknown[]).filter((s): s is string => typeof s === 'string')
      setSkillsActifs(noms)
      skillsRef.current = [...noms]
    }
    if (cle === 'theme' && typeof valeur === 'string') memoriserTheme(valeur)
    if (cle === 'palette' && typeof valeur === 'string') memoriserPalette(valeur)
    if (cle === 'navigateur_direct' && valeur === false) {
      directMasque.current = true
      setDirect(null)
    }
    if (cle === 'page_sans_fenetre' && valeur === false) {
      setDirect((avant) => (avant?.source === 'page' ? null : avant))
    }
    ecritureParametres.current = ecritureParametres.current
      .catch(() => undefined)
      .then(() => app.ParametresEcrire(cle, valeur))
      .then(() => {
        // Le pont a refait sa liste de modèles sans l'annoncer : la relire,
        // sinon le sélecteur du chat garde les anciens.
        if (cle === 'fournisseurs' || cle === 'samagent' || cle === 'mode_agent') app.ListerModeles()
      })
      .catch(() => undefined)
  }, [])

  // ── routage des réponses de commandes (pont:ok, corrélées par id côté Go) ──
  // Une clé de charge = une commande : modeles (list_models), items
  // (memory_list), file (send mis en file §7.5), session (new_session —
  // faire_new_session n'émet PAS session_chargee), compacte (compact),
  // renomme (rename_session) / supprime STRING (delete_session) → refresh de
  // la liste (Fix A revue : bindings secs, refresh à la réponse du pont),
  // ajoute / supprime_memo NOMBRE (memory_add/memory_delete) → refresh
  // mémoire. Revue finale : memory_delete répond supprime_memo (le numéro) et
  // non plus le TEXTE du mémo — une chaîne serait routée comme une session,
  // laissant le panneau Mémoire périmé. supprime reste exclusivement session.
  // L'ok vide (send direct, stop, continue) : rien à faire.
  const surOK = useCallback(
    (d: Record<string, unknown>) => {
      if (d.resume_page && typeof d.resume_page === 'object') {
        const page = normaliserResumePage(d.resume_page)
        if (page) {
          setResumePage(page)
          setResumePageId(page.id)
          setResumeErreur('')
          setResumeNouveau(false) // il est à l'écran
        } else {
          setResumeErreur("Le résumé reçu n'est pas lisible.")
        }
        setResumeChargement(false)
        resumeAttenteRef.current = false
        return
      }
      if (d.corpus && typeof d.corpus === 'object') {
        setCorpus(lireEtatCorpus(d.corpus))
        return
      }
      if (Array.isArray(d.corpus_resultats)) {
        setResultatsCorpus(lireResultatsCorpus(d.corpus_resultats))
        return
      }
      if (Array.isArray(d.rappels)) {
        setRappels(lireRappels(d.rappels))
        return
      }
      if (Array.isArray(d.taches)) {
        const liste = lireTaches(d.taches)
        tachesRef.current = liste
        setTaches(liste)
        signalerAgenda()
        return
      }
      if (d.parametres && typeof d.parametres === 'object') {
        // Toute donnée du pont est plus fraîche que la lecture initiale en vol :
        // la résolution tardive de ParametresLire ne doit pas l'écraser.
        lectureInitiale.current = false
        if (d.source === 'lecture') {
          // Lecture initiale : son payload peut être périmé si l'utilisateur a
          // déjà agi. On ne l'applique que sans action.
          if (!actionUtilisateur.current) {
            appliquerParametres(d.parametres as Reglages)
          }
        } else {
          // Réponse d'écriture (settings_set) ou d'autorisation (élévation du
          // volet) : vérité validée, toujours appliquée — y compris pendant la
          // fenêtre de montage (M1 : sinon une lecture initiale tardive
          // écraserait l'élévation, et le bouclier resterait stale).
          actionUtilisateur.current = true
          const p = d.parametres as Reglages
          appliquerParametres(p)
          setPermission(String(p.permission || 'auto'))
          setWebSearch(Boolean(p.web_defaut))
        }
        return
      }
      if (d.cache && typeof d.cache === 'object') {
        const c = d.cache as Record<string, unknown>
        setCache({ dossier: String(c.dossier ?? ''), taille: Number(c.taille) || 0, fichiers: Number(c.fichiers) || 0 })
        return
      }
      if (Array.isArray(d.modeles)) {
        const liste = d.modeles as Modele[]
        setModeles(liste)
        return
      }
      if (d.utilise !== undefined) {
        setContexte({
          utilise: Number(d.utilise),
          fenetre: Number(d.fenetre),
          pourcentage: Number(d.pourcentage),
          modele: String(d.modele ?? ''),
          plafond: Number(d.plafond),
          seuil: Number(d.seuil),
          tokens_systeme: Number(d.tokens_systeme),
          systeme_reel: typeof d.systeme_reel === 'number' ? d.systeme_reel : undefined,
        })
        return
      }
      if (d.file === true) {
        setFile((n) => n + 1)
        return
      }
      // memory_count AVANT new_session : les deux portent {session} (string),
      // seul le compteur porte en plus {nombre}.
      if (typeof d.nombre === 'number' && typeof d.session === 'string') {
        const { session: sid, nombre } = d as { session: string; nombre: number }
        setSuppression((demande) =>
          demande && demande.id === sid ? { ...demande, nombre } : demande,
        )
        return
      }
      if (typeof d.session === 'string') {
        envoyer({ type: 'sessionChargee' })
        arreterTousMedias()
        arreterVoix()
        setLectureAuto(false)
        setReactions({})
        reactionsRef.current = {}
        setRaisonnements({})
        setMetas({})
        setColonneRaisonnement(null)
        setRelance(null)
        setPontEpuise(false)
        setNotesClasseur([])
        setLimiteClasseur('')
        setFicheClasseurDemandee(null)
        setSessionActive(d.session || null)
        setReglagesSession({})
        setCompactage(null)
        setMemoireVue(false)
        setNumeroDiscussion((n) => n + 1)
        // Pas encore enregistrée : la rouvrir après « Actualiser » échouerait.
        memoriserSession(null)
        void rafraichirSessions()
        // M3 complet : comme session_chargee, la mémoire affichée suit la session.
        if (panneauRef.current === 'memoire') app.ListerMemoire()
        return
      }
      if (Array.isArray(d.items)) {
        setMemoire(d.items as string[])
        return
      }
      if (Array.isArray(d.competences)) {
        setCompetences(d.competences as Competence[])
        return
      }
      if (d.reglages_session && typeof d.reglages_session === 'object') {
        setReglagesSession(d.reglages_session as ReglagesSession)
        return
      }
      if (typeof d.total === 'number') {
        const discussion = d.discussion as Depenses['discussion']
        setDepenses({
          total: Number(d.total),
          session: Number(d.session ?? 0),
          ...(discussion ? { discussion } : {}),
        })
        return
      }
      if (typeof d.configure === 'boolean') {
        setCoffre(Boolean(d.configure))
        return
      }
      if (typeof d.installe === 'boolean') {
        // browse_statut (phase 2) AVANT navigateurs : les deux portent
        // `navigateurs`, seul browse_statut porte `installe`.
        setBrowse({
          installe: Boolean(d.installe),
          relais: Boolean(d.relais),
          navigateurs: Array.isArray(d.navigateurs)
            ? (d.navigateurs as unknown[]).filter((n): n is string => typeof n === 'string')
            : [],
        })
        return
      }
      if (Array.isArray(d.navigateurs)) {
        setNavigateurs((d.navigateurs as unknown[]).filter(
          (n): n is string => typeof n === 'string',
        ))
        return
      }
      if (d.compacte !== undefined) {
        setCompactage({ fait: d.compacte === true, avant: Number(d.avant) || 0, apres: Number(d.apres) || 0 })
        app.ContexteInfo() // rafraîchit les compteurs du panneau ouvert
        return
      }
      if (d.ajoute !== undefined || d.supprime_memo !== undefined) {
        app.ListerMemoire()
        return
      }
      if (typeof d.renomme === 'string' || typeof d.supprime === 'string') {
        void rafraichirSessions()
        return
      }
      if (typeof d.modele === 'string') {
        app.ListerModeles() // les slots ont été réordonnés : liste à jour
      }
    },
    [rafraichirSessions, appliquerParametres],
  )

  // La permission de lecture auto s'éteint vite : revenir au chat (après les
  // Paramètres, un changement de taille…) ne doit pas relancer un média.
  useEffect(() => {
    if (!lectureAuto) return
    const minuterie = window.setTimeout(() => setLectureAuto(false), 10_000)
    return () => window.clearTimeout(minuterie)
  }, [lectureAuto])

  // Lot 14l : abonnement à l'état du moteur vocal.
  useEffect(() => abonnerEtatVoix((suivant) => {
    setVoixEtat(suivant)
    if (suivant.erreur) setErreurVoix(suivant.erreur)
  }), [])

  // Lot 14k/14l : quitter l'écran de chat coupe médias et voix.
  useEffect(() => () => {
    arreterTousMedias()
    arreterVoix()
  }, [])
  useEffect(() => {
    const avantFermeture = () => arreterVoix()
    window.addEventListener('beforeunload', avantFermeture)
    window.addEventListener('pagehide', avantFermeture)
    return () => {
      window.removeEventListener('beforeunload', avantFermeture)
      window.removeEventListener('pagehide', avantFermeture)
    }
  }, [])

  const fermerReglages = useCallback(() => {
    setReglagesOuverts(false)
    document.querySelector<HTMLElement>('[data-reglages]')?.focus()
  }, [])

  // Lot 14l : Échap arrête la voix seulement si rien d'autre ne prend Échap
  // (menu slash/godmode, aperçu, panneau, volet, suppression, tour en cours).
  useEffect(() => {
    const auClavier = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return
      if (colonneRaisonnement !== null) {
        e.preventDefault()
        e.stopPropagation()
        fermerColonneRaisonnement(true)
        return
      }
      if (reglagesOuverts && panneau === null && !apercu && !autorisation) {
        e.preventDefault()
        fermerReglages()
        return
      }
      if (apercu || panneau !== null || autorisation || suppression || godmodeAttente || enTour) return
      arreterVoix()
    }
    window.addEventListener('keydown', auClavier)
    return () => window.removeEventListener('keydown', auClavier)
  }, [apercu, panneau, autorisation, suppression, godmodeAttente, enTour, colonneRaisonnement, fermerColonneRaisonnement, reglagesOuverts, fermerReglages])

  useEffect(() => {
    if (colonneRaisonnement === null) return
    const dehors = (e: MouseEvent) => {
      const cible = e.target as HTMLElement
      if (cible.closest('.colonne-raisonnement') || cible.closest('[data-raisonnement]')) return
      fermerColonneRaisonnement(true)
    }
    document.addEventListener('mousedown', dehors)
    return () => document.removeEventListener('mousedown', dehors)
  }, [colonneRaisonnement, fermerColonneRaisonnement])
  useEffect(() => {
    const zone = zoneRaisonnementRef.current
    if (zone && suiviRaisonnement.current) zone.scrollTop = zone.scrollHeight
  }, [raisonnements, colonneRaisonnement])
  useEffect(() => {
    if (!enTour || colonneRaisonnement === null) return
    const minuteur = window.setInterval(() => {
      if (debutRaisonnement.current !== null) {
        setDureeRaisonnement(Math.round((Date.now() - debutRaisonnement.current) / 1000))
      }
    }, 500)
    return () => window.clearInterval(minuteur)
  }, [enTour, colonneRaisonnement])

  // ── souscriptions (une fois pour la vie de l'écran) ──
  useEffect(() => {
    // ligne/ligne_propre : lignes d'information du CLI (⏹, ⤷ bascule, ✗…)
    // rendues comme sortie console neutre ; le pied de page « ↳ » est filtré
    // (tour_fin émet déjà la ligne méta — pas de doublon). prefixe ne part
    // jamais (RenduBrut remplace le Rendu original qui l'utilisait).
    const ligneConsole = (d: Record<string, unknown>) => {
      const texte = propre(String(d.texte ?? '')).replace(/\n+$/, '')
      if (texte && !texte.includes('↳')) envoyer({ type: 'execOutput', texte: `${texte}\n` })
    }
    const desabonnements = [
      // Message écrit dans une notification Windows : même place dans le
      // fil que s'il venait de la barre de saisie.
      souscrire('souris:etat', (d: Record<string, unknown>) =>
        setSouris({ actif: d?.actif === true, etape: String(d?.etape ?? ''), fenetre: String(d?.fenetre ?? '') })),
      // Répondu depuis la notification Windows.
      souscrire('accord:repondu', () => setAutorisation(null)),
      souscrire('bulle:message', (d: Record<string, unknown>) => {
        const texte = String(d?.texte ?? '')
        if (texte) envoyer({ type: 'messageUtilisateur', texte })
      }),
      souscrire('pont:tour_debut', (d: Record<string, unknown> = {}) => {
        texteTour.current = ''
        sortieEtape.current = ''
        setActiviteRobot('reflechit')
        setNotesClasseur([])      // sinon « Noté » glisserait sous la réponse suivante
        directMasque.current = false
        pageUtilisee.current = false
        queueTextePage.current = ''
        setDirect(null)
        setLectureAuto(false)
        arreterVoix()
        setErreurVoix(null)
        erreurTourRef.current = false
        colonneFermeeTour.current = false
        debutRaisonnement.current = null
        setDureeRaisonnement(0)
        // Lot 9 : le résumé du matin part du pont, pas de la saisie — une
        // ligne utilisateur l'annonce dans la conversation.
        if (d?.resume_matin === true) envoyer({ type: 'messageUtilisateur', texte: 'Résumé du matin' })
        envoyer({ type: 'tourDebut' })
        enTourRef.current = true
        setEnTour(true)
        setSuiteProposee(false)
        setFile((n) => Math.max(0, n - 1))
        void rafraichirSessions() // première question : la discussion existe déjà
      }),
      souscrire('pont:texte_delta', (d: Record<string, unknown>) => {
        const texte = String(d.texte ?? '')
        // Lot 14d : SAM cite page.py (consigne PAGE : PAGE = '…page.py')
        // → le sondage EcranPageInfo peut monter le bloc écran direct.
        const combinePage = queueTextePage.current + texte
        if (/page\.py/i.test(combinePage)) pageUtilisee.current = true
        queueTextePage.current = combinePage.slice(-32)
        if (texteTour.current.length < 200_000) texteTour.current += texte
        const activite = activiteDe(texteTour.current)
        if (activite !== 'reflechit' && texte.includes('`')) sortieEtape.current = ''
        setActiviteRobot(activite)
        envoyer({ type: 'texteDelta', texte })
      }),
      souscrire('pont:raisonnement_delta', (d: Record<string, unknown>) => {
        const cle = typeof d.cle === 'string' ? d.cle : ''
        const texte = String(d.texte ?? '')
        if (!cle || !texte) return
        const premier = debutRaisonnement.current === null
        if (premier) debutRaisonnement.current = Date.now()
        if (premier) {
          tampon.current.pensee = {}
          setRaisonnements((avant) => ({ ...avant, [cle]: { texte, duree: undefined } }))
        } else {
          tampon.current.pensee[cle] = (tampon.current.pensee[cle] ?? '') + texte
          poserBientot()
        }
        if (premier && !colonneFermeeTour.current && panneauRef.current === null &&
            modeRef.current === 'complet' && window.innerWidth >= 1000) {
          colonneAuto.current = true
          suiviRaisonnement.current = true
          setColonneRaisonnement(cle)
        }
      }),
      souscrire('pont:raisonnement_reset', (d: Record<string, unknown>) => {
        const cle = typeof d.cle === 'string' ? d.cle : ''
        if (!cle) return
        delete tampon.current.pensee[cle]
        debutRaisonnement.current = null
        setRaisonnements((avant) => {
          const suite = { ...avant }
          delete suite[cle]
          return suite
        })
      }),
      souscrire('pont:exec_output', (d: Record<string, unknown>) => {
        const texte = String(d.texte ?? '')
        sortieEtape.current = (sortieEtape.current + texte).slice(-20_000)
        envoyer({ type: 'execOutput', texte })
      }),
      souscrire('pont:ligne', ligneConsole),
      souscrire('pont:ligne_propre', ligneConsole),
      souscrire('pont:statut', (d: Record<string, unknown>) =>
        envoyer({ type: 'statut', texte: propre(String(d.texte ?? '')) }),
      ),
      souscrire('pont:statut_efface', () => envoyer({ type: 'statutEfface' })),
      // Lot 15 : le modèle choisi a échoué, un autre prend le relais —
      // ligne discrète visible dans le chat, jamais en console repliée.
      souscrire('pont:modele_relais', (d: Record<string, unknown>) => {
        const texte = String(d.texte ?? '').trim()
        if (texte) envoyer({ type: 'modeleRelais', texte })
      }),
      souscrire('pont:tour_fin', (d: Record<string, unknown>) => {
        const reponseTexte = texteTour.current
        const metaRobot = d.meta as MetaTour | undefined
        if (metaRobot?.code_execute && !metaRobot.arrete) {
          montrerRobot(sortieEnEchec(sortieEtape.current) ? 'desole' : 'reussi')
        }
        pageUtilisee.current = false
        queueTextePage.current = ''
        setDirect(null)
        // Revue finale : tour_fin SANS meta (garde) — formaterMeta planterait
        // sur meta.temps ; le tour se termine quand même (bouton Arrêter,
        // suite), seul le pied de page méta est absent.
        setResumeDemande(false)
        setEnTour(false)
        setSuiteProposee(false)
        setLectureAuto(true)
        const rais = d.raisonnement as { cle?: unknown; duree?: unknown } | undefined
        if (rais && typeof rais.cle === 'string') {
          const cleRais = rais.cle
          setRaisonnements((avant) => avant[cleRais]
            ? { ...avant, [cleRais]: { ...avant[cleRais],
                duree: typeof rais.duree === 'number' ? rais.duree : avant[cleRais].duree } }
            : avant)
        }
        if (colonneAuto.current) fermerColonneRaisonnement(false)
        setAutorisation(null) // filet : le volet ne survit jamais à la fin du tour
        if (modeRef.current === 'mini') {
          setNotifsMini((n) => n + 1)
          setDerniereNotif(d.resume_matin === true ? 'Résumé du matin prêt' : 'Réponse terminée')
        }
        setReponseSam(texteTour.current)
        const propositionDoc = extrairePropositionDocument(texteTour.current)
        if (propositionDoc) setPropositionDocument(propositionDoc)
        const nouvelles = extrairePropositions(texteTour.current, tachesRef.current)
        texteTour.current = ''
        if (nouvelles.length > 0) {
          setPropositions((avant) => [
            ...avant,
            ...nouvelles.filter((n) => !avant.some((a) => a.toLocaleLowerCase('fr') === n.toLocaleLowerCase('fr'))),
          ].slice(-3))
        }
        if (d.meta) {
          envoyer({ type: 'tourFin', meta: d.meta as MetaTour })
        }
        // Lot 14j-2 : chemins des cartes fichier de la réponse finale de SAM
        // (Go les a enregistrés AVANT de relayer tour_fin).
        if (Array.isArray(d.fichiers)) {
          const chemins = (d.fichiers as unknown[]).filter((c): c is string => typeof c === 'string' && c !== '')
          if (chemins.length > 0) resoudreFichiers(chemins)
        }
        // Lot 14h : la session en cours est connue dès le premier message
        // (session vierge enregistrée au checkpoint) → ligne active + reprise.
        if (typeof d.session === 'string' && d.session) {
          setSessionActive(d.session)
          memoriserSession(d.session)
        }
        // Retour test Win11 : la liste des sessions ne se rafraîchissait pas
        // après un tour — le checkpoint vient de créer/mettre à jour la
        // session sur disque, la colonne gauche doit le refléter.
        void rafraichirSessions()
        // Lot 14l : lecture automatique (paramètre ou carte voix) seulement
        // pour un tour en direct réussi, sans média déjà lancé par une carte.
        const meta = d.meta as MetaTour | undefined
        const voixDemandee = d.voix === true || estCarteVoix(reponseTexte)
        const reglages = parametresRef.current
        const doitLire = !erreurTourRef.current && meta?.arrete !== true &&
          meta?.repondu !== false && !aUnMediaAutomatique(reponseTexte) &&
          (reglages.voix_auto === true || voixDemandee || parlerTourRef.current)
        if (parlerTourRef.current) {
          if (doitLire) {
            setEtatParler('reponse')
            setMessageParler('Je réponds')
            // Voix qui ne démarre pas (aucune voix) : ne pas rester bloqué.
            window.setTimeout(() => {
              if (etatParlerRef.current === 'reponse' && parlerTourRef.current && voixEtatRef.current !== 'lecture') {
                // Transition de fin de lecture manquée ou voix jamais
                // démarrée : la suite de conversation a quand même lieu.
                parlerTourRef.current = false
                if (reglages.voix_continuer !== false) {
                  demarrerEcouteParlerRef.current()
                } else {
                  setEtatParler('repos')
                  setMessageParler('')
                  const avant = fenetreAvantParler.current
                  fenetreAvantParler.current = null
                  if (avant) void app.ParlerTermine(avant.cacheAvant, avant.modeAvant).catch(() => undefined)
                }
              }
            }, 4000)
          } else {
            // Arrêté, erreur ou rien à lire : retour au repos, fenêtre remise.
            parlerTourRef.current = false
            setEtatParler('repos')
            setMessageParler('')
            const avant = fenetreAvantParler.current
            fenetreAvantParler.current = null
            if (avant) void app.ParlerTermine(avant.cacheAvant, avant.modeAvant).catch(() => undefined)
          }
        }
        if (doitLire) {
          const lu = texteALire(texteSansEtapes([reponseTexte]))
          if (lu) {
            setErreurVoix(null)
            lireVoix(LECTURE_DIRECTE, lu, {
              voixNom: reglages.voix_nom ?? '',
              vitesse: reglages.voix_vitesse ?? 1,
            })
          }
        }
      }),
      souscrire('pont:navigateur_direct', (d: Record<string, unknown> = {}) => {
        const etat = String(d.etat ?? '')
        if (etat === 'fin') {
          setDirect(null)
          return
        }
        if (directMasque.current) return
        if (etat === 'pause') {
          setDirect({
            etat: 'pause',
            titre: '',
            domaine: '',
            image: '',
            message: String(d.message ?? 'Pause : à toi de jouer dans Chrome'),
            source: 'browse',
          })
          return
        }
        if (etat === 'actif') {
          const image = typeof d.image === 'string' ? d.image : ''
          const titre = typeof d.titre === 'string' ? d.titre : ''
          const domaine = typeof d.domaine === 'string' ? d.domaine : ''
          // SAM passe à browse : l'écran suit browse (source 'browse',
          // le flux page.py s'arrête dans NavigateurDirect).
          setDirect((avant) => ({
            etat: 'actif',
            titre: titre || (avant?.source === 'browse' ? avant.titre : ''),
            domaine: domaine || (avant?.source === 'browse' ? avant.domaine : ''),
            image,
            message: '',
            source: 'browse',
          }))
        }
      }),
      souscrire('pont:secret_bloque', () => {
        // Le message n'est jamais parti : on le retire de l'écran et on rend
        // la saisie pour que l'utilisateur retire le secret.
        envoyer({ type: 'retirerDernierMessageUtilisateur' })
        setTexteSaisi(dernierEnvoiBrut.current)
        setBulleSysteme(
          "Ce message contient un secret (clé, mot de passe ou jeton). Je ne l'ai pas envoyé. Considère-le comme exposé et révoque-le. Pour stocker un secret, utilise le Coffre dans Paramètres.",
        )
      }),
      souscrire('pont:godmode', (d: Record<string, unknown>) => {
        setGodmodeActif(Boolean(d.actif))
        godmodeAttenteRef.current = Boolean(d.attente)
        setGodmodeAttente(Boolean(d.attente))
        if (d.message) setBulleSysteme(String(d.message))
      }),
      souscrire('pont:resume_pret', (d: Record<string, unknown>) => {
        void rafraichirSessions()
        if (d.discret === true) setResumeNouveau(true)
        setResumeDemande(false)
        if (panneauRef.current === 'resumes' && typeof d.session === 'string' && d.session) {
          demanderResume(d.session)
        }
      }),
      souscrire('pont:suite_proposee', () => {
        envoyer({ type: 'suiteProposee' })
        suiteProposeeRef.current = true
        setSuiteProposee(true)
      }),
      souscrire('pont:autorisation_demandee', (d: Record<string, unknown>) => {
        if (parlerTourRef.current) {
          setEtatParler('accord')
          setMessageParler('Attend ton accord')
          const reglages = parametresRef.current
          lireVoix('parler-sam', "J'ai besoin de ton accord à l'écran.", {
            voixNom: reglages.voix_nom ?? '', vitesse: reglages.voix_vitesse ?? 1,
          })
          const avant = fenetreAvantParler.current
          if (avant && (avant.cacheAvant || avant.modeAvant === 'mini')) {
            void app.DefinirMode('compact')
          }
        }
        if (modeRef.current === 'mini') {
          setNotifsMini((n) => n + 1)
          setDerniereNotif('Attend ton accord')
        }
        setAutorisation({
          code: String(d.code ?? ''),
          langage: String(d.langage ?? 'python'),
          permission: String(d.permission ?? 'auto'),
          mode: String(d.mode ?? 'agent'),
          ...(typeof d.phrase === 'string' && d.phrase ? { phrase: d.phrase } : {}),
          ...(typeof d.sensible === 'string' && d.sensible
            ? { sensible: d.sensible }
            : {}),
          ...(typeof d.extrait === 'string' && d.extrait ? { extrait: d.extrait } : {}),
          ...(lireEffets(d.effets).length > 0 ? { effets: lireEffets(d.effets) } : {}),
        })
      }),
      souscrire('pont:refus', (d: Record<string, unknown>) => {
        erreurTourRef.current = true
        envoyer({ type: 'refus', message: propre(String(d.message ?? '')) })
      }),
      souscrire('pont:erreur', (d: Record<string, unknown>) => {
        setResumeDemande(false)
        // Erreur de commande (elle a un id) pendant une lecture : dite sur la
        // page, pas dans la discussion ouverte derrière.
        if (resumeAttenteRef.current && d.id !== undefined) {
          resumeAttenteRef.current = false
          setResumeChargement(false)
          setResumeErreur(propre(String(d.message || "Le résumé n'a pas pu être lu.")))
          return
        }
        envoyer({ type: 'erreur', message: propre(String(d.message ?? 'Erreur du pont.')) })
        setCompactage((c) => (c === 'en-cours' ? null : c))
        // Les erreurs de TOUR n'ont pas d'id ; celles de COMMANDE (settings_set,
        // mémoire, compact…) en ont un et ne doivent pas débloquer la barre
        // pendant qu'un tour continue.
        if (d.id === undefined) {
          erreurTourRef.current = true
          setEnTour(false)
          montrerRobot('desole', 7000)
          if (colonneAuto.current) fermerColonneRaisonnement(false)
          if (parlerTourRef.current) {
            parlerTourRef.current = false
            setEtatParler('repos')
            setMessageParler(String(d.message ?? 'Le modèle a échoué.'))
            const reglages = parametresRef.current
            lireVoix('parler-sam', 'Le modèle a échoué.', {
              voixNom: reglages.voix_nom ?? '', vitesse: reglages.voix_vitesse ?? 1,
            })
            const avant = fenetreAvantParler.current
            fenetreAvantParler.current = null
            if (avant) void app.ParlerTermine(avant.cacheAvant, avant.modeAvant).catch(() => undefined)
          }
        }
      }),
      // §7.6 : l'App Go ré-authentifie automatiquement le pont relancé après
      // crash (pont:crash ci-dessous) avec le mot de passe retenu — l'utilisateur
      // n'a rien à faire. Si la reprise échoue (coffre indisponible…), le signal
      // est visible ici, jamais muet.
      souscrire('pont:auth_erreur', (d: Record<string, unknown>) =>
        envoyer({
          type: 'erreur',
          message: `SAM n’a pas pu redémarrer : ${propre(String(d.message ?? ''))}`,
        }),
      ),
      souscrire('pont:crash', (d: Record<string, unknown>) => {
        setDirect(null)
        erreurTourRef.current = true
        envoyer({ type: 'crash', tentative: Number(d.tentative ?? 0) })
        setRelance(Number(d.tentative ?? 0))
        // Lot stabilité : état épuisé du superviseur → bouton de relance
        // manuelle dans le bandeau (repli tentative ≥ 5 si payload ancien).
        setPontEpuise(d.etat === 'epuise' || Number(d.tentative ?? 0) >= 5)
        setEnTour(false)
        setSuiteProposee(false)
      }),
      // Lot stabilité : attente expirée côté pont (volet ou suite sans
      // réponse en 10 min) — fermer le volet et les boutons, le tour est
      // déjà terminé en refus côté pont.
      souscrire('pont:attente_expiree', () => {
        setAutorisation(null)
        setSuiteProposee(false)
      }),
      // Lot 19-5 : étape mise de côté (Plus tard / sans réponse) —
      // carte de fin, Reprendre relance cette seule étape.
      souscrire('pont:autorisation_reportee', (d: Record<string, unknown>) => {
        const id = String(d.id ?? '')
        if (!id) return
        setAutorisation(null)
        setEtapesReportees((avant) => [
          ...avant.filter((e) => e.id !== id),
          { id, phrase: String(d.phrase ?? ''), effets: lireEffets(d.effets) },
        ])
      }),
      // Lot 19-5 : SAM a cherché tout seul — carte courte sur l'accueil.
      souscrire('pont:recherche_spontanee', (d: Record<string, unknown>) => {
        const id = String(d.id ?? '')
        if (!id) return
        const sources = Array.isArray(d.sources)
          ? d.sources.flatMap((src) => {
              if (!src || typeof src !== 'object') return []
              const o = src as Record<string, unknown>
              const url = typeof o.url === 'string' ? o.url : ''
              if (!/^https?:\/\//i.test(url)) return []
              return [{ titre: typeof o.titre === 'string' && o.titre ? o.titre : url, url }]
            })
          : []
        setRecherchesSpontanees((avant) => [
          ...avant.filter((r) => r.id !== id),
          { id, sujet: String(d.sujet ?? ''), texte: String(d.texte ?? ''), sources },
        ])
      }),
      // Lot 19-20 : fiche(s) notée(s) après la réponse — ligne discrète.
      souscrire('pont:classeur_note', (d: Record<string, unknown>) => {
        const groupe = normaliserNoteEvenement(d)
        if (!groupe) return
        montrerRobot('note')
        setNotesClasseur((avant) => [
          ...avant.filter((n) => n.note_id !== groupe.note_id),
          groupe,
        ])
        setClasseurVersion((v) => v + 1)
      }),
      souscrire('pont:classeur_limite', (d: Record<string, unknown>) => {
        const message = typeof d.message === 'string' ? d.message : ''
        if (message) setLimiteClasseur(message)
      }),
      souscrire('pont:session_chargee', (d: Record<string, unknown>) => {
        directMasque.current = false
        pageUtilisee.current = false
        queueTextePage.current = ''
        setDirect(null)
        arreterTousMedias()
        arreterVoix()
        setLectureAuto(false)
        envoyer({ type: 'sessionChargee' })
        setReglagesSession((d.reglages as ReglagesSession | undefined) ?? {})
        setCompactage(null)
        setMemoireVue(false)
        setNumeroDiscussion((n) => n + 1)
        const brutReactions = d.reactions && typeof d.reactions === 'object'
          ? d.reactions as Record<string, unknown> : {}
        const propresReactions: Record<string, 1 | -1> = {}
        for (const [cle, valeur] of Object.entries(brutReactions)) {
          if (valeur === 1 || valeur === -1) propresReactions[cle] = valeur
        }
        setReactions(propresReactions)
        reactionsRef.current = propresReactions
        const brutRais = d.raisonnements && typeof d.raisonnements === 'object'
          ? d.raisonnements as Record<string, unknown> : {}
        const propresRais: Record<string, { texte: string; duree?: number }> = {}
        for (const [cle, valeur] of Object.entries(brutRais)) {
          const v = valeur as { texte?: unknown; duree?: unknown }
          if (v && typeof v.texte === 'string' && v.texte) {
            propresRais[cle] = { texte: v.texte,
              duree: typeof v.duree === 'number' ? v.duree : undefined }
          }
        }
        setRaisonnements(propresRais)
        // Le pont a déjà vérifié chaque champ (_metas_valides).
        setMetas(d.metas && typeof d.metas === 'object' ? d.metas as Record<string, MetaTour> : {})
        setColonneRaisonnement(null)
        setPropositions([]) // propositions liées à l'ancienne conversation
        setRelance(null)
        setPontEpuise(false)
        setNotesClasseur([])
        setLimiteClasseur('')
        setFicheClasseurDemandee(null)
        if (typeof d.session === 'string' && d.session) setSessionActive(d.session)
        void rafraichirSessions()
        // M3 : le panneau Mémoire ouvert suivrait sinon l'ancienne session.
        if (panneauRef.current === 'memoire') app.ListerMemoire()
        // Fix B (revue, spec §7.2) : le pont rejoue le transcript de la session
        // — les messages arrivent dans l'ordre (user, assistant…). Lot
        // rapidité : un seul dispatch chargerTranscript pose tous les blocs
        // figés d'un coup (même résultat que l'ancien replay message par
        // message, un seul rendu au lieu d'un par message).
        const messages = (Array.isArray(d.messages) ? d.messages : [])
          .map((m) => m as Record<string, unknown>)
          .filter((entrée) => entrée.role === 'user' || entrée.role === 'assistant' || entrée.role === 'computer')
          .map((entrée) => {
            const content = String(entrée.content ?? '')
            return {
              role: entrée.role as 'user' | 'assistant' | 'computer',
              content: entrée.role === 'user' ? libelleMessageUtilisateur(content) : content,
            }
          })
          .filter((m) => m.content)
        // Lot 14j-1 : les chemins du bloc joint exact ont été enregistrés par
        // Go à la réception de session_chargee ; on récupère leurs identifiants
        // (jamais un chemin libre : Go refuse ce qu'il n'a pas vu).
        const cheminsSession: string[] = []
        for (const m of messages) {
          if (m.role === 'assistant') {
            for (const chemin of extraireCartesFichier(m.content)) cheminsSession.push(chemin)
            continue
          }
          const extrait = extraireBlocFichiers(m.content)
          if (!extrait) continue
          for (const f of extrait.fichiers) if (f.chemin) cheminsSession.push(f.chemin)
        }
        if (cheminsSession.length > 0) resoudreFichiers(cheminsSession)
        envoyer({ type: 'chargerTranscript', messages })
        // Revue finale : le replay crée des blocs (arrivées de contenu) — sans
        // retourAuBas, le compteur nonVus sort gonflé du chargement et la
        // première remontée affiche des « nouveaux » contenus déjà lus.
        envoyer({ type: 'retourAuBas' })
      }),
      // Lot 12 : l'app Go signale les rappels arrivés (la bulle est déjà
      // partie) → bandeau dans la conversation, liste du panneau rafraîchie.
      souscrire('rappels:du', (d: Record<string, unknown>) => {
        setRappelsDus((avant) => fusionnerRappels(avant, lireRappels(d.rappels)))
        app.ListerRappels() // point 12 : pastille Agenda à jour
      }),
      // Lot 17 : relevé terminé (ou réglage changé) → état relu. Panneau
      // ouvert et nouveaux articles : bouton « N nouvelles », liste
      // inchangée ; sinon l'état remplace (pastille à jour).
      souscrire('actualites:maj', () => {
        lireBinding(() => app.ActualitesEtat())
          .then((etat) => {
            if (!etat) return
            // Corrections 8 et 9 : liste vide = affichage direct ;
            // sinon seule la liste attend « N nouvelles », enCours /
            // dernierReleve / sources suivent tout de suite.
            const fusion = fusionnerEtatActu(
              actuEtatRef.current,
              etat,
              panneauRef.current === 'actualites',
            )
            actuEtatRef.current = fusion.affiche
            setActuEtat(fusion.affiche)
            setActuEnAttente(fusion.enAttente)
          })
          .catch(() => undefined)
      }),
      // Lot 16A : relevé « Mon PC » terminé → état relu (le niveau en
      // charge utile ne sert qu'à savoir que c'est fini).
      souscrire('monpc:maj', () => {
        lireBinding(() => app.MonPCEtat())
          .then((etat) => {
            if (etat) setMonpcEtat(etat)
          })
          .catch(() => undefined)
      }),
      // Lot 16B : clic sur la bulle du bilan de la semaine → ouvre Mon PC.
      souscrire('monpc:ouvrir', () => {
        ouvrirVolet('monpc')
      }),
      // Lot 16E : clic sur une bulle du Gardien → Mon PC, sur la panne.
      souscrire('gardien:ouvrir', (id: unknown) => {
        viserPanne(typeof id === 'string' ? id : '')
        ouvrirVolet('monpc')
      }),
      // Lot 18-4 A : alertes agenda de la surveillance Go.
      souscrire('agenda:alerte', (d: Record<string, unknown>) => {
        montrerAlertes(d.alertes)
        signalerAgenda()
      }),
      souscrire('agenda:retards', (d: Record<string, unknown>) => {
        setRetardsAgenda(Number(d.nombre) || 0)
      }),
      souscrire('agenda:ouvrir', () => ouvrirVolet('agenda')),
      // Rappel du soir : clic bulle → Actualités sur Liens du jour.
      souscrire('actualites:liens', () => {
        setOuvrirLiensSignal((n) => n + 1)
        ouvrirVolet('actualites')
      }),
      souscrire('agenda:reporter', () => ouvrirVolet('agenda')),
      souscrire('agenda:action', (d: Record<string, unknown>) => {
        // Réglée depuis la bulle Windows : la bannière suit.
        if (d.action !== 'ouvrir') {
          setAlertesAgenda((avant) => avant.filter((a) => a.id !== d.id))
        }
        // Fait sur une tâche datée : la cocher, jamais la décocher.
        const tache = String(d.element_id ?? '').replace(/^tache-/, '')
        if (d.action === 'fait' && tachesRef.current.some(
          (t) => t.id === tache && !t.fait)) {
          app.BasculerTache(tache)
        }
        app.ListerTaches()
        signalerAgenda()
      }),
      souscrire('pont:corpus_indexe', (d: Record<string, unknown>) => setCorpus(lireEtatCorpus(d.corpus))),
      souscrire('pont:ok', surOK),
    ]
    return () => desabonnements.forEach((desabonnement) => desabonnement())
  }, [surOK, rafraichirSessions, memoriserFichiersConnus, resoudreFichiers, ouvrirVolet, demanderResume])

  // chargements initiaux : sessions (colonne gauche) + modèles (sélecteur) +
  // compétences (menu « + », M6 : le menu ne dépend plus d'une ouverture du panneau).
  // Fetch initial dans un effet : synchronisation avec le système externe (pont).
  useEffect(() => {
    // fetch initial : synchronisation avec le pont (système externe)
    void rafraichirSessions() // oxlint-disable-line react/set-state-in-effect
    app.ListerModeles()
    app.ListerCompetences()
    app.ListerNavigateurs()
    app.BrowseStatut()
    app.ListerTaches() // lot 9 : évite de reproposer une tâche déjà ouverte
    app.ListerRappels() // point 12 : pastille Agenda dès l'ouverture
    // Lot 12 : rappels manqués pendant que l'app était fermée (une seule fois).
    lireBinding(() => app.RappelsManques())
      .then((manques) => setRappelsDus((avant) => fusionnerRappels(avant, lireRappels(manques))))
      .catch(() => {})
    // Lot 18-4 A : retards, et alertes parties avant l'écran.
    lireBinding(() => app.AgendaEtat())
      .then((etat) => {
        setRetardsAgenda(Number(etat?.retards) || 0)
        montrerAlertes(etat?.alertes)
      })
      .catch(() => {})
    // Lot 17 : pastille des actualités dès l'ouverture (cache disque).
    lireBinding(() => app.ActualitesEtat())
      .then((etat) => {
        if (etat) {
          actuEtatRef.current = etat
          setActuEtat(etat)
        }
      })
      .catch(() => undefined)
    app.StatutPartage().then(setPartage).catch(() => {
      setPartage({ disponible: false, actif: false })
    })
    app.StatutDictee().then(setStatutDictee).catch(() => {
      setStatutDictee({ disponible: false })
    })
    // Lot 14k : VLC installé ? (bouton « Lire dans VLC » absent sinon).
    lireBinding(() => app.VlcDisponible())
      .then((dispo) => setVlcDispo(Boolean(dispo)))
      .catch(() => setVlcDispo(false))
    // Reprise après actualisation UNIQUEMENT (témoin reprise d'App) : la
    // session mémorisée est rouverte sans ressaisie (id inconnu → erreur
    // pont, sans crash). Un login frais atterrit sur l'accueil.
    const memorisee = sessionMemorisee()
    if (reprise && memorisee) ouvrirSession(memorisee)
  }, [rafraichirSessions, ouvrirSession, reprise])

  // réglages persistés : lus une fois au montage, appliqués avant les
  // interactions (thème/palette + bascules web/permission pré-remplies).
  useEffect(() => {
    let vivant = true
    void app
      .ParametresLire()
      .then((p) => {
        // Donnée potentiellement périmée : un événement pont:ok {parametres}
        // déjà reçu (lectureInitiale=false) ou une action utilisateur priment.
        if (vivant && p && lectureInitiale.current && !actionUtilisateur.current) {
          appliquerParametres(p)
        }
        lectureInitiale.current = false
      })
      .catch(() => {
        lectureInitiale.current = false
      })
    return () => {
      vivant = false
    }
  }, [appliquerParametres])

  useEffect(() => {
    panneauRef.current = panneau
  }, [panneau])

  // ouverture d'un panneau → son listing est demandé (réponse via pont:ok).
  // Le panneau Paramètres charge competences + depenses + coffre d'un coup :
  // chaque section affiche son contenu dès qu'on clique dessus.
  useEffect(() => {
    if (panneau === 'memoire') app.ListerMemoire()
    else if (panneau === 'contexte') app.ContexteInfo()
    else if (panneau === 'taches') app.ListerTaches()
    else if (panneau === 'corpus') app.CorpusStatut()
    else if (panneau === 'rappels') {
      app.ListerRappels()
      lireBinding(() => app.Raccourci())
        .then((r) => setRaccourci({ valeur: r?.valeur ?? '', erreur: r?.erreur ?? '' }))
        .catch(() => setRaccourci({ valeur: '', erreur: 'raccourci indisponible' }))
    }
    else if (panneau === 'actualites') {
      // Affichage immédiat du cache, pastille remise à zéro.
      lireBinding(() => app.ActualitesEtat())
        .then((etat) => {
          if (etat) {
            actuEtatRef.current = { ...etat, nouveautes: 0 }
            setActuEtat({ ...etat, nouveautes: 0 })
            setActuEnAttente(null)
          }
        })
        .catch(() => undefined)
      void app.ActualitesMarquerVues().catch(() => undefined)
    }
    else if (panneau === 'monpc' || (panneau === 'vitrine' && !modulesEteintsRef.current.includes('monpc'))) {
      lireBinding(() => app.MonPCEtat())
        .then((etat) => {
          if (etat) setMonpcEtat(etat)
        })
        .catch(() => undefined)
    }
    else if (panneau === 'parametres') {
      app.ListerCompetences()
      app.ListerDepenses()
      app.CoffreStatut()
    }
  }, [panneau])

  // Lot 14n-bis : raccourci « Parler à SAM » refusé au démarrage, dit une fois.
  const raccourciParlerVerifie = useRef(false)
  useEffect(() => {
    if (raccourciParlerVerifie.current) return
    raccourciParlerVerifie.current = true
    lireBinding(() => app.RaccourciParler())
      .then((r) => {
        if (r?.erreur) {
          setBulleSysteme(
            `Le raccourci ${r.valeur || 'Ctrl+Maj+F9'} est déjà pris par une autre application. ` +
            'Choisis-en un autre dans Paramètres > Voix.')
        }
      })
      .catch(() => undefined)
  }, [])

  // Lot 14 : dossier et taille réels du cache, relus à chaque changement (le
  // pont peut refuser un dossier : l'écran montre alors celui resté actif).
  const dossierCache = parametres?.cache_dossier
  useEffect(() => {
    if (panneau !== 'parametres') return
    // Après l'écriture du réglage en cours, sinon on lirait l'ancien dossier.
    ecritureParametres.current = ecritureParametres.current
      .then(() => app.CacheStatut())
      .catch(() => undefined)
  }, [panneau, dossierCache])

  // ── slash (lot 4) : la barre ne connaît que le texte ; l'analyse et
  // l'exécution vivent ici (bindings + panneaux + transcript). « //… »
  // envoie le texte littéral (sans un slash).
  const ouvrirSectionParametres = useCallback((section: SectionParametres) => {
    allerSection(section, true)
    ouvrirVolet('parametres')
  }, [allerSection, ouvrirVolet])

  // Le menu avatar rouvre toujours sur Apparence (la section est un état de
  // navigation interne, pas une préférence persistée).
  const ouvrirPanneauMenu = useCallback(
    (panneau: Panneau) => {
      if (panneau === 'parametres') allerSection('apparence', true)
      ouvrirVolet(panneau)
    },
    [allerSection, ouvrirVolet],
  )

  const executerSlash = useCallback(
    (analyse: AnalyseSlash) => {
      const erreur = (message: string) => envoyer({ type: 'erreur', message })
      switch (analyse.nom) {
        case 'nouvelle':
          app.NouvelleSession()
          return
        case 'sessions': {
          void app
            .ListerSessions()
            .then((toutes) => {
              const sessions = toutes.filter((s) => !s.resume || s.discute)
              if (sessions.length === 0) {
                envoyer({ type: 'execOutput', texte: 'Aucune session.\n' })
                return
              }
              for (const session of sessions) {
                envoyer({ type: 'execOutput', texte: `• ${session.titre || 'Sans titre'}\n` })
              }
            })
            .catch((e: unknown) => {
              erreur(
                `Sessions indisponibles : ${e instanceof Error ? e.message : 'SAM ne répond pas'}.`,
              )
            })
          return
        }
        case 'compact':
          app.Compacter()
          return
        case 'exit':
          try {
            app.quitter()
          } catch (e: unknown) {
            erreur(e instanceof Error ? e.message : 'Quitter impossible.')
          }
          return
        case 'models':
          ouvrirSectionParametres('api')
          return
        case 'permission': {
          if (analyse.args.length > 1) {
            erreur(`Trop d’arguments : /permission [auto|lecture|ecriture].`)
            return
          }
          const valeur = (analyse.args[0] ?? '').toLowerCase()
          if (!valeur) {
            ouvrirSectionParametres('agent')
            return
          }
          if (!['auto', 'lecture', 'ecriture'].includes(valeur)) {
            erreur(`Valeur invalide : ${analyse.args[0]} (auto, lecture ou ecriture).`)
            return
          }
          changerParametre('permission', valeur)
          return
        }
        case 'chat':
          changerParametre('mode_agent', 'chat')
          return
        case 'agent':
          changerParametre('mode_agent', 'agent')
          return
        case 'web': {
          if (analyse.args.length > 1) {
            erreur(`Trop d’arguments : /web [on|off].`)
            return
          }
          const valeur = (analyse.args[0] ?? '').toLowerCase()
          if (!valeur) {
            changerParametre('web_defaut', !webSearch)
            return
          }
          if (['on', 'oui', 'activer', 'true', '1'].includes(valeur)) {
            changerParametre('web_defaut', true)
            return
          }
          if (['off', 'non', 'desactiver', 'désactiver', 'false', '0'].includes(valeur)) {
            changerParametre('web_defaut', false)
            return
          }
          erreur(`Valeur invalide : ${analyse.args[0]} (on ou off).`)
          return
        }
        case 'skills':
          ouvrirSectionParametres('competences')
          return
        case 'theme': {
          if (analyse.args.length > 1) {
            erreur(`Trop d’arguments : /theme [clair|sombre].`)
            return
          }
          const valeur = (analyse.args[0] ?? '').toLowerCase()
          if (!valeur) {
            changerParametre('theme', parametres.theme === 'sombre' ? 'clair' : 'sombre')
            return
          }
          if (valeur !== 'clair' && valeur !== 'sombre') {
            erreur(`Valeur invalide : ${analyse.args[0]} (clair ou sombre).`)
            return
          }
          changerParametre('theme', valeur)
          return
        }
        case 'contexte':
          ouvrirVolet('contexte')
          return
        case 'credit':
          ouvrirSectionParametres('credit')
          return
        case 'memoriser': {
          const texte = analyse.args[0] ?? ''
          if (!texte.trim()) {
            erreur('Texte manquant : /memoriser <texte>.')
            return
          }
          app.Memoriser(texte)
          return
        }
        case 'memoire':
          ouvrirVolet('memoire')
          return
        case 'oublier': {
          const numero = analyse.args[0] ?? ''
          if (analyse.args.length > 1 || !/^[1-9]\d*$/.test(numero)) {
            erreur(`Numéro invalide : ${numero || '—'} (/oublier <n>, n ≥ 1).`)
            return
          }
          app.Oublier(numero)
          return
        }
        case 'help':
          ouvrirVolet('aide')
          return
        default:
          erreur(`Commande inconnue : /${analyse.nom} — essaie /help.`)
          return
      }
    },
    [changerParametre, ouvrirSectionParametres, ouvrirVolet, parametres.theme, webSearch],
  )
  // ── actions (bindings ; les réponses arrivent en pont:*) ──
  // Rend « slash » (commande exécutée, pièces jointes gardées) ou
  // « message » (envoyé avec les pièces jointes, à vider).
  const envoyerMessage = useCallback(
    (texte: string, pieces?: { collage: Collage | null; fichiers: Fichier[] }): 'slash' | 'message' | 'media' => {
      arreterVoix()
      setErreurVoix(null)
      if (godmodeAttente) {
        void app.GodmodeDeverrouiller(texte)
        return 'slash'
      }
      if (texte.trim() === '/hajrudin' || texte.trim() === '/hajrudin off') {
        app.EnvoyerMessage(texte.trim())
        return 'slash'
      }
      if (!pieces?.collage && !pieces?.fichiers.length) {
        const action = commandeMedia(texte)
        const fait = action && piloterMedia(action)
        if (fait) {
          setAvisSaisie(fait)
          return 'media'
        }
      }
      dernierEnvoiBrut.current = texte
      const analyse = analyserSlash(texte.trim())
      if (analyse?.litteral !== undefined) {
        texte = analyse.litteral
      } else if (analyse) {
        executerSlash(analyse)
        return 'slash'
      }
      if (pieces) {
        memoriserFichiersConnus(pieces.fichiers)
        texte = composerMessage(texte, pieces.collage, pieces.fichiers)
      }
      app.EnvoyerMessage(texte)
      // §7.5 : le message mis en file s'affiche immédiatement (ruling Task 9 :
      // ordre chronologique — bloc de l'agent vivant en haut, message en dessous).
      envoyer({ type: 'messageUtilisateur', texte })
      return 'message'
    },
    [executerSlash, godmodeAttente, memoriserFichiersConnus],
  )
  // Lot 14e : clic sur une réponse suggérée → même chemin que la barre de
  // saisie, sans toucher au texte déjà saisi ni aux fichiers joints.
  const surChoix = useCallback(
    (texte: string) => {
      if (enTour || autorisation !== null || suiteProposee || godmodeAttente) return
      envoyerMessage(texte)
    },
    [enTour, autorisation, suiteProposee, godmodeAttente, envoyerMessage],
  )

  // Lot 16A « Demander à SAM » : retour au chat, question posée dans la
  // saisie SANS l'envoyer. Choix brouillon : un texte déjà saisi n'est
  // jamais écrasé — la question est ajoutée à la suite, séparée par un
  // espace. Même garde que Résumer/surChoix (tour, autorisation, suite,
  // Godmode) : le texte ne part jamais comme mot de passe.
  const demanderMonPC = useCallback(
    (question: string) => {
      if (enTour || autorisation !== null || suiteProposee || godmodeAttente) return
      ouvrirVolet(null)
      setTexteSaisi((avant) =>
        avant.trim() ? `${avant.replace(/\s+$/, '')} ${question}` : question)
      window.requestAnimationFrame(() => {
        const champ = zoneChatRef.current?.querySelector('.champ-message-saisie') as HTMLTextAreaElement | null
        champ?.focus()
        try {
          champ?.setSelectionRange(champ.value.length, champ.value.length)
        } catch { /* input */ }
      })
    },
    [enTour, autorisation, suiteProposee, godmodeAttente, ouvrirVolet],
  )

  // Lot 16A « Vérifier maintenant » : retour immédiat de Go (enCours
  // dit si le relevé est parti, anti-spam sinon) ; la fin arrive par
  // l'événement « monpc:maj » ci-dessus, qui relit MonPCEtat.
  const verifierMonPC = useCallback(async (): Promise<EtatSante | null> => {
    try {
      const etat = await app.MonPCVerifierMaintenant()
      if (etat) setMonpcEtat(etat)
      return etat ?? null
    } catch {
      return null
    }
  }, [])

  const ignorerConseilMonPC = useCallback(async (id: string): Promise<EtatSante | null> => {
    try {
      const etat = await app.MonPCIgnorerConseil(id)
      if (etat) setMonpcEtat(etat)
      return etat ?? null
    } catch {
      return null
    }
  }, [])

  // ── lot 10 : fichiers joints et presse-papiers ──
  const joindre = useCallback((infos: InfoFichier[]) => {
    const bons = infos.filter((i) => !i.erreur && i.chemin)
    const refus = infos.filter((i) => i.erreur)
    if (bons.length > 0) {
      const ajoutes = bons.map((i) => ({
        nom: i.nom, taille: i.taille, chemin: i.chemin, dossier: i.dossier,
        id: i.id, executable: i.executable,
      }))
      memoriserFichiersConnus(ajoutes)
      setFichiers((avant) => ajouterFichiers(avant, ajoutes))
    }
    setAvisSaisie(refus.length > 0 ? refus.map((i) => `« ${i.nom} » : ${i.erreur}`).join(' · ') : null)
  }, [memoriserFichiersConnus])

  const choisirFichiers = useCallback(() => {
    void app
      .ChoisirFichiers()
      .then(joindre)
      .catch((e: unknown) => setAvisSaisie(e instanceof Error ? e.message : 'sélecteur de fichiers indisponible'))
  }, [joindre])

  const analyserPressePapiers = useCallback((consigne: string) => {
    setAvisSaisie(null)
    void app
      .LirePressePapiers()
      .then((r) => {
        if (r.erreur) {
          setAvisSaisie(r.erreur)
          return
        }
        if (r.genre === 'texte' && r.texte) {
          setCollage({ texte: r.texte, tronque: Boolean(r.tronque) })
        } else if (r.genre === 'image' && r.fichier) {
          const capture: Fichier = {
            nom: r.nom ?? 'capture.png', taille: r.taille ?? 0, chemin: r.fichier, id: r.id,
          }
          memoriserFichiersConnus([capture])
          setFichiers((avant) => ajouterFichiers(avant, [capture]))
        } else {
          setAvisSaisie('Le presse-papiers est vide (ou contient un format non pris en charge, comme des fichiers copiés).')
          return
        }
        if (consigne) setTexteSaisi((avant) => (avant.trim() ? avant : consigne))
      })
      .catch((e: unknown) => setAvisSaisie(e instanceof Error ? e.message : 'presse-papiers illisible'))
  }, [memoriserFichiersConnus])

  // Dépôt de fichiers (App.tsx) : décrits par Go puis joints ; la barre
  // mini repasse en panneau pour montrer la saisie.
  useEffect(() => {
    const contenus = depot?.contenus ?? []
    if (!depot || (depot.chemins.length === 0 && contenus.length === 0)) return
    if (panneauRef.current === 'vitrine') ouvrirVolet(null) // le fichier joint se voit dans le chat
    let vivant = true
    if (modeRef.current === 'mini') void app.DefinirMode('compact')
    const lire = depot.chemins.length === 0
      ? lireContenus(contenus)
      : app.DecrireFichiers(depot.chemins).then((infos) =>
        contenus.length > 0 && infos.length > 0 && infos.every((i) => i.erreur === 'chemin non autorisé')
          ? lireContenus(contenus)
          : infos)
    void lire
      .then((infos) => {
        if (vivant) joindre(infos)
      })
      .catch((e: unknown) => {
        if (vivant) setAvisSaisie(e instanceof Error ? e.message : 'fichiers illisibles')
      })
    return () => {
      vivant = false
    }
  }, [depot, joindre, ouvrirVolet])

  // Ctrl+V d'une image ou d'un fichier copié. Un texte copié (même avec son
  // image, comme depuis Word ou Excel) se colle normalement.
  useEffect(() => {
    const coller = (e: ClipboardEvent) => {
      const contenus = Array.from(e.clipboardData?.files ?? [])
      const cible = e.target instanceof Element ? e.target : null
      const ailleurs = cible?.closest('input, textarea, select, [contenteditable="true"]')
      if (e.defaultPrevented || contenus.length === 0 || panneauRef.current !== null) return
      if (ailleurs && !ailleurs.closest('.barre-saisie')) return
      if (e.clipboardData?.getData('text/plain').trim()) return
      e.preventDefault()
      void lireContenus(contenus)
        .then(joindre)
        .catch(() => setAvisSaisie('image copiée illisible'))
    }
    document.addEventListener('paste', coller)
    return () => document.removeEventListener('paste', coller)
  }, [joindre])

  const arreter = useCallback(() => {
    // Lot 14c : clic sur Arrêter = bloc disparu aussitôt ; le nettoyage Go
    // (cancel) continue en arrière-plan.
    arreterVoix()
    erreurTourRef.current = true
    directMasque.current = true
    setDirect(null)
    // Lot 19-5 : Stop visible répond en moins d'une seconde — le volet
    // d'accord et la proposition de suite se ferment tout de suite.
    setAutorisation(null)
    setSuiteProposee(false)
    app.Arreter()
  }, [])

  const masquerDirect = useCallback(() => {
    directMasque.current = true
    setDirect(null)
    app.MasquerDirect()
  }, [])

  // Lot 14j-1 : aperçu et actions « Ouvrir avec » / « Afficher dans le dossier »
  // (toujours sur clic de l'utilisateur).
  const ouvrirApercu = useCallback((f: Fichier, images?: Fichier[]) => {
    setApercu({ fichier: f, images })
  }, [])
  // Lot 14l : lecture d'une réponse (bouton Écouter), réglages du moment.
  const samagent = lireSamagent(parametres)
  const modeSam = lireMode(parametres)
  const aliasActif = samagent[modeSam].choix
  const etatRaisonnement = etatReflexion(
    samagent[modeSam][aliasActif], modeleDeLAlias(samagent[modeSam][aliasActif], modeles), modeSam)
  const changerSamagent = useCallback(
    (suivant: Samagent) => changerParametre('samagent', suivant), [changerParametre])
  // Jauge et usage : relus à l'ouverture, à chaque fin de réponse et quand on
  // change de discussion. Fermée, seulement si la personne compacte elle-même.
  const memoireSuivie = reglagesOuverts || !samagent.avance.compact_auto
  useEffect(() => {
    if (enTour || !memoireSuivie) return
    app.ContexteInfo()
    if (reglagesOuverts) app.ListerDepenses()
  }, [enTour, memoireSuivie, reglagesOuverts, numeroDiscussion, samagent.avance.contexte])
  const noterReponse = useCallback((id: string, valeur: number) => {
    if (!id || ![1, -1, 0].includes(valeur)) return
    const avant = reactionsRef.current[id] ?? 0
    const suite = { ...reactionsRef.current }
    if (valeur === 0) delete suite[id]
    else suite[id] = valeur as 1 | -1
    reactionsRef.current = suite
    setReactions(suite)
    const revenir = () => {
      const retour = { ...reactionsRef.current }
      if (avant === 0) delete retour[id]
      else retour[id] = avant
      reactionsRef.current = retour
      setReactions(retour)
    }
    void Promise.resolve()
      .then(() => app.NoterReponse(id, valeur))
      .then((r) => {
        if (r?.nom === 'erreur') {
          revenir()
          setBulleSysteme(r.message || 'Réaction non enregistrée')
        }
      })
      .catch(() => {
        revenir()
        setBulleSysteme('Réaction non enregistrée : SAM ne répond pas')
      })
  }, [])
  const lireReponse = useCallback((id: string, texte: string) => {
    setErreurVoix(null)
    lireVoix(id, texte, {
      voixNom: parametres.voix_nom ?? '',
      vitesse: parametres.voix_vitesse ?? 1,
    })
  }, [parametres.voix_nom, parametres.voix_vitesse])
  const ouvrirAvecFichier = useCallback((f: Fichier) => {
    if (f.id) void Promise.resolve(app.OuvrirAvec(f.id)).then((r) => { if (r?.erreur) setAvisSaisie(r.erreur) }).catch(() => undefined)
  }, [])
  const afficherFichierDossier = useCallback((f: Fichier) => {
    if (f.id) void Promise.resolve(app.AfficherDansDossier(f.id)).then((r) => { if (r?.erreur) setAvisSaisie(r.erreur) }).catch(() => undefined)
  }, [])

  const annulerNoteClasseur = useCallback((noteId: string) => {
    if (!noteId) return
    setNotesClasseur((avant) => avant.filter((n) => n.note_id !== noteId))
    void Promise.resolve()
      .then(() => app.ClasseurAnnulerNote(noteId))
      .then((r) => {
        setClasseurVersion((v) => v + 1)   // après l'effacement, pas avant
        if (r?.erreur) setBulleSysteme(String(r.erreur))
      })
      .catch(() => undefined)
  }, [])
  const ouvrirFicheClasseur = useCallback((cle: string) => {
    if (!cle) return
    setFicheClasseurDemandee(cle)
    ouvrirVolet('memoire')
  }, [ouvrirVolet])

  const continuer = useCallback((valeur: boolean) => {
    app.Continuer(valeur)
    setSuiteProposee(false)
  }, [])

  const nouvelleSession = useCallback(() => {
    arreterTousMedias()
    arreterVoix()
    setLectureAuto(false)
    setReactions({})
    reactionsRef.current = {}
    setRaisonnements({})
    setMetas({})
    setColonneRaisonnement(null)
    setNotesClasseur([])
    setLimiteClasseur('')
    setFicheClasseurDemandee(null)
    app.NouvelleSession()
  }, [])

  // Garde-fou (plan mémoire-sessions) : la poubelle ne supprime plus directement.
  // On demande d'abord le compteur au pont, le volet s'affiche à la réponse.
  const demanderSuppression = useCallback(
    (id: string) => {
      const cible = sessions.find((s) => s.id === id)
      setSuppression({ id, titre: cible?.titre || 'Sans titre', nombre: null })
      app.CompterMemos(id)
    },
    [sessions],
  )

  const confirmerSuppression = useCallback(() => {
    if (!suppression) return
    const { id } = suppression
    arreterVoix()
    setSuppression(null)
    app.SupprimerSession(id) // envoi sec : refresh via pont:ok {supprime}
    if (id === sessionActive) {
      memoriserSession(null) // l'id reviendra via la réponse new_session
      app.NouvelleSession() // l'active est partie : repartir sur une vierge
    }
  }, [suppression, sessionActive])

  const renommerSession = useCallback((id: string, titre: string) => {
    app.RenommerSession(id, titre) // envoi sec : refresh via pont:ok {renomme} (Fix A revue)
  }, [])

  const memoriser = useCallback((texte: string) => {
    app.Memoriser(texte)
  }, [])

  const oublier = useCallback((n: number) => {
    app.Oublier(String(n))
  }, [])

  const compacter = useCallback(() => {
    setCompactage('en-cours')
    app.Compacter()
  }, [])

  const basculerDictee = useCallback(() => {
    arreterVoix()
    if (dicteeEnCours) {
      // Arrêt : le transcript s'insère dans la saisie (jamais envoyé direct).
      void app
        .DicteeArreter()
        .then((res: ResultatDictee) => {
          setDicteeEnCours(false)
          setDebutDictee(null)
          if (res.erreur) {
            setErreurDictee(res.erreur)
          } else if (res.texte) {
            setErreurDictee(null)
            setTexteSaisi((prev) => (prev ? `${prev.replace(/\s*$/, '')} ${res.texte}` : (res.texte ?? '')))
          } else {
            setErreurDictee(null) // silence : retour au repos, sans alerte
          }
        })
        .catch((e: unknown) => {
          setDicteeEnCours(false)
          setDebutDictee(null)
          setErreurDictee(e instanceof Error ? e.message : 'dictée impossible')
        })
      return
    }
    setErreurDictee(null)
    setDicteeEnCours(true) // état affiché aussitôt (Hex peut être lent au 1er appel)
    setDebutDictee(Date.now())
    void app
      .DicteeDemarrer()
      .then((res: ResultatDictee) => {
        if (res.erreur) {
          setDicteeEnCours(false)
          setDebutDictee(null)
          setErreurDictee(res.erreur)
        }
      })
      .catch((e: unknown) => {
        setDicteeEnCours(false)
        setDebutDictee(null)
        setErreurDictee(e instanceof Error ? e.message : 'dictée impossible')
      })
  }, [dicteeEnCours])

  const annulerDictee = useCallback(() => {
    if (!dicteeEnCours) return
    // Annuler libère quand même le micro côté Hex (stop), mais le texte est
    // jeté : rien n'est inséré, rien n'est envoyé (cf. test « Annuler »).
    void app
      .DicteeArreter()
      .then(() => {
        setDicteeEnCours(false)
        setDebutDictee(null)
        setErreurDictee(null)
      })
      .catch((e: unknown) => {
        setDicteeEnCours(false)
        setDebutDictee(null)
        setErreurDictee(e instanceof Error ? e.message : 'dictée impossible')
      })
  }, [dicteeEnCours])


  // ── lot 14n : « Parler à SAM » ──
  useEffect(() => { etatParlerRef.current = etatParler }, [etatParler])
  useEffect(() => { enTourRef.current = enTour }, [enTour])

  // Lot 14d : apparition du bloc écran direct quand SAM utilise page.py.
  // Rien n'émet pont:navigateur_direct pour page.py (seul le gestionnaire
  // browse Go l'émet, sur commande browse) : pendant un tour où SAM a cité
  // page.py, on sonde EcranPageInfo (lecture de service.json côté Go,
  // bornée au tour, 400 ms) et on monte le bloc dès que le service répond
  // — y compris tour court : le service démarre pendant « ouvrir », le
  // sondage le voit, NavigateurDirect ouvre aussitôt le flux. Service
  // resté d'un tour précédent sans page.py cité : aucun bloc. Bloc déjà
  // actif (browse ou page) : pas de sondage ; si browse se termine
  // (événement fin) et que page.py a été cité, le sondage reprend.
  // Masqué/Arrêter/réglages éteints : jamais monté.
  const directPagePossible =
    enTour &&
    parametres.navigateur_direct !== false &&
    parametres.page_sans_fenetre !== false
  useEffect(() => {
    if (!directPagePossible || direct !== null) return
    let arrete = false
    const sonder = async () => {
      if (arrete || directMasque.current || !pageUtilisee.current) return
      try {
        const infos = await app.EcranPageInfo?.()
        if (arrete || directMasque.current || !infos?.url || !infos.jeton) return
        setDirect(
          (avant) =>
            avant ?? { etat: 'actif', titre: '', domaine: '', image: '', source: 'page' },
        )
      } catch {
        // Binding absent/échec : pas de bloc, comportement actuel.
      }
    }
    void sonder()
    const minuteur = window.setInterval(() => void sonder(), 400)
    return () => {
      arrete = true
      window.clearInterval(minuteur)
    }
  }, [directPagePossible, direct])
  useEffect(() => { autorisationRef.current = autorisation }, [autorisation])
  useEffect(() => { godmodeAttenteRef.current = godmodeAttente }, [godmodeAttente])
  useEffect(() => { suiteProposeeRef.current = suiteProposee }, [suiteProposee])
  useEffect(() => { dicteeEnCoursRef.current = dicteeEnCours }, [dicteeEnCours])
  useEffect(() => { voixEtatRef.current = voixEtat.etat }, [voixEtat.etat])

  // Lot 16C « Présence de SAM » : prévenir Go quand SAM est occupé
  // (répond, écoute — dictée ou « Parler à SAM » — ou parle) pour
  // qu'aucun message de présence ne parte pendant ce temps. Envoi
  // seulement au changement, premier envoi au montage pour resync
  // après rechargement ; binding absent (vieux double de test,
  // hors Wails) = silence, jamais d'exception dans un effet.
  const attenteRobot = autorisation !== null || suiteProposee || godmodeAttente
  const ecouteRobot = dicteeEnCours || etatParler === 'ecoute'
  const dortRobot = useSommeil(enTour || attenteRobot || ecouteRobot)
  const humeurRobot = humeurDe({
    attente: attenteRobot, ecoute: ecouteRobot, enTour, activite: activiteRobot,
    eclair: eclairRobot, dort: dortRobot,
  })
  const samActif = enTour || dicteeEnCours || etatParler !== 'repos' || voixEtat.etat === 'lecture'
  const samActifEnvoye = useRef<boolean | null>(null)
  useEffect(() => {
    if (samActifEnvoye.current === samActif) return
    samActifEnvoye.current = samActif
    try {
      void app.PresenceEtatSam(samActif)?.catch(() => undefined)
    } catch { /* hors application de bureau */ }
  }, [samActif])

  const direParler = useCallback((texte: string) => {
    const reglages = parametresRef.current
    lireVoix('parler-sam', texte, {
      voixNom: reglages.voix_nom ?? '', vitesse: reglages.voix_vitesse ?? 1,
    })
  }, [])

  const nettoyerParler = useCallback(() => {
    minuteursParler.current.forEach((m) => window.clearTimeout(m))
    minuteursParler.current = []
    fluxMicroRef.current?.arreter()
    fluxMicroRef.current = null
    setNiveauMicro(0)
  }, [])

  const terminerParler = useCallback(() => {
    nettoyerParler()
    parlerTourRef.current = false
    setEtatParler('repos')
    setMessageParler('')
    const avant = fenetreAvantParler.current
    fenetreAvantParler.current = null
    if (avant) void app.ParlerTermine(avant.cacheAvant, avant.modeAvant).catch(() => undefined)
  }, [nettoyerParler])

  const terminerParlerAvecMessage = useCallback((message: string) => {
    nettoyerParler()
    parlerTourRef.current = false
    setEtatParler('repos')
    setMessageParler(message)
    if (minuteurMessageParler.current !== null) {
      window.clearTimeout(minuteurMessageParler.current)
    }
    minuteurMessageParler.current = window.setTimeout(() => {
      minuteurMessageParler.current = null
      terminerParler()
    }, 6000)
  }, [nettoyerParler, terminerParler])

  const terminerEcouteParler = useCallback(() => {
    if (etatParlerRef.current !== 'ecoute') return
    nettoyerParler()
    setEtatParler('transcription')
    setMessageParler('Je transcris')
    void app.DicteeArreter().then((res: ResultatDictee) => {
      setDicteeEnCours(false)
      setDebutDictee(null)
      const texte = (res.texte ?? '').trim()
      if (res.erreur) {
        direParler(res.erreur)
        terminerParlerAvecMessage(res.erreur)
        return
      }
      if (!texte || estStopOuMerci(texte)) {
        terminerParler()
        return
      }
      if (estCommandeSlash(texte)) {
        direParler('Les commandes ne passent pas par la voix.')
        terminerParlerAvecMessage('Les commandes ne passent pas par la voix.')
        return
      }
      if (godmodeAttenteRef.current || suiteProposeeRef.current) {
        direParler("Réponds à l'écran.")
        terminerParlerAvecMessage("Réponds à l'écran.")
        return
      }
      const action = commandeMedia(texte)
      const fait = action && piloterMedia(action)
      if (fait) {
        terminerParlerAvecMessage(fait)
        return
      }
      parlerTourRef.current = true
      setEtatParler('reflexion')
      setMessageParler('Je réfléchis')
      dernierEnvoiBrut.current = texte
      app.EnvoyerMessageVocal(texte)
      envoyer({ type: 'messageUtilisateur', texte })
    }).catch((e: unknown) => {
      setDicteeEnCours(false)
      terminerParlerAvecMessage(e instanceof Error ? e.message : 'transcription impossible')
    })
  }, [direParler, envoyer, nettoyerParler, terminerParler, terminerParlerAvecMessage])

  const demarrerEcouteParler = useCallback(() => {
    if (statutDictee && !statutDictee.disponible) {
      direParler('Hex est absent. Ouvre les paramètres, section voix.')
      terminerParlerAvecMessage('Hex est absent : voir Paramètres > Voix.')
      return
    }
    arreterVoix()
    setEtatParler('ecoute')
    setMessageParler("Je t'écoute")
    setDicteeEnCours(true)
    setDebutDictee(Date.now())
    const lancerHex = (essai: number) => {
      void app.DicteeDemarrer().then((res: ResultatDictee) => {
        if (!res.erreur) return
        if (essai === 0 && etatParlerRef.current === 'ecoute') {
          window.setTimeout(() => lancerHex(1), 700)
          return
        }
        setDicteeEnCours(false)
        direParler(res.erreur)
        terminerParlerAvecMessage(res.erreur)
      }).catch((e: unknown) => {
        setDicteeEnCours(false)
        terminerParlerAvecMessage(e instanceof Error ? e.message : 'micro impossible')
      })
    }
    lancerHex(0)
    // Niveau micro + fin de phrase (audio ni enregistré ni envoyé).
    const detecteur = new DetecteurSilence()
    let parle = false
    const minuteur8 = window.setTimeout(() => {
      // Rien détecté en 8 s : on transcrit quand même (Hex rend vide si
      // c'est vraiment du silence, SAM se rendort).
      if (!parle) terminerEcouteParler()
    }, 8000)
    const minuteur60 = window.setTimeout(() => terminerEcouteParler(), 60_000)
    minuteursParler.current.push(minuteur8, minuteur60)
    const media = navigator.mediaDevices
    if (!media?.getUserMedia) {
      window.clearTimeout(minuteur8)
      setMessageParler("Je t'écoute — appuie encore pour terminer.")
      return
    }
    void media.getUserMedia({ audio: true }).then((flux) => {
      if (etatParlerRef.current !== 'ecoute') {
        flux.getTracks().forEach((t) => t.stop())
        return
      }
      const contexte = new AudioContext()
      const source = contexte.createMediaStreamSource(flux)
      const analyseur = contexte.createAnalyser()
      analyseur.fftSize = 512
      source.connect(analyseur)
      const donnees = new Uint8Array(analyseur.fftSize)
      const intervalle = window.setInterval(() => {
        analyseur.getByteTimeDomainData(donnees)
        let somme = 0
        for (const v of donnees) somme += ((v - 128) / 128) ** 2
        const niveau = Math.sqrt(somme / donnees.length)
        setNiveauMicro(Math.min(1, niveau * 4))
        if (detecteur.mesurer(niveau, Date.now())) terminerEcouteParler()
        if (detecteur.aParle) parle = true
      }, 100)
      fluxMicroRef.current = {
        arreter: () => {
          window.clearInterval(intervalle)
          flux.getTracks().forEach((t) => t.stop())
          void contexte.close().catch(() => undefined)
        },
      }
    }).catch(() => {
      window.clearTimeout(minuteur8)
      setMessageParler("Je t'écoute — micro du navigateur refusé, appuie encore pour terminer.")
    })
  }, [direParler, nettoyerParler, statutDictee, terminerEcouteParler, terminerParler, terminerParlerAvecMessage])

  useEffect(() => { demarrerEcouteParlerRef.current = demarrerEcouteParler }, [demarrerEcouteParler])

  const annulerParler = useCallback(() => {
    if (etatParlerRef.current === 'ecoute') {
      nettoyerParler()
      void app.DicteeArreter().catch(() => undefined)
      setDicteeEnCours(false)
    }
    arreterVoix()
    terminerParler()
  }, [nettoyerParler, terminerParler])

  const appuiParler = useCallback((cacheAvant: boolean, modeAvant: string) => {
    if (minuteurMessageParler.current !== null) {
      window.clearTimeout(minuteurMessageParler.current)
      minuteurMessageParler.current = null
    }
    if (!fenetreAvantParler.current) {
      fenetreAvantParler.current = { cacheAvant, modeAvant }
    }
    if (etatParlerRef.current === 'ecoute') {
      terminerEcouteParler()
      return
    }
    if (godmodeAttenteRef.current || suiteProposeeRef.current) {
      terminerParlerAvecMessage("Réponds à l'écran")
      direParler("Réponds à l'écran.")
      void app.DefinirMode('compact')
      return
    }
    if (autorisationRef.current !== null) {
      setEtatParler('accord')
      setMessageParler('Attend ton accord')
      direParler("J'ai besoin de ton accord à l'écran.")
      const avant = fenetreAvantParler.current
      if (avant.cacheAvant || avant.modeAvant === 'mini') void app.DefinirMode('compact')
      return
    }
    // Travail en cours AVANT la parole : « Je suis encore dessus » se lit
    // pendant le tour, un appui ne doit pas lancer d'écoute.
    if (enTourRef.current) {
      direParler('Je suis encore dessus.')
      if (!parlerTourRef.current) {
        terminerParlerAvecMessage('Je suis encore dessus')
      } else {
        setMessageParler('Je suis encore dessus')
      }
      return
    }
    if (dicteeEnCoursRef.current) {
      terminerParlerAvecMessage('Le micro est déjà utilisé')
      return
    }
    if (voixEtat.etat === 'lecture') {
      arreterVoix()
      demarrerEcouteParler()
      return
    }
    demarrerEcouteParler()
  }, [demarrerEcouteParler, direParler, terminerEcouteParler, terminerParler,
    terminerParlerAvecMessage, voixEtat.etat])

  useEffect(() => {
    try {
      return souscrire('parler:appui', (d: { cacheAvant?: boolean; modeAvant?: string }) => {
        appuiParler(d?.cacheAvant === true, d?.modeAvant ?? 'complet')
      })
    } catch {
      return undefined
    }
  }, [appuiParler])

  // Échap annule l'écoute ; fermeture/veille : micro arrêté.
  useEffect(() => {
    const touche = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && etatParlerRef.current === 'ecoute') {
        e.preventDefault()
        e.stopPropagation()
        annulerParler()
      }
    }
    const fermeture = () => {
      if (etatParlerRef.current === 'ecoute') annulerParler()
    }
    window.addEventListener('keydown', touche, true)
    window.addEventListener('pagehide', fermeture)
    window.addEventListener('beforeunload', fermeture)
    return () => {
      window.removeEventListener('keydown', touche, true)
      window.removeEventListener('pagehide', fermeture)
      window.removeEventListener('beforeunload', fermeture)
    }
  }, [annulerParler])

  // Suite de conversation : après la réponse lue, réécoute 8 s (jamais
  // pendant qu'il parle). Sinon, fenêtre remise comme avant.
  const voixPrecedente = useRef(voixEtat.etat)
  useEffect(() => {
    const avant = voixPrecedente.current
    voixPrecedente.current = voixEtat.etat
    if (avant !== 'lecture' || voixEtat.etat !== 'arret') return
    if (etatParlerRef.current !== 'reponse' || !parlerTourRef.current) return
    parlerTourRef.current = false
    if (parametresRef.current.voix_continuer !== false) {
      demarrerEcouteParler()
    } else {
      terminerParler()
    }
  }, [voixEtat.etat, demarrerEcouteParler, terminerParler])

  // ── vocal (mode_audio vocal : l'audio part, SAM transcrit) ──
  function blobVersBase64(blob: Blob): Promise<string> {
    return new Promise((resolve, reject) => {
      const lecteur = new FileReader()
      lecteur.onload = () => {
        const url = String(lecteur.result ?? '')
        const virgule = url.indexOf(',')
        resolve(virgule >= 0 ? url.slice(virgule + 1) : '')
      }
      lecteur.onerror = () => reject(new Error('lecture audio impossible'))
      lecteur.readAsDataURL(blob)
    })
  }

  const demarrerVocal = useCallback(() => {
    arreterVoix()
    setErreurDictee(null)
    setDicteeEnCours(true)
    setDebutDictee(Date.now())
  }, [])

  const envoyerVocal = useCallback((blob: Blob, extension: string, dureeSec: number) => {
    setDicteeEnCours(false)
    setDebutDictee(null)
    void blobVersBase64(blob)
      .then((b64) => app.EnvoyerVocal(b64, extension, dureeSec))
      .then((res: ResultatVocal) => {
        if (res.erreur) setErreurDictee(res.erreur)
      })
      .catch((e: unknown) => {
        setErreurDictee(e instanceof Error ? e.message : 'vocal illisible')
      })
  }, [])

  const annulerVocal = useCallback(() => {
    // Enregistreur déjà jeté côté barre : on ne fait que retomber au repos.
    // Surtout : aucun appel Hex ici (rien n'a été dicté).
    setDicteeEnCours(false)
    setDebutDictee(null)
    setErreurDictee(null)
  }, [])

  const erreurVocale = useCallback((message: string) => {
    setDicteeEnCours(false)
    setDebutDictee(null)
    setErreurDictee(message)
  }, [])

  const partager = useCallback(() => {
    void app
      .Partager()
      .then(setPartage)
      .catch((e: unknown) => {
        setPartage({
          disponible: true,
          actif: false,
          erreur: e instanceof Error ? e.message : 'partage impossible',
        })
      })
  }, [])

  const arreterPartage = useCallback(() => {
    void app
      .ArreterPartage()
      .then(() => app.StatutPartage())
      .then(setPartage)
      .catch(() => {
        setPartage({ disponible: true, actif: false })
      })
  }, [])


  // M5 : bascule depuis la ref synchrone — deux clics rapides avant re-render
  // calculent depuis la même valeur fraîche, pas depuis une prop périmée.
  const basculerSkill = useCallback(
    (nom: string) => {
      const cur = skillsRef.current
      changerParametre(
        'skills_actifs',
        cur.includes(nom) ? cur.filter((s) => s !== nom) : [...cur, nom],
      )
    },
    [changerParametre],
  )

  const repondreAutorisation = useCallback(
    (autoriser: boolean, session: boolean, elever: boolean, reporter = false) => {
      void app.Autoriser(autoriser, session, elever, reporter)
      setAutorisation(null) // le tour reprend (ou s'interrompt) côté pont
    },
    [],
  )

  // Fenêtre complète étroite : marges de la conversation réduites.
  useEffect(() => {
    const surRedim = () => {
      setEtroit(window.innerWidth < LARGEUR_ETROITE)
      setListeSansPlace(window.innerWidth < LARGEUR_LISTE)
    }
    window.addEventListener('resize', surRedim)
    return () => window.removeEventListener('resize', surRedim)
  }, [])
  const retourVisible = !compact && pile.length > 0 && !enVitrine && (pagePleine || panneau === null)
  useEffect(() => {
    if (!retourVisible) return
    const touche = (e: KeyboardEvent) => {
      if (!e.altKey || e.key !== 'ArrowLeft' || e.defaultPrevented) return
      e.preventDefault()
      reculer()
    }
    const souris = (e: MouseEvent) => {
      if (e.button !== 3) return
      e.preventDefault()
      reculer()
    }
    window.addEventListener('keydown', touche)
    window.addEventListener('mouseup', souris)
    return () => {
      window.removeEventListener('keydown', touche)
      window.removeEventListener('mouseup', souris)
    }
  }, [retourVisible, reculer])
  const contenuChatRef = useRef<HTMLDivElement | null>(null)
  useEffetsMonPC(contenuChatRef, !pagePleine, enTour)

  // Barre mini : décidée par l'app Go (inactivite.go, faits Windows :
  // curseur sur la fenêtre, premier plan + saisie récente, tour en cours).
  // Les événements focus/blur/mouseleave de WebView2 ne suffisaient pas.

  // Zoom clavier/molette en compact : Ctrl + molette, Ctrl+0 = 100 %.
  useEffect(() => {
    if (modeFenetre !== 'compact') return
    const molette = (e: WheelEvent) => {
      if (!e.ctrlKey) return
      e.preventDefault()
      changerZoom(zoom + (e.deltaY < 0 ? 10 : -10))
    }
    const touche = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.key === '0') {
        e.preventDefault()
        changerZoom(100)
      }
    }
    window.addEventListener('wheel', molette, { passive: false })
    window.addEventListener('keydown', touche)
    return () => {
      window.removeEventListener('wheel', molette)
      window.removeEventListener('keydown', touche)
    }
  }, [modeFenetre, zoom, changerZoom])

  // Lot 19-39 : même geste dans le chat en grande fenêtre ; seul le texte de
  // la discussion change. Les autres pages gardent leur molette.
  useEffect(() => {
    if (modeFenetre !== 'complet' || panneau !== null) return
    const regler = (n: number) => {
      const z = bornerZoom(n)
      setZoomTexte(z)
      setZoomMontre((avant) => avant + 1)
      try {
        localStorage.setItem(CLE_ZOOM_TEXTE, String(z))
      } catch {
        /* stockage indisponible */
      }
    }
    const molette = (e: WheelEvent) => {
      if (!e.ctrlKey || e.deltaY === 0) return
      if (!(e.target instanceof Element) || !e.target.closest('.conversation')) return
      e.preventDefault()
      regler(zoomTexte + (e.deltaY < 0 ? 10 : -10))
    }
    const touche = (e: KeyboardEvent) => {
      if (!e.ctrlKey || e.key !== '0') return
      e.preventDefault()
      regler(100)
    }
    window.addEventListener('wheel', molette, { passive: false })
    window.addEventListener('keydown', touche)
    return () => {
      window.removeEventListener('wheel', molette)
      window.removeEventListener('keydown', touche)
    }
  }, [modeFenetre, panneau, zoomTexte])

  const vide = etat.blocs.length === 0
  // Lot 14f : barre centrée sur l'accueil puis en bas au premier message —
  // transition 200 ms (FLIP), coupée si l'utilisateur a demandé moins d'animations.
  const zoneChatRef = useRef<HTMLElement | null>(null)
  // Changer de page, d'onglet ou de section : même entrée que Mon PC.
  useEntree(zoneChatRef, `${panneau ?? 'accueil'}|${panneau === 'parametres' ? sectionParametres : ''}`)
  const etaitVide = useRef(true)
  const rectBarre = useRef<DOMRect | null>(null)
  useLayoutEffect(() => {
    const zone = zoneChatRef.current?.querySelector('.barre-zone') as HTMLElement | null
    if (!zone) return
    if (etaitVide.current === vide) {
      if (vide) rectBarre.current = zone.getBoundingClientRect()
      return
    }
    const avant = rectBarre.current
    etaitVide.current = vide
    rectBarre.current = null
    if (!avant || typeof window.matchMedia !== 'function' ||
        window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const delta = avant.top - zone.getBoundingClientRect().top
    if (!delta || typeof zone.animate !== 'function') return
    zone.animate(
      [{ transform: `translateY(${delta}px)` }, { transform: 'translateY(0)' }],
      { duration: 200, easing: 'ease-out' },
    )
  }) // à chaque rendu : la position de départ suit la taille de la fenêtre

  if (modeFenetre === 'guide') {
    return (
      <div className="ecran-mini mp-theme" data-theme={parametres.theme} data-palette={parametres.palette}>
        <Guide etat={souris} enTour={enTour} autorisation={autorisation} surReponse={repondreAutorisation} />
      </div>
    )
  }

  if (mini) {
    const etatMini = autorisation !== null ? 'accord' : enTour ? 'ecrit' : 'repos'
    const libelleMini =
      etatMini === 'accord' ? 'Attend ton accord' : etatMini === 'ecrit' ? 'En train d’écrire…' : 'Au repos'
    return (
      <div className="ecran-mini mp-theme" data-theme={parametres.theme} data-palette={parametres.palette}>
        {direct && (
          <div className="mini-direct">
            <NavigateurDirect direct={direct} compact questionEnAttente={autorisation !== null || suiteProposee || godmodeAttente} surMasquer={masquerDirect} />
          </div>
        )}
        <button
          type="button"
          className="barre-mini"
          aria-label="Ouvrir MarexGen"
          title="Ouvrir MarexGen"
          onClick={() => void app.DefinirMode('compact')}
        >
          <span className="mini-robot" aria-hidden="true">◉</span>
          <span className={`voyant-compact mini-${etatMini}`} role="status" aria-label={libelleMini} />
          <span className="mini-texte">{messageParler || derniereNotif || libelleMini}</span>
          {etatParler === 'ecoute' && (
            <span className="barre-parler-niveau" aria-hidden="true">
              <span style={{ width: `${Math.round(niveauMicro * 100)}%` }} />
            </span>
          )}
          {notifsMini > 0 && (
            <span className="mini-compteur" aria-label={`${notifsMini} notification(s)`}>
              {notifsMini}
            </span>
          )}
        </button>
        {etatParler !== 'repos' && (
          <button type="button" className="mini-croix-parler"
            aria-label="Annuler l’écoute" onClick={annulerParler}>✕</button>
        )}
      </div>
    )
  }

  // Montrée dans le chat, ou au-dessus d'une page pleine (« Reporter »
  // depuis la bulle Windows ouvre l'Agenda).
  const banniereAlertes = alertesAgenda.length > 0 && !modulesEteints.includes('agenda') && (
          <div className="proposition-tache" role="status">
            {alertesAgenda.slice(0, 3).map((a) => (
              <div key={a.id}>
                <span>
                  Alerte : <strong>{a.titre}</strong>
                  {a.en_retard ? ' (en retard)' : a.manque ? ' (manquée)' : ''}
                </span>
                <div className="volet-boutons">
                  {a.source === 'liens' ? (
                    <>
                      <button type="button"
                        onClick={() => {
                          setAlertesAgenda((avant) => avant.filter((x) => x.id !== a.id))
                          setOuvrirLiensSignal((n) => n + 1)
                          ouvrirVolet('actualites')
                        }}>
                        Ouvrir les liens
                      </button>
                      <button type="button"
                        aria-label={`Plus tard : ${a.titre}`}
                        onClick={() => {
                          void app.AgendaAlerteAction(a.id, 'reporter-60')
                          setAlertesAgenda((avant) => avant.filter((x) => x.id !== a.id))
                        }}>
                        Plus tard
                      </button>
                    </>
                  ) : ([
                    ['fait', 'Fait'],
                    ['reporter-10', 'Reporter 10 min'],
                    ['reporter-60', 'Reporter 1 h'],
                    ['reporter-demain', 'Demain matin'],
                  ] as const).map(([action, nom]) => (
                    <button key={action} type="button"
                      aria-label={`${nom} : ${a.titre}`}
                      onClick={() => {
                        void app.AgendaAlerteAction(a.id, action)
                        setAlertesAgenda((avant) => avant.filter((x) => x.id !== a.id))
                      }}>
                      {nom}
                    </button>
                  ))}
                </div>
              </div>
            ))}
            {alertesAgenda.length > 3 && (
              <span>… et {alertesAgenda.length - 3} de plus dans l'agenda.</span>
            )}
            <div className="volet-boutons">
              <button type="button" className="bouton-continuer"
                onClick={() => ouvrirVolet('agenda')}>
                Ouvrir
              </button>
              <button type="button" onClick={() => setAlertesAgenda([])}>
                Fermer
              </button>
            </div>
          </div>
        )

  // Lot 19-37 : ces avis se montrent sur l'Accueil quand il est affiché, sinon
  // dans le chat ; jamais aux deux endroits.
  const avisHaut = (
      <>
        {etatMaj.message_a_jour && (
          <div className="bandeau-maj" role="status">
            <span className="bandeau-maj-texte">
              {etatMaj.message_a_jour}
              {(etatMaj.nouveautes_montrees ?? []).length > 0 &&
                ` Nouveautés : ${(etatMaj.nouveautes_montrees ?? []).join(' ')}`}
            </span>
            <button
              type="button"
              onClick={() => {
                if (typeof app.MiseAJourNouveautesVues === 'function') {
                  void app.MiseAJourNouveautesVues().then(setEtatMaj)
                }
              }}
            >
              Fermer
            </button>
          </div>
        )}
        {etatMaj.bandeau && (
          <div className="bandeau-maj" role="status">
            <span className="bandeau-maj-texte">
              Une mise à jour est prête
              {etatMaj.taille > 0 ? ` (${formaterTailleMAJ(etatMaj.taille)})` : ''}
              {etatMaj.telechargement
                ? ` — téléchargement ${formaterTailleMAJ(etatMaj.recu)}…`
                : ''}
              {etatMaj.erreur ? ` ${etatMaj.erreur}` : ''}
            </span>
            <button type="button" onClick={() => ouvrirSectionParametres('mises-a-jour')}>
              Voir
            </button>
            {etatMaj.telechargement ? (
              <button
                type="button"
                onClick={() => {
                  if (typeof app.MiseAJourAnnuler === 'function') {
                    void app.MiseAJourAnnuler().then(setEtatMaj)
                  }
                }}
              >
                Annuler
              </button>
            ) : etatMaj.sam_en_cours && !etatMaj.attente_sam ? (
              <button
                type="button"
                onClick={() => {
                  if (typeof app.MiseAJourAppliquer === 'function') {
                    void app.MiseAJourAppliquer(true).then(setEtatMaj)
                  }
                }}
              >
                Attendre la fin, puis mettre à jour
              </button>
            ) : (
              <button
                type="button"
                disabled={etatMaj.attente_sam}
                onClick={() => {
                  if (typeof app.MiseAJourAppliquer === 'function') {
                    void app.MiseAJourAppliquer(false).then(setEtatMaj)
                  }
                }}
              >
                {etatMaj.attente_sam ? 'Après le travail de SAM…' : 'Mettre à jour'}
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                if (typeof app.MiseAJourPlusTard === 'function') {
                  void app.MiseAJourPlusTard().then(setEtatMaj)
                }
              }}
            >
              Plus tard
            </button>
          </div>
        )}
        {relance !== null && (
          <div className="bandeau-crash" role="alert">
            {pontEpuise ? (
              <>
                <span>L’agent s’est arrêté après {relance} tentatives — la session est sauvegardée.</span>
                <button
                  type="button"
                  onClick={() => {
                    void app.RelancerPont()
                    setPontEpuise(false)
                    setRelance(null)
                  }}
                >
                  Relancer l’agent
                </button>
              </>
            ) : (
              <span>SAM a redémarré (essai {relance}). Ta conversation a été rechargée.</span>
            )}
            <button type="button" onClick={() => setRelance(null)}>
              Fermer
            </button>
          </div>
        )}
      </>
  )
  const avisMilieu = (
      <>
        {parametres.permission_migration === true && !migrationFermee && (
          <div className="bandeau-migration" role="status">
            <span>{'SAM travaille maintenant tout seul. Il te demande seulement avant de supprimer, modifier un de tes fichiers, envoyer ou payer.'}</span>
            <button
              type="button"
              onClick={() => {
                changerParametre('permission', 'lecture')
                setMigrationFermee(true)
              }}
            >
              Revenir à Plan
            </button>
            <button
              type="button"
              aria-label="Fermer"
              onClick={() => setMigrationFermee(true)}
            >
              ✕
            </button>
          </div>
        )}
        {carteApplis?.visible && (
          <div className="carte-spontanee carte-applis" role="status">
            <p className="carte-spontanee-texte">
              <strong>{carteApplis.titre}</strong>
            </p>
            <p className="carte-spontanee-texte">{carteApplis.message}</p>
            {carteApplis.peut_reprendre && (
              <div className="volet-boutons">
                <button
                  type="button"
                  className="bouton-continuer"
                  onClick={() => {
                    void app.LancerApplisChoisies(true)
                      .then(setCarteApplis).catch(() => undefined)
                  }}
                >
                  Installer maintenant
                </button>
              </div>
            )}
          </div>
        )}
      </>
  )
  const avisRecherches = (
      <>
        {recherchesSpontanees.map((r) => (
          <div key={r.id} className="carte-spontanee">
            <p className="carte-spontanee-texte">
              {r.sujet ? `Tu parlais de ${r.sujet}, j’ai trouvé ceci : ` : ''}
              {r.texte}
            </p>
            {r.sources.length > 0 && (
              <ul className="carte-spontanee-sources">
                {r.sources.map((src) => (
                  <li key={src.url}>
                    <a
                      href={src.url}
                      onClick={(e) => {
                        e.preventDefault()
                        void app.OuvrirLien(src.url)
                      }}
                    >
                      {src.titre}
                    </a>
                  </li>
                ))}
              </ul>
            )}
            <div className="volet-boutons">
              <button
                type="button"
                className="bouton-continuer"
                onClick={() => {
                  setRecherchesSpontanees((avant) => avant.filter((x) => x.id !== r.id))
                  ouvrirVolet(null)
                  const liens = r.sources.map((src) => src.url).join(' ')
                  envoyerMessage(
                    `Parlons de ${r.sujet || 'ta recherche'} : ${r.texte}${liens ? ` Sources : ${liens}` : ''}`,
                  )
                }}
              >
                En parler
              </button>
              <button
                type="button"
                onClick={() => {
                  setRecherchesSpontanees((avant) => avant.filter((x) => x.id !== r.id))
                  void app.RechercheSpontaneeRefuser(r.id)
                }}
              >
                Pas intéressé
              </button>
            </div>
          </div>
        ))}
      </>
  )
  const avisRappels = (
      <>
        {rappelsDus.length > 0 && (
          <div className="proposition-tache" role="status">
            <span>
              {rappelsDus.length === 1 ? 'Rappel' : `${rappelsDus.length} rappels`} :{' '}
              {rappelsDus.map((r, i) => (
                <span key={r.id}>
                  {i > 0 && ' · '}
                  <strong>{r.texte}</strong> ({heureRappel(r.quand)}
                  {r.manque ? ', manqué' : ''})
                </span>
              ))}
            </span>
            <div className="volet-boutons">
              <button
                type="button"
                className="bouton-continuer"
                onClick={() => ouvrirVolet('rappels')}
              >
                Voir dans Agenda &gt; Rappels
              </button>
              <button type="button" onClick={() => setRappelsDus([])}>
                Fermer
              </button>
            </div>
          </div>
        )}
      </>
  )

  // La discussion à reprendre : celle qui est ouverte, sinon la plus récente.
  const discussions = vraiesDiscussions(sessions)
  const attendReponse = autorisation !== null || suiteProposee || godmodeAttente
  const derniere = vide ? discussions[0] : sessions.find((x) => x.id === sessionActive)
  const aReprendre: DiscussionAReprendre | null = vide && !derniere ? null : {
    titre: derniere?.titre || (vide ? 'Nouvelle session' : 'Discussion en cours'),
    etat: attendReponse ? 'SAM attend ta réponse'
      : enTour ? 'SAM y travaille'
        : vide ? `Dernière discussion, ${groupeDe(derniere?.['modifié'] ?? '').toLowerCase()}` : 'Discussion en cours',
  }
  const lancerNouvelle = () => {
    // Lot 17-bis : « + » quitte une page pleine ; les autres panneaux, eux,
    // ne changent pas.
    if (pagePleine) allerAuChat()
    else setPile([])
    nouvelleSession()
  }
  const allerSession = (id: string) => {
    if (pagePleine) allerAuChat()
    else setPile([])
    // Déjà ouverte derrière la page : on y revient, sans la recharger
    // pendant que SAM y travaille.
    if (!pagePleine || vide || id !== sessionActive) ouvrirSession(id)
  }
  // Clé à molette ou réflexion ouverte, fenêtre étroite : la liste cède la
  // place et « Parler à SAM » ouvre le tiroir.
  const listePossible = !compact && !listeSansPlace && !reglagesOuverts && colonneRaisonnement === null
  const listeVisible = listePossible && !listeRepliee && !pagePleine

  return (
    <div
      className={`ecran-chat mp-theme${colonneRaisonnement !== null ? ' avec-raisonnement' : reglagesOuverts ? ' avec-reglages' : ''}${compact ? ' compact' : ''}${etroit && !compact ? ' etroit' : ''}${listeVisible ? ' avec-liste' : ''}`}
      data-theme={parametres.theme}
      data-palette={parametres.palette}
      style={{
        ['--zoom-compact' as string]: String(zoom / 100),
        ['--zoom-texte' as string]: String(zoomTexte / 100),
      }}
    >
      <Sidebar
          sessions={sessions}
          resumeNouveau={resumeNouveau}
          humeur={humeurRobot}
          sessionActive={sessionActive}
          pageActive={pageMenu}
          surPage={(page) => {
            ouvrirPage(page)
          }}
          surPanneau={(cible) => {
            ouvrirPanneauMenu(cible)
          }}
          retardAgenda={nombreRetardAgenda(rappels, new Date(), retardsAgenda)}
          surNouvelleSession={lancerNouvelle}
          surOuvrirSession={allerSession}
          surDemanderSuppression={(id) => {
            if (pagePleine) ouvrirVolet(null) // la question se pose dans le chat
            demanderSuppression(id)
          }}
          surRenommerSession={renommerSession}
          modeleActif={nomAlias(aliasActif)}
          relance={relance}
          surDeconnexion={async () => {
            arreterVoix()
            await app.Deconnecter() // §7.6 : oublie le mot de passe retenu
            surDeconnexion()        // retour à l'écran de connexion
          }}
          surActualiser={() => app.actualiser()}
          nouveautesActu={actuEnAttente && panneau !== 'actualites'
            ? compterNouvelles(actuEtat.articles, actuEnAttente.articles)
            : actuEtat.nouveautes}
          attenteReponse={pagePleine && attendReponse}
          majPrete={etatMaj.pastille}
          modulesEteints={modulesEteints}
          surListe={listePossible ? () => {
            if (pagePleine) {
              allerAuChat()
              replierListe(false)
            } else replierListe(!listeRepliee)
          } : pagePleine ? () => allerAuChat() : undefined}
        />
      {listeVisible && (
        <ColonneDiscussions
          sessions={discussions}
          sessionActive={sessionActive}
          largeur={largeurListe}
          surLargeur={changerLargeurListe}
          surReplier={() => replierListe(true)}
          surNouvelle={lancerNouvelle}
          surOuvrir={allerSession}
          surSupprimer={demanderSuppression}
          surRenommer={renommerSession}
        />
      )}
      <main
        className={`zone-chat${vide ? ' accueil-vide' : ' en-conversation'}${parametres.fond_halo === false ? ' fond-uni' : ''}${pagePleine ? ' page-pleine-affichee' : ''}${panneau === 'actualites' ? ' page-actualites-affichee' : ''}`}
        ref={zoneChatRef}
      >
        {retourVisible && (
          <div className="barre-retour">
            <button type="button" onClick={reculer} title="Alt + flèche gauche">
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1"
                strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M20 12H5M11 5.5 4.5 12l6.5 6.5" />
              </svg>
              Retour {RETOUR_VERS[pageDe(pile[pile.length - 1] ?? null)] ?? ''}
            </button>
          </div>
        )}
        {/* Lot 17-bis : page pleine affichée (Actualités, Mon PC) =
            chat monté derrière, caché et inerte (texte, fichiers,
            position, réponse en cours conservés ; le flux continue).
            Rien du chat n'apparaît. */}
        <div
          className={`chat-contenu${vide ? ' accueil-vide' : ''}${pagePleine ? ' chat-masque' : ''}`}
          ref={contenuChatRef}
          inert={pagePleine}
          aria-hidden={pagePleine || undefined}
        >
        <Fond />
        {zoomMontre > 0 && <span className="zoom-montre" role="status">Texte {zoomTexte} %</span>}
        {!enVitrine && avisHaut}
        {compact ? (
          <div className="barre-compacte">
            <span
              className={`voyant-compact${enTour ? ' actif' : ''}`}
              role="status"
              aria-label={enTour ? 'MarexGen écrit' : 'MarexGen au repos'}
            />
            <button
              type="button"
              aria-label="Réduire le texte"
              title="Réduire le texte (Ctrl + molette)"
              disabled={zoom <= ZOOM_MIN}
              onClick={() => changerZoom(zoom - 10)}
            >
              A−
            </button>
            <span className="zoom-valeur" aria-label="Zoom">{zoom}%</span>
            <button
              type="button"
              aria-label="Agrandir le texte"
              title="Agrandir le texte (Ctrl + molette)"
              disabled={zoom >= ZOOM_MAX}
              onClick={() => changerZoom(zoom + 10)}
            >
              A+
            </button>
            <input
              type="range"
              className="jauge-opacite"
              min={30}
              max={100}
              step={5}
              value={opacite}
              aria-label="Opacité"
              title={`Opacité ${opacite} %`}
              onChange={(e) => {
                const v = Number(e.target.value)
                surOpacite?.(v)
                void app.DefinirOpacite(v)
              }}
            />
            <button type="button" aria-label="Agrandir" title="Fenêtre complète" onClick={() => void app.BasculerCompact(false)}>
              ⤢
            </button>
            <button type="button" aria-label="Arrêter" title="Arrêter l’agent" onClick={arreter} disabled={!enTour}>
              ■
            </button>
            <button type="button" aria-label="Réduire" title="Ranger dans l’icône" onClick={() => void app.CacherFenetre()}>
              —
            </button>
          </div>
        ) : (
          <button
            type="button"
            className="bouton-mode-compact"
            onClick={() => void app.BasculerCompact(true)}
          >
            Mode compact
          </button>
        )}
        {!enVitrine && avisMilieu}
        {vide ? (
          <Accueil
            humeur={humeurRobot}
            prenom={parametres.prenom_accueil ?? ''}
            modulesEteints={modulesEteints}
            surRaccourci={(texte) => {
              setTexteSaisi(texte)
              window.requestAnimationFrame(() => {
                const champ = zoneChatRef.current?.querySelector('.champ-message-saisie') as HTMLTextAreaElement | null
                champ?.focus()
                try { champ?.setSelectionRange(texte.length, texte.length) } catch { /* input */ }
              })
            }}
          />
        ) : (
          <Conversation
            etat={etat}
            envoyer={envoyer}
            enTour={enTour}
            surChoix={surChoix}
            choixActifs={parametres.choix_actifs ?? true}
            choixBloques={autorisation !== null || suiteProposee || godmodeAttente}
            surRelancer={surChoix}
            lignesApercu={parametres.lignes_apercu ?? 3}
            direct={direct}
            compact={compact}
            surMasquerDirect={masquerDirect}
            fichiersConnus={fichiersConnus}
            surApercuFichier={ouvrirApercu}
            surOuvrirAvec={ouvrirAvecFichier}
            surAfficherDossier={afficherFichierDossier}
            vlcDispo={vlcDispo}
            lectureAuto={lectureAuto}
            voixEtat={voixEtat}
            surLireVoix={lireReponse}
            surPauseVoix={pauseVoix}
            surReprendreVoix={reprendreVoix}
            surArreterVoix={arreterVoix}
            metaOuverte={parametres.meta_ouverte === true}
            surBasculerMeta={() => changerParametre('meta_ouverte', !(parametres.meta_ouverte === true))}
            reactions={reactions}
            surNoterReponse={noterReponse}
            notesClasseur={notesClasseur.filter((g) => !g.session || !sessionActive || g.session === sessionActive)}
            surOuvrirClasseur={ouvrirFicheClasseur}
            surAnnulerNote={annulerNoteClasseur}
            raisonnements={raisonnements}
            metas={metas}
            surOuvrirRaisonnement={(cle) => {
              colonneAuto.current = false
              suiviRaisonnement.current = true
              setColonneRaisonnement(cle)
            }}
            surOuvrirSection={ouvrirSectionParametres}
          />
        )}
        {vide && !enVitrine && avisRecherches}
        {etapesReportees.map((e) => (
          <div key={e.id} className="carte-reportee">
            <p className="carte-reportee-texte">
              {e.phrase || 'Une étape attend ton accord.'}
            </p>
            {e.effets.length > 1 && (
              <ul className="volet-effets">
                {e.effets.map((effet, i) => (
                  <li key={`${effet.genre}-${i}`}>
                    <span>{effet.phrase}</span>
                    {effet.cibles.length > 0 && (
                      <ul className="volet-cibles">
                        {effet.cibles.map((cible) => (
                          <li key={cible}><code>{cible}</code></li>
                        ))}
                      </ul>
                    )}
                  </li>
                ))}
              </ul>
            )}
            <div className="volet-boutons">
              <button
                type="button"
                className="bouton-continuer"
                onClick={() => {
                  setEtapesReportees((avant) => avant.filter((x) => x.id !== e.id))
                  void app.ReprendreEtape(e.id)
                }}
              >
                Reprendre
              </button>
              <button
                type="button"
                onClick={() =>
                  setEtapesReportees((avant) => avant.filter((x) => x.id !== e.id))}
              >
                Laisser
              </button>
            </div>
          </div>
        ))}
        {panneau !== null && panneau !== 'parametres' && !pagePleine &&
          panneau !== 'memoire' && panneau !== 'contexte' && panneau !== 'corpus' &&
          panneau !== 'agenda' && panneau !== 'taches' && panneau !== 'rappels' && panneau !== 'notes' && (
          <aside
            className="panneau"
            role="dialog"
            aria-label={TITRES[panneau]}
            style={{ width: largeurPanneau }}
          >
            <PoigneeRedim
              label="Redimensionner le panneau"
              largeur={largeurPanneau}
              min={260}
              max={640}
              sens={-1}
              cote="gauche"
              surLargeur={changerLargeurPanneau}
            />
            <div className="panneau-entete">
              <h2>{TITRES[panneau]}</h2>
              <button type="button" onClick={reculer} aria-label="Fermer le panneau">
                ✕
              </button>
            </div>
            {panneau === 'aide' && <Aide />}
            {panneau === 'apropos' && (
              <div className="panneau-texte">
                <p>MarexGen — Chat · Code · Build · Innovate</p>
                <p>© Marexsoft Corporation</p>
              </div>
            )}
            {(panneau === 'profil' || panneau === 'preferences') && (
              <p className="panneau-texte">Bientôt disponible.</p>
            )}
          </aside>
        )}
        {(etatParler !== 'repos' || messageParler) && (
          <div className="barre-parler" role="status" aria-label={messageParler}>
            <span>{messageParler}</span>
            {etatParler === 'ecoute' && (
              <span className="barre-parler-niveau" aria-hidden="true">
                <span style={{ width: `${Math.round(niveauMicro * 100)}%` }} />
              </span>
            )}
            {messageParler.includes('Hex est absent') && (
              <button type="button" onClick={() => ouvrirSectionParametres('dictee')}>
                Paramètres &gt; Voix
              </button>
            )}
            <button type="button" aria-label="Annuler l’écoute" onClick={annulerParler}>✕</button>
          </div>
        )}
        {colonneRaisonnement !== null && raisonnements[colonneRaisonnement] && (
          <aside className="colonne-raisonnement" role="dialog" aria-label="Réflexion">
            <div className="colonne-raisonnement-entete">
              <h2>Réflexion</h2>
              <span>{enTour ? dureeRaisonnement
                : Math.round(raisonnements[colonneRaisonnement].duree ?? dureeRaisonnement)} s</span>
              <button type="button" aria-label="Fermer la réflexion"
                onClick={() => fermerColonneRaisonnement(true)}>✕</button>
            </div>
            <div className="colonne-raisonnement-texte" ref={zoneRaisonnementRef}
              onScroll={(e) => {
                const zone = e.currentTarget
                suiviRaisonnement.current =
                  zone.scrollHeight - zone.scrollTop - zone.clientHeight < 40
              }}>
              {raisonnements[colonneRaisonnement].texte}
            </div>
          </aside>
        )}
        {reglagesOuverts && colonneRaisonnement === null && !pagePleine && (
          <ColonneReglages
            parametres={parametres}
            samagent={samagent}
            mode={modeSam}
            modeles={modeles}
            contexte={contexte}
            enTour={enTour}
            compactage={compactage}
            session={reglagesSession}
            usage={depenses?.discussion ?? null}
            surSamagent={changerSamagent}
            surSession={(suivant) => {
              setReglagesSession(suivant)
              app.SessionReglages(suivant)
            }}
            surCompacter={compacter}
            surSecours={() => ouvrirSectionParametres('api')}
            surFermer={fermerReglages}
          />
        )}
        {panneau === 'parametres' && (
          // Limite connue (revue) : pas de focus-trap ni de retour focus —
          // OK pour ce lot (modale utilitaire, pas de saisie critique).
          <div
            className="modale-overlay"
            data-testid="modale-parametres"
            onMouseDown={(e) => {
              if (e.target === e.currentTarget) reculer()
            }}
            onKeyDown={(e) => {
              if (e.key === 'Escape') reculer()
            }}
          >
            <div
              className="modale-carte plein-ecran"
              role="dialog"
              aria-modal="true"
              aria-label={TITRES[panneau]}
              tabIndex={-1}
              ref={refCarteModale}
            >
              <div className="panneau-entete">
                {historiqueSections.length > 0 && (
                  <button
                    type="button"
                    onClick={retourSection}
                    aria-label="Retour à la section précédente"
                    title="Revenir à la section précédente"
                  >
                    ←
                  </button>
                )}
                <h2>{TITRES[panneau]}</h2>
                <button type="button" onClick={reculer} aria-label="Fermer le panneau">
                  ✕
                </button>
              </div>
              <Parametres
                parametres={parametres}
                surParametre={changerParametre}
                modeles={modeles}
                competences={competences}
                surBasculerSkill={basculerSkill}
                depenses={depenses}
                coffre={coffre}
                cache={cache}
                navigateurs={navigateurs}
                browse={browse}
                dictee={statutDictee}
                partage={partage}
                surPartager={partager}
                surArreterPartage={arreterPartage}
                section={sectionParametres}
                surSection={(section) => allerSection(section)}
                surLireDocument={ouvrirApercu}
                etatModules={etatModules}
                surEtatModules={setEtatModules}
                modulesEteints={modulesEteints}
              />
            </div>
          </div>
        )}
        {suppression && (
          <div
            className="volet-autorisation"
            role="dialog"
            aria-label={`Supprimer ${suppression.titre} ?`}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setSuppression(null)
            }}
          >
            <span className="volet-texte">
              Supprimer « {suppression.titre} » ?{' '}
              {suppression.nombre === null
                ? 'Sa mémoire sera aussi effacée.'
                : suppression.nombre === 1
                  ? 'Sa mémoire (1 souvenir) sera aussi effacée.'
                  : `Sa mémoire (${suppression.nombre} souvenirs) sera aussi effacée.`}
            </span>
            <div className="volet-boutons">
              <button type="button" className="bouton-continuer" onClick={confirmerSuppression}>
                Supprimer
              </button>
              <button type="button" onClick={() => setSuppression(null)}>
                Annuler
              </button>
            </div>
          </div>
        )}
        {!enVitrine && avisRappels}
        {!pagePleine && banniereAlertes}
        {propositionDocument && panneau !== 'documents' && (
          <div className="proposition-tache" role="status">
            <span>SAM propose un texte pour ton document.</span>
            <div className="volet-boutons">
              <button
                type="button"
                className="bouton-continuer"
                onClick={() => ouvrirVolet('documents')}
              >
                Voir dans Documents
              </button>
              <button type="button" onClick={() => setPropositionDocument(null)}>
                Ignorer
              </button>
            </div>
          </div>
        )}
        {propositions.map((proposition) => (
          <div key={proposition} className="proposition-tache" role="status">
            <span>
              SAM propose une tâche : <strong>{proposition}</strong>
            </span>
            <div className="volet-boutons">
              <button
                type="button"
                className="bouton-continuer"
                onClick={() => {
                  app.AjouterTache(proposition)
                  setPropositions((liste) => liste.filter((p) => p !== proposition))
                }}
              >
                Ajouter aux tâches
              </button>
              <button
                type="button"
                onClick={() => setPropositions((liste) => liste.filter((p) => p !== proposition))}
              >
                Ignorer
              </button>
            </div>
          </div>
        ))}
        {bulleSysteme && (
          <div className="bulle-systeme bulle-alerte" role="status">
            <span>⚠️ {bulleSysteme}</span>
            <button type="button" onClick={() => setBulleSysteme(null)}>
              Fermer
            </button>
          </div>
        )}
        {erreurVoix && (
          <div className="bulle-systeme bulle-alerte erreur-voix" role="status">
            <span>{erreurVoix}</span>
            <button type="button" onClick={() => setErreurVoix(null)}>
              Fermer
            </button>
          </div>
        )}
        {!samagent.avance.compact_auto && !memoireVue && !vide
          && (contexte?.pourcentage ?? 0) >= MEMOIRE_PLEINE && (
          <div className="bandeau-memoire" role="status">
            <span>La mémoire de cette discussion est presque pleine. SAM va oublier le début.</span>
            <span>
              <button type="button" className="reglages-action" disabled={enTour || compactage === 'en-cours'} onClick={compacter}>
                {compactage === 'en-cours' ? 'Compactage…' : 'Compacter maintenant'}
              </button>{' '}
              <button type="button" className="reglages-action" onClick={() => setMemoireVue(true)}>Plus tard</button>
            </span>
          </div>
        )}
        <SaisieVivante saisie={saisie}>{(texte) => (
        <BarreSaisie
          enAccueil={vide}
          modeAgent={parametres.mode_agent ?? 'agent'}
          surModeAgent={(mode) => changerParametre('mode_agent', mode)}
          godmodeAttente={godmodeAttente}
          godmodeActif={godmodeActif}
          raisonnement={etatRaisonnement}
          surRaisonnement={() => changerSamagent(basculerReflexion(samagent, modeSam))}
          surEchap={() => {
            setGodmodeAttente(false)
            arreterVoix()
            void app.GodmodeVerrouiller()
          }}
          texte={texte}
          surTexte={setTexteSaisi}
          surEnvoyer={() => {
            const suite = envoyerMessage(texte, { collage, fichiers })
            if (suite === 'message') {
              setCollage(null)
              setFichiers([])
            }
            if (suite !== 'media') setAvisSaisie(null)
            setTexteSaisi('')
          }}
          enTour={enTour}
          surArreter={arreter}
          suiteProposee={suiteProposee}
          surContinuer={continuer}
          file={file}
          alias={aliasActif}
          surAlias={(choix) => changerSamagent({ ...samagent, [modeSam]: { ...samagent[modeSam], choix } })}
          reglagesOuverts={reglagesOuverts}
          surReglages={() => {
            if (reglagesOuverts) fermerReglages()
            else {
              setColonneRaisonnement(null)
              setReglagesOuverts(true)
            }
          }}
          webSearch={webSearch}
          surWebSearch={(actif) => changerParametre('web_defaut', actif)}
          permission={permission}
          surPermission={() => changerParametre('permission', cyclePermission(permission))}
          fichiers={fichiers}
          surFichiers={setFichiers}
          surChoisirFichiers={choisirFichiers}
          surApercuFichier={ouvrirApercu}
          surOuvrirAvec={ouvrirAvecFichier}
          surAfficherDossier={afficherFichierDossier}
          surPressePapiers={analyserPressePapiers}
          collage={collage}
          surRetirerCollage={() => setCollage(null)}
          avis={avisSaisie}
          skillsDispo={competences?.map((c) => c.nom) ?? []}
          skillsActifs={skillsActifs}
          surSkills={(skills) => changerParametre('skills_actifs', skills)}
          dicteeDispo={statutDictee?.disponible ?? false}
          dicteeEnCours={dicteeEnCours}
          debutDictee={debutDictee}
          erreurDictee={erreurDictee}
          modeAudio={parametres.mode_audio ?? 'dictee'}
          surDictee={basculerDictee}
          surMicroAbsent={() => ouvrirSectionParametres('dictee')}
          surAnnulerDictee={annulerDictee}
          surDemarrerVocal={demarrerVocal}
          surVocal={envoyerVocal}
          surAnnulerVocal={annulerVocal}
          surErreurVocale={erreurVocale}
        />
        )}</SaisieVivante>
        {/* une demande d'autorisation passe toujours devant l'aperçu */}
        {apercu && !autorisation && (
          <Apercu
            fichier={apercu.fichier}
            images={apercu.images}
            surFermer={() => {
              arreterTousMedias()
              setApercu(null)
            }}
            surOuvrirAvec={ouvrirAvecFichier}
            surAfficherDossier={afficherFichierDossier}
            vlcDispo={vlcDispo}
            compact={compact}
          />
        )}
        {autorisation && (
          <VoletAutorisation demande={autorisation} surReponse={repondreAutorisation} />
        )}
        </div>
        {enVitrine && (
          <div className="page-accueil">
            <PageAccueil
              prenom={parametres.prenom_accueil ?? ''}
              reprise={aReprendre}
              agenda={!modulesEteints.includes('agenda')}
              documents={!modulesEteints.includes('documents')}
              resume={sessions.find((x) => x.resume)}
              nouveautes={modulesEteints.includes('actualites') ? 0 : actuEtat.nouveautes}
              etatPC={modulesEteints.includes('monpc') ? null : monpcEtat}
              version={`${taches.length}-${rappels.length}-${classeurVersion}`}
              memoire={memoireAccueil}
              surDemander={() => {
                ouvrirVolet(null)
                if (!vide) nouvelleSession()
              }}
              surReprendre={() => {
                ouvrirVolet(null)
                if (vide && derniere) ouvrirSession(derniere.id)
              }}
              surResumes={() => ouvrirVolet('resumes')}
              surAgenda={() => ouvrirVolet('agenda')}
              surActualites={() => ouvrirVolet('actualites')}
              surFiche={ouvrirFicheClasseur}
              surMonPC={() => ouvrirVolet('monpc')}
              surCreer={(type) => {
                setDemandeDocument({ cle: Date.now(), type })
                ouvrirVolet('documents')
              }}
              surDocuments={() => ouvrirVolet('documents')}
              surDocument={(document) => {
                setDemandeDocument({ cle: Date.now(), type: String(document.type ?? ''), document })
                ouvrirVolet('documents')
              }}
            >
              {avisHaut}
              {avisMilieu}
              {avisRappels}
              {avisRecherches}
            </PageAccueil>
          </div>
        )}
        {/* Lot 17-bis : la page Actualités prend toute la place du chat,
            bord à bord à droite de la barre latérale — ni cadre, ni
            ombre, ni fermeture. Retour par la barre latérale seulement
            (Accueil, une session, « + ») ; un autre panneau ou
            Paramètres quitte aussi la page. Montée une fois, elle reste
            cachée derrière le chat pour retrouver onglet et position. */}
        {actuMontee && (
          <div
            className={`page-actualites${panneau === 'actualites' ? '' : ' page-masquee'}`}
            inert={panneau !== 'actualites'}
            aria-hidden={panneau !== 'actualites' || undefined}
          >
            <Gel visible={panneau === 'actualites'}>
            <Actualites
              etat={actuEtat}
              nouvelles={actuEnAttente ? compterNouvelles(actuEtat.articles, actuEnAttente.articles) : 0}
              resumeBloque={enTour || autorisation !== null || suiteProposee || godmodeAttente}
              visible={panneau === 'actualites'}
              surAfficherNouvelles={() => {
                if (!actuEnAttente) return
                actuEtatRef.current = { ...actuEnAttente, nouveautes: 0 }
                setActuEtat({ ...actuEnAttente, nouveautes: 0 })
                setActuEnAttente(null)
                void app.ActualitesMarquerVues().catch(() => undefined)
              }}
              surResumer={(article: ArticleActu) => {
                // Correction 13 : même chemin bloqué que les choix
                // (tour, autorisation, suite, Godmode) — le texte ne
                // part jamais comme mot de passe.
                if (enTour || autorisation !== null || suiteProposee || godmodeAttente) return
                ouvrirVolet(null)
                surChoix(texteResume(article))
              }}
              surActualiser={() => {
                app
                  .ActualitesActualiser()
                  .then((parti) => {
                    if (parti) setActuEtat((avant) => ({ ...avant, enCours: true }))
                  })
                  .catch(() => undefined)
              }}
              surOuvrirParametres={() => ouvrirSectionParametres('actualites')}
              ouvrirLiensSignal={ouvrirLiensSignal}
            />
            </Gel>
          </div>
        )}
        {pagePleine && banniereAlertes}
        {/* Lot 18-4 B : Mémoire page entière, hors de chat-contenu
            comme l'Agenda (sinon la page est inerte) ; volet en compact. */}
        {memoireMontee && (
          <Gel visible={panneau === 'memoire' || panneau === 'contexte' || panneau === 'corpus'}>
          <PanneauOnglets
            titre="Mémoire"
            visible={panneau === 'memoire' || panneau === 'contexte' || panneau === 'corpus'}
            actif={ongletMemoire}
            surOnglet={(cle) => ouvrirVolet(cle as OngletMemoire)}
            surFermer={reculer}
            pleine={!compact}
            style={compact ? { width: largeurPanneau } : undefined}
            avantEntete={compact ? (
            <PoigneeRedim
              label="Redimensionner le panneau"
              largeur={largeurPanneau}
              min={260}
              max={640}
              sens={-1}
              cote="gauche"
              surLargeur={changerLargeurPanneau}
            />
            ) : undefined}
            onglets={[
              { cle: 'memoire', icone: 'idee', nom: 'Mémoire', contenu: (
                <Memoire
                  items={memoire}
                  surMemoriser={memoriser}
                  surOublier={oublier}
                  ficheDemandee={ficheClasseurDemandee}
                  surFicheDemandeeConsommee={() => setFicheClasseurDemandee(null)}
                  messageLimite={limiteClasseur}
                  surFermerLimite={() => setLimiteClasseur('')}
                  version={classeurVersion}
                />
              ) },
              { cle: 'contexte', icone: 'contexte', nom: 'Contexte', contenu: (
                <Contexte info={contexte} surCompacter={compacter} />
              ) },
              { cle: 'corpus', icone: 'corpus', nom: 'Corpus', contenu: (
            <Corpus
              dossier={parametres.corpus_dossier ?? ''}
              etat={corpus}
              resultats={resultatsCorpus}
              surChoisirDossier={() => {
                void app
                  .ChoisirDossierCorpus()
                  .then((r) => {
                    if (r.erreur) {
                      const erreur = r.erreur
                      setCorpus((avant) => ({ ...(avant ?? (lireEtatCorpus({}) as EtatCorpus)), erreur }))
                    } else if (r.valeur) {
                      setResultatsCorpus(null)
                      setCorpus((avant) => (avant ? { ...avant, enCours: true, aJour: false, erreur: '' } : avant))
                      changerParametre('corpus_dossier', r.valeur)
                    }
                  })
                  .catch((e: unknown) => {
                    const erreur = e instanceof Error ? e.message : 'sélecteur de dossier indisponible'
                    setCorpus((avant) => ({ ...(avant ?? (lireEtatCorpus({}) as EtatCorpus)), erreur }))
                  })
              }}
              surRevenirDefaut={() => {
                setResultatsCorpus(null)
                setCorpus((avant) => (avant ? { ...avant, aJour: false, enCours: true, erreur: '' } : avant))
                changerParametre('corpus_dossier', '')
              }}
              surOuvrirDossier={() => {
                const chemin = corpus?.dossier || parametres.corpus_dossier || ''
                if (!chemin) return
                void app.OuvrirDossierCorpus(chemin).then((r) => {
                  if (r.erreur) {
                    const erreur = r.erreur
                    setCorpus((avant) => ({ ...(avant ?? (lireEtatCorpus({}) as EtatCorpus)), erreur }))
                  }
                })
              }}
              surReindexer={() => app.CorpusReindexer()}
              surChercher={(q, d) => app.CorpusChercher(q, d)}
              surEffacer={() => setResultatsCorpus(null)}
            />
              ) },
            ]}
          />
          </Gel>
        )}
        {/* Lot 18-4 A : l'Agenda, page pleine montée une fois. */}
        {agendaMontee && (
          <Gel visible={panneau === 'agenda' || panneau === 'taches' || panneau === 'rappels' || panneau === 'notes'}>
          <PanneauOnglets
            titre="Agenda"
            visible={panneau === 'agenda' || panneau === 'taches' || panneau === 'rappels' || panneau === 'notes'}
            actif={ongletAgenda}
            surOnglet={(cle) => ouvrirVolet(cle as OngletAgenda)}
            surFermer={reculer}
            pleine={!compact}
            nouveau={{ nom: 'Rendez-vous', surClic: () => {
              setDemandeAgenda({ cle: Date.now(), visite: { titre: '', type_rdv: 'autre' } })
              ouvrirVolet('agenda')
            } }}
            style={compact ? { width: largeurPanneau } : undefined}
            onglets={[
              { cle: 'agenda', icone: 'semaine', nom: 'Agenda', contenu: (
              <Agenda
                demandeExterne={demandeAgenda}
                surOuvrirDocument={(type, donnees) => {
                  setDemandeDocument({ cle: Date.now(), type, donnees })
                  ouvrirVolet('documents')
                }}
                surOuvrirBrouillon={(brouillonId) => {
                  setDemandeDocument({ cle: Date.now(), type: 'rapport', brouillonId })
                  ouvrirVolet('documents')
                }}
              />
            ) },
              { cle: 'taches', icone: 'faire', badge: taches.filter((t) => !t.fait).length, nom: 'Tâches', contenu: (
            <Taches
              taches={taches}
              resumeMatin={parametres.resume_matin !== false}
              surAjouter={(texte, date) => date
                ? app.AjouterTacheAvecDate(texte, date)
                : app.AjouterTache(texte)}
              surDate={(id, date) => app.DefinirDateTache(id, date)}
              surBasculer={(id) => app.BasculerTache(id)}
              surSupprimer={(id) => app.SupprimerTache(id)}
              surResumeMatin={(actif) => changerParametre('resume_matin', actif)}
              surLancerResume={() => app.LancerResumeMatin()}
            />
              ) },
              { cle: 'rappels', icone: 'alertes', badge: nombreRetardAgenda(rappels), retard: true, nom: 'Rappels', contenu: (
            <Rappels
              rappels={rappels}
              raccourci={raccourci.valeur}
              erreurRaccourci={raccourci.erreur}
              surAjouter={(quand, texte) => app.AjouterRappel(quand, texte)}
              surSupprimer={(id) => app.SupprimerRappel(id)}
              surRaccourci={(texte) => {
                lireBinding(() => app.DefinirRaccourci(texte))
                  .then((r) => setRaccourci({ valeur: r?.valeur ?? '', erreur: r?.erreur ?? '' }))
                  .catch((e: unknown) =>
                    setRaccourci((avant) => ({
                      ...avant,
                      erreur: e instanceof Error ? e.message : 'raccourci impossible',
                    })),
                  )
              }}
            />
              ) },
              { cle: 'notes', icone: 'notes', nom: 'Notes', contenu: <Notes /> },
            ]}
          />
          </Gel>
        )}
        {/* Lot 16A : la page « Mon PC », même mécanique qu'Actualités
            (pleine place, montée une fois puis cachée derrière le
            chat ; retour Accueil / session / « + » / autre panneau /
            Paramètres). */}
        {documentsMontee && (
          <div
            className={`page-documents${panneau === 'documents' ? '' : ' page-masquee'}`}
            inert={panneau !== 'documents'}
            aria-hidden={panneau !== 'documents' || undefined}
          >
            <Gel visible={panneau === 'documents'}>
            <Documents
              visible={panneau === 'documents'}
              surLireDocument={ouvrirApercu}
              surOuvrirAvec={ouvrirAvecFichier}
              surAfficherDossier={afficherFichierDossier}
              surDemanderSam={(texte, rester) => {
                if (enTour || autorisation !== null || suiteProposee || godmodeAttente) return false
                if (!rester) ouvrirVolet(null)
                setReponseSam('')
                envoyerMessage(texte)
                return true
              }}
              etatSam={{
                occupe: enTour,
                // Accord, suite ou Godmode : la décision se prend dans le chat.
                accord: autorisation !== null || suiteProposee || godmodeAttente,
                reponse: reponseSam,
                surVoir: () => ouvrirVolet(null),
              }}
              demandeExterne={demandeDocument}
              surMettreAgenda={(visite) => {
                setDemandeAgenda({ cle: Date.now(), visite })
                ouvrirVolet('agenda')
              }}
              propositionSam={propositionDocument}
              surPropositionSamTraitee={() => setPropositionDocument(null)}
            />
            </Gel>
          </div>
        )}
        {monpcMontee && (
          <div
            className={`page-monpc${panneau === 'monpc' ? '' : ' page-masquee'}`}
            inert={panneau !== 'monpc'}
            aria-hidden={panneau !== 'monpc' || undefined}
          >
            <Gel visible={panneau === 'monpc'}>
            <MonPC
              etat={monpcEtat}
              demandeBloquee={enTour || autorisation !== null || suiteProposee || godmodeAttente}
              visible={panneau === 'monpc'}
              surVerifier={verifierMonPC}
              surDemander={demanderMonPC}
              surIgnorerConseil={ignorerConseilMonPC}
            />
            </Gel>
          </div>
        )}
        {panneau === 'resumes' && (
          <div className="page-resumes">
            <ResumesMatin
              sessions={sessions}
              resume={resumePage}
              chargement={resumeChargement}
              erreur={resumeErreur}
              resumeNouveau={resumeNouveau}
              modulesEteints={modulesEteints}
              bloque={enTour || autorisation !== null || suiteProposee || godmodeAttente}
              surChoisir={demanderResume}
              surRefaire={() => {
                if (enTour || autorisation !== null || suiteProposee || godmodeAttente) return
                setResumeDemande(true)
                app.LancerResumeMatin()
              }}
              enPreparation={resumeDemande}
              surParler={(id) => {
                if (!id) return
                ouvrirSession(id)
                ouvrirVolet(null)
              }}
              surEcouter={(id, texte) => {
                if (texte) lireReponse(id, texte)
              }}
              surOuvrirAgenda={() => ouvrirVolet('agenda')}
              surOuvrirTaches={() => ouvrirVolet('taches')}
              surOuvrirMonPC={() => ouvrirVolet('monpc')}
            />
          </div>
        )}
      </main>
      {/* Lot 16C : bulle de présence, montée une fois, hors de la
          zone inerte des pages pleines (visible aussi sur
          Actualités / Mon PC), sous les modales et les volets
          d'autorisation. Pas en mode mini : la barre y est trop
          petite, Go n'y envoie rien d'utile. */}
      <PresenceBulle />
    </div>
  )
}

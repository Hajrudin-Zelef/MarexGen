import { EVENEMENT_LICENCE } from '../Licence'
import { ACCUEIL_VIDE } from '../components/PageAccueil'
import { type EtatModules, modulesEteints as listeModulesEteints } from '../modules'
import { type PageMenu, type OngletAgenda, lireOnglet, ONGLETS_AGENDA, type OngletMemoire, ONGLETS_MEMOIRE, ecrireOnglet } from '../navigation'
import { type SectionParametres } from '../parametres'
import { joursResumes } from '../resumes'
import { app, type CarteApplisChoisies, souscrire } from '../wails'
import { useState, useRef, useEffect, useCallback } from 'react'
import { pageDe, sessionMemorisee, type Panneau } from './outils'
import type { useTour } from './useTour'

export function usePages(p: ReturnType<typeof useTour> & { reprise: boolean | undefined }) {
  const { compact, reprise, resumeAttenteRef, resumePageId, sessions, setResumeChargement, setResumeErreur,
  setResumePage, setResumePageId } = p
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
  return { agendaMontee, allerAuChat, allerSection, carteApplis, carteApplisVisible, demanderResume,
  departChat, etatModules, historiqueSections, memoireAccueil, memoireMontee, modulesEteints,
  modulesEteintsRef, montrerVolet, ongletAgenda, ongletMemoire, ouvrirPage, ouvrirVolet, pageMenu, panneau,
  panneauRef, pile, reculer, resumeDemande, retourSection, sectionParametres, setAgendaMontee,
  setCarteApplis, setEtatModules, setHistoriqueSections, setMemoireMontee, setOngletAgenda, setOngletMemoire,
  setPageMenu, setPanneau, setPile, setResumeDemande, setSectionParametres }
}

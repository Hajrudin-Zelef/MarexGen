import { type EtatSouris } from '../components/Guide'
import { type DirectEtat } from '../components/NavigateurDirect'
import { type ActiviteRobot, useEclair } from '../etat-robot'
import { ETAT_MAJ_VIDE, lireEtatMAJ } from '../mise-a-jour'
import { type ResumePage } from '../resumes'
import { scrollbackReducer, etatInitial, type EvenementScrollback } from '../scrollback/reducteur'
import { type EtatMiseAJour, souscrire, type SessionInfo } from '../wails'
import { useReducer, useRef, useCallback, useEffect, useState } from 'react'
import { CLE_ZOOM, CLE_ZOOM_TEXTE, LARGEUR_ETROITE, LARGEUR_LISTE, bornerZoom, lireZoom, type ModeFenetre } from './outils'

export function useTour(p: { modeFenetre: ModeFenetre }) {
  const { modeFenetre } = p
  const compact = modeFenetre !== 'complet'
  const mini = modeFenetre === 'mini'
  const [raisonnements, setRaisonnements] = useState<Record<string, { texte: string; duree?: number }>>({})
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
  return { activiteRobot, bulleSysteme, changerZoom, compact, dernierEnvoiBrut, derniereNotif, direct,
  directMasque, eclairRobot, enTour, envoyer, etat, etatMaj, etroit, file, godmodeActif, godmodeAttente,
  listeSansPlace, mini, modePrecedent, modeRef, montrerRobot, notifsMini, ouvrirLiensSignal, pageUtilisee,
  pontEpuise, poser, poserBientot, queueTextePage, raisonnements, reduire, relance, resumeAttenteRef,
  resumeChargement, resumeErreur, resumeNouveau, resumePage, resumePageId, sessions, setActiviteRobot,
  setBulleSysteme, setDerniereNotif, setDirect, setEnTour, setEtatMaj, setEtroit, setFile, setGodmodeActif,
  setGodmodeAttente, setListeSansPlace, setModePrecedent, setNotifsMini, setOuvrirLiensSignal, setPontEpuise,
  setRaisonnements, setRelance, setResumeChargement, setResumeErreur, setResumeNouveau, setResumePage,
  setResumePageId, setSessions, setSouris, setSuiteProposee, setZoom, setZoomMontre, setZoomTexte,
  sortieEtape, souris, suiteProposee, tampon, zoom, zoomMontre, zoomTexte }
}

// Lot 19-51 : état des agents de SAM à l'écran — blocs par
// discussion, ligne « Résultat prêt », messages non lus, signalement
// de la fenêtre au pont. Un événement d'agent ne touche que son bloc
// (identités gardées) : la discussion entière ne se redessine pas.
// Souscriptions : seulement les noms pont:agents_* et pont:non_lus,
// dont ce hook est le seul propriétaire ; session_chargee arrive par
// le rappel surSessionChargeeAgents (un seul abonné par nom).
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  lireBlocAgents, lireBlocsAgents, poserBlocAgents, type BlocAgents,
} from '../agents'
import { app, souscrire } from '../wails'
import type { SessionInfo } from '../wails'
import type { EvenementScrollback } from '../scrollback/reducteur'

interface InfoAgents {
  cle: string
  session: string
  texte: string
  genre: 'resultat' | 'fermeture'
}

interface PropsAgents {
  sessionActive: string | null
  panneau: string | null
  pagePleine: boolean
  sessions: SessionInfo[]
  setSessions: (suite: SessionInfo[] | ((avant: SessionInfo[]) => SessionInfo[])) => void
  envoyer: (evenement: EvenementScrollback) => void
  texteTour: { current: string }
  ouvrirSession: (id: string) => void
  allerAuChat: () => void
}

export function useAgents(p: PropsAgents) {
  const {
    sessionActive, panneau, pagePleine, sessions, setSessions,
    envoyer, texteTour, ouvrirSession, allerAuChat,
  } = p
  const [blocsParSession, setBlocsParSession] = useState<Record<string, BlocAgents[]>>({})
  const [infos, setInfos] = useState<InfoAgents[]>([])
  const [nonLusCaches, setNonLusCaches] = useState(false)
  const sessionRef = useRef(sessionActive)
  sessionRef.current = sessionActive
  const pageRef = useRef({ panneau, pagePleine })
  pageRef.current = { panneau, pagePleine }
  // Réponses discussion_lue attendues : leur pont:ok {session, nombre}
  // ressemble à memory_count, surOK les laisse passer par ici.
  const discussionLueAttendue = useRef(new Map<string, number>())

  const poserBloc = useCallback((bloc: BlocAgents) => {
    setBlocsParSession((avant) => {
      const blocs = avant[bloc.session] ?? []
      const suite = poserBlocAgents(blocs, bloc)
      if (suite === blocs) return avant
      const prochain = { ...avant, [bloc.session]: suite }
      // Borne : 20 discussions gardées, les plus anciennes partent
      // (le pont garde les blocs, session_chargee les rend).
      const cles = Object.keys(prochain)
      if (cles.length > 20) {
        for (const cle of cles) {
          if (Object.keys(prochain).length <= 20) break
          if (cle !== bloc.session && cle !== sessionRef.current) delete prochain[cle]
        }
      }
      return prochain
    })
  }, [])

  const poserNonLus = useCallback((session: string, nombre: number) => {
    setSessions((avant) => {
      let change = false
      const suite = avant.map((s) => {
        if (s.id !== session || (s.non_lus ?? 0) === nombre) return s
        change = true
        return { ...s, non_lus: nombre }
      })
      return change ? suite : avant
    })
  }, [setSessions])

  // session_chargee (appelé par useAbonnements, seul abonné) : les
  // blocs de la discussion, encore là après un redémarrage. Le groupe
  // en cours est relu par agents_etat (réponse routée par surOK).
  const surSessionChargeeAgents = useCallback((d: Record<string, unknown>) => {
    const session = typeof d.session === 'string' ? d.session : ''
    if (!session) return
    const blocs = lireBlocsAgents(d.agents_blocs)
    setBlocsParSession((avant) => ({ ...avant, [session]: blocs }))
    setInfos((avant) => avant.filter((i) => i.session !== session))
    void app.AgentsEtat?.(session)
  }, [])

  // Réponse pont:ok d'agents_etat {session, blocs, groupe}, routée
  // par surOK avant la branche new_session.
  const surReponseAgents = useCallback((d: Record<string, unknown>) => {
    const session = typeof d.session === 'string' ? d.session : ''
    if (!session) return
    let blocs = lireBlocsAgents(d.blocs)
    const groupe = lireBlocAgents(d.groupe)
    if (groupe) blocs = poserBlocAgents(blocs, groupe)
    setBlocsParSession((avant) => ({ ...avant, [session]: blocs }))
  }, [])

  const consommerDiscussionLue = useCallback((session: string): boolean => {
    const quand = discussionLueAttendue.current.get(session)
    if (quand === undefined) return false
    discussionLueAttendue.current.delete(session)
    return Date.now() - quand < 10_000
  }, [])

  useEffect(() => {
    const desabonnements: Array<() => void> = []
    try {
      desabonnements.push(
        souscrire('pont:agents_etat', (d: Record<string, unknown>) => {
          const bloc = lireBlocAgents(d)
          if (bloc) poserBloc(bloc)
        }),
        souscrire('pont:agents_resultat_pret', (d: Record<string, unknown>) => {
          const session = typeof d.session === 'string' ? d.session : ''
          const titre = typeof d.titre === 'string' ? d.titre : ''
          if (!session) return
          // Déjà sous les yeux : la réponse est dans la discussion,
          // pas de ligne en plus.
          const { panneau: page, pagePleine: pleine } = pageRef.current
          if (session === sessionRef.current && !pleine && page === null) return
          const cle = `resultat-${String(d.groupe_id ?? session)}`
          setInfos((avant) => avant.some((i) => i.cle === cle) ? avant : [
            ...avant.slice(-4),
            { cle, session, genre: 'resultat' as const, texte: `Résultat prêt : ${titre}` },
          ])
        }),
        souscrire('pont:agents_info', (d: Record<string, unknown>) => {
          // forfait : déjà dans le bloc (ligne_forfait) ; arretes :
          // le bloc dit « Agents arrêtés ». fermeture : ligne dans la
          // discussion d'origine, montrée si elle est ouverte (le
          // transcript la garde pour la réouverture).
          if (d.genre !== 'fermeture') return
          const session = typeof d.session === 'string' ? d.session : ''
          const texte = typeof d.texte === 'string' ? d.texte : ''
          if (!session || !texte || session !== sessionRef.current) return
          const cle = `fermeture-${String(d.groupe_id ?? session)}`
          setInfos((avant) => avant.some((i) => i.cle === cle) ? avant : [
            ...avant.slice(-4),
            { cle, session, genre: 'fermeture' as const, texte },
          ])
        }),
        souscrire('pont:agents_correction', (d: Record<string, unknown>) => {
          // Retirer la dernière réponse affichée : la corrigée la
          // remplace. Autre discussion (tour discret) : rien à
          // retirer de l'écran ouvert.
          if (typeof d.session === 'string' && d.session
            && d.session !== sessionRef.current) return
          texteTour.current = ''
          envoyer({ type: 'retirerDerniereReponse' })
        }),
        souscrire('pont:non_lus', (d: Record<string, unknown>) => {
          const session = typeof d.session === 'string' ? d.session : ''
          const nombre = typeof d.nombre === 'number' ? Math.max(0, Math.floor(d.nombre)) : 0
          if (session) poserNonLus(session, nombre)
        }),
      )
    } catch {
      // Hors WebView2 (tests) : pas d'événements, l'écran reste calme.
    }
    return () => desabonnements.forEach((desabonner) => desabonner())
  }, [poserBloc, poserNonLus, envoyer, texteTour])

  // Fenêtre au premier plan, page affichée, discussion ouverte :
  // signalés au pont, qui tient les non-lus. Lu = discussion ouverte,
  // page de discussion, fenêtre au premier plan ; la pastille
  // disparaît tout de suite (ici et côté pont).
  const dernierSignal = useRef('')
  useEffect(() => {
    const signaler = () => {
      const premierPlan = !document.hidden
        && (typeof document.hasFocus !== 'function' || document.hasFocus())
      const page = !pagePleine && panneau === null ? 'chat' : (panneau ?? 'autre')
      const discussion = sessionActive ?? ''
      const cle = `${premierPlan}|${page}|${discussion}`
      if (cle === dernierSignal.current) return
      dernierSignal.current = cle
      void app.FenetreEtat?.(premierPlan, page, discussion)
      if (premierPlan && page === 'chat' && discussion) {
        discussionLueAttendue.current.set(discussion, Date.now())
        void app.DiscussionLue?.(discussion)
        poserNonLus(discussion, 0)
        setInfos((avant) => avant.filter(
          (i) => !(i.genre === 'resultat' && i.session === discussion)))
      }
    }
    signaler()
    window.addEventListener('focus', signaler)
    window.addEventListener('blur', signaler)
    document.addEventListener('visibilitychange', signaler)
    return () => {
      window.removeEventListener('focus', signaler)
      window.removeEventListener('blur', signaler)
      document.removeEventListener('visibilitychange', signaler)
    }
  }, [sessionActive, panneau, pagePleine, poserNonLus])

  const blocsAgents = sessionActive ? (blocsParSession[sessionActive] ?? []) : []
  const nonLusTotal = sessions.reduce((total, s) => total + Math.max(0, s.non_lus ?? 0), 0)

  const ouvrirResultat = useCallback((info: InfoAgents) => {
    setInfos((avant) => avant.filter((i) => i.cle !== info.cle))
    allerAuChat()
    if (info.session !== sessionRef.current) ouvrirSession(info.session)
  }, [allerAuChat, ouvrirSession])

  const avisAgents = infos.length === 0 ? null : (
    <>
      {infos.map((info) => (
        <div key={info.cle} className="agents-resultat-pret" role="status">
          {info.genre === 'resultat' ? (
            <button type="button" onClick={() => ouvrirResultat(info)}>
              {info.texte}
            </button>
          ) : (
            <span>{info.texte}</span>
          )}
          <button
            type="button"
            className="agents-resultat-fermer"
            aria-label="Fermer cette ligne"
            onClick={() => setInfos((avant) => avant.filter((i) => i.cle !== info.cle))}
          >
            ✕
          </button>
        </div>
      ))}
    </>
  )

  const repondreMaintenantAgents = useCallback((groupeId: string) => {
    void app.AgentsRepondreMaintenant?.(groupeId)
  }, [])
  const arreterAgents = useCallback((groupeId: string) => {
    void app.AgentsArreter?.(groupeId)
  }, [])

  return {
    blocsAgents,
    avisAgents,
    nonLusTotal,
    nonLusCaches,
    setNonLusCaches,
    surSessionChargeeAgents,
    surReponseAgents,
    consommerDiscussionLue,
    repondreMaintenantAgents,
    arreterAgents,
  }
}

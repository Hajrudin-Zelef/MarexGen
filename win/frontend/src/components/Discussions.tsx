// Lot 19-37 : la liste des discussions. Colonne toujours visible entre la
// barre et le chat, ou tiroir quand la place manque : même liste partout.
import { useState } from 'react'
import type { CSSProperties, KeyboardEvent, ReactNode } from 'react'
import type { SessionInfo } from '../wails'
import PoigneeRedim from './PoigneeRedim'

export const LISTE_LARGEUR = { defaut: 260, min: 180, max: 420 }

export interface ActionsDiscussions {
  sessionActive?: string | null
  surOuvrir: (id: string) => void
  surSupprimer: (id: string) => void
  surRenommer: (id: string, titre: string) => void
}

// Intercalaires de la liste, déjà triée de la plus récente à la plus ancienne.
export function groupeDe(modifie: string, maintenant = new Date()): string {
  const date = new Date(modifie)
  if (Number.isNaN(date.getTime())) return 'Plus ancien'
  const minuit = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const jours = Math.round((minuit(maintenant) - minuit(date)) / 86_400_000)
  if (jours <= 0) return 'Aujourd’hui'
  if (jours === 1) return 'Hier'
  return jours < 7 ? 'Cette semaine' : 'Plus ancien'
}

// Lot 19-29 : un résumé où la personne a répondu reste une discussion.
export function vraiesDiscussions(sessions: SessionInfo[]): SessionInfo[] {
  return sessions.filter((s) => !s.resume || s.discute)
}

const simple = (texte: string) =>
  texte.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

function SessionItem({ session, actif, surOuvrir, surSupprimer, surRenommer }: {
  session: SessionInfo
  actif: boolean
} & Omit<ActionsDiscussions, 'sessionActive'>) {
  const [edition, setEdition] = useState(false)
  const [brouillon, setBrouillon] = useState(session.titre)

  function valider() {
    setEdition(false)
    const titre = brouillon.trim()
    if (titre && titre !== session.titre) surRenommer(session.id, titre)
  }

  function auClavier(evenement: KeyboardEvent<HTMLInputElement>) {
    if (evenement.key === 'Enter') valider()
    if (evenement.key === 'Escape') setEdition(false)
  }

  if (edition) {
    return (
      <li className="session-item">
        <input
          value={brouillon}
          autoFocus
          onChange={(e) => setBrouillon(e.target.value)}
          onKeyDown={auClavier}
          onBlur={valider}
          aria-label="Nouveau titre"
        />
      </li>
    )
  }
  const titre = session.titre || 'Nouvelle session'
  return (
    <li className={`session-item${actif ? ' actif' : ''}`} aria-current={actif ? 'true' : undefined}>
      <button type="button" className="session-titre" onClick={() => surOuvrir(session.id)}>
        {titre}
      </button>
      <button type="button" className="bouton-session" aria-label={`Renommer ${titre}`}
        onClick={() => {
          setBrouillon(session.titre)
          setEdition(true)
        }}>
        ✎
      </button>
      <button type="button" className="bouton-session" aria-label={`Supprimer ${titre}`}
        onClick={() => surSupprimer(session.id)}>
        ✕
      </button>
    </li>
  )
}

export function ListeDiscussions({ sessions, sessionActive = null, vide = 'Aucune discussion.', ...actions }: {
  sessions: SessionInfo[]
  vide?: string
} & ActionsDiscussions) {
  if (sessions.length === 0) return <p className="liste-sessions-vide">{vide}</p>
  let jour = ''
  return (
    <ul className="liste-sessions">
      {sessions.flatMap((session) => {
        const groupe = groupeDe(session['modifié'])
        const lignes: ReactNode[] = []
        if (groupe !== jour) {
          jour = groupe
          lignes.push(<li key={`jour-${groupe}`} className="liste-jour">{groupe}</li>)
        }
        lignes.push(
          <SessionItem key={session.id} session={session} actif={session.id === sessionActive} {...actions} />,
        )
        return lignes
      })}
    </ul>
  )
}

export default function ColonneDiscussions({ sessions, largeur, surLargeur, surReplier, surNouvelle, ...actions }: {
  sessions: SessionInfo[]
  largeur: number
  surLargeur: (largeur: number) => void
  surReplier: () => void
  surNouvelle: () => void
} & ActionsDiscussions) {
  const [recherche, setRecherche] = useState('')
  const mots = simple(recherche.trim())
  const trouvees = mots
    ? sessions.filter((s) => simple(s.titre || 'Nouvelle session').includes(mots))
    : sessions
  return (
    <aside className="colonne-discussions" aria-label="Tes discussions"
      style={{ '--liste-large': `${largeur}px` } as CSSProperties}>
      <header>
        <h2>Tes discussions</h2>
        <button type="button" className="discussions-replier" aria-label="Replier la liste"
          title="Replier la liste" onClick={surReplier}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
            strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M4 5h16v14H4zM10 5v14M17 9.5 14.5 12l2.5 2.5" />
          </svg>
        </button>
      </header>
      <button type="button" className="discussions-nouvelle" onClick={surNouvelle}>Nouvelle discussion</button>
      <input type="search" value={recherche} placeholder="Chercher" aria-label="Chercher une discussion"
        onChange={(e) => setRecherche(e.target.value)} />
      <ListeDiscussions sessions={trouvees} vide={mots ? 'Rien à ce nom.' : undefined} {...actions} />
      <PoigneeRedim label="Largeur de la liste" largeur={largeur} {...LISTE_LARGEUR}
        sens={1} cote="droite" surLargeur={surLargeur} />
    </aside>
  )
}

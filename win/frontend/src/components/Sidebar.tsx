// Colonne gauche (spec §4.2, référence chat.png) : logo robot, navigation
// (Accueil, Mémoire, Modèles, Contexte), Sessions récentes (auto-titrées,
// rouvrables, renommables, supprimables) et statut du pont en bas.
// Présentationnel : la liste et les actions viennent de Chat.tsx.
import { useState } from 'react'
import type { KeyboardEvent } from 'react'
import type { SessionInfo } from '../wails'
import logo from '../assets/logo-marexgen.png'
import type { Panneau } from '../Chat'
import AvatarMenu from './AvatarMenu'
import PoigneeRedim from './PoigneeRedim'

interface SidebarProps {
  sessions: SessionInfo[]
  sessionActive?: string | null
  panneauActif: Panneau
  surPanneau: (panneau: Panneau) => void
  surNouvelleSession: () => void
  surOuvrirSession: (id: string) => void
  surDemanderSuppression: (id: string) => void
  surRenommerSession: (id: string, titre: string) => void
  modeleActif: string | null
  relance: number | null
  surDeconnexion: () => void
  surActualiser: () => void
  largeur: number
  surLargeur: (largeur: number) => void
  surReplier: () => void
  nouveautesActu?: number // lot 17 : pastille sur « Actualités »
  attenteReponse?: boolean // lot 17-bis : point sur « Accueil » (page pleine ouverte — Actualités ou Mon PC — SAM attend)
}


// Icônes SVG inline 16 px, trait fin, currentColor (lot 11c).
function Icone({ chemins }: { chemins: string[] }) {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="nav-icone">
      {chemins.map((d, i) => (
        <path key={i} d={d} />
      ))}
    </svg>
  )
}
const ICONES: Record<string, string[]> = {
  accueil: ['M3 10.5 12 3l9 7.5', 'M5 9.5V21h14V9.5'],
  memoire: ['M12 3a7 7 0 0 1 7 7c0 2.4-1.2 3.9-2.4 5.2-.9 1-1.6 1.8-1.6 3.3H9c0-1.5-.7-2.3-1.6-3.3C6.2 13.9 5 12.4 5 10a7 7 0 0 1 7-7Z', 'M9 21h6'],
  contexte: ['M4 5h16M4 12h16M4 19h10'],
  taches: ['M9 6h11M9 12h11M9 18h11', 'm3.5 6 1.5 1.5L7.5 5', 'm3.5 12 1.5 1.5L7.5 11', 'm3.5 18 1.5 1.5L7.5 17'],
  corpus: ['M4 19.5A2.5 2.5 0 0 1 6.5 17H20V4H6.5A2.5 2.5 0 0 0 4 6.5v13Z', 'M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5'],
  rappels: ['M18 8a6 6 0 1 0-12 0c0 7-3 8-3 8h18s-3-1-3-8', 'M10.3 21a2 2 0 0 0 3.4 0'],
  actualites: ['M4 5h13v14H6a2 2 0 0 1-2-2V5Z', 'M17 8h3v9a2 2 0 0 1-2 2', 'M7 9h7M7 13h7M7 17h4'],
  monpc: ['M3 4h18v12H3z', 'M12 16v4', 'M8.5 20h7'],
  documents: ['M6 2h8l4 4v16H6z', 'M14 2v4h4', 'M9 12h6M9 16h6'],
}

const NAV: Array<{ nom: string; cible: Exclude<Panneau, null>; icone: string }> = [
  { nom: 'Mémoire', cible: 'memoire', icone: 'memoire' },
  { nom: 'Contexte', cible: 'contexte', icone: 'contexte' },
  { nom: 'Tâches', cible: 'taches', icone: 'taches' },
  { nom: 'Corpus', cible: 'corpus', icone: 'corpus' },
  { nom: 'Rappels', cible: 'rappels', icone: 'rappels' },
  { nom: 'Actualités', cible: 'actualites', icone: 'actualites' },
  { nom: 'Mon PC', cible: 'monpc', icone: 'monpc' },
  { nom: 'Documents', cible: 'documents', icone: 'documents' },
]

function SessionItem({
  session,
  actif,
  surOuvrir,
  surSupprimer,
  surRenommer,
}: {
  session: SessionInfo
  actif: boolean
  surOuvrir: (id: string) => void
  surSupprimer: (id: string) => void
  surRenommer: (id: string, titre: string) => void
}) {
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
    <li
      className={`session-item${actif ? ' actif' : ''}`}
      aria-current={actif ? 'true' : undefined}
    >
      <button type="button" className="session-titre" onClick={() => surOuvrir(session.id)}>
        {titre}
      </button>
      <button
        type="button"
        className="bouton-session"
        aria-label={`Renommer ${titre}`}
        onClick={() => setEdition(true)}
      >
        ✎
      </button>
      <button
        type="button"
        className="bouton-session"
        aria-label={`Supprimer ${titre}`}
        onClick={() => surSupprimer(session.id)}
      >
        ✕
      </button>
    </li>
  )
}

function IconeActualiser() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M20 11A8 8 0 0 0 5.6 6.6L4 8" />
      <path d="M4 3v5h5" />
      <path d="M4 13a8 8 0 0 0 14.4 4.4L20 16" />
      <path d="M20 21v-5h-5" />
    </svg>
  )
}

function PastilleActu({ nombre }: { nombre: number }) {
  if (nombre <= 0) return null
  return (
    <span className="nav-pastille" aria-label={`${nombre} nouveauté${nombre > 1 ? 's' : ''}`}>
      {nombre > 99 ? '99+' : nombre}
    </span>
  )
}

export default function Sidebar({
  sessions,
  sessionActive = null,
  panneauActif,
  surPanneau,
  surNouvelleSession,
  surOuvrirSession,
  surDemanderSuppression,
  surRenommerSession,
  modeleActif,
  relance,
  surDeconnexion,
  surActualiser,
  largeur,
  surLargeur,
  surReplier,
  nouveautesActu = 0,
  attenteReponse = false,
}: SidebarProps) {
  return (
    <aside className="colonne-gauche">
      <PoigneeRedim
        label="Redimensionner la colonne"
        largeur={largeur}
        min={180}
        max={420}
        sens={1}
        cote="droite"
        surLargeur={surLargeur}
      />
      <button
        type="button"
        className="bouton-replier-sidebar"
        aria-label="Replier la barre latérale"
        title="Replier la barre latérale"
        onClick={surReplier}
      >
        «
      </button>
      <img src={logo} alt="Logo MarexGen" className="logo-colonne" />
      <nav>
        <button
          type="button"
          className={`nav-item${panneauActif === null ? ' actif' : ''}`}
          aria-label={attenteReponse ? 'Accueil — SAM attend ta réponse' : undefined}
          onClick={() => surPanneau(null)}
        >
          <Icone chemins={ICONES.accueil ?? []} />
          Accueil
          {attenteReponse && <span className="nav-point-attente" aria-hidden="true" />}
        </button>
        {NAV.map((entree) => (
          <button
            key={entree.cible}
            type="button"
            className={`nav-item${panneauActif === entree.cible ? ' actif' : ''}`}
            onClick={() => surPanneau(entree.cible)}
          >
            <Icone chemins={ICONES[entree.icone] ?? []} />
            {entree.nom}
            {entree.cible === 'actualites' && <PastilleActu nombre={nouveautesActu} />}
          </button>
        ))}
      </nav>
      <h3 className="titre-section">
        Sessions récentes
        <button
          type="button"
          className="bouton-nouvelle-session"
          aria-label="Nouvelle session"
          title="Nouvelle session"
          onClick={surNouvelleSession}
        >
          ＋
        </button>
      </h3>
      {sessions.length === 0 ? (
        <p className="liste-sessions-vide">Aucune session.</p>
      ) : (
        <ul className="liste-sessions">
          {sessions.map((session) => (
            <SessionItem
              key={session.id}
              session={session}
              actif={session.id === sessionActive}
              surOuvrir={surOuvrirSession}
              surSupprimer={surDemanderSuppression}
              surRenommer={surRenommerSession}
            />
          ))}
        </ul>
      )}
      <AvatarMenu
        modeleActif={modeleActif}
        relance={relance}
        surPanneau={surPanneau}
        surDeconnexion={surDeconnexion}
      />
      <button
        type="button"
        className="bouton-actualiser"
        aria-label="Actualiser l’application"
        title="Recharger l’interface (les sessions sont conservées — la page en cours est rouverte)"
        onClick={surActualiser}
      >
        <IconeActualiser />
      </button>
    </aside>
  )
}

// Sidebar repliée (lot 11c) : rail d'icônes seules, infobulle au survol.
export function SidebarRail({
  panneauActif,
  surPanneau,
  surDeplier,
  nouveautesActu = 0,
  attenteReponse = false,
}: {
  panneauActif: Panneau
  surPanneau: (panneau: Panneau) => void
  surDeplier: () => void
  nouveautesActu?: number
  attenteReponse?: boolean
}) {
  return (
    <aside className="colonne-gauche rail">
      <button
        type="button"
        className="bouton-replier-sidebar"
        aria-label="Déplier la barre latérale"
        title="Déplier la barre latérale"
        onClick={surDeplier}
      >
        »
      </button>
      <nav>
        <button
          type="button"
          className={`nav-item${panneauActif === null ? ' actif' : ''}`}
          aria-label={attenteReponse ? 'Accueil — SAM attend ta réponse' : 'Accueil'}
          title={attenteReponse ? 'Accueil — SAM attend ta réponse' : 'Accueil'}
          onClick={() => surPanneau(null)}
        >
          <Icone chemins={ICONES.accueil ?? []} />
          {attenteReponse && <span className="nav-point-attente" aria-hidden="true" />}
        </button>
        {NAV.map((entree) => (
          <button
            key={entree.cible}
            type="button"
            className={`nav-item${panneauActif === entree.cible ? ' actif' : ''}`}
            aria-label={entree.cible === 'actualites' && nouveautesActu > 0
              ? `${entree.nom}, ${nouveautesActu} nouveauté${nouveautesActu > 1 ? 's' : ''}`
              : entree.nom}
            title={entree.nom}
            onClick={() => surPanneau(entree.cible)}
          >
            <Icone chemins={ICONES[entree.icone] ?? []} />
            {entree.cible === 'actualites' && <PastilleActu nombre={nouveautesActu} />}
          </button>
        ))}
      </nav>
    </aside>
  )
}

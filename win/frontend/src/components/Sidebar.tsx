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
}

const NAV: Array<{ nom: string; cible: Exclude<Panneau, null> }> = [
  { nom: 'Mémoire', cible: 'memoire' },
  { nom: 'Contexte', cible: 'contexte' },
  { nom: 'Tâches', cible: 'taches' },
  { nom: 'Corpus', cible: 'corpus' },
  { nom: 'Rappels', cible: 'rappels' },
]

function SessionItem({
  session,
  surOuvrir,
  surSupprimer,
  surRenommer,
}: {
  session: SessionInfo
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
  return (
    <li className="session-item">
      <button type="button" className="session-titre" onClick={() => surOuvrir(session.id)}>
        {session.titre || 'Sans titre'}
      </button>
      <button
        type="button"
        className="bouton-session"
        aria-label={`Renommer ${session.titre || 'cette session'}`}
        onClick={() => setEdition(true)}
      >
        ✎
      </button>
      <button
        type="button"
        className="bouton-session"
        aria-label={`Supprimer ${session.titre || 'cette session'}`}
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

export default function Sidebar({
  sessions,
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
          onClick={() => surPanneau(null)}
        >
          Accueil
        </button>
        {NAV.map((entree) => (
          <button
            key={entree.cible}
            type="button"
            className={`nav-item${panneauActif === entree.cible ? ' actif' : ''}`}
            onClick={() => surPanneau(entree.cible)}
          >
            {entree.nom}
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

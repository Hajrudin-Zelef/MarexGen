// Colonne gauche (spec §4.2, référence chat.png) : logo robot, navigation
// (Accueil, Mémoire, Modèles, Contexte), Sessions récentes (auto-titrées,
// rouvrables, renommables, supprimables) et statut du pont en bas.
// Présentationnel : la liste et les actions viennent de Chat.tsx.
import { useState } from 'react'
import type { KeyboardEvent } from 'react'
import type { SessionInfo } from '../wails'
import logo from '../assets/logo-marexgen.png'
import type { Panneau } from '../Chat'

interface SidebarProps {
  sessions: SessionInfo[]
  panneauActif: Panneau
  surPanneau: (panneau: Panneau) => void
  surNouvelleSession: () => void
  surOuvrirSession: (id: string) => void
  surSupprimerSession: (id: string) => void
  surRenommerSession: (id: string, titre: string) => void
  modeleActif: string | null
  relance: number | null
  surDeconnexion: () => void
}

const NAV: Array<{ nom: string; cible: Exclude<Panneau, null> }> = [
  { nom: 'Mémoire', cible: 'memoire' },
  { nom: 'Modèles', cible: 'modeles' },
  { nom: 'Contexte', cible: 'contexte' },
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

export default function Sidebar({
  sessions,
  panneauActif,
  surPanneau,
  surNouvelleSession,
  surOuvrirSession,
  surSupprimerSession,
  surRenommerSession,
  modeleActif,
  relance,
  surDeconnexion,
}: SidebarProps) {
  return (
    <aside className="colonne-gauche">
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
              surSupprimer={surSupprimerSession}
              surRenommer={surRenommerSession}
            />
          ))}
        </ul>
      )}
      <footer className="profil-pied">
        <div className="profil-ligne">
          <img src={logo} alt="Avatar SAM" className="avatar-profil" />
          <div className="profil-noms">
            <span className="profil-nom">SAM</span>
            <span className="profil-role">Agent personnel</span>
          </div>
          <button
            type="button"
            className="bouton-deconnexion"
            aria-label="Se déconnecter"
            title="Se déconnecter"
            onClick={surDeconnexion}
          >
            ⏻
          </button>
        </div>
        <div className="statut-pont">
          <span className="modele-actif">Modèle : {modeleActif ?? '—'}</span>
          <span>{relance === null ? 'Pont connecté' : `Pont relancé (tentative ${relance})`}</span>
        </div>
      </footer>
    </aside>
  )
}

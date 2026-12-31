// Colonne gauche : logo robot, navigation en 6 entrées (lot 18-2 C
// point 12 — Accueil, Documents, Agenda, Actualités, Mon PC, Mémoire ;
// les anciens volets sont des onglets dans ces pages), Sessions
// récentes et statut du pont en bas. Présentationnel : la liste et
// les actions viennent de Chat.tsx.
import { useRef, useState } from 'react'
import type { CSSProperties, KeyboardEvent } from 'react'
import type { SessionInfo } from '../wails'
import logo from '../assets/logo-marexgen.png'
import logoSombre from '../assets/logo-marexgen-sombre.png'
import type { Panneau } from '../Chat'
import type { PageMenu } from '../navigation'
import type { HumeurRobot } from '../etat-robot'
import AvatarMenu from './AvatarMenu'
import { useGlissement } from './panneaux/monpc-effets'
import PoigneeRedim from './PoigneeRedim'

interface SidebarProps {
  sessions: SessionInfo[]
  resumeNouveau?: boolean
  surResumesVus?: () => void
  sessionActive?: string | null
  pageActive: PageMenu
  surPage: (page: PageMenu) => void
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
  nouveautesActu?: number // point 12 : simple point sur « Actualités » si nouveau
  retardAgenda?: number // point 12 : nombre de rappels échus
  humeur?: HumeurRobot
  majPrete?: boolean // lot 19-4 : pastille mise à jour près du nom de SAM
  attenteReponse?: boolean // lot 17-bis : point sur « Accueil » (page pleine ouverte — Actualités ou Mon PC — SAM attend)
  modulesEteints?: string[] // lot 19-6 : entrées des modules éteints absentes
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
  agenda: ['M5 5h14v16H5z', 'M5 10h14', 'M8 3v4M16 3v4', 'M8.5 14h.01M12 14h.01M15.5 14h.01M8.5 17.5h.01M12 17.5h.01'],
}

// Point 12 : 6 entrées, ordre imposé. Accueil est rendu à part
// (point « SAM attend »), les 5 autres ici, même ordre au rail replié.
const NAV: Array<{ nom: string; cible: Exclude<PageMenu, 'accueil'>; icone: string }> = [
  { nom: 'Documents', cible: 'documents', icone: 'documents' },
  { nom: 'Agenda', cible: 'agenda', icone: 'agenda' },
  { nom: 'Actualités', cible: 'actualites', icone: 'actualites' },
  { nom: 'Mon PC', cible: 'monpc', icone: 'monpc' },
  { nom: 'Mémoire', cible: 'memoire', icone: 'memoire' },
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

// Point 12 : Actualités = simple point si nouveau (plus de 99+).
function PointActu({ nombre }: { nombre: number }) {
  if (nombre <= 0) return null
  return (
    <span
      className="nav-point-actu"
      role="img"
      aria-label={`${nombre} nouveauté${nombre > 1 ? 's' : ''}`}
    />
  )
}

// Point 12 : Agenda = nombre de tâches à faire + rappels échus,
// rien si zéro.
function PastilleAgenda({ nombre }: { nombre: number }) {
  if (nombre <= 0) return null
  return (
    <span className="nav-pastille" role="img" aria-label={`${nombre} en retard`}>
      {nombre}
    </span>
  )
}

export default function Sidebar({
  sessions,
  resumeNouveau = false,
  surResumesVus,
  sessionActive = null,
  pageActive,
  surPage,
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
  retardAgenda = 0,
  attenteReponse = false,
  majPrete = false,
  humeur = 'repos',
  modulesEteints = [],
}: SidebarProps) {
  const menu = useRef<HTMLElement | null>(null)
  useGlissement(menu, pageActive, '.nav-glisse')
  // Lot 19-29 : les résumés du matin ne se mêlent plus aux discussions ; un
  // résumé où la personne a répondu reste aussi dans ses discussions.
  const [voirResumes, setVoirResumes] = useState(false)
  const resumes = sessions.filter((s) => s.resume)
  const liste = voirResumes ? resumes : sessions.filter((s) => !s.resume || s.discute)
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
      <span className="logo-colonne logo-anime" style={{ '--logo': `url("${logo}")` } as CSSProperties}>
        <img src={logo} alt="Logo MarexGen" className="logo-clair" />
        <img src={logoSombre} alt="" aria-hidden="true" className="logo-sombre" />
      </span>
      <nav ref={menu}>
        <button
          type="button"
          className={`nav-item${pageActive === 'accueil' ? ' actif' : ''}`}
          aria-label={attenteReponse ? 'Accueil — SAM attend ta réponse' : undefined}
          onClick={() => surPage('accueil')}
        >
          {pageActive === 'accueil' && <span className="nav-glisse" aria-hidden="true" />}
          <Icone chemins={ICONES.accueil ?? []} />
          Accueil
          {attenteReponse && <span className="nav-point-attente" aria-hidden="true" />}
        </button>
        {NAV.filter((entree) => !modulesEteints.includes(entree.cible)).map((entree) => (
          <button
            key={entree.cible}
            type="button"
            className={`nav-item${pageActive === entree.cible ? ' actif' : ''}`}
            aria-label={
              entree.cible === 'agenda' && retardAgenda > 0
                ? `Agenda, ${retardAgenda} en retard`
                : entree.cible === 'actualites' && nouveautesActu > 0
                  ? `Actualités, ${nouveautesActu} nouveauté${nouveautesActu > 1 ? 's' : ''}`
                  : undefined
            }
            onClick={() => surPage(entree.cible)}
          >
            {pageActive === entree.cible && <span className="nav-glisse" aria-hidden="true" />}
            <Icone chemins={ICONES[entree.icone] ?? []} />
            {entree.nom}
            {entree.cible === 'actualites' && <PointActu nombre={nouveautesActu} />}
            {entree.cible === 'agenda' && <PastilleAgenda nombre={retardAgenda} />}
          </button>
        ))}
      </nav>
      <h3 className="titre-section">
        {voirResumes ? 'Résumés du matin' : 'Discussions'}
        <button
          type="button"
          className="bouton-nouvelle-session"
          aria-label="Nouvelle session"
          title="Nouvelle discussion"
          onClick={() => {
            setVoirResumes(false)
            surNouvelleSession()
          }}
        >
          ＋
        </button>
      </h3>
      {liste.length === 0 ? (
        <p className="liste-sessions-vide">
          {voirResumes ? 'Aucun résumé.' : 'Aucune discussion.'}
        </p>
      ) : (
        <ul className="liste-sessions">
          {liste.map((session) => (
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
      {(resumes.length > 0 || voirResumes) && (
        <button
          type="button"
          className="bouton-resumes"
          aria-pressed={voirResumes}
          onClick={() => {
            if (!voirResumes) surResumesVus?.()
            setVoirResumes(!voirResumes)
          }}
        >
          {voirResumes ? '‹ Retour aux discussions' : `Résumés du matin (${resumes.length})`}
          {resumeNouveau && !voirResumes && (
            <span className="nav-point-actu" role="img" aria-label="Nouveau résumé" />
          )}
        </button>
      )}
      <AvatarMenu
        modeleActif={modeleActif}
        relance={relance}
        surPanneau={surPanneau}
        surDeconnexion={surDeconnexion}
        majPrete={majPrete}
        humeur={humeur}
      >
        <button
          type="button"
          className="bouton-actualiser"
          aria-label="Actualiser l’application"
          title="Recharger l’interface (les sessions sont conservées — la page en cours est rouverte)"
          onClick={surActualiser}
        >
          <IconeActualiser />
        </button>
      </AvatarMenu>
    </aside>
  )
}

// Sidebar repliée (lot 11c) : rail d'icônes seules, infobulle au survol.
export function SidebarRail({
  pageActive,
  surPage,
  surDeplier,
  nouveautesActu = 0,
  retardAgenda = 0,
  attenteReponse = false,
  modulesEteints = [],
}: {
  pageActive: PageMenu
  surPage: (page: PageMenu) => void
  surDeplier: () => void
  nouveautesActu?: number
  retardAgenda?: number
  attenteReponse?: boolean
  modulesEteints?: string[] // lot 19-6 : petite barre, mêmes absences
}) {
  const menu = useRef<HTMLElement | null>(null)
  useGlissement(menu, pageActive, '.nav-glisse')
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
      <nav ref={menu}>
        <button
          type="button"
          className={`nav-item${pageActive === 'accueil' ? ' actif' : ''}`}
          aria-label={attenteReponse ? 'Accueil — SAM attend ta réponse' : 'Accueil'}
          title={attenteReponse ? 'Accueil — SAM attend ta réponse' : 'Accueil'}
          onClick={() => surPage('accueil')}
        >
          {pageActive === 'accueil' && <span className="nav-glisse" aria-hidden="true" />}
          <Icone chemins={ICONES.accueil ?? []} />
          {attenteReponse && <span className="nav-point-attente" aria-hidden="true" />}
        </button>
        {NAV.filter((entree) => !modulesEteints.includes(entree.cible)).map((entree) => (
          <button
            key={entree.cible}
            type="button"
            className={`nav-item${pageActive === entree.cible ? ' actif' : ''}`}
            aria-label={
              entree.cible === 'agenda' && retardAgenda > 0
                ? `Agenda, ${retardAgenda} en retard`
                : entree.cible === 'actualites' && nouveautesActu > 0
                  ? `Actualités, ${nouveautesActu} nouveauté${nouveautesActu > 1 ? 's' : ''}`
                  : entree.nom
            }
            title={entree.nom}
            onClick={() => surPage(entree.cible)}
          >
            {pageActive === entree.cible && <span className="nav-glisse" aria-hidden="true" />}
            <Icone chemins={ICONES[entree.icone] ?? []} />
            {entree.cible === 'actualites' && <PointActu nombre={nouveautesActu} />}
            {entree.cible === 'agenda' && <PastilleAgenda nombre={retardAgenda} />}
          </button>
        ))}
      </nav>
    </aside>
  )
}

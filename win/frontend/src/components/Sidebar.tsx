// Lot 19-31 : barre fine (nouveau, accueil, discussions, travail, suivi) et
// tiroirs qui s'ouvrent à côté, par-dessus la page. Elle remplace la grande
// colonne et sa version repliée. Tiroirs fermés : dans la page mais inertes.
// Présentationnel : la liste et les actions viennent de Chat.tsx.
import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent, ReactNode } from 'react'
import type { SessionInfo } from '../wails'
import type { Panneau } from '../Chat'
import type { PageMenu } from '../navigation'
import type { HumeurRobot } from '../etat-robot'
import AvatarMenu from './AvatarMenu'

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
  nouveautesActu?: number // point 12 : simple point sur « Actualités » si nouveau
  retardAgenda?: number // point 12 : nombre de rappels échus
  humeur?: HumeurRobot
  majPrete?: boolean // lot 19-4 : pastille mise à jour près du nom de SAM
  attenteReponse?: boolean // lot 17-bis : point sur « Accueil » (page pleine ouverte, SAM attend)
  modulesEteints?: string[] // lot 19-6 : entrées des modules éteints absentes
  tiroirDemande?: { nom: Tiroir; n: number } | null // ouvert depuis l'accueil
}

// Icônes SVG inline 16 px, trait fin, currentColor (lot 11c).
function Icone({ chemins }: { chemins: string[] }) {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="nav-icone">
      {chemins.map((d, i) => (
        <path key={i} d={d} />
      ))}
    </svg>
  )
}
const ICONES: Record<string, string[]> = {
  nouveau: ['M12 5v14M5 12h14'],
  discussions: ['M4 5h16v11H11l-4 4v-4H4z'],
  travail: ['M4 8h16v12H4z', 'M9 8V5h6v3', 'M4 13h16'],
  suivi: ['M4 20V11M10 20V5M16 20v-7M3 20h18'],
  resumes: ['M3 18h18M6.5 18a5.5 5.5 0 0 1 11 0', 'M12 4v4M4.5 9.5l2 2M19.5 9.5l-2 2'],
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

export type Tiroir = 'discussions' | 'travail' | 'suivi' | 'resumes'
type Page = Exclude<PageMenu, 'accueil'>

const TRAVAIL: Array<{ nom: string; cible: Page }> = [
  { nom: 'Documents', cible: 'documents' },
  { nom: 'Agenda', cible: 'agenda' },
]
const SUIVI: Array<{ nom: string; cible: Page }> = [
  { nom: 'Actualités', cible: 'actualites' },
  { nom: 'Mon PC', cible: 'monpc' },
  { nom: 'Mémoire', cible: 'memoire' },
]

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
  nouveautesActu = 0,
  retardAgenda = 0,
  attenteReponse = false,
  majPrete = false,
  humeur = 'repos',
  modulesEteints = [],
  tiroirDemande = null,
}: SidebarProps) {
  const zone = useRef<HTMLElement | null>(null)
  const [tiroir, setTiroir] = useState<Tiroir | null>(null)
  const [demandeVue, setDemandeVue] = useState(0)
  if (tiroirDemande && tiroirDemande.n !== demandeVue) {
    setDemandeVue(tiroirDemande.n)
    setTiroir(tiroirDemande.nom)
  }

  useEffect(() => {
    if (!tiroir) return
    const dehors = (e: MouseEvent) => {
      if (!zone.current?.contains(e.target as Node)) setTiroir(null)
    }
    const clavier = (e: globalThis.KeyboardEvent) => {
      if (e.key !== 'Escape' || (e.target as HTMLElement | null)?.closest?.('.session-item input')) return
      setTiroir(null)
    }
    document.addEventListener('mousedown', dehors)
    document.addEventListener('keydown', clavier)
    return () => {
      document.removeEventListener('mousedown', dehors)
      document.removeEventListener('keydown', clavier)
    }
  }, [tiroir])

  // Lot 19-29 : un résumé où la personne a répondu reste une discussion.
  const resumes = sessions.filter((s) => s.resume)
  const discussions = sessions.filter((s) => !s.resume || s.discute)
  const visibles = (liste: typeof TRAVAIL) => liste.filter((e) => !modulesEteints.includes(e.cible))
  const travail = visibles(TRAVAIL)
  const suivi = visibles(SUIVI)
  const groupeActif = pageActive === 'accueil' ? null
    : TRAVAIL.some((e) => e.cible === pageActive) ? 'travail' : 'suivi'

  const fermerPuis = (action: () => void) => () => {
    setTiroir(null)
    action()
  }
  const bouton = (nom: Tiroir, libelle: string, point = '') => {
    const ouvert = tiroir === nom || (nom === 'suivi' && tiroir === 'resumes')
    return (
      <button
        type="button"
        className={`barre-bouton${ouvert || (!tiroir && groupeActif === nom) ? ' actif' : ''}`}
        aria-expanded={ouvert}
        onClick={() => setTiroir(ouvert ? null : nom)}
      >
        <Icone chemins={ICONES[nom] ?? []} />
        {libelle}
        {point && <span className="barre-point" role="img" aria-label={point} />}
      </button>
    )
  }
  const entree = ({ nom, cible }: { nom: string; cible: Page }) => (
    <button
      key={cible}
      type="button"
      className={`nav-item${pageActive === cible ? ' actif' : ''}`}
      aria-label={
        cible === 'agenda' && retardAgenda > 0
          ? `Agenda, ${retardAgenda} en retard`
          : cible === 'actualites' && nouveautesActu > 0
            ? `Actualités, ${nouveautesActu} nouveauté${nouveautesActu > 1 ? 's' : ''}`
            : undefined
      }
      onClick={fermerPuis(() => surPage(cible))}
    >
      <Icone chemins={ICONES[cible] ?? []} />
      {nom}
      {cible === 'actualites' && <PointActu nombre={nouveautesActu} />}
      {cible === 'agenda' && <PastilleAgenda nombre={retardAgenda} />}
    </button>
  )
  const volet = (nom: Tiroir, titre: string, contenu: ReactNode) => (
    <section
      key={nom}
      className={`tiroir${tiroir === nom ? ' ouvert' : ''}`}
      aria-label={titre}
      inert={tiroir !== nom}
    >
      <h3 className="titre-section">{titre}</h3>
      {contenu}
    </section>
  )
  const liste = (elements: SessionInfo[], vide: string, parJour: boolean) => {
    if (elements.length === 0) return <p className="liste-sessions-vide">{vide}</p>
    let jour = ''
    return (
      <ul className="liste-sessions">
        {elements.flatMap((session) => {
          const groupe = parJour ? groupeDe(session['modifié']) : ''
          const lignes: ReactNode[] = []
          if (groupe !== jour) {
            jour = groupe
            lignes.push(<li key={`jour-${groupe}`} className="liste-jour">{groupe}</li>)
          }
          lignes.push(
            <SessionItem
              key={session.id}
              session={session}
              actif={session.id === sessionActive}
              surOuvrir={(id) => fermerPuis(() => surOuvrirSession(id))()}
              surSupprimer={(id) => fermerPuis(() => surDemanderSuppression(id))()}
              surRenommer={surRenommerSession}
            />,
          )
          return lignes
        })}
      </ul>
    )
  }

  return (
    <aside
      className="colonne-gauche barre"
      ref={zone}
      onClickCapture={(e) => {
        // Le menu de SAM s'ouvre au même endroit que les tiroirs.
        if ((e.target as Element).closest('.profil-declencheur')) setTiroir(null)
      }}
    >
      <AvatarMenu
        modeleActif={modeleActif}
        relance={relance}
        surPanneau={(panneau) => fermerPuis(() => surPanneau(panneau))()}
        surDeconnexion={surDeconnexion}
        majPrete={majPrete}
        humeur={humeur}
      >
        <button
          type="button"
          className="bouton-actualiser"
          aria-label="Actualiser l’application"
          title="Recharger l’interface (les discussions sont conservées, la page en cours est rouverte)"
          onClick={surActualiser}
        >
          <IconeActualiser />
        </button>
      </AvatarMenu>
      <button
        type="button"
        className="barre-bouton"
        aria-label="Nouvelle session"
        title="Nouvelle discussion"
        onClick={fermerPuis(surNouvelleSession)}
      >
        <Icone chemins={ICONES.nouveau ?? []} />
        Nouveau
      </button>
      <nav aria-label="Pages">
        <button
          type="button"
          className={`barre-bouton nav-item${pageActive === 'accueil' && !tiroir ? ' actif' : ''}`}
          aria-label={attenteReponse ? 'Accueil — SAM attend ta réponse' : undefined}
          onClick={fermerPuis(() => surPage('accueil'))}
        >
          <Icone chemins={ICONES.accueil ?? []} />
          Accueil
          {attenteReponse && <span className="nav-point-attente" aria-hidden="true" />}
        </button>
        {bouton('discussions', 'Discussions')}
        {travail.length > 0 && bouton('travail', 'Travail', retardAgenda > 0 ? 'du retard' : '')}
        {bouton('suivi', 'Suivi',
          resumeNouveau || nouveautesActu > 0 ? 'du nouveau' : '')}
        {volet('travail', 'Mon travail', travail.map(entree))}
        {volet('suivi', 'Suivi', <>
          {resumes.length > 0 && (
            <button
              type="button"
              className="nav-item"
              onClick={() => {
                surResumesVus?.()
                setTiroir('resumes')
              }}
            >
              <Icone chemins={ICONES.resumes ?? []} />
              Résumés du matin
              {resumeNouveau && <PointActu nombre={1} />}
            </button>
          )}
          {suivi.map(entree)}
        </>)}
      </nav>
      {volet('discussions', 'Tes discussions', liste(discussions, 'Aucune discussion.', true))}
      {volet('resumes', 'Résumés du matin', tiroir === 'resumes' && <>
        <button type="button" className="bouton-resumes" onClick={() => setTiroir('suivi')}>
          Retour au suivi
        </button>
        {liste(resumes, 'Aucun résumé.', false)}
      </>)}
    </aside>
  )
}

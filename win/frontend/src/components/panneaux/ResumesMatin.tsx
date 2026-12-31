// Lot 19-35 : page « Résumés du matin ». À gauche les jours (un par date,
// le plus récent d'abord, groupés par mois) ; à droite le résumé choisi :
// date en toutes lettres, priorité, texte Markdown de SAM, puis trois blocs
// dont le contenu vient uniquement de `donnees`.
import { useMemo } from 'react'
import type { SessionInfo } from '../../wails'
import { MarkdownChat } from '../Conversation'
import { masquerChoix } from '../../choix'
import { masquerPropositions } from '../../taches'
import {
  compter,
  dateEnLettres,
  dateJour,
  grouperParMois,
  joursResumes,
  type ResumePage,
} from '../../resumes'
import './resumes-matin.css'

interface ResumesMatinProps {
  sessions: SessionInfo[]
  resume: ResumePage | null
  chargement?: boolean
  erreur?: string
  resumeNouveau?: boolean
  modulesEteints?: string[]
  bloque?: boolean
  surChoisir: (id: string) => void
  surRefaire: () => void
  surParler: (id: string) => void
  surEcouter?: (id: string, texte: string) => void
  surOuvrirAgenda?: () => void
  surOuvrirTaches?: () => void
  surOuvrirMonPC?: () => void
  enPreparation?: boolean
}

const LIGNES_BLOC = 3

// Les données du jour, telles que l'appli les a lues : un nombre, puis les
// premières lignes.
function Bloc({ titre, nombre, lignes, vide, surOuvrir }: {
  titre: string
  nombre?: number
  lignes: string[]
  vide: string
  surOuvrir?: () => void
}) {
  const reste = (nombre ?? lignes.length) - LIGNES_BLOC
  return (
    <button type="button" className="resumes-bloc" onClick={() => surOuvrir?.()}>
      <span className="resumes-bloc-titre">
        {titre}
        {nombre !== undefined && nombre > 0 && <strong>{nombre}</strong>}
      </span>
      {lignes.length === 0 && <span className="resumes-bloc-ligne">{vide}</span>}
      {lignes.slice(0, LIGNES_BLOC).map((ligne, i) => (
        <span key={i} className="resumes-bloc-ligne">{ligne}</span>
      ))}
      {reste > 0 && <span className="resumes-bloc-reste">et {reste} de plus</span>}
    </button>
  )
}

export default function ResumesMatin({
  sessions,
  resume,
  chargement = false,
  erreur = '',
  resumeNouveau = false,
  modulesEteints = [],
  bloque = false,
  surChoisir,
  surRefaire,
  surParler,
  surEcouter,
  surOuvrirAgenda,
  surOuvrirTaches,
  surOuvrirMonPC,
  enPreparation = false,
}: ResumesMatinProps) {
  const jours = useMemo(() => joursResumes(sessions), [sessions])
  const groupes = useMemo(() => grouperParMois(jours), [jours])
  const plusRecent = jours[0]?.session.id
  const agendaEteint = modulesEteints.includes('agenda')
  const monpcEteint = modulesEteints.includes('monpc')

  const rendreDocument = (r: ResumePage) => {
    const dateAffichee = dateEnLettres(
      r.date || jours.find((j) => j.session.id === r.id)?.date || '',
    )
    const d = r.donnees
    // Les suites en un clic et les tâches proposées vivent dans la discussion.
    const contenu = masquerPropositions(masquerChoix(r.texte)).trim()
    return (
      <article className="resumes-document">
        <header className="resumes-entete">
          <time className="resumes-date" dateTime={r.date}>
            {dateAffichee}
          </time>
        </header>

        {r.priorite && (
          <p className="resumes-priorite">
            <span className="resumes-priorite-label">Priorité</span>
            <strong>{r.priorite}</strong>
          </p>
        )}

        <div className="resumes-texte">
          <MarkdownChat contenu={contenu} />
        </div>

        {d && (
          <div className="resumes-blocs" aria-label="Chiffres du résumé">
            {!agendaEteint && (
              <>
                <Bloc titre="Rendez-vous" nombre={compter(d.rendez_vous)} lignes={d.rendez_vous}
                  vide="Rien de prévu" surOuvrir={surOuvrirAgenda} />
                <Bloc titre="Tâches et retards" nombre={compter(d.taches) + compter(d.retards)}
                  lignes={[...d.retards.map((r) => `En retard : ${r}`), ...d.taches]}
                  vide="Rien à faire" surOuvrir={surOuvrirTaches} />
              </>
            )}
            {!monpcEteint && (
              <Bloc titre="Ton PC" lignes={[...d.alertes, ...d.pc]} vide="Pas de relevé ce jour-là"
                surOuvrir={surOuvrirMonPC} />
            )}
          </div>
        )}

        <div className="resumes-actions">
          <button
            type="button"
            className="resumes-bouton resumes-bouton-fort"
            disabled={bloque || enPreparation}
            onClick={surRefaire}
          >
            {enPreparation ? 'SAM prépare le résumé…' : 'Refaire le résumé'}
          </button>
          <button
            type="button"
            className="resumes-bouton"
            onClick={() => surParler(r.id)}
          >
            En parler avec SAM
          </button>
          <button
            type="button"
            className="resumes-bouton"
            disabled={!contenu}
            onClick={() => surEcouter?.(r.id, contenu)}
          >
            Écouter
          </button>
        </div>
      </article>
    )
  }

  return (
    <div className="resumes-page">
      <aside className="resumes-jours" aria-label="Jours des résumés">
        {groupes.length === 0 && (
          <p className="resumes-jours-vide">Aucun jour pour l'instant.</p>
        )}
        {groupes.map((mois) => (
          <section key={mois.cle} className="resumes-mois">
            <h2>{mois.libelle}</h2>
            <ul>
              {mois.jours.map((jour) => {
                const actif = resume?.id === jour.session.id
                return (
                  <li key={jour.date}>
                    <button
                      type="button"
                      className={`resumes-jour${actif ? ' actif' : ''}`}
                      aria-current={actif ? 'true' : undefined}
                      onClick={() => surChoisir(jour.session.id)}
                    >
                      <span>{dateJour(jour.date)}</span>
                      {resumeNouveau && jour.session.id === plusRecent && (
                        <span
                          className="resumes-point"
                          role="img"
                          aria-label="Résumé pas encore lu"
                        />
                      )}
                    </button>
                  </li>
                )
              })}
            </ul>
          </section>
        ))}
      </aside>

      <section className="resumes-contenu" aria-label="Résumé du matin">
        {erreur && <p className="resumes-erreur" role="alert">{erreur}</p>}
        {resume ? (
          rendreDocument(resume)
        ) : chargement ? (
          <p className="resumes-message" role="status">Chargement du résumé…</p>
        ) : jours.length === 0 ? (
          <div className="resumes-vide">
            <p>Aucun résumé du matin pour l'instant.</p>
            <button
              type="button"
              className="resumes-bouton resumes-bouton-fort"
              disabled={bloque || enPreparation}
              onClick={surRefaire}
            >
              {enPreparation ? 'SAM prépare le résumé…' : 'Faire le résumé maintenant'}
            </button>
          </div>
        ) : (
          !erreur && <p className="resumes-message">Choisis un résumé à gauche.</p>
        )}
      </section>
    </div>
  )
}

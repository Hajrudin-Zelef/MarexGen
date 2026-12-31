// Lot 19-35 : page « Résumés du matin ». À gauche les jours (un par date,
// le plus récent d'abord, groupés par mois) ; à droite le résumé choisi :
// date en toutes lettres, priorité, texte Markdown de SAM, puis trois blocs
// dont les chiffres viennent uniquement de `donnees`.
import { useMemo } from 'react'
import type { SessionInfo } from '../../wails'
import { MarkdownChat } from '../Conversation'
import {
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
  surResumesVus?: () => void
}

function accord(nombre: number, singulier: string, pluriel: string): string {
  return `${nombre} ${nombre > 1 ? pluriel : singulier}`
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
  surResumesVus,
}: ResumesMatinProps) {
  const jours = useMemo(() => joursResumes(sessions), [sessions])
  const groupes = useMemo(() => grouperParMois(jours), [jours])
  const plusRecent = jours[0]?.session.id
  const agendaEteint = modulesEteints.includes('agenda')
  const monpcEteint = modulesEteints.includes('monpc')

  const choisir = (id: string) => {
    surChoisir(id)
    surResumesVus?.()
  }

  const rendreDocument = (r: ResumePage) => {
    const dateAffichee = dateEnLettres(
      r.date || jours.find((j) => j.session.id === r.id)?.date || '',
    )
    const d = r.donnees
    const nbTaches = d ? d.taches.length + d.retards.length : 0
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
          <MarkdownChat contenu={r.texte} />
        </div>

        {d && (
          <div className="resumes-blocs" aria-label="Chiffres du résumé">
            {!agendaEteint && (
              <>
                <button
                  type="button"
                  className="resumes-bloc"
                  onClick={() => surOuvrirAgenda?.()}
                >
                  <span className="resumes-bloc-titre">Rendez-vous</span>
                  <strong className="resumes-bloc-nombre">{d.rendez_vous.length}</strong>
                  <span className="resumes-bloc-detail">
                    {accord(d.rendez_vous.length, 'rendez-vous', 'rendez-vous')}
                  </span>
                </button>
                <button
                  type="button"
                  className="resumes-bloc"
                  onClick={() => surOuvrirTaches?.()}
                >
                  <span className="resumes-bloc-titre">Tâches et retards</span>
                  <strong className="resumes-bloc-nombre">{nbTaches}</strong>
                  <span className="resumes-bloc-detail">
                    {accord(d.taches.length, 'tâche', 'tâches')}
                    {d.retards.length > 0
                      ? ` · ${accord(d.retards.length, 'retard', 'retards')}`
                      : ''}
                  </span>
                </button>
              </>
            )}
            {!monpcEteint && (
              <button
                type="button"
                className="resumes-bloc"
                onClick={() => surOuvrirMonPC?.()}
              >
                <span className="resumes-bloc-titre">Ton PC</span>
                <strong className="resumes-bloc-nombre">{d.pc.length}</strong>
                <span className="resumes-bloc-detail">
                  {accord(d.pc.length, 'point sur le PC', 'points sur le PC')}
                </span>
              </button>
            )}
          </div>
        )}

        <div className="resumes-actions">
          <button
            type="button"
            className="resumes-bouton resumes-bouton-fort"
            disabled={bloque}
            onClick={surRefaire}
          >
            Refaire le résumé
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
            disabled={!r.texte}
            onClick={() => surEcouter?.(r.id, r.texte)}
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
                      onClick={() => choisir(jour.session.id)}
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
              disabled={bloque}
              onClick={surRefaire}
            >
              Faire le résumé maintenant
            </button>
          </div>
        ) : (
          !erreur && <p className="resumes-message">Choisis un résumé à gauche.</p>
        )}
      </section>
    </div>
  )
}

// Lot 19-38 : page « Résumés du matin », nouveau design. Une seule
// colonne centrée, même habit que l'Accueil : bande de 7 jours, grande
// carte bleu nuit (date, priorité de SAM), « À faire » et problèmes du PC
// venus uniquement de `donnees`, phrase « hier » de SAM, pied discret.
// Chaque info est dite une seule fois ; SAM n'écrit que deux phrases.
import { useEffect, useMemo, useState } from 'react'
import type { SessionInfo } from '../../wails'
import { MarkdownChat } from '../Conversation'
import { masquerChoix } from '../../choix'
import { masquerPropositions } from '../../taches'
import { Fond, Rond } from './monpc-dessins'
import {
  aFaire,
  aFaireEnPlus,
  bandeSeptJours,
  dateEnLettres,
  dateJour,
  grouperParMois,
  joursResumes,
  JOURS_SEMAINE,
  type ElementAFaire,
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

const LIGNES_A_FAIRE = 6
const JOURS_COURTS = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.']
const ICONES_A_FAIRE: Record<ElementAFaire['genre'], string> = {
  retard: 'semaine',
  'rendez-vous': 'semaine',
  tache: 'faire',
  rappel: 'alertes',
}

function jourLocal(date: Date): string {
  const deux = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${deux(date.getMonth() + 1)}-${deux(date.getDate())}`
}

function jourCourt(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  if (!m) return ''
  const d = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])))
  return JOURS_COURTS[d.getUTCDay()] ?? ''
}

function numeroJour(iso: string): string {
  const m = /-(\d{2})$/.exec(iso)
  return m ? String(Number(m[1])) : iso
}

// Heure de la session (« Fait par SAM à 06:12 »), en heure locale.
function heureSession(session: SessionInfo | undefined): string {
  if (!session) return ''
  const d = new Date(session['modifié'] ?? '')
  if (Number.isNaN(d.getTime())) return ''
  const deux = (n: number) => String(n).padStart(2, '0')
  return `${deux(d.getHours())}:${deux(d.getMinutes())}`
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
  const bande = useMemo(
    () => bandeSeptJours(jours, jourLocal(new Date())),
    [jours],
  )
  const plusRecent = jours[0]?.session.id
  const agendaEteint = modulesEteints.includes('agenda')
  const monpcEteint = modulesEteints.includes('monpc')
  const [anciensOuverts, setAnciensOuverts] = useState(false)
  const [toutAFaire, setToutAFaire] = useState(false)

  // Un autre résumé choisi : la liste « À faire » se replie.
  useEffect(() => {
    setToutAFaire(false)
  }, [resume?.id])

  const rendreDocument = (r: ResumePage) => {
    const session = jours.find((j) => j.session.id === r.id)?.session
    const dateAffichee = dateEnLettres(
      r.date || jours.find((j) => j.session.id === r.id)?.date || '',
    )
    const d = r.donnees
    // Les suites en un clic et les tâches proposées vivent dans la discussion.
    const contenu = masquerPropositions(masquerChoix(r.texte)).trim()
    const aEcouter = d
      ? [r.priorite, r.hier].filter((p) => p.trim()).join(' ')
      : contenu
    const elements = d && !agendaEteint ? aFaire(d) : []
    const visibles = toutAFaire ? elements : elements.slice(0, LIGNES_A_FAIRE)
    const resteAFaire = elements.length - visibles.length
    const enPlus = d && resteAFaire === 0 ? aFaireEnPlus(d) : 0
    const problemes = d && !monpcEteint ? d.problemes_pc : []
    const heure = heureSession(session)
    return (
      <article className="resumes-document">
        <header className="resumes-carte">
          <time className="resumes-date" dateTime={r.date}>
            {dateAffichee}
          </time>
          {r.priorite && (
            <p className="resumes-priorite">
              <span className="resumes-priorite-label">Priorité</span>
              <strong>{r.priorite}</strong>
            </p>
          )}
          <div className="resumes-carte-actions">
            <button
              type="button"
              className="resumes-bouton resumes-bouton-carte"
              onClick={() => surParler(r.id)}
            >
              Le préparer avec SAM
            </button>
            <button
              type="button"
              className="resumes-bouton resumes-bouton-carte-contour"
              disabled={!aEcouter}
              onClick={() => surEcouter?.(r.id, aEcouter)}
            >
              Écouter
            </button>
          </div>
        </header>

        {d && !agendaEteint && (
          <section className="resumes-bloc" aria-label="À faire">
            <h2>
              <Rond nom="faire" />
              À faire
            </h2>
            {elements.length === 0 ? (
              <p className="resumes-bloc-vide">Rien à faire aujourd'hui.</p>
            ) : (
              <ul className="resumes-lignes">
                {visibles.map((element) => (
                  <li key={`${element.genre}-${element.texte}`}>
                    <button
                      type="button"
                      className="resumes-ligne"
                      onClick={() => {
                        if (element.genre === 'tache') surOuvrirTaches?.()
                        else surOuvrirAgenda?.()
                      }}
                    >
                      <Rond nom={ICONES_A_FAIRE[element.genre]} />
                      <span className="resumes-ligne-texte">{element.texte}</span>
                      {element.genre === 'retard' && (
                        <span className="resumes-etiquette-retard">En retard</span>
                      )}
                    </button>
                  </li>
                ))}
                {resteAFaire > 0 && (
                  <li>
                    <button
                      type="button"
                      className="resumes-ligne resumes-voir-autres"
                      onClick={() => setToutAFaire(true)}
                    >
                      Voir les {resteAFaire} autres
                    </button>
                  </li>
                )}
                {enPlus > 0 && (
                  <li>
                    <button type="button" className="resumes-ligne resumes-voir-autres"
                      onClick={() => surOuvrirAgenda?.()}>
                      Et {enPlus} de plus dans l'Agenda
                    </button>
                  </li>
                )}
              </ul>
            )}
          </section>
        )}

        {problemes.length > 0 && (
          <section className="resumes-bloc" aria-label="Ton PC demande de l'attention">
            <h2>
              <Rond nom="tout" />
              Ton PC demande de l'attention
            </h2>
            <div className="resumes-problemes">
              {problemes.map((probleme) => (
                <button
                  key={probleme.cle || probleme.titre}
                  type="button"
                  className="resumes-probleme"
                  onClick={() => surOuvrirMonPC?.()}
                >
                  <Rond
                    nom={probleme.cle.startsWith('disque') ? 'disque' : probleme.cle || 'tout'}
                    niveau={probleme.niveau}
                  />
                  {probleme.chiffre && (
                    <strong className={`resumes-probleme-chiffre niveau-${probleme.niveau}`}>
                      {probleme.chiffre}
                    </strong>
                  )}
                  <span className="resumes-probleme-titre">{probleme.titre}</span>
                  {probleme.detail && (
                    <span className="resumes-probleme-detail">{probleme.detail}</span>
                  )}
                </button>
              ))}
            </div>
          </section>
        )}

        {d ? (
          (r.hier || contenu) && (
            <section className="resumes-bloc" aria-label="Hier">
              {r.hier && (
                <>
                  <h2>
                    <Rond nom="suivi" />
                    Hier
                  </h2>
                  <p className="resumes-hier">{r.hier}</p>
                </>
              )}
              {contenu && (
                <div className="resumes-texte">
                  <MarkdownChat contenu={contenu} />
                </div>
              )}
            </section>
          )
        ) : (
          contenu && (
            <section className="resumes-bloc" aria-label="Texte du résumé">
              <div className="resumes-texte">
                <MarkdownChat contenu={contenu} />
              </div>
            </section>
          )
        )}

        <footer className="resumes-pied">
          <span>{heure ? `Fait par SAM à ${heure}` : 'Fait par SAM'}</span>
          <button
            type="button"
            className="resumes-refaire"
            disabled={bloque || enPreparation}
            onClick={surRefaire}
          >
            {enPreparation ? 'SAM prépare le résumé…' : 'Refaire le résumé'}
          </button>
        </footer>
      </article>
    )
  }

  return (
    <div className="resumes-page">
      <Fond />
      <div className="resumes-defile">
        <div className="resumes-colonne">
          <nav className="resumes-bande" aria-label="Les 7 derniers jours">
            <button
              type="button"
              className="resumes-plus-anciens"
              aria-expanded={anciensOuverts}
              onClick={() => setAnciensOuverts((ouvert) => !ouvert)}
            >
              Plus anciens
            </button>
            {bande.map((jour) => {
              const actif = resume?.id === jour.session?.id && jour.session !== null
              const nouveau = resumeNouveau && jour.session?.id === plusRecent
              return (
                <button
                  key={jour.date}
                  type="button"
                  className={`resumes-jour-bande${actif ? ' actif' : ''}${jour.session ? '' : ' sans-resume'}`}
                  disabled={!jour.session}
                  aria-current={actif ? 'true' : undefined}
                  aria-label={`${dateEnLettres(jour.date)}${nouveau ? ', pas encore lu' : ''}`}
                  onClick={() => jour.session && surChoisir(jour.session.id)}
                >
                  <span className="resumes-jour-court">
                    {jourCourt(jour.date) ||
                      JOURS_SEMAINE[new Date(`${jour.date}T00:00:00Z`).getUTCDay()]?.slice(0, 3)}
                  </span>
                  <span className="resumes-jour-numero">{numeroJour(jour.date)}</span>
                  {nouveau && <span className="resumes-point" aria-hidden="true" />}
                </button>
              )
            })}
          </nav>

          {anciensOuverts && (
            <aside className="resumes-anciens" aria-label="Résumés plus anciens">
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
          )}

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
              !erreur && <p className="resumes-message">Choisis un résumé ci-dessus.</p>
            )}
          </section>
        </div>
      </div>
    </div>
  )
}

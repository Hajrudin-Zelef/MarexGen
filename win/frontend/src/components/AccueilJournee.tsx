// Lot 19-31 : sous la barre de saisie de l'accueil, ce qui compte aujourd'hui.
// Seulement de vraies données (agenda, résumé, actualités, classeur) ; un bloc
// sans rien à dire n'apparaît pas.
import { useEffect, useState } from 'react'
import { app, type SessionInfo } from '../wails'
import type { ElementAgenda } from '../agenda'
import { normaliserEtatClasseur, type ResumeFicheClasseur } from '../classeur'

const LIGNES_MAX = 5

function jourLocal(date: Date): string {
  const deux = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${deux(date.getMonth() + 1)}-${deux(date.getDate())}`
}

// Ce qui reste à faire aujourd'hui, les retards d'abord.
export function journee(occurrences: ElementAgenda[], jour: string): ElementAgenda[] {
  return occurrences
    .filter((o) => o.titre && !/^(fait|annul)/i.test(o.statut || '')
      && (o.en_retard || o.debut.slice(0, 10) === jour))
    .sort((a, b) => Number(b.en_retard) - Number(a.en_retard) || a.debut.localeCompare(b.debut))
}

function quand(e: ElementAgenda): string {
  if (e.en_retard) return 'En retard'
  return e.journee_entiere ? 'Aujourd’hui' : e.debut.slice(11, 16) || 'Aujourd’hui'
}

export default function AccueilJournee({
  agenda, resume, nouveautes, version, aDesDiscussions,
  surOuvrirSession, surAgenda, surActualites, surFiche, surDiscussions,
}: {
  agenda: boolean
  resume?: SessionInfo
  nouveautes: number
  version: string // change au retour d'une page ou quand une tâche, un rappel, une fiche change
  aDesDiscussions: boolean
  surOuvrirSession: (id: string) => void
  surAgenda: () => void
  surActualites: () => void
  surFiche: (cle: string) => void
  surDiscussions: () => void
}) {
  const [elements, setElements] = useState<ElementAgenda[]>([])
  const [fiche, setFiche] = useState<ResumeFicheClasseur | null>(null)
  const jour = jourLocal(new Date())

  useEffect(() => {
    let vivant = true
    const charger = async () => {
      if (agenda) {
        const rep = await app.AgendaOutil('lister', { debut: jour, fin: jour })
        if (vivant && !rep?.erreur) {
          setElements(journee((rep?.occurrences as ElementAgenda[]) ?? [], jour))
        }
      }
      const classeur = normaliserEtatClasseur(await app.ClasseurLister('', ''))
      if (vivant) setFiche(classeur.fiches.find((f) => !f.privee) ?? null)
    }
    void charger().catch(() => undefined) // l'accueil reste utilisable sans ces blocs
    return () => {
      vivant = false
    }
  }, [agenda, jour, version])

  const resumeDuJour = resume && resume.titre.includes(jour.split('-').reverse().join('/'))
    ? resume : undefined
  const aSavoir = Boolean(resumeDuJour) || nouveautes > 0 || fiche !== null || aDesDiscussions
  if (!agenda && !aSavoir) return null
  return (
    <div className="accueil-journee">
      {agenda && (
        <section aria-label="Ta journée">
          <h2>Ta journée</h2>
          {elements.length === 0 ? (
            <button type="button" className="journee-vide" onClick={surAgenda}>
              Rien de prévu aujourd'hui. Ajouter un rendez-vous
            </button>
          ) : (
            <ul className="journee-liste">
              {elements.slice(0, LIGNES_MAX).map((e) => (
                <li key={`${e.id}-${e.occurrence}`}>
                  <button type="button" onClick={surAgenda}>
                    <span className={`journee-heure${e.en_retard ? ' retard' : ''}`}>{quand(e)}</span>
                    <span className="journee-titre">{e.titre}{e.client ? `, ${e.client}` : ''}</span>
                  </button>
                </li>
              ))}
              {elements.length > LIGNES_MAX && (
                <li>
                  <button type="button" onClick={surAgenda}>
                    Voir les {elements.length - LIGNES_MAX} autres
                  </button>
                </li>
              )}
            </ul>
          )}
        </section>
      )}
      {aSavoir && (
        <section aria-label="À savoir">
          <h2>À savoir</h2>
          <div className="savoir-liste">
            {resumeDuJour && (
              <button type="button" className="fort" onClick={() => surOuvrirSession(resumeDuJour.id)}>
                <strong>Ton résumé du matin</strong>
                <span>Il est prêt à lire</span>
              </button>
            )}
            {nouveautes > 0 && (
              <button type="button" onClick={surActualites}>
                <strong>{nouveautes} {nouveautes > 1 ? 'nouveaux articles' : 'nouvel article'}</strong>
                <span>Dans Actualités</span>
              </button>
            )}
            {fiche && (
              <button type="button" onClick={() => surFiche(fiche.cle)}>
                <strong>Dans ton classeur : {fiche.titre}</strong>
                <span>{fiche.apercu}</span>
              </button>
            )}
            {aDesDiscussions && (
              <button type="button" onClick={surDiscussions}>
                <strong>Reprendre une discussion</strong>
                <span>Voir la liste</span>
              </button>
            )}
          </div>
        </section>
      )}
    </div>
  )
}

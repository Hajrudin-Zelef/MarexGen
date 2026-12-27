// Lot 18-4 A : carte agenda de SAM. SAM ne recopie qu'un numéro court ;
// le contenu (date complète calculée par le code) vient de l'appli.
// Rien n'est écrit avant le clic Ajouter ; Corriger montre les champs,
// Annuler ne touche à rien. Même règle en Godmode.
import { useEffect, useState } from 'react'
import { numeroPropositionAgenda, signalerAgenda } from '../agenda'
import { app } from '../wails'

export function CarteAgenda({ source }: { source: string }) {
  const numero = numeroPropositionAgenda(source) ?? ''
  const [carte, setCarte] = useState<Record<string, any> | null>(null)
  const [etat, setEtat] = useState<'attente' | 'fait' | 'annule' | 'erreur'>('attente')
  const [erreur, setErreur] = useState('')
  const [occupe, setOccupe] = useState(false)
  const [corriger, setCorriger] = useState(false)
  const [titre, setTitre] = useState('')
  const [date, setDate] = useState('')
  const [heure, setHeure] = useState('')

  useEffect(() => {
    if (!numero) return
    let vivant = true
    void app.AgendaProposition(numero).then((r) => {
      if (!vivant) return
      setCarte(r)
      if (r.etat === 'fait' || r.etat === 'annule') setEtat(r.etat)
      const element = (r.element ?? {}) as Record<string, any>
      setTitre(String(element.titre ?? r.note?.titre ?? ''))
      setDate(String(element.debut ?? '').slice(0, 10))
      setHeure(String(element.debut ?? '').slice(11, 16))
    })
    return () => { vivant = false }
  }, [numero])

  if (!numero) return null
  if (!carte || carte.erreur) {
    return (
      <div className="carte-modification" role="status">
        <p className="carte-modification-note">
          {carte ? String(carte.erreur) : 'Lecture de la proposition…'}
        </p>
      </div>
    )
  }

  async function agir(action: 'ajouter' | 'annuler') {
    const corrections: Record<string, unknown> = {}
    if (action === 'ajouter' && corriger) {
      if (titre.trim()) corrections.titre = titre.trim()
      if (date) {
        corrections.debut = heure ? `${date}T${heure}:00` : date
        corrections.journee_entiere = !heure
      }
    }
    setOccupe(true)
    const rep = await app.AgendaPropositionAction(numero, action, corrections)
    setOccupe(false)
    if (rep.erreur) {
      setErreur(String(rep.erreur))
      setEtat('erreur')
      return
    }
    setEtat(action === 'ajouter' ? 'fait' : 'annule')
    if (action === 'ajouter') signalerAgenda()
  }

  const action = String(carte.action ?? 'ajouter')
  const boutonPrincipal = action === 'supprimer' ? 'Supprimer'
    : action === 'note' ? 'Ajouter la note'
      : action === 'reporter' ? 'Reporter'
        : action === 'modifier' ? 'Modifier' : 'Ajouter'
  const corrigeable = action !== 'supprimer' && action !== 'elements'

  return (
    <div className="carte-modification" role="group" aria-label="Proposition agenda">
      <div className="carte-modification-titre">{String(carte.resume ?? '')}</div>
      {carte.avant && action !== 'supprimer' && (
        <p className="carte-modification-note">Avant : {String(carte.avant)}</p>
      )}
      {carte.date_complete && (
        <p className="carte-modification-note">
          Date : <strong>{String(carte.date_complete)}</strong>
        </p>
      )}
      {(carte.element?.client || carte.note?.client) && (
        <p className="carte-modification-note">
          Client : <strong>{String(carte.element?.client || carte.note?.client)}</strong>
        </p>
      )}
      {carte.element?.lieu && (
        <p className="carte-modification-note">Lieu : {String(carte.element.lieu)}</p>
      )}
      {etat === 'fait' ? (
        <p className="carte-modification-note" role="status">C'est fait.</p>
      ) : etat === 'annule' ? (
        <p className="carte-modification-note" role="status">
          Annulé. Ton agenda n'a pas bougé.
        </p>
      ) : (
        <>
          {corriger && (
            <div className="agenda-formulaire">
              <label>
                Titre
                <input value={titre} maxLength={200}
                  onChange={(e) => setTitre(e.target.value)} />
              </label>
              {action !== 'note' && (
                <>
                  <label>
                    Date
                    <input type="date" value={date}
                      onChange={(e) => setDate(e.target.value)} />
                  </label>
                  <label>
                    Heure (vide = journée entière)
                    <input type="time" value={heure}
                      onChange={(e) => setHeure(e.target.value)} />
                  </label>
                </>
              )}
            </div>
          )}
          <div className="carte-document-actions">
            <button
              type="button"
              className="fichier-action carte-modification-principal"
              disabled={occupe}
              onClick={() => void agir('ajouter')}
            >
              {boutonPrincipal}
            </button>
            {corrigeable && !corriger && (
              <button type="button" className="fichier-action"
                onClick={() => setCorriger(true)}>
                Corriger
              </button>
            )}
            <button type="button" className="fichier-action" disabled={occupe}
              onClick={() => void agir('annuler')}>
              Annuler
            </button>
            {etat === 'erreur' && (
              <span role="alert">{erreur}</span>
            )}
          </div>
        </>
      )}
    </div>
  )
}

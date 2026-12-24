// Panneau Tâches (lot 9) : la liste de l'utilisateur (cocher, ajouter, supprimer en
// deux temps comme la Mémoire), le réglage du résumé du matin et le bouton
// « Faire le résumé maintenant ». Présentationnel : la liste vient du pont
// (pont:ok {taches}) et les actions délèguent à Chat.tsx.
import { useState } from 'react'
import type { FormEvent } from 'react'
import type { Tache } from '../../taches'

interface TachesProps {
  taches: Tache[]
  resumeMatin: boolean
  surAjouter: (texte: string) => void
  surBasculer: (id: string) => void
  surSupprimer: (id: string) => void
  surResumeMatin: (actif: boolean) => void
  surLancerResume: () => void
}

export default function Taches({
  taches,
  resumeMatin,
  surAjouter,
  surBasculer,
  surSupprimer,
  surResumeMatin,
  surLancerResume,
}: TachesProps) {
  const [texte, setTexte] = useState('')
  const [confirmation, setConfirmation] = useState<string | null>(null)

  function ajouter(evenement: FormEvent) {
    evenement.preventDefault()
    if (!texte.trim()) return
    surAjouter(texte.trim())
    setTexte('')
  }

  const aFaire = taches.filter((t) => !t.fait).length

  return (
    <div className="contenu-panneau panneau-taches">
      {taches.length === 0 ? (
        <p className="panneau-vide">Aucune tâche pour l’instant.</p>
      ) : (
        <p className="taches-compte">{aFaire === 0 ? 'Tout est fait.' : `${aFaire} à faire`}</p>
      )}
      <ul>
        {taches.map((t) => {
          const confirme = confirmation === t.id
          return (
            <li key={t.id} className={t.fait ? 'tache-faite' : undefined}>
              <input
                type="checkbox"
                checked={t.fait}
                aria-label={t.fait ? `Remettre à faire : ${t.texte}` : `Marquer comme fait : ${t.texte}`}
                onChange={() => surBasculer(t.id)}
              />
              <span className="item-texte">{t.texte}</span>
              <button
                type="button"
                className="bouton-oublier"
                aria-label={confirme ? `Confirmer la suppression : ${t.texte}` : `Supprimer : ${t.texte}`}
                onClick={() => {
                  if (confirme) {
                    setConfirmation(null)
                    surSupprimer(t.id)
                  } else {
                    setConfirmation(t.id)
                  }
                }}
                onBlur={() => {
                  if (confirmation === t.id) setConfirmation(null)
                }}
              >
                {confirme ? 'Confirmer ?' : '✕'}
              </button>
            </li>
          )
        })}
      </ul>
      <form onSubmit={ajouter}>
        <label htmlFor="nouvelle-tache">Nouvelle tâche</label>
        <input
          id="nouvelle-tache"
          value={texte}
          maxLength={300}
          onChange={(e) => setTexte(e.target.value)}
          placeholder="Ex. : envoyer la fiche d’intervention"
        />
        <button type="submit" className="bouton-panneau" disabled={!texte.trim()}>
          Ajouter
        </button>
      </form>
      <hr className="menu-separateur" />
      <label className="case-resume">
        <input
          type="checkbox"
          checked={resumeMatin}
          onChange={(e) => surResumeMatin(e.target.checked)}
        />
        Résumé du matin chaque jour (après 6 h)
      </label>
      <button type="button" className="bouton-panneau" onClick={surLancerResume}>
        Faire le résumé maintenant
      </button>
    </div>
  )
}

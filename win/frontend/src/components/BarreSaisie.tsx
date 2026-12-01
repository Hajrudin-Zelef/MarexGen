// Barre de saisie bas-centrée (spec §4.2, référence chat.png) : champ, bouton
// « + », sélecteur de modèle à droite, bouton Envoyer — remplacé par Arrêter
// pendant un tour (spec §7.4) —, prompt « continuer ou non » sur
// pont:suite_proposee (v2.1) et badge de file d'attente (spec §7.5).
import type { FormEvent, ChangeEvent } from 'react'
import type { Modele } from './panneaux/Modeles'

interface BarreSaisieProps {
  texte: string
  surTexte: (texte: string) => void
  surEnvoyer: () => void
  enTour: boolean
  surArreter: () => void
  suiteProposee: boolean
  surContinuer: (valeur: boolean) => void
  file: number
  modeles: Modele[] | null
  modeleActif: string | null
  surChoisirModele: (index: number) => void
}

export default function BarreSaisie({
  texte,
  surTexte,
  surEnvoyer,
  enTour,
  surArreter,
  suiteProposee,
  surContinuer,
  file,
  modeles,
  modeleActif,
  surChoisirModele,
}: BarreSaisieProps) {
  function soumettre(evenement: FormEvent) {
    evenement.preventDefault()
    if (texte.trim()) surEnvoyer()
  }

  function auChangementModele(evenement: ChangeEvent<HTMLSelectElement>) {
    const index = Number(evenement.target.value)
    if (!Number.isNaN(index)) surChoisirModele(index)
  }

  // valeur du select : index du modèle actif dans l'ordre courant des slots
  const indexActif = modeles?.findIndex((m) => m.label === modeleActif) ?? -1
  const valeurSelect = modeles && indexActif >= 0 ? String(indexActif) : ''

  return (
    <div className="barre-zone">
      {suiteProposee && (
        <div className="suite-proposition" role="status">
          <span>SAM propose de continuer cette tâche.</span>
          <button type="button" className="bouton-continuer" onClick={() => surContinuer(true)}>
            Oui, continuer
          </button>
          <button type="button" onClick={() => surContinuer(false)}>
            Non, arrêter
          </button>
        </div>
      )}
      {file > 0 && (
        <div className="badge-file" role="status">
          {file} en file
        </div>
      )}
      <form className="barre-saisie" onSubmit={soumettre}>
        <button type="button" className="bouton-plus" disabled title="Pièces jointes — phase 2">
          +
        </button>
        <input
          className="champ-message"
          aria-label="Message"
          placeholder="Envoyer un message…"
          value={texte}
          onChange={(e) => surTexte(e.target.value)}
        />
        <select className="select-modele" aria-label="Modèle" value={valeurSelect} onChange={auChangementModele}>
          {modeles === null || modeles.length === 0 ? (
            <option value="">Modèles…</option>
          ) : (
            modeles.map((modele, index) => (
              <option key={`${modele.label}-${index}`} value={String(index)}>
                {modele.label}
              </option>
            ))
          )}
        </select>
        {enTour ? (
          <button type="button" className="bouton-arreter" onClick={surArreter}>
            Arrêter
          </button>
        ) : (
          <button type="submit" className="bouton-envoyer" disabled={!texte.trim()}>
            Envoyer
          </button>
        )}
      </form>
    </div>
  )
}

// Panneau Rappels (lot 12) : la liste (suppression en deux temps comme les
// Tâches), l'ajout à la main et le réglage du raccourci global qui affiche ou
// cache le panneau compact. Présentationnel : tout vient de Chat.tsx.
import { useState } from 'react'
import type { FormEvent } from 'react'
import { heureRappel } from '../../rappels'
import type { Rappel } from '../../rappels'

interface RappelsProps {
  rappels: Rappel[]
  raccourci: string
  erreurRaccourci: string
  surAjouter: (quand: string, texte: string) => void
  surSupprimer: (id: string) => void
  surRaccourci: (texte: string) => void
}

export default function Rappels({
  rappels,
  raccourci,
  erreurRaccourci,
  surAjouter,
  surSupprimer,
  surRaccourci,
}: RappelsProps) {
  const [quand, setQuand] = useState('')
  const [texte, setTexte] = useState('')
  const [confirmation, setConfirmation] = useState<string | null>(null)
  const [saisieRaccourci, setSaisieRaccourci] = useState<string | null>(null)

  function ajouter(evenement: FormEvent) {
    evenement.preventDefault()
    if (!quand || !texte.trim()) return
    surAjouter(quand, texte.trim())
    setTexte('')
    setQuand('')
  }

  const valeurRaccourci = saisieRaccourci ?? raccourci
  const aVenir = rappels.filter((r) => !r.fait)
  const passes = rappels.filter((r) => r.fait)

  function ligne(r: Rappel) {
    const confirme = confirmation === r.id
    return (
      <li key={r.id} className={r.fait ? 'tache-faite' : undefined}>
        <span className="rappel-heure">{heureRappel(r.quand)}</span>
        <span className="item-texte">{r.texte}</span>
        <button
          type="button"
          className="bouton-oublier"
          aria-label={confirme ? `Confirmer la suppression : ${r.texte}` : `Supprimer : ${r.texte}`}
          onClick={() => {
            if (confirme) {
              setConfirmation(null)
              surSupprimer(r.id)
            } else {
              setConfirmation(r.id)
            }
          }}
          onBlur={() => {
            if (confirmation === r.id) setConfirmation(null)
          }}
        >
          {confirme ? 'Confirmer ?' : '✕'}
        </button>
      </li>
    )
  }

  return (
    <div className="contenu-panneau panneau-taches panneau-rappels">
      {rappels.length === 0 ? (
        <p className="panneau-vide">Aucun rappel. Tu peux aussi dire à SAM « rappelle-moi … à 15 h ».</p>
      ) : (
        <p className="taches-compte">{aVenir.length === 0 ? 'Aucun rappel à venir.' : `${aVenir.length} à venir`}</p>
      )}
      <ul>
        {aVenir.map(ligne)}
        {passes.map(ligne)}
      </ul>
      <form onSubmit={ajouter}>
        <label htmlFor="rappel-quand">Nouveau rappel</label>
        <input
          id="rappel-quand"
          type="datetime-local"
          aria-label="Date et heure du rappel"
          value={quand}
          onChange={(e) => setQuand(e.target.value)}
        />
        <input
          type="text"
          aria-label="Texte du rappel"
          placeholder="Rappel…"
          maxLength={300}
          value={texte}
          onChange={(e) => setTexte(e.target.value)}
        />
        <button type="submit" className="bouton-panneau" disabled={!quand || !texte.trim()}>
          Ajouter
        </button>
      </form>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          surRaccourci(valeurRaccourci.trim())
          setSaisieRaccourci(null)
        }}
      >
        <label htmlFor="rappel-raccourci">Raccourci clavier (affiche ou cache le panneau compact)</label>
        <input
          id="rappel-raccourci"
          type="text"
          aria-label="Raccourci clavier"
          placeholder="Ctrl+Espace"
          value={valeurRaccourci}
          onChange={(e) => setSaisieRaccourci(e.target.value)}
        />
        <div className="volet-boutons">
          <button type="submit" className="bouton-panneau" disabled={!valeurRaccourci.trim()}>
            Enregistrer
          </button>
          <button
            type="button"
            className="bouton-panneau"
            disabled={!raccourci}
          onClick={() => {
            surRaccourci('')
            setSaisieRaccourci(null)
          }}
        >
          Désactiver
          </button>
        </div>
      </form>
      {erreurRaccourci ? (
        <p className="rappel-erreur" role="alert">
          {erreurRaccourci}
        </p>
      ) : (
        <p className="rappel-aide">{raccourci ? `Actif : ${raccourci}` : 'Raccourci désactivé.'}</p>
      )}
    </div>
  )
}

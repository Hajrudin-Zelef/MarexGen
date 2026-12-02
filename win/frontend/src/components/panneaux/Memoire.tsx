// Panneau Mémoire (spec §4.2 : ports de /memoire, /memoriser, /oublier).
// Présentationnel : la liste vient du pont (pont:ok {items}) et les actions
// délèguent à Chat.tsx qui tient les bindings.
// Garde-fou (plan mémoire-sessions) : Oublier demande confirmation en deux
// temps (Échap/blur = annuler), jamais d'envoi au premier clic.
import { useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'

interface MemoireProps {
  items: string[]
  surMemoriser: (texte: string) => void
  surOublier: (n: number) => void
}

export default function Memoire({ items, surMemoriser, surOublier }: MemoireProps) {
  const [texte, setTexte] = useState('')
  const [confirmation, setConfirmation] = useState<number | null>(null)

  function memoriser(evenement: FormEvent) {
    evenement.preventDefault()
    if (!texte.trim()) return
    surMemoriser(texte)
    setTexte('')
  }

  function auClicOublier(numero: number) {
    if (confirmation === numero) {
      setConfirmation(null)
      surOublier(numero)
    } else {
      setConfirmation(numero)
    }
  }

  function auClavierOublier(evenement: KeyboardEvent<HTMLButtonElement>) {
    if (evenement.key === 'Escape') setConfirmation(null)
  }

  return (
    <div className="contenu-panneau">
      {items.length === 0 && <p className="panneau-vide">Aucun souvenir enregistré.</p>}
      <ul>
        {items.map((item, index) => {
          const numero = index + 1
          const confirme = confirmation === numero
          return (
            <li key={index}>
              <span className="numero">{numero}.</span>
              <span className="item-texte">{item}</span>
              <button
                type="button"
                className="bouton-oublier"
                aria-label={confirme ? `Confirmer la suppression du mémo ${numero}` : `Oublier ${numero}`}
                onClick={() => auClicOublier(numero)}
                onKeyDown={auClavierOublier}
                onBlur={() => {
                  if (confirmation === numero) setConfirmation(null)
                }}
              >
                {confirme ? 'Confirmer ?' : `Oublier ${numero}`}
              </button>
            </li>
          )
        })}
      </ul>
      <form onSubmit={memoriser}>
        <label htmlFor="nouveau-souvenir">Nouveau souvenir</label>
        <input
          id="nouveau-souvenir"
          value={texte}
          onChange={(e) => setTexte(e.target.value)}
          placeholder="Texte à retenir durablement"
        />
        <button type="submit" className="bouton-panneau">
          Mémoriser
        </button>
      </form>
    </div>
  )
}

// Panneau Mémoire (spec §4.2 : ports de /memoire, /memoriser, /oublier).
// Présentationnel : la liste vient du pont (pont:ok {items}) et les actions
// délèguent à Chat.tsx qui tient les bindings.
import { useState } from 'react'
import type { FormEvent } from 'react'

interface MemoireProps {
  items: string[]
  surMemoriser: (texte: string) => void
  surOublier: (n: number) => void
}

export default function Memoire({ items, surMemoriser, surOublier }: MemoireProps) {
  const [texte, setTexte] = useState('')

  function memoriser(evenement: FormEvent) {
    evenement.preventDefault()
    if (!texte.trim()) return
    surMemoriser(texte)
    setTexte('')
  }

  return (
    <div className="contenu-panneau">
      {items.length === 0 && <p className="panneau-vide">Aucun souvenir enregistré.</p>}
      <ul>
        {items.map((item, index) => (
          <li key={index}>
            <span className="numero">{index + 1}.</span>
            <span className="item-texte">{item}</span>
            <button type="button" className="bouton-oublier" onClick={() => surOublier(index + 1)}>
              Oublier {index + 1}
            </button>
          </li>
        ))}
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

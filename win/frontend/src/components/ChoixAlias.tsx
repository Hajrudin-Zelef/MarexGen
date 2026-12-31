// Lot 19-33 : le composer ne montre que deux noms, Samagent nano et pro.
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { ALIAS, nomAlias, type Alias } from '../samagent'

export default function ChoixAlias({ choix, surChoix }: { choix: Alias; surChoix: (alias: Alias) => void }) {
  const [ouvert, setOuvert] = useState(false)
  const zone = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (!ouvert) return
    zone.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.focus()
    const dehors = (e: MouseEvent) => {
      if (!zone.current?.contains(e.target as Node)) setOuvert(false)
    }
    document.addEventListener('mousedown', dehors)
    return () => document.removeEventListener('mousedown', dehors)
  }, [ouvert])

  const fermer = () => {
    setOuvert(false)
    zone.current?.querySelector<HTMLElement>('.choix-alias-bouton')?.focus()
  }
  const clavier = (e: KeyboardEvent) => {
    if (!ouvert) return
    if (e.key === 'Escape') {
      e.preventDefault()
      fermer()
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      const options = [...(zone.current?.querySelectorAll<HTMLElement>('[role="option"]') ?? [])]
      const i = options.indexOf(document.activeElement as HTMLElement)
      options[(i + (e.key === 'ArrowDown' ? 1 : options.length - 1)) % options.length]?.focus()
    }
  }

  return (
    <div className="choix-alias" ref={zone} onKeyDown={clavier}>
      <button
        type="button"
        className="choix-alias-bouton"
        aria-haspopup="listbox"
        aria-expanded={ouvert}
        aria-label={`Modèle : ${nomAlias(choix)}`}
        onClick={() => setOuvert((o) => !o)}
      >
        {nomAlias(choix)}
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M6 9l6 6 6-6" />
        </svg>
      </button>
      {ouvert && (
        <div className="choix-alias-liste" role="listbox" aria-label="Modèle">
          {ALIAS.map((a) => (
            <button
              key={a.id}
              type="button"
              role="option"
              aria-selected={a.id === choix}
              onClick={() => {
                if (a.id !== choix) surChoix(a.id)
                fermer()
              }}
            >
              <strong>{a.nom}</strong>
              <span>{a.detail}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

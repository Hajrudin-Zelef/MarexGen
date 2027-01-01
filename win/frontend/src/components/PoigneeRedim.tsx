// Poignée de redimensionnement (séparateur) : souris (glisser) + clavier
// (flèches ±10 px). `sens` : +1 la largeur suit le curseur (colonne de
// gauche), -1 l'inverse (panneau ancré à droite). Le parent borne et persiste.
import { useRef } from 'react'
import type { KeyboardEvent as ClavierReact, MouseEvent as SourisReact } from 'react'

interface PoigneeRedimProps {
  label: string
  largeur: number
  min: number
  max: number
  defaut?: number // double-clic : retour à cette largeur
  sens: 1 | -1
  cote: 'droite' | 'gauche'
  surLargeur: (largeur: number) => void
}

export default function PoigneeRedim({
  label,
  largeur,
  min,
  max,
  defaut,
  sens,
  cote,
  surLargeur,
}: PoigneeRedimProps) {
  const glisser = useRef<{ x: number; largeur: number } | null>(null)

  function borner(n: number): number {
    return Math.min(max, Math.max(min, Math.round(n)))
  }

  function auBoutonBas(evenement: SourisReact) {
    if (evenement.button !== 0) return
    evenement.preventDefault()
    glisser.current = { x: evenement.clientX, largeur }
    const bouger = (e: MouseEvent) => {
      const g = glisser.current
      if (!g) return
      surLargeur(borner(g.largeur + (e.clientX - g.x) * sens))
    }
    const finir = () => {
      glisser.current = null
      window.removeEventListener('mousemove', bouger)
      window.removeEventListener('mouseup', finir)
    }
    window.addEventListener('mousemove', bouger)
    window.addEventListener('mouseup', finir)
  }

  function auClavier(evenement: ClavierReact) {
    const pas = evenement.key === 'ArrowLeft' ? -10 : evenement.key === 'ArrowRight' ? 10 : 0
    if (pas === 0) return
    evenement.preventDefault()
    surLargeur(borner(largeur + pas * sens))
  }

  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label={label}
      aria-valuenow={Math.round(largeur)}
      aria-valuemin={min}
      aria-valuemax={max}
      tabIndex={0}
      className={`poignee-redim ${cote}`}
      onMouseDown={auBoutonBas}
      onDoubleClick={defaut === undefined ? undefined : () => surLargeur(defaut)}
      onKeyDown={auClavier}
    />
  )
}

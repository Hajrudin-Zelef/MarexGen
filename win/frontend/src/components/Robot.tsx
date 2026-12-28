// SAM en robot, dessiné pour MarexGen : couleurs de la palette, yeux qui
// suivent le pointeur, clignements, salut. Accueil (avec ses phrases) et
// login (il se cache les yeux pendant le mot de passe). SVG et CSS seuls.
import { useCallback, useEffect, useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import { effetsCoupes } from './panneaux/monpc-effets'
import { PHRASES } from '../phrases-robot'
import './robot.css'

export type HumeurRobot = 'repos' | 'cache' | 'travaille' | 'non'

export default function Robot({ humeur = 'repos', surClic }: { humeur?: HumeurRobot; surClic?: () => void }) {
  const dessin = useRef<SVGSVGElement | null>(null)

  useEffect(() => {
    let image = 0
    const suivre = (ev: PointerEvent) => {
      image ||= requestAnimationFrame(() => {
        image = 0
        const svg = dessin.current
        if (!svg || svg.closest('[inert]') || effetsCoupes()) return
        const r = svg.getBoundingClientRect()
        if (!r.width) return
        const dx = ev.clientX - (r.left + r.width / 2)
        const dy = ev.clientY - (r.top + r.height * 0.4)
        const d = Math.hypot(dx, dy) || 1
        const force = Math.min(1, d / 160)
        svg.style.setProperty('--rx', `${((dx / d) * 7 * force).toFixed(1)}px`)
        svg.style.setProperty('--ry', `${((dy / d) * 5 * force).toFixed(1)}px`)
      })
    }
    window.addEventListener('pointermove', suivre, { passive: true })
    return () => {
      cancelAnimationFrame(image)
      window.removeEventListener('pointermove', suivre)
    }
  }, [])

  const sauter = () => {
    if (!effetsCoupes()) {
      dessin.current?.animate?.([
        { transform: 'none' }, { transform: 'translateY(3px) scale(1.05, .93)', offset: 0.2 },
        { transform: 'translateY(-16px) scale(.97, 1.05) rotate(-4deg)', offset: 0.5 },
        { transform: 'translateY(0) scale(1.04, .95)', offset: 0.8 }, { transform: 'none' },
      ], { duration: 620, easing: 'ease-out' })
    }
    surClic?.()
  }

  return (
    <svg ref={dessin} className={`robot robot-${humeur}`} viewBox="0 0 200 184" aria-hidden="true" onClick={sauter}>
      <ellipse className="robot-ombre" cx="100" cy="176" rx="46" ry="6" />
      <g className="robot-flotte">
        <rect className="robot-corps" x="62" y="112" width="76" height="52" rx="22" />
        <circle className="robot-coeur" cx="100" cy="138" r="8" />
        <g className="robot-tete">
          <path className="robot-tige" d="M100 34V20" />
          <circle className="robot-antenne" cx="100" cy="15" r="7" />
          <rect className="robot-oreille" x="36" y="58" width="14" height="30" rx="7" />
          <rect className="robot-oreille" x="150" y="58" width="14" height="30" rx="7" />
          <rect className="robot-crane" x="45" y="32" width="110" height="82" rx="32" />
          <rect className="robot-ecran" x="56" y="45" width="88" height="54" rx="22" />
          <g className="robot-regard">
            <g className="robot-yeux">
              <rect x="74" y="59" width="13" height="20" rx="6.5" />
              <rect x="113" y="59" width="13" height="20" rx="6.5" />
            </g>
            <path className="robot-bouche" d="M91 86Q100 93 109 86" />
          </g>
        </g>
        <g className="robot-mains">
          <path d="M64 132C22 132 26 78 76 70M136 132C178 132 174 78 124 70" />
          <circle cx="80" cy="69" r="13" />
          <circle cx="120" cy="69" r="13" />
        </g>
        <g className="robot-bras robot-bras-g">
          <path d="M62 128C44 130 36 142 38 154" />
          <circle cx="38" cy="156" r="8" />
        </g>
        <g className="robot-bras robot-bras-d">
          <path d="M138 128C156 130 164 142 162 154" />
          <circle cx="162" cy="156" r="8" />
        </g>
      </g>
    </svg>
  )
}

const DUREE_PHRASE = 6500

// Ordre au hasard, sans revoir une phrase avant que toutes soient passées.
export function melanger(nombre: number, derniere = -1): number[] {
  const ordre = Array.from({ length: nombre }, (_, i) => i)
  for (let i = nombre - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [ordre[i], ordre[j]] = [ordre[j]!, ordre[i]!]
  }
  if (nombre > 1 && ordre[0] === derniere) ordre.push(ordre.shift()!)
  return ordre
}

export function RobotAccueil() {
  const zone = useRef<HTMLDivElement | null>(null)
  const [file, setFile] = useState(() => melanger(PHRASES.length))
  const suivante = useCallback(() => {
    setFile((f) => f.length > 1 ? f.slice(1) : melanger(PHRASES.length, f[0]))
  }, [])
  useEffect(() => {
    const id = window.setTimeout(function passer() {
      // Page cachée : la phrase attend, rien ne tourne pour rien.
      if (document.hidden || zone.current?.closest('[inert], .monpc-pause')) {
        attente = window.setTimeout(passer, DUREE_PHRASE)
      } else suivante()
    }, DUREE_PHRASE)
    let attente = 0
    return () => { window.clearTimeout(id); window.clearTimeout(attente) }
  }, [file, suivante])
  const phrase = PHRASES[file[0] ?? 0] ?? ''
  return (
    <div className="robot-accueil" ref={zone}>
      <Robot surClic={suivante} />
      <p className="robot-bulle" key={phrase} title="Clique sur le robot pour une autre phrase">
        {phrase.split(' ').map((mot, i) => (
          <span key={i} style={{ '--m': i } as CSSProperties}>{mot} </span>
        ))}
      </p>
    </div>
  )
}

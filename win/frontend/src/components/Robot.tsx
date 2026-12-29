// SAM en robot, celui du logo MarexGen : l'image est en deux calques WebP
// (corps, tête sans visage), le visage est tracé par-dessus pour pouvoir
// cligner et suivre le pointeur. Accueil (avec ses phrases) et login (il
// ferme les yeux et se détourne pendant le mot de passe).
import { useCallback, useEffect, useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import { effetsCoupes } from './panneaux/monpc-effets'
import { PHRASES } from '../phrases-robot'
import corps from '../assets/robot-corps.webp'
import tete from '../assets/robot-tete.webp'
import './robot.css'

// Lot 19-3 : 'desole' pour un problème (il souriait, pouce levé).
export type HumeurRobot = 'repos' | 'cache' | 'travaille' | 'non' | 'desole'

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
        svg.style.setProperty('--rx', `${((dx / d) * 26 * force).toFixed(1)}px`)
        svg.style.setProperty('--ry', `${((dy / d) * 16 * force).toFixed(1)}px`)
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
        { transform: 'none' }, { transform: 'translateY(2%) scale(1.05, .93)', offset: 0.2 },
        { transform: 'translateY(-10%) scale(.97, 1.05) rotate(-4deg)', offset: 0.5 },
        { transform: 'translateY(0) scale(1.04, .95)', offset: 0.8 }, { transform: 'none' },
      ], { duration: 620, easing: 'ease-out' })
    }
    surClic?.()
  }

  return (
    <svg ref={dessin} className={`robot robot-${humeur}`} viewBox="0 0 1201 1130" aria-hidden="true" onClick={sauter}>
      <ellipse className="robot-ombre" cx="600" cy="1108" rx="330" ry="15" />
      <g className="robot-flotte">
        <image href={corps} width="1201" height="1090" />
        <ellipse className="robot-code" cx="993" cy="846" rx="84" ry="46" />
        <g className="robot-tete">
          <circle className="robot-antenne" cx="685" cy="41" r="52" />
          <image href={tete} width="1201" height="1090" />
          <g className="robot-regard">
            <path className="robot-oeil" d="M533 412C552 340 634 340 646 418" />
            <path className="robot-oeil" d="M782 438C800 370 864 378 867 454" />
            <path className="robot-paupiere" d="M536 392L642 402M786 418L866 428" />
            <path className="robot-bouche" d="M672 464C692 496 738 498 746 474" />
          </g>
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

// SAM en robot, celui du logo MarexGen : l'image est en deux calques WebP
// (corps, tête sans visage), le visage est tracé par-dessus pour pouvoir
// cligner et suivre le pointeur. Accueil (avec ses phrases) et login (il
// ferme les yeux et se détourne pendant le mot de passe).
import { useCallback, useEffect, useId, useRef, useState } from 'react'
import type { CSSProperties, ReactNode } from 'react'
import { effetsCoupes } from './panneaux/monpc-effets'
import { PHRASES } from '../phrases-robot'
import { TEXTES_ROBOT, type HumeurRobot } from '../etat-robot'
import corps from '../assets/robot-corps.webp'
import tete from '../assets/robot-tete.webp'
import './robot.css'

// Lot 19-30 : visages des humeurs nouvelles (les autres gardent le visage du
// logo) et accessoires autour de lui. Seul ce qui sert est dans la page.
const OUVERT = (
  <>
    <g className="robot-yeux">
      <ellipse cx="590" cy="392" rx="34" ry="46" />
      <ellipse cx="826" cy="416" rx="34" ry="46" />
    </g>
    <path d="M684 478C700 488 722 490 736 483" />
  </>
)
const VISAGES: Partial<Record<HumeurRobot, ReactNode>> = {
  ecoute: OUVERT,
  reflechit: OUVERT,
  cherche: OUVERT,
  accord: (
    <>
      <g className="robot-yeux">
        <circle cx="590" cy="392" r="47" />
        <circle cx="826" cy="416" r="47" />
      </g>
      <circle cx="709" cy="486" r="13" style={{ fill: 'none' }} />
    </>
  ),
  reussi: (
    <>
      <path d="M527 416C546 326 640 326 652 422M776 442C794 356 870 364 873 458" />
      <path d="M664 456C690 466 730 470 756 466C746 520 676 516 664 456Z" style={{ fill: '#a9dfe8', strokeWidth: 8 }} />
    </>
  ),
  dort: <path d="M540 404L642 414M786 430L866 438M700 488L724 490" />,
}
const ACCESSOIRES: Partial<Record<HumeurRobot, ReactNode>> = {
  ecoute: (
    <g className="robot-ondes">
      <path d="M150 330C110 390 110 470 150 530" />
      <path d="M95 290C35 380 35 490 95 570" />
      <path d="M1120 380C1155 430 1155 490 1120 540" />
      <path d="M1175 340C1230 420 1230 510 1175 585" />
    </g>
  ),
  reflechit: (
    <g className="robot-points">
      <circle cx="985" cy="110" r="28" />
      <circle cx="1070" cy="75" r="28" />
      <circle cx="1155" cy="110" r="28" />
    </g>
  ),
  cherche: (
    <g className="robot-loupe">
      <circle cx="1070" cy="360" r="72" />
      <path d="M1124 414L1190 482" />
    </g>
  ),
  travaille: (
    <g className="robot-lignes">
      <rect x="905" y="700" width="150" height="20" rx="10" />
      <rect x="950" y="700" width="90" height="20" rx="10" />
      <rect x="890" y="700" width="120" height="20" rx="10" />
    </g>
  ),
  accord: (
    <g className="robot-badge">
      <path d="M1090 150L1190 186V290C1190 370 1140 410 1090 434C1040 410 990 370 990 290V186Z" />
      <path className="signe" d="M1060 262C1060 218 1124 216 1124 262C1124 294 1090 292 1090 326M1090 368V370" />
    </g>
  ),
  reussi: (
    <g className="robot-eclats">
      <path d="M240 120L190 60M160 250L90 230M400 20L385 -50" />
      <path d="M1090 110L1140 50M1160 240L1230 215M960 10L985 -55" />
    </g>
  ),
  note: (
    <g className="robot-fiche">
      <rect x="780" y="190" width="190" height="230" rx="20" />
      <path d="M820 260H930M820 310H930M820 360H890" />
    </g>
  ),
  dort: (
    <g className="robot-zz">
      <text x="930" y="130">z</text>
      <text x="1000" y="70">z</text>
    </g>
  ),
}

// Lot 19-32 : au repos il est immobile (rien à redessiner). `signe` change :
// il cligne et penche la tête une fois. `fixe` : ne suit pas le pointeur.
export default function Robot({ humeur = 'repos', surClic, signe, fixe = false }: {
  humeur?: HumeurRobot
  surClic?: () => void
  signe?: number
  fixe?: boolean
}) {
  const dessin = useRef<SVGSVGElement | null>(null)
  const lueur = `lueur${useId().replace(/[^\w-]/g, '')}`

  useEffect(() => {
    const svg = dessin.current
    if (!svg || signe === undefined || effetsCoupes()) return
    svg.querySelectorAll('.robot-oeil, .robot-yeux').forEach((oeil) => oeil.animate?.(
      [{ transform: 'none' }, { transform: 'scaleY(.08)' }, { transform: 'none' }], { duration: 240 }))
    if (humeur === 'repos') {
      svg.querySelector('.robot-tete')?.animate?.([
        { transform: 'none' }, { transform: 'rotate(-5deg)', offset: 0.35 },
        { transform: 'rotate(3deg)', offset: 0.7 }, { transform: 'none' },
      ], { duration: 1600, easing: 'ease-in-out' })
    }
    // Un geste par phrase, pas à chaque changement d'humeur.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signe])

  useEffect(() => {
    if (fixe) return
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
  }, [fixe])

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
      <defs>
        <radialGradient id={lueur}>
          <stop offset="0" stopColor="currentColor" />
          <stop offset="1" stopColor="currentColor" stopOpacity="0" />
        </radialGradient>
      </defs>
      <ellipse className="robot-ombre" cx="600" cy="1108" rx="330" ry="15" />
      <g className="robot-flotte">
        <image href={corps} width="1201" height="1090" />
        <ellipse className="robot-code" fill={`url(#${lueur})`} cx="993" cy="846" rx="130" ry="84" />
        <g className="robot-tete">
          <circle className="robot-antenne" fill={`url(#${lueur})`} cx="685" cy="41" r="86" />
          <image href={tete} width="1201" height="1090" />
          <g className="robot-regard">
            {VISAGES[humeur] ?? (
              <>
                <path className="robot-oeil" d="M533 412C552 340 634 340 646 418" />
                <path className="robot-oeil" d="M782 438C800 370 864 378 867 454" />
                <path className="robot-paupiere" d="M536 392L642 402M786 418L866 428" />
                <path className="robot-bouche" d="M672 464C692 496 738 498 746 474" />
              </>
            )}
          </g>
        </g>
      </g>
      {ACCESSOIRES[humeur]}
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

export function RobotAccueil({ humeur = 'repos', titre }: { humeur?: HumeurRobot; titre?: ReactNode }) {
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
  const phrase = TEXTES_ROBOT[humeur].phrase ?? PHRASES[file[0] ?? 0] ?? ''
  return (
    <div className="robot-accueil" ref={zone}>
      <Robot humeur={humeur} surClic={suivante} signe={file[0]} />
      <div className="robot-dit">
      {titre}
      <p className="robot-bulle" key={phrase} title="Clique sur le robot pour une autre phrase">
        {phrase.split(' ').map((mot, i) => (
          <span key={i} style={{ '--m': i } as CSSProperties}>{mot} </span>
        ))}
      </p>
      </div>
    </div>
  )
}

// Icônes et dessins des pages « Mon PC » et « Documents », faits pour MarexGen. Tout est
// décoratif (aria-hidden) : le texte à côté dit la même chose.
// `monpc-bouge` marque la pièce animée d'un dessin (monpc-effets.css).
import type { ReactNode } from 'react'

const CHEMINS: Record<string, string> = {
  bord: 'M4 4h7v8H4zM14 4h6v5h-6zM14 12h6v8h-6zM4 15h7v5H4z',
  faire: 'M10 6h10M10 12h10M10 18h10M3.5 6l1.5 1.5L7.5 5M3.5 12l1.5 1.5L7.5 11M3.5 18l1.5 1.5L7.5 17',
  verif: 'M10.5 4a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13M15.5 15.5 20 20',
  tout: 'M3 4h18v12H3zM12 16v4M8.5 20h7',
  suivi: 'M12 7.5V12l3 2M4.5 9.5a8 8 0 1 1-.3 4M4 5v4.5h4.5',
  sam: 'M4 5h16v11H11l-4 4v-4H4z',
  alertes: 'M18 9.5a6 6 0 1 0-12 0c0 6-2.5 7-2.5 7h17S18 15.5 18 9.5M10.3 20a2 2 0 0 0 3.4 0',
  securite: 'M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z',
  maj: 'M12 4v10M8 10.5l4 4 4-4M5 19h14',
  applis: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
  disque: 'M5 6c0-2 14-2 14 0v12c0 2-14 2-14 0zM5 6c0 2 14 2 14 0M5 12c0 2 14 2 14 0',
  batterie: 'M3 8h15v8H3zM21 11v2M6 11v2M9.5 11v2',
  plantages: 'M12 4l9 16H3zM12 10v4M12 17v.1',
  place: 'M11 4a8.5 8.5 0 1 0 9 9h-9zM15 3.5a8.5 8.5 0 0 1 5.5 5.5H15z',
  reseau: 'M3 9.5a13 13 0 0 1 18 0M6 13a8.5 8.5 0 0 1 12 0M9 16.3a4.3 4.3 0 0 1 6 0M12 19.5v.1',
  imprimantes: 'M7 9V4h10v5M7 17H4V9h16v8h-3M7 14h10v6H7z',
  appareils: 'M12 3a5 5 0 0 1 5 5v8a5 5 0 0 1-10 0V8a5 5 0 0 1 5-5M12 7v3',
  semaine: 'M4 6h16v14H4zM4 10.5h16M8 3.5v4M16 3.5v4',
  reparations: 'M4 12a8 8 0 0 1 14-5.3M18.5 3v4h-4M20 12a8 8 0 0 1-14 5.3M5.5 21v-4h4',
  outil: 'M14.5 6.5a4 4 0 0 1 5.2-1.2l-2.6 2.6 2 2 2.6-2.6a4 4 0 0 1-5.4 4.9L9 19.5a2.1 2.1 0 0 1-3-3l7.3-7.3a4 4 0 0 1 1.2-2.7',
  fermer: 'M6 6l12 12M18 6 6 18',
  bas: 'M6 9.5l6 6 6-6',
  idee: 'M9 18h6M10 21h4M12 3a6 6 0 0 1 4 10.5c-.7.7-1 1.3-1 2.5H9c0-1.2-.3-1.8-1-2.5A6 6 0 0 1 12 3',
  ok: 'M5.5 12.5l4 4L18.5 8',
  attention: 'M12 5v8.5M12 18v.1',
  question: 'M9 9a3 3 0 1 1 4.4 2.6c-.9.5-1.4 1-1.4 2.2M12 17.6v.1',
  nouveau: 'M12 5v14M5 12h14',
  documents: 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6',
  brouillons: 'M4 20l1-4L16 5l3 3L8 19zM14 7l3 3',
  contrats: 'M6 3h12v18H6zM9 7h6M9 11h6M9 16.5c1.5-2 2.5-2 2.5 0s1.5 1 3.5-.5',
  annee: 'M4 20V4M4 20h16M8 16v-4M12 16V8M16 16v-6',
  // Lot 18-9 : étiquette de prix, trait simple.
  prix: 'M3.5 12.5V4A.5.5 0 0 1 4 3.5h8.5L21 12l-8.5 8.5zM7.5 7.5h.1',
  tableur: 'M4 5h16v14H4zM4 10h16M4 14.5h16M10 5v14',
  modeles: 'M4 4h16v5H4zM4 13h7v7H4zM15 13h5v7h-5z',
  signature: 'M4 16c3-8 6-10 6-6s-3 7-1 7 4-5 5-3 1 2 5 1M4 20h16',
  notes: 'M5 3h14v12l-6 6H5zM13 21v-6h6M8.5 8h7M8.5 12h4',
  contexte: 'M4 5h16M4 12h16M4 19h10',
  corpus: 'M4 19.5A2.5 2.5 0 0 1 6.5 17H20V4H6.5A2.5 2.5 0 0 0 4 6.5zM4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5',
  filtre: 'M4 6h16M7 12h10M10 18h4',
  monde: 'M12 3.5a8.5 8.5 0 1 1 0 17 8.5 8.5 0 0 1 0-17M3.5 12h17M12 3.5c5 5 5 12 0 17M12 3.5c-5 5-5 12 0 17',
}

export function Icone({ nom, taille = 20, gras = 1.7 }: { nom: string; taille?: number; gras?: number }) {
  return (
    <svg
      className={`monpc-ic monpc-ic-${nom}`} width={taille} height={taille} viewBox="0 0 24 24"
      fill="none" stroke="currentColor" strokeWidth={gras} strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true"
    >
      <path pathLength={1} d={CHEMINS[nom] ?? CHEMINS.question} />
    </svg>
  )
}

export function IconeTrois() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <circle cx="12" cy="5" r="2" />
      <circle cx="12" cy="12" r="2" />
      <circle cx="12" cy="19" r="2" />
    </svg>
  )
}

const SIGNES: Record<string, string> = {
  rouge: 'attention', orange: 'attention', vert: 'ok', info: 'idee',
}

// Icône dans un rond clair, ou signe d'état dans un rond plein.
export function Rond({ nom, niveau = 'vert' }: { nom: string; niveau?: string }) {
  return <span className={`monpc-ico monpc-n-${niveau}`}><Icone nom={nom} /></span>
}

export function RondEtat({ niveau }: { niveau: string }) {
  return (
    <span className={`monpc-ico monpc-rond-etat monpc-n-${niveau}`}>
      <span><Icone nom={SIGNES[niveau] ?? 'question'} taille={16} gras={2.6} /></span>
    </span>
  )
}

export function Fond() {
  return <div className="monpc-fond" aria-hidden="true"><i /><i /><i /></div>
}

export function Ondes() {
  return <span className="monpc-ondes" aria-hidden="true" />
}

const D1 = 'var(--mp-d1)'
const D2 = 'var(--mp-d2)'
const D3 = 'var(--mp-d3)'
const D4 = 'var(--mp-d4)'

function Trait({ d, c = '#fff', l = 5, ferme }: { d: string; c?: string; l?: number; ferme?: boolean }) {
  return (
    <path d={d} fill="none" stroke={c} strokeWidth={l} strokeLinecap="round"
      strokeLinejoin="round" pathLength={ferme ? 1 : undefined} />
  )
}

function Boite({ x, y, w, h, r, c }: { x: number; y: number; w: number; h: number; r: number; c: string }) {
  return <rect x={x} y={y} width={w} height={h} rx={r} fill={c} />
}

function Bouge({ rang = 0, children }: { rang?: number; children: ReactNode }) {
  return <g className={`monpc-bouge${rang ? ` monpc-rang-${rang}` : ''}`}>{children}</g>
}

const DESSINS: Record<string, (pourcent?: number) => ReactNode> = {
  verif: () => (
    <>
      <Boite x={22} y={18} w={76} h={50} r={6} c={D2} />
      <Boite x={28} y={24} w={64} h={38} r={2} c={D3} />
      <Bouge>
        <circle cx="57" cy="41" r="11" fill="none" stroke={D1} strokeWidth="5" />
        <Trait d="M65 49l8 8" c={D2} l={6} />
      </Bouge>
      <path d="M12 70h96c0 5-3 8-8 8H20c-5 0-8-3-8-8z" fill={D4} />
    </>
  ),
  securite: () => (
    <>
      <path d="M60 12l30 11v22c0 21-13 33-30 41-17-8-30-20-30-41V23z" fill={D1} />
      <path d="M60 12v74c-17-8-30-20-30-41V23z" fill={D2} />
      <Bouge><Trait ferme d="M47 49l10 10 18-20" /></Bouge>
    </>
  ),
  maj: () => (
    <>
      <Boite x={24} y={16} w={72} h={62} r={8} c={D1} />
      <path d="M24 32V24a8 8 0 0 1 8-8h56a8 8 0 0 1 8 8v8z" fill={D2} />
      <Bouge><Trait d="M60 40v24M50 55l10 10 10-10" /></Bouge>
    </>
  ),
  applis: () => (
    <>
      <Boite x={28} y={14} w={30} h={30} r={7} c={D2} />
      <Boite x={63} y={14} w={30} h={30} r={7} c={D1} />
      <Boite x={28} y={49} w={30} h={30} r={7} c={D1} />
      <Boite x={63} y={49} w={30} h={30} r={7} c={D2} />
      <Bouge><Trait d="M78 72V57M71 63l7-7 7 7" l={4} /></Bouge>
    </>
  ),
  disque: () => (
    <>
      <path d="M30 26v44c0 16 60 16 60 0V26z" fill={D1} />
      <ellipse cx="60" cy="26" rx="30" ry="12" fill={D2} />
      <ellipse cx="60" cy="26" rx="10" ry="4" fill={D3} />
      <Bouge><Trait d="M31 48c4 13 54 13 58 0" l={3} /></Bouge>
    </>
  ),
  batterie: (pourcent) => (
    <>
      <Boite x={16} y={28} w={80} h={42} r={9} c={D2} />
      <Boite x={97} y={41} w={8} h={16} r={3} c={D2} />
      <Boite x={22} y={34} w={68} h={30} r={4} c={D3} />
      {pourcent ? (
        <Bouge><Boite x={25} y={37} w={Math.round((62 * Math.min(100, Math.max(0, pourcent))) / 100)} h={24} r={3} c={D1} /></Bouge>
      ) : null}
    </>
  ),
  plantages: () => (
    <>
      <Boite x={20} y={14} w={80} h={54} r={7} c={D2} />
      <Boite x={26} y={20} w={68} h={42} r={3} c={D3} />
      <Boite x={52} y={68} w={16} h={10} r={0} c={D4} />
      <Boite x={40} y={77} w={40} h={6} r={3} c={D4} />
      <Bouge><path d="M64 23 47 44h11l-4 15 19-22H61z" fill={D1} /></Bouge>
    </>
  ),
  place: () => (
    <>
      <circle cx="58" cy="50" r="33" fill={D1} />
      <Bouge><path d="M58 50V17a33 33 0 0 1 31 44z" fill={D2} /></Bouge>
      <path d="M58 50l31 11a33 33 0 0 1-14 17z" fill={D3} />
    </>
  ),
  reseau: () => (
    <>
      <Bouge rang={3}><Trait d="M24 42a52 52 0 0 1 72 0" c={D2} l={8} /></Bouge>
      <Bouge rang={2}><Trait d="M37 56a33 33 0 0 1 46 0" c={D1} l={8} /></Bouge>
      <Bouge rang={1}><Trait d="M49 69a16 16 0 0 1 22 0" c={D2} l={8} /></Bouge>
      <circle cx="60" cy="82" r="5.5" fill={D1} />
    </>
  ),
  imprimantes: () => (
    <>
      <Boite x={38} y={10} w={44} h={34} r={3} c={D3} />
      <Boite x={20} y={34} w={80} h={34} r={8} c={D1} />
      <Boite x={28} y={42} w={10} h={5} r={2} c={D3} />
      <Boite x={32} y={54} w={56} h={6} r={3} c={D2} />
      <Bouge>
        <Boite x={38} y={57} w={44} h={30} r={2} c={D3} />
        <Trait d="M45 67h30M45 76h20" c={D4} l={3} />
      </Bouge>
    </>
  ),
  appareils: () => (
    <>
      <Trait d="M60 22c0-14 22-4 22-16" c={D4} l={4} />
      <Boite x={42} y={20} w={36} h={62} r={18} c={D1} />
      <path d="M60 20a18 18 0 0 1 18 18v8H60z" fill={D2} />
      <Bouge><Boite x={57} y={30} w={6} h={14} r={3} c={D3} /></Bouge>
    </>
  ),
  semaine: () => (
    <>
      <Boite x={24} y={18} w={72} h={64} r={8} c={D3} />
      <path d="M24 38V26a8 8 0 0 1 8-8h56a8 8 0 0 1 8 8v12z" fill={D2} />
      {[34, 50, 66, 80].map((x, i) => <Boite key={x} x={x} y={46} w={9} h={9} r={2} c={i === 2 ? D2 : D1} />)}
      {[34, 50, 66].map((x) => <Boite key={x} x={x} y={62} w={9} h={9} r={2} c={D1} />)}
      <Trait d="M42 12v12M78 12v12" c={D4} />
    </>
  ),
  sam: () => (
    <>
      <path d="M22 20h62a8 8 0 0 1 8 8v28a8 8 0 0 1-8 8H50L34 78V64H22a8 8 0 0 1-8-8V28a8 8 0 0 1 8-8z" fill={D1} />
      <path d="M62 46h38a7 7 0 0 1 7 7v20a7 7 0 0 1-7 7v10L88 80H62a7 7 0 0 1-7-7V53a7 7 0 0 1 7-7z" fill={D2} />
      <Bouge rang={1}><Trait d="M28 35h36M28 47h18" l={4} /></Bouge>
      <Bouge rang={2}><Trait d="M66 59h30M66 69h18" l={4} /></Bouge>
    </>
  ),
  coffre: () => (
    <>
      <Bouge><Trait d="M44 44V32a16 16 0 0 1 32 0v12" c={D4} l={7} /></Bouge>
      <Boite x={32} y={42} w={56} h={42} r={8} c={D2} />
      <circle cx="60" cy="60" r="6" fill={D3} />
      <Trait d="M60 62v9" c={D3} />
    </>
  ),
}

export function Dessin({ nom, fondu = true, niveau, pourcent }: {
  nom: string
  fondu?: boolean // deux ronds clairs derrière
  niveau?: string // petit signe d'état en bas à droite
  pourcent?: number // batterie seulement
}) {
  return (
    <svg className={`monpc-dessin monpc-d-${nom}`} viewBox="0 0 120 96" aria-hidden="true">
      {fondu && (
        <>
          <circle cx="46" cy="52" r="38" fill="var(--mp-rond)" />
          <circle cx="82" cy="36" r="24" fill="var(--mp-rond)" />
        </>
      )}
      {(DESSINS[nom] ?? DESSINS.verif)?.(pourcent)}
      {niveau && (
        <>
          <circle className={`monpc-signe monpc-n-${niveau}`} cx="100" cy="78" r="12" strokeWidth="2" />
          <g transform="translate(91 69) scale(.75)">
            <Trait d={CHEMINS[SIGNES[niveau] ?? 'question'] ?? ''} l={3} />
          </g>
        </>
      )}
    </svg>
  )
}

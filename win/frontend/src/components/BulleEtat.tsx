// Lot 19-40b : l'état du PC en une forme lumineuse, nette d'un côté, floue de
// l'autre, avec un écran blanc en relief. Accueil et Mon PC. Le flou et le
// dégradé sont dessinés une fois ; seules des couches déjà prêtes bougent.
import { useId } from 'react'
import './bulle-etat.css'

const SIGNES: Record<string, string> = {
  vert: 'M43 46 55 58 79 32',
  orange: 'M60 26V48M60 62V62.1',
  rouge: 'M60 26V48M60 62V62.1',
  inconnu: 'M42 46V46.1M60 46V46.1M78 46V46.1',
}

function Forme({ id }: { id: string }) {
  return (
    <svg viewBox="0 0 260 250">
      <defs>
        <linearGradient id={id} gradientUnits="userSpaceOnUse" x1="130" y1="25" x2="130" y2="217">
          <stop offset="0" className="bulle-a" />
          <stop offset=".55" className="bulle-b" />
          <stop offset="1" className="bulle-c" />
        </linearGradient>
      </defs>
      <path fill={`url(#${id})`} stroke={`url(#${id})`} strokeWidth="44" strokeLinejoin="round"
        d="M130 47 191 76 206 142 164 195 96 195 54 142 69 76Z" />
    </svg>
  )
}

export default function BulleEtat({ niveau }: { niveau: string }) {
  const id = `bulle${useId().replace(/\W/g, '')}` // sûr dans url(#…)
  const connu = SIGNES[niveau] ? niveau : 'inconnu'
  return (
    <div className={`bulle-etat ${connu}`} aria-hidden="true">
      <div className="bulle-flou"><Forme id={`${id}f`} /></div>
      <div className="bulle-nette"><div><Forme id={`${id}n`} /></div></div>
      <svg className="bulle-ecran" viewBox="0 0 120 110">
        <defs>
          <linearGradient id={`${id}e`} x1="0" y1="0" x2="0" y2="1">
            <stop offset=".25" stopColor="#fff" />
            <stop offset="1" className="bulle-p" />
          </linearGradient>
        </defs>
        <path fill={`url(#${id}e)`} d="M16 8h88a10 10 0 0 1 10 10v54a10 10 0 0 1-10 10H73v10h12a5 5 0 0 1 0 10H35a5 5 0 0 1 0-10h12V82H16A10 10 0 0 1 6 72V18A10 10 0 0 1 16 8Z" />
        <path className="bulle-signe" d={SIGNES[connu]} />
      </svg>
    </div>
  )
}

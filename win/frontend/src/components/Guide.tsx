// SAM tient la souris : le robot de l'accueil, sa bulle qui dit ce qu'il fait,
// la saisie et Stop. Seule chose affichée en mode « guide » (petite fenêtre
// toujours devant) ; Chat reste monté dessous.
import { useRef, useState } from 'react'
import Robot from './Robot'
import type { DemandeAutorisation } from './VoletAutorisation'
import { app } from '../wails'
import './guide.css'

export interface EtatSouris { actif: boolean; etape: string; fenetre: string }

// Forme exacte d'une commande souris soumise à accord. Tout autre code rend
// null : l'appelant montre alors le code entier, jamais une phrase trompeuse.
const FORME = /^\s*import [\w, ]+\n+\w+ = r?["'][^"'\n]*pc\.py["']\n+(?:\w+ = )?subprocess\.run\(\[sys\.executable, \w+, ["']souris["'], ["'](demarrer|valider)["'], ("[^"\\\n]*"|'[^'\\\n]*')(?:, ("[^"\\\n]*"|'[^'\\\n]*'))?\](?:, \w+=(?:True|\d+|["'][\w-]+["']))*\)\n*(?:print\([\w. ()]+\))?\s*$/

export function phraseSouris(code: string): string | null {
  const m = FORME.exec(code)
  if (!m) return null
  const nom = m[2]!.slice(1, -1)
  const suite = m[3]?.slice(1, -1)
  if (m[1] === 'valider') return `Je clique sur « ${nom} » ?`
  return suite ? `Je prends ta souris dans « ${nom} » (3 minutes au plus) pour : ${suite}` : null
}

export default function Guide({ etat, enTour, autorisation, surReponse }: {
  etat: EtatSouris | null
  enTour: boolean
  autorisation: DemandeAutorisation | null
  surReponse: (autoriser: boolean, session: boolean, elever: boolean) => void
}) {
  const [texte, setTexte] = useState('')
  const saisie = useRef<HTMLInputElement | null>(null)
  const question = autorisation ? phraseSouris(autorisation.code) : null
  const actif = etat?.actif ?? false
  const phrase = question ?? (autorisation ? 'J’ai besoin de ton accord.' : etat?.etape || 'Je regarde l’écran')
  const envoyer = () => {
    const propre = texte.trim()
    if (!propre) return
    void app.SourisMessage(propre)
    setTexte('')
    saisie.current?.blur()
  }
  return (
    <div className="guide">
      <div className="guide-haut">
        <Robot humeur={actif && !autorisation ? 'travaille' : 'repos'} />
        <p className="robot-bulle" key={phrase} role="status">{phrase}</p>
      </div>
      {autorisation ? (
        <div className="guide-bas">
          {question ? (
            <button type="button" className="guide-oui" onClick={() => surReponse(true, false, false)}>Autoriser</button>
          ) : (
            <button type="button" className="guide-oui" onClick={() => void app.DefinirMode('compact')}>Voir la demande</button>
          )}
          <button type="button" autoFocus onClick={() => surReponse(false, false, false)}>Refuser</button>
        </div>
      ) : (
        <form className="guide-bas" onSubmit={(e) => { e.preventDefault(); envoyer() }}>
          <input
            ref={saisie}
            value={texte}
            aria-label="Écrire à SAM"
            placeholder={actif ? 'Écrire à SAM (il attend)…' : 'Écrire à SAM…'}
            onChange={(e) => setTexte(e.target.value)}
            onFocus={() => void app.SourisPause(true)}
            onBlur={() => void app.SourisPause(false)}
            onKeyDown={(e) => { if (e.key === 'Escape') { setTexte(''); e.currentTarget.blur() } }}
          />
          {texte.trim() && <button type="submit" className="guide-oui">Envoyer</button>}
          {actif || enTour ? (
            <button type="button" className="guide-stop" onClick={() => void app.SourisStop()}>Stop</button>
          ) : (
            <button type="button" onClick={() => void app.DefinirMode('complet')}>Ouvrir</button>
          )}
        </form>
      )}
    </div>
  )
}

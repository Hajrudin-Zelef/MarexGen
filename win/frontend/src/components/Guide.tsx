// SAM tient la souris : le robot de l'accueil, sa bulle qui dit ce qu'il fait,
// la saisie et Stop. Seule chose affichée en mode « guide » (petite fenêtre
// toujours devant) ; Chat reste monté dessous.
import { useRef, useState } from 'react'
import Robot from './Robot'
import type { DemandeAutorisation } from './VoletAutorisation'
import { app } from '../wails'
import './guide.css'

export interface EtatSouris { actif: boolean; etape: string; fenetre: string }

export default function Guide({ etat, enTour, autorisation, surReponse }: {
  etat: EtatSouris | null
  enTour: boolean
  autorisation: DemandeAutorisation | null
  surReponse: (autoriser: boolean, session: boolean, elever: boolean, reporter?: boolean) => void
}) {
  const [texte, setTexte] = useState('')
  const saisie = useRef<HTMLInputElement | null>(null)
  const question = autorisation?.phrase ?? null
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
        <div className="robot-bulle" key={phrase} role="status">
          {phrase}
        </div>
      </div>
      {autorisation ? (
        <div className="guide-bas">
          <button type="button" className="guide-oui" onClick={() => surReponse(true, false, false)}>Autoriser</button>
          <button type="button" onClick={() => surReponse(false, false, false, true)}>Plus tard</button>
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

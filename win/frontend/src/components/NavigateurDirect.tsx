// Lot 14c : navigateur de SAM en direct dans le chat. Vue seulement :
// l'image (data URL en mémoire) ne fait rien au clic ; Agrandir ouvre un plein
// panneau, Masquer arrête la capture pour ce tour ; en compact/mini, une seule
// ligne « En direct — domaine » ouvre l'image au clic.
import { useEffect, useState } from 'react'

export interface DirectEtat {
  etat: 'actif' | 'pause'
  titre: string
  domaine: string
  image: string
  message?: string
}

interface NavigateurDirectProps {
  direct: DirectEtat
  compact?: boolean
  // Une question attend une réponse (volet d'autorisation, suite, mot de
  // passe) : le plein panneau se ferme, sinon il la cacherait.
  questionEnAttente?: boolean
  surMasquer?: () => void
}

export default function NavigateurDirect({ direct, compact = false, questionEnAttente = false, surMasquer }: NavigateurDirectProps) {
  const [agrandi, setAgrandi] = useState(false)
  useEffect(() => {
    if (questionEnAttente) setAgrandi(false)
  }, [questionEnAttente])
  useEffect(() => {
    if (!agrandi) return
    const surTouche = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setAgrandi(false)
    }
    window.addEventListener('keydown', surTouche)
    return () => window.removeEventListener('keydown', surTouche)
  }, [agrandi])
  const message = direct.message || 'Pause : à toi de jouer dans Chrome'

  if (direct.etat === 'pause') {
    if (compact) {
      return (
        <div className="navigateur-direct navigateur-direct-compact">
          <span className="direct-ligne-compacte direct-pause-ligne">En direct — {message}</span>
        </div>
      )
    }
    return (
      <div className="navigateur-direct navigateur-direct-pause" role="status">
        <div className="direct-entete">
          <span className="direct-point" aria-hidden="true" />
          <span className="direct-titre">En direct</span>
          {direct.domaine && <span className="direct-domaine">{direct.domaine}</span>}
        </div>
        <div className="direct-pause-message">{message}</div>
      </div>
    )
  }

  const plein = agrandi && !questionEnAttente && (
    <div className="direct-plein" role="dialog" aria-label="Navigateur en direct">
      <div className="direct-plein-entete">
        <span className="direct-point" aria-hidden="true" />
        <span className="direct-titre">En direct</span>
        {direct.titre && <span className="direct-titre-page">{direct.titre}</span>}
        {direct.domaine && <span className="direct-domaine">{direct.domaine}</span>}
        <button type="button" onClick={() => setAgrandi(false)}>
          Fermer
        </button>
      </div>
      {direct.image && (
        <img className="direct-image-pleine" src={direct.image} alt={direct.titre || direct.domaine} draggable={false} />
      )}
    </div>
  )

  if (compact) {
    return (
      <div className="navigateur-direct navigateur-direct-compact">
        <button type="button" className="direct-ligne-compacte" onClick={() => setAgrandi(true)}>
          En direct — {direct.domaine}
        </button>
        {plein}
      </div>
    )
  }

  return (
    <div className="navigateur-direct">
      <div className="direct-entete">
        <span className="direct-point" aria-hidden="true" />
        <span className="direct-titre">En direct</span>
        {direct.titre && <span className="direct-titre-page">{direct.titre}</span>}
        {direct.domaine && <span className="direct-domaine">{direct.domaine}</span>}
        <div className="direct-actions">
          <button type="button" onClick={() => setAgrandi(true)}>
            Agrandir
          </button>
          {surMasquer && (
            <button type="button" onClick={surMasquer}>
              Masquer
            </button>
          )}
        </div>
      </div>
      <div className="direct-image-cadre">
        {direct.image ? (
          <img className="direct-image" src={direct.image} alt={direct.titre || direct.domaine} draggable={false} />
        ) : (
          <div className="direct-chargement" role="status">
            Chargement de la page…
            <span className="direct-chargement-points" aria-hidden="true" />
          </div>
        )}
      </div>
      {plein}
    </div>
  )
}

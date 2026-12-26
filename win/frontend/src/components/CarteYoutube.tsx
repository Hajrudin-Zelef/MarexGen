// Lot 14k : carte YouTube. L'iframe n'est créée qu'à l'écran (IntersectionObserver)
// et au clic ou après un tour qui vient de finir avec "lire":true ; jamais à la
// réouverture d'une session. La page locale /youtube/<id> (serveur média Go)
// fournit le Referer attendu par YouTube et une CSP limitée à ce cadre.
import { useCallback, useEffect, useRef, useState } from 'react'
import { app } from '../wails'
import { enregistrerPilote, estRefusContenu, jouerYoutube, retirerYoutube } from '../media'
import type { CarteYoutubeInfo } from '../pieces'

interface CarteYoutubeProps {
  info: CarteYoutubeInfo
  autoLire?: boolean
  compact?: boolean
}

export default function CarteYoutube({ info, autoLire = false, compact = false }: CarteYoutubeProps) {
  const [actif, setActif] = useState(false)
  const [url, setUrl] = useState<string | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [visible, setVisible] = useState(() => typeof IntersectionObserver === 'undefined')
  const [ferme, setFerme] = useState(false)
  const zoneRef = useRef<HTMLDivElement>(null)
  const autoTente = useRef(false)
  const cadreRef = useRef<HTMLIFrameElement>(null)
  const { id, titre, lire } = info

  useEffect(() => {
    if (visible) return
    if (typeof IntersectionObserver === 'undefined') {
      setVisible(true)
      return
    }
    const obs = new IntersectionObserver((entrees) => {
      if (entrees.some((e) => e.isIntersecting)) setVisible(true)
    })
    if (zoneRef.current) obs.observe(zoneRef.current)
    return () => obs.disconnect()
  }, [visible])

  const demarrer = useCallback(() => {
    setErreur(null)
    if (url) {
      setActif(true)
      return
    }
    Promise.resolve()
      .then(() => app.YoutubeUrl(id, titre || ''))
      .then((r) => {
        if (r?.erreur || !r?.valeur) {
          setErreur(r?.erreur || 'Lecteur YouTube indisponible')
          return
        }
        setUrl(r.valeur)
        setActif(true)
      })
      .catch(() => setErreur('Lecteur YouTube indisponible'))
  }, [id, titre, url])

  useEffect(() => {
    if (!visible || !autoLire || !lire || autoTente.current) return
    autoTente.current = true
    demarrer()
  }, [visible, autoLire, lire, demarrer])

  useEffect(() => {
    if (!actif || !url) return
    const stop = () => setActif(false)
    jouerYoutube(stop)
    return () => retirerYoutube(stop)
  }, [actif, url])

  // Commandes « pause », « reprends »… : la page locale les relaie au lecteur
  // YouTube, qui annonce son état. Pause sans réponse : le lecteur est retiré,
  // pour que la vidéo s'arrête dans tous les cas.
  useEffect(() => {
    if (!actif || !url) return
    const origine = new URL(url).origin
    let etat = -1
    let garde: number | undefined
    const recevoir = (e: MessageEvent) => {
      if (e.origin !== origine || !cadreRef.current || e.source !== cadreRef.current.contentWindow) return
      const recu = (e.data as { marexgenYoutube?: unknown } | null)?.marexgenYoutube
      if (typeof recu !== 'number') return
      etat = recu
      if (etat === 2 || etat === 0) window.clearTimeout(garde)
    }
    window.addEventListener('message', recevoir)
    const retirer = enregistrerPilote({
      agir: (action) => {
        window.clearTimeout(garde)
        if (action === 'fermer') {
          setActif(false)
          setFerme(true)
          return
        }
        cadreRef.current?.contentWindow?.postMessage({ marexgenCommande: action }, origine)
        if (action === 'pause' && etat !== 2 && etat !== 0) {
          garde = window.setTimeout(() => setActif(false), 1200)
        }
      },
    })
    return () => {
      window.clearTimeout(garde)
      window.removeEventListener('message', recevoir)
      retirer()
    }
  }, [actif, url])

  if (!id || !/^[A-Za-z0-9_-]{11}$/.test(id)) return null

  if (estRefusContenu(erreur)) {
    return <div className="lecteur-media lecteur-erreur"><span role="status">{erreur}</span></div>
  }
  if (ferme) {
    return (
      <div className="lecteur-ferme">
        <span className="lecteur-nom">{titre || 'Vidéo YouTube'}</span>
        <button type="button" className="fichier-action" onClick={() => setFerme(false)}>Afficher</button>
      </div>
    )
  }

  return (
    <div ref={zoneRef} className={`youtube-carte${compact ? ' compact' : ''}`}>
      {actif && url ? (
        <div className="youtube-cadre">
          <iframe
            ref={cadreRef}
            className="youtube-iframe"
            src={url}
            title={titre || 'Lecteur YouTube'}
            allow="autoplay; fullscreen; encrypted-media; picture-in-picture; local-network-access"
            allowFullScreen
            referrerPolicy="strict-origin-when-cross-origin"
          />
        </div>
      ) : (
        <div className="youtube-gris">
          <span className="youtube-titre">{titre || 'Vidéo YouTube'}</span>
          <button type="button" className="youtube-lire" onClick={demarrer}>
            Lire
          </button>
        </div>
      )}
      {erreur && <span className="youtube-erreur" role="status">{erreur}</span>}
      <div className="youtube-actions">
        <button
          type="button"
          className="fichier-action"
          onClick={() => void app.OuvrirLien(`https://www.youtube.com/watch?v=${id}`)}
        >
          Ouvrir sur YouTube
        </button>
        <button
          type="button"
          className="fichier-action"
          onClick={() => {
            setActif(false)
            setFerme(true)
          }}
        >
          Fermer
        </button>
      </div>
    </div>
  )
}

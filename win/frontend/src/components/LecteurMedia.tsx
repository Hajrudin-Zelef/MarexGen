// Lot 14k : lecteur audio/vidéo dans le chat et l'aperçu. Le fichier reste
// servi par le serveur média local (jeton Go, Range) : jamais chargé en
// mémoire. Un seul média joue à la fois ; la lecture automatique n'a lieu que
// si la carte porte "lire":true et que le tour vient de finir dans cette
// fenêtre (autoLire calculé par Chat/Conversation).
import { useCallback, useEffect, useRef, useState, type RefObject } from 'react'
import { app } from '../wails'
import { estRefusContenu, estVlcDirect, genreMedia, enregistrerMedia, jouerMedia, oublierMedia } from '../media'
import { formaterTaille } from './FichierCarte'
import type { Fichier } from '../pieces'

interface LecteurMediaProps {
  fichier: Fichier
  lire?: boolean
  autoLire?: boolean
  vlcDispo?: boolean
  compact?: boolean
  dansApercu?: boolean
  surOuvrirAvec?: (f: Fichier) => void
  surAfficherDossier?: (f: Fichier) => void
}

function formatTemps(secondes: number): string {
  if (!Number.isFinite(secondes) || secondes < 0) return '0:00'
  const s = Math.floor(secondes)
  const m = Math.floor(s / 60)
  return `${m}:${String(s % 60).padStart(2, '0')}`
}

export default function LecteurMedia({
  fichier,
  lire = false,
  autoLire = false,
  vlcDispo = false,
  compact = false,
  dansApercu = false,
  surOuvrirAvec,
}: LecteurMediaProps) {
  const genre = genreMedia(fichier.nom)
  const vlcDirect = estVlcDirect(fichier.nom)
  const [url, setUrl] = useState<string | null>(null)
  const [erreurUrl, setErreurUrl] = useState<string | null>(null)
  const [echec, setEchec] = useState(false)
  const [joue, setJoue] = useState(false)
  const [position, setPosition] = useState(0)
  const [duree, setDuree] = useState(0)
  const [volume, setVolume] = useState(1)
  const [ferme, setFerme] = useState(false)
  const [avis, setAvis] = useState<string | null>(null)
  const mediaRef = useRef<HTMLVideoElement | HTMLAudioElement | null>(null)
  const demarreAuto = useRef(false)

  useEffect(() => {
    setEchec(false)
    setUrl(null)
    setErreurUrl(null)
    demarreAuto.current = false
    if (!fichier.id || !genre || vlcDirect) return
    let vivant = true
    Promise.resolve()
      .then(() => app.MediaUrl(fichier.id as string))
      .then((r) => {
        if (!vivant) return
        if (r?.erreur || !r?.valeur) setErreurUrl(r?.erreur || 'Média indisponible')
        else setUrl(r.valeur)
      })
      .catch(() => {
        if (vivant) setErreurUrl('Média indisponible')
      })
    return () => {
      vivant = false
    }
  }, [fichier.id, genre, vlcDirect])

  const el = mediaRef.current
  useEffect(() => {
    const cible = mediaRef.current
    if (!cible) return
    enregistrerMedia(cible)
    return () => oublierMedia(cible)
  }, [url, echec, vlcDirect, genre, ferme])

  // Lecture automatique : une seule tentative, seulement après un tour fini.
  useEffect(() => {
    if (!url || !autoLire || !lire || echec || demarreAuto.current) return
    const cible = mediaRef.current
    if (!cible) return
    demarreAuto.current = true
    try {
      const p = cible.play()
      if (p && typeof p.catch === 'function') p.catch(() => undefined)
    } catch {
      /* WebView2 peut refuser : l'utilisateur clique */
    }
  }, [url, autoLire, lire, echec])

  useEffect(() => {
    if (el) el.volume = volume
  }, [el, volume])

  const basculer = useCallback(() => {
    const cible = mediaRef.current
    if (!cible) return
    if (cible.paused) {
      try {
        const p = cible.play()
        if (p && typeof p.catch === 'function') p.catch(() => undefined)
      } catch {
        /* refus */
      }
    } else {
      cible.pause()
    }
  }, [])

  const lireDansVlc = () => {
    if (!fichier.id) return
    setAvis(null)
    Promise.resolve()
      .then(() => app.LireDansVlc(fichier.id as string))
      .then((r) => {
        if (estRefusContenu(r?.erreur)) setErreurUrl(r.erreur as string)
        else if (r?.erreur) setAvis(r.erreur)
      })
      .catch(() => setAvis('VLC indisponible'))
  }

  const telecharger = () => {
    if (!fichier.id) return
    setAvis(null)
    Promise.resolve()
      .then(() => app.TelechargerFichier(fichier.id as string))
      .then((r) => {
        if (r?.erreur) setAvis(r.erreur)
      })
      .catch(() => setAvis('Téléchargement impossible'))
  }

  if (!fichier.id || fichier.erreur) {
    return (
      <div className="lecteur-media lecteur-erreur">
        <span className="lecteur-nom">{fichier.nom}</span>
        <span>{fichier.erreur || 'Fichier introuvable'}</span>
      </div>
    )
  }

  if (estRefusContenu(erreurUrl)) {
    return (
      <div className="lecteur-media lecteur-erreur">
        <span role="status">{erreurUrl}</span>
      </div>
    )
  }

  if (ferme) {
    return (
      <div className="lecteur-ferme">
        <span className="lecteur-nom">{fichier.nom}</span>
        <button type="button" className="fichier-action" onClick={() => setFerme(false)}>
          Afficher
        </button>
      </div>
    )
  }

  const actions = (
    <div className="lecteur-actions">
      {vlcDispo && (
        <button type="button" className="fichier-action" onClick={lireDansVlc}>
          Lire dans VLC
        </button>
      )}
      {!fichier.executable && (
        <button
          type="button"
          className="fichier-action"
          onClick={(e) => {
            e.stopPropagation()
            surOuvrirAvec?.(fichier)
          }}
        >
          Ouvrir avec
        </button>
      )}
      <button
        type="button"
        className="fichier-action"
        onClick={(e) => {
          e.stopPropagation()
          telecharger()
        }}
      >
        Télécharger
      </button>
      {!dansApercu && (
        <button
          type="button"
          className="fichier-action"
          onClick={() => {
            setJoue(false)
            setPosition(0)
            setFerme(true)
          }}
        >
          Fermer
        </button>
      )}
      {avis && <span className="lecteur-avis" role="status">{avis}</span>}
    </div>
  )

  if (vlcDirect) {
    return (
      <div className={`lecteur-media lecteur-vlc-direct${compact ? ' compact' : ''}`}>
        <div className="lecteur-vlc-corps">
          <span className="lecteur-nom">{fichier.nom}</span>
          <span className="lecteur-detail">
            {fichier.taille > 0 ? formaterTaille(fichier.taille) : 'Format lu dans VLC'}
          </span>
        </div>
        {actions}
      </div>
    )
  }

  if (echec) {
    return (
      <div className={`lecteur-media lecteur-format-refuse${compact ? ' compact' : ''}`}>
        <div className="lecteur-vlc-corps">
          <span className="lecteur-nom">{fichier.nom}</span>
          <span className="lecteur-detail">Ce format ne se lit pas ici</span>
        </div>
        {actions}
      </div>
    )
  }

  if (erreurUrl) {
    return (
      <div className={`lecteur-media lecteur-erreur${compact ? ' compact' : ''}`}>
        <span className="lecteur-nom">{fichier.nom}</span>
        <span>{erreurUrl}</span>
        {actions}
      </div>
    )
  }

  if (genre === 'video') {
    return (
      <div className={`lecteur-media lecteur-video${compact ? ' compact' : ''}${dansApercu ? ' dans-apercu' : ''}`}>
        <div className="lecteur-video-cadre">
          {url && (
            <video
              ref={mediaRef as RefObject<HTMLVideoElement>}
              className="lecteur-video-element"
              src={url}
              controls
              preload="metadata"
              playsInline
              onPlay={(e) => jouerMedia(e.currentTarget)}
              onError={() => setEchec(true)}
              onLoadedMetadata={(e) => {
                if (e.currentTarget.videoWidth === 0) setEchec(true)
              }}
            />
          )}
        </div>
        <div className="lecteur-barre">
          <span className="lecteur-nom">{fichier.nom}</span>
          {fichier.taille > 0 && <span className="lecteur-detail">{formaterTaille(fichier.taille)}</span>}
        </div>
        {actions}
      </div>
    )
  }

  return (
    <div className={`lecteur-media lecteur-audio${compact ? ' compact' : ''}${dansApercu ? ' dans-apercu' : ''}`}>
      {url && (
        <audio
          ref={mediaRef as RefObject<HTMLAudioElement>}
          src={url}
          preload="metadata"
          onPlay={(e) => {
            setJoue(true)
            jouerMedia(e.currentTarget)
          }}
          onPause={() => setJoue(false)}
          onEnded={() => setJoue(false)}
          onError={() => setEchec(true)}
          onTimeUpdate={(e) => setPosition(e.currentTarget.currentTime || 0)}
          onLoadedMetadata={(e) => {
            setDuree(Number.isFinite(e.currentTarget.duration) ? e.currentTarget.duration : 0)
          }}
        />
      )}
      <div className="lecteur-audio-corps">
        <span className="lecteur-nom">{fichier.nom}</span>
        <div className="lecteur-audio-controles">
          <button
            type="button"
            className="lecteur-audio-bouton"
            aria-label={joue ? 'Pause' : 'Lecture'}
            onClick={basculer}
          >
            {joue ? 'Pause' : 'Lecture'}
          </button>
          <input
            type="range"
            className="lecteur-audio-position"
            aria-label="Position"
            min={0}
            max={duree > 0 ? duree : 0}
            step={0.1}
            value={Math.min(position, duree || position)}
            onChange={(e) => {
              const v = Number(e.target.value)
              const cible = mediaRef.current
              if (cible) cible.currentTime = v
              setPosition(v)
            }}
          />
          <span className="lecteur-audio-temps">
            {formatTemps(position)} / {formatTemps(duree)}
          </span>
          <input
            type="range"
            className="lecteur-audio-volume"
            aria-label="Volume"
            min={0}
            max={1}
            step={0.05}
            value={volume}
            onChange={(e) => setVolume(Number(e.target.value))}
          />
        </div>
      </div>
      {actions}
    </div>
  )
}

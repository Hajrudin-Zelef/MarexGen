// Lot 14c : navigateur de SAM en direct dans le chat. Vue seulement :
// l'image (data URL en mémoire) ne fait rien au clic ; Agrandir ouvre un plein
// panneau, Masquer arrête la capture pour ce tour ; en compact/mini, une seule
// ligne « En direct — domaine » ouvre l'image au clic.
//
// Lot 14d : quand le service page.py est actif, l'écran reçoit ses frames
// jpeg en binaire par un WebSocket DIRECT service → écran (aucun base64,
// aucun événement Wails, aucun passage par le pont ou le modèle). Le jeton
// ne vient que du binding EcranPageInfo. Accusé d'1 octet envoyé dès la
// réception de chaque frame, avant tout affichage ; une seule image en
// attente, la plus récente écrase les autres, toute image en retard est
// jetée ; décodage createImageBitmap hors fil principal, dessin canvas sous
// requestAnimationFrame. Service absent ou flux coupé : repli inchangé sur
// l'image data URL du lot 14c (SAM passe à browse : l'écran suit). Le flux
// démarre dès le bloc visible, sans attendre un événement image (tours
// courts), et s'arrête bloc hors écran/replié ou fenêtre cachée.
// Apparition du bloc pour page.py : rien n'émet pont:navigateur_direct
// pour page.py (seul le gestionnaire browse Go l'émet) — Chat.tsx sonde
// donc EcranPageInfo pendant le tour quand le flux de texte de SAM cite
// page.py, et monte ce bloc (source 'page') dès que le service répond ;
// un événement browse (source 'browse') reprend ensuite l'écran.
//
// Qualité automatique (paliers côté service, façon vidéo en ligne) : le
// front mesure et signale, le service adapte. Messages de contrôle TEXTE
// sur le même WebSocket, bornés (1 toutes les 2 s au plus, + 1 au
// changement d'état batterie) :
//   {"type":"stats","fps":29.5,"retard_ms":42,"jetees":3,"palier_max":null}
//   {"type":"controle","palier_max":"854x480"}
// fps = frames reçues/s sur la fenêtre ; retard_ms = délai moyen
// réception → dessin côté front (les frames binaires ne portent pas
// d'horodatage service) ; jetees = images écrasées ou jetées pour retard
// sur la fenêtre ; palier_max = plafond demandé ("640x360" | "854x480" |
// "960x540" | "1280x720") ou null = aucun plafond, le service décide.
// Sur batterie (navigator.getBattery si dispo) : palier_max "854x480",
// "640x360" sous 20 % ; sur secteur : null.
import { useEffect, useRef, useState } from 'react'
import { app, type EcranPageInfo } from '../wails'

export interface DirectEtat {
  etat: 'actif' | 'pause'
  titre: string
  domaine: string
  image: string
  message?: string
  // Lot 14d : qui a monté le bloc. 'page' = service page.py (flux WS) ;
  // 'browse' = gestionnaire browse Go (image data URL) — SAM passe à
  // browse, l'écran suit browse et le flux page s'arrête. Absent = flux
  // page permis (comportement d'origine du composant).
  source?: 'page' | 'browse'
}

interface NavigateurDirectProps {
  direct: DirectEtat
  compact?: boolean
  // Une question attend une réponse (volet d'autorisation, suite, mot de
  // passe) : le plein panneau se ferme, sinon il la cacherait.
  questionEnAttente?: boolean
  surMasquer?: () => void
  // Lot 14d : source des coordonnées du service page.py (injectable en
  // test) ; défaut = binding Go EcranPageInfo.
  infosEcranPage?: () => Promise<EcranPageInfo | null>
}

// Bornes : le service peut démarrer juste après l'apparition du bloc, et le
// flux peut couper (redémarrage du service) — on réessaie, mais jamais en
// boucle infinie pendant tout le tour.
const ESSAIS_SERVICE_MAX = 10
const DELAI_ESSAI_SERVICE_MS = 500
const RECONNEXIONS_MAX = 5
// Une image qui a attendu plus que ça en file est périmée : jetée, la
// suivante (déjà accusée, le service en envoie en continu) la remplace.
const RETARD_MAX_MS = 400
// Silence du flux au-delà duquel on affiche « Chargement… » sur la
// dernière image (jamais noir, jamais figé sans explication).
const SILENCE_LENT_MS = 1500
const PERIODE_STATS_MS = 2000

interface CercleClic {
  x: number // % du conteneur, converti depuis les coordonnées normalisées image
  y: number
  cle: number
}

interface Batterie {
  charging: boolean
  level: number
  addEventListener?: (nom: string, cb: () => void) => void
  removeEventListener?: (nom: string, cb: () => void) => void
}

function palierBatterie(b: Batterie | null): string | null {
  if (!b || b.charging) return null
  return b.level < 0.2 ? '640x360' : '854x480'
}

export default function NavigateurDirect({
  direct,
  compact = false,
  questionEnAttente = false,
  surMasquer,
  infosEcranPage,
}: NavigateurDirectProps) {
  const [agrandi, setAgrandi] = useState(false)
  // Flux page.py en cours d'affichage (au moins une frame dessinée).
  const [flux, setFlux] = useState(false)
  // Flux lent/coupé après une première image : indicateur sur la dernière.
  const [lent, setLent] = useState(false)
  const [cercle, setCercle] = useState<CercleClic | null>(null)
  const [dansEcran, setDansEcran] = useState(true)
  const [fenetreVisible, setFenetreVisible] = useState(
    () => typeof document === 'undefined' || !document.hidden,
  )
  const racine = useRef<HTMLDivElement | null>(null)
  const canvases = useRef(new Set<HTMLCanvasElement>())
  const infosRef = useRef(infosEcranPage)
  infosRef.current = infosEcranPage
  const minuteurCercle = useRef<ReturnType<typeof setTimeout> | null>(null)
  const socketRef = useRef<WebSocket | null>(null)
  // Partagés entre exécutions de l'effet flux (double montage dev inclus).
  const dernierDessinRef = useRef(0)
  const dejaDessineRef = useRef(false)
  const palierMaxRef = useRef<string | null>(null)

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

  // Fenêtre cachée : flux arrêté (repris au retour, reconnexion bornée).
  useEffect(() => {
    const surVisibilite = () => setFenetreVisible(!document.hidden)
    document.addEventListener('visibilitychange', surVisibilite)
    return () => document.removeEventListener('visibilitychange', surVisibilite)
  }, [])

  // Bloc hors écran ou replié : flux arrêté. En plein panneau, l'écran est
  // visible quoi qu'il arrive au bloc derrière.
  useEffect(() => {
    const el = racine.current
    if (!el || typeof IntersectionObserver === 'undefined') return
    const observateur = new IntersectionObserver(
      (entrees) => setDansEcran(entrees.some((e) => e.isIntersecting)),
      { threshold: 0.05 },
    )
    observateur.observe(el)
    return () => observateur.disconnect()
  }, [compact, direct.etat])

  // Batterie : plafond de palier réduit hors secteur, signalé au service
  // dès le changement (message de contrôle borné : seulement si ça change).
  useEffect(() => {
    const nav = navigator as Navigator & { getBattery?: () => Promise<Batterie> }
    if (!nav.getBattery) return
    let batterie: Batterie | null = null
    let arrete = false
    const appliquer = () => {
      const palier = palierBatterie(batterie)
      if (palier === palierMaxRef.current) return
      palierMaxRef.current = palier
      const ws = socketRef.current
      if (ws && ws.readyState === WebSocket.OPEN) {
        try {
          ws.send(JSON.stringify({ type: 'controle', palier_max: palier }))
        } catch {
          // Socket en fermeture : le prochain stats portera le plafond.
        }
      }
    }
    void nav
      .getBattery()
      .then((b) => {
        if (arrete) return
        batterie = b
        appliquer()
        b.addEventListener?.('chargingchange', appliquer)
        b.addEventListener?.('levelchange', appliquer)
      })
      .catch(() => undefined)
    return () => {
      arrete = true
      batterie?.removeEventListener?.('chargingchange', appliquer)
      batterie?.removeEventListener?.('levelchange', appliquer)
    }
  }, [])

  // L'écran n'est visible qu'en actif, en compact seulement une fois
  // agrandi, bloc dans l'écran et fenêtre visible : le flux ne tourne que là.
  const ecranVisible =
    direct.etat === 'actif' &&
    direct.source !== 'browse' &&
    (!compact || agrandi) &&
    (agrandi || dansEcran) &&
    fenetreVisible

  useEffect(() => {
    if (!ecranVisible) return
    let arrete = false
    let socket: WebSocket | null = null
    let minuteur: ReturnType<typeof setTimeout> | null = null
    let minuteurStats: ReturnType<typeof setInterval> | null = null
    let minuteurLent: ReturnType<typeof setInterval> | null = null
    let raf = 0
    let essais = 0
    // Une seule image en attente : la plus récente écrase la précédente,
    // le retard ne s'accumule jamais.
    let enAttente: { frame: ArrayBuffer; recueA: number } | null = null
    let decodage = false
    // Mesures de la fenêtre courante (qualité automatique côté service).
    let recues = 0
    let jetees = 0
    let retardTotal = 0
    let dessinees = 0
    let fenetreDebut = performance.now()

    const dessiner = (bitmap: ImageBitmap) => {
      // Changement de palier : le canvas suit la taille de la frame, le CSS
      // contient l'affichage — aucune coupure, aucun redimensionnement forcé.
      for (const canvas of canvases.current) {
        if (canvas.width !== bitmap.width) canvas.width = bitmap.width
        if (canvas.height !== bitmap.height) canvas.height = bitmap.height
        canvas.getContext('2d')?.drawImage(bitmap, 0, 0)
      }
    }

    const traiter = async () => {
      if (decodage) return
      decodage = true
      while (enAttente && !arrete) {
        const { frame, recueA } = enAttente
        enAttente = null
        if (performance.now() - recueA > RETARD_MAX_MS) {
          jetees += 1 // image en retard : jetée, jamais affichée périmée
          continue
        }
        try {
          const bitmap = await createImageBitmap(new Blob([frame], { type: 'image/jpeg' }))
          if (arrete) {
            bitmap.close()
            break
          }
          await new Promise<void>((resoudre) => {
            raf = requestAnimationFrame(() => resoudre())
          })
          if (!arrete) {
            dessiner(bitmap)
            dernierDessinRef.current = performance.now()
            dejaDessineRef.current = true
            dessinees += 1
            retardTotal += dernierDessinRef.current - recueA
            setFlux(true)
            setLent(false)
          }
          bitmap.close()
        } catch {
          // Frame illisible : on passe à la suivante, le flux continue.
        }
      }
      decodage = false
    }

    const recevoir = (frame: ArrayBuffer) => {
      if (arrete) return
      recues += 1
      if (enAttente) jetees += 1 // écrasée par plus récente
      enAttente = { frame, recueA: performance.now() }
      void traiter()
    }

    const envoyerStats = () => {
      const ws = socket
      if (!ws || ws.readyState !== WebSocket.OPEN) return
      const maintenant = performance.now()
      const dureeS = Math.max((maintenant - fenetreDebut) / 1000, 0.001)
      try {
        ws.send(
          JSON.stringify({
            type: 'stats',
            fps: Math.round((recues / dureeS) * 10) / 10,
            retard_ms: dessinees ? Math.round(retardTotal / dessinees) : 0,
            jetees,
            palier_max: palierMaxRef.current,
          }),
        )
      } catch {
        // Socket en fermeture : mesures perdues, sans conséquence.
      }
      recues = 0
      jetees = 0
      retardTotal = 0
      dessinees = 0
      fenetreDebut = maintenant
    }

    const connecter = async () => {
      let infos: EcranPageInfo | null = null
      try {
        infos = infosRef.current ? await infosRef.current() : await app.EcranPageInfo?.()
      } catch {
        infos = null
      }
      if (arrete) return
      if (!infos?.url || !infos.jeton) {
        // Service absent (ou pas encore démarré) : repli actuel, on
        // réessaie un nombre borné de fois au cas où il démarre.
        if (essais < ESSAIS_SERVICE_MAX) {
          essais += 1
          minuteur = setTimeout(() => void connecter(), DELAI_ESSAI_SERVICE_MS)
        }
        return
      }
      const ws = new WebSocket(`${infos.url}?jeton=${encodeURIComponent(infos.jeton)}`)
      socket = ws
      socketRef.current = ws
      ws.binaryType = 'arraybuffer'
      let clos = false
      ws.onopen = () => {
        essais = 0
        fenetreDebut = performance.now()
        if (palierMaxRef.current !== null) {
          try {
            ws.send(JSON.stringify({ type: 'controle', palier_max: palierMaxRef.current }))
          } catch {
            // Le stats suivant portera le plafond.
          }
        }
      }
      ws.onmessage = (evenement) => {
        // Accusé d'1 octet dès réception, AVANT décodage/affichage : le
        // service peut envoyer la frame suivante sans attendre l'écran.
        try {
          ws.send(new Uint8Array([1]))
        } catch {
          // Socket en train de fermer : la reconnexion prendra le relais.
        }
        if (evenement.data instanceof ArrayBuffer) {
          recevoir(evenement.data)
        } else if (evenement.data instanceof Blob) {
          void evenement.data.arrayBuffer().then(recevoir).catch(() => undefined)
        }
      }
      const surFermeture = () => {
        if (clos || arrete) return
        clos = true
        if (socketRef.current === ws) socketRef.current = null
        // Dernière image gardée + « Chargement… » pendant la reconnexion ;
        // sans image du tout, repli data URL immédiat.
        if (dejaDessineRef.current) setLent(true)
        else setFlux(false)
        if (essais < RECONNEXIONS_MAX) {
          essais += 1
          const delai = Math.min(300 * 2 ** essais, 3000)
          minuteur = setTimeout(() => void connecter(), delai)
        } else if (dejaDessineRef.current) {
          setFlux(false) // reconnexions épuisées : repli, pas figé
          setLent(false)
        }
      }
      ws.onclose = surFermeture
      ws.onerror = surFermeture
    }

    void connecter()
    minuteurStats = setInterval(envoyerStats, PERIODE_STATS_MS)
    minuteurLent = setInterval(() => {
      if (dejaDessineRef.current && performance.now() - dernierDessinRef.current > SILENCE_LENT_MS) setLent(true)
    }, 500)
    return () => {
      arrete = true
      if (minuteur) clearTimeout(minuteur)
      if (minuteurStats) clearInterval(minuteurStats)
      if (minuteurLent) clearInterval(minuteurLent)
      cancelAnimationFrame(raf)
      socket?.close()
      if (socketRef.current === socket) socketRef.current = null
      dejaDessineRef.current = false
      setFlux(false)
      setLent(false)
    }
  }, [ecranVisible])

  // Cercle d'action : aucun événement clic SAM n'existe dans l'état direct
  // (titre/domaine/image seulement) — un changement de titre ou de domaine
  // pendant le flux signale une action, cercle au centre de l'image. Le
  // cercle est dessiné par l'appli, rien n'est ajouté à la page.
  const precedent = useRef<{ titre: string; domaine: string } | null>(null)
  const montrerCercle = (x: number, y: number) => {
    setCercle({ x, y, cle: Date.now() })
    if (minuteurCercle.current) clearTimeout(minuteurCercle.current)
    minuteurCercle.current = setTimeout(() => setCercle(null), 700)
  }
  useEffect(() => {
    const avant = precedent.current
    precedent.current = { titre: direct.titre, domaine: direct.domaine }
    if (!avant || !flux) return
    if (avant.titre !== direct.titre || avant.domaine !== direct.domaine) {
      montrerCercle(50, 50)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [direct.titre, direct.domaine, flux])
  useEffect(
    () => () => {
      if (minuteurCercle.current) clearTimeout(minuteurCercle.current)
    },
    [],
  )

  const enregistrerCanvas = (canvas: HTMLCanvasElement | null) => {
    if (!canvas) return
    canvases.current.add(canvas)
    return () => {
      canvases.current.delete(canvas)
    }
  }
  // Clic de l'utilisateur sur l'écran : coordonnées normalisées sur l'image
  // réellement affichée (canvas ou img, quelle que soit sa taille/palier),
  // converties en % du conteneur — cercle bien placé à chaque taille.
  // Dessiné par l'appli seulement, rien n'est envoyé à la page.
  const surClicEcran = (e: React.MouseEvent<HTMLElement>) => {
    const conteneur = e.currentTarget.getBoundingClientRect()
    if (conteneur.width === 0 || conteneur.height === 0) return
    const image = e.currentTarget.querySelector('canvas, img')
    const rect = image?.getBoundingClientRect()
    const cible = rect && rect.width > 0 && rect.height > 0 ? rect : conteneur
    const nx = Math.min(1, Math.max(0, (e.clientX - cible.left) / cible.width))
    const ny = Math.min(1, Math.max(0, (e.clientY - cible.top) / cible.height))
    montrerCercle(
      ((cible.left - conteneur.left + nx * cible.width) / conteneur.width) * 100,
      ((cible.top - conteneur.top + ny * cible.height) / conteneur.height) * 100,
    )
  }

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

  // Écran : canvas du flux page.py quand il coule, sinon image data URL du
  // direct actuel (repli browse), sinon chargement. Flux lent/coupé :
  // dernière image gardée, indicateur « Chargement… » par-dessus.
  const ecran = (pleinEcran: boolean) => (
    <>
      <canvas
        ref={enregistrerCanvas}
        className={pleinEcran ? 'direct-canvas-pleine' : 'direct-canvas'}
        style={flux ? undefined : { display: 'none' }}
        role="img"
        aria-label={direct.titre || direct.domaine}
      />
      {!flux &&
        (direct.image ? (
          <img
            className={pleinEcran ? 'direct-image-pleine' : 'direct-image'}
            src={direct.image}
            alt={direct.titre || direct.domaine}
            draggable={false}
          />
        ) : (
          !pleinEcran && (
            <div className="direct-chargement" role="status">
              Chargement de la page…
              <span className="direct-chargement-points" aria-hidden="true" />
            </div>
          )
        ))}
      {flux && lent && (
        <div className="direct-lent" role="status">
          Chargement…
        </div>
      )}
      {cercle && (
        <span
          key={cercle.cle}
          className="direct-cercle-clic"
          style={{ left: `${cercle.x}%`, top: `${cercle.y}%` }}
          aria-hidden="true"
        />
      )}
    </>
  )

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
      <div className="direct-plein-zone" onClick={surClicEcran}>
        {ecran(true)}
      </div>
    </div>
  )

  if (compact) {
    return (
      <div ref={racine} className="navigateur-direct navigateur-direct-compact">
        <button type="button" className="direct-ligne-compacte" onClick={() => setAgrandi(true)}>
          En direct — {direct.domaine || 'lecture de page'}
        </button>
        {plein}
      </div>
    )
  }

  return (
    <div ref={racine} className="navigateur-direct">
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
      <div className="direct-image-cadre" onClick={surClicEcran}>
        {ecran(false)}
      </div>
      {plein}
    </div>
  )
}

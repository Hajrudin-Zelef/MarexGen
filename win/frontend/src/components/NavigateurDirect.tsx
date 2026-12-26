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
//
// Lot 14d-bis : voir SAM naviguer. Messages TEXTE service → écran sur le
// même WebSocket (x/y normalisés 0-1, comme l'image) :
//   {"type":"adresse","url":"fr.wikipedia.org/wiki/Sénégal"}
//   {"type":"curseur","x":0.5,"y":0.25,"ms":400}
//   {"type":"clic","x":0.5,"y":0.25}
// Barre d'adresse (texte pur, lecture seule) écrite lettre par lettre,
// curseur animé en transform sous requestAnimationFrame calé sur l'image
// réelle (pas les bandes autour), cercle au point reçu : le tout dessiné
// par l'appli via des refs, aucun rendu React par image, indépendant de
// la cadence vidéo. Messages inconnus/mal formés ignorés sans erreur.
// L'accusé d'1 octet ne concerne que les frames binaires (inchangé) :
// un message texte ne doit pas libérer une image de plus.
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
// Lot 14d-bis : adresse écrite lettre par lettre en ~400 ms, quelle que
// soit sa longueur ; trajet curseur borné (le service vise ≤ 1,5 s/action).
const DUREE_ADRESSE_MS = 400
const MS_CURSEUR_MAX = 5000
const ADRESSE_MAX = 200

interface Point {
  x: number // normalisé 0-1 sur l'image
  y: number
}

interface AnimCurseur {
  de: Point
  vers: Point
  debut: number
  duree: number
  // Arc doux perpendiculaire au trajet (amplitude en coordonnées
  // normalisées, nulle au départ et à l'arrivée : le point visé est exact).
  perpX: number
  perpY: number
  amplitude: number
}

interface AnimAdresse {
  lettres: string[]
  debut: number
  duree: number
}

// Coordonnée reçue : nombre fini entre 0 et 1, sinon message mal formé.
function nombreNormalise(valeur: unknown): number | null {
  return typeof valeur === 'number' && Number.isFinite(valeur) && valeur >= 0 && valeur <= 1
    ? valeur
    : null
}

// Adresse affichable : texte pur, jamais de paramètres (?/# coupés ici
// aussi, en plus du service), 200 caractères au plus, aucun contrôle.
function adresseSure(valeur: unknown): string | null {
  if (typeof valeur !== 'string') return null
  const propre = valeur.trim().split(/[?#]/)[0]!
  const bornee = Array.from(propre)
    .filter((lettre) => {
      const code = lettre.codePointAt(0) ?? 0
      return code > 31 && code !== 127
    })
    .slice(0, ADRESSE_MAX)
    .join('')
  return bornee || null
}

function mouvementReduit(): boolean {
  try {
    return (
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    )
  } catch {
    return false
  }
}

// Départ et arrivée ralentis (easeInOutCubic).
function adoucissement(t: number): number {
  return t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2
}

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
  // Miroirs pour ne pas appeler setState à chaque frame dessinée.
  const fluxRef = useRef(false)
  const lentRef = useRef(false)
  const agrandiRef = useRef(false)
  // Vrai seulement quand le service annonce un chargement : une page
  // immobile n'émet aucune image, ce n'est pas une page lente.
  const chargementRef = useRef(false)
  const domaineRef = useRef(direct.domaine)
  // Lot 14d-bis : curseur/adresse/cadres dessinés via refs (transform et
  // textContent), jamais par rendu React à chaque image. Plusieurs
  // exemplaires coexistent (normal + agrandi, compact + agrandi) : tous
  // sont tenus à jour, celui qu'on voit est juste.
  const curseurs = useRef(new Set<HTMLElement>())
  const adresses = useRef(new Set<HTMLElement>())
  const cadres = useRef(new Set<HTMLElement>())
  const curseurPos = useRef<Point>({ x: 0.5, y: 0.5 })
  const curseurVisible = useRef(false)
  const animCurseur = useRef<AnimCurseur | null>(null)
  const animAdresse = useRef<AnimAdresse | null>(null)
  const adresseCible = useRef('')
  const adresseAffichee = useRef('')
  const adresseRecue = useRef(false)
  const boucle = useRef<number | null>(null)

  const majFlux = (valeur: boolean) => {
    if (fluxRef.current === valeur) return
    fluxRef.current = valeur
    setFlux(valeur)
  }
  const majLent = (valeur: boolean) => {
    if (lentRef.current === valeur) return
    lentRef.current = valeur
    setLent(valeur)
  }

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

  // ── Lot 14d-bis : adresse, curseur, cercle ──────────────────────────
  // Ces fonctions ne lisent que des refs (et setCercle, stable) : l'effet
  // flux peut les capturer une fois, elles restent justes.
  //
  // Rectangle de l'image réellement affichée dans un cadre (canvas du
  // flux ou img de repli), bandes autour exclues. Image absente/masquée :
  // le cadre entier sert de référence.
  const rectImage = (cadre: HTMLElement) => {
    const conteneur = cadre.getBoundingClientRect()
    for (const image of cadre.querySelectorAll('canvas, img')) {
      const rect = image.getBoundingClientRect()
      if (rect.width > 0 && rect.height > 0) return { conteneur, image: rect }
    }
    return { conteneur, image: conteneur }
  }

  const appliquerCurseur = () => {
    for (const el of curseurs.current) {
      el.style.visibility = curseurVisible.current ? 'visible' : 'hidden'
      const cadre = el.parentElement
      if (!cadre) continue
      const { conteneur, image } = rectImage(cadre)
      const px = image.left - conteneur.left + curseurPos.current.x * image.width
      const py = image.top - conteneur.top + curseurPos.current.y * image.height
      el.style.transform = `translate(${px}px, ${py}px)`
    }
  }

  const appliquerAdresse = () => {
    // Avant la première adresse du service : le domaine connu. Pendant
    // l'écriture : le préfixe tapé (jamais de HTML, textContent seulement).
    const texte = adresseAffichee.current || (adresseRecue.current ? '' : domaineRef.current)
    for (const el of adresses.current) el.textContent = texte
  }

  const arreterBoucleSiInutile = () => {
    if (animCurseur.current || animAdresse.current || boucle.current === null) return
    cancelAnimationFrame(boucle.current)
    boucle.current = null
  }

  // Une image d'animation : avance curseur et adresse, rend vrai si fini.
  const avancerAnimations = (maintenant: number): boolean => {
    if (mouvementReduit()) {
      if (animCurseur.current) curseurPos.current = animCurseur.current.vers
      if (animAdresse.current) {
        adresseAffichee.current = animAdresse.current.lettres.join('')
        appliquerAdresse()
      }
      animCurseur.current = null
      animAdresse.current = null
    }
    const anim = animCurseur.current
    if (anim) {
      const t = Math.min(1, Math.max(0, (maintenant - anim.debut) / anim.duree))
      const e = adoucissement(t)
      const arc = Math.sin(Math.PI * t) * anim.amplitude
      curseurPos.current =
        t >= 1
          ? anim.vers
          : {
              x: Math.min(1, Math.max(0, anim.de.x + (anim.vers.x - anim.de.x) * e + anim.perpX * arc)),
              y: Math.min(1, Math.max(0, anim.de.y + (anim.vers.y - anim.de.y) * e + anim.perpY * arc)),
            }
      if (t >= 1) animCurseur.current = null
    }
    const ecriture = animAdresse.current
    if (ecriture) {
      const t = Math.min(1, Math.max(0, (maintenant - ecriture.debut) / ecriture.duree))
      const nombre = t >= 1 ? ecriture.lettres.length : Math.floor(t * ecriture.lettres.length)
      adresseAffichee.current = ecriture.lettres.slice(0, nombre).join('')
      if (t >= 1) animAdresse.current = null
      appliquerAdresse()
    }
    // Recalé à chaque image : palier, redimensionnement et agrandissement
    // pendant le trajet ne décalent jamais le curseur de l'image.
    if (curseurVisible.current) appliquerCurseur()
    return !animCurseur.current && !animAdresse.current
  }

  const demarrerBoucle = () => {
    if (boucle.current !== null) return
    const pas = () => {
      boucle.current = null
      if (!avancerAnimations(performance.now())) boucle.current = requestAnimationFrame(pas)
    }
    boucle.current = requestAnimationFrame(pas)
  }

  const poserCurseur = (point: Point) => {
    curseurVisible.current = true
    animCurseur.current = null
    curseurPos.current = point
    appliquerCurseur()
    arreterBoucleSiInutile()
  }

  const deplacerCurseur = (point: Point, ms: number) => {
    if (mouvementReduit() || ms <= 0) {
      poserCurseur(point)
      return
    }
    // Nouveau point pendant un trajet : on repart de la position actuelle
    // (curseurPos est tenu à jour à chaque image), sans saut.
    const de = { ...curseurPos.current }
    const dx = point.x - de.x
    const dy = point.y - de.y
    const distance = Math.hypot(dx, dy)
    curseurVisible.current = true
    animCurseur.current = {
      de,
      vers: point,
      debut: performance.now(),
      duree: ms,
      perpX: distance > 0 ? dy / distance : 0,
      perpY: distance > 0 ? -dx / distance : 0,
      amplitude: Math.min(0.035, distance * 0.18),
    }
    appliquerCurseur()
    demarrerBoucle()
  }

  // Flux arrêté (coupure, bloc masqué/replié, fenêtre cachée, browse) :
  // curseur caché, reparti du centre à la prochaine action.
  const cacherCurseur = () => {
    curseurVisible.current = false
    animCurseur.current = null
    curseurPos.current = { x: 0.5, y: 0.5 }
    appliquerCurseur()
    arreterBoucleSiInutile()
  }

  const ecrireAdresse = (url: string) => {
    if (adresseRecue.current && url === adresseCible.current) return // déjà écrite/en cours
    adresseRecue.current = true
    adresseCible.current = url
    if (mouvementReduit()) {
      animAdresse.current = null
      adresseAffichee.current = url
      appliquerAdresse()
      arreterBoucleSiInutile()
      return
    }
    adresseAffichee.current = ''
    animAdresse.current = {
      lettres: Array.from(url),
      debut: performance.now(),
      duree: DUREE_ADRESSE_MS,
    }
    appliquerAdresse()
    demarrerBoucle()
  }

  const compteurCercle = useRef(0)
  const montrerCercle = (x: number, y: number) => {
    compteurCercle.current += 1 // clé unique : l'animation repart à chaque clic
    setCercle({ x, y, cle: compteurCercle.current })
    if (minuteurCercle.current) clearTimeout(minuteurCercle.current)
    minuteurCercle.current = setTimeout(() => setCercle(null), 700)
  }

  // Cercle au point reçu, converti en % du cadre visible via le rectangle
  // de l'image réelle (bandes exclues), comme le clic de l'utilisateur.
  const montrerCerclePoint = (point: Point) => {
    const classe = agrandiRef.current ? 'direct-plein-zone' : 'direct-image-cadre'
    const cadre =
      [...cadres.current].find((c) => c.classList.contains(classe)) ?? [...cadres.current][0]
    if (!cadre) return
    const { conteneur, image } = rectImage(cadre)
    if (conteneur.width === 0 || conteneur.height === 0) {
      montrerCercle(point.x * 100, point.y * 100)
      return
    }
    montrerCercle(
      ((image.left - conteneur.left + point.x * image.width) / conteneur.width) * 100,
      ((image.top - conteneur.top + point.y * image.height) / conteneur.height) * 100,
    )
  }

  // Message texte du service : validé champ par champ, inconnu ou mal
  // formé = ignoré sans erreur, le flux continue.
  const recevoirMessageTexte = (texte: string) => {
    let brut: unknown
    try {
      brut = JSON.parse(texte)
    } catch {
      return
    }
    if (!brut || typeof brut !== 'object' || Array.isArray(brut)) return
    const message = brut as Record<string, unknown>
    if (message.type === 'adresse') {
      const url = adresseSure(message.url)
      if (url) ecrireAdresse(url)
    } else if (message.type === 'etat') {
      chargementRef.current = message.chargement === true
      if (!chargementRef.current) majLent(false)
    } else if (message.type === 'curseur') {
      const x = nombreNormalise(message.x)
      const y = nombreNormalise(message.y)
      const ms = message.ms
      if (x === null || y === null || typeof ms !== 'number' || !Number.isFinite(ms)) return
      deplacerCurseur({ x, y }, Math.min(MS_CURSEUR_MAX, Math.max(0, ms)))
    } else if (message.type === 'clic') {
      const x = nombreNormalise(message.x)
      const y = nombreNormalise(message.y)
      if (x === null || y === null) return
      poserCurseur({ x, y })
      montrerCerclePoint({ x, y })
    }
  }

  const enregistrerCurseur = (el: HTMLElement | null) => {
    if (!el) return
    curseurs.current.add(el)
    appliquerCurseur()
    return () => {
      curseurs.current.delete(el)
    }
  }
  const enregistrerAdresse = (el: HTMLElement | null) => {
    if (!el) return
    adresses.current.add(el)
    appliquerAdresse()
    return () => {
      adresses.current.delete(el)
    }
  }
  const enregistrerCadre = (el: HTMLElement | null) => {
    if (!el) return
    cadres.current.add(el)
    return () => {
      cadres.current.delete(el)
    }
  }

  // Cercle d'action : pour le flux page, aucun repli au centre — le
  // cercle n'apparaît qu'au point reçu (message clic). Pour browse,
  // rien ne change : il n'y avait pas de cercle automatique. Dessiné
  // par l'appli, rien n'est ajouté à la page.

  // Miroirs pour les messages WebSocket (hors rendu React).
  useEffect(() => {
    agrandiRef.current = agrandi
  }, [agrandi])
  // Domaine connu mis à jour tant que le service n'a pas envoyé d'adresse.
  useEffect(() => {
    domaineRef.current = direct.domaine
    if (!adresseRecue.current) appliquerAdresse()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [direct.domaine])

  // Recalage hors trajet : fenêtre redimensionnée, image apparue, format
  // agrandi ouvert/fermé.
  useEffect(() => {
    if (curseurVisible.current) appliquerCurseur()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [flux, agrandi])
  useEffect(() => {
    const surRedim = () => {
      if (curseurVisible.current) appliquerCurseur()
    }
    window.addEventListener('resize', surRedim)
    return () => window.removeEventListener('resize', surRedim)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(
    () => () => {
      if (minuteurCercle.current) clearTimeout(minuteurCercle.current)
      if (boucle.current !== null) cancelAnimationFrame(boucle.current)
      boucle.current = null
    },
    [],
  )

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
      // Palier ou première image : le curseur suit la géométrie réelle.
      if (curseurVisible.current) appliquerCurseur()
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
            majFlux(true)
            majLent(false)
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
        // Lot 14d-bis : message texte (adresse/curseur/clic). Pas d'accusé
        // pour lui : l'accusé d'1 octet ne libère que les frames, la
        // fluidité vidéo reste exactement la même.
        if (typeof evenement.data === 'string') {
          recevoirMessageTexte(evenement.data)
          return
        }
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
        cacherCurseur() // flux arrêté : curseur caché
        chargementRef.current = false
        // Dernière image gardée + « Chargement… » pendant la reconnexion ;
        // sans image du tout, repli data URL immédiat.
        if (dejaDessineRef.current) majLent(true)
        else majFlux(false)
        if (essais < RECONNEXIONS_MAX) {
          essais += 1
          const delai = Math.min(300 * 2 ** essais, 3000)
          minuteur = setTimeout(() => void connecter(), delai)
        } else if (dejaDessineRef.current) {
          majFlux(false) // reconnexions épuisées : repli, pas figé
          majLent(false)
        }
      }
      ws.onclose = surFermeture
      ws.onerror = surFermeture
    }

    void connecter()
    minuteurStats = setInterval(envoyerStats, PERIODE_STATS_MS)
    minuteurLent = setInterval(() => {
      if (chargementRef.current && dejaDessineRef.current && performance.now() - dernierDessinRef.current > SILENCE_LENT_MS) majLent(true)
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
      cacherCurseur() // flux arrêté : curseur caché
      majFlux(false)
      majLent(false)
    }
  }, [ecranVisible])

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

  // Barre d'adresse au-dessus de l'image, dans les trois formats (normal,
  // agrandi, compact) : lecture seule, texte pur (textContent via ref),
  // jamais de HTML ni de lien.
  const barreAdresse = (classeExtra = '') => (
    <div className={`direct-adresse ${classeExtra}`} role="note" aria-label="Adresse de la page">
      <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" />
      </svg>
      <span ref={enregistrerAdresse} className="direct-adresse-texte" />
    </div>
  )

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
      {/* Curseur de SAM : pointe en haut à gauche du transform, caché
          jusqu'à la première action, déplacé par refs sans rendu React. */}
      <span
        ref={enregistrerCurseur}
        className="direct-curseur"
        style={{ visibility: 'hidden' }}
        aria-hidden="true"
      >
        <svg width="15" height="21" viewBox="0 0 15 21" aria-hidden="true">
          <path
            d="M1 1 L1 16 L5 12.2 L7.6 19 L10.2 17.8 L7.7 11.2 L13 11.2 Z"
            fill="#fff"
            stroke="#111"
            strokeWidth="1.3"
            strokeLinejoin="round"
          />
        </svg>
      </span>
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
      {barreAdresse('direct-adresse-pleine')}
      <div ref={enregistrerCadre} className="direct-plein-zone" onClick={surClicEcran}>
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
        {barreAdresse('direct-adresse-compacte')}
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
      {barreAdresse()}
      <div ref={enregistrerCadre} className="direct-image-cadre" onClick={surClicEcran}>
        {ecran(false)}
      </div>
      {plein}
    </div>
  )
}

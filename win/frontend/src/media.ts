// Lot 14k : médias locaux (formats autorisés, un seul média à la fois).
import type { ActionMedia } from './commandeMedia'
import { extensionDe } from './pieces'

export const EXT_VIDEO = new Set([
  'mp4', 'm4v', 'webm', 'mov', 'mkv', 'avi', 'wmv',
])
export const EXT_AUDIO = new Set([
  'mp3', 'm4a', 'aac', 'wav', 'ogg', 'opus', 'flac', 'wma',
])
export const EXT_VLC_DIRECT = new Set(['avi', 'wmv', 'wma'])
export const EXT_PLAYLIST = new Set(['m3u', 'm3u8', 'pls', 'xspf', 'asx', 'wpl', 'cue'])

// Refus définitif rendu par Go (ErrContenuInterdit) : aucun bouton de lecture.
export function estRefusContenu(erreur: string | null | undefined): boolean {
  return !!erreur && erreur.startsWith('Contenu interdit')
}

export function estListeLecture(nom: string): boolean {
  return EXT_PLAYLIST.has(extensionDe(nom))
}

export function genreMedia(nom: string): 'video' | 'audio' | null {
  if (estListeLecture(nom)) return null
  const ext = extensionDe(nom)
  if (EXT_VIDEO.has(ext)) return 'video'
  if (EXT_AUDIO.has(ext)) return 'audio'
  return null
}

export function estMedia(nom: string): boolean {
  return genreMedia(nom) !== null
}

export function estVlcDirect(nom: string): boolean {
  return !estListeLecture(nom) && EXT_VLC_DIRECT.has(extensionDe(nom))
}

// ── un seul média à la fois ────────────────────────────────────────────────
const lecteurs = new Set<HTMLMediaElement>()
const arretsYoutube = new Set<() => void>()
let arretVoix: (() => void) | null = null

// Lot 14l : voix.ts enregistre ici l'arrêt de la synthèse vocale (pas de
// dépendance circulaire : media.ts ne connaît pas le module voix).
export function enregistrerArretVoix(fn: () => void): void {
  arretVoix = fn
}

function stopperVoix(): void {
  try {
    arretVoix?.()
  } catch {
    /* ignoré */
  }
}

// Lot 14l : « Écouter » met en pause les médias du chat et arrête YouTube.
export function preparerVoix(): void {
  for (const el of lecteurs) {
    try {
      el.pause()
    } catch {
      /* ignoré */
    }
  }
  for (const stop of [...arretsYoutube]) {
    try {
      stop()
    } catch {
      /* ignoré */
    }
  }
}

export function enregistrerMedia(el: HTMLMediaElement): void {
  lecteurs.add(el)
}

export function oublierMedia(el: HTMLMediaElement): void {
  try {
    el.pause()
  } catch {
    /* jsdom / navigateur */
  }
  lecteurs.delete(el)
}

// Appelé au démarrage d'un média local : met les autres en pause et arrête
// un éventuel lecteur YouTube actif.
export function jouerMedia(el: HTMLMediaElement): void {
  dernierLocal = el
  stopperVoix()
  for (const autre of lecteurs) {
    if (autre === el) continue
    try {
      autre.pause()
    } catch {
      /* ignoré */
    }
  }
  for (const stop of [...arretsYoutube]) {
    try {
      stop()
    } catch {
      /* ignoré */
    }
  }
}

// Appelé quand une iframe YouTube démarre : coupe les médias locaux et les
// autres lecteurs YouTube.
export function jouerYoutube(stop: () => void): void {
  stopperVoix()
  for (const el of lecteurs) {
    try {
      el.pause()
    } catch {
      /* ignoré */
    }
  }
  for (const autre of [...arretsYoutube]) {
    if (autre !== stop) {
      try {
        autre()
      } catch {
        /* ignoré */
      }
    }
  }
  arretsYoutube.add(stop)
}

export function retirerYoutube(stop: () => void): void {
  arretsYoutube.delete(stop)
}

// ── commandes écrites ou dictées (« pause ») ───────────────────────────────
// Lecteurs YouTube ouverts, y compris en pause ; le dernier lancé en dernier.
export interface PiloteMedia {
  agir: (action: ActionMedia) => void
}
const pilotes = new Set<PiloteMedia>()
let dernierLocal: HTMLMediaElement | null = null

export function enregistrerPilote(p: PiloteMedia): () => void {
  pilotes.add(p)
  dernierLocal = null
  return () => pilotes.delete(p)
}

const FAIT: Record<ActionMedia, string> = {
  pause: 'Lecture en pause.',
  lecture: 'Lecture reprise.',
  muet: 'Son coupé.',
  son: 'Son remis.',
  fermer: 'Lecteur fermé.',
}

// Rend le message à montrer, ou null s'il n'y a aucun lecteur ouvert dans le
// chat : la phrase part alors à SAM (VLC, Chrome…).
export function piloterMedia(action: ActionMedia): string | null {
  const local =
    [...lecteurs].find((el) => !el.paused) ??
    (dernierLocal && lecteurs.has(dernierLocal) ? dernierLocal : null)
  if (local) {
    if (action === 'lecture') void Promise.resolve(local.play()).catch(() => undefined)
    else if (action === 'muet' || action === 'son') local.muted = action === 'muet'
    else local.pause()
    return action === 'fermer' ? FAIT.pause : FAIT[action]
  }
  const pilote = [...pilotes].pop()
  if (!pilote) return null
  pilote.agir(action)
  return FAIT[action]
}

export function arreterTousMedias(): void {
  for (const el of lecteurs) {
    try {
      el.pause()
    } catch {
      /* ignoré */
    }
  }
  for (const stop of [...arretsYoutube]) {
    try {
      stop()
    } catch {
      /* ignoré */
    }
  }
}

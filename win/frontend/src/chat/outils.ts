import { type EffetAutorisation } from '../components/VoletAutorisation'


// Lot 19-5 : étape reportée (« Plus tard » ou volet sans réponse),
// représentée en carte à la fin du travail.
export interface EtapeReportee { id: string; phrase: string; effets: EffetAutorisation[] }
// Lot 19-5 : recherche spontanée de SAM, carte sur l'accueil.
export interface RechercheSpontanee {
  id: string
  sujet: string
  texte: string
  sources: Array<{ titre: string; url: string }>
}

export function lireEffets(brut: unknown): EffetAutorisation[] {
  if (!Array.isArray(brut)) return []
  return brut.flatMap((e) => {
    if (!e || typeof e !== 'object') return []
    const o = e as Record<string, unknown>
    const phrase = typeof o.phrase === 'string' ? o.phrase : ''
    if (!phrase) return []
    return [{
      genre: typeof o.genre === 'string' ? o.genre : '',
      phrase,
      cibles: Array.isArray(o.cibles)
        ? o.cibles.filter((c): c is string => typeof c === 'string' && c !== '')
        : [],
    }]
  })
}

export type Panneau = 'vitrine' | 'memoire' | 'contexte' | 'agenda' | 'taches' | 'corpus' | 'rappels' | 'notes' | 'actualites' | 'monpc' | 'resumes' | 'documents' | 'parametres' | 'profil' | 'preferences' | 'apropos' | 'aide' | null

export const TITRES: Record<Exclude<Panneau, null>, string> = {
  vitrine: 'Accueil',
  memoire: 'Mémoire',
  contexte: 'Contexte',
  agenda: 'Agenda',
  taches: 'Tâches',
  corpus: 'Corpus',
  rappels: 'Rappels',
  notes: 'Notes',
  actualites: 'Actualités',
  monpc: 'Mon PC',
  resumes: 'Résumés du matin',
  documents: 'Documents',
  parametres: 'Paramètres',
  profil: 'Profil',
  preferences: 'Préférences',
  apropos: 'À propos de MarexGen',
  aide: 'Aide',
}

// lireBinding : un binding Go qui lève (runtime absent) ou ne renvoie pas de
// promesse devient une promesse — jamais d'exception dans un effet.
export function lireBinding<T>(appel: () => Promise<T> | T): Promise<T> {
  try {
    return Promise.resolve(appel())
  } catch (e) {
    return Promise.reject(e)
  }
}

// séquences ANSI du backend (Sortie.write Brut : ligne/ligne_propre/statut
// partent avec DIM/BYELLOW… — RenduBrut, lui, envoie du markdown sans ANSI).
// oxlint-disable-next-line no-control-regex : \u001b est le but même de ce filtre
export const ANSI = /\u001b\[[0-9;]*[A-Za-z]/g

export function propre(texte: string): string {
  return texte.replace(ANSI, '')
}

export type ModeFenetre = 'complet' | 'compact' | 'mini' | 'guide'

// Zoom du mode compact : 70 à 160 %, pas de 10, mémorisé.
export const CLE_ZOOM = 'marexgen:zoom-compact'
export const CLE_ZOOM_TEXTE = 'marexgen:zoom-texte' // lot 19-39 : chat en grande fenêtre
export const ZOOM_MIN = 70
export const ZOOM_MAX = 160
export function lireZoom(cle = CLE_ZOOM): number {
  try {
    const n = Number(localStorage.getItem(cle))
    if (Number.isFinite(n) && n >= ZOOM_MIN && n <= ZOOM_MAX) return n
  } catch {
    /* stockage indisponible */
  }
  return 100
}
export function bornerZoom(n: number): number {
  return Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, Math.round(n / 10) * 10))
}
export function pageDe(volet: Panneau): string {
  if (volet === null) return 'chat'
  if (volet === 'taches' || volet === 'rappels' || volet === 'notes') return 'agenda'
  return volet === 'contexte' || volet === 'corpus' ? 'memoire' : volet
}
export const RETOUR_VERS: Record<string, string> = {
  chat: 'à la discussion', vitrine: 'à l’Accueil', agenda: 'à l’Agenda', memoire: 'à la Mémoire',
  documents: 'aux Documents', actualites: 'aux Actualités', monpc: 'à Mon PC', resumes: 'aux Résumés',
}
// Fenêtre complète plus étroite que ça : marges réduites.
export const LARGEUR_ETROITE = 900
// Sous cette largeur, la liste des discussions laisse la place au chat.
export const LARGEUR_LISTE = 1060
export const CLE_LISTE_REPLIEE = 'marexgen:discussions-repliees'

// Lot 10 : fichiers lâchés sur la fenêtre (App.tsx tient l'unique abonnement
// Wails) ; n change à chaque dépôt, même pour les mêmes chemins.
export interface DepotFichiers {
  chemins: string[]
  contenus?: File[] // lus seulement si aucun chemin n'est utilisable
  n: number
}

// ── reprise après actualisation : la session active est mémorisée en local
// (id seul, jamais de contenu) et rouverte au montage — avec la connexion
// retenue côté Go (App.tsx), l'actualisation reste sur la page en cours.
export function memoriserSession(id: string | null) {
  try {
    if (id) localStorage.setItem('marexgen:session_active', id)
    else localStorage.removeItem('marexgen:session_active')
  } catch {
    // Stockage indisponible : pas de reprise, sans crash.
  }
}

export function sessionMemorisee(): string | null {
  try {
    return localStorage.getItem('marexgen:session_active')
  } catch {
    return null
  }
}

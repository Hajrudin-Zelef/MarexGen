// Modèle des paramètres MarexGen — miroir de src/bridge_settings.py et
// win/app.go (struct Parametres). Une seule source pour les types, les
// défauts, les libellés et les palettes d'accent.

export interface Parametres {
  theme: string
  palette: string
  modele_prioritaire: string
  web_defaut: boolean
  navigateur: string
  prompt_compact: boolean
  mode_agent: string
  mode_audio: string
  permission: string
  skills_actifs: string[]
  resume_matin?: boolean // lot 9 (absent = activé)
  corpus_dossier?: string // lot 11 ('' = pas de corpus)
  executions_max?: number // lot 11d garde-fous
  duree_max_tour?: number // secondes
  lignes_apercu?: number // 0-10, défaut 3
  // Lot 14b : source unique des moteurs (ordre, interrupteurs, URLs).
  moteurs?: MoteurRecherche[]
  cache_actif?: boolean // lot 14
  cache_dossier?: string
  choix_actifs?: boolean // lot 14e : réponses en un clic
  prenom_accueil?: string // lot 14f : salutation de l'accueil (30 max, jamais envoyé au modèle)
  fond_halo?: boolean // lot 14f : fond avec halo de couleur
  navigateur_direct?: boolean // lot 14c : voir le navigateur de SAM en direct
  voix_nom?: string // lot 14l : voix choisie ('' = automatique)
  voix_vitesse?: number // lot 14l : 0.7 à 1.5 (défaut 1)
  voix_auto?: boolean // lot 14l : lire les réponses (défaut non)
  voix_continuer?: boolean // lot 14n : continuer la conversation vocale (défaut oui)
  meta_ouverte?: boolean // lot 14m : ligne de méta dépliée (défaut non)
  raisonnement?: Record<string, boolean> // lot 14m : réglage par « Fournisseur|label »
  page_sans_fenetre?: boolean // lot 14d : lire les pages sans ouvrir de fenêtre (défaut oui)
}

// Lot 14 : état réel du cache des recherches (pont:ok {cache}).
export interface CacheInfo {
  dossier: string
  taille: number // octets
  fichiers: number
}

export interface MoteurRecherche {
  nom: string
  actif: boolean
  url?: string
}

export const PARAMETRES_DEFAUT: Parametres = {
  theme: 'clair',
  palette: 'bleu',
  modele_prioritaire: '',
  web_defaut: true,
  navigateur: 'chromium',
  prompt_compact: true,
  mode_agent: 'agent',
  mode_audio: 'dictee',
  permission: 'lecture',
  skills_actifs: [],
  resume_matin: true,
  corpus_dossier: '',
  executions_max: 8,
  duree_max_tour: 600,
  lignes_apercu: 3,
  moteurs: [
    { nom: 'nws', actif: true, url: 'https://nws.neva-ci.pro' },
    { nom: 'tavily', actif: false },
    { nom: 'exa', actif: false },
    { nom: 'brave', actif: false },
    { nom: 'you', actif: false },
    { nom: 'parallel', actif: false },
    { nom: 'oxylabs', actif: false },
    { nom: 'searxng', actif: false, url: '' },
    { nom: 'jina', actif: false },
  ],
  cache_actif: true,
  cache_dossier: '',
  choix_actifs: true,
  prenom_accueil: '',
  fond_halo: true,
  navigateur_direct: true,
  voix_nom: '',
  voix_vitesse: 1,
  voix_auto: false,
  voix_continuer: true,
  meta_ouverte: false,
  raisonnement: {},
  page_sans_fenetre: true,
}

export interface PaletteInfo {
  id: string
  nom: string
  // Couleur d'aperçu de la pastille (thème clair ; le CSS ajuste en sombre).
  couleur: string
}

// Mêmes identifiants que PALETTES dans src/bridge_settings.py.
export const PALETTES: PaletteInfo[] = [
  { id: 'bleu', nom: 'Bleu', couleur: '#1e6feb' },
  { id: 'violet', nom: 'Violet', couleur: '#7c3aed' },
  { id: 'vert', nom: 'Vert', couleur: '#0e9f6e' },
  { id: 'vert_pur', nom: 'Vert pur', couleur: '#16a34a' },
  { id: 'bleu_ocean', nom: 'Bleu océan', couleur: '#0e7490' },
  { id: 'jaune_or', nom: 'Jaune or', couleur: '#b45309' },
  { id: 'rouge', nom: 'Rouge', couleur: '#dc2626' },
]

export interface Competence {
  nom: string
  description: string
}

export interface Depenses {
  total: number
  session: number
}

export interface NavigateurInfo {
  id: string
  nom: string
}

// État de la dictée vocale (commande StatutDictee, phase 2 : Hex).
export interface StatutDictee {
  disponible: boolean
}

// Retour d'EnvoyerVocal : chemin du fichier sauvé ou erreur (jamais les octets).
export interface ResultatVocal {
  fichier?: string
  erreur?: string
}

// Retour des bindings de dictée — le texte s'insère tel quel (fautes
// incluses : Hex colle ce qu'il a entendu, MarexGen ne transforme rien).
export interface ResultatDictee {
  texte?: string
  erreur?: string
}
// État du partage téléphone (commandes Partager/StatutPartage, phase 2) :
// binaire détecté ? partage actif ? URL publique + jeton à recopier.
export interface PartageInfo {
  disponible: boolean
  actif: boolean
  url?: string
  jeton?: string
  erreur?: string
}

// Statut du vrai navigateur (commande browse_statut, phase 2) : binaire
// `browse` présent ? relais local joignable ? navigateurs appairés ?
export interface BrowseStatut {
  installe: boolean
  relais: boolean
  navigateurs: string[]
}

// Mêmes identifiants que MODES_AUDIO dans src/bridge_settings.py.
export type ModeAudio = 'dictee' | 'vocal'

export const MODES_AUDIO: Array<{ id: ModeAudio; nom: string; description: string }> = [
  { id: 'dictee', nom: 'Dicter', description: 'La transcription s’insère dans la saisie, tu relis avant d’envoyer.' },
  { id: 'vocal', nom: 'Vocal', description: 'Le message audio est envoyé, SAM le transcrit lui-même.' },
]

// Mêmes identifiants que NAVIGATEURS dans src/bridge.py.
export const NAVIGATEURS: NavigateurInfo[] = [
  { id: 'chromium', nom: 'Chromium (embarqué)' },
  { id: 'chrome', nom: 'Chrome' },
  { id: 'edge', nom: 'Edge' },
]

export type SectionParametres =
  | 'apparence'
  | 'agent'
  | 'navigateur'
  | 'recherche'
  | 'actualites'
  | 'monpc'
  | 'presence'
  | 'dictee'
  | 'api'
  | 'competences'
  | 'credit'
  | 'coffre'
  | 'faq'
  | 'connecteurs'
  | 'remote'

export type Permission = 'auto' | 'lecture' | 'ecriture'

export const PERMISSIONS: Array<{ id: Permission; nom: string; description: string }> = [
  { id: 'auto', nom: 'Auto', description: 'SAM écrit et exécute sans demander, sauf action sensible.' },
  {
    id: 'lecture',
    nom: 'Plan',
    description: "Lecture seule : SAM consulte, et demande ton accord avant d'écrire.",
  },
  { id: 'ecriture', nom: 'Build', description: 'SAM écrit, avec ton accord à chaque fois.' },
]

export function libellePermission(permission: string): string {
  return PERMISSIONS.find((p) => p.id === permission)?.nom ?? 'Auto'
}

// Miroir local du thème : permet d'appliquer la bonne couleur AVANT la réponse
// IPC (settings_get) au lancement, donc sans flash clair → sombre. La source de
// vérité reste data/parametres.json ; ce miroir est réécrit à chaque lecture.
const CLE_THEME_LOCAL = 'marexgen:theme'

export function themeAmorce(): string {
  try {
    return localStorage.getItem(CLE_THEME_LOCAL) === 'sombre' ? 'sombre' : 'clair'
  } catch {
    return 'clair' // stockage indisponible : défaut
  }
}

export function memoriserTheme(theme: string): void {
  try {
    localStorage.setItem(CLE_THEME_LOCAL, theme === 'sombre' ? 'sombre' : 'clair')
  } catch {
    // stockage indisponible (WebView restreinte) : le pont reste la vérité
  }
}

// Même miroir pour la palette : évite un flash bleu → palette persistée.
const CLE_PALETTE_LOCAL = 'marexgen:palette'

export function paletteAmorce(): string {
  try {
    const valeur = localStorage.getItem(CLE_PALETTE_LOCAL)
    if (PALETTES.some((p) => p.id === valeur)) return valeur as string
    return 'bleu'
  } catch {
    return 'bleu'
  }
}

export function memoriserPalette(palette: string): void {
  try {
    localStorage.setItem(CLE_PALETTE_LOCAL, palette)
  } catch {
    // stockage indisponible : le pont reste la vérité
  }
}

// parametresAmorce : état utilisable dès le premier rendu, avant toute réponse
// IPC (thème/palette mémorisés localement, le reste aux défauts). Le pont
// remplace ensuite par la vérité validée ; un pont muet laisse cet état.
export function parametresAmorce(): Parametres {
  return {
    ...PARAMETRES_DEFAUT,
    theme: themeAmorce(),
    palette: paletteAmorce(),
    skills_actifs: [],
  }
}

// cyclePermission : Plan → Build → Auto → Plan (icône de la barre, Shift+Tab).
// Le défaut est Plan (lecture seule) : Auto reste un choix explicite.
export function cyclePermission(permission: string): Permission {
  const index = PERMISSIONS.findIndex((p) => p.id === permission)
  const suivant = PERMISSIONS[(index + 1) % PERMISSIONS.length]
  return suivant?.id ?? 'lecture'
}

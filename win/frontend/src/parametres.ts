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
  executions_max?: number // lot 19-5 : sécurité haute (150 étapes)
  duree_max_tour?: number // secondes (lot 19-5 : 7200 = 2 h)
  recherche_spontanee?: boolean // lot 19-5 : SAM cherche seul (défaut oui)
  classeur_actif?: boolean // lot 19-20 : SAM prend des notes dans le classeur (défaut oui)
  permission_migration?: boolean // lot 19-5 : transitoire, passage unique Plan → Auto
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
  // Lot 15 : fournisseurs et modèles d'IA.
  relais_modele?: ModeRelaisModele // modèle choisi en échec : relais (défaut) ou arrêt
  modele_documents?: string // lot 15 : « fournisseur/modèle », prêt pour le lot 18, sans effet
  fournisseurs?: Record<string, FournisseurReglage> // par id (voir FOURNISSEURS_INFO)
  // Lot 18-3 B : fichier ouvert dans Office + Filee (Réglages > Documents).
  office_fichier_ouvert?: 'demander' | 'visible' | 'copie'
  filee_dossier?: string
  filee_confirme?: string
}

// Lot 15 : « Si le modèle choisi échoue » — un autre modèle prend le
// relais (dit dans le chat) ou SAM s'arrête et le dit.
export type ModeRelaisModele = 'relais' | 'arret'

export type GroupeFournisseurId = 'ligne' | 'pc'

export interface FournisseurInfo {
  id: string
  nom: string
  groupe: GroupeFournisseurId
}

// Lot 15 : les 10 fournisseurs, dans l'ordre d'affichage (et de relais
// pour « En ligne » : les nouveaux après les actuels). Les IA locales
// n'entrent jamais dans le relais automatique.
export const FOURNISSEURS_INFO: FournisseurInfo[] = [
  { id: 'deepseek', nom: 'DeepSeek', groupe: 'ligne' },
  { id: 'openrouter', nom: 'OpenRouter', groupe: 'ligne' },
  { id: 'opencode', nom: 'OpenCode Go', groupe: 'ligne' },
  { id: 'freeai', nom: 'FreeAI', groupe: 'ligne' },
  { id: 'freellmapi', nom: 'FreeLLMAPI', groupe: 'ligne' },
  { id: 'llamacpp', nom: 'llama.cpp', groupe: 'pc' },
  { id: 'ollama', nom: 'Ollama', groupe: 'pc' },
  { id: 'lmstudio', nom: 'LM Studio', groupe: 'pc' },
  { id: 'strata', nom: 'Strata', groupe: 'pc' },
  { id: 'basalt', nom: 'Basalt', groupe: 'pc' },
]

// Modèles OpenRouter proposés dans Paramètres sans passer par « Tester ».
// Le « ~ » fait partie de l'identifiant des alias « latest » d'OpenRouter.
export const MODELES_OPENROUTER: readonly { id: string; nom: string }[] = [
  { id: '~deepseek/deepseek-flash-latest', nom: 'DeepSeek Flash (défaut)' },
  { id: 'z-ai/glm-5.3-flash', nom: 'GLM 5.3 Flash (défaut)' },
  { id: 'qwen/qwen4-35b-a3b', nom: 'Qwen4 35B A3B' },
  { id: 'rekaai/reka-edge', nom: 'Reka Edge' },
  { id: 'mistralai/ministral-14b-2512', nom: 'Ministral 3 14B 2512' },
  { id: 'meta-llama/llama-4-scout', nom: 'Llama 4 Scout' },
  { id: 'nvidia/nemotron-3.5-super-vl', nom: 'Nemotron 3.5 Super VL' },
  { id: 'xiaomi/mimo-v2.6-flash', nom: 'MiMo V2.6 Flash' },
  { id: 'prism-ml/ternary-bonsai-2-9b', nom: 'Ternary Bonsai 2 9B' },
  { id: 'meta/muse-ember', nom: 'Muse Ember' },
  { id: 'meta/muse-ember-1.1', nom: 'Muse Ember 1.1' },
  { id: 'tencent/hy4-flash', nom: 'Hy4 flash' },
  { id: 'thinkingmachines/inkling-2-mini', nom: 'Inkling 2 Mini' },
  { id: 'upstage/solar-mini-4-5', nom: 'Solar Mini 4.5' },
  { id: 'deepseek/deepseek-v4.1-flash-1214', nom: 'DeepSeek V4.1 Flash 1214' },
  { id: 'subquadratic/subq-savant-1.5', nom: 'SubQ Savant 1.5' },
  { id: 'mistralai/mistral-5-flash', nom: 'Mistral 5 Flash' },
  { id: '~z-ai/glm-flash-latest', nom: 'GLM Flash Latest' },
  { id: 'qwen/qwen3.8-flash', nom: 'Qwen3.8 Flash' },
  { id: 'nvidia/nemotron-3.5-lightning', nom: 'Nemotron 3.5 Lightning' },
  { id: 'openai/gpt-5-nano', nom: 'GPT-5 Nano' },
]

// Réglage d'un fournisseur (miroir du dict « fournisseurs » du pont).
// contexte/delai : fenêtre de contexte (jetons) et délai de première
// réponse (secondes), réglables pour les IA locales ; 0 = défaut du
// fournisseur (en ligne). La clé n'est JAMAIS ici : elle vit côté Go
// (DPAPI) ou dans le coffre, le front ne voit que son indice.
export interface FournisseurReglage {
  actif: boolean
  url: string
  modeles: [string, string]
  contexte: number
  delai: number
}

// Défauts lot 15. DeepSeek/OpenRouter/OpenCode Go : URL et modèles
// actuels repris par le pont sans perte (vides ici = inchangés, le
// pont/Go fait foi via FournisseursEtat). IA locales éteintes.
export const FOURNISSEURS_DEFAUT: Record<string, FournisseurReglage> = {
  deepseek: { actif: true, url: '', modeles: ['', ''], contexte: 0, delai: 0 },
  openrouter: { actif: true, url: '', modeles: ['', ''], contexte: 0, delai: 0 },
  opencode: { actif: true, url: '', modeles: ['', ''], contexte: 0, delai: 0 },
  freeai: {
    actif: true,
    url: 'https://www.freeai.com/api/v1',
    modeles: ['auto/chat:free', 'auto/coding:free'],
    contexte: 0,
    delai: 0,
  },
  freellmapi: {
    actif: true,
    url: 'https://nevallm.neva-ci.pro/v1',
    modeles: ['auto', ''],
    contexte: 0,
    delai: 0,
  },
  llamacpp: {
    actif: false,
    url: 'http://127.0.0.1:8080/v1',
    modeles: ['', ''],
    contexte: 8192,
    delai: 180,
  },
  ollama: {
    actif: false,
    url: 'http://127.0.0.1:11434/v1',
    modeles: ['', ''],
    contexte: 8192,
    delai: 180,
  },
  lmstudio: {
    actif: false,
    url: 'http://127.0.0.1:1234/v1',
    modeles: ['', ''],
    contexte: 8192,
    delai: 180,
  },
  strata: {
    actif: false,
    url: 'http://127.0.0.1:8080/v1',
    modeles: ['strata', ''],
    contexte: 8192,
    delai: 180,
  },
  basalt: {
    actif: false,
    url: 'http://127.0.0.1:8080/v1',
    modeles: ['', ''],
    contexte: 8192,
    delai: 180,
  },
}

// Libellés d'état du brief ; tolère les variantes d'écriture du pont/Go
// (accents, tirets, codes HTTP) plutôt que d'afficher un code brut.
export function libelleEtatFournisseur(etat: string): string {
  const n = (etat ?? '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[-\s]+/g, '_')
  if (!n) return 'État inconnu'
  if (n.includes('absent') || n.includes('manquant') || n.includes('sans_cle')) return 'Clé absente'
  if (n.includes('refus') || n.includes('invalide') || n.includes('401')) return 'Clé refusée'
  if (n.includes('solde') || n.includes('credit') || n.includes('402')) return 'Solde insuffisant'
  if (n.includes('limite') || n.includes('quota') || n.includes('429')) return 'Limite atteinte'
  if (n.includes('eteint') || n.includes('inactif') || n.includes('desactive')) return 'Éteint'
  if (n.includes('injoignable') || n.includes('timeout') || n.includes('delai') || n.includes('erreur')) {
    return 'Injoignable'
  }
  if (n.includes('pret') || n === 'ok' || n.includes('disponible')) return 'Prêt'
  return etat
}

// Hôte d'une URL (sans port) ; null si illisible ou vide.
export function hoteDe(url: string): string | null {
  const propre = (url ?? '').trim()
  if (!propre) return null
  try {
    return new URL(propre).hostname.toLowerCase()
  } catch {
    return null
  }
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
  permission: 'auto', // lot 19-5 : Auto est le mode de départ
  skills_actifs: [],
  resume_matin: true,
  corpus_dossier: '',
  executions_max: 150,
  duree_max_tour: 7200,
  recherche_spontanee: true,
  classeur_actif: true,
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
  relais_modele: 'relais',
  modele_documents: '',
  fournisseurs: FOURNISSEURS_DEFAUT,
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
  { id: 'vert_sauge', nom: 'Vert sauge', couleur: '#5c7b60' },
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
  | 'modules'
  | 'agent'
  | 'navigateur'
  | 'recherche'
  | 'actualites'
  | 'monpc'
  | 'presence'
  | 'alertes'
  | 'dictee'
  | 'api'
  | 'competences'
  | 'credit'
  | 'coffre'
  | 'faq'
  | 'connecteurs'
  | 'remote'
  | 'documents'
  | 'outils'
  | 'licence'
  | 'mises-a-jour'
  | 'donner-licence'

export type Permission = 'auto' | 'lecture' | 'ecriture'

export const PERMISSIONS: Array<{ id: Permission; nom: string; description: string }> = [
  { id: 'auto', nom: 'Auto', description: 'SAM travaille tout seul ; il demande seulement avant de supprimer, modifier un de tes fichiers, envoyer ou payer.' },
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

// cyclePermission : Auto → Plan → Build → Auto (icône de la barre, Shift+Tab).
// Lot 19-5 : Auto est le mode de départ, Plan et Build restent au même endroit.
export function cyclePermission(permission: string): Permission {
  const index = PERMISSIONS.findIndex((p) => p.id === permission)
  const suivant = PERMISSIONS[(index + 1) % PERMISSIONS.length]
  return suivant?.id ?? 'auto'
}

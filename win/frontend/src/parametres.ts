// Modèle des paramètres MarexGen — miroir de src/bridge_settings.py et
// win/app.go (struct Parametres). Une seule source pour les types, les
// défauts, les libellés et les palettes d'accent.

import type { Samagent } from './samagent'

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
  collectes_actives?: boolean // lot 19-50 : SAM se sert des collectes du PC (défaut oui)
  meta_ouverte?: boolean // lot 14m : ligne de méta dépliée (défaut non)
  raisonnement?: Record<string, boolean> // lot 14m : réglage par « Fournisseur|label »
  page_sans_fenetre?: boolean // lot 14d : lire les pages sans ouvrir de fenêtre (défaut oui)
  // Lot 15 : fournisseurs et modèles d'IA.
  relais_modele?: ModeRelaisModele // modèle choisi en échec : relais (défaut) ou arrêt
  modele_documents?: string // lot 15 : « fournisseur/modèle », prêt pour le lot 18, sans effet
  fournisseurs?: Record<string, FournisseurReglage> // par id (voir FOURNISSEURS_INFO)
  samagent?: Samagent // lot 19-33 : alias nano/pro par mode, réglages avancés
  // Lot 19-51 : agents de SAM. `agents` ne garde que les changements
  // de l'utilisateur ({} = les 10 agents d'origine) ; les textes
  // d'origine, les limites et les monnaies arrivent à côté dans
  // settings_get (miroir de src/agents_reglages.py).
  agents?: AgentsChangements
  agents_defauts?: AgentsDefauts
  agents_limites?: AgentsLimites
  agents_monnaies?: string[]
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

// Lot 15 : les fournisseurs, dans l'ordre d'affichage (et de relais
// pour « En ligne » : les nouveaux après les actuels). Les IA locales
// n'entrent jamais dans le relais automatique.
export const FOURNISSEURS_INFO: FournisseurInfo[] = [
  { id: 'deepseek', nom: 'DeepSeek', groupe: 'ligne' },
  { id: 'openrouter', nom: 'OpenRouter', groupe: 'ligne' },
  { id: 'opencode', nom: 'OpenCode Go', groupe: 'ligne' },
  { id: 'llamacpp', nom: 'llama.cpp', groupe: 'pc' },
  { id: 'ollama', nom: 'Ollama', groupe: 'pc' },
  { id: 'lmstudio', nom: 'LM Studio', groupe: 'pc' },
  { id: 'strata', nom: 'Strata', groupe: 'pc' },
  { id: 'basalt', nom: 'Basalt', groupe: 'pc' },
]

// Réglage d'un fournisseur (miroir du dict « fournisseurs » du pont).
// contexte/delai : fenêtre de contexte (jetons) et délai de première
// réponse (secondes), réglables pour les IA locales ; 0 = défaut du
// fournisseur (en ligne). La clé n'est JAMAIS ici : elle vit côté Go
// (DPAPI) ou dans le coffre, le front ne voit que son indice.
export interface FournisseurReglage {
  actif: boolean
  url: string
  modeles: string[] // 2 cases au moins, 12 au plus
  contexte: number
  delai: number
}

// Défauts lot 15. DeepSeek/OpenRouter/OpenCode Go : URL et modèles
// actuels repris par le pont sans perte (vides ici = inchangés, le
// pont/Go fait foi via FournisseursEtat). IA locales éteintes.
export const FOURNISSEURS_DEFAUT: Record<string, FournisseurReglage> = {
  deepseek: { actif: true, url: '', modeles: ['deepseek-flash', 'deepseek-v4-pro'], contexte: 0, delai: 0 },
  openrouter: {
    actif: true,
    url: '',
    modeles: [
      'deepseek/deepseek-v4.1-flash-1214', 'tencent/hy4.1-flash', 'xiaomi/mimo-v2.6-flash', 'qwen/qwen3.8-flash',
      'qwen/qwen4-35b-a3b', 'minimax/minimax-m3', 'xiaomi/mimo-v2.6-pro', 'tencent/hy4',
    ],
    contexte: 0,
    delai: 0,
  },
  opencode: {
    actif: true,
    url: '',
    modeles: ['deepseek-v4.1-flash', 'hy4-flash', 'mimo-v2.6-flash', 'minimax-m3'],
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
  collectes_actives: true,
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
  { id: 'bleu', nom: 'Bleu', couleur: '#3f6fb5' },
  { id: 'violet', nom: 'Violet', couleur: '#7a63b0' },
  { id: 'vert', nom: 'Vert', couleur: '#3b8069' },
  { id: 'vert_pur', nom: 'Vert pur', couleur: '#45804f' },
  { id: 'vert_sauge', nom: 'Vert sauge', couleur: '#5c7b60' },
  { id: 'bleu_ocean', nom: 'Bleu océan', couleur: '#3a7387' },
  { id: 'jaune_or', nom: 'Jaune or', couleur: '#9a6534' },
  { id: 'rouge', nom: 'Rouge', couleur: '#b5504c' },
]

export interface Competence {
  nom: string
  description: string
}

export interface Depenses {
  total: number
  session: number
  discussion?: { tokens: number; cout: number } // gardé avec la discussion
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
  | 'agents'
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

// ── Lot 19-51 : réglages des agents (miroir de src/agents_reglages.py) ──
// On enregistre seulement ce que l'utilisateur a changé : une mise à
// jour améliore les textes d'origine sans écraser les siens. Une
// valeur fausse reprend son défaut, sans casser le reste. La sécurité
// ne dépend pas des instructions : un agent lit et cherche seulement,
// quoi qu'on écrive ici.

export type SourceAgentReglage = 'internet' | 'collectes' | 'documents'
export const SOURCES_AGENT: Array<{ id: SourceAgentReglage; nom: string }> = [
  { id: 'internet', nom: 'Internet' },
  { id: 'collectes', nom: 'Collectes' },
  { id: 'documents', nom: 'Documents du PC' },
]

// Ordre des 10 agents du brief (les dictionnaires Go trient les clés,
// l'ordre d'origine se dit donc ici ; les textes viennent du pont).
export const ORDRE_AGENTS = [
  'web', 'corpus', 'lecteur', 'logs', 'acheteur',
  'reseau', 'energie', 'copieurs', 'appels_offres', 'verificateur',
]

export interface AgentReglage {
  id: string
  actif: boolean
  nom: string
  quand: string
  instructions: string
  sources: SourceAgentReglage[]
  mots_max: number
  modele: string // 'automatique' ou 'fournisseur/identifiant'
}

export type ChampAgent = 'actif' | 'nom' | 'quand' | 'instructions' | 'sources' | 'mots_max' | 'modele'
export const CHAMPS_AGENT: ChampAgent[] = [
  'actif', 'nom', 'quand', 'instructions', 'sources', 'mots_max', 'modele',
]

export interface AgentsDefauts {
  actifs: boolean
  mode_chat: 'necessaire' | 'demande'
  monnaie: string
  agents: Record<string, AgentReglage>
}

// Seulement les changements, rien d'autre (forme enregistrée).
export interface AgentsChangements {
  actifs?: boolean
  mode_chat?: 'necessaire' | 'demande'
  monnaie?: string
  agents?: Record<string, Partial<Record<ChampAgent, unknown>>>
}

export interface AgentsLimites {
  nom: number
  quand: number
  instructions: number
  mots_max_min: number
  mots_max_max: number
  modele: number
}

export const AGENTS_LIMITES_DEFAUT: AgentsLimites = {
  nom: 40, quand: 200, instructions: 6000,
  mots_max_min: 50, mots_max_max: 1500, modele: 240,
}

export interface AgentsResolus {
  actifs: boolean
  mode_chat: 'necessaire' | 'demande'
  monnaie: string
  agents: AgentReglage[] // dans l'ordre du brief
  modifies: Record<string, ChampAgent[]> // champs changés, par agent
}

function texteReglage(valeur: unknown, maxi: number): string | null {
  if (typeof valeur !== 'string') return null
  const propre = valeur.replace(/\0/g, '').trim()
  return propre && propre.length <= maxi ? propre : null
}

function sourcesReglage(valeur: unknown): SourceAgentReglage[] | null {
  if (!Array.isArray(valeur)) return null
  const choisies = SOURCES_AGENT.map((s) => s.id).filter((id) => valeur.includes(id))
  // Une source inconnue ou en double : valeur fausse, défaut repris.
  if (choisies.length !== new Set(valeur).size) return null
  return choisies
}

function modeleReglage(valeur: unknown, limites: AgentsLimites): string | null {
  if (valeur === 'automatique') return 'automatique'
  const propre = texteReglage(valeur, limites.modele)
  if (!propre || !propre.includes('/') || /\s/.test(propre)) return null
  const [fournisseur, ...reste] = propre.split('/')
  return fournisseur && reste.join('/') ? propre : null
}

function champAgentValide(
  champ: ChampAgent, valeur: unknown, limites: AgentsLimites,
): unknown {
  switch (champ) {
    case 'actif': return typeof valeur === 'boolean' ? valeur : null
    case 'nom': return texteReglage(valeur, limites.nom)
    case 'quand': return texteReglage(valeur, limites.quand)
    case 'instructions': return texteReglage(valeur, limites.instructions)
    case 'sources': return sourcesReglage(valeur)
    case 'mots_max':
      return typeof valeur === 'number' && Number.isInteger(valeur)
        && valeur >= limites.mots_max_min && valeur <= limites.mots_max_max
        ? valeur : null
    case 'modele': return modeleReglage(valeur, limites)
  }
}

function memeValeur(a: unknown, b: unknown): boolean {
  if (Array.isArray(a) && Array.isArray(b)) {
    return a.length === b.length && a.every((v, i) => v === b[i])
  }
  return a === b
}

// Changements nettoyés : valeurs fausses, inconnues ou égales au
// défaut retirées (donc un retour à l'original efface le changement).
export function validerChangementsAgents(
  changements: AgentsChangements | undefined,
  defauts: AgentsDefauts,
  limites: AgentsLimites = AGENTS_LIMITES_DEFAUT,
  monnaies?: string[],
): AgentsChangements {
  if (!changements || typeof changements !== 'object') return {}
  const sortie: AgentsChangements = {}
  if (typeof changements.actifs === 'boolean' && changements.actifs !== defauts.actifs) {
    sortie.actifs = changements.actifs
  }
  if ((changements.mode_chat === 'necessaire' || changements.mode_chat === 'demande')
    && changements.mode_chat !== defauts.mode_chat) {
    sortie.mode_chat = changements.mode_chat
  }
  const monnaie = typeof changements.monnaie === 'string'
    ? changements.monnaie.toUpperCase() : ''
  if (monnaie && monnaie !== defauts.monnaie
    && (!monnaies || monnaies.length === 0 || monnaies.includes(monnaie))) {
    sortie.monnaie = monnaie
  }
  const agents = changements.agents
  if (agents && typeof agents === 'object') {
    const gardes: NonNullable<AgentsChangements['agents']> = {}
    for (const [id, champs] of Object.entries(agents)) {
      const origine = defauts.agents[id]
      if (!origine || !champs || typeof champs !== 'object') continue
      const propres: Partial<Record<ChampAgent, unknown>> = {}
      for (const champ of CHAMPS_AGENT) {
        if (!(champ in champs)) continue
        const valeur = champAgentValide(champ, champs[champ], limites)
        if (valeur !== null && !memeValeur(valeur, origine[champ])) {
          propres[champ] = valeur
        }
      }
      if (Object.keys(propres).length > 0) gardes[id] = propres
    }
    if (Object.keys(gardes).length > 0) sortie.agents = gardes
  }
  return sortie
}

// Réglages complets en vigueur : les défauts, les changements par-dessus.
export function resoudreAgents(
  changements: AgentsChangements | undefined,
  defauts: AgentsDefauts,
  limites: AgentsLimites = AGENTS_LIMITES_DEFAUT,
  monnaies?: string[],
): AgentsResolus {
  const propres = validerChangementsAgents(changements, defauts, limites, monnaies)
  const ids = [
    ...ORDRE_AGENTS.filter((id) => defauts.agents[id]),
    ...Object.keys(defauts.agents).filter((id) => !ORDRE_AGENTS.includes(id)).sort(),
  ]
  const modifies: Record<string, ChampAgent[]> = {}
  const agents = ids.map((id) => {
    const origine = defauts.agents[id] as AgentReglage
    const champs = propres.agents?.[id] ?? {}
    modifies[id] = CHAMPS_AGENT.filter((champ) => champ in champs)
    return { ...origine, id, sources: [...origine.sources], ...champs } as AgentReglage
  })
  return {
    actifs: propres.actifs ?? defauts.actifs,
    mode_chat: propres.mode_chat ?? defauts.mode_chat,
    monnaie: propres.monnaie ?? defauts.monnaie,
    agents,
    modifies,
  }
}

// Un réglage à la fois : nouveaux changements après la pose d'une
// valeur. Remettre la valeur d'origine efface le changement ; une
// valeur fausse ne change rien.
export function appliquerReglageAgents(
  changements: AgentsChangements | undefined,
  defauts: AgentsDefauts,
  chemin: 'actifs' | 'mode_chat' | 'monnaie' | readonly ['agents', string, ChampAgent],
  valeur: unknown,
  limites: AgentsLimites = AGENTS_LIMITES_DEFAUT,
  monnaies?: string[],
): AgentsChangements {
  const sortie = validerChangementsAgents(changements, defauts, limites, monnaies)
  if (typeof chemin === 'string') {
    return validerChangementsAgents(
      { ...sortie, [chemin]: valeur } as AgentsChangements, defauts, limites, monnaies)
  }
  const [, id, champ] = chemin
  if (!defauts.agents[id]) return sortie
  const agents = { ...(sortie.agents ?? {}) }
  agents[id] = { ...(agents[id] ?? {}), [champ]: valeur }
  return validerChangementsAgents({ ...sortie, agents }, defauts, limites, monnaies)
}

// « Revenir à l'original » : efface les changements d'un agent (les
// réglages généraux restent). La confirmation se fait à l'écran.
export function revenirOriginalAgents(
  changements: AgentsChangements | undefined,
  defauts: AgentsDefauts,
  agentId: string,
  limites: AgentsLimites = AGENTS_LIMITES_DEFAUT,
  monnaies?: string[],
): AgentsChangements {
  const sortie = validerChangementsAgents(changements, defauts, limites, monnaies)
  if (sortie.agents) {
    const agents = { ...sortie.agents }
    delete agents[agentId]
    if (Object.keys(agents).length > 0) sortie.agents = agents
    else delete sortie.agents
  }
  return sortie
}

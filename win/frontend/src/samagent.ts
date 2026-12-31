// Lot 19-33 : Samagent nano et pro. L'utilisateur choisit un alias ; derrière,
// chaque mode a son modèle principal et ses secours. Miroir de
// src/bridge_alias.py, qui valide tout.
import type { Modele } from './components/panneaux/Modeles'
import { FOURNISSEURS_INFO, type Parametres } from './parametres'

export type ModeSam = 'chat' | 'agent'
export type Alias = 'nano' | 'pro'
export type Niveau = 'eteinte' | 'auto' | 'defaut' | 'low' | 'high' | 'max'
export type Longueur = 'courte' | 'normale' | 'detaillee'

export interface ReglageAlias {
  modeles: string[] // « fournisseur/identifiant », principal d'abord
  reflexion: Niveau
}
export interface ReglageMode {
  choix: Alias
  nano: ReglageAlias
  pro: ReglageAlias
}
export interface ReglageAvance {
  sortie_max: number
  temperature: number | null
  contexte: number // 0 = automatique
  compact_auto: boolean
  compact_seuil: number
}
export interface Samagent {
  chat: ReglageMode
  agent: ReglageMode
  avance: ReglageAvance
}
export interface ReglagesSession {
  instructions?: string
  longueur?: Longueur
}

export const SAMAGENT_DEFAUT: Samagent = {
  chat: {
    choix: 'nano',
    nano: {
      modeles: ['deepseek/deepseek-flash', 'opencode/hy4-flash', 'openrouter/qwen/qwen4-35b-a3b'],
      reflexion: 'auto',
    },
    pro: {
      modeles: ['deepseek/deepseek-v4-pro', 'opencode/minimax-m3', 'openrouter/tencent/hy4'],
      reflexion: 'defaut',
    },
  },
  agent: {
    choix: 'nano',
    nano: { modeles: ['deepseek/deepseek-flash', 'opencode/deepseek-v4.1-flash'], reflexion: 'eteinte' },
    pro: { modeles: ['opencode/minimax-m3', 'deepseek/deepseek-flash'], reflexion: 'defaut' },
  },
  avance: { sortie_max: 8192, temperature: null, contexte: 0, compact_auto: true, compact_seuil: 60 },
}

export const ALIAS: readonly { id: Alias; nom: string; detail: string }[] = [
  { id: 'nano', nom: 'Samagent nano', detail: 'Rapide, pour tous les jours' },
  { id: 'pro', nom: 'Samagent pro', detail: 'Réfléchit, pour le difficile' },
]

export const NOMS_NIVEAUX: Record<Niveau, string> = {
  eteinte: 'Éteinte', auto: 'Auto', defaut: 'Défaut', low: 'Low', high: 'High', max: 'Max',
}

export const LONGUEURS: readonly { id: Longueur; nom: string }[] = [
  { id: 'courte', nom: 'Courte' }, { id: 'normale', nom: 'Normale' }, { id: 'detaillee', nom: 'Détaillée' },
]

export const lireSamagent = (parametres: Pick<Parametres, 'samagent'>): Samagent =>
  parametres.samagent ?? SAMAGENT_DEFAUT

export const lireMode = (parametres: Pick<Parametres, 'mode_agent'>): ModeSam =>
  parametres.mode_agent === 'chat' ? 'chat' : 'agent'

export const nomAlias = (alias: Alias): string => ALIAS.find((a) => a.id === alias)?.nom ?? alias

export function majAlias(
  samagent: Samagent, mode: ModeSam, alias: Alias, maj: Partial<ReglageAlias>,
): Samagent {
  return { ...samagent, [mode]: { ...samagent[mode], [alias]: { ...samagent[mode][alias], ...maj } } }
}

// Nouveau principal : l'ancien descend en premier secours, 4 modèles au plus.
export const mettreEnTete = (modeles: string[], ref: string): string[] =>
  [ref, ...modeles.filter((m) => m !== ref)].slice(0, 4)

const NOMS: Record<string, string> = {
  'deepseek-flash': 'DeepSeek Flash',
  'deepseek-v4-pro': 'DeepSeek V4 Pro',
  'deepseek-v4.1-flash': 'DeepSeek V4.1 Flash 1214',
  'deepseek-v4.1-flash-1214': 'DeepSeek V4.1 Flash 1214',
  'hy4-flash': 'Hy4.1 flash',
  'hy4.1-flash': 'Hy4.1 flash',
  hy4: 'Hy4',
  'mimo-v2.6-flash': 'MiMo-V2.6-Flash',
  'mimo-v2.6-pro': 'MiMo-V2.6-Pro',
  'minimax-m3': 'MiniMax-M3',
  'qwen3.8-flash': 'Qwen3.8 Flash',
  'qwen4-35b-a3b': 'Qwen4 35B',
}

export const fournisseurDe = (ref: string): string => ref.slice(0, ref.indexOf('/'))
export function nomModele(ref: string): string {
  const label = ref.slice(ref.indexOf('/') + 1)
  return NOMS[label.slice(label.lastIndexOf('/') + 1)] ?? label
}
export const nomFournisseur = (id: string): string =>
  FOURNISSEURS_INFO.find((f) => f.id === id)?.nom ?? id

export interface ChoixModele {
  ref: string
  nom: string
  fournisseur: string
  pret: boolean // une clé est là : le pont sait l'appeler
}

// Tous les modèles réglés chez les fournisseurs actifs, prêts ou non, plus
// ceux du pont qui n'y seraient pas.
export function choixModeles(
  parametres: Pick<Parametres, 'fournisseurs'>, modeles: Modele[] | null,
): ChoixModele[] {
  const prets = new Set((modeles ?? []).map((m) => m.ref ?? ''))
  const refs = new Set<string>()
  for (const { id } of FOURNISSEURS_INFO) {
    const reglage = parametres.fournisseurs?.[id]
    if (!reglage?.actif) continue
    for (const m of reglage.modeles) if (m) refs.add(`${id}/${m}`)
  }
  for (const ref of prets) if (ref.indexOf('/') > 0) refs.add(ref)
  return [...refs].map((ref) => ({
    ref, nom: nomModele(ref), fournisseur: fournisseurDe(ref), pret: prets.has(ref),
  }))
}

// Le modèle qui répondra : le premier de l'alias qui a une clé.
export function modeleDeLAlias(reglage: ReglageAlias, modeles: Modele[] | null): Modele | null {
  for (const ref of reglage.modeles) {
    const trouve = modeles?.find((m) => m.ref === ref)
    if (trouve) return trouve
  }
  return null
}

export function niveauxProposes(modele: Modele | null, mode: ModeSam): Niveau[] {
  const niveaux = (modele?.niveaux ?? []) as Niveau[]
  if (niveaux.length === 0 || mode === 'agent') return niveaux
  return ['eteinte', 'auto', ...niveaux.filter((n) => n !== 'eteinte')]
}

// Un niveau absent de ce modèle est envoyé comme « Défaut » par le pont.
export const niveauAffiche = (niveau: Niveau, proposes: Niveau[]): Niveau =>
  proposes.includes(niveau) || proposes.length === 0 ? niveau : 'defaut'

export interface EtatReflexion {
  actif: boolean
  disponible: boolean
  titre: string
}

export function etatReflexion(reglage: ReglageAlias, modele: Modele | null, mode: ModeSam): EtatReflexion {
  const proposes = niveauxProposes(modele, mode)
  if (proposes.length === 0) {
    return { actif: false, disponible: false, titre: 'Réflexion : pas de réglage pour ce modèle' }
  }
  const niveau = niveauAffiche(reglage.reflexion, proposes)
  const titre = niveau === 'eteinte' ? 'Réflexion éteinte : plus rapide'
    : niveau === 'auto' ? 'Réflexion Auto : seulement si nécessaire'
      : `Réflexion allumée (${NOMS_NIVEAUX[niveau]}) : plus sûr, plus lent`
  return { actif: niveau !== 'eteinte', disponible: true, titre }
}

// Bouton cerveau : éteint ↔ le réglage de départ de l'alias (ou « Défaut »).
export function basculerReflexion(samagent: Samagent, mode: ModeSam): Samagent {
  const alias = samagent[mode].choix
  const depart = SAMAGENT_DEFAUT[mode][alias].reflexion
  const allume = samagent[mode][alias].reflexion !== 'eteinte'
  return majAlias(samagent, mode, alias, {
    reflexion: allume ? 'eteinte' : depart === 'eteinte' ? 'defaut' : depart,
  })
}

export const MEMOIRE_PLEINE = 85 // % : prévenir quand le compactage est manuel

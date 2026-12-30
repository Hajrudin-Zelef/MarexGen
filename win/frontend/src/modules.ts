// Lot 19-6 : modules au choix. La liste vient du binding Go
// ModulesEtat (modules.json à la racine, liste unique) — aucune copie
// des noms, phrases et tailles ici. État inconnu (binding absent,
// chargement) = tout allumé, comme un PC sans choix enregistré.

export interface ModuleInfo {
  id: string
  nom: string
  phrase: string
  contient: string
  place: number
  allume: boolean
}

export interface ChromiumEtat {
  present: boolean
  taille: number
  telechargement: boolean
  pourcent: number
  erreur?: string
}

export interface EtatModules {
  modules: ModuleInfo[]
  profil: string
  dev: boolean
  rappels_a_venir: number
  chromium: ChromiumEtat
  erreur?: string
}

export const ETAT_MODULES_VIDE: EtatModules = {
  modules: [],
  profil: 'complet',
  dev: false,
  rappels_a_venir: 0,
  chromium: { present: false, taille: 0, telechargement: false, pourcent: 0 },
}

// Ids des modules éteints. Liste vide ou module absent = allumé.
export function modulesEteints(etat: EtatModules | null): string[] {
  if (!etat) return []
  return etat.modules.filter((m) => !m.allume).map((m) => m.id)
}

export function moduleAllume(etat: EtatModules | null, id: string): boolean {
  return !modulesEteints(etat).includes(id)
}

// Taille lisible, en français simple : « 180 Mo », « 1,2 Go ».
export function formatPlace(octets: number): string {
  if (!octets || octets <= 0) return ''
  if (octets < 1024 * 1024) return `${Math.max(1, Math.round(octets / 1024))} Ko`
  if (octets < 1024 * 1024 * 1024) {
    return `${Math.round(octets / (1024 * 1024))} Mo`
  }
  return `${(octets / (1024 * 1024 * 1024)).toFixed(1).replace('.', ',')} Go`
}

// Carte de SAM : :::carte {"type":"module-eteint","module":"documents",
// "nom":"Documents"} ::: — même forme que la carte outil-manquant.
// Le nom vient de la carte (liste unique côté pont) ; l'id est revérifié
// côté Go au clic Allumer. Forme invalide = pas une carte.
export interface CarteModuleEteint {
  module: string
  nom: string
}

export function carteModuleEteintDe(source: string): CarteModuleEteint | null {
  try {
    const d: unknown = JSON.parse(source)
    if (!d || typeof d !== 'object' || Array.isArray(d)) return null
    const objet = d as { type?: unknown; module?: unknown; nom?: unknown }
    if (objet.type !== 'module-eteint') return null
    if (typeof objet.module !== 'string' || !/^[a-z][a-z0-9-]*$/.test(objet.module)) {
      return null
    }
    const nom = typeof objet.nom === 'string' && objet.nom.trim()
      ? objet.nom.trim()
      : objet.module
    return { module: objet.module, nom }
  } catch {
    return null
  }
}

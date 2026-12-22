// Lot 12 : rappels (rappels.json, tenu par le pont ; bulles par l'app Go).

export interface Rappel {
  id: string
  quand: string // ISO avec décalage, heure locale du PC : « 2026-12-23T15:00:00+00:00 »
  texte: string
  fait: boolean
  manque: boolean
}

export function lireRappels(brut: unknown): Rappel[] {
  if (!Array.isArray(brut)) return []
  return brut
    .filter((x): x is Record<string, unknown> => typeof x === 'object' && x !== null)
    .map((r) => ({
      id: String(r.id ?? ''),
      quand: String(r.quand ?? ''),
      texte: String(r.texte ?? ''),
      fait: r.fait === true,
      manque: r.manque === true,
    }))
    .filter((r) => r.id && r.texte)
}

const JOURS = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.']

// heureRappel : lit la date telle qu'écrite (heure locale du PC), sans
// conversion de fuseau → « mar. 23/12 à 15:00 ».
export function heureRappel(quand: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/.exec(quand)
  if (!m) return quand
  const [, a, mo, j, h, mi] = m
  const jour = new Date(Number(a), Number(mo) - 1, Number(j)).getDay()
  return `${JOURS[jour] ?? ''} ${j}/${mo} à ${h}:${mi}`.trim()
}

// fusionnerRappels : ajoute les nouveaux sans doublon (même id).
export function fusionnerRappels(avant: Rappel[], nouveaux: Rappel[]): Rappel[] {
  const vus = new Set(avant.map((r) => r.id))
  return [...avant, ...nouveaux.filter((r) => !vus.has(r.id))]
}

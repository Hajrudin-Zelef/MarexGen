// Lot 18-2 C point 12 : menu de gauche en 6 entrées, rien n'est
// supprimé — les anciens volets deviennent des onglets en haut de page :
//   Accueil
//   Documents : Documents / Suivi annuel / Tableur
//   Agenda    : Tâches / Rappels (place pour Agenda/Notes du 18-4,
//               sans onglet vide pour le moment)
//   Actualités
//   Mon PC
//   Mémoire   : Mémoire / Contexte / Corpus
// Chaque page revient au dernier onglet, même après redémarrage
// (localStorage). Tous les chemins existants (raccourcis, notifications,
// résumé du matin, liens du chat, commandes SAM, aide) ouvrent le bon
// onglet via ouvrirVolet dans Chat.tsx.
import type { Rappel } from './rappels'

export type PageMenu =
  | 'accueil'
  | 'documents'
  | 'agenda'
  | 'actualites'
  | 'monpc'
  | 'memoire'

export type OngletDocuments = 'documents' | 'suivi' | 'tableur'
export type OngletAgenda = 'taches' | 'rappels'
export type OngletMemoire = 'memoire' | 'contexte' | 'corpus'

export const ONGLETS_DOCUMENTS: OngletDocuments[] = ['documents', 'suivi', 'tableur']
export const ONGLETS_AGENDA: OngletAgenda[] = ['taches', 'rappels']
export const ONGLETS_MEMOIRE: OngletMemoire[] = ['memoire', 'contexte', 'corpus']

const CLES = {
  documents: 'marexgen:onglet-documents',
  agenda: 'marexgen:onglet-agenda',
  memoire: 'marexgen:onglet-memoire',
} as const

export function lireOnglet<T extends string>(
  page: keyof typeof CLES,
  valides: readonly T[],
  defaut: T,
): T {
  try {
    const valeur = localStorage.getItem(CLES[page])
    if (valeur && (valides as readonly string[]).includes(valeur)) return valeur as T
  } catch {
    /* stockage indisponible */
  }
  return defaut
}

export function ecrireOnglet(page: keyof typeof CLES, onglet: string): void {
  try {
    localStorage.setItem(CLES[page], onglet)
  } catch {
    /* stockage indisponible */
  }
}

// Pastille Agenda : rappels échus non faits. Les tâches n'ont pas encore de
// date (lot 18-4) : les compter laisserait la pastille toujours allumée.
export function nombreRetardAgenda(
  rappels: Rappel[],
  maintenant: Date = new Date(),
): number {
  return rappels.filter((r) => {
    if (r.fait) return false
    const quand = Date.parse(r.quand)
    return Number.isFinite(quand) && quand <= maintenant.getTime()
  }).length
}

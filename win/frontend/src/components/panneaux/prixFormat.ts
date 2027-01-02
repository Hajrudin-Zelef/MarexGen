// Lot 19-56 : écritures françaises communes à la liste et au calcul.
import type { Offre } from './prixRecherche'

export interface ReglagesPrix {
  marge_pct?: number | ''
  marges_categories?: Array<{ categorie: string; marge_pct: number | '' }>
  arrondi?: number
  tva_achat_pct?: number
}

export const nombre = (v: unknown): string =>
  typeof v === 'number' && Number.isFinite(v)
    ? v.toLocaleString('fr-FR', { maximumFractionDigits: 2 })
    : '—'

// Saisie française : « 1 250,50 » vaut 1250.5 ; vide reste vide
// (ce n'est pas 0, prix.py le dit dans les étapes).
export function saisir(v: string): number | '' | null {
  const propre = v.replace(/\s/g, '').replace(',', '.')
  if (propre === '') return ''
  const n = Number(propre)
  return Number.isFinite(n) ? n : null
}

export function dateLisible(brut?: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(brut ?? '')
  return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}` : (brut ?? '')
}

export const montant = (o: Offre): string =>
  typeof o.prix !== 'number' ? 'prix à choisir'
    : typeof o.prix_xof === 'number' ? `${nombre(o.prix_xof)} FCFA`
      : `${nombre(o.prix)} ${o.devise ?? ''}`.trim()

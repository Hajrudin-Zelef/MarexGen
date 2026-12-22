// Lot 11 : état du corpus de documents (miroir de statut_corpus du pont).

export interface EtatCorpus {
  dossier: string
  fichiers: number
  morceaux: number
  pagesScannees: number
  erreurs: number
  listeErreurs: Array<{ fichier: string; erreur: string }>
  fichiersScannes: Array<{ fichier: string; pages: number }>
  derniere: string
  enCours: boolean
  aJour: boolean
  erreur: string
}

export interface ResultatCorpus {
  fichier: string
  page: number | null
  section: string
  extrait: string
}

function nombre(v: unknown): number {
  const n = Number(v)
  return Number.isFinite(n) ? n : 0
}

function objets(v: unknown): Array<Record<string, unknown>> {
  return Array.isArray(v) ? v.filter((x): x is Record<string, unknown> => typeof x === 'object' && x !== null) : []
}

export function lireEtatCorpus(brut: unknown): EtatCorpus | null {
  if (typeof brut !== 'object' || brut === null) return null
  const d = brut as Record<string, unknown>
  return {
    dossier: String(d.dossier ?? ''),
    fichiers: nombre(d.fichiers),
    morceaux: nombre(d.morceaux),
    pagesScannees: nombre(d.pages_scannees),
    erreurs: nombre(d.erreurs),
    listeErreurs: objets(d.liste_erreurs).map((e) => ({ fichier: String(e.fichier ?? ''), erreur: String(e.erreur ?? '') })),
    fichiersScannes: objets(d.fichiers_scannes).map((e) => ({ fichier: String(e.fichier ?? ''), pages: nombre(e.pages) })),
    derniere: String(d.derniere_indexation ?? ''),
    enCours: Boolean(d.en_cours),
    aJour: Boolean(d.a_jour),
    erreur: String(d.erreur ?? ''),
  }
}

export function lireResultatsCorpus(brut: unknown): ResultatCorpus[] {
  return objets(brut).map((r) => ({
    fichier: String(r.fichier ?? ''),
    page: typeof r.page === 'number' ? r.page : null,
    section: String(r.section ?? ''),
    extrait: String(r.extrait ?? ''),
  }))
}

// dateLisible : « 22/12/2026 à 21:40 » depuis l'ISO du pont ('' si absent).
export function dateLisible(iso: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const deux = (n: number) => String(n).padStart(2, '0')
  return `${deux(d.getDate())}/${deux(d.getMonth() + 1)}/${d.getFullYear()} à ${deux(d.getHours())}:${deux(d.getMinutes())}`
}

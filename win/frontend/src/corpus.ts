// Lot 11 : état du corpus de documents (miroir de statut_corpus du pont).

// Lot 19-50 : les collectes de l'utilisateur, copiées sur ce PC.
export interface EtatCollectes {
  fiches: number
  total: number
  reste: number
  prete: boolean
  enCours: boolean
  derniere: string
  erreur: string
}

export interface EtatCorpus {
  collectes?: EtatCollectes | null // null = pas de copie sur ce PC
  dossier: string
  parDefaut: boolean
  sousDossiers: Array<{ nom: string; fichiers: number; morceaux: number }>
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
  dossier: string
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
  const c = (typeof d.collectes === 'object' && d.collectes !== null ? d.collectes : {}) as Record<string, unknown>
  return {
    collectes: c.presentes === true ? {
      fiches: nombre(c.fiches),
      total: nombre(c.total),
      reste: nombre(c.reste),
      prete: c.prete === true,
      enCours: c.en_cours === true,
      derniere: String(c.mise_a_jour ?? ''),
      erreur: String(c.erreur ?? ''),
    } : null,
    dossier: String(d.dossier ?? ''),
    parDefaut: Boolean(d.par_defaut),
    sousDossiers: objets(d.sous_dossiers).map((s) => ({
      nom: String(s.nom ?? ''),
      fichiers: nombre(s.fichiers),
      morceaux: nombre(s.morceaux),
    })),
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
    dossier: String(r.dossier ?? ''),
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

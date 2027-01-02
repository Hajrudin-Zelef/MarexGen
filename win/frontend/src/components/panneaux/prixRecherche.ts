// Lot 19-56 : la recherche de prix vit hors de l'écran. Elle continue et
// reste là quand on change de volet ; chaque site s'affiche dès sa réponse.
import { useSyncExternalStore } from 'react'
import { app, souscrire } from '../../wails'

export interface Offre {
  id?: string
  cle?: string
  designation: string
  marque?: string
  reference?: string
  fournisseur?: string
  url?: string
  prix?: number | null
  devise?: string
  taxe?: string
  exacte?: boolean
  a_partir_de?: boolean
  a_choisir?: boolean
  a_verifier?: boolean
  stock?: string
  delai?: string
  date?: string
  lu_par?: string
  prix_xof?: number | null
  taux?: number | null
  taux_date?: string
  conversion_erreur?: string
  evolution_pct?: number | null
  a_reverifier?: boolean
}

export type EtatSite = 'attente' | 'prix' | 'rien' | 'sans_prix' | 'illisible' | 'refuse' | 'erreur'
export interface SiteLu { site: string; url: string; etat: EtatSite; raison?: string }
export interface Contact { site: string; url: string }

export interface Recherche {
  mots: string
  occupe: boolean
  faite: boolean
  erreur: string
  offres: Offre[]
  anciennes: Offre[]
  sites: SiteLu[]
  total: number
  contacter: Contact[]
  date: string
}

const VIDE: Recherche = {
  mots: '', occupe: false, faite: false, erreur: '', offres: [], anciennes: [],
  sites: [], total: 0, contacter: [], date: '',
}

// Ancienne appli sans le binding : erreur claire, pas d'exception.
export const prixOutil = (
  commande: string, donnees: Record<string, unknown>,
): Promise<Record<string, any>> =>
  typeof app.PrixOutil === 'function'
    ? app.PrixOutil(commande, donnees)
    : Promise.resolve({ erreur: "Prix indisponibles dans cette version de l'application." })

let etat = VIDE
let numero = 0
const ecouteurs = new Set<() => void>()
const poser = (suite: Partial<Recherche>) => {
  etat = { ...etat, ...suite }
  ecouteurs.forEach((prevenir) => prevenir())
}
const ecouter = (prevenir: () => void) => {
  ecouteurs.add(prevenir)
  return () => { ecouteurs.delete(prevenir) }
}

export const useRecherche = (): Recherche => useSyncExternalStore(ecouter, () => etat)
export const viderRecherche = () => { numero++; poser(VIDE) }

const liste = <T,>(v: unknown): T[] => (Array.isArray(v) ? v as T[] : [])

// Ce qui répond exactement d'abord, puis le moins cher (comme prix.py).
const rang = (o: Offre) => [o.exacte === false ? 1 : 0, o.prix_xof ?? Infinity] as const
export const trier = (offres: Offre[]): Offre[] => [...offres].sort((a, b) => {
  const [ea, pa] = rang(a)
  const [eb, pb] = rang(b)
  return ea - eb || (pa === pb ? 0 : pa - pb)
})

export const ajouterOffres = (nouvelles: Offre[]) => poser({ offres: trier([...etat.offres, ...nouvelles]) })

// ── dernières recherches (confort de ce PC seulement) ──
const CLE_RECENTES = 'marexgen.prix.recherches'
export const recherchesRecentes = (): string[] => {
  try {
    return liste<unknown>(JSON.parse(localStorage.getItem(CLE_RECENTES) ?? '[]'))
      .filter((m): m is string => typeof m === 'string').slice(0, 6)
  } catch {
    return []
  }
}
const memoriser = (mots: string) => {
  const autres = recherchesRecentes().filter((m) => m.toLowerCase() !== mots.toLowerCase())
  try {
    localStorage.setItem(CLE_RECENTES, JSON.stringify([mots, ...autres].slice(0, 6)))
  } catch { /* stockage refusé : la recherche marche quand même */ }
}

// Le prix le plus récent de chaque produit chez chaque fournisseur.
const derniers = (offres: Offre[]): Offre[] => {
  const vus = new Set<string>()
  return offres.filter((o) => {
    const cle = `${o.cle}|${o.fournisseur}`
    if (typeof o.prix !== 'number' || vus.has(cle)) return false
    vus.add(cle)
    return true
  }).slice(0, 8)
}

// Chaque prix lu entre dans l'historique, qui rend la hausse ou la baisse.
const garder = async (trouvees: Offre[]): Promise<Offre[]> => {
  const complets = trouvees.filter((o) => typeof o.prix === 'number' && o.url && o.devise)
  if (complets.length === 0) return trouvees
  const r = await prixOutil('noter', { offres: complets }).catch(() => ({}) as Record<string, any>)
  if (!Array.isArray(r.offres) || r.offres.length !== complets.length) return trouvees
  return trouvees.map((o) => {
    const i = complets.indexOf(o)
    return i < 0 ? o : { ...o, evolution_pct: r.offres[i].evolution_pct }
  })
}

const suivre = (suivi: string): (() => void) => {
  try {
    return souscrire('prix:suivi', (ligne) => {
      if (ligne?.suivi !== suivi || !etat.occupe) return
      const { sites, site, sites_total, a_contacter } = ligne.etape ?? {}
      if (Array.isArray(sites))
        poser({ sites, total: Number(sites_total) || 0, contacter: liste<Contact>(a_contacter) })
      else if (site)
        poser({
          sites: etat.sites.map((s) => (s.site === site.site ? { ...s, ...site, offres: undefined } : s)),
          offres: trier([...etat.offres, ...liste<Offre>(site.offres)]),
        })
    })
  } catch {
    return () => undefined              // hors de l'appli : tout arrive à la fin
  }
}

export async function lancerRecherche(demande: string): Promise<void> {
  const mots = demande.trim()
  if (!mots) return
  const n = ++numero
  const courante = () => n === numero
  memoriser(mots)
  poser({ ...VIDE, mots, occupe: true })
  const arreter = suivre(String(n))
  void prixOutil('historique', { mots }).then((r) => {
    if (courante()) poser({ anciennes: derniers(liste<Offre>(r.offres)) })
  }).catch(() => undefined)
  try {
    const r = await prixOutil('chercher', { mots, suivi: String(n) })
    if (!courante()) return
    if (r.erreur) {
      // Des prix déjà affichés restent : ils sont bons.
      poser({
        occupe: false, erreur: String(r.erreur), faite: etat.offres.length > 0,
        sites: etat.sites.map((s) => (s.etat === 'attente'
          ? { ...s, etat: 'erreur', raison: "n'a pas répondu à temps" } : s)),
      })
      return
    }
    const sites: SiteLu[] = Array.isArray(r.sites) ? r.sites : [
      ...liste<Contact>(r.a_ouvrir).map((s) => ({ ...s, etat: 'refuse' as const, raison: 'refuse la lecture automatique' })),
      ...liste<{ site: string; erreur: string }>(r.erreurs)
        .map((s) => ({ site: s.site, url: '', etat: 'erreur' as const, raison: s.erreur })),
    ]
    const offres = trier(liste<Offre>(r.offres))
    poser({
      occupe: false, faite: true, offres, sites, total: Number(r.sites_total) || 0,
      contacter: liste<Contact>(r.a_contacter), date: String(r.date_lecture ?? ''),
    })
    const gardees = await garder(offres)
    // Un prix a pu être ajouté à la main entre-temps : ne pas l'effacer.
    if (courante())
      poser({ offres: etat.offres.map((o) => { const i = offres.indexOf(o); return i < 0 ? o : gardees[i]! }) })
  } catch {
    if (courante()) poser({ occupe: false, erreur: 'La recherche a échoué, réessaie.' })
  } finally {
    // Une recherche plus récente a repris l'abonnement : ne pas le couper.
    if (courante()) arreter()
  }
}

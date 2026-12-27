// Lot 18-2 G : logique pure des listes (affichage Détail / Liste /
// Miniatures, pages). Un seul endroit pour toutes les listes longues :
// documents créés, brouillons, suivi, produits, clients, classeurs,
// Actualités, Mémoire, Agenda. Pas les conversations, pas la grille
// du Tableur.

export type AffichageListe = 'detail' | 'liste' | 'miniatures'

export const PAR_PAGE_CHOIX = [10, 50, 100, 200] as const
export const PAR_PAGE_DEFAUT = 50

export interface ChoixListe {
  affichage: AffichageListe
  parPage: number
}

export function choixListeValide(
  brut: unknown,
  miniatures: boolean,
  defaut: AffichageListe = 'liste',
): ChoixListe {
  const o = (brut ?? {}) as Partial<ChoixListe>
  const affichage: AffichageListe =
    o.affichage === 'detail' ||
    o.affichage === 'liste' ||
    (o.affichage === 'miniatures' && miniatures)
      ? o.affichage
      : defaut === 'miniatures' && !miniatures
        ? 'liste'
        : defaut
  const parPage = (PAR_PAGE_CHOIX as readonly number[]).includes(
    Number(o.parPage),
  )
    ? Number(o.parPage)
    : PAR_PAGE_DEFAUT
  return { affichage, parPage }
}

export function lireChoixListe(
  cle: string,
  miniatures: boolean,
  defaut: AffichageListe = 'liste',
): ChoixListe {
  try {
    return choixListeValide(
      JSON.parse(localStorage.getItem(`marexgen:liste:${cle}`) ?? 'null'),
      miniatures,
      defaut,
    )
  } catch {
    return choixListeValide(null, miniatures, defaut)
  }
}

export function ecrireChoixListe(cle: string, choix: ChoixListe): void {
  try {
    localStorage.setItem(`marexgen:liste:${cle}`, JSON.stringify(choix))
  } catch {
    // Stockage indisponible : le choix vaut pour la session.
  }
}

export interface PageListe {
  page: number // page effective (bornée), à partir de 1
  pages: number // nombre de pages (1 au moins)
  debut: number // premier élément affiché, à partir de 1 (0 si vide)
  fin: number // dernier élément affiché (0 si vide)
  total: number
  visible: boolean // la barre des pages s'affiche (> 10 éléments)
}

// Borne la page : après la suppression du dernier élément d'une page,
// on retombe sur la page précédente, jamais sur une page vide.
export function paginer(total: number, page: number, parPage: number): PageListe {
  const pages = Math.max(1, Math.ceil(total / parPage))
  const effective = Math.min(Math.max(1, Math.floor(page) || 1), pages)
  return {
    page: effective,
    pages,
    debut: total === 0 ? 0 : (effective - 1) * parPage + 1,
    fin: Math.min(total, effective * parPage),
    total,
    visible: total > 10,
  }
}

export function tranchePage<T>(items: T[], page: number, parPage: number): T[] {
  const p = paginer(items.length, page, parPage)
  return items.slice(p.debut === 0 ? 0 : p.debut - 1, p.fin)
}

// Taille lisible : « 812 o », « 45 Ko », « 1,2 Mo ».
export function formaterTaille(octets: unknown): string {
  const n = Number(octets)
  if (!Number.isFinite(n) || n < 0) return '—'
  if (n < 1024) return `${Math.round(n)} o`
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} Ko`
  const mo = n / (1024 * 1024)
  return `${mo.toFixed(mo < 10 ? 1 : 0).replace('.', ',')} Mo`
}

// Recherche simple, sans accents ni casse, tous les mots.
export function correspondRecherche(texte: string, recherche: string): boolean {
  const cle = (t: string) =>
    t
      .normalize('NFD')
      .replace(/\p{M}/gu, '')
      .toLowerCase()
  const cible = cle(texte)
  return cle(recherche)
    .split(/\s+/)
    .filter(Boolean)
    .every((mot) => cible.includes(mot))
}

// Date affichée 26/12/2026, quelle que soit la forme reçue.
export function formaterDateListe(brut: unknown): string {
  const texte = String(brut ?? '').trim()
  const iso = /^(\d{4})-(\d{2})-(\d{2})/.exec(texte)
  return iso ? `${iso[3]}/${iso[2]}/${iso[1]}` : texte
}

// Lot 18-2 D : outils purs du volet Tableur (bordures, palette, catalogue de
// fonctions, données, vérification, impression). Aucun calcul de formule ici :
// le moteur reste tableur.ts.
import {
  ajusterFormuleInsertion, analyserRef, analyserSaisie, colonneLettres, formaterValeur,
  referencesFormule, refTexte,
  type Bord, type Bordures, type Cellule, type Classeur, type Feuille, type PageFeuille,
  type ResultatCellule, type StyleCellule,
} from './tableur'

export interface Plage { c1: number; l1: number; c2: number; l2: number }
export const textePlage = (p: Plage): string =>
  p.c1 === p.c2 && p.l1 === p.l2 ? refTexte(p.c1, p.l1) : `${refTexte(p.c1, p.l1)}:${refTexte(p.c2, p.l2)}`
export function lirePlage(texte: string): Plage | null {
  const [a, b] = texte.replace(/\$/g, '').split(':')
  const ra = analyserRef(a ?? ''), rb = b ? analyserRef(b) : ra
  if (!ra || !rb) return null
  return {
    c1: Math.min(ra.col, rb.col), l1: Math.min(ra.ligne, rb.ligne),
    c2: Math.max(ra.col, rb.col), l2: Math.max(ra.ligne, rb.ligne),
  }
}
export const dansPlage = (p: Plage, c: number, l: number): boolean =>
  c >= p.c1 && c <= p.c2 && l >= p.l1 && l <= p.l2

export function bornes(f: Feuille): { maxCol: number; maxLigne: number } {
  let maxCol = 0, maxLigne = 0
  for (const [ref, c] of Object.entries(f.cellules)) {
    if (!c.f && (c.v === null || c.v === undefined || c.v === '') && !c.style && !c.note) continue
    const r = analyserRef(ref)
    if (r) { maxCol = Math.max(maxCol, r.col); maxLigne = Math.max(maxLigne, r.ligne) }
  }
  return { maxCol, maxLigne }
}

// ── bordures ────────────────────────────────────────────────────────────────
export const CHOIX_BORDURES = [
  ['bas', 'Bordure en bas'], ['haut', 'Bordure en haut'],
  ['gauche', 'Bordure à gauche'], ['droite', 'Bordure à droite'],
  ['aucune', 'Aucune bordure'], ['toutes', 'Toutes les bordures'],
  ['contour', 'Bordures extérieures'], ['contour-epais', 'Bordures extérieures épaisses'],
  ['bas-double', 'Bordure double en bas'], ['bas-epais', 'Bordure épaisse en bas'],
  ['haut-bas', 'Bordures en haut et en bas'], ['haut-bas-double', 'En haut, et double en bas (total)'],
] as const
export type ChoixBordure = (typeof CHOIX_BORDURES)[number][0]
const FIN: Bord = { s: 'fin' }
export function cotes(style?: StyleCellule): Bordures {
  if (style?.bordures) return style.bordures
  return style?.bordure ? { g: FIN, d: FIN, h: FIN, b: FIN } : {}
}
export function appliquerBordure(f: Feuille, p: Plage, choix: ChoixBordure, couleur?: string): Feuille {
  const cellules = { ...f.cellules }
  const trait = (s: Bord['s']): Bord => (couleur ? { s, c: couleur } : { s })
  const poser = (c: number, l: number, cote: keyof Bordures, bord?: Bord) => {
    if (c < 1 || l < 1) return
    const ref = refTexte(c, l), avant = cellules[ref]
    if (!avant && !bord) return
    const bordures: Bordures = { ...cotes(avant?.style) }
    if (bord) bordures[cote] = bord
    else delete bordures[cote]
    const style: StyleCellule = { ...avant?.style, bordures }
    delete style.bordure
    if (!Object.keys(bordures).length) delete style.bordures
    cellules[ref] = { ...(avant ?? { v: null }), style }
  }
  for (let l = p.l1; l <= p.l2; l++)
    for (let c = p.c1; c <= p.c2; c++) {
      if (choix === 'aucune') { for (const k of ['g', 'd', 'h', 'b'] as const) poser(c, l, k); continue }
      if (choix === 'toutes') { for (const k of ['g', 'd', 'h', 'b'] as const) poser(c, l, k, trait('fin')); continue }
      const contour = choix === 'contour' || choix === 'contour-epais'
      const s: Bord['s'] = choix === 'contour-epais' ? 'epais' : 'fin'
      if (l === p.l1 && (contour || choix === 'haut' || choix.startsWith('haut-bas'))) poser(c, l, 'h', trait(s))
      if (c === p.c1 && (contour || choix === 'gauche')) poser(c, l, 'g', trait(s))
      if (c === p.c2 && (contour || choix === 'droite')) poser(c, l, 'd', trait(s))
      if (l === p.l2 && (contour || choix.startsWith('bas') || choix.startsWith('haut-bas')))
        poser(c, l, 'b', trait(choix.endsWith('double') ? 'double' : choix === 'bas-epais' ? 'epais' : s))
    }
  if (choix === 'aucune') {
    // Le trait d'une voisine se verrait encore sur le bord commun.
    for (let l = p.l1; l <= p.l2; l++) { poser(p.c1 - 1, l, 'd'); poser(p.c2 + 1, l, 'g') }
    for (let c = p.c1; c <= p.c2; c++) { poser(c, p.l1 - 1, 'b'); poser(c, p.l2 + 1, 'h') }
  }
  return { ...f, cellules }
}
const EPAISSEUR: Record<Bord['s'], string> = { fin: '1px solid', epais: '2.5px solid', double: '3px double' }
export const cssBord = (b: Bord | undefined, defaut: string): string | undefined =>
  b ? `${EPAISSEUR[b.s]} ${teinte(b.c) ?? defaut}` : undefined
export function teinte(couleur?: string): string | undefined {
  const t = String(couleur ?? '').replace(/^#/, '')
  return /^[0-9a-f]{6}$/i.test(t) ? `#${t}` : undefined
}

// ── palette : dix teintes et leurs nuances, puis dix couleurs franches ──────
const BASES = ['#ffffff', '#000000', '#eae6da', '#1f4570', '#3f78b5', '#bd4b46', '#8fae4e', '#7a609b', '#3f9fb4', '#e58a3c']
const melanger = (a: string, b: string, t: number): string =>
  '#' + [1, 3, 5].map((i) => Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - t) + parseInt(b.slice(i, i + 2), 16) * t)
    .toString(16).padStart(2, '0')).join('')
const nuances = (c: string, i: number): string[] =>
  i === 0 ? [0.05, 0.15, 0.25, 0.35, 0.5].map((t) => melanger(c, '#000000', t))
    : i === 1 ? [0.5, 0.35, 0.25, 0.15, 0.05].map((t) => melanger(c, '#ffffff', t))
      : [...[0.85, 0.65, 0.4].map((t) => melanger(c, '#ffffff', t)), ...[0.25, 0.5].map((t) => melanger(c, '#000000', t))]
const parColonne = BASES.map(nuances)
export const PALETTE = {
  theme: BASES,
  nuances: [0, 1, 2, 3, 4].flatMap((l) => parColonne.map((col) => col[l]!)),
  standard: ['#c00000', '#ff0000', '#ffc000', '#ffff00', '#92d050', '#00b050', '#00b0f0', '#0070c0', '#002060', '#7030a0'],
}
export const POLICES = ['Arial', 'Calibri', 'Cambria', 'Courier New', 'Georgia', 'Segoe UI', 'Tahoma', 'Times New Roman', 'Trebuchet MS', 'Verdana']
export const TAILLES = [8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 36, 48]

// ── catalogue : seulement des fonctions que le moteur calcule ───────────────
export interface Fonction { nom: string; aide: string; args: string[]; exemple: string }
const fn = (nom: string, aide: string, args: string, exemple: string): Fonction =>
  ({ nom, aide, args: args ? args.split('|') : [], exemple })
export const CATALOGUE: Record<string, Fonction[]> = {
  Maths: [
    fn('SOMME', 'Additionne les nombres d’une plage', 'Cases à additionner', 'SOMME(D2:D9)'),
    fn('SOMME.SI', 'Additionne seulement ce qui respecte une condition', 'Cases à tester|Condition, ex. "Payé"|Cases à additionner', 'SOMME.SI(B2:B9;"Payé";D2:D9)'),
    fn('SOMME.SI.ENS', 'Additionne avec deux conditions', 'Cases à additionner|Cases à tester 1|Condition 1|Cases à tester 2 (facultatif)|Condition 2 (facultatif)', 'SOMME.SI.ENS(D2:D9;B2:B9;"Payé")'),
    fn('SOMMEPROD', 'Multiplie deux plages ligne par ligne puis additionne', 'Première plage, ex. quantités|Deuxième plage, ex. prix', 'SOMMEPROD(B2:B9;C2:C9)'),
    fn('MOYENNE', 'Calcule la moyenne', 'Cases', 'MOYENNE(D2:D9)'),
    fn('MIN', 'Donne le plus petit nombre', 'Cases', 'MIN(D2:D9)'),
    fn('MAX', 'Donne le plus grand nombre', 'Cases', 'MAX(D2:D9)'),
    fn('NB', 'Compte les cases qui contiennent un nombre', 'Cases', 'NB(D2:D9)'),
    fn('NBVAL', 'Compte les cases qui ne sont pas vides', 'Cases', 'NBVAL(A2:A9)'),
    fn('NB.SI', 'Compte les cases qui respectent une condition', 'Cases à tester|Condition, ex. ">1000"', 'NB.SI(D2:D9;">1000")'),
    fn('NB.SI.ENS', 'Compte avec deux conditions', 'Cases à tester 1|Condition 1|Cases à tester 2 (facultatif)|Condition 2 (facultatif)', 'NB.SI.ENS(B2:B9;"Payé")'),
    fn('ARRONDI', 'Arrondit au plus proche', 'Nombre|Chiffres après la virgule, 0 pour un entier', 'ARRONDI(D2;0)'),
    fn('ARRONDI.SUP', 'Arrondit toujours vers le haut', 'Nombre|Chiffres après la virgule', 'ARRONDI.SUP(D2;0)'),
    fn('ARRONDI.INF', 'Arrondit toujours vers le bas', 'Nombre|Chiffres après la virgule', 'ARRONDI.INF(D2;0)'),
    fn('ENT', 'Garde la partie entière', 'Nombre', 'ENT(D2)'),
    fn('ABS', 'Enlève le signe moins', 'Nombre', 'ABS(D2)'),
    fn('MOD', 'Donne le reste d’une division', 'Nombre|Diviseur', 'MOD(D2;12)'),
  ],
  Logique: [
    fn('SI', 'Choisit entre deux résultats selon une condition', 'Condition, ex. D2>1000|Résultat si c’est vrai|Résultat si c’est faux', 'SI(D2>1000;"Grand";"Petit")'),
    fn('SI.CONDITIONS', 'Essaie plusieurs conditions dans l’ordre', 'Condition 1|Résultat 1|Condition 2|Résultat 2', 'SI.CONDITIONS(D2>1000;"Grand";VRAI;"Petit")'),
    fn('SIERREUR', 'Remplace une erreur par ce que tu veux', 'Calcul|À afficher en cas d’erreur', 'SIERREUR(D2/B2;0)'),
    fn('ET', 'Vrai si toutes les conditions sont vraies', 'Condition 1|Condition 2', 'ET(D2>0;B2>0)'),
    fn('OU', 'Vrai si au moins une condition est vraie', 'Condition 1|Condition 2', 'OU(D2>0;B2>0)'),
    fn('NON', 'Inverse vrai et faux', 'Condition', 'NON(D2>0)'),
    fn('ESTVIDE', 'Vrai si la case est vide', 'Case', 'ESTVIDE(A2)'),
  ],
  Texte: [
    fn('CONCAT', 'Colle plusieurs textes', 'Texte 1|Texte 2|Texte 3 (facultatif)', 'CONCAT(A2;" ";B2)'),
    fn('GAUCHE', 'Prend les premières lettres', 'Texte|Nombre de lettres', 'GAUCHE(A2;3)'),
    fn('DROITE', 'Prend les dernières lettres', 'Texte|Nombre de lettres', 'DROITE(A2;3)'),
    fn('STXT', 'Prend des lettres au milieu', 'Texte|À partir de la lettre n°|Nombre de lettres', 'STXT(A2;2;3)'),
    fn('NBCAR', 'Compte les lettres', 'Texte', 'NBCAR(A2)'),
    fn('MAJUSCULE', 'Met en majuscules', 'Texte', 'MAJUSCULE(A2)'),
    fn('MINUSCULE', 'Met en minuscules', 'Texte', 'MINUSCULE(A2)'),
    fn('SUPPRESPACE', 'Enlève les espaces en trop', 'Texte', 'SUPPRESPACE(A2)'),
    fn('TEXTE', 'Écrit un nombre ou une date sous une forme choisie', 'Nombre ou date|Forme, ex. "jj/mm/aaaa"', 'TEXTE(A2;"jj/mm/aaaa")'),
  ],
  Date: [
    fn('AUJOURDHUI', 'Donne la date du jour', '', 'AUJOURDHUI()'),
    fn('DATE', 'Fabrique une date', 'Année|Mois|Jour', 'DATE(2027;1;15)'),
    fn('JOURS', 'Compte les jours entre deux dates', 'Date de fin|Date de début', 'JOURS(B2;A2)'),
    fn('NB.JOURS.OUVRES', 'Compte les jours ouvrés entre deux dates', 'Date de début|Date de fin', 'NB.JOURS.OUVRES(A2;B2)'),
    fn('ANNEE', 'Donne l’année d’une date', 'Date', 'ANNEE(A2)'),
    fn('MOIS', 'Donne le mois d’une date', 'Date', 'MOIS(A2)'),
    fn('JOUR', 'Donne le jour d’une date', 'Date', 'JOUR(A2)'),
  ],
  Recherche: [
    fn('RECHERCHEX', 'Cherche une valeur et rend celle d’en face', 'Valeur cherchée|Cases où chercher|Cases à rendre|Si rien n’est trouvé (facultatif)', 'RECHERCHEX(A2;F2:F9;G2:G9;"Absent")'),
    fn('RECHERCHEV', 'Cherche dans la première colonne d’un tableau', 'Valeur cherchée|Tableau|Numéro de la colonne à rendre|FAUX pour une valeur exacte', 'RECHERCHEV(A2;F2:G9;2;FAUX)'),
    fn('INDEX', 'Donne la case à une position', 'Plage|Numéro de ligne|Numéro de colonne (facultatif)', 'INDEX(A2:C9;3;2)'),
    fn('EQUIV', 'Donne la position d’une valeur', 'Valeur cherchée|Cases où chercher|0 pour une valeur exacte', 'EQUIV(A2;F2:F9;0)'),
  ],
}
export const TOUTES_FONCTIONS = Object.values(CATALOGUE).flat()
export function formuleAssistee(nom: string, args: string[]): string {
  const remplis = args.map((a) => a.trim())
  while (remplis.length && remplis.at(-1) === '') remplis.pop()
  // Un mot simple est un texte : l'entourer évite #NOM? sans que l'on y pense.
  return `${nom}(${remplis.map((a) =>
    /^[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ '’-]*$/.test(a) && !/^(VRAI|FAUX)$/i.test(a) ? `"${a}"`
      : /^(<=|>=|<>|<|>|=)\s*[^"]+$/.test(a) ? `"${a}"` : a).join(';')})`
}

// ── repères : cases utilisées, cases qui dépendent ──────────────────────────
export function casesUtilisees(f: Feuille, ref: string): Plage[] {
  const formule = f.cellules[ref]?.f
  if (!formule) return []
  return referencesFormule(formule)
    .filter((r) => r.feuille === null || r.feuille.toLowerCase() === f.nom.toLowerCase())
    .map((r) => ({
      c1: Math.min(r.r1.col, r.r2?.col ?? r.r1.col), l1: Math.min(r.r1.ligne, r.r2?.ligne ?? r.r1.ligne),
      c2: Math.max(r.r1.col, r.r2?.col ?? r.r1.col), l2: Math.max(r.r1.ligne, r.r2?.ligne ?? r.r1.ligne),
    }))
}
export function casesDependantes(f: Feuille, ref: string): Plage[] {
  const r = analyserRef(ref)
  if (!r) return []
  return Object.keys(f.cellules)
    .filter((autre) => casesUtilisees(f, autre).some((p) => dansPlage(p, r.col, r.ligne)))
    .map((autre) => lirePlage(autre)!)
}

// ── lignes et colonnes : tout ce qui vise une position suit ─────────────────
export function insererRetirer(
  classeur: Classeur, axe: 'ligne' | 'colonne', position: number, quantite: number,
): Classeur {
  const active = classeur.feuilles[classeur.feuilleActive]!
  const suivre = (n: number): number | null =>
    quantite < 0 && n >= position && n < position - quantite ? null : n >= position ? n + quantite : n
  const plage = (p: string): string | null => {
    const a = ajusterFormuleInsertion(p, axe, position, quantite)
    return a.includes('#REF!') ? null : a
  }
  const cles = <T,>(o?: Record<number, T>): Record<number, T> | undefined => o && Object.fromEntries(
    Object.entries(o).flatMap(([k, v]) => {
      if (!/^\d+$/.test(k)) return [] // largeurs en lettres : doublons des clés en numéros
      const n = suivre(Number(k))
      return n === null ? [] : [[n, v] as const]
    })) as Record<number, T>
  return {
    ...classeur,
    feuilles: classeur.feuilles.map((f) => {
      const cellules: Record<string, Cellule> = {}
      for (const [ref, cellule] of Object.entries(f.cellules)) {
        const r = analyserRef(ref)!
        const n = f === active ? suivre(axe === 'ligne' ? r.ligne : r.col) : 0
        if (n === null) continue
        const c = { ...cellule }
        if (c.f) {
          const ajustee = ajusterFormuleInsertion(c.f, axe, position, quantite, f.nom, active.nom)
          if (ajustee !== c.f) { c.f = ajustee; delete c.f_excel }
        }
        cellules[f !== active ? ref : axe === 'ligne' ? refTexte(r.col, n) : refTexte(n, r.ligne)] = c
      }
      if (f !== active) return { ...f, cellules }
      const zone = f.page?.zone ? plage(f.page.zone) : null
      return {
        ...f, cellules,
        fusions: f.fusions?.map(plage).filter((p): p is string => !!p),
        listes: f.listes?.flatMap((x) => { const p = plage(x.plage); return p ? [{ ...x, plage: p }] : [] }),
        page: f.page && { ...f.page, zone: zone ?? undefined },
        ...(axe === 'ligne' ? { hauteurs: cles(f.hauteurs) } : { largeurs: cles(f.largeurs), filtres: cles(f.filtres) }),
      }
    }),
  }
}

// ── données ─────────────────────────────────────────────────────────────────
const affichee = (f: Feuille, res: Map<string, ResultatCellule>, c: number, l: number): string => {
  const ref = refTexte(c, l)
  return formaterValeur(res.get(`${f.nom}!${ref}`) ?? { valeur: null }, f.cellules[ref]?.style)
}
export function valeursColonne(f: Feuille, res: Map<string, ResultatCellule>, c: number): string[] {
  const vues = new Set<string>()
  for (let l = 2; l <= bornes(f).maxLigne; l++) vues.add(affichee(f, res, c, l))
  return [...vues].sort((a, b) => a.localeCompare(b, 'fr', { numeric: true, sensitivity: 'base' }))
}
export function lignesFiltrees(f: Feuille, res: Map<string, ResultatCellule>, total: number): number[] {
  const actifs = Object.entries(f.filtres ?? {}).map(([c, v]) => [Number(c), new Set(v)] as const)
  const { maxLigne } = bornes(f)
  const lignes: number[] = []
  for (let l = 1; l <= total; l++)
    if (!f.filtre || l === 1 || l > maxLigne || actifs.every(([c, v]) => v.has(affichee(f, res, c, l)))) lignes.push(l)
  return lignes
}
export function lignesEnDouble(f: Feuille, res: Map<string, ResultatCellule>, p: Plage): number[] {
  const vues = new Set<string>(), doubles: number[] = []
  for (let l = p.l1; l <= p.l2; l++) {
    const cle = JSON.stringify(Array.from({ length: p.c2 - p.c1 + 1 }, (_, i) =>
      affichee(f, res, p.c1 + i, l).trim().toLocaleLowerCase('fr')))
    if (/^\[(""(,"")*)?\]$/.test(cle)) continue
    if (vues.has(cle)) doubles.push(l)
    else vues.add(cle)
  }
  return doubles
}
export function separerColonne(f: Feuille, p: Plage, separateur: string): { feuille: Feuille; ecrase: number } {
  const cellules = { ...f.cellules }
  let ecrase = 0
  for (let l = p.l1; l <= p.l2; l++) {
    const source = f.cellules[refTexte(p.c1, l)]
    if (!source || source.f || typeof source.v !== 'string') continue
    const morceaux = source.v.split(separateur).map((m) => m.trim())
    if (morceaux.length < 2) continue
    morceaux.forEach((m, i) => {
      const ref = refTexte(p.c1 + i, l), avant = f.cellules[ref]
      if (i && avant && (avant.f || (avant.v !== null && avant.v !== undefined && avant.v !== ''))) ecrase++
      const neuve = analyserSaisie(m)
      cellules[ref] = { ...neuve, style: { ...avant?.style, ...neuve.style } }
    })
  }
  return { feuille: { ...f, cellules }, ecrase }
}
export const listeDe = (f: Feuille, c: number, l: number): string[] | null =>
  f.listes?.findLast((x) => { const p = lirePlage(x.plage); return !!p && dansPlage(p, c, l) })?.valeurs ?? null

// ── révision ────────────────────────────────────────────────────────────────
export interface Probleme { feuille: string; ref: string; texte: string }
export function verifier(classeur: Classeur, res: Map<string, ResultatCellule>): Probleme[] {
  const trouves: Probleme[] = []
  for (const f of classeur.feuilles)
    for (const [ref, c] of Object.entries(f.cellules)) {
      const r = res.get(`${f.nom}!${ref}`), pos = analyserRef(ref)
      const dire = (texte: string) => trouves.push({ feuille: f.nom, ref, texte })
      if (r?.erreur) dire(`${r.erreur} : ${r.explication ?? 'erreur de calcul.'}`)
      else if (r?.avertissement) dire(r.avertissement)
      if (!c.f && typeof c.v === 'string' && c.style?.format !== 'texte' && !/^\s*(0\d|\+)/.test(c.v)
        && typeof analyserSaisie(c.v).v === 'number' && !analyserSaisie(c.v).style)
        dire(`« ${c.v} » est du texte : ce nombre n’est pas compté dans les sommes.`)
      if (!c.f || !pos || !/^\s*SOMME\s*\(/i.test(c.f)) continue
      for (const p of casesUtilisees(f, ref)) {
        if (p.c1 !== pos.col || p.c2 !== pos.col || p.l2 >= pos.ligne) continue
        for (let l = p.l2 + 1; l < pos.ligne; l++)
          if (!f.cellules[refTexte(pos.col, l)]?.f && typeof res.get(`${f.nom}!${refTexte(pos.col, l)}`)?.valeur === 'number') {
            dire(`La somme s’arrête à ${refTexte(pos.col, p.l2)} et oublie ${refTexte(pos.col, l)}.`)
            break
          }
      }
    }
  return trouves
}

// ── impression : même page pour l'aperçu, l'imprimante et le PDF ────────────
export const PAGE_DEFAUT: Required<Omit<PageFeuille, 'zone'>> = {
  orientation: 'portrait', format: 'A4', marges: 'normales', ajuster: 'largeur', quadrillage: false, titres: true, centrer: false,
}
export const MARGES_MM = { normales: 15, etroites: 8, larges: 25 }
const FORMATS = { A4: [210, 297], A3: [297, 420] } as const
const esc = (t: string): string =>
  t.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)
export function pageImpression(
  f: Feuille, res: Map<string, ResultatCellule>, page: PageFeuille, largeurDefaut: number, visibles?: Set<number>, zoneForcee?: Plage,
): { html: string; echelle: number; vide: boolean } {
  const o = { ...PAGE_DEFAUT, ...page }
  const b = bornes(f)
  const zone = zoneForcee ?? (o.zone ? lirePlage(o.zone) : null) ?? { c1: 1, l1: 1, c2: b.maxCol, l2: b.maxLigne }
  const [court, long] = FORMATS[o.format]
  const largeurMm = o.orientation === 'paysage' ? long : court, hauteurMm = o.orientation === 'paysage' ? court : long
  const marge = MARGES_MM[o.marges], px = 96 / 25.4
  const utileL = (largeurMm - 2 * marge) * px, utileH = (hauteurMm - 2 * marge - 8) * px
  const cols = Array.from({ length: Math.max(0, zone.c2 - zone.c1 + 1) }, (_, i) => zone.c1 + i)
  const lignes = Array.from({ length: Math.max(0, zone.l2 - zone.l1 + 1) }, (_, i) => zone.l1 + i).filter((l) => !visibles || visibles.has(l))
  const large = (c: number) => f.largeurs?.[c] ?? largeurDefaut
  const total = cols.reduce((s, c) => s + large(c), 0)
  let echelle = 1
  if (total && o.ajuster !== 'aucun') echelle = Math.min(1, utileL / total)
  if (o.ajuster === 'page') echelle = Math.min(echelle, utileH / Math.max(1, lignes.length * 26))
  // Sans ajustement, les colonnes qui dépassent passent sur la page suivante.
  const paquets: number[][] = [[]]
  let cumul = 0
  for (const c of cols) {
    if (o.ajuster === 'aucun' && cumul && cumul + large(c) > utileL) { paquets.push([]); cumul = 0 }
    paquets.at(-1)!.push(c); cumul += large(c)
  }
  const fusions = (f.fusions ?? []).map(lirePlage).filter((p): p is Plage => !!p)
  const cellule = (c: number, l: number, paquet: number[]): string => {
    const p = fusions.find((x) => dansPlage(x, c, l))
    const debutC = p ? Math.max(p.c1, paquet[0]!) : c
    const lignesP = p ? lignes.filter((x) => x >= p.l1 && x <= p.l2) : []
    if (p && (c !== debutC || l !== lignesP[0])) return ''
    const source = p ? refTexte(p.c1, p.l1) : refTexte(c, l)
    const s = f.cellules[source]?.style, r = res.get(`${f.nom}!${source}`)
    const css: string[] = []
    if (s?.gras) css.push('font-weight:700')
    if (s?.italique) css.push('font-style:italic')
    const deco = [s?.souligne && 'underline', s?.barre && 'line-through'].filter(Boolean).join(' ')
    if (deco) css.push(`text-decoration:${deco}`)
    if (s?.police && /^[\w \-À-ÿ]{1,60}$/.test(s.police)) css.push(`font-family:'${s.police}',Arial,sans-serif`)
    if (s?.taille) css.push(`font-size:${Number(s.taille)}pt`)
    if (teinte(s?.couleur)) css.push(`color:${teinte(s?.couleur)}`)
    if (teinte(s?.fond)) css.push(`background:${teinte(s?.fond)}`)
    const align = s?.alignement ?? (typeof r?.valeur === 'number' ? 'droite' : 'gauche')
    css.push(`text-align:${align === 'centre' ? 'center' : align === 'droite' ? 'right' : 'left'}`)
    css.push(`vertical-align:${s?.vertical === 'haut' ? 'top' : s?.vertical === 'bas' ? 'bottom' : 'middle'}`)
    const bords = cotes(s)
    for (const [k, nom] of [['g', 'left'], ['d', 'right'], ['h', 'top'], ['b', 'bottom']] as const) {
      const trait = cssBord(bords[k], '#000')
      if (trait) css.push(`border-${nom}:${trait}`)
    }
    const cs = p ? paquet.filter((x) => x >= p.c1 && x <= p.c2).length : 1
    const span = (cs > 1 ? ` colspan="${cs}"` : '') + (lignesP.length > 1 ? ` rowspan="${lignesP.length}"` : '')
    return `<td${span} style="${esc(css.join(';'))}">${esc(formaterValeur(r ?? { valeur: null }, s))}</td>`
  }
  // Un titre fusionné sur plusieurs lignes ne peut pas être répété seul.
  const repete = o.titres && lignes[0] === 1 && lignes.length > 1 && !fusions.some((p) => p.l1 === 1 && p.l2 > 1)
  const tables = paquets.filter((p) => p.length).map((paquet) => {
    const rang = (l: number) => `<tr>${paquet.map((c) => cellule(c, l, paquet)).join('')}</tr>`
    const corps = repete ? lignes.slice(1) : lignes
    return `<table style="width:${paquet.reduce((s, c) => s + large(c), 0)}px"><colgroup>${paquet.map((c) => `<col style="width:${large(c)}px">`).join('')}</colgroup>`
      + (repete ? `<thead>${rang(1)}</thead>` : '') + `<tbody>${corps.map(rang).join('')}</tbody></table>`
  })
  const html = '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
    + '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
    + `<title>${esc(f.nom)}</title><style>@page{size:${o.format} ${o.orientation === 'paysage' ? 'landscape' : 'portrait'};margin:${marge}mm}`
    + 'body{margin:0;font:10pt/1.25 Arial,sans-serif;color:#000;-webkit-print-color-adjust:exact;print-color-adjust:exact}'
    + `table{border-collapse:collapse;table-layout:fixed;zoom:${echelle.toFixed(4)};${o.centrer ? 'margin:0 auto' : ''}}`
    + `td{padding:2px 6px;height:22px;overflow-wrap:anywhere;white-space:pre-wrap;${o.quadrillage ? 'border:1px solid #c4c9ce' : ''}}`
    + 'tr{break-inside:avoid}table+table{break-before:page}'
    + `@media screen{html{background:#d5d9de;zoom:.6}body{background:#fff;width:${largeurMm}mm;min-height:${hauteurMm}mm;padding:${marge}mm;margin:16px auto;box-sizing:border-box}}`
    + `</style></head><body>${tables.join('')}</body></html>`
  return { html, echelle, vide: !cols.length || !lignes.length }
}
export { colonneLettres }

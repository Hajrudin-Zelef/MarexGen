// Lot 18-2 D : outils purs du volet Tableur (bordures, palette, catalogue de
// fonctions, données, vérification, impression). Aucun calcul de formule ici :
// le moteur reste tableur.ts.
import {
  ajusterFormuleInsertion, analyserRef, analyserSaisie, colonneLettres, deplacerReferences, formaterValeur,
  referencesFormule, refTexte,
  type Bord, type Bordures, type Cellule, type Classeur, type Dessin, type Feuille, type PageFeuille,
  type ResultatCellule, type StyleCellule,
} from './tableur'
import { formeDe, pointes } from './tableurFormes'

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
      // Lot 18-2 E : un saut « avant la ligne N » suit la ligne N ; si cette
      // ligne est retirée, le saut passe avant la suivante (jamais avant 2).
      // Un dessin suit sa case d'ancrage ; ancre retirée = dessin retiré
      // (Annuler le fait revenir, comme les cellules).
      const sauts = (liste?: number[]): number[] | undefined => liste && [...new Set(liste.flatMap((n) => {
        const s = quantite < 0 && n >= position && n < position - quantite ? position : suivre(n)
        return s === null || s < 2 ? [] : [s]
      }))].sort((a, b) => a - b)
      return {
        ...f, cellules,
        fusions: f.fusions?.map(plage).filter((p): p is string => !!p),
        listes: f.listes?.flatMap((x) => { const p = plage(x.plage); return p ? [{ ...x, plage: p }] : [] }),
        dessins: f.dessins?.flatMap((d) => {
          const n = suivre(axe === 'ligne' ? d.ligne : d.colonne)
          return n === null ? [] : [{ ...d, ...(axe === 'ligne' ? { ligne: n } : { colonne: n }) }]
        }),
        page: f.page && {
          ...f.page, zone: zone ?? undefined,
          ...(axe === 'ligne' ? { sautsLignes: sauts(f.page.sautsLignes) } : { sautsColonnes: sauts(f.page.sautsColonnes) }),
        },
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

// ── pages : UNE seule source pour l'écran, l'aperçu, l'impression, le PDF ──
// decouperPages décide de l'échelle et des colonnes/lignes de chaque page.
// Tout le reste (repères à l'écran, HTML d'impression) ne fait que le dessiner.

export interface PageNormalisee {
  orientation: 'portrait' | 'paysage'; format: 'A4' | 'A3'; marges: 'normales' | 'etroites' | 'larges'
  largeurPages: number; hauteurPages: number; echelle: number
  sautsLignes: number[]; sautsColonnes: number[]
  numero: 'aucun' | 'simple' | 'complet'; numeroPosition: 'gauche' | 'centre' | 'droite'
  quadrillage: boolean; titres: boolean; centrer: boolean; zone?: string
  piedRiche?: PageFeuille['piedRiche']
}
const nombrePages = (v: unknown): number => {
  const n = Math.round(Number(v) || 0)
  return Math.min(20, Math.max(0, n))
}
const sautsPropres = (v?: number[]): number[] =>
  [...new Set((v ?? []).map((n) => Math.round(Number(n))).filter((n) => n >= 2))].sort((a, b) => a - b)
/** Reprend les anciens réglages : ajuster largeur → 1 page de large,
 *  page → 1 × 1, aucun → Automatique à 100 %. Sans réglage du tout :
 *  comme avant, toutes les colonnes sur une page. */
export function normaliserPage(page: PageFeuille = {}): PageNormalisee {
  const ancien = page.largeurPages === undefined && page.hauteurPages === undefined && page.echelle === undefined
  return {
    orientation: page.orientation === 'paysage' ? 'paysage' : 'portrait',
    format: page.format === 'A3' ? 'A3' : 'A4',
    marges: page.marges === 'etroites' || page.marges === 'larges' ? page.marges : 'normales',
    largeurPages: page.largeurPages !== undefined ? nombrePages(page.largeurPages)
      : ancien && page.ajuster !== 'aucun' ? 1 : 0,
    hauteurPages: page.hauteurPages !== undefined ? nombrePages(page.hauteurPages)
      : ancien && page.ajuster === 'page' ? 1 : 0,
    echelle: Math.min(200, Math.max(10, Math.round(Number(page.echelle) || 100))),
    sautsLignes: sautsPropres(page.sautsLignes),
    sautsColonnes: sautsPropres(page.sautsColonnes),
    numero: page.numero === 'simple' || page.numero === 'complet' ? page.numero : 'aucun',
    numeroPosition: page.numeroPosition === 'gauche' || page.numeroPosition === 'droite' ? page.numeroPosition : 'centre',
    quadrillage: !!page.quadrillage, titres: page.titres ?? true, centrer: !!page.centrer,
    zone: page.zone, piedRiche: page.piedRiche,
  }
}
export const PAGE_DEFAUT: PageFeuille = {
  orientation: 'portrait', format: 'A4', marges: 'normales', ajuster: 'largeur', quadrillage: false, titres: true, centrer: false,
}
export const MARGES_MM = { normales: 15, etroites: 8, larges: 25 }
const FORMATS = { A4: [210, 297], A3: [297, 420] } as const
export const HAUTEUR_LIGNE_PAGE = 24
const PLACE_NUMERO = 20 /* px réservés en bas de page pour le numéro */
const esc = (t: string): string =>
  t.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)

export interface PageDecoupee { numero: number; colonnes: number[]; lignes: number[]; colonnePage: number; lignePage: number }
export interface Decoupage {
  echelle: number; pages: PageDecoupee[]; colonnesPages: number[][]; lignesPages: number[][]
  zone: Plage; repete: boolean; largeurMm: number; hauteurMm: number; margeMm: number
  hauteurDe: (ligne: number) => number
  utileLargeur: number; utileHauteur: number; depasseLargeur: boolean; vide: boolean; page: PageNormalisee
}
export interface OptionsDecoupage {
  largeurDefaut?: number; visibles?: Set<number>; zoneForcee?: Plage; hauteurs?: Map<number, number>
}

/** Range des colonnes (ou lignes) en pages. Une fusion qui tient sur une
 *  page n'est jamais coupée : elle passe entière à la page suivante.
 *  Un élément plus grand qu'une page prend sa page, sans boucle. */
function paqueter(
  items: number[], taille: (n: number) => number, capacite: (page: number) => number,
  echelle: number, sauts: Set<number>, fusions: Array<[number, number]>, ignorerSauts: boolean,
): number[][] {
  const pages: number[][] = []
  let courant: number[] = [], cumul = 0
  const somme = (liste: number[]) => liste.reduce((s, n) => s + taille(n) * echelle, 0)
  items.forEach((item, i) => {
    if (!ignorerSauts && sauts.has(item) && courant.length) { pages.push(courant); courant = []; cumul = 0 }
    const t = taille(item) * echelle
    if (courant.length && cumul + t > capacite(pages.length) + 0.01) {
      const fusion = fusions.find(([a, b]) => a < i && b >= i && a > i - courant.length)
      const totalFusion = fusion ? somme(items.slice(fusion[0], fusion[1] + 1)) : Infinity
      if (fusion && totalFusion <= capacite(pages.length + 1) + 0.01) {
        const deplaces = courant.splice(fusion[0] - (i - courant.length))
        pages.push(courant); courant = deplaces; cumul = somme(courant)
      } else { pages.push(courant); courant = []; cumul = 0 }
    }
    courant.push(item); cumul += t
  })
  if (courant.length) pages.push(courant)
  return pages
}

// Imprimé, un texte plus large que sa case passe à la ligne : la ligne grandit.
// Le découpage doit le savoir, sinon le bas de la page serait coupé.
const largeurCar = (c: string): number =>
  /[MWmw@%]/.test(c) ? 0.92 : /[A-Z0-9ÀÂÇÉÈÊËÎÏÔÙÛÜ+=<>~#€]/.test(c) ? 0.7 : /[\sfijlrtI.,;:!'’|()[\]/-]/.test(c) ? 0.36 : 0.57
function hauteurTexte(texte: string, largeur: number, s?: StyleCellule): number {
  const px = (s?.taille ?? 10) * (4 / 3), place = Math.max(1, largeur - 14)
  const facteur = px * (s?.gras ? 1.1 : 1) * (s?.police && !/^(Arial|Calibri|Cambria|Times New Roman)$/.test(s.police) ? 1.15 : 1)
  let lignes = 0
  for (const ligne of texte.split('\n')) {
    lignes++
    let x = 0
    for (const mot of ligne.split(/(?<=\s)/)) {
      const w = [...mot].reduce((t, c) => t + largeurCar(c), 0) * facteur
      if (x && x + w > place) { lignes++; x = 0 }
      if (w > place) { lignes += Math.ceil(w / place) - 1; x = w % place } else x += w
    }
  }
  return Math.ceil(lignes * px * 1.25 + 5)
}

export function decouperPages(
  f: Feuille, resultats: Map<string, ResultatCellule>, pageBrute: PageFeuille = {}, options: OptionsDecoupage = {},
): Decoupage {
  const page = normaliserPage(pageBrute)
  const largeurDefaut = options.largeurDefaut ?? 112
  const b = bornes(f)
  let maxCol = b.maxCol, maxLigne = b.maxLigne
  for (const d of f.dessins ?? []) { maxCol = Math.max(maxCol, d.colonne); maxLigne = Math.max(maxLigne, d.ligne) }
  const zone = options.zoneForcee ?? (page.zone ? lirePlage(page.zone) : null)
    ?? { c1: 1, l1: 1, c2: maxCol, l2: maxLigne }
  const [court, long] = FORMATS[page.format]
  const largeurMm = page.orientation === 'paysage' ? long : court
  const hauteurMm = page.orientation === 'paysage' ? court : long
  const margeMm = MARGES_MM[page.marges], px = 96 / 25.4
  const utileLargeur = (largeurMm - 2 * margeMm) * px
  const utileHauteur = (hauteurMm - 2 * margeMm) * px - (page.numero !== 'aucun' ? PLACE_NUMERO : 0) - 3 /* arrondis et traits */
  const colonnes = Array.from({ length: Math.max(0, zone.c2 - zone.c1 + 1) }, (_, i) => zone.c1 + i)
  const lignes = Array.from({ length: Math.max(0, zone.l2 - zone.l1 + 1) }, (_, i) => zone.l1 + i)
    .filter((l) => !options.visibles || options.visibles.has(l))
  const large = (c: number) => f.largeurs?.[c] ?? largeurDefaut
  const fusions = (f.fusions ?? []).map(lirePlage).filter((p): p is Plage => !!p)
  const base = (l: number) => options.hauteurs?.get(l)
    ?? (f.hauteurs?.[l] ? Math.max(8, f.hauteurs[l]! * (4 / 3)) : HAUTEUR_LIGNE_PAGE)
  const besoins = new Map<number, number>()
  for (const [ref, cellule] of Object.entries(f.cellules)) {
    const r = analyserRef(ref)
    if (!r || r.col < zone.c1 || r.col > zone.c2 || r.ligne < zone.l1 || r.ligne > zone.l2) continue
    const texte = formaterValeur(resultats.get(`${f.nom}!${ref}`) ?? { valeur: cellule.v ?? null }, cellule.style)
    if (!texte) continue
    const p = fusions.find((x) => dansPlage(x, r.col, r.ligne))
    if (p && (r.col !== p.c1 || r.ligne !== p.l1)) continue
    let largeur = 0
    for (let c = p ? p.c1 : r.col; c <= (p ? Math.min(p.c2, zone.c2) : r.col); c++) largeur += large(c)
    const besoin = hauteurTexte(texte, largeur, cellule.style)
    let autres = 0
    for (let l = r.ligne; p && l < p.l2; l++) autres += base(l)
    const cible = p ? p.l2 : r.ligne
    if (besoin - autres > (besoins.get(cible) ?? base(cible))) besoins.set(cible, besoin - autres)
  }
  const haut = (l: number) => besoins.get(l) ?? base(l)
  const repete = page.titres && lignes[0] === 1 && lignes.length > 1
    && !fusions.some((p) => p.l1 === 1 && p.l2 > 1)
  const totalL = colonnes.reduce((s, c) => s + large(c), 0)
  const totalH = lignes.reduce((s, l) => s + haut(l), 0)
  // Échelle : libre si Auto/Auto, sinon calculée — elle réduit, jamais n'agrandit.
  let echelle = page.echelle / 100
  if (page.largeurPages || page.hauteurPages) {
    const candidates: number[] = []
    if (page.largeurPages && totalL) candidates.push((utileLargeur * page.largeurPages) / totalL)
    if (page.hauteurPages && totalH) {
      const place = utileHauteur * page.hauteurPages
        - (repete ? (page.hauteurPages - 1) * haut(1) : 0)
      candidates.push(place / totalH)
    }
    echelle = Math.min(1, ...candidates)
  }
  echelle = Math.max(0.01, echelle)
  const indicesFusion = (items: number[], debut: (p: Plage) => number, fin: (p: Plage) => number): Array<[number, number]> =>
    fusions.flatMap((p) => {
      const a = items.findIndex((n) => n >= debut(p)), b2 = items.findLastIndex((n) => n <= fin(p))
      return a >= 0 && b2 > a ? [[a, b2] as [number, number]] : []
    })
  // Règle simple, écrite dans l'aide des boutons : quand un axe est réglé
  // en nombre de pages, les sauts manuels de cet axe sont ignorés.
  const fusionsC = indicesFusion(colonnes, (p) => p.c1, (p) => p.c2), fusionsL = indicesFusion(lignes, (p) => p.l1, (p) => p.l2)
  const rangerC = () => paqueter(colonnes, large, () => utileLargeur, echelle, new Set(page.sautsColonnes), fusionsC, page.largeurPages > 0)
  const rangerL = () => paqueter(lignes, haut, (i) => utileHauteur - (i > 0 && repete ? haut(1) * echelle : 0), echelle,
    new Set(page.sautsLignes), fusionsL, page.hauteurPages > 0)
  let colonnesPages = rangerC(), lignesPages = rangerL()
  // Une colonne ou une ligne ne se coupe pas : la place perdue en fin de page
  // peut créer une page de trop. On réduit jusqu'au nombre demandé.
  while (echelle > 0.02 && ((page.largeurPages && colonnesPages.length > page.largeurPages)
    || (page.hauteurPages && lignesPages.length > page.hauteurPages))) {
    echelle *= 0.98
    colonnesPages = rangerC(); lignesPages = rangerL()
  }
  const pages: PageDecoupee[] = []
  // Ordre Excel par défaut : en descendant, puis la colonne de pages suivante.
  colonnesPages.forEach((cols, colonnePage) => lignesPages.forEach((lgs, lignePage) =>
    pages.push({ numero: pages.length + 1, colonnes: cols, lignes: lgs, colonnePage, lignePage })))
  return {
    echelle, pages, colonnesPages, lignesPages, zone, repete, hauteurDe: haut, largeurMm, hauteurMm, margeMm,
    utileLargeur, utileHauteur, depasseLargeur: colonnesPages.length > 1,
    vide: !colonnes.length || !lignes.length, page,
  }
}
/** Première colonne et première ligne après le bord de la dernière page :
 *  le repère A4 reste visible même quand le tableau tient sur une page. */
export function bordsPage(
  f: Feuille, d: Decoupage, nbColonnes: number, lignesVisibles: number[], largeurDefaut = 112,
): { colonne: number | null; ligne: number | null } {
  const suite = (items: number[], taille: (n: number) => number, place: number): number | null => {
    let cumul = 0
    for (const n of items) { cumul += taille(n) * d.echelle; if (cumul > place + 0.01) return n }
    return null
  }
  const c1 = d.colonnesPages.at(-1)?.[0] ?? 1, l1 = d.lignesPages.at(-1)?.[0] ?? 1
  const repris = d.repete && d.lignesPages.length > 1 ? d.hauteurDe(1) * d.echelle : 0
  return {
    colonne: suite(Array.from({ length: Math.max(0, nbColonnes - c1 + 1) }, (_, i) => c1 + i), (c) => f.largeurs?.[c] ?? largeurDefaut, d.utileLargeur),
    ligne: suite(lignesVisibles.filter((l) => l >= l1), d.hauteurDe, d.utileHauteur - repris),
  }
}
export const texteNumeroPage = (page: PageNormalisee, numero: number, total: number): string =>
  page.numero === 'simple' ? String(numero) : page.numero === 'complet' ? `Page ${numero} / ${total}` : ''

// ── images : contenu réel vérifié, comme analyser_logo de documents.py ─────
export function analyserImage(octets: Uint8Array): { format: 'png' | 'jpeg'; largeur: number; hauteur: number } | null {
  let format: 'png' | 'jpeg', largeur = 0, hauteur = 0
  if (octets.length >= 24 && octets[0] === 0x89 && octets[1] === 0x50 && octets[2] === 0x4e && octets[3] === 0x47
    && String.fromCharCode(...octets.slice(12, 16)) === 'IHDR') {
    format = 'png'
    largeur = new DataView(octets.buffer, octets.byteOffset).getUint32(16)
    hauteur = new DataView(octets.buffer, octets.byteOffset).getUint32(20)
  } else if (octets.length >= 4 && octets[0] === 0xff && octets[1] === 0xd8) {
    format = 'jpeg'
    let i = 2
    while (i + 9 < octets.length) {
      if (octets[i] !== 0xff) break
      const marqueur = octets[i + 1]!
      if (marqueur === 0xc0 || marqueur === 0xc1 || marqueur === 0xc2) {
        hauteur = (octets[i + 5]! << 8) | octets[i + 6]!
        largeur = (octets[i + 7]! << 8) | octets[i + 8]!
        break
      }
      const longueur = (octets[i + 2]! << 8) | octets[i + 3]!
      if (longueur < 2) break
      i += 2 + longueur
    }
  } else return null
  return largeur >= 1 && hauteur >= 1 && largeur <= 20000 && hauteur <= 20000
    ? { format, largeur, hauteur } : null
}

// ── formes : un seul dessin SVG, à l'écran comme à l'impression ────────────
const luminance = (hex: string): number => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!
}
/** La rotation est portée par le cadre qui contient ce dessin. */
export const rotationCss = (d: Dessin): string => (d.rotation ? `rotate(${(Number(d.rotation) || 0).toFixed(1)}deg)` : '')
export function svgForme(d: Dessin): string {
  const w = Math.max(8, Number(d.largeur) || 8), h = Math.max(1, Number(d.hauteur) || 1)
  const forme = formeDe(d.forme)
  const fond = forme.ouvert ? 'none' : teinte(d.fond) ?? 'none'
  const trait = teinte(d.trait) ?? '#46648c'
  const e = Math.min(8, Math.max(0.5, Number(d.epaisseur) || 1.5))
  const p = e / 2, W = Math.max(1, w - e), H = Math.max(1, h - e)
  const miroir = d.miroirH || d.miroirV
    ? ` transform="translate(${d.miroirH ? w : 0} ${d.miroirV ? h : 0}) scale(${d.miroirH ? -1 : 1} ${d.miroirV ? -1 : 1})"` : ''
  const commun = `stroke="${trait}" stroke-width="${e}" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"`
  const pointe = (x: number, y: number, sens: 1 | -1) => {
    const t = 7 + e * 2
    return `<polygon points="${x},${y} ${x - sens * t},${y - t * 0.45} ${x - sens * t},${y + t * 0.45}" fill="${trait}"/>`
  }
  const [debut, fin] = pointes(d.forme), droit = forme.prst === 'line'
  const corps = `<g transform="translate(${p} ${p}) scale(${W / 100} ${H / 100})">`
    + `<path d="${forme.d}" fill="${fond}" fill-rule="evenodd" ${commun}/>`
    + (forme.detail && (d.forme !== 'zone-texte' || d.id === 'menu') ? `<path d="${forme.detail}" fill="none" ${commun}/>` : '') + '</g>'
    + (fin ? pointe(w, droit ? h / 2 : h - p, 1) : '') + (debut ? pointe(0, droit ? h / 2 : p, -1) : '')
  let texte = ''
  if (d.texte?.trim() && !forme.ouvert) {
    // Le texte passe à la ligne dans la forme, comme dans Excel.
    const lignes: string[] = []
    for (const ligne of d.texte.split('\n')) {
      let courante = '', x = 0
      for (const mot of ligne.split(/(?<=\s)/)) {
        const l = [...mot].reduce((t, c) => t + largeurCar(c), 0) * 13
        if (courante && x + l > w - 14) { lignes.push(courante); courante = ''; x = 0 }
        courante += mot; x += l
      }
      lignes.push(courante)
    }
    const couleur = fond !== 'none' && luminance(fond) < 0.45 ? '#ffffff' : '#17181c'
    const y0 = h / 2 - ((lignes.length - 1) * 16) / 2 + 4.5
    texte = `<text text-anchor="middle" font-family="Arial,sans-serif" font-size="13" fill="${couleur}">`
      + lignes.slice(0, 40).map((l, i) => `<tspan x="${w / 2}" y="${y0 + i * 16}">${esc(l)}</tspan>`).join('') + '</text>'
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="100%" height="100%" preserveAspectRatio="none" overflow="visible" style="display:block;overflow:visible" aria-hidden="true"><g${miroir}>${corps}</g>${texte}</svg>`
}

// ── ajuster une forme : huit poignées et une rotation ──────────────────────
export type Poignee = 'no' | 'n' | 'ne' | 'e' | 'se' | 's' | 'so' | 'o'
export interface Cadre { x: number; y: number; largeur: number; hauteur: number; rotation: number }
/** Le côté opposé à la poignée ne bouge pas, même quand la forme est tournée. */
export function redimensionner(r: Cadre, poignee: Poignee, dx: number, dy: number, garderProportions: boolean): Cadre {
  const sx = poignee.includes('e') ? 1 : poignee.includes('o') ? -1 : 0
  const sy = poignee.includes('s') ? 1 : poignee.includes('n') ? -1 : 0
  const a = (r.rotation * Math.PI) / 180, cos = Math.cos(a), sin = Math.sin(a)
  const lx = dx * cos + dy * sin, ly = -dx * sin + dy * cos
  let largeur = Math.max(10, r.largeur + sx * lx), hauteur = Math.max(10, r.hauteur + sy * ly)
  if (garderProportions && sx && sy) {
    const k = Math.max(largeur / r.largeur, hauteur / r.hauteur, 10 / Math.min(r.largeur, r.hauteur))
    largeur = r.largeur * k; hauteur = r.hauteur * k
  }
  largeur = Math.round(Math.min(4000, largeur)); hauteur = Math.round(Math.min(4000, hauteur))
  const px = (sx * (largeur - r.largeur)) / 2, py = (sy * (hauteur - r.hauteur)) / 2
  const cx = r.x + r.largeur / 2 + px * cos - py * sin, cy = r.y + r.hauteur / 2 + px * sin + py * cos
  return { x: cx - largeur / 2, y: cy - hauteur / 2, largeur, hauteur, rotation: r.rotation }
}

// ── recopier en tirant le petit carré ──────────────────────────────────────
export type ModeRecopie = 'auto' | 'copier' | 'serie' | 'format' | 'valeurs'
const CYCLES = [
  ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche'],
  ['lun', 'mar', 'mer', 'jeu', 'ven', 'sam', 'dim'],
  ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'],
]
/** Étend la source vers la case visée, dans une seule direction. */
export function plageRecopie(source: Plage, c: number, l: number): Plage | null {
  const v = l > source.l2 ? l - source.l2 : l < source.l1 ? l - source.l1 : 0
  const h = c > source.c2 ? c - source.c2 : c < source.c1 ? c - source.c1 : 0
  if (!v && !h) return null
  return Math.abs(v) >= Math.abs(h)
    ? { ...source, l1: Math.min(source.l1, l), l2: Math.max(source.l2, l) }
    : { ...source, c1: Math.min(source.c1, c), c2: Math.max(source.c2, c) }
}
/** Suite d'une série de valeurs ; null quand il faut simplement copier. */
function suite(cellules: Array<Cellule | undefined>, mode: ModeRecopie): ((rang: number) => Cellule['v']) | null {
  const v = cellules.map((x) => (x && !x.f && !x.f_excel ? x.v : null)), nb = v.length
  if (mode === 'copier' || v.some((x) => x === null || x === undefined || x === '')) return null
  // Droite qui passe au plus près des valeurs, comme Excel.
  const droite = (y: number[], pasSeul: number) => {
    const mx = (nb - 1) / 2, my = y.reduce((s, t) => s + t, 0) / nb
    const pente = nb === 1 ? pasSeul : y.reduce((s, t, i) => s + (i - mx) * (t - my), 0) / y.reduce((s, _, i) => s + (i - mx) ** 2, 0)
    return (rang: number) => Number((my + pente * (rang - mx)).toPrecision(12))
  }
  if (v.every((x) => typeof x === 'number')) {
    if (nb === 1 && mode !== 'serie' && cellules[0]!.style?.format !== 'date') return null
    return droite(v as number[], 1)
  }
  if (!v.every((x) => typeof x === 'string')) return null
  const textes = v as string[]
  const cycle = CYCLES.find((liste) => textes.every((t) => liste.includes(t.trim().toLowerCase())))
  if (cycle) {
    const rangs = textes.map((t) => cycle.indexOf(t.trim().toLowerCase()))
    const pas = nb > 1 ? rangs[1]! - rangs[0]! : 1
    const majuscule = /^\p{Lu}/u.test(textes[0]!.trim())
    return (rang) => {
      const t = cycle[(((rangs[0]! + pas * rang) % cycle.length) + cycle.length) % cycle.length]!
      return majuscule ? t[0]!.toUpperCase() + t.slice(1) : t
    }
  }
  // « Article 1 » continue en « Article 2 » ; un téléphone ou une référence sans mot ne bouge pas.
  const m = textes.map((t) => /^(.*\D)(\d{1,9})$/.exec(t))
  if (m.some((x) => !x || !/\p{L}/u.test(x[1]!) || x[1] !== m[0]![1])) return null
  const f = droite(m.map((x) => Number(x![2])), 1), taille = m[0]![2]!.length
  return (rang) => m[0]![1]! + String(Math.max(0, Math.round(f(rang)))).padStart(taille, '0')
}
export function recopier(f: Feuille, source: Plage, cible: Plage, mode: ModeRecopie = 'auto'): Feuille {
  const cellules = { ...f.cellules }
  const vertical = cible.l1 !== source.l1 || cible.l2 !== source.l2
  const nb = vertical ? source.l2 - source.l1 + 1 : source.c2 - source.c1 + 1
  const [a, b] = vertical ? [source.c1, source.c2] : [source.l1, source.l2]
  const [debut, fin, origine] = vertical ? [cible.l1, cible.l2, source.l1] : [cible.c1, cible.c2, source.c1]
  for (let k = a; k <= b; k++) {
    const place = (rang: number) => (vertical ? refTexte(k, origine + rang) : refTexte(origine + rang, k))
    const sources = Array.from({ length: nb }, (_, i) => f.cellules[place(i)])
    const serie = suite(sources, mode)
    for (let n = debut; n <= fin; n++) {
      const rang = n - origine
      if (rang >= 0 && rang < nb) continue
      const i = ((rang % nb) + nb) % nb, s = sources[i], ref = place(rang), avant = cellules[ref]
      const nouvelle: Cellule = { v: null }
      if (mode === 'format') { if (avant) Object.assign(nouvelle, avant); delete nouvelle.style }
      else if (s?.f) {
        const pas = rang - i
        nouvelle.f = deplacerReferences(s.f, vertical ? 0 : pas, vertical ? pas : 0)
      } else if (serie) nouvelle.v = serie(rang)
      else if (s) { nouvelle.v = s.v ?? null; if (s.f_excel) nouvelle.erreur = s.erreur }
      const style = mode === 'valeurs' ? avant?.style : s?.style
      if (style) nouvelle.style = { ...style }
      if (avant?.note) nouvelle.note = avant.note
      if (nouvelle.f || nouvelle.f_excel || (nouvelle.v ?? '') !== '' || nouvelle.style || nouvelle.note) cellules[ref] = nouvelle
      else delete cellules[ref]
    }
  }
  return { ...f, cellules }
}

// ── impression : le HTML dessine exactement le découpage ───────────────────
export function pageImpression(
  f: Feuille, res: Map<string, ResultatCellule>, pageBrute: PageFeuille, largeurDefaut: number,
  visibles?: Set<number>, zoneForcee?: Plage, hauteurs?: Map<number, number>,
): { html: string; echelle: number; vide: boolean; decoupage: Decoupage } {
  const d = decouperPages(f, res, pageBrute, { largeurDefaut, visibles, zoneForcee, hauteurs })
  const o = d.page
  const large = (c: number) => f.largeurs?.[c] ?? largeurDefaut
  const haut = d.hauteurDe
  const fusions = (f.fusions ?? []).map(lirePlage).filter((p): p is Plage => !!p)
  const cellule = (c: number, l: number, paquet: number[], lignesPage: number[]): string => {
    const p = fusions.find((x) => dansPlage(x, c, l))
    const debutC = p ? Math.max(p.c1, paquet[0]!) : c
    const lignesP = p ? lignesPage.filter((x) => x >= p.l1 && x <= p.l2) : []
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
  const dessinsTries = [...(f.dessins ?? [])].sort((a, b2) => (a.plan ?? 0) - (b2.plan ?? 0))
  const sections = d.pages.map((pg) => {
    const rang = (l: number) => `<tr style="height:${haut(l)}px">${pg.colonnes.map((c) => cellule(c, l, pg.colonnes, pg.lignes)).join('')}</tr>`
    const corps = d.repete && pg.lignePage === 0 ? pg.lignes.slice(1) : pg.lignes
    const table = `<table style="width:${pg.colonnes.reduce((s, c) => s + large(c), 0)}px"><colgroup>${pg.colonnes.map((c) => `<col style="width:${large(c)}px">`).join('')}</colgroup>`
      + (d.repete ? `<thead>${rang(1)}</thead>` : '') + `<tbody>${corps.map(rang).join('')}</tbody></table>`
    const decalageCentre = o.centrer
      ? Math.max(0, (d.utileLargeur - pg.colonnes.reduce((s, c) => s + large(c), 0) * d.echelle) / 2) : 0
    const dessins = dessinsTries.flatMap((dessin) => {
      if (!pg.colonnes.includes(dessin.colonne) || !pg.lignes.includes(dessin.ligne)) return []
      const x = decalageCentre + (pg.colonnes.filter((c) => c < dessin.colonne).reduce((s, c) => s + large(c), 0) + dessin.dx) * d.echelle
      const y = ((d.repete && pg.lignePage > 0 ? haut(1) : 0)
        + pg.lignes.filter((l) => l < dessin.ligne).reduce((s, l) => s + haut(l), 0) + dessin.dy) * d.echelle
      const style = `position:absolute;left:${x.toFixed(1)}px;top:${y.toFixed(1)}px;width:${(dessin.largeur * d.echelle).toFixed(1)}px;height:${(dessin.hauteur * d.echelle).toFixed(1)}px${dessin.rotation ? `;transform:${rotationCss(dessin)}` : ''}`
      if (dessin.type === 'image') {
        return dessin.image && /^data:image\/(png|jpeg);base64,[A-Za-z0-9+/=]+$/.test(dessin.image)
          ? [`<img alt="" src="${dessin.image}" style="${style}">`] : []
      }
      return [`<div style="${style}">${svgForme(dessin)}</div>`]
    }).join('')
    const numero = texteNumeroPage(o, pg.numero, d.pages.length)
    return `<section class="page" data-page="${pg.numero}"><div class="feuille">`
      + `<div class="contenu" style="zoom:${d.echelle.toFixed(4)};${o.centrer ? 'margin:0 auto;width:fit-content' : ''}">${table}</div>`
      + dessins
      + (numero ? `<div class="numero" style="text-align:${o.numeroPosition === 'gauche' ? 'left' : o.numeroPosition === 'droite' ? 'right' : 'center'}">${esc(numero)}</div>` : '')
      + '</div></section>'
  })
  const html = '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
    + '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:">'
    + `<title>${esc(f.nom)}</title><style>@page{size:${o.format} ${o.orientation === 'paysage' ? 'landscape' : 'portrait'};margin:${d.margeMm}mm}`
    + 'body{margin:0;font:10pt/1.25 Arial,sans-serif;color:#000;-webkit-print-color-adjust:exact;print-color-adjust:exact}'
    + 'table{border-collapse:collapse;table-layout:fixed}'
    + `td{padding:1px 6px;box-sizing:border-box;overflow-wrap:anywhere;white-space:pre-wrap;${o.quadrillage ? 'border:1px solid #c4c9ce' : ''}}`
    + 'tr{break-inside:avoid}'
    // Hauteur minimale, jamais fixe : un texte plus long que prévu n'est pas coupé.
    + `.feuille{position:relative;min-height:calc(${d.hauteurMm - 2 * d.margeMm}mm - 1px)}`
    + '.numero{position:absolute;left:0;right:0;bottom:0;font-size:9pt;color:#444}'
    + `@media print{.page{break-after:page}.page:last-child{break-after:auto}}`
    + `@media screen{html{background:#d5d9de;zoom:.6}.page{background:#fff;width:${d.largeurMm}mm;min-height:${d.hauteurMm}mm;padding:${d.margeMm}mm;margin:16px auto;box-sizing:border-box;box-shadow:0 2px 10px rgba(0,0,0,.25)}}`
    + `</style></head><body>${sections.join('')}</body></html>`
  return { html, echelle: d.echelle, vide: d.vide, decoupage: d }
}
export { colonneLettres }

// ── calcul en un clic : jamais une case qui se compte elle-même ──────────
type Resultats = Map<string, ResultatCellule>
export type CalculRapide = { erreur: string } | { formules: Array<{ c: number; l: number; f: string }> }
const lecteur = (f: Feuille, res: Resultats) => {
  const cellule = (c: number, l: number) => f.cellules[refTexte(c, l)]
  return {
    cellule,
    nombre: (c: number, l: number): boolean =>
      c >= 1 && l >= 1 && typeof res.get(`${f.nom}!${refTexte(c, l)}`)?.valeur === 'number',
    vide: (c: number, l: number): boolean => {
      const x = cellule(c, l)
      return !x || (!x.f && !x.f_excel && !x.erreur && (x.v ?? '') === '')
    },
  }
}
const occupee = (c: number, l: number) => ({ erreur: `La case ${refTexte(c, l)} est déjà remplie : choisis une case vide pour le résultat.` })

/** Somme, moyenne… de la sélection, sinon des nombres au-dessus, sinon à
 *  gauche. null : aucun nombre trouvé, à l'utilisateur de montrer les cases. */
export function calculRapide(f: Feuille, res: Resultats, p: Plage, fonction: string): CalculRapide | null {
  const { cellule, nombre, vide } = lecteur(f, res)
  const formule = (q: Plage) => `${fonction}(${textePlage(q)})`
  if (p.c1 !== p.c2 || p.l1 !== p.l2) {
    // Une seule ligne : résultat à droite. Sinon un résultat sous chaque colonne.
    const enLigne = p.l1 === p.l2
    const series = enLigne ? [p] : Array.from({ length: p.c2 - p.c1 + 1 }, (_, i) => ({ ...p, c1: p.c1 + i, c2: p.c1 + i }))
    const utiles = series.filter((q) => {
      for (let l = q.l1; l <= q.l2; l++) for (let c = q.c1; c <= q.c2; c++) if (nombre(c, l)) return true
      return false
    })
    if (!utiles.length) return { erreur: 'Aucun nombre dans les cases choisies.' }
    // Dernière case vide partout : elle attend le résultat, comme dans Excel.
    const place = utiles.every((q) => vide(q.c2, q.l2)) ? 0 : 1
    const formules = []
    for (const q of utiles) {
      const c = q.c2 + (enLigne ? place : 0), l = q.l2 + (enLigne ? 0 : place)
      if (!vide(c, l)) return occupee(c, l)
      formules.push({ c, l, f: formule(enLigne ? { ...q, c2: c - 1 } : { ...q, l2: l - 1 }) })
    }
    return { formules }
  }
  const c = p.c1
  let l = p.l1
  const refaire = /^(SOMME|MOYENNE|NB|MAX|MIN)\([^()]*\)$/i.test(cellule(c, l)?.f ?? '')
  if (!vide(c, l) && !refaire) {
    if (!nombre(c, l)) return occupee(c, l)
    // Posé sur un nombre : on ne l'efface pas, le résultat va sous la série.
    while (nombre(c, l)) l++
    if (!vide(c, l)) return occupee(c, l)
  }
  let haut = l
  while (nombre(c, haut - 1)) haut--
  if (haut < l) return { formules: [{ c, l, f: formule({ c1: c, c2: c, l1: haut, l2: l - 1 }) }] }
  let gauche = c
  while (nombre(gauche - 1, l)) gauche--
  return gauche < c ? { formules: [{ c, l, f: formule({ c1: gauche, c2: c - 1, l1: l, l2: l }) }] } : null
}

/** TVA ou remise sur un montant : la case choisie, sinon au-dessus, sinon à gauche. */
export function calculSurMontant(
  f: Feuille, res: Resultats, c: number, l: number, formule: (ref: string) => string,
): CalculRapide {
  const { nombre, vide } = lecteur(f, res)
  if (nombre(c, l)) {
    const cible = [{ c, l: l + 1 }, { c: c + 1, l }].find((x) => vide(x.c, x.l))
    return cible ? { formules: [{ ...cible, f: formule(refTexte(c, l)) }] } : occupee(c, l + 1)
  }
  if (!vide(c, l)) return occupee(c, l)
  const base = [{ c, l: l - 1 }, { c: c - 1, l }].find((x) => nombre(x.c, x.l))
  return base
    ? { formules: [{ c, l, f: formule(refTexte(base.c, base.l)) }] }
    : { erreur: 'Aucun montant au-dessus ni à gauche. Choisis d’abord la case du montant.' }
}

/** Parenthèses oubliées à la fin d'une formule, refermées comme dans Excel. */
export function fermerParentheses(texte: string): string {
  if (!texte.startsWith('=')) return texte
  const sansTextes = texte.replace(/"[^"]*"/g, '')
  if (sansTextes.includes('"')) return texte
  const manque = sansTextes.split('(').length - sansTextes.split(')').length
  return manque > 0 ? texte + ')'.repeat(manque) : texte
}

/** Plusieurs plages choisies avec Ctrl : un seul calcul sur toutes. */
export function calculPlages(f: Feuille, res: Resultats, plages: Plage[], fonction: string): CalculRapide {
  const { nombre, vide } = lecteur(f, res)
  const derniere = plages.at(-1)!
  const seule = derniere.c1 === derniere.c2 && derniere.l1 === derniere.l2 && vide(derniere.c1, derniere.l1)
  const utiles = (seule ? plages.slice(0, -1) : plages).filter((p) => {
    for (let l = p.l1; l <= p.l2; l++) for (let c = p.c1; c <= p.c2; c++) if (nombre(c, l)) return true
    return false
  })
  if (!utiles.length) return { erreur: 'Aucun nombre dans les cases choisies.' }
  // Dernier clic sur une case vide : c'est là que va le résultat.
  const c = derniere.c1, l = seule ? derniere.l1 : Math.max(...utiles.map((p) => p.l2)) + 1
  if (!vide(c, l)) return occupee(c, l)
  return { formules: [{ c, l, f: `${fonction}(${utiles.map(textePlage).join(';')})` }] }
}

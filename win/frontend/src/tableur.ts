// Moteur tableur pur (lot 18-2B) : modèle, formules FR/EN, calcul incrémental,
// conversions Excel, tri/filtre/recherche, modèles, TSV/CSV. Aucun eval, aucune dépendance.

export type Valeur = number | string | boolean | null
export interface Bord { s: 'fin' | 'epais' | 'double'; c?: string }
export interface Bordures { g?: Bord; d?: Bord; h?: Bord; b?: Bord }
export interface PiedRiche { oddHeader?: string; oddFooter?: string; evenHeader?: string; evenFooter?: string; firstHeader?: string; firstFooter?: string }
export interface PageFeuille {
  orientation?: 'portrait' | 'paysage'; format?: 'A4' | 'A3'; marges?: 'normales' | 'etroites' | 'larges'
  /* ancien réglage (avant lot 18-2 E), repris par normaliserPage */
  ajuster?: 'aucun' | 'largeur' | 'page'
  /* Mise à l'échelle : 0 = Automatique, sinon nombre de pages visé */
  largeurPages?: number; hauteurPages?: number; echelle?: number /* % 10..200, si Auto/Auto */
  sautsLignes?: number[] /* saut avant ces lignes */; sautsColonnes?: number[] /* saut avant ces colonnes */
  numero?: 'aucun' | 'simple' | 'complet'; numeroPosition?: 'gauche' | 'centre' | 'droite'
  /* en-tête/pied Excel plus riche que nos choix : conservé tel quel
     tant que le réglage Numéro de page n'est pas changé */
  piedRiche?: PiedRiche
  quadrillage?: boolean; titres?: boolean; centrer?: boolean; zone?: string
}
export type FormeDessin = string /* identifiant de tableurFormes.ts */
export interface Dessin {
  id: string; type: 'image' | 'forme'; forme?: FormeDessin
  image?: string /* data: PNG/JPEG vérifié à l'insertion */; formatImage?: 'png' | 'jpeg'
  colonne: number; ligne: number; dx: number; dy: number /* décalage px dans la case d'ancrage */
  largeur: number; hauteur: number /* px écran à zoom 1 */
  rotation?: number /* degrés */; miroirH?: boolean; miroirV?: boolean
  reglages?: Record<string, string> /* poignées jaunes d'Excel, rendues telles quelles */
  fond?: string; trait?: string; epaisseur?: number; texte?: string; plan?: number
}
export interface StyleCellule { gras?: boolean; italique?: boolean; couleur?: string; fond?: string; bordure?: boolean /*ancien : cadre fin complet*/; bordures?: Bordures; police?: string; taille?: number /*points*/; souligne?: boolean; barre?: boolean; vertical?: 'haut' | 'milieu' | 'bas'; alignement?: 'gauche' | 'centre' | 'droite'; retourLigne?: boolean; format?: 'general' | 'nombre' | 'montant' | 'pourcentage' | 'date' | 'heure' | 'duree' | 'texte'; codeExcel?: string /*format exact du fichier Excel, rendu tel quel*/ }
export interface Cellule { v?: Valeur; f?: string /*formule sans =, séparateur ; affichage FR*/; f_excel?: string /*formule Excel d'origine, conservée telle quelle*/; erreur?: string; style?: StyleCellule; note?: string }
export interface Feuille { nom: string; cellules: Record<string, Cellule> /*clé "A1"*/; largeurs?: Record<number, number>; hauteurs?: Record<number, number>; figerLigne?: boolean; figerColonne?: boolean; fusions?: string[] /*"A1:B2"*/; filtre?: boolean; filtres?: Record<number, string[]> /*colonne → valeurs gardées*/; listes?: Array<{ plage: string; valeurs: string[] }>; page?: PageFeuille; protegee?: boolean; quadrillage?: boolean; dessins?: Dessin[]; dessinsInconnus?: string[] /* dessins Excel non affichables : signalés avant enregistrement */ }
export interface Classeur { feuilles: Feuille[]; feuilleActive: number }
export interface ResultatCellule { valeur: Valeur; erreur?: string /*#DIV/0! etc*/; explication?: string; avertissement?: string }

const COL_MAX = 16384
const LIGNE_MAX = 1048576

// ---------------------------------------------------------------- erreurs
class ErreurExcel extends Error {
  code: string
  constructor(code: string) { super(code); this.code = code }
}
const EXPLICATIONS: Record<string, string> = {
  '#DIV/0!': 'Division par zéro : le diviseur vaut 0 ou la cellule utilisée comme diviseur est vide.',
  '#REF!': 'Référence invalide : la cellule ou la feuille visée n\'existe plus (supprimée ou hors limites).',
  '#NOM?': 'Nom inconnu : la fonction ou le nom utilisé n\'est pas reconnu. Vérifiez l\'orthographe.',
  '#VALEUR!': 'Valeur incompatible : un texte est utilisé là où un nombre est attendu, ou la formule est mal écrite.',
  '#N/A': 'Valeur introuvable : la recherche n\'a trouvé aucune correspondance.',
  '#NUM!': 'Nombre impossible : le calcul donne un résultat qui n\'existe pas (par exemple la racine d\'un nombre négatif).',
  'Circulaire': 'Référence circulaire : cette cellule dépend d\'elle-même, directement ou par l\'intermédiaire d\'autres cellules.',
}
function lever(code: string): never { throw new ErreurExcel(code) }
function resultatErreur(code: string): ResultatCellule {
  return { valeur: null, erreur: code, explication: EXPLICATIONS[code] ?? 'Erreur de calcul.' }
}

// ---------------------------------------------------------------- références
export function colonneLettres(n: number): string {
  let s = ''
  let x = Math.floor(n)
  while (x > 0) { const r = (x - 1) % 26; s = String.fromCharCode(65 + r) + s; x = Math.floor((x - 1) / 26) }
  return s
}
export function colonneNumero(lettres: string): number {
  let n = 0
  for (const c of lettres.toUpperCase()) {
    const v = c.charCodeAt(0) - 64
    if (v < 1 || v > 26) return 0
    n = n * 26 + v
  }
  return n
}
export function analyserRef(ref: string): { col: number; ligne: number; colAbs: boolean; ligneAbs: boolean } | null {
  const m = /^(\$?)([A-Za-z]{1,3})(\$?)(\d+)$/.exec(ref.trim())
  if (!m) return null
  const col = colonneNumero(m[2]!)
  const ligne = parseInt(m[4]!, 10)
  if (col < 1 || col > COL_MAX || ligne < 1 || ligne > LIGNE_MAX) return null
  return { col, ligne, colAbs: m[1] === '$', ligneAbs: m[3] === '$' }
}
export function refTexte(col: number, ligne: number): string {
  return colonneLettres(col) + String(ligne)
}
function refAvecAbs(col: number, ligne: number, colAbs: boolean, ligneAbs: boolean): string {
  return (colAbs ? '$' : '') + colonneLettres(col) + (ligneAbs ? '$' : '') + String(ligne)
}

// ---------------------------------------------------------------- dates (série Excel, bug 1900 inclus)
function joursDepuis1899(jour: number, mois: number, annee: number): number {
  const d = new Date(Date.UTC(2000, mois - 1, jour))
  d.setUTCFullYear(annee)
  const base = Date.UTC(1899, 11, 31)
  return Math.round((d.getTime() - base) / 86400000)
}
export function serieDate(jj: number, mm: number, aaaa: number): number {
  if (aaaa === 1900 && mm === 2 && jj === 29) return 60 // 29/02/1900 fictif d'Excel
  const n = joursDepuis1899(jj, mm, aaaa)
  // À partir du 01/03/1900, Excel compte un jour de trop (le 29/02/1900 fictif).
  return aaaa > 1900 || (aaaa === 1900 && mm >= 3) ? n + 1 : n
}
export function dateDepuisSerie(n: number): { jour: number; mois: number; annee: number } {
  const s = Math.floor(n)
  if (s === 60) return { jour: 29, mois: 2, annee: 1900 }
  if (s === 0) return { jour: 0, mois: 1, annee: 1900 }
  const jours = s > 60 ? s - 1 : s
  const d = new Date(Date.UTC(1899, 11, 31) + jours * 86400000)
  return { jour: d.getUTCDate(), mois: d.getUTCMonth() + 1, annee: d.getUTCFullYear() }
}
// 0 = dimanche … 6 = samedi, cohérent avec les séries Excel (y compris avant mars 1900).
function jourSemaineSerie(n: number): number {
  return ((Math.floor(n) - 1) % 7 + 7) % 7
}
const JOURS_FR = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi']
const MOIS_FR = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']
function estBissextile(a: number): boolean { return a % 4 === 0 && (a % 100 !== 0 || a % 400 === 0) }
function joursDansMois(m: number, a: number): number {
  return [31, estBissextile(a) ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1] ?? 31
}

// ---------------------------------------------------------------- nombres : lecture et écriture FR
// Lit un nombre écrit en FR (1 234,56) ou en EN (1,234.56 / 1234.56). null si ce n'est pas un nombre.
function analyserNombreTexte(brut: string): number | null {
  let s = brut.trim().replace(/[ \u00a0\u202f]/g, '')
  if (s === '') return null
  // Téléphone (07…, +225…) ou identifiant long (IMEI) : reste du texte.
  if (/^(0\d+|\+\d{8,}|\d{16,})$/.test(s)) return null
  let signe = 1
  if (s.startsWith('+')) s = s.slice(1)
  else if (s.startsWith('-')) { signe = -1; s = s.slice(1) }
  let exposant = ''
  const me = /^(.+?)[eE]([+-]?\d+)$/.exec(s)
  if (me) { s = me[1]!; exposant = 'e' + me[2]! }
  const aVirgule = s.includes(',')
  const aPoint = s.includes('.')
  if (aVirgule && aPoint) {
    // Le dernier séparateur est le séparateur décimal, l'autre marque les milliers.
    if (s.lastIndexOf(',') > s.lastIndexOf('.')) s = s.replace(/\./g, '').replace(',', '.')
    else s = s.replace(/,/g, '')
  } else if (aVirgule) {
    const parties = s.split(',')
    if (parties.length > 2) {
      if (!parties.slice(1).every((p) => p.length === 3)) return null
      s = parties.join('')
    } else s = s.replace(',', '.')
  } else if (aPoint) {
    const parties = s.split('.')
    // « 385.000 » s'écrit pour 385 000 ici, jamais pour 385.
    if (parties.length > 2 || /^[1-9]\d{0,2}\.\d{3}$/.test(s)) {
      if (!parties.slice(1).every((p) => p.length === 3)) return null
      s = parties.join('')
    }
  }
  if (!/^(\d+(\.\d*)?|\.\d+)$/.test(s)) return null
  const v = signe * parseFloat(s + exposant)
  return Number.isFinite(v) ? v : null
}
function grouperMilliers(entier: string): string {
  return entier.replace(/\B(?=(\d{3})+(?!\d))/g, ' ')
}
// Nombre groupé à la française, au plus `decMax` décimales (zéros finaux retirés).
function nombreGroupe(v: number, decMax: number): string {
  const signe = v < 0 ? '-' : ''
  const fixe = Math.abs(v).toFixed(decMax)
  const [ent, decBrut = ''] = fixe.split('.')
  const dec = decBrut.replace(/0+$/, '')
  return signe + grouperMilliers(ent!) + (dec ? ',' + dec : '')
}
// Format « général » Excel : pas de groupement, virgule décimale.
function nombreGeneral(v: number): string {
  if (Object.is(v, -0)) return '0'
  if (Number.isInteger(v) && Math.abs(v) < 1e15) return String(v)
  const a = Math.abs(v)
  if (a >= 1e11 || (a < 1e-4 && a !== 0)) {
    const [mant, exp] = v.toExponential(5).split('e')
    const m = mant!.replace(/\.?0+$/, '').replace('.', ',')
    const e = parseInt(exp!, 10)
    return m + 'E' + (e >= 0 ? '+' : '-') + String(Math.abs(e)).padStart(2, '0')
  }
  const s = v.toFixed(10).replace(/0+$/, '').replace(/\.$/, '')
  return s.replace('.', ',')
}
function texteDeValeur(v: Valeur): string {
  if (v === null) return ''
  if (typeof v === 'boolean') return v ? 'VRAI' : 'FAUX'
  if (typeof v === 'number') return nombreGeneral(v)
  return v
}

// Format de la fonction TEXTE (motifs courants : 0, 0,00, # ##0, 0%, jj/mm/aaaa, littéraux "…").
function formaterAvecFormat(v: Valeur, format: string): string {
  const sections = format.split(';')
  let motif = sections[0] ?? 'General'
  if (typeof v === 'number' && v < 0 && sections.length > 1) motif = sections[1]!
  if (/general/i.test(motif)) return texteDeValeur(v)
  const litteraux: string[] = []
  let m = motif.replace(/"([^"]*)"/g, (_t, lit: string) => { litteraux.push(lit); return '\u0001' + (litteraux.length - 1) + '\u0002' })
  const estDate = /[jda y]/i.test(m.replace(/[0#]/g, '')) && !/[0#]/.test(m) && typeof v === 'number'
  if (estDate && typeof v === 'number') {
    const d = dateDepuisSerie(v)
    const js = jourSemaineSerie(v)
    const remplacements: Array<[RegExp, string]> = [
      [/jjjj|dddd/gi, JOURS_FR[js]!], [/jjj|ddd/gi, JOURS_FR[js]!.slice(0, 3)],
      [/jj|dd/gi, String(d.jour).padStart(2, '0')], [/j|d/gi, String(d.jour)],
      [/mmmm/gi, MOIS_FR[d.mois - 1]!], [/mmm/gi, MOIS_FR[d.mois - 1]!.slice(0, 3)],
      [/mm/gi, String(d.mois).padStart(2, '0')], [/m/gi, String(d.mois)],
      [/aaaa|yyyy/gi, String(d.annee)], [/aa|yy/gi, String(d.annee % 100).padStart(2, '0')],
    ]
    const faits: string[] = []
    for (const [re, val] of remplacements) {
      m = m.replace(re, () => { faits.push(val); return '\u0003' + (faits.length - 1) + '\u0004' })
    }
    m = m.replace(/\u0003(\d+)\u0004/g, (_t, i: string) => faits[Number(i)]!)
  } else if (typeof v === 'number') {
    const pourcent = m.includes('%')
    const valeur = pourcent ? v * 100 : v
    const motifNum = /[#0][#0 .,]*[#0]|[#0]/.exec(m)
    if (motifNum) {
      const motifTxt = motifNum[0]
      const sepDec = Math.max(motifTxt.lastIndexOf(','), motifTxt.lastIndexOf('.'))
      const dec = sepDec >= 0 ? motifTxt.slice(sepDec + 1).replace(/[^0#]/g, '').length : 0
      const groupe = /[#0][ ,][#0]/.test(motifTxt.slice(0, sepDec >= 0 ? sepDec : undefined))
      const signe = valeur < 0 ? '-' : ''
      const fixe = Math.abs(valeur).toFixed(dec)
      const [ent, decPart = ''] = fixe.split('.')
      const entFmt = groupe ? grouperMilliers(ent!) : ent!
      const numFmt = signe + entFmt + (dec > 0 ? ',' + decPart : '')
      m = m.slice(0, motifNum.index) + numFmt + m.slice(motifNum.index + motifTxt.length)
    } else {
      m = nombreGeneral(valeur) + m.replace('%', ' %')
    }
  } else {
    return texteDeValeur(v)
  }
  return m.replace(/\u0001(\d+)\u0002/g, (_t, i: string) => litteraux[Number(i)]!)
}

function heures(v: number, secondes: boolean): string {
  const total = Math.round(Math.abs(v) * (secondes ? 86400 : 1440)), base = secondes ? 3600 : 60
  const deux = (n: number) => String(n).padStart(2, '0')
  return (v < 0 && total ? '-' : '') + deux(Math.floor(total / base)) + ':'
    + (secondes ? deux(Math.floor(total / 60) % 60) + ':' + deux(total % 60) : deux(total % 60))
}
export function formaterValeur(r: ResultatCellule, style?: StyleCellule): string {
  if (r.erreur) return r.erreur
  const v = r.valeur
  if (v === null) return ''
  if (typeof v !== 'number') return texteDeValeur(v)
  switch (style?.format) {
    case 'montant': {
      const dec = Number.isInteger(v) ? 0 : 2
      const signe = v < 0 ? '-' : ''
      const fixe = Math.abs(v).toFixed(dec)
      const [ent, decPart] = fixe.split('.')
      return signe + grouperMilliers(ent!) + (decPart ? ',' + decPart : '') + ' F CFA'
    }
    case 'pourcentage': return nombreGroupe(v * 100, 2) + ' %'
    case 'date': {
      const d = dateDepuisSerie(v)
      return String(d.jour).padStart(2, '0') + '/' + String(d.mois).padStart(2, '0') + '/' + String(d.annee)
        + (/h/i.test(style.codeExcel ?? '') ? ' ' + heures(v - Math.floor(v), false) : '')
    }
    // Heure du jour (08:30) ou durée qui dépasse 24 heures (57:45).
    case 'heure': return heures(v - Math.floor(v), /s/i.test(style.codeExcel ?? ''))
    case 'duree': return heures(v, /s/i.test(style.codeExcel ?? ''))
    case 'nombre': return nombreGroupe(v, 10)
    default: return nombreGeneral(v)
  }
}

// ---------------------------------------------------------------- saisie utilisateur
export function analyserSaisie(texte: string): Cellule {
  if (texte.startsWith("'")) return { v: texte.slice(1) }
  const t = texte.trim()
  if (t === '') return {}
  if (t.startsWith('=') && t.length > 1) return { f: t.slice(1).trim() }
  const maj = t.toUpperCase()
  if (maj === 'VRAI' || maj === 'TRUE') return { v: true }
  if (maj === 'FAUX' || maj === 'FALSE') return { v: false }
  // Date jj/mm/aaaa (aussi jj-mm-aaaa, jj.mm.aaaa, jj/mm année courante)
  const md = /^(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{4}))?$/.exec(t)
  if (md) {
    const jj = Number(md[1]), mm = Number(md[2])
    const aaaa = md[3] ? Number(md[3]) : new Date().getFullYear()
    const fictif = aaaa === 1900 && mm === 2 && jj === 29
    if (mm >= 1 && mm <= 12 && jj >= 1 && (fictif || jj <= joursDansMois(mm, aaaa))) {
      return { v: serieDate(jj, mm, aaaa), style: { format: 'date' } }
    }
  }
  if (t.endsWith('%')) {
    const n = analyserNombreTexte(t.slice(0, -1))
    if (n !== null) return { v: n / 100, style: { format: 'pourcentage' } }
  }
  const n = analyserNombreTexte(t)
  if (n !== null) return { v: n }
  return { v: texte }
}

// ---------------------------------------------------------------- noms de fonctions FR <-> EN
const FR_VERS_EN: Record<string, string> = {
  'SOMME': 'SUM', 'MOYENNE': 'AVERAGE', 'MIN': 'MIN', 'MAX': 'MAX', 'NB': 'COUNT', 'NBVAL': 'COUNTA',
  'ARRONDI': 'ROUND', 'ARRONDI.SUP': 'ROUNDUP', 'ARRONDI.INF': 'ROUNDDOWN', 'ENT': 'INT', 'ABS': 'ABS',
  'MOD': 'MOD', 'SI': 'IF', 'SI.CONDITIONS': 'IFS', 'ET': 'AND', 'OU': 'OR', 'NON': 'NOT',
  'SIERREUR': 'IFERROR', 'ESTVIDE': 'ISBLANK', 'SOMME.SI': 'SUMIF', 'SOMME.SI.ENS': 'SUMIFS',
  'NB.SI': 'COUNTIF', 'NB.SI.ENS': 'COUNTIFS', 'SOMMEPROD': 'SUMPRODUCT', 'RECHERCHEV': 'VLOOKUP',
  'RECHERCHEX': 'XLOOKUP', 'INDEX': 'INDEX', 'EQUIV': 'MATCH', 'ÉQUIV': 'MATCH', 'CONCAT': 'CONCAT',
  'CONCATENER': 'CONCAT', 'GAUCHE': 'LEFT', 'DROITE': 'RIGHT', 'STXT': 'MID', 'NBCAR': 'LEN',
  'MAJUSCULE': 'UPPER', 'MINUSCULE': 'LOWER', 'SUPPRESPACE': 'TRIM', 'TEXTE': 'TEXT',
  'AUJOURDHUI': 'TODAY', 'DATE': 'DATE', 'ANNEE': 'YEAR', 'MOIS': 'MONTH', 'JOUR': 'DAY',
  'JOURS': 'DAYS', 'NB.JOURS.OUVRES': 'NETWORKDAYS',
}
const EN_VERS_FR: Record<string, string> = {}
for (const [fr, en] of Object.entries(FR_VERS_EN)) if (!(en in EN_VERS_FR)) EN_VERS_FR[en] = fr
function nomCanonique(nom: string): string {
  const n = nom.toUpperCase().replace(/^_XLFN\./, '')
  return FR_VERS_EN[n] ?? n
}

// ---------------------------------------------------------------- scanner de formule (réécritures)
// Parcourt une formule sans toucher aux textes "…" ni aux noms de feuille '…',
// et laisse un gestionnaire réécrire références, fonctions, nombres, séparateurs, erreurs.
export interface RefScan { col: number; ligne: number; colAbs: boolean; ligneAbs: boolean }
interface GestionnaireScan {
  reference?: (feuilleBrut: string | null, r1: RefScan, r2: RefScan | null) => string
  fonction?: (nom: string) => string
  booleen?: (nom: string) => string
  nombre?: (brut: string) => string
  separateur?: (c: string) => string
  erreur?: (code: string) => string
}
const RE_MOT = /^\$?[A-Za-zÀ-ÖØ-öø-ÿ_][A-Za-z0-9À-ÖØ-öø-ÿ_$]*(?:\.[A-Za-zÀ-ÖØ-öø-ÿ]+)*/
const RE_REF_MOT = /^(\$?)([A-Za-z]{1,3})(\$?)(\d+)$/
const RE_ERREUR = /^#(?:DIV\/0!|REF!|NOM\?|NAME\?|VALEUR!|VALUE!|N\/A|NUM!|NULL!)/i

function scannerFormule(f: string, mode: 'fr' | 'en', g: GestionnaireScan): string {
  const reNombre = mode === 'fr'
    ? /^\d+(?:,\d+)?(?:[eE][+-]?\d+)?|^\.\d+(?:[eE][+-]?\d+)?/
    : /^\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|^\.\d+(?:[eE][+-]?\d+)?/
  let sortie = ''
  let i = 0
  const lireRef = (pos: number): { ref: RefScan; fin: number } | null => {
    const m = RE_MOT.exec(f.slice(pos))
    if (!m) return null
    const mr = RE_REF_MOT.exec(m[0])
    if (!mr) return null
    return {
      ref: { col: colonneNumero(mr[2]!), ligne: parseInt(mr[4]!, 10), colAbs: mr[1] === '$', ligneAbs: mr[3] === '$' },
      fin: pos + m[0].length,
    }
  }
  const emettreRef = (feuilleBrut: string | null, r1: RefScan, posApres: number): number => {
    // Plage éventuelle : r1:r2 (le second bout peut répéter la feuille)
    if (f[posApres] === ':') {
      let p = posApres + 1
      const mFeuille = RE_MOT.exec(f.slice(p))
      if (mFeuille && f[p + mFeuille[0].length] === '!') p = p + mFeuille[0].length + 1
      const second = lireRef(p)
      if (second) {
        sortie += g.reference
          ? g.reference(feuilleBrut, r1, second.ref)
          : (feuilleBrut ? feuilleBrut + '!' : '') + refAvecAbs(r1.col, r1.ligne, r1.colAbs, r1.ligneAbs) + ':' + refAvecAbs(second.ref.col, second.ref.ligne, second.ref.colAbs, second.ref.ligneAbs)
        return second.fin
      }
    }
    sortie += g.reference
      ? g.reference(feuilleBrut, r1, null)
      : (feuilleBrut ? feuilleBrut + '!' : '') + refAvecAbs(r1.col, r1.ligne, r1.colAbs, r1.ligneAbs)
    return posApres
  }
  while (i < f.length) {
    const c = f[i]!
    if (c === '"') {
      let j = i + 1
      while (j < f.length) { if (f[j] === '"') { if (f[j + 1] === '"') { j += 2; continue } j++; break } j++ }
      sortie += f.slice(i, j); i = j; continue
    }
    if (c === "'") {
      let j = i + 1
      while (j < f.length) { if (f[j] === "'") { if (f[j + 1] === "'") { j += 2; continue } j++; break } j++ }
      const brut = f.slice(i, j)
      if (f[j] === '!') {
        const r = lireRef(j + 1)
        if (r) { i = emettreRef(brut, r.ref, r.fin); continue }
      }
      sortie += brut; i = j; continue
    }
    if (c === '#') {
      const m = RE_ERREUR.exec(f.slice(i))
      if (m) { sortie += g.erreur ? g.erreur(m[0]) : m[0]; i += m[0].length; continue }
    }
    if (/\d/.test(c) || (c === '.' && /\d/.test(f[i + 1] ?? ''))) {
      const m = reNombre.exec(f.slice(i))!
      sortie += g.nombre ? g.nombre(m[0]) : m[0]
      i += m[0].length; continue
    }
    const mMot = RE_MOT.exec(f.slice(i))
    if (mMot) {
      const mot = mMot[0]
      const apres = i + mot.length
      if (f[apres] === '!') {
        const r = lireRef(apres + 1)
        if (r) { i = emettreRef(mot, r.ref, r.fin); continue }
        sortie += mot; i = apres; continue
      }
      if (f[apres] === '(') {
        sortie += g.fonction ? g.fonction(mot) : mot
        i = apres; continue
      }
      const mr = RE_REF_MOT.exec(mot)
      if (mr) {
        i = emettreRef(null, { col: colonneNumero(mr[2]!), ligne: parseInt(mr[4]!, 10), colAbs: mr[1] === '$', ligneAbs: mr[3] === '$' }, apres)
        continue
      }
      const maj = mot.toUpperCase()
      if (maj === 'VRAI' || maj === 'FAUX' || maj === 'TRUE' || maj === 'FALSE') {
        sortie += g.booleen ? g.booleen(mot) : mot
      } else sortie += mot
      i = apres; continue
    }
    if (c === ';' || c === ',') {
      sortie += g.separateur ? g.separateur(c) : c
      i++; continue
    }
    sortie += c; i++
  }
  return sortie
}
function nomFeuilleBrut(brut: string | null): string | null {
  if (brut === null) return null
  if (brut.startsWith("'")) return brut.slice(1, -1).replace(/''/g, "'")
  return brut
}
function prefixeFeuille(brut: string | null): string { return brut ? brut + '!' : '' }

export function formuleVersExcel(f: string): string {
  return scannerFormule(f, 'fr', {
    fonction: (nom) => FR_VERS_EN[nom.toUpperCase()] ?? nom.toUpperCase(),
    booleen: (nom) => (nom.toUpperCase() === 'VRAI' ? 'TRUE' : nom.toUpperCase() === 'FAUX' ? 'FALSE' : nom.toUpperCase()),
    nombre: (brut) => brut.replace(',', '.'),
    separateur: (c) => (c === ';' ? ',' : c),
    erreur: (code) => (code.toUpperCase() === '#NOM?' ? '#NAME?' : code.toUpperCase() === '#VALEUR!' ? '#VALUE!' : code.toUpperCase()),
  })
}
export function formuleDepuisExcel(f: string): string {
  return scannerFormule(f, 'en', {
    fonction: (nom) => EN_VERS_FR[nom.toUpperCase().replace(/^_XLFN\./, '')] ?? nom.toUpperCase().replace(/^_XLFN\./, ''),
    booleen: (nom) => (nom.toUpperCase() === 'TRUE' ? 'VRAI' : nom.toUpperCase() === 'FALSE' ? 'FAUX' : nom.toUpperCase()),
    nombre: (brut) => brut.replace('.', ','),
    separateur: (c) => (c === ',' ? ';' : c),
    erreur: (code) => (code.toUpperCase() === '#NAME?' ? '#NOM?' : code.toUpperCase() === '#VALUE!' ? '#VALEUR!' : code.toUpperCase()),
  })
}

// Copie relative : les références sans $ suivent le déplacement, les $ restent fixes.
export function deplacerReferences(f: string, dCol: number, dLigne: number): string {
  return scannerFormule(f, 'fr', {
    reference: (feuilleBrut, r1, r2) => {
      const deplacer = (r: RefScan): RefScan | null => {
        const col = r.colAbs ? r.col : r.col + dCol
        const ligne = r.ligneAbs ? r.ligne : r.ligne + dLigne
        if (col < 1 || col > COL_MAX || ligne < 1 || ligne > LIGNE_MAX) return null
        return { col, ligne, colAbs: r.colAbs, ligneAbs: r.ligneAbs }
      }
      const a = deplacer(r1)
      const b = r2 ? deplacer(r2) : null
      if (!a || (r2 && !b)) return prefixeFeuille(feuilleBrut) + '#REF!'
      return prefixeFeuille(feuilleBrut) + refAvecAbs(a.col, a.ligne, a.colAbs, a.ligneAbs)
        + (b ? ':' + refAvecAbs(b.col, b.ligne, b.colAbs, b.ligneAbs) : '')
    },
  })
}

// Insertion (quantite > 0) ou suppression (quantite < 0) de lignes/colonnes :
// les références suivent, une plage traversée s'étend ou se réduit, une cible supprimée devient #REF!.
export function ajusterFormuleInsertion(
  f: string, axe: 'ligne' | 'colonne', position: number, quantite: number,
  feuilleFormule?: string, feuilleCible?: string,
): string {
  const cible = feuilleCible ?? feuilleFormule
  const concerne = (feuilleBrut: string | null): boolean => {
    if (cible === undefined) return true
    const nom = nomFeuilleBrut(feuilleBrut) ?? feuilleFormule ?? feuilleCible
    return nom !== undefined && nom.toLowerCase() === cible.toLowerCase()
  }
  const coord = (r: RefScan): number => (axe === 'ligne' ? r.ligne : r.col)
  const avecCoord = (r: RefScan, v: number): RefScan =>
    axe === 'ligne' ? { ...r, ligne: v } : { ...r, col: v }
  // Référence simple : nouvelle coordonnée, ou null si supprimée.
  const simple = (c: number): number | null => {
    if (quantite > 0) return c >= position ? c + quantite : c
    const n = -quantite
    if (c >= position && c < position + n) return null
    return c >= position + n ? c - n : c
  }
  // Plage [debut, fin] : nouvelles bornes, ou null si entièrement supprimée.
  const plage = (debut: number, fin: number): [number, number] | null => {
    if (quantite > 0) {
      if (position <= debut) return [debut + quantite, fin + quantite]
      if (position <= fin) return [debut, fin + quantite]
      return [debut, fin]
    }
    const n = -quantite
    const mapDebut = debut < position ? debut : debut >= position + n ? debut - n : position
    const mapFin = fin < position ? fin : fin >= position + n ? fin - n : position - 1
    return mapDebut > mapFin ? null : [mapDebut, mapFin]
  }
  return scannerFormule(f, 'fr', {
    reference: (feuilleBrut, r1, r2) => {
      const brut = (a: RefScan, b: RefScan | null): string =>
        prefixeFeuille(feuilleBrut) + refAvecAbs(a.col, a.ligne, a.colAbs, a.ligneAbs)
        + (b ? ':' + refAvecAbs(b.col, b.ligne, b.colAbs, b.ligneAbs) : '')
      if (!concerne(feuilleBrut) || quantite === 0) return brut(r1, r2)
      if (!r2) {
        const c = simple(coord(r1))
        return c === null ? prefixeFeuille(feuilleBrut) + '#REF!' : brut(avecCoord(r1, c), null)
      }
      const p = plage(Math.min(coord(r1), coord(r2)), Math.max(coord(r1), coord(r2)))
      if (!p) return prefixeFeuille(feuilleBrut) + '#REF!'
      const inverse = coord(r1) > coord(r2)
      return brut(avecCoord(r1, inverse ? p[1] : p[0]), avecCoord(r2, inverse ? p[0] : p[1]))
    },
  })
}

// Référence de colonne ou ligne entière (A:A, $A:$A, 1:1, Feuille!A:A) :
// le moteur ne la recalcule pas ; la formule d'origine et sa dernière
// valeur sont conservées, avec avertissement — jamais perdues, jamais 0
// (lot 18-2B point 8).
export function formulePlageEntiere(f: string): boolean {
  const sansTextes = f.replace(/"(?:[^"]|"")*"/g, '""')
  return /(?<![A-Za-z0-9_$])(?:\$?[A-Za-z]{1,3}:\$?[A-Za-z]{1,3}|\$?\d+:\$?\d+)(?![A-Za-z0-9_(])/.test(sansTextes)
}
const AVERTISSEMENT_PLAGE_ENTIERE =
  'Formule conservée telle quelle : la référence de colonne ou ligne entière (A:A) ' +
  "n'est pas recalculée ici, la dernière valeur du fichier est affichée."

// ---------------------------------------------------------------- analyse syntaxique des formules
type Noeud =
  | { type: 'nombre'; v: number }
  | { type: 'texte'; v: string }
  | { type: 'booleen'; v: boolean }
  | { type: 'vide' }
  | { type: 'nom'; nom: string }
  | { type: 'erreur'; code: string }
  | { type: 'ref'; feuille?: string; col: number; ligne: number }
  | { type: 'plage'; feuille?: string; c1: number; l1: number; c2: number; l2: number }
  | { type: 'appel'; nom: string; args: Noeud[] }
  | { type: 'binaire'; op: string; g: Noeud; d: Noeud }
  | { type: 'unaire'; op: string; e: Noeud }

type Jeton =
  | { t: 'nombre'; v: number }
  | { t: 'texte'; v: string }
  | { t: 'mot'; v: string }
  | { t: 'feuille'; nom: string }
  | { t: 'erreur'; code: string }
  | { t: 'op'; v: string }

function decouperFormule(f: string): Jeton[] {
  const jetons: Jeton[] = []
  let i = 0
  while (i < f.length) {
    const c = f[i]!
    if (c === ' ' || c === '\t' || c === '\n') { i++; continue }
    if (c === '"') {
      let j = i + 1
      let s = ''
      while (j < f.length) {
        if (f[j] === '"') { if (f[j + 1] === '"') { s += '"'; j += 2; continue } j++; break }
        s += f[j]; j++
      }
      jetons.push({ t: 'texte', v: s }); i = j; continue
    }
    if (c === "'") {
      let j = i + 1
      let s = ''
      while (j < f.length) {
        if (f[j] === "'") { if (f[j + 1] === "'") { s += "'"; j += 2; continue } j++; break }
        s += f[j]; j++
      }
      if (f[j] !== '!') lever('#VALEUR!')
      jetons.push({ t: 'feuille', nom: s }); i = j + 1; continue
    }
    if (c === '#') {
      const m = RE_ERREUR.exec(f.slice(i))
      if (!m) lever('#VALEUR!')
      const code = m[0].toUpperCase().replace('#NAME?', '#NOM?').replace('#VALUE!', '#VALEUR!')
      jetons.push({ t: 'erreur', code }); i += m[0].length; continue
    }
    if (/\d/.test(c) || (c === '.' && /\d/.test(f[i + 1] ?? ''))) {
      const m = /^\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?|^\.\d+(?:[eE][+-]?\d+)?/.exec(f.slice(i))!
      jetons.push({ t: 'nombre', v: parseFloat(m[0].replace(',', '.')) })
      i += m[0].length; continue
    }
    const mMot = RE_MOT.exec(f.slice(i))
    if (mMot) { jetons.push({ t: 'mot', v: mMot[0] }); i += mMot[0].length; continue }
    const deux = f.slice(i, i + 2)
    if (deux === '<>' || deux === '<=' || deux === '>=') { jetons.push({ t: 'op', v: deux }); i += 2; continue }
    if ('+-*/^&%();,:!=<>'.includes(c)) { jetons.push({ t: 'op', v: c }); i++; continue }
    lever('#VALEUR!')
  }
  return jetons
}

class Analyseur {
  private pos = 0
  private jetons: Jeton[]
  constructor(jetons: Jeton[]) { this.jetons = jetons }
  private peek(): Jeton | undefined { return this.jetons[this.pos] }
  private suivant(): Jeton | undefined { return this.jetons[this.pos++] }
  private estOp(v: string): boolean { const j = this.peek(); return j?.t === 'op' && j.v === v }
  private mangerOp(v: string): boolean { if (this.estOp(v)) { this.pos++; return true } return false }

  analyser(): Noeud {
    const n = this.comparaison()
    if (this.pos < this.jetons.length) lever('#VALEUR!')
    return n
  }
  private comparaison(): Noeud {
    let g = this.concat()
    for (;;) {
      const j = this.peek()
      if (j?.t === 'op' && ['=', '<>', '<', '<=', '>', '>='].includes(j.v)) {
        this.pos++
        g = { type: 'binaire', op: j.v, g, d: this.concat() }
      } else return g
    }
  }
  private concat(): Noeud {
    let g = this.additif()
    while (this.mangerOp('&')) g = { type: 'binaire', op: '&', g, d: this.additif() }
    return g
  }
  private additif(): Noeud {
    let g = this.multiplicatif()
    for (;;) {
      if (this.mangerOp('+')) g = { type: 'binaire', op: '+', g, d: this.multiplicatif() }
      else if (this.mangerOp('-')) g = { type: 'binaire', op: '-', g, d: this.multiplicatif() }
      else return g
    }
  }
  private multiplicatif(): Noeud {
    let g = this.puissance()
    for (;;) {
      if (this.mangerOp('*')) g = { type: 'binaire', op: '*', g, d: this.puissance() }
      else if (this.mangerOp('/')) g = { type: 'binaire', op: '/', g, d: this.puissance() }
      else return g
    }
  }
  private puissance(): Noeud {
    // Excel : ^ est associatif à gauche (2^3^2 = 64) et le moins unaire lie plus fort (-2^2 = 4).
    let g = this.unaire()
    while (this.mangerOp('^')) g = { type: 'binaire', op: '^', g, d: this.unaire() }
    return g
  }
  private unaire(): Noeud {
    if (this.mangerOp('-')) return { type: 'unaire', op: '-', e: this.unaire() }
    if (this.mangerOp('+')) return { type: 'unaire', op: '+', e: this.unaire() }
    return this.postfixe()
  }
  private postfixe(): Noeud {
    let n = this.primaire()
    while (this.mangerOp('%')) n = { type: 'unaire', op: '%', e: n }
    return n
  }
  private refDepuisMot(mot: string): { col: number; ligne: number } | null {
    const m = RE_REF_MOT.exec(mot)
    if (!m) return null
    return { col: colonneNumero(m[2]!), ligne: parseInt(m[4]!, 10) }
  }
  private refOuPlage(feuille: string | undefined, premier: { col: number; ligne: number }): Noeud {
    if (this.mangerOp(':')) {
      // Le second bout peut répéter un préfixe de feuille (Feuille!A1:Feuille!B2).
      let j = this.peek()
      if (j?.t === 'feuille') { this.pos++; j = this.peek() }
      else if (j?.t === 'mot' && this.jetons[this.pos + 1]?.t === 'op' && (this.jetons[this.pos + 1] as { v: string }).v === '!') {
        this.pos += 2; j = this.peek()
      }
      if (j?.t !== 'mot') lever('#VALEUR!')
      this.pos++
      const second = this.refDepuisMot(j.v)
      if (!second) lever('#VALEUR!')
      return {
        type: 'plage', feuille,
        c1: Math.min(premier.col, second.col), l1: Math.min(premier.ligne, second.ligne),
        c2: Math.max(premier.col, second.col), l2: Math.max(premier.ligne, second.ligne),
      }
    }
    return { type: 'ref', feuille, col: premier.col, ligne: premier.ligne }
  }
  private primaire(): Noeud {
    const j = this.suivant()
    if (!j) lever('#VALEUR!')
    if (j.t === 'nombre') return { type: 'nombre', v: j.v }
    if (j.t === 'texte') return { type: 'texte', v: j.v }
    if (j.t === 'erreur') return { type: 'erreur', code: j.code }
    if (j.t === 'op' && j.v === '(') {
      const n = this.comparaison()
      if (!this.mangerOp(')')) lever('#VALEUR!')
      return n
    }
    if (j.t === 'feuille') {
      const r = this.suivant()
      if (r?.t !== 'mot') lever('#VALEUR!')
      const ref = this.refDepuisMot(r.v)
      if (!ref) lever('#VALEUR!')
      return this.refOuPlage(j.nom, ref)
    }
    if (j.t === 'mot') {
      if (this.estOp('!')) {
        this.pos++
        const r = this.suivant()
        if (r?.t !== 'mot') lever('#VALEUR!')
        const ref = this.refDepuisMot(r.v)
        if (!ref) lever('#VALEUR!')
        return this.refOuPlage(j.v, ref)
      }
      if (this.mangerOp('(')) {
        const args: Noeud[] = []
        if (!this.estOp(')')) {
          for (;;) {
            if (this.estOp(';') || this.estOp(',') || this.estOp(')')) args.push({ type: 'vide' })
            else args.push(this.comparaison())
            if (this.mangerOp(';') || this.mangerOp(',')) {
              if (this.estOp(')')) { args.push({ type: 'vide' }); break }
              continue
            }
            break
          }
        }
        if (!this.mangerOp(')')) lever('#VALEUR!')
        return { type: 'appel', nom: nomCanonique(j.v), args }
      }
      const maj = j.v.toUpperCase()
      if (maj === 'VRAI' || maj === 'TRUE') return { type: 'booleen', v: true }
      if (maj === 'FAUX' || maj === 'FALSE') return { type: 'booleen', v: false }
      const ref = this.refDepuisMot(j.v)
      if (ref) return this.refOuPlage(undefined, ref)
      return { type: 'nom', nom: j.v }
    }
    return lever('#VALEUR!')
  }
}

const cacheAnalyses = new Map<string, Noeud | ErreurExcel>()
function analyserFormule(f: string): Noeud {
  const enCache = cacheAnalyses.get(f)
  if (enCache instanceof ErreurExcel) throw enCache
  if (enCache) return enCache
  if (cacheAnalyses.size > 10000) cacheAnalyses.clear()
  try {
    const n = new Analyseur(decouperFormule(f)).analyser()
    cacheAnalyses.set(f, n)
    return n
  } catch (e) {
    if (e instanceof ErreurExcel) cacheAnalyses.set(f, e)
    throw e
  }
}

// ---------------------------------------------------------------- évaluation
interface InfoCellule { cle: string; feuille: Feuille; ref: string; col: number; ligne: number; cellule: Cellule }
interface PlageVal {
  __plage: true; feuille: string; c1: number; l1: number; c2: number; l2: number
  valeurs: Array<Array<Valeur | ErreurExcel>>
}
type ValInterne = Valeur | PlageVal
function estPlage(v: ValInterne): v is PlageVal {
  return typeof v === 'object' && v !== null && '__plage' in v
}
interface Contexte {
  classeur: Classeur
  resultats: Map<string, ResultatCellule>
  feuilleNom: string
  feuillesParNom: Map<string, Feuille>
  infosParFeuille?: Map<string, InfoCellule[]>
}
function indexFeuilles(classeur: Classeur): Map<string, Feuille> {
  const m = new Map<string, Feuille>()
  for (const f of classeur.feuilles) m.set(f.nom.toLowerCase(), f)
  return m
}
function celluleNonVide(c: Cellule | undefined): boolean {
  return !!c && ((c.f !== undefined && c.f !== '') || (c.v !== undefined && c.v !== null))
}
// Valeur brute d'une cellule : null si vide, ErreurExcel si elle est en erreur.
function valeurBrute(ctx: Contexte, feuilleNom: string, col: number, ligne: number): Valeur | ErreurExcel {
  const feuille = ctx.feuillesParNom.get(feuilleNom.toLowerCase())
  if (!feuille) return new ErreurExcel('#REF!')
  if (col < 1 || col > COL_MAX || ligne < 1 || ligne > LIGNE_MAX) return new ErreurExcel('#REF!')
  const ref = refTexte(col, ligne)
  const r = ctx.resultats.get(feuille.nom + '!' + ref)
  if (r) return r.erreur ? new ErreurExcel(r.erreur) : r.valeur
  const cellule = feuille.cellules[ref]
  if (!celluleNonVide(cellule)) return null
  if (cellule!.f) return new ErreurExcel('Circulaire') // pas encore calculée : dépendance circulaire
  return cellule!.v ?? null
}
function scalaire(v: ValInterne): Valeur {
  if (estPlage(v)) {
    if (v.c1 === v.c2 && v.l1 === v.l2) {
      const x = v.valeurs[0]![0]!
      if (x instanceof ErreurExcel) throw x
      return x
    }
    lever('#VALEUR!')
  }
  return v
}
function versNombre(v: ValInterne): number {
  const x = scalaire(v)
  if (x === null) return 0
  if (typeof x === 'number') return x
  if (typeof x === 'boolean') return x ? 1 : 0
  const t = x.trim()
  if (t.endsWith('%')) {
    const n = analyserNombreTexte(t.slice(0, -1))
    if (n !== null) return n / 100
  }
  const n = analyserNombreTexte(t)
  if (n !== null) return n
  const md = /^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/.exec(t)
  if (md) return serieDate(Number(md[1]), Number(md[2]), Number(md[3]))
  return lever('#VALEUR!')
}
function versBooleen(v: ValInterne): boolean {
  const x = scalaire(v)
  if (x === null) return false
  if (typeof x === 'boolean') return x
  if (typeof x === 'number') return x !== 0
  const maj = x.trim().toUpperCase()
  if (maj === 'VRAI' || maj === 'TRUE') return true
  if (maj === 'FAUX' || maj === 'FALSE') return false
  return lever('#VALEUR!')
}
function versTexte(v: ValInterne): string { return texteDeValeur(scalaire(v)) }

// Comparaison Excel : nombre < texte < booléen, texte insensible à la casse,
// une cellule vide vaut 0, "" ou FAUX selon l'autre membre.
function rangType(v: Valeur): number {
  return typeof v === 'number' ? 0 : typeof v === 'string' ? 1 : 2
}
function comparerValeurs(a: Valeur, b: Valeur): number {
  if (a === null && b === null) return 0
  if (a === null) a = typeof b === 'number' ? 0 : typeof b === 'string' ? '' : false
  if (b === null) b = typeof a === 'number' ? 0 : typeof a === 'string' ? '' : false
  const ra = rangType(a), rb = rangType(b)
  if (ra !== rb) return ra - rb
  if (typeof a === 'number' && typeof b === 'number') return a < b ? -1 : a > b ? 1 : 0
  if (typeof a === 'boolean' && typeof b === 'boolean') return a === b ? 0 : a ? 1 : -1
  const sa = String(a).toLowerCase(), sb = String(b).toLowerCase()
  return sa < sb ? -1 : sa > sb ? 1 : 0
}

function evaluer(n: Noeud, ctx: Contexte): ValInterne {
  switch (n.type) {
    case 'nombre': return n.v
    case 'texte': return n.v
    case 'booleen': return n.v
    case 'vide': return null
    case 'nom': return lever('#NOM?')
    case 'erreur': return lever(n.code)
    case 'ref': {
      const x = valeurBrute(ctx, n.feuille ?? ctx.feuilleNom, n.col, n.ligne)
      if (x instanceof ErreurExcel) throw x
      return x
    }
    case 'plage': {
      const nom = n.feuille ?? ctx.feuilleNom
      const feuille = ctx.feuillesParNom.get(nom.toLowerCase())
      if (!feuille) lever('#REF!')
      if (n.c2 > COL_MAX || n.l2 > LIGNE_MAX) lever('#REF!')
      const valeurs: Array<Array<Valeur | ErreurExcel>> = []
      for (let l = n.l1; l <= n.l2; l++) {
        const ligne: Array<Valeur | ErreurExcel> = []
        for (let c = n.c1; c <= n.c2; c++) ligne.push(valeurBrute(ctx, feuille.nom, c, l))
        valeurs.push(ligne)
      }
      return { __plage: true, feuille: feuille.nom, c1: n.c1, l1: n.l1, c2: n.c2, l2: n.l2, valeurs }
    }
    case 'unaire': {
      if (n.op === '%') return versNombre(evaluer(n.e, ctx)) / 100
      const v = versNombre(evaluer(n.e, ctx))
      return n.op === '-' ? -v : v
    }
    case 'binaire': {
      if (n.op === '&') return versTexte(evaluer(n.g, ctx)) + versTexte(evaluer(n.d, ctx))
      if (['=', '<>', '<', '<=', '>', '>='].includes(n.op)) {
        const cmp = comparerValeurs(scalaire(evaluer(n.g, ctx)), scalaire(evaluer(n.d, ctx)))
        switch (n.op) {
          case '=': return cmp === 0
          case '<>': return cmp !== 0
          case '<': return cmp < 0
          case '<=': return cmp <= 0
          case '>': return cmp > 0
          default: return cmp >= 0
        }
      }
      const vg = evaluer(n.g, ctx)
      const vd = evaluer(n.d, ctx)
      const a = typeof vg === 'number' ? vg : versNombre(vg)
      const b = typeof vd === 'number' ? vd : versNombre(vd)
      let r: number
      switch (n.op) {
        case '+': r = a + b; break
        case '-': r = a - b; break
        case '*': r = a * b; break
        case '/': if (b === 0) lever('#DIV/0!'); r = a / b; break
        case '^':
          if (a === 0 && b === 0) lever('#NUM!')
          if (a === 0 && b < 0) lever('#DIV/0!')
          r = Math.pow(a, b); break
        default: return lever('#VALEUR!')
      }
      if (!Number.isFinite(r)) lever('#NUM!')
      return r
    }
    case 'appel': return evaluerAppel(n.nom, n.args, ctx)
  }
}

// Un argument qui est une référence/plage suit la sémantique « plage » d'Excel
// (texte et booléens ignorés dans les agrégats) ; une valeur directe est convertie.
function estReference(n: Noeud): boolean { return n.type === 'ref' || n.type === 'plage' }

function collecterNombres(args: Noeud[], ctx: Contexte, mode: 'agregat' | 'nb'): number[] {
  const out: number[] = []
  for (const arg of args) {
    if (arg.type === 'plage') {
      const nom = arg.feuille ?? ctx.feuilleNom
      const feuille = ctx.feuillesParNom.get(nom.toLowerCase())
      if (!feuille) lever('#REF!')
      const infos = ctx.infosParFeuille?.get(feuille.nom)
      if (infos) {
        for (const info of infos) {
          if (info.col < arg.c1 || info.col > arg.c2 || info.ligne < arg.l1 || info.ligne > arg.l2) continue
          const r = ctx.resultats.get(info.cle)
          if (!r) { if (info.cellule.f) lever('Circulaire'); continue }
          if (r.erreur) lever(r.erreur)
          if (typeof r.valeur === 'number') out.push(r.valeur)
        }
      } else {
        for (let l = arg.l1; l <= arg.l2; l++) {
          for (let c = arg.c1; c <= arg.c2; c++) {
            const x = valeurBrute(ctx, nom, c, l)
            if (x instanceof ErreurExcel) throw x
            if (typeof x === 'number') out.push(x)
          }
        }
      }
      continue
    }
    const v = evaluer(arg, ctx)
    if (estPlage(v)) {
      for (const ligne of v.valeurs) for (const x of ligne) {
        if (x instanceof ErreurExcel) throw x
        if (typeof x === 'number') out.push(x)
      }
    } else if (estReference(arg)) {
      if (typeof v === 'number') out.push(v)
    } else if (v !== null) {
      if (mode === 'nb') {
        // NB("5") = 1, NB("texte") = 0, NB(VRAI) = 1
        if (typeof v === 'number' || typeof v === 'boolean') out.push(versNombre(v))
        else { const n = analyserNombreTexte(v.trim()); if (n !== null) out.push(n) }
      } else out.push(versNombre(v))
    }
  }
  return out
}
function plageArg(arg: Noeud, ctx: Contexte): PlageVal {
  const v = evaluer(arg, ctx)
  if (estPlage(v)) return v
  return { __plage: true, feuille: ctx.feuilleNom, c1: 1, l1: 1, c2: 1, l2: 1, valeurs: [[v]] }
}
// Cellule d'une plage décalée (SOMME.SI redimensionne la plage de somme à la taille du critère).
function valeurDecalee(p: PlageVal, dl: number, dc: number, ctx: Contexte): Valeur | ErreurExcel {
  if (dl < p.valeurs.length && dc < (p.valeurs[0]?.length ?? 0)) return p.valeurs[dl]![dc]!
  return valeurBrute(ctx, p.feuille, p.c1 + dc, p.l1 + dl)
}

// Critères NB.SI / SOMME.SI : ">5", "<>x", "texte", jokers * et ? (~ pour les échapper).
function motifJoker(motif: string): RegExp {
  let re = '^'
  for (let i = 0; i < motif.length; i++) {
    const c = motif[i]!
    if (c === '~' && i + 1 < motif.length) { re += motif[++i]!.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') }
    else if (c === '*') re += '.*'
    else if (c === '?') re += '.'
    else re += c.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  }
  return new RegExp(re + '$', 'i')
}
function correspondCritere(cellule: Valeur | ErreurExcel, critere: Valeur): boolean {
  if (cellule instanceof ErreurExcel) return false
  if (typeof critere === 'number') {
    if (typeof cellule === 'number') return cellule === critere
    if (typeof cellule === 'string') return analyserNombreTexte(cellule.trim()) === critere
    return false
  }
  if (typeof critere === 'boolean') return cellule === critere
  if (critere === null) return cellule === null
  const m = /^(>=|<=|<>|=|>|<)?([\s\S]*)$/.exec(critere)!
  const op = m[1] ?? ''
  const reste = m[2]!
  if (reste === '') {
    if (op === '<>') return cellule !== null && cellule !== ''
    return cellule === null || cellule === ''
  }
  const nombreCritere = analyserNombreTexte(reste.trim())
  if (nombreCritere !== null) {
    let x: number | null = null
    if (typeof cellule === 'number') x = cellule
    else if (typeof cellule === 'string' && (op === '' || op === '=' || op === '<>')) x = analyserNombreTexte(cellule.trim())
    if (x === null) return op === '<>' && cellule !== null
    switch (op) {
      case '': case '=': return x === nombreCritere
      case '<>': return x !== nombreCritere
      case '>': return x > nombreCritere
      case '>=': return x >= nombreCritere
      case '<': return x < nombreCritere
      case '<=': return x <= nombreCritere
    }
  }
  const maj = reste.trim().toUpperCase()
  if (maj === 'VRAI' || maj === 'FAUX' || maj === 'TRUE' || maj === 'FALSE') {
    const b = maj === 'VRAI' || maj === 'TRUE'
    return op === '<>' ? cellule !== b && cellule !== null : cellule === b
  }
  if (op === '' || op === '=' || op === '<>') {
    if (typeof cellule !== 'string') return op === '<>' && cellule !== null
    const ok = motifJoker(reste).test(cellule)
    return op === '<>' ? !ok : ok
  }
  if (cellule === null) return false
  const cmp = comparerValeurs(cellule, reste)
  switch (op) {
    case '>': return cmp > 0
    case '>=': return cmp >= 0
    case '<': return cmp < 0
    case '<=': return cmp <= 0
    default: return false
  }
}

// Égalité de recherche (RECHERCHEV exact, EQUIV 0, RECHERCHEX) : types stricts, casse ignorée, jokers si demandés.
function egalRecherche(cellule: Valeur | ErreurExcel, cherche: Valeur, jokers: boolean): boolean {
  if (cellule instanceof ErreurExcel) return false
  if (typeof cherche === 'string' && typeof cellule === 'string') {
    return jokers ? motifJoker(cherche).test(cellule) : cellule.toLowerCase() === cherche.toLowerCase()
  }
  if (cellule === null) return cherche === null
  return typeof cellule === typeof cherche && cellule === cherche
}
function arrondiExcel(v: number, decimales: number, mode: 'proche' | 'sup' | 'inf'): number {
  const facteur = Math.pow(10, decimales)
  const x = Math.abs(v) * facteur
  let r: number
  if (mode === 'proche') r = Math.floor(x + 0.5 + 1e-7) // demi loin de zéro, tolérance flottante
  else if (mode === 'sup') r = Math.ceil(x - 1e-9)
  else r = Math.floor(x + 1e-9)
  return (v < 0 ? -r : r) / facteur
}

function evaluerAppel(nom: string, args: Noeud[], ctx: Contexte): ValInterne {
  const arg = (i: number): ValInterne => (args[i] ? evaluer(args[i]!, ctx) : null)
  const num = (i: number): number => versNombre(arg(i))
  const txt = (i: number): string => versTexte(arg(i))
  const besoin = (min: number): void => { if (args.length < min) lever('#VALEUR!') }

  switch (nom) {
    case 'SUM': return collecterNombres(args, ctx, 'agregat').reduce((a, b) => a + b, 0)
    case 'AVERAGE': {
      const ns = collecterNombres(args, ctx, 'agregat')
      if (ns.length === 0) lever('#DIV/0!')
      return ns.reduce((a, b) => a + b, 0) / ns.length
    }
    case 'MIN': { const ns = collecterNombres(args, ctx, 'agregat'); return ns.length ? Math.min(...ns) : 0 }
    case 'MAX': { const ns = collecterNombres(args, ctx, 'agregat'); return ns.length ? Math.max(...ns) : 0 }
    case 'COUNT': return collecterNombres(args, ctx, 'nb').length
    case 'COUNTA': {
      let n = 0
      for (const a of args) {
        const v = evaluer(a, ctx)
        if (estPlage(v)) {
          for (const ligne of v.valeurs) for (const x of ligne) if (x !== null) n++
        } else if (v !== null) n++
      }
      return n
    }
    case 'ROUND': besoin(1); return arrondiExcel(num(0), Math.trunc(args[1] ? num(1) : 0), 'proche')
    case 'ROUNDUP': besoin(1); return arrondiExcel(num(0), Math.trunc(args[1] ? num(1) : 0), 'sup')
    case 'ROUNDDOWN': besoin(1); return arrondiExcel(num(0), Math.trunc(args[1] ? num(1) : 0), 'inf')
    case 'INT': besoin(1); return Math.floor(num(0))
    case 'ABS': besoin(1); return Math.abs(num(0))
    case 'MOD': {
      besoin(2)
      const a = num(0), b = num(1)
      if (b === 0) lever('#DIV/0!')
      return a - b * Math.floor(a / b)
    }
    case 'IF': {
      besoin(1)
      if (versBooleen(arg(0))) return args[1] ? evaluer(args[1]!, ctx) : true
      return args[2] ? evaluer(args[2]!, ctx) : false
    }
    case 'IFS': {
      for (let i = 0; i + 1 < args.length; i += 2) {
        if (versBooleen(evaluer(args[i]!, ctx))) return evaluer(args[i + 1]!, ctx)
      }
      return lever('#N/A')
    }
    case 'AND': case 'OR': {
      const valeurs: boolean[] = []
      for (const a of args) {
        const v = evaluer(a, ctx)
        if (estPlage(v)) {
          for (const ligne of v.valeurs) for (const x of ligne) {
            if (x instanceof ErreurExcel) throw x
            if (typeof x === 'boolean') valeurs.push(x)
            else if (typeof x === 'number') valeurs.push(x !== 0)
          }
        } else if (estReference(a)) {
          if (typeof v === 'boolean') valeurs.push(v)
          else if (typeof v === 'number') valeurs.push(v !== 0)
        } else if (v !== null) valeurs.push(versBooleen(v))
      }
      if (valeurs.length === 0) lever('#VALEUR!')
      return nom === 'AND' ? valeurs.every(Boolean) : valeurs.some(Boolean)
    }
    case 'NOT': besoin(1); return !versBooleen(arg(0))
    case 'IFERROR': {
      besoin(1)
      try { return evaluer(args[0]!, ctx) } catch (e) {
        if (e instanceof ErreurExcel) return args[1] ? evaluer(args[1]!, ctx) : null
        throw e
      }
    }
    case 'ISBLANK': {
      besoin(1)
      const a = args[0]!
      if (a.type === 'ref') {
        const feuille = ctx.feuillesParNom.get((a.feuille ?? ctx.feuilleNom).toLowerCase())
        if (!feuille) lever('#REF!')
        return !celluleNonVide(feuille.cellules[refTexte(a.col, a.ligne)])
      }
      return scalaire(evaluer(a, ctx)) === null
    }
    case 'SUMIF': case 'COUNTIF': {
      besoin(2)
      const plage = plageArg(args[0]!, ctx)
      const critere = scalaire(arg(1))
      const somme = nom === 'SUMIF' && args[2] ? plageArg(args[2]!, ctx) : null
      let total = 0
      for (let dl = 0; dl < plage.valeurs.length; dl++) {
        for (let dc = 0; dc < plage.valeurs[dl]!.length; dc++) {
          if (!correspondCritere(plage.valeurs[dl]![dc]!, critere)) continue
          if (nom === 'COUNTIF') { total++; continue }
          const x = somme ? valeurDecalee(somme, dl, dc, ctx) : plage.valeurs[dl]![dc]!
          if (x instanceof ErreurExcel) throw x
          if (typeof x === 'number') total += x
        }
      }
      return total
    }
    case 'SUMIFS': case 'COUNTIFS': {
      const decalage = nom === 'SUMIFS' ? 1 : 0
      besoin(decalage + 2)
      const somme = nom === 'SUMIFS' ? plageArg(args[0]!, ctx) : null
      const paires: Array<{ plage: PlageVal; critere: Valeur }> = []
      for (let i = decalage; i + 1 < args.length; i += 2) {
        paires.push({ plage: plageArg(args[i]!, ctx), critere: scalaire(evaluer(args[i + 1]!, ctx)) })
      }
      const base = somme ?? paires[0]!.plage
      let total = 0
      for (let dl = 0; dl < base.valeurs.length; dl++) {
        for (let dc = 0; dc < base.valeurs[dl]!.length; dc++) {
          if (!paires.every((p) => correspondCritere(valeurDecalee(p.plage, dl, dc, ctx), p.critere))) continue
          if (nom === 'COUNTIFS') { total++; continue }
          const x = base.valeurs[dl]![dc]!
          if (x instanceof ErreurExcel) throw x
          if (typeof x === 'number') total += x
        }
      }
      return total
    }
    case 'SUMPRODUCT': {
      besoin(1)
      const plages = args.map((a) => plageArg(a, ctx))
      const lignes = plages[0]!.valeurs.length
      const colonnes = plages[0]!.valeurs[0]?.length ?? 0
      let total = 0
      for (let dl = 0; dl < lignes; dl++) {
        for (let dc = 0; dc < colonnes; dc++) {
          let produit = 1
          for (const p of plages) {
            if (p.valeurs.length !== lignes || (p.valeurs[0]?.length ?? 0) !== colonnes) lever('#VALEUR!')
            const x = p.valeurs[dl]![dc]!
            if (x instanceof ErreurExcel) throw x
            produit *= typeof x === 'number' ? x : 0
          }
          total += produit
        }
      }
      return total
    }
    case 'VLOOKUP': {
      besoin(3)
      const cherche = scalaire(arg(0))
      const plage = plageArg(args[1]!, ctx)
      const colonne = Math.trunc(num(2))
      if (colonne < 1) lever('#VALEUR!')
      if (colonne > (plage.valeurs[0]?.length ?? 0)) lever('#REF!')
      const approx = args[3] ? versBooleen(arg(3)) : true
      let trouve = -1
      for (let dl = 0; dl < plage.valeurs.length; dl++) {
        const x = plage.valeurs[dl]![0]!
        if (!approx) {
          if (egalRecherche(x, cherche, true)) { trouve = dl; break }
        } else if (!(x instanceof ErreurExcel) && x !== null && comparerValeurs(x, cherche) <= 0) {
          trouve = dl
        } else if (x !== null && !(x instanceof ErreurExcel)) break
      }
      if (trouve < 0) lever('#N/A')
      const x = plage.valeurs[trouve]![colonne - 1]!
      if (x instanceof ErreurExcel) throw x
      return x ?? 0
    }
    case 'XLOOKUP': {
      besoin(3)
      const cherche = scalaire(arg(0))
      const recherche = plageArg(args[1]!, ctx)
      const retour = plageArg(args[2]!, ctx)
      const modeCorrespondance = args[4] ? Math.trunc(num(4)) : 0
      const modeRecherche = args[5] ? Math.trunc(num(5)) : 1
      const enColonne = (recherche.valeurs[0]?.length ?? 0) === 1
      const liste: Array<Valeur | ErreurExcel> = enColonne
        ? recherche.valeurs.map((l) => l[0]!)
        : recherche.valeurs[0]!
      const indices = liste.map((_, i) => i)
      if (modeRecherche < 0) indices.reverse()
      let trouve = -1
      if (modeCorrespondance === 0 || modeCorrespondance === 2) {
        for (const i of indices) {
          if (egalRecherche(liste[i]!, cherche, modeCorrespondance === 2)) { trouve = i; break }
        }
      } else {
        // -1 : exact ou juste en dessous ; 1 : exact ou juste au-dessus
        let meilleur: Valeur = null
        for (const i of indices) {
          const x = liste[i]!
          if (x instanceof ErreurExcel || x === null) continue
          if (egalRecherche(x, cherche, false)) { trouve = i; break }
          const cmp = comparerValeurs(x, cherche)
          if (modeCorrespondance === -1 && cmp < 0 && (meilleur === null || comparerValeurs(x, meilleur) > 0)) { meilleur = x; trouve = i }
          if (modeCorrespondance === 1 && cmp > 0 && (meilleur === null || comparerValeurs(x, meilleur) < 0)) { meilleur = x; trouve = i }
        }
      }
      if (trouve < 0) {
        if (args[3]) return evaluer(args[3]!, ctx)
        lever('#N/A')
      }
      const x = enColonne ? valeurDecalee(retour, trouve, 0, ctx) : valeurDecalee(retour, 0, trouve, ctx)
      if (x instanceof ErreurExcel) throw x
      return x ?? 0
    }
    case 'INDEX': {
      besoin(2)
      const plage = plageArg(args[0]!, ctx)
      const lignes = plage.valeurs.length
      const colonnes = plage.valeurs[0]?.length ?? 0
      let l = Math.trunc(num(1))
      let c = args[2] ? Math.trunc(num(2)) : 0
      if (!args[2]) {
        if (lignes === 1 && colonnes > 1) { c = l; l = 1 }
        else if (colonnes === 1) c = 1
        else if (lignes === 1) c = 1
      }
      if (l === 0 && c >= 1 && c <= colonnes) {
        return { ...plage, c1: plage.c1 + c - 1, c2: plage.c1 + c - 1, valeurs: plage.valeurs.map((ligne) => [ligne[c - 1]!]) }
      }
      if (c === 0 && l >= 1 && l <= lignes) {
        return { ...plage, l1: plage.l1 + l - 1, l2: plage.l1 + l - 1, valeurs: [plage.valeurs[l - 1]!] }
      }
      if (l < 1 || l > lignes || c < 1 || c > colonnes) lever('#REF!')
      const x = plage.valeurs[l - 1]![c - 1]!
      if (x instanceof ErreurExcel) throw x
      return x ?? 0
    }
    case 'MATCH': {
      besoin(2)
      const cherche = scalaire(arg(0))
      const plage = plageArg(args[1]!, ctx)
      const lignes = plage.valeurs.length
      const colonnes = plage.valeurs[0]?.length ?? 0
      if (lignes > 1 && colonnes > 1) lever('#N/A')
      const liste = colonnes === 1 ? plage.valeurs.map((l) => l[0]!) : plage.valeurs[0]!
      const type = args[2] ? Math.trunc(num(2)) : 1
      let trouve = -1
      for (let i = 0; i < liste.length; i++) {
        const x = liste[i]!
        if (type === 0) {
          if (egalRecherche(x, cherche, true)) { trouve = i; break }
        } else if (x instanceof ErreurExcel || x === null) continue
        else if (type === 1 && comparerValeurs(x, cherche) <= 0) trouve = i
        else if (type === -1 && comparerValeurs(x, cherche) >= 0) trouve = i
        else break
      }
      if (trouve < 0) lever('#N/A')
      return trouve + 1
    }
    case 'CONCAT': {
      let s = ''
      for (const a of args) {
        const v = evaluer(a, ctx)
        if (estPlage(v)) {
          for (const ligne of v.valeurs) for (const x of ligne) {
            if (x instanceof ErreurExcel) throw x
            s += texteDeValeur(x)
          }
        } else s += versTexte(v)
      }
      return s
    }
    case 'LEFT': case 'RIGHT': {
      besoin(1)
      const s = txt(0)
      const n = args[1] ? Math.trunc(num(1)) : 1
      if (n < 0) lever('#VALEUR!')
      return nom === 'LEFT' ? s.slice(0, n) : s.slice(Math.max(0, s.length - n))
    }
    case 'MID': {
      besoin(3)
      const s = txt(0)
      const debut = Math.trunc(num(1))
      const n = Math.trunc(num(2))
      if (debut < 1 || n < 0) lever('#VALEUR!')
      return s.slice(debut - 1, debut - 1 + n)
    }
    case 'LEN': besoin(1); return txt(0).length
    case 'UPPER': besoin(1); return txt(0).toUpperCase()
    case 'LOWER': besoin(1); return txt(0).toLowerCase()
    case 'TRIM': besoin(1); return txt(0).replace(/ +/g, ' ').trim()
    case 'TEXT': besoin(2); return formaterAvecFormat(scalaire(arg(0)), txt(1))
    case 'TODAY': {
      const d = new Date()
      return serieDate(d.getDate(), d.getMonth() + 1, d.getFullYear())
    }
    case 'DATE': {
      besoin(3)
      let annee = Math.trunc(num(0))
      const mois = Math.trunc(num(1))
      const jour = Math.trunc(num(2))
      if (annee >= 0 && annee <= 1899) annee += 1900
      const moisTotal = annee * 12 + (mois - 1)
      const a2 = Math.floor(moisTotal / 12)
      const m2 = moisTotal - a2 * 12 + 1
      return serieDate(1, m2, a2) + jour - 1
    }
    case 'YEAR': besoin(1); return dateDepuisSerie(num(0)).annee
    case 'MONTH': besoin(1); return dateDepuisSerie(num(0)).mois
    case 'DAY': besoin(1); return dateDepuisSerie(num(0)).jour
    case 'DAYS': besoin(2); return Math.trunc(num(0)) - Math.trunc(num(1))
    case 'NETWORKDAYS': {
      besoin(2)
      let debut = Math.trunc(num(0))
      let fin = Math.trunc(num(1))
      const feries = new Set<number>()
      if (args[2]) {
        const v = evaluer(args[2]!, ctx)
        if (estPlage(v)) {
          for (const ligne of v.valeurs) for (const x of ligne) {
            if (x instanceof ErreurExcel) throw x
            if (typeof x === 'number') feries.add(Math.trunc(x))
          }
        } else if (v !== null) feries.add(Math.trunc(versNombre(v)))
      }
      let signe = 1
      if (fin < debut) { const t = debut; debut = fin; fin = t; signe = -1 }
      let n = 0
      for (let s = debut; s <= fin; s++) {
        const js = jourSemaineSerie(s)
        if (js >= 1 && js <= 5 && !feries.has(s)) n++
      }
      return signe * n
    }
    default: return lever('#NOM?')
  }
}

// ---------------------------------------------------------------- calcul du classeur
function analyserRefRapide(ref: string): { col: number; ligne: number; normalisee: boolean } | null {
  let i = 0
  let col = 0
  let normalisee = true
  while (i < ref.length) {
    const code = ref.charCodeAt(i)
    if (code >= 65 && code <= 90) col = col * 26 + code - 64
    else if (code >= 97 && code <= 122) { col = col * 26 + code - 96; normalisee = false }
    else break
    i++
  }
  if (i === 0 || i > 3 || i === ref.length) {
    const r = analyserRef(ref)
    return r ? { col: r.col, ligne: r.ligne, normalisee: false } : null
  }
  if (ref.charCodeAt(i) === 48) normalisee = false
  let ligne = 0
  for (; i < ref.length; i++) {
    const code = ref.charCodeAt(i)
    if (code < 48 || code > 57) {
      const r = analyserRef(ref)
      return r ? { col: r.col, ligne: r.ligne, normalisee: false } : null
    }
    ligne = ligne * 10 + code - 48
  }
  if (col < 1 || col > COL_MAX || ligne < 1 || ligne > LIGNE_MAX) return null
  return { col, ligne, normalisee }
}
interface FormuleInfo { info: InfoCellule; ast: Noeud | ErreurExcel; deps: Set<string>; conservee?: boolean }
interface CacheClasseur {
  resultats: Map<string, ResultatCellule>
  infos: Map<string, InfoCellule>
  infosParFeuille: Map<string, InfoCellule[]>
  formules: Map<string, FormuleInfo>
}
const cachesClasseur = new WeakMap<Classeur, CacheClasseur>()

// Dépendances d'une formule : clés "Feuille!A1" des cellules visées
// (pour une plage, les cellules existantes dedans + les cellules modifiées dedans).
function dependances(
  n: Noeud, feuilleNom: string, feuillesParNom: Map<string, Feuille>,
  infosParFeuille: Map<string, InfoCellule[]>, modifiees: Set<string>, out: Set<string>,
): void {
  const ajouterPlage = (feuille: string | undefined, c1: number, l1: number, c2: number, l2: number): void => {
    const cible = feuillesParNom.get((feuille ?? feuilleNom).toLowerCase())
    if (!cible) return
    for (const info of infosParFeuille.get(cible.nom) ?? []) {
      if (info.col >= c1 && info.col <= c2 && info.ligne >= l1 && info.ligne <= l2) out.add(info.cle)
    }
    for (const cle of modifiees) {
      const sep = cle.lastIndexOf('!')
      if (sep < 0 || cle.slice(0, sep).toLowerCase() !== cible.nom.toLowerCase()) continue
      const r = analyserRef(cle.slice(sep + 1))
      if (r && r.col >= c1 && r.col <= c2 && r.ligne >= l1 && r.ligne <= l2) out.add(cle)
    }
  }
  const visiter = (x: Noeud): void => {
    switch (x.type) {
      case 'ref': {
        const cible = feuillesParNom.get((x.feuille ?? feuilleNom).toLowerCase())
        if (cible) out.add(cible.nom + '!' + refTexte(x.col, x.ligne))
        break
      }
      case 'plage': ajouterPlage(x.feuille, x.c1, x.l1, x.c2, x.l2); break
      case 'binaire': visiter(x.g); visiter(x.d); break
      case 'unaire': visiter(x.e); break
      case 'appel': {
        // SOMME.SI redimensionne la plage de somme : ses cellules comptent aussi.
        if (x.nom === 'SUMIF' && x.args.length >= 3) {
          const crit = x.args[0]!, somme = x.args[2]!
          if (crit.type === 'plage' && somme.type === 'plage') {
            ajouterPlage(somme.feuille, somme.c1, somme.l1,
              somme.c1 + (crit.c2 - crit.c1), somme.l1 + (crit.l2 - crit.l1))
          }
        }
        for (const a of x.args) visiter(a)
        break
      }
      default: break
    }
  }
  visiter(n)
}

function construireFormule(
  info: InfoCellule, feuillesParNom: Map<string, Feuille>,
  infosParFeuille: Map<string, InfoCellule[]>, modifiees: Set<string>,
): FormuleInfo {
  if (formulePlageEntiere(info.cellule.f!)) {
    return { info, ast: new ErreurExcel('#VALEUR!'), deps: new Set(), conservee: true }
  }
  let ast: Noeud | ErreurExcel
  try { ast = analyserFormule(info.cellule.f!) } catch (e) {
    ast = e instanceof ErreurExcel ? e : new ErreurExcel('#VALEUR!')
  }
  const deps = new Set<string>()
  if (!(ast instanceof ErreurExcel)) {
    dependances(ast, info.feuille.nom, feuillesParNom, infosParFeuille, modifiees, deps)
  }
  return { info, ast, deps }
}

export function calculer(classeur: Classeur, cellulesModifiees?: string[]): Map<string, ResultatCellule> {
  const feuillesParNom = indexFeuilles(classeur)
  // Normalisation des clés modifiées (casse de la feuille, référence).
  const modifiees = new Set<string>()
  for (const cle of cellulesModifiees ?? []) {
    const sep = cle.lastIndexOf('!')
    if (sep < 0) continue
    const feuille = feuillesParNom.get(cle.slice(0, sep).toLowerCase())
    const r = analyserRef(cle.slice(sep + 1))
    if (feuille && r) modifiees.add(feuille.nom + '!' + refTexte(r.col, r.ligne))
    else modifiees.add(cle)
  }

  const cache = cellulesModifiees ? cachesClasseur.get(classeur) : undefined
  let infos: Map<string, InfoCellule>
  let infosParFeuille: Map<string, InfoCellule[]>
  let formules: Map<string, FormuleInfo>
  const resultats = new Map<string, ResultatCellule>()
  let aRecalculer: Set<string>

  if (cache) {
    // Incrémental : la structure en cache est réutilisée, seules les cellules
    // déclarées modifiées sont relues (contrat de l'API : tout changement est listé).
    infos = cache.infos
    infosParFeuille = cache.infosParFeuille
    formules = cache.formules
    for (const [cle, r] of cache.resultats) resultats.set(cle, r)
    for (const cle of modifiees) {
      const sep = cle.lastIndexOf('!')
      const feuille = feuillesParNom.get(cle.slice(0, sep).toLowerCase())
      const ref = cle.slice(sep + 1)
      const r = analyserRef(ref)
      if (!feuille || !r) continue
      const cellule = feuille.cellules[ref]
      const existante = infos.get(cle)
      if (!celluleNonVide(cellule)) {
        if (existante) {
          infos.delete(cle)
          const liste = infosParFeuille.get(feuille.nom)
          if (liste) { const i = liste.indexOf(existante); if (i >= 0) liste.splice(i, 1) }
        }
        formules.delete(cle)
        resultats.delete(cle)
        continue
      }
      if (existante) existante.cellule = cellule!
      else {
        const info: InfoCellule = { cle, feuille, ref, col: r.col, ligne: r.ligne, cellule: cellule! }
        infos.set(cle, info)
        const liste = infosParFeuille.get(feuille.nom)
        if (liste) liste.push(info)
        else infosParFeuille.set(feuille.nom, [info])
      }
    }
    for (const cle of modifiees) {
      const info = infos.get(cle)
      if (!info) continue
      if (info.cellule.f) formules.set(cle, construireFormule(info, feuillesParNom, infosParFeuille, modifiees))
      else {
        formules.delete(cle)
        resultats.set(cle, { valeur: info.cellule.v ?? null })
      }
    }
    // Seulement les cellules modifiées et leurs dépendantes (transitives).
    const dependantes = new Map<string, string[]>()
    for (const [cle, f] of formules) {
      for (const dep of f.deps) {
        const liste = dependantes.get(dep)
        if (liste) liste.push(cle)
        else dependantes.set(dep, [cle])
      }
    }
    const touchees = new Set<string>(modifiees)
    const file = [...modifiees]
    while (file.length) {
      const cle = file.pop()!
      for (const dep of dependantes.get(cle) ?? []) {
        if (!touchees.has(dep)) { touchees.add(dep); file.push(dep) }
      }
    }
    aRecalculer = new Set()
    for (const cle of formules.keys()) {
      if (touchees.has(cle) || !resultats.has(cle)) aRecalculer.add(cle)
    }
  } else {
    infos = new Map()
    infosParFeuille = new Map()
    for (const feuille of classeur.feuilles) {
      const liste: InfoCellule[] = []
      infosParFeuille.set(feuille.nom, liste)
      for (const ref in feuille.cellules) {
        const cellule = feuille.cellules[ref]!
        if (!celluleNonVide(cellule)) continue
        const r = analyserRefRapide(ref)
        if (!r) continue
        const refNorm = r.normalisee ? ref : refTexte(r.col, r.ligne)
        const info: InfoCellule = { cle: feuille.nom + '!' + refNorm, feuille, ref: refNorm, col: r.col, ligne: r.ligne, cellule }
        infos.set(info.cle, info)
        liste.push(info)
        if (!cellule.f) resultats.set(info.cle, { valeur: cellule.v ?? null })
      }
    }
    formules = new Map()
    for (const info of infos.values()) {
      if (info.cellule.f) formules.set(info.cle, construireFormule(info, feuillesParNom, infosParFeuille, modifiees))
    }
    aRecalculer = new Set(formules.keys())
  }

  // Tri topologique (Kahn, itératif : les longues chaînes ne débordent pas la pile).
  const degres = new Map<string, number>()
  const dependantesTopo = new Map<string, string[]>()
  for (const cle of aRecalculer) {
    let degre = 0
    for (const dep of formules.get(cle)!.deps) {
      if (aRecalculer.has(dep)) {
        degre++
        const liste = dependantesTopo.get(dep)
        if (liste) liste.push(cle)
        else dependantesTopo.set(dep, [cle])
      }
    }
    degres.set(cle, degre)
  }
  const pretes: string[] = []
  for (const [cle, degre] of degres) if (degre === 0) pretes.push(cle)
  const ctx: Contexte = { classeur, resultats, feuilleNom: '', feuillesParNom, infosParFeuille }
  let traitees = 0
  while (pretes.length) {
    const cle = pretes.pop()!
    traitees++
    const { info, ast, conservee } = formules.get(cle)!
    ctx.feuilleNom = info.feuille.nom
    if (conservee) {
      resultats.set(cle, {
        valeur: info.cellule.v ?? null,
        avertissement: AVERTISSEMENT_PLAGE_ENTIERE,
      })
    } else if (ast instanceof ErreurExcel) {
      resultats.set(cle, resultatErreur(ast.code))
    } else {
      try {
        const v = scalaire(evaluer(ast, ctx))
        resultats.set(cle, { valeur: v === null ? 0 : v }) // Excel affiche 0 pour une formule sur cellule vide
      } catch (e) {
        if (e instanceof ErreurExcel) resultats.set(cle, resultatErreur(e.code))
        else throw e
      }
    }
    for (const dep of dependantesTopo.get(cle) ?? []) {
      const d = degres.get(dep)! - 1
      degres.set(dep, d)
      if (d === 0) pretes.push(dep)
    }
  }
  if (traitees < aRecalculer.size) {
    // Restent les cellules circulaires et celles qui en dépendent.
    for (const cle of aRecalculer) {
      if (!resultats.has(cle) || degres.get(cle)! > 0) resultats.set(cle, resultatErreur('Circulaire'))
    }
  }
  cachesClasseur.set(classeur, { resultats, infos, infosParFeuille, formules })
  return resultats
}

// ---------------------------------------------------------------- tri, filtre, recherche
function bornesFeuille(feuille: Feuille): { maxCol: number; maxLigne: number } {
  let maxCol = 0, maxLigne = 0
  for (const ref of Object.keys(feuille.cellules)) {
    const r = analyserRef(ref)
    if (r) { maxCol = Math.max(maxCol, r.col); maxLigne = Math.max(maxLigne, r.ligne) }
  }
  return { maxCol, maxLigne }
}
function resultatsFeuille(feuille: Feuille): Map<string, ResultatCellule> {
  return calculer({ feuilles: [feuille], feuilleActive: 0 })
}
function rangTri(r: ResultatCellule | undefined): number {
  if (!r || (r.valeur === null && !r.erreur)) return 4
  if (r.erreur) return 3
  return typeof r.valeur === 'number' ? 0 : typeof r.valeur === 'string' ? 1 : 2
}
// ---------------------------------------------------------------- tri sûr (point 8)
// Trier ne doit JAMAIS changer un montant : les formules suivent leur
// ligne comme dans Excel (=B2*C2 déplacée ligne 5 devient =B5*C5, les
// références absolues $B$1 ne bougent pas), la ligne de total en bas
// (SOMME sur les lignes au-dessus) n'est pas triée, et si le tri risque
// de changer un résultat (référence vers une autre ligne triée, cellules
// fusionnées…), il est refusé avec une explication en français.
// Les valeurs de tri sont calculées avec tout le classeur.
export class ErreurTri extends Error {}

export interface RefFormule { feuille: string | null; r1: RefScan; r2: RefScan | null }
export function referencesFormule(f: string): RefFormule[] {
  const refs: RefFormule[] = []
  scannerFormule(f, 'fr', {
    reference: (feuilleBrut, r1, r2) => {
      refs.push({ feuille: nomFeuilleBrut(feuilleBrut), r1, r2 })
      return ''
    },
  })
  return refs
}
function estMemeFeuille(feuilleRef: string | null, nomFeuille: string): boolean {
  return feuilleRef === null || feuilleRef.toLowerCase() === nomFeuille.toLowerCase()
}
// Formule d'agrégat sur exactement les lignes triées : son résultat ne
// dépend pas de l'ordre des lignes (SOMME de la ligne de total, etc.).
function agregatInvariant(f: string, nomFeuille: string, debut: number, fin: number): boolean {
  const m = /^\s*(SOMME|MOYENNE|MIN|MAX|NB|NBVAL|SUM|AVERAGE|COUNT|COUNTA)\s*\(\s*(.+?)\s*\)\s*$/i.exec(f)
  if (!m) return false
  const refs = referencesFormule(m[2]!)
  if (refs.length !== 1 || !refs[0]!.r2) return false
  const r = refs[0]!
  return estMemeFeuille(r.feuille, nomFeuille)
    && Math.min(r.r1.ligne, r.r2!.ligne) === debut
    && Math.max(r.r1.ligne, r.r2!.ligne) === fin
}
// Ligne de total : un SOMME sur les lignes au-dessus (plage finissant juste
// avant elle). Les lignes suivantes (TVA, Total TTC) restent aussi en bas.
// Avec des sous-totaux, aucun choix sûr : null, et le contrôle refusera.
function ligneTotal(feuille: Feuille, ligneDebut: number, maxLigne: number): number | null {
  if (maxLigne <= ligneDebut) return null
  const plages: Array<{ total: number; debut: number }> = []
  for (const [ref, cellule] of Object.entries(feuille.cellules)) {
    const r = analyserRef(ref)
    if (!r || r.ligne <= ligneDebut || !cellule.f) continue
    if (!/^\s*(SOMME|SUM)\s*\(/i.test(cellule.f)) continue
    for (const refF of referencesFormule(cellule.f)) {
      if (!refF.r2 || !estMemeFeuille(refF.feuille, feuille.nom)) continue
      const debut = Math.min(refF.r1.ligne, refF.r2.ligne)
      const fin = Math.max(refF.r1.ligne, refF.r2.ligne)
      if (fin === r.ligne - 1 && debut >= ligneDebut) plages.push({ total: r.ligne, debut })
    }
  }
  const totaux = new Set(plages.map((p) => p.total))
  if (totaux.size !== 1) return null
  const total = plages[0]!.total
  if (total !== maxLigne && plages.some((p) => p.debut !== ligneDebut)) return null
  return total
}

// Échange de deux lignes (ou colonnes) voisines : chaque formule du classeur
// suit les cellules échangées. Une plage à cheval changerait de contenu : refus.
export function echangerAxe(
  classeur: Classeur, axe: 'ligne' | 'colonne', a: number, b: number,
): Classeur {
  const active = classeur.feuilles[classeur.feuilleActive]!
  const coord = (r: RefScan): number => (axe === 'ligne' ? r.ligne : r.col)
  const place = (n: number): number => (n === a ? b : n === b ? a : n)
  const suivre = (r: RefScan): RefScan =>
    axe === 'ligne' ? { ...r, ligne: place(r.ligne) } : { ...r, col: place(r.col) }
  for (const fusion of active.fusions ?? []) {
    const [d, e] = fusion.split(':')
    const rd = d ? analyserRef(d) : null
    const re = e ? analyserRef(e) : rd
    if (!rd || !re) continue
    const bornes = axe === 'ligne' ? [rd.ligne, re.ligne] : [rd.col, re.col]
    if ([a, b].some((n) => n >= Math.min(...bornes) && n <= Math.max(...bornes))) {
      throw new ErreurTri(`Déplacement refusé : cellules fusionnées ${fusion}. Défusionnez-les d'abord.`)
    }
  }
  const reecrire = (f: string, feuilleFormule: string, ref: string): string => {
    if (formulePlageEntiere(f)) return f // valeur figée du fichier, jamais recalculée
    return scannerFormule(f, 'fr', {
      reference: (feuilleBrut, r1, r2) => {
        const brut = (x: RefScan, y: RefScan | null): string =>
          prefixeFeuille(feuilleBrut) + refAvecAbs(x.col, x.ligne, x.colAbs, x.ligneAbs)
          + (y ? ':' + refAvecAbs(y.col, y.ligne, y.colAbs, y.ligneAbs) : '')
        const visee = nomFeuilleBrut(feuilleBrut) ?? feuilleFormule
        if (visee.toLowerCase() !== active.nom.toLowerCase()) return brut(r1, r2)
        if (!r2) return brut(suivre(r1), null)
        const bas = Math.min(coord(r1), coord(r2)), haut = Math.max(coord(r1), coord(r2))
        const dedans = [a, b].filter((n) => n >= bas && n <= haut).length
        if (dedans === 1 && bas !== haut) {
          throw new ErreurTri(
            `Déplacement refusé : la formule en ${ref} additionne ou lit une plage dont une seule ` +
            'des deux lignes (ou colonnes) fait partie ; son résultat changerait.')
        }
        return dedans === 1 ? brut(suivre(r1), suivre(r2)) : brut(r1, r2)
      },
    })
  }
  const echangerCles = (o?: Record<number, number>): Record<number, number> | undefined =>
    o && Object.fromEntries(Object.entries(o).map(([k, v]) => [/^\d+$/.test(k) ? place(Number(k)) : k, v]))
  return {
    ...classeur,
    feuilles: classeur.feuilles.map((feuille) => {
      const cellules: Record<string, Cellule> = {}
      for (const [ref, cellule] of Object.entries(feuille.cellules)) {
        const r = analyserRef(ref)
        const copie: Cellule = { ...cellule }
        if (copie.f) {
          const f = reecrire(copie.f, feuille.nom, ref)
          if (f !== copie.f) { copie.f = f; delete copie.f_excel }
        }
        const cle = feuille !== active || !r ? ref
          : axe === 'ligne' ? refTexte(r.col, place(r.ligne)) : refTexte(place(r.col), r.ligne)
        cellules[cle] = copie
      }
      if (feuille !== active) return { ...feuille, cellules }
      // Lot 18-2 E : sauts de page et dessins suivent la ligne/colonne échangée.
      const page = feuille.page && {
        ...feuille.page,
        ...(axe === 'ligne'
          ? { sautsLignes: feuille.page.sautsLignes?.map(place).sort((x, y) => x - y) }
          : { sautsColonnes: feuille.page.sautsColonnes?.map(place).sort((x, y) => x - y) }),
      }
      const dessins = feuille.dessins?.map((d) => (axe === 'ligne' ? { ...d, ligne: place(d.ligne) } : { ...d, colonne: place(d.colonne) }))
      return axe === 'ligne'
        ? { ...feuille, cellules, page, dessins, hauteurs: echangerCles(feuille.hauteurs) }
        : { ...feuille, cellules, page, dessins, largeurs: echangerCles(feuille.largeurs), filtres: undefined }
    }),
  }
}

export function trierLignes(
  feuille: Feuille, colonne: number, croissant: boolean, ligneDebut = 1,
  classeur?: Classeur,
): Feuille {
  const { maxLigne } = bornesFeuille(feuille)
  const total = ligneTotal(feuille, ligneDebut, maxLigne)
  const derniereTriee = total !== null ? total - 1 : maxLigne
  if (derniereTriee <= ligneDebut) return { ...feuille, cellules: { ...feuille.cellules } }
  const dansZone = (ligne: number): boolean => ligne >= ligneDebut && ligne <= derniereTriee

  // Cellules fusionnées touchant la zone triée : refus expliqué.
  for (const fusion of feuille.fusions ?? []) {
    const [a, b] = fusion.split(':')
    const ra = a ? analyserRef(a) : null
    const rb = b ? analyserRef(b) : ra
    if (ra && rb && Math.max(ra.ligne, rb.ligne) >= ligneDebut
      && Math.min(ra.ligne, rb.ligne) <= derniereTriee) {
      throw new ErreurTri(
        `Tri refusé : les cellules fusionnées ${fusion} traversent les lignes à trier. ` +
        'Défusionnez-les avant de trier, sinon les valeurs seraient mélangées.')
    }
  }

  // Valeurs calculées avec tout le classeur (formules lisant une autre feuille).
  const classeurAvant: Classeur = classeur
    && classeur.feuilles.some((f) => f.nom.toLowerCase() === feuille.nom.toLowerCase())
    ? {
      feuilles: classeur.feuilles.map((f) =>
        f.nom.toLowerCase() === feuille.nom.toLowerCase() ? feuille : f),
      feuilleActive: classeur.feuilleActive,
    }
    : { feuilles: [feuille], feuilleActive: 0 }
  const resultatsAvant = calculer(classeurAvant)
  const valeurTri = (l: number): ResultatCellule | undefined =>
    resultatsAvant.get(feuille.nom + '!' + refTexte(colonne, l))
  const lignes: number[] = []
  for (let l = ligneDebut; l <= derniereTriee; l++) lignes.push(l)
  lignes.sort((a, b) => {
    const ra = valeurTri(a), rb = valeurTri(b)
    const rangA = rangTri(ra), rangB = rangTri(rb)
    if (rangA === 4 || rangB === 4) return rangA - rangB // les vides restent en bas dans les deux sens
    let cmp = rangA - rangB
    if (cmp === 0 && ra && rb) {
      if (typeof ra.valeur === 'number' && typeof rb.valeur === 'number') cmp = ra.valeur - rb.valeur
      else if (typeof ra.valeur === 'string' && typeof rb.valeur === 'string') {
        cmp = ra.valeur.localeCompare(rb.valeur, 'fr', { sensitivity: 'base' })
      } else if (typeof ra.valeur === 'boolean' && typeof rb.valeur === 'boolean') {
        cmp = ra.valeur === rb.valeur ? 0 : ra.valeur ? 1 : -1
      }
    }
    return croissant ? cmp : -cmp
  })
  const nouvelleLigne = new Map<number, number>()
  lignes.forEach((ancienne, i) => nouvelleLigne.set(ancienne, ligneDebut + i))

  // Contrôle des formules des lignes triées : une référence relative vers
  // sa propre ligne suit la ligne ; une référence absolue ne bouge pas ;
  // tout le reste qui vise la zone triée (ou une ligne hors zone en
  // relatif) risquerait de changer un résultat : refus expliqué.
  const reecrireFormule = (f: string, ancienne: number, refCellule: string): string => {
    const delta = nouvelleLigne.get(ancienne)! - ancienne
    if (formulePlageEntiere(f)) {
      throw new ErreurTri(
        `Tri refusé : la formule en ${refCellule} utilise une référence de colonne ` +
        'ou ligne entière (A:A), conservée telle quelle ; son résultat après tri ' +
        'ne peut pas être garanti.')
    }
    for (const refF of referencesFormule(f)) {
      if (!estMemeFeuille(refF.feuille, feuille.nom)) continue // autre feuille : inchangée
      const debut = Math.min(refF.r1.ligne, refF.r2?.ligne ?? refF.r1.ligne)
      const fin = Math.max(refF.r1.ligne, refF.r2?.ligne ?? refF.r1.ligne)
      const viseZone = fin >= ligneDebut && debut <= derniereTriee
      if (viseZone && !(debut === ancienne && fin === ancienne)) {
        throw new ErreurTri(
          `Tri refusé : la formule en ${refCellule} fait référence à une autre ligne ` +
          'du tri ; après le tri, elle lirait une autre ligne et le résultat ' +
          'changerait. Remplacez cette référence par une valeur ou triez sans elle.')
      }
      if (!viseZone && delta !== 0
        && (!refF.r1.ligneAbs || (refF.r2 !== null && !refF.r2.ligneAbs))) {
        throw new ErreurTri(
          `Tri refusé : la formule en ${refCellule} fait référence en relatif à une ` +
          'ligne hors du tri ; en suivant sa ligne, elle lirait une autre cellule. ' +
          'Mettez cette référence en absolu (par exemple $B$1) avant de trier.')
      }
    }
    if (delta === 0) return f
    return scannerFormule(f, 'fr', {
      reference: (feuilleBrut, r1, r2) => {
        const brut = (a: RefScan, b: RefScan | null): string =>
          prefixeFeuille(feuilleBrut) + refAvecAbs(a.col, a.ligne, a.colAbs, a.ligneAbs)
          + (b ? ':' + refAvecAbs(b.col, b.ligne, b.colAbs, b.ligneAbs) : '')
        if (!estMemeFeuille(nomFeuilleBrut(feuilleBrut), feuille.nom)) return brut(r1, r2)
        const suivre = (r: RefScan): RefScan =>
          r.ligne === ancienne && !r.ligneAbs ? { ...r, ligne: r.ligne + delta } : r
        return brut(suivre(r1), r2 ? suivre(r2) : null)
      },
    })
  }

  // Formules hors zone (autres lignes, autres feuilles) visant la zone :
  // seul un agrégat sur toutes les lignes triées (total) est invariant.
  for (const autre of classeurAvant.feuilles) {
    for (const [ref, cellule] of Object.entries(autre.cellules)) {
      if (!cellule.f) continue
      const r = analyserRef(ref)
      if (autre === feuille && r && dansZone(r.ligne)) continue
      const viseZone = referencesFormule(cellule.f).some((refF) =>
        estMemeFeuille(refF.feuille, feuille.nom)
        && Math.max(refF.r1.ligne, refF.r2?.ligne ?? refF.r1.ligne) >= ligneDebut
        && Math.min(refF.r1.ligne, refF.r2?.ligne ?? refF.r1.ligne) <= derniereTriee)
      if (viseZone && !agregatInvariant(cellule.f, feuille.nom, ligneDebut, derniereTriee)) {
        throw new ErreurTri(
          `Tri refusé : la formule en ${autre.nom}!${ref} fait référence aux lignes ` +
          'à trier ; après le tri, elle lirait une autre ligne et son résultat ' +
          'changerait.')
      }
    }
  }

  const cellules: Record<string, Cellule> = {}
  for (const [ref, cellule] of Object.entries(feuille.cellules)) {
    const r = analyserRef(ref)
    if (r && !dansZone(r.ligne)) cellules[ref] = cellule
  }
  for (const ancienne of lignes) {
    const nouvelle = nouvelleLigne.get(ancienne)!
    for (const [ref, cellule] of Object.entries(feuille.cellules)) {
      const r = analyserRef(ref)
      if (!r || r.ligne !== ancienne) continue
      const copie: Cellule = { ...cellule }
      if (copie.f) {
        const reecrite = reecrireFormule(copie.f, ancienne, ref)
        if (reecrite !== copie.f) {
          copie.f = reecrite
          delete copie.f_excel // l'original ne doit pas ressusciter à l'enregistrement
        }
      }
      cellules[refTexte(r.col, nouvelle)] = copie
    }
  }
  let hauteurs = feuille.hauteurs
  if (hauteurs) {
    const hauteursAvant = hauteurs
    hauteurs = { ...hauteursAvant }
    for (const ancienne of lignes) {
      const h = hauteursAvant[ancienne]
      if (h === undefined) delete hauteurs[nouvelleLigne.get(ancienne)!]
      else hauteurs[nouvelleLigne.get(ancienne)!] = h
    }
  }
  const triee: Feuille = {
    ...feuille, cellules, hauteurs,
    fusions: feuille.fusions ? [...feuille.fusions] : undefined,
  }

  // Filet de sécurité : recalcul complet, chaque ligne déplacée garde
  // exactement ses valeurs et rien d'autre ne change (total compris).
  // Sinon, refus plutôt qu'un faux montant.
  const classeurApres: Classeur = {
    feuilles: classeurAvant.feuilles.map((f) => (f === feuille ? triee : f)),
    feuilleActive: classeurAvant.feuilleActive,
  }
  const resultatsApres = calculer(classeurApres)
  const memeValeur = (
    a: ResultatCellule | undefined, b: ResultatCellule | undefined,
  ): boolean => {
    if (!a && !b) return true
    if (!a || !b) return false
    if (a.erreur || b.erreur) return a.erreur === b.erreur
    if (typeof a.valeur === 'number' && typeof b.valeur === 'number') {
      return Math.abs(a.valeur - b.valeur) <= 1e-9 * Math.max(1, Math.abs(a.valeur))
    }
    return a.valeur === b.valeur
  }
  for (const autre of classeurAvant.feuilles) {
    for (const ref of Object.keys(autre.cellules)) {
      const r = analyserRef(ref)
      if (!r) continue
      const cleAvant = autre.nom + '!' + ref
      const cleApres = autre === feuille && dansZone(r.ligne)
        ? autre.nom + '!' + refTexte(r.col, nouvelleLigne.get(r.ligne)!)
        : cleAvant
      if (!memeValeur(resultatsAvant.get(cleAvant), resultatsApres.get(cleApres))) {
        throw new ErreurTri(
          `Tri refusé : le résultat de ${cleAvant} changerait après le tri ` +
          '(référence absolue vers une ligne triée, fonction dépendant de la ' +
          'position…). Rien n\'a été trié, pour ne pas fausser les montants.')
      }
    }
  }
  return triee
}
export function filtrerLignes(feuille: Feuille, colonne: number, texte: string): number[] {
  const { maxLigne } = bornesFeuille(feuille)
  const resultats = resultatsFeuille(feuille)
  const debut = feuille.filtre ? 2 : 1
  const visibles: number[] = []
  if (feuille.filtre && maxLigne >= 1) visibles.push(1)
  const cherche = texte.trim().toLowerCase()
  for (let l = debut; l <= maxLigne; l++) {
    if (cherche === '') { visibles.push(l); continue }
    const ref = refTexte(colonne, l)
    const affiche = formaterValeur(
      resultats.get(feuille.nom + '!' + ref) ?? { valeur: null },
      feuille.cellules[ref]?.style,
    )
    if (affiche.toLowerCase().includes(cherche)) visibles.push(l)
  }
  return visibles
}
function sansAccents(s: string): string {
  return s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
}
export function chercher(classeur: Classeur, texte: string): Array<{ feuille: string; ref: string }> {
  const cherche = sansAccents(texte.trim())
  const trouves: Array<{ feuille: string; ref: string }> = []
  if (cherche === '') return trouves
  for (const feuille of classeur.feuilles) {
    const refs = Object.keys(feuille.cellules).sort((a, b) => {
      const ra = analyserRef(a), rb = analyserRef(b)
      if (!ra || !rb) return 0
      return ra.ligne - rb.ligne || ra.col - rb.col
    })
    for (const ref of refs) {
      const cellule = feuille.cellules[ref]!
      const textes = [
        typeof cellule.v === 'string' ? cellule.v : cellule.v != null ? texteDeValeur(cellule.v) : '',
        cellule.f ?? '',
      ]
      if (textes.some((t) => t !== '' && sansAccents(t).includes(cherche))) {
        trouves.push({ feuille: feuille.nom, ref })
      }
    }
  }
  return trouves
}
export function remplacerTout(classeur: Classeur, avant: string, apres: string): Classeur {
  const motif = avant === '' ? null : new RegExp(avant.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi')
  return {
    feuilleActive: classeur.feuilleActive,
    feuilles: classeur.feuilles.map((feuille) => ({
      ...feuille,
      fusions: feuille.fusions ? [...feuille.fusions] : undefined,
      cellules: Object.fromEntries(Object.entries(feuille.cellules).map(([ref, cellule]) => {
        const copie: Cellule = { ...cellule, style: cellule.style ? { ...cellule.style } : undefined }
        if (motif) {
          if (typeof copie.v === 'string') copie.v = copie.v.replace(motif, apres)
          if (copie.f) {
            const remplacee = copie.f.replace(motif, apres)
            if (remplacee !== copie.f) { copie.f = remplacee; delete copie.f_excel }
          }
        }
        return [ref, copie]
      })),
    })),
  }
}

// ---------------------------------------------------------------- classeur vide et modèles
export function classeurVide(): Classeur {
  return { feuilles: [{ nom: 'Feuille1', cellules: {} }], feuilleActive: 0 }
}
const GRAS: StyleCellule = { gras: true }
const ENTETE: StyleCellule = { gras: true, fond: '#E8F0E8', couleur: '#1a2b1a', bordure: true }
const MONTANT: StyleCellule = { format: 'montant' }
const MONTANT_GRAS: StyleCellule = { format: 'montant', gras: true }

export function modeles(): Array<{ id: string; nom: string; classeur: Classeur }> {
  const devis: Classeur = {
    feuilleActive: 0,
    feuilles: [{
      nom: 'Devis',
      largeurs: { 1: 340, 2: 150, 3: 160, 4: 160 },
      cellules: {
        A1: { v: 'DEVIS', style: { gras: true } },
        A2: { v: 'Client :' }, B2: { v: 'Nom du client' },
        A3: { v: 'Date :' }, B3: { f: 'AUJOURDHUI()', style: { format: 'date' } },
        A5: { v: 'Article', style: ENTETE }, B5: { v: 'Quantité', style: ENTETE },
        C5: { v: 'Prix unitaire HT', style: ENTETE }, D5: { v: 'Montant HT', style: ENTETE },
        A6: { v: 'Article 1' }, B6: { v: 1 }, C6: { v: 10000, style: MONTANT }, D6: { f: 'B6*C6', style: MONTANT },
        A7: { v: 'Article 2' }, B7: { v: 2 }, C7: { v: 5000, style: MONTANT }, D7: { f: 'B7*C7', style: MONTANT },
        A8: { v: 'Article 3' }, B8: { v: 1 }, C8: { v: 2500, style: MONTANT }, D8: { f: 'B8*C8', style: MONTANT },
        A10: { v: 'Sous-total HT', style: GRAS }, D10: { f: 'SOMME(D6:D8)', style: MONTANT },
        A11: { v: 'TVA (18 %)' }, D11: { f: 'D10*18%', style: MONTANT },
        A12: { v: 'Total TTC', style: GRAS }, D12: { f: 'D10+D11', style: MONTANT_GRAS },
      },
    }],
  }
  const budget: Classeur = {
    feuilleActive: 0,
    feuilles: [{
      nom: 'Budget',
      largeurs: { 1: 260, 2: 160 },
      cellules: {
        A1: { v: 'BUDGET MENSUEL', style: GRAS },
        A3: { v: 'Revenus', style: ENTETE }, B3: { v: 'Montant', style: ENTETE },
        A4: { v: 'Salaire' }, B4: { v: 500000, style: MONTANT },
        A5: { v: 'Autres revenus' }, B5: { v: 0, style: MONTANT },
        A6: { v: 'Total des revenus', style: GRAS }, B6: { f: 'SOMME(B4:B5)', style: MONTANT_GRAS },
        A8: { v: 'Dépenses', style: ENTETE }, B8: { v: 'Montant', style: ENTETE },
        A9: { v: 'Loyer' }, B9: { v: 150000, style: MONTANT },
        A10: { v: 'Courses' }, B10: { v: 100000, style: MONTANT },
        A11: { v: 'Transport' }, B11: { v: 50000, style: MONTANT },
        A12: { v: 'Autres dépenses' }, B12: { v: 25000, style: MONTANT },
        A13: { v: 'Total des dépenses', style: GRAS }, B13: { f: 'SOMME(B9:B12)', style: MONTANT_GRAS },
        A15: { v: 'Solde du mois', style: GRAS }, B15: { f: 'B6-B13', style: MONTANT_GRAS },
        A16: { v: 'État' }, B16: { f: 'SI(B15>=0;"Positif";"Négatif")' },
      },
    }],
  }
  const stock: Classeur = {
    feuilleActive: 0,
    feuilles: [{
      nom: 'Stock',
      filtre: true,
      largeurs: { 1: 240, 2: 120, 3: 100, 4: 100, 5: 120, 6: 90, 7: 130, 8: 140, 9: 150 },
      cellules: {
        A1: { v: 'Article', style: ENTETE }, B1: { v: 'Stock initial', style: ENTETE },
        C1: { v: 'Entrées', style: ENTETE }, D1: { v: 'Sorties', style: ENTETE },
        E1: { v: 'Stock actuel', style: ENTETE }, F1: { v: 'Seuil', style: ENTETE },
        G1: { v: 'État', style: ENTETE }, H1: { v: 'Prix unitaire', style: ENTETE },
        I1: { v: 'Valeur du stock', style: ENTETE },
        A2: { v: 'Article 1' }, B2: { v: 50 }, C2: { v: 20 }, D2: { v: 65 },
        E2: { f: 'B2+C2-D2' }, F2: { v: 10 }, G2: { f: 'SI(E2<=F2;"À commander";"OK")' },
        H2: { v: 1000, style: MONTANT }, I2: { f: 'E2*H2', style: MONTANT },
        A3: { v: 'Article 2' }, B3: { v: 30 }, C3: { v: 0 }, D3: { v: 5 },
        E3: { f: 'B3+C3-D3' }, F3: { v: 10 }, G3: { f: 'SI(E3<=F3;"À commander";"OK")' },
        H3: { v: 2500, style: MONTANT }, I3: { f: 'E3*H3', style: MONTANT },
        A5: { v: 'Valeur totale du stock', style: GRAS }, I5: { f: 'SOMME(I2:I3)', style: MONTANT_GRAS },
      },
    }],
  }
  const listePrix: Classeur = {
    feuilleActive: 0,
    feuilles: [{
      nom: 'Liste de prix',
      filtre: true,
      largeurs: { 1: 300, 2: 150, 3: 150, 4: 150 },
      cellules: {
        A1: { v: 'Article', style: ENTETE }, B1: { v: 'Prix HT', style: ENTETE },
        C1: { v: 'TVA (18 %)', style: ENTETE }, D1: { v: 'Prix TTC', style: ENTETE },
        A2: { v: 'Article 1' }, B2: { v: 10000, style: MONTANT },
        C2: { f: 'B2*18%', style: MONTANT }, D2: { f: 'B2+C2', style: MONTANT },
        A3: { v: 'Article 2' }, B3: { v: 25000, style: MONTANT },
        C3: { f: 'B3*18%', style: MONTANT }, D3: { f: 'B3+C3', style: MONTANT },
        A4: { v: 'Article 3' }, B4: { v: 5000, style: MONTANT },
        C4: { f: 'B4*18%', style: MONTANT }, D4: { f: 'B4+C4', style: MONTANT },
      },
    }],
  }
  return [
    { id: 'devis', nom: 'Devis', classeur: devis },
    { id: 'budget', nom: 'Budget mensuel', classeur: budget },
    { id: 'suivi-stock', nom: 'Suivi de stock', classeur: stock },
    { id: 'liste-prix', nom: 'Liste de prix', classeur: listePrix },
  ]
}

// ---------------------------------------------------------------- TSV / CSV
function valeurExport(feuille: Feuille, ref: string, resultats: Map<string, ResultatCellule>): string {
  const cellule = feuille.cellules[ref]
  const r = resultats.get(feuille.nom + '!' + ref)
  if (r?.erreur) return r.erreur
  const v = r ? r.valeur : cellule?.v ?? null
  if (v === null) return ''
  if (typeof v === 'number') {
    const format = cellule?.style?.format
    if (format === 'date' || format === 'montant' || format === 'pourcentage') {
      return formaterValeur({ valeur: v }, cellule?.style)
    }
    return nombreGeneral(v)
  }
  return texteDeValeur(v)
}
function champDelimite(s: string, sep: string): string {
  return s.includes(sep) || s.includes('"') || s.includes('\n') || s.includes('\r')
    ? '"' + s.replace(/"/g, '""') + '"'
    : s
}
export function versTSV(feuille: Feuille, plage: string, resultats: Map<string, ResultatCellule>): string {
  const m = /^(\$?[A-Za-z]{1,3}\$?\d+)(?::(\$?[A-Za-z]{1,3}\$?\d+))?$/.exec(plage.trim())
  if (!m) return ''
  const a = analyserRef(m[1]!)!
  const b = m[2] ? analyserRef(m[2])! : a
  const lignes: string[] = []
  for (let l = Math.min(a.ligne, b.ligne); l <= Math.max(a.ligne, b.ligne); l++) {
    const champs: string[] = []
    for (let c = Math.min(a.col, b.col); c <= Math.max(a.col, b.col); c++) {
      champs.push(champDelimite(valeurExport(feuille, refTexte(c, l), resultats), '\t'))
    }
    lignes.push(champs.join('\t'))
  }
  return lignes.join('\n')
}
function decouperDelimite(texte: string, sep: string): string[][] {
  const lignes: string[][] = []
  let ligne: string[] = []
  let champ = ''
  let dansGuillemets = false
  let i = 0
  const pousserChamp = (): void => { ligne.push(champ); champ = '' }
  const pousserLigne = (): void => { pousserChamp(); lignes.push(ligne); ligne = [] }
  while (i < texte.length) {
    const c = texte[i]!
    if (dansGuillemets) {
      if (c === '"') {
        if (texte[i + 1] === '"') { champ += '"'; i += 2; continue }
        dansGuillemets = false; i++; continue
      }
      champ += c; i++; continue
    }
    if (c === '"' && champ === '') { dansGuillemets = true; i++; continue }
    if (c === sep) { pousserChamp(); i++; continue }
    if (c === '\r') { if (texte[i + 1] === '\n') i++; pousserLigne(); i++; continue }
    if (c === '\n') { pousserLigne(); i++; continue }
    champ += c; i++
  }
  if (champ !== '' || ligne.length > 0) pousserLigne()
  return lignes
}
export function depuisTSV(texte: string): Cellule[][] {
  return decouperDelimite(texte, '\t').map((ligne) => ligne.map((champ) => analyserSaisie(champ)))
}
export function csvVersClasseur(texte: string): Classeur {
  const propre = texte.replace(/^\uFEFF/, '')
  // Séparateur détecté sur les premières lignes, hors guillemets.
  const compteurs: Record<string, number> = { ';': 0, ',': 0, '\t': 0 }
  let dansGuillemets = false
  let lignesVues = 0
  for (const c of propre) {
    if (c === '"') dansGuillemets = !dansGuillemets
    else if (!dansGuillemets && c === '\n') { if (++lignesVues >= 5) break }
    else if (!dansGuillemets && c in compteurs) compteurs[c]!++
  }
  const sep = [';', ',', '\t'].sort((a, b) => compteurs[b]! - compteurs[a]!)[0]!
  const cellules: Record<string, Cellule> = {}
  decouperDelimite(propre, sep).forEach((ligne, li) => {
    ligne.forEach((champ, ci) => {
      if (champ === '') return
      const t = champ.trim()
      // Anti-injection : = + - @ en tête restent du texte (sauf nombre signé pur, ex. -5).
      const dangereux = /^[=@]/.test(t) || /^[+-]/.test(t) && analyserNombreTexte(t) === null
      cellules[refTexte(ci + 1, li + 1)] = dangereux ? { v: champ } : analyserSaisie(champ)
    })
  })
  return { feuilles: [{ nom: 'Feuille1', cellules }], feuilleActive: 0 }
}
export function classeurVersCsv(feuille: Feuille, resultats: Map<string, ResultatCellule>): string {
  const { maxCol, maxLigne } = bornesFeuille(feuille)
  if (maxLigne === 0) return ''
  const lignes: string[] = []
  for (let l = 1; l <= maxLigne; l++) {
    const champs: string[] = []
    for (let c = 1; c <= maxCol; c++) {
      champs.push(champDelimite(valeurExport(feuille, refTexte(c, l), resultats), ';'))
    }
    lignes.push(champs.join(';'))
  }
  return lignes.join('\n')
}

import { describe, expect, it } from 'vitest'
import {
  ajusterFormuleInsertion, analyserRef, analyserSaisie, calculer, chercher, classeurVide,
  classeurVersCsv, colonneLettres, colonneNumero, csvVersClasseur, dateDepuisSerie,
  deplacerReferences, depuisTSV, ErreurTri, filtrerLignes, formaterValeur, formuleDepuisExcel,
  formulePlageEntiere,
  echangerAxe, formuleVersExcel, modeles, refTexte, remplacerTout, serieDate, trierLignes, versTSV,
  type Cellule, type Classeur, type Feuille, type ResultatCellule, type Valeur,
} from './tableur'

// Cellules de test : valeur brute, ou formule si la chaîne commence par =.
type CellulesTest = Record<string, Valeur | string>
function classeurTest(cellules: CellulesTest, formule?: string, refFormule = 'Z100'): Classeur {
  const converties: Record<string, Cellule> = {}
  for (const [ref, v] of Object.entries(cellules)) {
    converties[ref] = typeof v === 'string' && v.startsWith('=') ? { f: v.slice(1) } : { v: v as Valeur }
  }
  if (formule !== undefined) converties[refFormule] = { f: formule }
  return { feuilles: [{ nom: 'Feuille1', cellules: converties }], feuilleActive: 0 }
}
function evaluerFormule(formule: string, cellules: CellulesTest = {}): ResultatCellule {
  const r = calculer(classeurTest(cellules, formule)).get('Feuille1!Z100')
  if (!r) throw new Error('résultat manquant pour ' + formule)
  return r
}

const N: CellulesTest = { A1: 10, A2: 20, A3: 30 } // nombres
const NB2: CellulesTest = { A1: 10, A2: 20, A3: 30, B1: 1, B2: 2, B3: 3 }
const FRUITS: CellulesTest = { A1: 10, A2: 20, A3: 30, C1: 'pomme', C2: 'poire', C3: 'pomme' }
const TABLE: CellulesTest = { A1: 'a', B1: 1, A2: 'b', B2: 2, A3: 'c', B3: 3 }
const TABLE_NUM: CellulesTest = { A1: 10, B1: 'dix', A2: 20, B2: 'vingt', A3: 30, B3: 'trente' }

// Table de cas : [formule FR, résultat Excel attendu, cellules]. Une chaîne commençant
// par # désigne l'erreur attendue.
type Cas = [string, Valeur, CellulesTest?]
const CAS: Cas[] = [
  // Arithmétique et priorités
  ['1+2*3', 7], ['(1+2)*3', 9], ['10-4-3', 3], ['100/10/2', 5], ['2^3', 8],
  ['2^3^2', 64], ['-2^2', 4], ['-(2^2)', -4], ['2^-2', 0.25], ['(-2)^2', 4],
  ['4^0,5', 2], ['1,5+1,5', 3], ['7/2', 3.5], ['--5', 5], ['-+5', -5],
  ['50%', 0.5], ['200*10%', 20], ['(10+10)%', 0.2], ['1+50%', 1.5],
  ['"5"+1', 6], ['"1,5"*2', 3], ['VRAI+1', 2], ['FAUX+1', 1], ['VRAI*5', 5],
  ['A1+1', 1], ['A1*5', 0], ['A1+1', 11, N], ['"50%"+1', 1.5],
  ['1/0', '#DIV/0!'], ['0/0', '#DIV/0!'], ['"a"+1', '#VALEUR!'], ['0^0', '#NUM!'],
  ['(-8)^(1/3)', '#NUM!'], ['#REF!+1', '#REF!'], ['FONCTIONINCONNUE(1)', '#NOM?'],
  ['NOMINCONNU', '#NOM?'], ['1+', '#VALEUR!'],
  // Concaténation
  ['"a"&"b"', 'ab'], ['"a"&1', 'a1'], ['1,5&""', '1,5'], ['VRAI&""', 'VRAI'],
  ['A1&"x"', 'x'], ['"total : "&SOMME(A1:A3)', 'total : 60', N],
  // Comparaisons
  ['1=1', true], ['1<>1', false], ['1<2', true], ['2<=2', true], ['3>4', false],
  ['3>=3', true], ['"a"="A"', true], ['"b">"a"', true], ['"é"="e"', false],
  ['5="5"', false], ['VRAI=1', false], ['VRAI>FAUX', true], ['1<"a"', true],
  ['"a"<VRAI', true], ['"10"<"2"', true], ['A1=0', true], ['A1=""', true],
  ['A1=FAUX', true], ['1<2<3', false], ['2>1=VRAI', true],
  // SOMME / MOYENNE / MIN / MAX / NB / NBVAL
  ['SOMME(A1:A3)', 60, N], ['SOMME(A1:A3;100)', 160, N], ['SOMME(1;2;3)', 6],
  ['SOMME("5";VRAI)', 6], ['SOMME(A1)', 0, { A1: '5' }], ['SOMME(A1)', 0, { A1: true }],
  ['SOMME(A1:A4)', 60, { ...N, A4: 'texte' }], ['SOMME(A1:A5)', 60, { ...N, A5: true }],
  ['MOYENNE(A1:A3)', 20, N], ['MOYENNE(A1:A4)', 20, { ...N, A4: 'texte' }],
  ['MOYENNE(A1:A2)', '#DIV/0!'], ['MOYENNE(2;4)', 3],
  ['MIN(A1:A3)', 10, N], ['MAX(A1:A3)', 30, N], ['MIN(A1:A2)', 0], ['MAX(A1:A2)', 0],
  ['MIN(5;-2;8)', -2], ['MAX("5";2)', 5],
  ['NB(A1:A4)', 3, { ...N, A4: 'texte' }], ['NB(A1:A4)', 3, { ...N, A4: '5' }],
  ['NB("5";"a";VRAI)', 2], ['NB(A1:A3)', 0],
  ['NBVAL(A1:A4)', 4, { ...N, A4: 'texte' }], ['NBVAL(A1:A5)', 3, N],
  ['NBVAL(A1)', 1, { A1: '=""' }], ['NBVAL("")', 1],
  // Arrondis et mathématiques
  ['ARRONDI(2,5;0)', 3], ['ARRONDI(-2,5;0)', -3], ['ARRONDI(1,005;2)', 1.01],
  ['ARRONDI(1234,567;2)', 1234.57], ['ARRONDI(123;-1)', 120], ['ARRONDI(2,4;0)', 2],
  ['ARRONDI.SUP(1,21;1)', 1.3], ['ARRONDI.SUP(-1,21;1)', -1.3], ['ARRONDI.SUP(3;0)', 3],
  ['ARRONDI.INF(1,29;1)', 1.2], ['ARRONDI.INF(-1,29;1)', -1.2],
  ['ENT(1,9)', 1], ['ENT(-1,1)', -2], ['ABS(-5)', 5], ['ABS(5)', 5],
  ['MOD(7;3)', 1], ['MOD(-3;2)', 1], ['MOD(3;-2)', -1], ['MOD(1;0)', '#DIV/0!'],
  // Logique
  ['SI(VRAI;"oui";"non")', 'oui'], ['SI(FAUX;"oui";"non")', 'non'],
  ['SI(1;"a";"b")', 'a'], ['SI(0;"a";"b")', 'b'], ['SI(FAUX;1)', false],
  ['SI(VRAI;;2)', 0], ['SI(VRAI;1;1/0)', 1], ['SI(FAUX;1/0;2)', 2],
  ['SI(A1>15;"grand";"petit")', 'petit', N],
  ['SI.CONDITIONS(FAUX;1;VRAI;2)', 2], ['SI.CONDITIONS(FAUX;1;FAUX;2)', '#N/A'],
  ['ET(VRAI;VRAI)', true], ['ET(VRAI;FAUX)', false], ['OU(FAUX;VRAI)', true],
  ['OU(FAUX;0)', false], ['ET(VRAI;1)', true], ['NON(VRAI)', false], ['NON(0)', true],
  ['ET(A1:A2)', true, { A1: true, A2: true }], ['ET(A1:A3)', true, { A1: true, A3: 'texte' }],
  ['ET(A1:A2)', '#VALEUR!', { A1: 'texte' }], ['ET("texte")', '#VALEUR!'],
  ['SIERREUR(1/0;"oups")', 'oups'], ['SIERREUR(4/2;"oups")', 2],
  ['SIERREUR(RECHERCHEV("z";A1:B3;2;FAUX);"absent")', 'absent', TABLE],
  ['ESTVIDE(A1)', true], ['ESTVIDE(A1)', false, N], ['ESTVIDE(A1)', false, { A1: '=""' }],
  ['ESTVIDE(0)', false], ['ESTVIDE("")', false],
  // Critères SOMME.SI / NB.SI et variantes ENS
  ['SOMME.SI(A1:A3;">15")', 50, N], ['SOMME.SI(A1:A3;"<=20")', 30, N],
  ['SOMME.SI(C1:C3;"pomme";A1:A3)', 40, FRUITS], ['SOMME.SI(C1:C3;"pom*";A1:A3)', 40, FRUITS],
  ['SOMME.SI(C1:C3;"<>pomme";A1:A3)', 20, FRUITS], ['SOMME.SI(A1:A3;">15";B1:B3)', 5, NB2],
  ['SOMME.SI(A1:A3;20)', 20, N], ['SOMME.SI(A1:A3;"<>20")', 40, N],
  ['NB.SI(A1:A3;">=20")', 2, N], ['NB.SI(C1:C3;"pomme")', 2, FRUITS],
  ['NB.SI(C1:C3;"POMME")', 2, FRUITS], ['NB.SI(C1:C3;"p*")', 3, FRUITS],
  ['NB.SI(C1:C3;"pom?e")', 2, FRUITS], ['NB.SI(C1:C3;"<>pomme")', 1, FRUITS],
  ['NB.SI(A1:A3;"<>20")', 2, N], ['NB.SI(A1:A5;"<>")', 3, N], ['NB.SI(A1:A5;"=")', 2, N],
  ['NB.SI(A1:A3;">100")', 0, N],
  ['SOMME.SI.ENS(A1:A3;A1:A3;">5";C1:C3;"pomme")', 40, FRUITS],
  ['NB.SI.ENS(A1:A3;">5";C1:C3;"pomme")', 2, FRUITS],
  ['NB.SI.ENS(A1:A3;">15";A1:A3;"<30")', 1, N],
  ['SOMMEPROD(A1:A3;B1:B3)', 140, NB2],
  ['SOMMEPROD(A1:A3;B1:B3)', 40, { A1: 10, A2: 'x', A3: 30, B1: 1, B2: 2, B3: 1 }],
  // Recherches
  ['RECHERCHEV("b";A1:B3;2;FAUX)', 2, TABLE],
  ['RECHERCHEV("B";A1:B3;2;FAUX)', 2, TABLE],
  ['RECHERCHEV("z";A1:B3;2;FAUX)', '#N/A', TABLE],
  ['RECHERCHEV(25;A1:B3;2;VRAI)', 'vingt', TABLE_NUM],
  ['RECHERCHEV(25;A1:B3;2)', 'vingt', TABLE_NUM],
  ['RECHERCHEV(5;A1:B3;2;VRAI)', '#N/A', TABLE_NUM],
  ['RECHERCHEV("b";A1:B3;3;FAUX)', '#REF!', TABLE],
  ['RECHERCHEV("b*";A1:B3;2;FAUX)', 2, TABLE],
  ['RECHERCHEX("b";A1:A3;B1:B3)', 2, TABLE],
  ['RECHERCHEX("z";A1:A3;B1:B3;"absent")', 'absent', TABLE],
  ['RECHERCHEX("z";A1:A3;B1:B3)', '#N/A', TABLE],
  ['RECHERCHEX(25;A1:A3;B1:B3;"";-1)', 'vingt', TABLE_NUM],
  ['RECHERCHEX(25;A1:A3;B1:B3;"";1)', 'trente', TABLE_NUM],
  ['RECHERCHEX("b*";A1:A3;B1:B3;"";2)', 2, TABLE],
  ['RECHERCHEX("a";A1:A3;B1:B3;"";0;-1)', 9, { A1: 'a', B1: 1, A2: 'b', B2: 2, A3: 'a', B3: 9 }],
  ['INDEX(A1:B3;2;2)', 2, TABLE], ['INDEX(B1:B3;3)', 3, TABLE],
  ['INDEX(A1:C1;2)', 'b', { A1: 'a', B1: 'b', C1: 'c' }],
  ['INDEX(A1:B3;9;1)', '#REF!', TABLE],
  ['SOMME(INDEX(A1:B3;0;2))', 6, TABLE],
  ['EQUIV("b";A1:A3;0)', 2, TABLE], ['EQUIV("z";A1:A3;0)', '#N/A', TABLE],
  ['EQUIV(25;A1:A3;1)', 2, TABLE_NUM], ['EQUIV(25;A1:A3)', 2, TABLE_NUM],
  ['INDEX(B1:B3;EQUIV("c";A1:A3;0))', 3, TABLE],
  // Texte
  ['CONCAT(A1:A3)', 'abc', TABLE], ['CONCAT("a";1;VRAI)', 'a1VRAI'],
  ['CONCATENER("a";"b")', 'ab'],
  ['GAUCHE("bonjour";3)', 'bon'], ['GAUCHE("bonjour")', 'b'],
  ['DROITE("bonjour";4)', 'jour'], ['DROITE("bonjour")', 'r'],
  ['GAUCHE("bonjour";-1)', '#VALEUR!'],
  ['STXT("bonjour";2;3)', 'onj'], ['STXT("bonjour";20;3)', ''],
  ['NBCAR("bonjour")', 7], ['NBCAR("")', 0],
  ['MAJUSCULE("été")', 'ÉTÉ'], ['MINUSCULE("ÉTÉ")', 'été'],
  ['SUPPRESPACE("  a   b  ")', 'a b'],
  ['TEXTE(1234,5;"# ##0,00")', '1 234,50'],
  ['TEXTE(0,5;"0%")', '50%'], ['TEXTE(0,125;"0,0%")', '12,5%'],
  ['TEXTE(DATE(2024;1;5);"jj/mm/aaaa")', '05/01/2024'],
  ['TEXTE(42;"0")', '42'], ['TEXTE(3,14159;"0,00")', '3,14'],
  // Dates
  ['DATE(1900;1;1)', 1], ['DATE(1900;2;28)', 59], ['DATE(1900;2;29)', 60],
  ['DATE(1900;3;1)', 61], ['DATE(2024;1;1)', 45292], ['DATE(2024;13;1)', 45658],
  ['DATE(2024;1;32)', 45323], ['DATE(99;1;1)', 36161],
  ['ANNEE(DATE(2024;2;29))', 2024], ['MOIS(DATE(2024;2;29))', 2],
  ['JOUR(DATE(2024;2;29))', 29], ['JOUR(60)', 29], ['MOIS(60)', 2], ['ANNEE(60)', 1900],
  ['JOURS(DATE(2024;1;10);DATE(2024;1;1))', 9],
  ['NB.JOURS.OUVRES(DATE(2024;1;1);DATE(2024;1;31))', 23],
  ['NB.JOURS.OUVRES(DATE(2024;1;6);DATE(2024;1;7))', 0],
  ['NB.JOURS.OUVRES(DATE(2024;1;31);DATE(2024;1;1))', -23],
  ['NB.JOURS.OUVRES(DATE(2024;1;1);DATE(2024;1;31);E1)', 22, { E1: '=DATE(2024;1;1)' }],
  ['DATE(2024;1;1)+1', 45293],
  // Noms anglais acceptés tels quels (séparateur ;)
  ['SUM(A1:A3)', 60, N], ['AVERAGE(A1:A3)', 20, N], ['IF(TRUE;"oui";"non")', 'oui'],
  ['COUNTIF(A1:A3;">15")', 2, N], ['ROUND(2,5;0)', 3], ['VLOOKUP("b";A1:B3;2;FALSE)', 2, TABLE],
  ['CONCAT(A1:A3)', 'abc', TABLE], ['LEFT("bonjour";3)', 'bon'],
  ['NETWORKDAYS(DATE(2024;1;1);DATE(2024;1;31))', 23],
  // Références absolues et plages
  ['$A$1+$A1+A$1', 30, N], ['SOMME($A$1:$A$3)', 60, N], ['SOMME(A3:A1)', 60, N],
  ['A1:B3', '#VALEUR!', TABLE],
]

describe('formules : résultats Excel connus', () => {
  it('la table compte au moins 200 cas', () => {
    console.log('cas de formules :', CAS.length)
    expect(CAS.length).toBeGreaterThanOrEqual(200)
  })
  for (const [formule, attendu, cellules] of CAS) {
    it(formule, () => {
      const r = evaluerFormule(formule, cellules)
      if (typeof attendu === 'string' && attendu.startsWith('#')) {
        expect(r.erreur).toBe(attendu)
        expect(r.valeur).toBeNull()
        expect(r.explication).toBeTruthy()
      } else {
        expect(r.erreur).toBeUndefined()
        if (typeof attendu === 'number') expect(r.valeur).toBeCloseTo(attendu, 9)
        else expect(r.valeur).toBe(attendu)
      }
    })
  }
  it('AUJOURDHUI donne la série du jour', () => {
    const d = new Date()
    expect(evaluerFormule('AUJOURDHUI()').valeur).toBe(serieDate(d.getDate(), d.getMonth() + 1, d.getFullYear()))
    expect(evaluerFormule('TODAY()').valeur).toBe(evaluerFormule('AUJOURDHUI()').valeur)
  })
  it('références à une autre feuille, nom avec espace entre apostrophes', () => {
    const classeur: Classeur = {
      feuilleActive: 0,
      feuilles: [
        { nom: 'Feuille1', cellules: { A1: { f: "'Ma feuille'!A1+Autre!B2" } } },
        { nom: 'Ma feuille', cellules: { A1: { v: 40 } } },
        { nom: 'Autre', cellules: { B2: { v: 2 } } },
      ],
    }
    expect(calculer(classeur).get('Feuille1!A1')?.valeur).toBe(42)
    const inconnu: Classeur = {
      feuilleActive: 0,
      feuilles: [{ nom: 'Feuille1', cellules: { A1: { f: 'Fantome!A1' } } }],
    }
    expect(calculer(inconnu).get('Feuille1!A1')?.erreur).toBe('#REF!')
  })
  it('une erreur dans une plage se propage, sauf sous SIERREUR', () => {
    const cellules = { A1: 1, A2: '=1/0', A3: 3 }
    expect(evaluerFormule('SOMME(A1:A3)', cellules).erreur).toBe('#DIV/0!')
    expect(evaluerFormule('SIERREUR(SOMME(A1:A3);-1)', cellules).valeur).toBe(-1)
  })
})

describe('références et dates série', () => {
  it('colonneLettres / colonneNumero / analyserRef / refTexte', () => {
    expect(colonneLettres(1)).toBe('A')
    expect(colonneLettres(26)).toBe('Z')
    expect(colonneLettres(27)).toBe('AA')
    expect(colonneLettres(16384)).toBe('XFD')
    expect(colonneNumero('AA')).toBe(27)
    expect(colonneNumero('xfd')).toBe(16384)
    expect(analyserRef('$B$12')).toEqual({ col: 2, ligne: 12, colAbs: true, ligneAbs: true })
    expect(analyserRef('A0')).toBeNull()
    expect(analyserRef('bonjour')).toBeNull()
    expect(refTexte(28, 5)).toBe('AB5')
  })
  it('serieDate / dateDepuisSerie, bug Excel 1900', () => {
    expect(serieDate(1, 1, 1900)).toBe(1)
    expect(serieDate(28, 2, 1900)).toBe(59)
    expect(serieDate(29, 2, 1900)).toBe(60)
    expect(serieDate(1, 3, 1900)).toBe(61)
    expect(serieDate(1, 1, 2024)).toBe(45292)
    expect(dateDepuisSerie(60)).toEqual({ jour: 29, mois: 2, annee: 1900 })
    expect(dateDepuisSerie(45292)).toEqual({ jour: 1, mois: 1, annee: 2024 })
    for (const [j, m, a] of [[15, 6, 2023], [29, 2, 2024], [31, 12, 1999], [1, 3, 1900]] as const) {
      expect(dateDepuisSerie(serieDate(j, m, a))).toEqual({ jour: j, mois: m, annee: a })
    }
  })
})

describe('conversions Excel et déplacements de références', () => {
  it('formuleVersExcel / formuleDepuisExcel', () => {
    expect(formuleVersExcel('SOMME(A1:B2;1,5)')).toBe('SUM(A1:B2,1.5)')
    expect(formuleVersExcel('SI(A1>5;"oui;non";"non")')).toBe('IF(A1>5,"oui;non","non")')
    expect(formuleVersExcel('NB.JOURS.OUVRES(A1;B1)')).toBe('NETWORKDAYS(A1,B1)')
    expect(formuleVersExcel('SI(VRAI;ARRONDI.SUP(1,21;1);2)')).toBe('IF(TRUE,ROUNDUP(1.21,1),2)')
    expect(formuleVersExcel("'Ma feuille'!A1+SOMME(B1;2)")).toBe("'Ma feuille'!A1+SUM(B1,2)")
    expect(formuleDepuisExcel('SUM(A1:B2,1.5)')).toBe('SOMME(A1:B2;1,5)')
    expect(formuleDepuisExcel('IF(TRUE,ROUNDUP(1.21,1),2)')).toBe('SI(VRAI;ARRONDI.SUP(1,21;1);2)')
    expect(formuleDepuisExcel('_xlfn.XLOOKUP(A1,B1:B3,C1:C3)')).toBe('RECHERCHEX(A1;B1:B3;C1:C3)')
    for (const f of ['SOMME.SI.ENS(A1:A3;B1:B3;">5")', 'SIERREUR(RECHERCHEV(A1;B1:C3;2;FAUX);"—")', 'TEXTE(A1;"0,00")']) {
      expect(formuleDepuisExcel(formuleVersExcel(f))).toBe(f)
    }
  })
  it('deplacerReferences : relatif suit, $ fixe, hors limites #REF!', () => {
    expect(deplacerReferences('A1+$B2+C$3+$D$4', 1, 2)).toBe('B3+$B4+D$3+$D$4')
    expect(deplacerReferences('SOMME(A1:B2)', 1, 1)).toBe('SOMME(B2:C3)')
    expect(deplacerReferences('A1', -1, 0)).toBe('#REF!')
    expect(deplacerReferences('"A1"&A1', 1, 0)).toBe('"A1"&B1')
    expect(deplacerReferences('Autre!A1', 0, 1)).toBe('Autre!A2')
    expect(deplacerReferences('SOMME($A1:A$3)', 2, 2)).toBe('SOMME($A3:C$3)')
  })
  it('ajusterFormuleInsertion : insertion', () => {
    expect(ajusterFormuleInsertion('A1+A2+A3', 'ligne', 2, 1)).toBe('A1+A3+A4')
    expect(ajusterFormuleInsertion('SOMME(A1:A3)', 'ligne', 2, 1)).toBe('SOMME(A1:A4)')
    expect(ajusterFormuleInsertion('SOMME(A1:A3)', 'ligne', 1, 1)).toBe('SOMME(A2:A4)')
    expect(ajusterFormuleInsertion('SOMME(A1:A3)', 'ligne', 3, 1)).toBe('SOMME(A1:A4)')
    expect(ajusterFormuleInsertion('SOMME(A1:A3)', 'ligne', 4, 1)).toBe('SOMME(A1:A3)')
    expect(ajusterFormuleInsertion('A1+B1+C1', 'colonne', 2, 2)).toBe('A1+D1+E1')
    expect(ajusterFormuleInsertion('SOMME($A$2)', 'ligne', 1, 1)).toBe('SOMME($A$3)')
  })
  it('ajusterFormuleInsertion : suppression', () => {
    expect(ajusterFormuleInsertion('A1+A2+A3', 'ligne', 2, -1)).toBe('A1+#REF!+A2')
    expect(ajusterFormuleInsertion('SOMME(A1:A3)', 'ligne', 2, -1)).toBe('SOMME(A1:A2)')
    expect(ajusterFormuleInsertion('SOMME(A1:A3)', 'ligne', 1, -3)).toBe('SOMME(#REF!)')
    expect(ajusterFormuleInsertion('A1+B1+C1', 'colonne', 2, -1)).toBe('A1+#REF!+B1')
    expect(ajusterFormuleInsertion('SOMME(A1:A5)', 'ligne', 2, -2)).toBe('SOMME(A1:A3)')
  })
  it('ajusterFormuleInsertion : feuille cible seulement', () => {
    expect(ajusterFormuleInsertion('Autre!A5+A5', 'ligne', 1, 1, 'Feuille1', 'Autre')).toBe('Autre!A6+A5')
    expect(ajusterFormuleInsertion('Autre!A5+A5', 'ligne', 1, 1, 'Feuille1', 'Feuille1')).toBe('Autre!A5+A6')
  })
})

describe('saisie et formatage', () => {
  it('analyserSaisie', () => {
    expect(analyserSaisie('=SOMME(A1:A2)')).toEqual({ f: 'SOMME(A1:A2)' })
    expect(analyserSaisie('1 234,56')).toEqual({ v: 1234.56 })
    expect(analyserSaisie('1,234.56')).toEqual({ v: 1234.56 })
    expect(analyserSaisie('1234.56')).toEqual({ v: 1234.56 })
    expect(analyserSaisie('-5')).toEqual({ v: -5 })
    expect(analyserSaisie('1e3')).toEqual({ v: 1000 })
    expect(analyserSaisie('12,5%')).toEqual({ v: 0.125, style: { format: 'pourcentage' } })
    expect(analyserSaisie('05/01/2024')).toEqual({ v: serieDate(5, 1, 2024), style: { format: 'date' } })
    expect(analyserSaisie('29/02/2024').v).toBe(serieDate(29, 2, 2024))
    expect(analyserSaisie('31/02/2024')).toEqual({ v: '31/02/2024' })
    expect(analyserSaisie('VRAI')).toEqual({ v: true })
    expect(analyserSaisie('faux')).toEqual({ v: false })
    expect(analyserSaisie('TRUE')).toEqual({ v: true })
    expect(analyserSaisie("'=pas une formule")).toEqual({ v: '=pas une formule' })
    expect(analyserSaisie("'@mention")).toEqual({ v: '@mention' })
    expect(analyserSaisie('bonjour')).toEqual({ v: 'bonjour' })
    expect(analyserSaisie('')).toEqual({})
  })
  it('formaterValeur', () => {
    expect(formaterValeur({ valeur: 1234 }, { format: 'montant' })).toBe('1 234 F CFA')
    expect(formaterValeur({ valeur: 1234.5 }, { format: 'montant' })).toBe('1 234,50 F CFA')
    expect(formaterValeur({ valeur: -1234567 }, { format: 'montant' })).toBe('-1 234 567 F CFA')
    expect(formaterValeur({ valeur: 0.125 }, { format: 'pourcentage' })).toBe('12,5 %')
    expect(formaterValeur({ valeur: 0.5 }, { format: 'pourcentage' })).toBe('50 %')
    expect(formaterValeur({ valeur: 45292 }, { format: 'date' })).toBe('01/01/2024')
    expect(formaterValeur({ valeur: 60 }, { format: 'date' })).toBe('29/02/1900')
    expect(formaterValeur({ valeur: 1234.5 }, { format: 'nombre' })).toBe('1 234,5')
    expect(formaterValeur({ valeur: 1.5 })).toBe('1,5')
    expect(formaterValeur({ valeur: true })).toBe('VRAI')
    expect(formaterValeur({ valeur: null })).toBe('')
    expect(formaterValeur({ valeur: null, erreur: '#DIV/0!' })).toBe('#DIV/0!')
  })
})

describe('calcul incrémental et circulaire', () => {
  it('recalcule les dépendants après modification, garde le reste', () => {
    const classeur = classeurTest({ A1: 1, B1: '=A1+1', C1: 99, D1: '=C1+1' })
    let r = calculer(classeur)
    expect(r.get('Feuille1!B1')?.valeur).toBe(2)
    classeur.feuilles[0]!.cellules['A1'] = { v: 10 }
    r = calculer(classeur, ['Feuille1!A1'])
    expect(r.get('Feuille1!B1')?.valeur).toBe(11)
    expect(r.get('Feuille1!D1')?.valeur).toBe(100)
    // Changement de formule elle-même
    classeur.feuilles[0]!.cellules['B1'] = { f: 'A1*2' }
    r = calculer(classeur, ['Feuille1!B1'])
    expect(r.get('Feuille1!B1')?.valeur).toBe(20)
    // Suppression d'une cellule dans une plage
    const c2 = classeurTest({ A1: 1, A2: 2, B1: '=SOMME(A1:A2)' })
    expect(calculer(c2).get('Feuille1!B1')?.valeur).toBe(3)
    delete c2.feuilles[0]!.cellules['A2']
    expect(calculer(c2, ['Feuille1!A2']).get('Feuille1!B1')?.valeur).toBe(1)
  })
  it('référence circulaire : erreur spéciale, valeur null, explication FR', () => {
    const classeur = classeurTest({ A1: '=B1+1', B1: '=A1+1', C1: '=A1+1', D1: 5, E1: '=D1+1' })
    const r = calculer(classeur)
    for (const ref of ['A1', 'B1', 'C1']) {
      expect(r.get('Feuille1!' + ref)?.erreur).toBe('Circulaire')
      expect(r.get('Feuille1!' + ref)?.valeur).toBeNull()
      expect(r.get('Feuille1!' + ref)?.explication).toContain('circulaire')
    }
    expect(r.get('Feuille1!E1')?.valeur).toBe(6)
    const auto = classeurTest({ A1: '=A1+1' })
    expect(calculer(auto).get('Feuille1!A1')?.erreur).toBe('Circulaire')
  })
})

describe('tri, filtre, recherche, remplacement', () => {
  const feuille: Feuille = {
    nom: 'Feuille1', filtre: true,
    cellules: {
      A1: { v: 'Article' }, B1: { v: 'Prix' },
      A2: { v: 'banane' }, B2: { v: 300 },
      A3: { v: 'Avocat' }, B3: { v: 500 },
      A4: { v: 'citron' },
      A5: { v: 'datte' }, B5: { v: 100 },
    },
  }
  it('trierLignes : nombres, vides en bas dans les deux sens, en-tête gardé', () => {
    const desc = trierLignes(feuille, 2, false, 2)
    expect(desc.cellules['A1']?.v).toBe('Article')
    expect([desc.cellules['A2']?.v, desc.cellules['A3']?.v, desc.cellules['A4']?.v, desc.cellules['A5']?.v])
      .toEqual(['Avocat', 'banane', 'datte', 'citron'])
    const asc = trierLignes(feuille, 2, true, 2)
    expect([asc.cellules['A2']?.v, asc.cellules['A5']?.v]).toEqual(['datte', 'citron'])
    const alpha = trierLignes(feuille, 1, true, 2)
    expect(alpha.cellules['A2']?.v).toBe('Avocat')
    expect(feuille.cellules['A2']?.v).toBe('banane') // original intact
  })
  it('filtrerLignes : en-tête toujours visible', () => {
    expect(filtrerLignes(feuille, 1, 'a')).toEqual([1, 2, 3, 5])
    expect(filtrerLignes(feuille, 1, '')).toEqual([1, 2, 3, 4, 5])
    expect(filtrerLignes(feuille, 2, '00')).toEqual([1, 2, 3, 5])
  })
  it('chercher (accents ignorés, formules incluses) et remplacerTout sans muter', () => {
    const classeur = classeurTest({ A1: 'Café', A2: 'thé', B1: '=SOMME(A1:A2)', B2: 'CAFÉ noir' })
    expect(chercher(classeur, 'cafe')).toEqual([
      { feuille: 'Feuille1', ref: 'A1' }, { feuille: 'Feuille1', ref: 'B2' },
    ])
    expect(chercher(classeur, 'somme')).toEqual([{ feuille: 'Feuille1', ref: 'B1' }])
    const remplace = remplacerTout(classeur, 'café', 'chocolat')
    expect(remplace.feuilles[0]!.cellules['A1']?.v).toBe('chocolat')
    expect(remplace.feuilles[0]!.cellules['B2']?.v).toBe('chocolat noir')
    expect(classeur.feuilles[0]!.cellules['A1']?.v).toBe('Café')
  })
})

describe('modèles et classeur vide', () => {
  it('classeurVide', () => {
    const c = classeurVide()
    expect(c.feuilles).toHaveLength(1)
    expect(calculer(c).size).toBe(0)
  })
  it('quatre modèles à formules vivantes (TVA 18 %)', () => {
    const liste = modeles()
    expect(liste.map((m) => m.id)).toEqual(['devis', 'budget', 'suivi-stock', 'liste-prix'])
    const devis = liste[0]!.classeur
    let r = calculer(devis)
    expect(r.get('Devis!D10')?.valeur).toBe(22500)
    expect(r.get('Devis!D11')?.valeur).toBeCloseTo(4050)
    expect(r.get('Devis!D12')?.valeur).toBeCloseTo(26550)
    devis.feuilles[0]!.cellules['B6'] = { v: 2 } // quantité doublée : le total suit
    r = calculer(devis, ['Devis!B6'])
    expect(r.get('Devis!D12')?.valeur).toBeCloseTo(38350)
    const budget = calculer(liste[1]!.classeur)
    expect(budget.get('Budget!B15')?.valeur).toBe(175000)
    expect(budget.get('Budget!B16')?.valeur).toBe('Positif')
    const stock = calculer(liste[2]!.classeur)
    expect(stock.get('Stock!E2')?.valeur).toBe(5)
    expect(stock.get('Stock!G2')?.valeur).toBe('À commander')
    expect(stock.get('Stock!G3')?.valeur).toBe('OK')
    expect(stock.get('Stock!I5')?.valeur).toBe(67500)
    const prix = calculer(liste[3]!.classeur)
    expect(prix.get('Liste de prix!D2')?.valeur).toBeCloseTo(11800)
  })
})

describe('TSV et CSV', () => {
  it('versTSV / depuisTSV avec guillemets', () => {
    const classeur = classeurTest({ A1: 'a\tb', B1: 1.5, A2: '=B1*2', B2: 'dit "oui"' })
    const feuille = classeur.feuilles[0]!
    const tsv = versTSV(feuille, 'A1:B2', calculer(classeur))
    expect(tsv).toBe('"a\tb"\t1,5\n3\t"dit ""oui"""')
    const cellules = depuisTSV('nom\tprix\n"a\tb"\t1,5\n=SOMME(B2:B2)\tVRAI')
    expect(cellules[0]![0]).toEqual({ v: 'nom' })
    expect(cellules[1]![0]).toEqual({ v: 'a\tb' })
    expect(cellules[1]![1]).toEqual({ v: 1.5 })
    expect(cellules[2]![0]).toEqual({ f: 'SOMME(B2:B2)' })
    expect(cellules[2]![1]).toEqual({ v: true })
  })
  it('csvVersClasseur : séparateurs détectés, anti-injection', () => {
    const fr = csvVersClasseur('nom;prix\narticle;1 234,56\n"a;b";-5')
    expect(fr.feuilles[0]!.cellules['B2']?.v).toBe(1234.56)
    expect(fr.feuilles[0]!.cellules['A3']?.v).toBe('a;b')
    expect(fr.feuilles[0]!.cellules['B3']?.v).toBe(-5)
    const en = csvVersClasseur('name,price\nitem,1234.56')
    expect(en.feuilles[0]!.cellules['B2']?.v).toBe(1234.56)
    const tab = csvVersClasseur('a\tb\n1\t2')
    expect(tab.feuilles[0]!.cellules['B2']?.v).toBe(2)
    const dangereux = csvVersClasseur('=1+1;@SOMME(A1);+cmd;-cmd')
    expect(dangereux.feuilles[0]!.cellules['A1']).toEqual({ v: '=1+1' })
    expect(dangereux.feuilles[0]!.cellules['B1']).toEqual({ v: '@SOMME(A1)' })
    expect(dangereux.feuilles[0]!.cellules['C1']).toEqual({ v: '+cmd' })
    expect(dangereux.feuilles[0]!.cellules['D1']).toEqual({ v: '-cmd' })
  })
  it('classeurVersCsv : ; séparateur, pas de BOM, guillemets si besoin', () => {
    const classeur = classeurTest({ A1: 'a;b', B1: 1.5, A2: '=B1*2' })
    const csv = classeurVersCsv(classeur.feuilles[0]!, calculer(classeur))
    expect(csv).toBe('"a;b";1,5\n3;')
    expect(csv.charCodeAt(0)).not.toBe(0xfeff)
  })
})

describe('performance', () => {
  it('incrémental : 10 000 formules liées recalculées en moins de 100 ms', () => {
    const cellules: Record<string, Cellule> = { A1: { v: 0 } }
    for (let i = 2; i <= 10000; i++) cellules['A' + i] = { f: 'A' + (i - 1) + '+1' }
    const classeur: Classeur = { feuilles: [{ nom: 'Feuille1', cellules }], feuilleActive: 0 }
    calculer(classeur)
    classeur.feuilles[0]!.cellules['A1'] = { v: 100 }
    const debut = performance.now()
    const r = calculer(classeur, ['Feuille1!A1'])
    const duree = performance.now() - debut
    console.log('incrémental 10 000 formules liées :', duree.toFixed(1), 'ms')
    expect(r.get('Feuille1!A10000')?.valeur).toBe(10099)
    expect(duree).toBeLessThan(100)
  })
  it('SOMME sur 100 000 lignes', () => {
    const cellules: Record<string, Cellule> = {}
    for (let i = 1; i <= 100000; i++) cellules['A' + i] = { v: i }
    cellules['B1'] = { f: 'SOMME(A1:A100000)' }
    const classeur: Classeur = { feuilles: [{ nom: 'Feuille1', cellules }], feuilleActive: 0 }
    const debut = performance.now()
    const r = calculer(classeur)
    const duree = performance.now() - debut
    console.log('SOMME 100 000 lignes :', duree.toFixed(1), 'ms')
    expect(r.get('Feuille1!B1')?.valeur).toBe(5000050000)
    expect(duree).toBeLessThan(1000)
  })
})

describe('tri sûr : montants protégés (lot 18-2B point 8)', () => {
  const devis = (): Feuille => ({
    nom: 'Devis',
    cellules: {
      A1: { v: 'Article' }, B1: { v: 'Qté' }, C1: { v: 'Prix' },
      D1: { v: 'Total' }, E1: { v: 'TVA' }, F1: { v: 0.18 },
      A2: { v: 'datte' }, B2: { v: 2 }, C2: { v: 100 },
      D2: { f: 'B2*C2' }, E2: { f: 'D2*$F$1' },
      A3: { v: 'Avocat' }, B3: { v: 3 }, C3: { v: 500 },
      D3: { f: 'B3*C3' }, E3: { f: 'D3*$F$1' },
      A4: { v: 'citron' }, B4: { v: 1 }, C4: { v: 250 },
      D4: { f: 'B4*C4' }, E4: { f: 'D4*$F$1' },
      A5: { v: 'banane' }, B5: { v: 4 }, C5: { v: 75 },
      D5: { f: 'B5*C5' }, E5: { f: 'D5*$F$1' },
      A6: { v: 'Total' }, D6: { f: 'SOMME(D2:D5)' }, E6: { f: 'SOMME(E2:E5)' },
    },
  })
  const totauxParArticle = (f: Feuille): Record<string, Valeur> => {
    const r = calculer({ feuilles: [f], feuilleActive: 0 })
    const out: Record<string, Valeur> = {}
    for (let l = 2; l <= 5; l++) {
      out[String(f.cellules['A' + l]?.v)] = r.get(`Devis!D${l}`)?.valeur ?? null
    }
    return out
  }
  it('les formules suivent leur ligne, le total reste en bas, rien ne change', () => {
    const avant = devis()
    const triee = trierLignes(avant, 1, true, 2)
    expect([2, 3, 4, 5].map((l) => triee.cellules['A' + l]?.v))
      .toEqual(['Avocat', 'banane', 'citron', 'datte'])
    // =B2*C2 déplacée ligne 5 devient =B5*C5 ; $F$1 (absolu) ne bouge pas.
    expect(triee.cellules['D5']?.f).toBe('B5*C5')
    expect(triee.cellules['E5']?.f).toBe('D5*$F$1')
    expect(triee.cellules['D2']?.f).toBe('B2*C2')
    // Ligne de total exclue du tri, formules et résultats inchangés.
    expect(triee.cellules['A6']?.v).toBe('Total')
    expect(triee.cellules['D6']?.f).toBe('SOMME(D2:D5)')
    expect(totauxParArticle(triee)).toEqual(totauxParArticle(avant))
    const r = calculer({ feuilles: [triee], feuilleActive: 0 })
    expect(r.get('Devis!D6')?.valeur).toBe(200 + 1500 + 250 + 300)
    expect(r.get('Devis!E6')?.valeur).toBeCloseTo(2250 * 0.18)
    // Tri descendant : mêmes totaux par article et même total général.
    const desc = trierLignes(avant, 4, false, 2)
    expect(totauxParArticle(desc)).toEqual(totauxParArticle(avant))
    expect(calculer({ feuilles: [desc], feuilleActive: 0 })
      .get('Devis!D6')?.valeur).toBe(2250)
    expect(avant.cellules['A2']?.v).toBe('datte') // original intact
  })
  it('référence relative vers une autre ligne triée : refus expliqué', () => {
    const f = devis()
    f.cellules['D2'] = { f: 'B3*C2' }
    expect(() => trierLignes(f, 1, true, 2)).toThrow(ErreurTri)
    expect(() => trierLignes(f, 1, true, 2)).toThrow(/autre ligne/)
    expect(f.cellules['A2']?.v).toBe('datte')
  })
  it('cellules fusionnées dans la zone : refus expliqué', () => {
    const f = devis()
    f.fusions = ['A2:A3']
    expect(() => trierLignes(f, 1, true, 2)).toThrow(/fusionnées/)
  })
  it('référence relative hors zone : refus, absolu conseillé', () => {
    const f = devis()
    f.cellules['E2'] = { f: 'D2*F1' }
    expect(() => trierLignes(f, 1, true, 2)).toThrow(/absolu/)
  })
  it('référence absolue vers une ligne triée qui changerait le résultat : refus', () => {
    const f = devis()
    f.cellules['D3'] = { f: '$B$2*C3' }
    expect(() => trierLignes(f, 1, true, 2)).toThrow(/Tri refusé/)
  })
  it('formule hors zone visant une ligne triée : refus expliqué', () => {
    const f = devis()
    f.cellules['A8'] = { f: 'D3' }
    expect(() => trierLignes(f, 1, true, 2)).toThrow(/A8|Devis!A8/)
  })
  it('tri avec formule lisant une autre feuille : valeurs du classeur entier', () => {
    const prix: Feuille = {
      nom: 'Prix',
      cellules: { C2: { v: 100 }, C3: { v: 500 }, C4: { v: 250 } },
    }
    const feuille: Feuille = {
      nom: 'Devis',
      cellules: {
        A1: { v: 'Article' }, B1: { v: 'Qté' }, D1: { v: 'Total' },
        A2: { v: 'datte' }, B2: { v: 2 }, D2: { f: 'B2*Prix!C2' },
        A3: { v: 'Avocat' }, B3: { v: 3 }, D3: { f: 'B3*Prix!C3' },
        A4: { v: 'citron' }, B4: { v: 1 }, D4: { f: 'B4*Prix!C4' },
        A5: { v: 'Total' }, D5: { f: 'SOMME(D2:D4)' },
      },
    }
    const classeur: Classeur = { feuilles: [feuille, prix], feuilleActive: 0 }
    // Tri par le total calculé (autre feuille) : 200, 250, 1500.
    const triee = trierLignes(feuille, 4, true, 2, classeur)
    expect([2, 3, 4].map((l) => triee.cellules['A' + l]?.v))
      .toEqual(['datte', 'citron', 'Avocat'])
    expect(triee.cellules['D4']?.f).toBe('B4*Prix!C3')
    const r = calculer({ feuilles: [triee, prix], feuilleActive: 0 })
    expect(r.get('Devis!D5')?.valeur).toBe(200 + 1500 + 250)
  })
})

describe('références A:A conservées (lot 18-2B point 8)', () => {
  it('détection colonne/ligne entière, pas les plages normales', () => {
    expect(formulePlageEntiere('SOMME(A:A)')).toBe(true)
    expect(formulePlageEntiere('SOMME($A:$A)')).toBe(true)
    expect(formulePlageEntiere('SOMME(1:1)')).toBe(true)
    expect(formulePlageEntiere('SOMME(Prix!B:B)')).toBe(true)
    expect(formulePlageEntiere('SOMME(A1:A9)')).toBe(false)
    expect(formulePlageEntiere('SI(A1="A:A";1;2)')).toBe(false)
    expect(formuleVersExcel('SOMME(A:A)')).toBe('SUM(A:A)')
    expect(formuleDepuisExcel('SUM(A:A)')).toBe('SOMME(A:A)')
  })
  it('dernière valeur affichée avec avertissement, jamais 0 ni erreur', () => {
    const classeur: Classeur = {
      feuilles: [{
        nom: 'Feuille1',
        cellules: {
          A2: { v: 100 }, A3: { v: 200 },
          B1: { v: 12345, f: 'SOMME(A:A)', f_excel: 'SUM(A:A)' },
          B2: { f: 'B1*2' },
        },
      }],
      feuilleActive: 0,
    }
    const r = calculer(classeur)
    expect(r.get('Feuille1!B1')?.valeur).toBe(12345)
    expect(r.get('Feuille1!B1')?.erreur).toBeUndefined()
    expect(r.get('Feuille1!B1')?.avertissement).toContain('A:A')
    expect(r.get('Feuille1!B2')?.valeur).toBe(24690)
    expect(classeur.feuilles[0]!.cellules['B1']?.f_excel).toBe('SUM(A:A)')
  })
  it('sans dernière valeur : vide averti, pas 0', () => {
    const r = evaluerFormule('SOMME(A:A)', { A2: 100 })
    expect(r.valeur).toBeNull()
    expect(r.avertissement).toContain('conservée')
  })
})

describe('relecture 18-2 B', () => {
  const devis = (cellules: Record<string, any>): Classeur =>
    ({ feuilles: [{ nom: 'F', cellules }], feuilleActive: 0 })
  const base = {
    A2: { v: 'b' }, B2: { v: 2 }, C2: { v: 100 }, D2: { f: 'B2*C2' },
    A3: { v: 'a' }, B3: { v: 3 }, C3: { v: 500 }, D3: { f: 'B3*C3', f_excel: 'B3*C3' },
    D4: { f: 'SOMME(D2:D3)' }, D5: { f: 'D4*0,18' }, D6: { f: 'D4+D5' },
  }
  const val = (c: Classeur, ref: string) => calculer(c).get('F!' + ref)?.valeur
  it('tri d’un devis avec Total HT, TVA et TTC en bas', () => {
    const c = devis(base)
    const t = { ...c, feuilles: [trierLignes(c.feuilles[0]!, 1, true, 2, c)] }
    expect([val(t, 'A2'), val(t, 'D2'), val(t, 'D3'), val(t, 'D6')]).toEqual(['a', 1500, 200, 2006])
  })
  it('déplacer une ligne : chaque total suit, plage à cheval refusée', () => {
    const t = echangerAxe(devis(base), 'ligne', 2, 3)
    expect([val(t, 'A2'), val(t, 'D2'), val(t, 'D3'), val(t, 'D6')]).toEqual(['a', 1500, 200, 2006])
    expect(t.feuilles[0]!.cellules.D2!.f_excel).toBeUndefined()
    expect(() => echangerAxe(devis(base), 'ligne', 3, 4)).toThrow(/refusé/)
    expect(val(echangerAxe(devis(base), 'colonne', 2, 3), 'D6')).toBe(2006)
  })
  it('385.000 = 385 000 ; téléphone et IMEI restent du texte', () => {
    expect(analyserSaisie('385.000').v).toBe(385000)
    expect(analyserSaisie('0.125').v).toBe(0.125)
    for (const t of ['0748023566', '+2250748023566', '3512345678901234'])
      expect(analyserSaisie(t).v).toBe(t)
  })
})

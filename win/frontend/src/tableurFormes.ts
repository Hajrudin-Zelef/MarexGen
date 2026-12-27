// Galerie de formes du Tableur. Chaque forme porte son nom du format Excel
// (prst) et se dessine dans un carré 100 × 100, étiré à sa taille : la même
// image sert au menu, à la feuille, à l'impression et au PDF.
export interface Forme {
  id: string; prst: string; nom: string
  d: string /* contour */; detail?: string /* traits intérieurs, sans fond */; ouvert?: boolean /* jamais de fond */
}
type P = [number, number]
const n = (v: number) => String(Math.round(v * 100) / 100)
const poly = (...v: number[]): string => {
  const pts: string[] = []
  for (let i = 0; i < v.length; i += 2) pts.push(`${n(v[i]!)} ${n(v[i + 1]!)}`)
  return `M${pts.join('L')}Z`
}
const ell = (cx: number, cy: number, rx: number, ry: number): string =>
  `M${n(cx - rx)} ${n(cy)}A${rx} ${ry} 0 1 1 ${n(cx + rx)} ${n(cy)}A${rx} ${ry} 0 1 1 ${n(cx - rx)} ${n(cy)}Z`
/** Points répartis sur un cercle, étirés pour toucher les quatre bords. */
const tour = (nb: number, rayon: (i: number) => number, depart = -90): string => {
  const pts: P[] = Array.from({ length: nb }, (_, i) => {
    const a = ((depart + (360 * i) / nb) * Math.PI) / 180
    return [rayon(i) * Math.cos(a), rayon(i) * Math.sin(a)]
  })
  const [xs, ys] = [pts.map((p) => p[0]), pts.map((p) => p[1])]
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
  return poly(...pts.flatMap(([x, y]) => [((x - x0) / (x1 - x0)) * 100, ((y - y0) / (y1 - y0)) * 100]))
}
const etoile = (branches: number, creux: number) => tour(branches * 2, (i) => (i % 2 ? creux : 1))
/** Même dessin, retourné ou tourné d'un quart de tour. */
const change = (d: string, f: (x: number, y: number) => P): string =>
  d.replace(/([ML])([\d.-]+) ([\d.-]+)/g, (_, c: string, x: string, y: string) => { const p = f(+x, +y); return `${c}${n(p[0])} ${n(p[1])}` })
const gauche = (d: string) => change(d, (x, y) => [100 - x, y])
const bas = (d: string) => change(d, (x, y) => [100 - y, x])
const haut = (d: string) => change(d, (x, y) => [y, 100 - x])

const DROITE = poly(0, 25, 50, 25, 50, 0, 100, 50, 50, 100, 50, 75, 0, 75)
const DEUX = poly(0, 50, 28, 0, 28, 25, 72, 25, 72, 0, 100, 50, 72, 100, 72, 75, 28, 75, 28, 100)
const LEGENDE = poly(0, 0, 65, 0, 65, 37, 80, 37, 80, 25, 100, 50, 80, 75, 80, 63, 65, 63, 65, 100, 0, 100)
const NUAGE = 'M10 38C4 24 18 10 33 14C40 2 56 2 62 10C74 0 92 10 89 28C102 36 103 56 90 64C92 80 76 90 65 82C58 98 38 98 34 85C20 92 6 82 11 68C-3 62 -3 44 10 38Z'
const ECLAT1 = poly(50, 27, 67, 0, 65, 25, 84, 21, 77, 37, 98, 41, 82, 52, 100, 65, 78, 66, 83, 85, 66, 73, 61, 97, 48, 76, 39, 100, 35, 71, 22, 85, 22, 65, 0, 68, 14, 53, 0, 41, 18, 37, 2, 11, 34, 29, 39, 10)
const ECLAT2 = poly(53, 20, 68, 0, 67, 20, 85, 13, 77, 27, 100, 30, 84, 41, 96, 52, 78, 53, 86, 70, 67, 61, 66, 80, 54, 67, 49, 88, 41, 71, 30, 100, 28, 76, 15, 83, 20, 68, 0, 62, 15, 55, 4, 40, 23, 40, 12, 20, 33, 30, 38, 11, 46, 28)
const RUBAN = poly(0, 12, 25, 12, 25, 0, 75, 0, 75, 12, 100, 12, 88, 56, 100, 100, 66, 100, 66, 88, 34, 88, 34, 100, 0, 100, 12, 56)
const RUBAN_BAS = change(RUBAN, (x, y) => [x, 100 - y])
const RUBAN_COURBE = 'M0 12Q12 18 25 20L25 6Q50 14 75 6L75 20Q88 18 100 12L88 52L100 88Q82 96 66 97L66 84Q50 88 34 84L34 97Q18 96 0 88L12 52Z'

const F = (prst: string, nom: string, d: string, detail?: string, id = prst): Forme => ({ id, prst, nom, d, detail })
const O = (prst: string, nom: string, d: string, id = prst): Forme => ({ id, prst, nom, d, ouvert: true })
export const GALERIE: Array<{ famille: string; formes: Forme[] }> = [
  { famille: 'Traits', formes: [
    O('line', 'Ligne', 'M0 50L100 50', 'ligne'), O('line', 'Flèche', 'M0 50L100 50', 'fleche'),
    O('line', 'Flèche double', 'M0 50L100 50', 'fleche-double'),
    O('bentConnector3', 'Trait coudé', 'M0 0L50 0L50 100L100 100', 'coude'),
    O('bentConnector3', 'Flèche coudée', 'M0 0L50 0L50 100L100 100', 'coude-fleche'),
    O('bentConnector3', 'Double flèche coudée', 'M0 0L50 0L50 100L100 100', 'coude-double'),
    O('curvedConnector3', 'Trait courbe', 'M0 0C50 0 50 25 50 50C50 75 50 100 100 100', 'courbe'),
    O('curvedConnector3', 'Flèche courbe', 'M0 0C50 0 50 25 50 50C50 75 50 100 100 100', 'courbe-fleche'),
    O('curvedConnector3', 'Double flèche courbe', 'M0 0C50 0 50 25 50 50C50 75 50 100 100 100', 'courbe-double'),
  ] },
  { famille: 'Rectangles', formes: [
    F('rect', 'Rectangle', poly(0, 0, 100, 0, 100, 100, 0, 100), undefined, 'rectangle'),
    F('roundRect', 'Rectangle arrondi', 'M17 0L83 0Q100 0 100 17L100 83Q100 100 83 100L17 100Q0 100 0 83L0 17Q0 0 17 0Z', undefined, 'rectangle-arrondi'),
    F('snip1Rect', 'Un coin coupé', poly(0, 0, 83, 0, 100, 17, 100, 100, 0, 100)),
    F('snip2SameRect', 'Deux coins coupés en haut', poly(17, 0, 83, 0, 100, 17, 100, 100, 0, 100, 0, 17)),
    F('snip2DiagRect', 'Deux coins coupés en diagonale', poly(0, 0, 83, 0, 100, 17, 100, 100, 17, 100, 0, 83)),
    F('snipRoundRect', 'Un coin arrondi, un coin coupé', 'M17 0L83 0L100 17L100 100L0 100L0 17Q0 0 17 0Z'),
    F('round1Rect', 'Un coin arrondi', 'M0 0L83 0Q100 0 100 17L100 100L0 100Z'),
    F('round2SameRect', 'Deux coins arrondis en haut', 'M17 0L83 0Q100 0 100 17L100 100L0 100L0 17Q0 0 17 0Z'),
    F('round2DiagRect', 'Deux coins arrondis en diagonale', 'M17 0L100 0L100 83Q100 100 83 100L0 100L0 17Q0 0 17 0Z'),
  ] },
  { famille: 'Formes de base', formes: [
    F('rect', 'Zone de texte', poly(0, 0, 100, 0, 100, 100, 0, 100), 'M30 32L70 32M50 32L50 70', 'zone-texte'),
    F('ellipse', 'Ellipse', ell(50, 50, 50, 50)), F('triangle', 'Triangle', poly(50, 0, 100, 100, 0, 100)),
    F('rtTriangle', 'Triangle rectangle', poly(0, 0, 100, 100, 0, 100)),
    F('parallelogram', 'Parallélogramme', poly(25, 0, 100, 0, 75, 100, 0, 100)),
    F('trapezoid', 'Trapèze', poly(25, 0, 75, 0, 100, 100, 0, 100)),
    F('diamond', 'Losange', poly(50, 0, 100, 50, 50, 100, 0, 50), undefined, 'losange'),
    F('pentagon', 'Pentagone', tour(5, () => 1)), F('hexagon', 'Hexagone', poly(25, 0, 75, 0, 100, 50, 75, 100, 25, 100, 0, 50)),
    F('heptagon', 'Heptagone', tour(7, () => 1)), F('octagon', 'Octogone', tour(8, () => 1, 22.5)),
    F('decagon', 'Décagone', tour(10, () => 1, 0)), F('dodecagon', 'Dodécagone', tour(12, () => 1, 15)),
    F('pie', 'Secteur', 'M100 50A50 50 0 1 1 50 0L50 50Z'), F('chord', 'Corde', 'M85.4 85.4A50 50 0 1 1 50 0Z'),
    F('teardrop', 'Goutte', 'M0 50A50 50 0 0 1 50 0L100 0L100 50A50 50 0 0 1 0 50Z'),
    F('frame', 'Cadre', poly(0, 0, 100, 0, 100, 100, 0, 100) + poly(12.5, 12.5, 12.5, 87.5, 87.5, 87.5, 87.5, 12.5)),
    F('halfFrame', 'Demi-cadre', poly(0, 0, 100, 0, 67, 33, 33, 33, 33, 67, 0, 100)),
    F('corner', 'Équerre', poly(0, 0, 50, 0, 50, 50, 100, 50, 100, 100, 0, 100)),
    F('diagStripe', 'Bande diagonale', poly(50, 0, 100, 0, 0, 100, 0, 50)),
    F('plus', 'Croix', poly(25, 0, 75, 0, 75, 25, 100, 25, 100, 75, 75, 75, 75, 100, 25, 100, 25, 75, 0, 75, 0, 25, 25, 25)),
    F('plaque', 'Plaque', 'M17 0L83 0A17 17 0 0 0 100 17L100 83A17 17 0 0 0 83 100L17 100A17 17 0 0 0 0 83L0 17A17 17 0 0 0 17 0Z'),
    F('can', 'Cylindre', 'M0 12A50 12 0 0 1 100 12L100 88A50 12 0 0 1 0 88Z', 'M0 12A50 12 0 0 0 100 12'),
    F('cube', 'Cube', poly(0, 25, 25, 0, 100, 0, 100, 75, 75, 100, 0, 100), 'M0 25L75 25L100 0M75 25L75 100'),
    F('bevel', 'Biseau', poly(0, 0, 100, 0, 100, 100, 0, 100), 'M12 12L88 12L88 88L12 88ZM0 0L12 12M100 0L88 12M100 100L88 88M0 100L12 88'),
    F('donut', 'Anneau', ell(50, 50, 50, 50) + ell(50, 50, 25, 25)),
    F('noSmoking', 'Interdit', ell(50, 50, 50, 50) + 'M34.7 21.9A32 32 0 0 1 78.1 65.3ZM21.9 34.7A32 32 0 0 0 65.3 78.1Z'),
    F('blockArc', 'Arc plein', 'M0 50A50 50 0 0 1 100 50L75 50A25 25 0 0 0 25 50Z'),
    F('foldedCorner', 'Coin plié', poly(0, 0, 100, 0, 100, 83, 83, 100, 0, 100), 'M83 100L86 86L100 83'),
    F('smileyFace', 'Visage souriant', ell(50, 50, 50, 50), ell(34, 36, 4, 4) + ell(66, 36, 4, 4) + 'M24 66Q50 92 76 66'),
    F('heart', 'Cœur', 'M50 25C71 -33 153 25 50 100C-53 25 29 -33 50 25Z'),
    F('lightningBolt', 'Éclair', poly(39, 0, 60, 28, 51, 32, 77, 56, 69, 60, 100, 100, 46, 69, 56, 64, 23, 45, 35, 39, 0, 18)),
    F('sun', 'Soleil', ell(50, 50, 25, 25) + Array.from({ length: 8 }, (_, i) => {
      const a = (i * Math.PI) / 4, p = (r: number, t: number): P => [50 + r * Math.cos(a + t), 50 + r * Math.sin(a + t)]
      return poly(...p(50, 0), ...p(33, 0.24), ...p(33, -0.24))
    }).join('')),
    F('moon', 'Lune', 'M100 0A100 50 0 0 0 100 100A60 57 0 0 1 100 0Z'), F('cloud', 'Nuage', NUAGE),
    O('arc', 'Arc', 'M50 0A50 50 0 0 1 100 50'),
    O('bracketPair', 'Deux crochets', 'M17 0Q0 0 0 17L0 83Q0 100 17 100M83 0Q100 0 100 17L100 83Q100 100 83 100'),
    O('bracePair', 'Deux accolades', 'M17 0Q8 0 8 9L8 41Q8 50 0 50Q8 50 8 59L8 91Q8 100 17 100M83 0Q92 0 92 9L92 41Q92 50 100 50Q92 50 92 59L92 91Q92 100 83 100'),
    O('leftBracket', 'Crochet gauche', 'M100 0Q0 0 0 9L0 91Q0 100 100 100'), O('rightBracket', 'Crochet droit', 'M0 0Q100 0 100 9L100 91Q100 100 0 100'),
    O('leftBrace', 'Accolade gauche', 'M100 0Q50 0 50 9L50 41Q50 50 0 50Q50 50 50 59L50 91Q50 100 100 100'),
    O('rightBrace', 'Accolade droite', 'M0 0Q50 0 50 9L50 41Q50 50 100 50Q50 50 50 59L50 91Q50 100 0 100'),
  ] },
  { famille: 'Flèches pleines', formes: [
    F('rightArrow', 'Flèche droite', DROITE, undefined, 'fleche-droite'), F('leftArrow', 'Flèche gauche', gauche(DROITE), undefined, 'fleche-gauche'),
    F('upArrow', 'Flèche haut', haut(DROITE), undefined, 'fleche-haut'), F('downArrow', 'Flèche bas', bas(DROITE), undefined, 'fleche-bas'),
    F('leftRightArrow', 'Gauche et droite', DEUX), F('upDownArrow', 'Haut et bas', bas(DEUX)),
    F('quadArrow', 'Quatre directions', poly(50, 0, 72, 22, 61, 22, 61, 39, 78, 39, 78, 28, 100, 50, 78, 72, 78, 61, 61, 61, 61, 78, 72, 78, 50, 100, 28, 78, 39, 78, 39, 61, 22, 61, 22, 72, 0, 50, 22, 28, 22, 39, 39, 39, 39, 22, 28, 22)),
    F('leftRightUpArrow', 'Trois directions', poly(50, 0, 75, 25, 62, 25, 62, 62, 75, 62, 75, 50, 100, 75, 75, 100, 75, 88, 25, 88, 25, 100, 0, 75, 25, 50, 25, 62, 38, 62, 38, 25, 25, 25)),
    F('bentArrow', 'Flèche à angle', 'M0 100L0 56Q0 12 44 12L75 12L75 0L100 25L75 50L75 38L44 38Q25 38 25 56L25 100Z'),
    F('uturnArrow', 'Demi-tour', 'M0 100L0 44Q0 0 44 0Q88 0 88 44L88 50L100 50L75 75L50 50L62 50L62 44Q62 25 44 25Q25 25 25 44L25 100Z'),
    F('leftUpArrow', 'Gauche et haut', poly(0, 75, 25, 50, 25, 62, 62, 62, 62, 25, 50, 25, 75, 0, 100, 25, 88, 25, 88, 88, 25, 88, 25, 100)),
    F('bentUpArrow', 'Angle vers le haut', poly(0, 75, 62, 75, 62, 25, 50, 25, 75, 0, 100, 25, 88, 25, 88, 100, 0, 100)),
    F('curvedRightArrow', 'Courbe vers la droite', 'M100 0L100 25A75 38 0 0 0 28 62A75 38 0 0 0 75 87L75 75L100 88L75 100L75 97A100 45 0 0 1 0 50A100 45 0 0 1 100 0Z'),
    F('curvedLeftArrow', 'Courbe vers la gauche', 'M0 0L0 25A75 38 0 0 1 72 62A75 38 0 0 1 25 87L25 75L0 88L25 100L25 97A100 45 0 0 0 100 50A100 45 0 0 0 0 0Z'),
    F('curvedUpArrow', 'Courbe vers le haut', 'M0 0L25 0A38 75 0 0 0 62 72A38 75 0 0 0 87 25L75 25L88 0L100 25L97 25A45 100 0 0 1 50 100A45 100 0 0 1 0 0Z'),
    F('curvedDownArrow', 'Courbe vers le bas', 'M0 100L25 100A38 75 0 0 1 62 28A38 75 0 0 1 87 75L75 75L88 100L100 75L97 75A45 100 0 0 0 50 0A45 100 0 0 0 0 100Z'),
    F('stripedRightArrow', 'Flèche rayée', poly(16, 25, 50, 25, 50, 0, 100, 50, 50, 100, 50, 75, 16, 75) + poly(0, 25, 3, 25, 3, 75, 0, 75) + poly(6, 25, 13, 25, 13, 75, 6, 75)),
    F('notchedRightArrow', 'Flèche à encoche', poly(0, 25, 50, 25, 50, 0, 100, 50, 50, 100, 50, 75, 0, 75, 25, 50)),
    F('homePlate', 'Pentagone fléché', poly(0, 0, 50, 0, 100, 50, 50, 100, 0, 100)), F('chevron', 'Chevron', poly(0, 0, 50, 0, 100, 50, 50, 100, 0, 100, 50, 50)),
    F('rightArrowCallout', 'Cadre et flèche droite', LEGENDE), F('downArrowCallout', 'Cadre et flèche bas', bas(LEGENDE)),
    F('leftArrowCallout', 'Cadre et flèche gauche', gauche(LEGENDE)), F('upArrowCallout', 'Cadre et flèche haut', haut(LEGENDE)),
    F('leftRightArrowCallout', 'Cadre et deux flèches', poly(26, 0, 74, 0, 74, 38, 82, 38, 82, 25, 100, 50, 82, 75, 82, 62, 74, 62, 74, 100, 26, 100, 26, 62, 18, 62, 18, 75, 0, 50, 18, 25, 18, 38, 26, 38)),
    F('quadArrowCallout', 'Cadre et quatre flèches', poly(50, 0, 68, 18, 59, 18, 59, 26, 74, 26, 74, 41, 82, 41, 82, 32, 100, 50, 82, 68, 82, 59, 74, 59, 74, 74, 59, 74, 59, 82, 68, 82, 50, 100, 32, 82, 41, 82, 41, 74, 26, 74, 26, 59, 18, 59, 18, 68, 0, 50, 18, 32, 18, 41, 26, 41, 26, 26, 41, 26, 41, 18, 32, 18)),
    F('circularArrow', 'Flèche circulaire', 'M6 50A44 44 0 0 1 90 32L99 32L88 50L70 38L77 36A31 31 0 0 0 19 50Z'),
  ] },
  { famille: 'Équations', formes: [
    F('mathPlus', 'Plus', poly(38, 13, 62, 13, 62, 38, 87, 38, 87, 62, 62, 62, 62, 87, 38, 87, 38, 62, 13, 62, 13, 38, 38, 38)),
    F('mathMinus', 'Moins', poly(13, 38, 87, 38, 87, 62, 13, 62)),
    F('mathMultiply', 'Multiplier', poly(16, 32, 32, 16, 50, 33, 68, 16, 84, 32, 67, 50, 84, 68, 68, 84, 50, 67, 32, 84, 16, 68, 33, 50)),
    F('mathDivide', 'Diviser', poly(13, 38, 87, 38, 87, 62, 13, 62) + ell(50, 18, 12, 12) + ell(50, 82, 12, 12)),
    F('mathEqual', 'Égal', poly(13, 21, 87, 21, 87, 44, 13, 44) + poly(13, 56, 87, 56, 87, 79, 13, 79)),
    F('mathNotEqual', 'Différent', poly(13, 21, 55, 21, 63, 0, 85, 8, 80, 21, 87, 21, 87, 44, 72, 44, 67, 56, 87, 56, 87, 79, 59, 79, 51, 100, 29, 92, 34, 79, 13, 79, 13, 56, 42, 56, 47, 44, 13, 44)),
  ] },
  { famille: 'Organigrammes', formes: [
    F('flowChartProcess', 'Action', poly(0, 0, 100, 0, 100, 100, 0, 100)),
    F('flowChartAlternateProcess', 'Autre action', 'M17 0L83 0Q100 0 100 17L100 83Q100 100 83 100L17 100Q0 100 0 83L0 17Q0 0 17 0Z'),
    F('flowChartDecision', 'Décision', poly(50, 0, 100, 50, 50, 100, 0, 50)),
    F('flowChartInputOutput', 'Données', poly(20, 0, 100, 0, 80, 100, 0, 100)),
    F('flowChartPredefinedProcess', 'Sous-programme', poly(0, 0, 100, 0, 100, 100, 0, 100), 'M12.5 0L12.5 100M87.5 0L87.5 100'),
    F('flowChartInternalStorage', 'Mémoire interne', poly(0, 0, 100, 0, 100, 100, 0, 100), 'M12.5 0L12.5 100M0 12.5L100 12.5'),
    F('flowChartDocument', 'Document', 'M0 0L100 0L100 80C50 80 50 111 0 93Z'),
    F('flowChartMultidocument', 'Plusieurs documents', 'M14 0L100 0L100 76L93 77L93 84L86 85C43 85 43 111 0 95L0 17L7 17L7 8L14 8Z', 'M7 17L86 17L86 85M14 8L93 8L93 77'),
    F('flowChartTerminator', 'Début ou fin', 'M16 0L84 0C105 0 105 100 84 100L16 100C-5 100 -5 0 16 0Z'),
    F('flowChartPreparation', 'Préparation', poly(20, 0, 80, 0, 100, 50, 80, 100, 20, 100, 0, 50)),
    F('flowChartManualInput', 'Saisie à la main', poly(0, 20, 100, 0, 100, 100, 0, 100)),
    F('flowChartManualOperation', 'Travail à la main', poly(0, 0, 100, 0, 80, 100, 20, 100)),
    F('flowChartConnector', 'Renvoi', ell(50, 50, 50, 50)), F('flowChartOffpageConnector', 'Renvoi autre page', poly(0, 0, 100, 0, 100, 80, 50, 100, 0, 80)),
    F('flowChartPunchedCard', 'Carte', poly(20, 0, 100, 0, 100, 100, 0, 100, 0, 20)),
    F('flowChartPunchedTape', 'Bande', 'M0 10C0 23 50 23 50 10C50 -3 100 -3 100 10L100 90C100 77 50 77 50 90C50 103 0 103 0 90Z'),
    F('flowChartSummingJunction', 'Jonction', ell(50, 50, 50, 50), 'M14.6 14.6L85.4 85.4M85.4 14.6L14.6 85.4'),
    F('flowChartOr', 'Ou', ell(50, 50, 50, 50), 'M50 0L50 100M0 50L100 50'),
    F('flowChartCollate', 'Assembler', poly(0, 0, 100, 0, 50, 50, 100, 100, 0, 100, 50, 50)),
    F('flowChartSort', 'Trier', poly(50, 0, 100, 50, 50, 100, 0, 50), 'M0 50L100 50'),
    F('flowChartExtract', 'Extraire', poly(50, 0, 100, 100, 0, 100)), F('flowChartMerge', 'Fusionner', poly(0, 0, 100, 0, 50, 100)),
    F('flowChartOnlineStorage', 'Données stockées', 'M17 0L100 0C78 0 78 100 100 100L17 100C-6 100 -6 0 17 0Z'),
    F('flowChartDelay', 'Attente', 'M0 0L50 0A50 50 0 0 1 50 100L0 100Z'),
    F('flowChartMagneticTape', 'Bande magnétique', 'M50 100A50 50 0 1 1 85.4 85.4L100 85.4L100 100Z'),
    F('flowChartMagneticDisk', 'Base de données', 'M0 17A50 17 0 0 1 100 17L100 83A50 17 0 0 1 0 83Z', 'M0 17A50 17 0 0 0 100 17'),
    F('flowChartMagneticDrum', 'Accès direct', 'M17 0L83 0A17 50 0 0 1 83 100L17 100A17 50 0 0 1 17 0Z', 'M83 0A17 50 0 0 0 83 100'),
    F('flowChartDisplay', 'Affichage', 'M0 50L17 0L83 0A17 50 0 0 1 83 100L17 100Z'),
  ] },
  { famille: 'Étoiles et bannières', formes: [
    F('irregularSeal1', 'Explosion 1', ECLAT1), F('irregularSeal2', 'Explosion 2', ECLAT2),
    F('star4', 'Étoile à 4 branches', etoile(4, 0.27)), F('star5', 'Étoile à 5 branches', etoile(5, 0.382)),
    F('star6', 'Étoile à 6 branches', etoile(6, 0.577)), F('star7', 'Étoile à 7 branches', etoile(7, 0.69)),
    F('star8', 'Étoile à 8 branches', etoile(8, 0.75)), F('star10', 'Étoile à 10 branches', etoile(10, 0.85)),
    F('star12', 'Étoile à 12 branches', etoile(12, 0.75)), F('star16', 'Étoile à 16 branches', etoile(16, 0.75)),
    F('star24', 'Étoile à 24 branches', etoile(24, 0.75)), F('star32', 'Étoile à 32 branches', etoile(32, 0.75)),
    F('ribbon2', 'Ruban vers le haut', RUBAN, 'M25 12L25 76L34 88M75 12L75 76L66 88M25 76L34 76L34 88M75 76L66 76L66 88'),
    F('ribbon', 'Ruban vers le bas', RUBAN_BAS, 'M25 88L25 24L34 12M75 88L75 24L66 12M25 24L34 24L34 12M75 24L66 24L66 12'),
    F('ellipseRibbon2', 'Ruban courbe vers le haut', change(RUBAN_COURBE, (x, y) => [x, y])),
    F('ellipseRibbon', 'Ruban courbe vers le bas', 'M0 88Q12 82 25 80L25 94Q50 86 75 94L75 80Q88 82 100 88L88 48L100 12Q82 4 66 3L66 16Q50 12 34 16L34 3Q18 4 0 12L12 48Z'),
    F('verticalScroll', 'Parchemin vertical', 'M12 88L12 6Q12 0 19 0L94 0Q100 0 100 6Q100 12 94 12L88 12L88 94Q88 100 81 100L6 100Q0 100 0 94Q0 88 6 88Z', 'M19 0Q25 0 25 6Q25 12 19 12L94 12M6 88Q12 88 12 94Q12 100 6 100'),
    F('horizontalScroll', 'Parchemin horizontal', 'M0 19Q0 12 6 12L88 12L88 6Q88 0 94 0Q100 0 100 6L100 81Q100 88 94 88L12 88L12 94Q12 100 6 100Q0 100 0 94Z', 'M0 19Q0 25 6 25Q12 25 12 19L12 88M88 12Q100 12 100 6'),
    F('wave', 'Vague', 'M0 12C33 -30 67 55 100 12L100 88C67 130 33 45 0 88Z'),
    F('doubleWave', 'Double vague', 'M0 6C17 -15 33 28 50 6C67 -15 83 28 100 6L100 94C83 115 67 72 50 94C33 115 17 72 0 94Z'),
  ] },
  { famille: 'Bulles et légendes', formes: [
    F('wedgeRectCallout', 'Bulle rectangulaire', poly(0, 0, 100, 0, 100, 100, 42, 100, 29, 112, 17, 100, 0, 100)),
    F('wedgeRoundRectCallout', 'Bulle arrondie', 'M17 0L83 0Q100 0 100 17L100 83Q100 100 83 100L42 100L29 112L17 100Q0 100 0 83L0 17Q0 0 17 0Z', undefined, 'bulle'),
    F('wedgeEllipseCallout', 'Bulle ovale', 'M24 93A50 50 0 1 1 42 99L29 112Z'),
    F('cloudCallout', 'Bulle de pensée', NUAGE + ell(31, 100, 6, 6) + ell(28, 111, 3, 3)),
    F('borderCallout1', 'Légende encadrée', poly(0, 0, 100, 0, 100, 100, 0, 100), 'M-8 19L-38 112'),
    F('accentCallout1', 'Légende à barre', poly(0, 0, 100, 0, 100, 100, 0, 100), 'M-8 0L-8 100M-8 19L-38 112'),
  ] },
]
const PAR_ID = new Map(GALERIE.flatMap((g) => g.formes).map((f) => [f.id, f]))
export const formeDe = (id?: string): Forme => PAR_ID.get(id ?? '') ?? PAR_ID.get('rectangle')!
export const accepteTexte = (id?: string): boolean => !formeDe(id).ouvert
export const estTrait = (id?: string): boolean => /^(line|bentConnector3|curvedConnector3)$/.test(formeDe(id).prst)
/** Bouts en flèche : [au début, à la fin]. */
export const pointes = (id?: string): [boolean, boolean] =>
  [/-double$|^fleche-double$/.test(id ?? ''), /^fleche$|^fleche-double$|^(coude|courbe)-/.test(id ?? '')]

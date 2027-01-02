// Lot 19-57 : icône du type de produit d'une fiche, quand il n'y a pas
// de photo. Fonction pure sur le titre, traits SVG dessinés ici (grille
// 24, épaisseur 1,6, currentColor), dans l'esprit des TRACES de
// Parametres.tsx. Aucune bibliothèque d'icônes.

export type TypeProduit =
  | 'onduleur' | 'batterie' | 'solaire' | 'groupe' | 'ordinateur'
  | 'ecran' | 'imprimante' | 'toner' | 'scanner' | 'reseau' | 'camera'
  | 'telephone' | 'serveur' | 'stockage' | 'cable' | 'climatiseur'
  | 'carton'

// Mots reconnus, sans accent, singulier ou pluriel. Le premier mot du
// titre qui désigne un type gagne : « toner pour imprimante » est un
// toner, « batterie pour onduleur » une batterie, « onduleur avec
// batterie » un onduleur. Dans le doute, le carton.
const MOTS: Array<[TypeProduit, string[]]> = [
  ['onduleur', ['onduleur', 'ups']],
  ['batterie', ['batterie', 'battery', 'accumulateur']],
  ['solaire', ['solaire', 'photovoltaique']],
  ['groupe', ['groupe electrogene', 'generateur', 'groupe']],
  ['ordinateur', ['ordinateur', 'pc', 'laptop', 'notebook', 'desktop',
    'macbook', 'chromebook', 'unite centrale', 'workstation',
    'station de travail']],
  ['ecran', ['ecran', 'moniteur', 'display']],
  ['imprimante', ['imprimante', 'printer', 'multifonction', 'copieur',
    'photocopieur']],
  ['toner', ['toner', 'cartouche', 'encre', 'tambour']],
  ['scanner', ['scanner', 'numeriseur']],
  ['reseau', ['routeur', 'switch', 'commutateur', 'modem', 'firewall',
    'pare feu', 'point d acces', 'access point', 'wifi', 'reseau',
    'antenne', 'repeteur']],
  ['camera', ['camera', 'videosurveillance', 'cctv']],
  ['telephone', ['telephone', 'smartphone', 'iphone', 'gsm']],
  ['serveur', ['serveur', 'server']],
  ['stockage', ['disque dur', 'disque', 'ssd', 'hdd', 'nvme', 'nas',
    'cle usb', 'carte memoire', 'stockage']],
  ['cable', ['cable', 'cordon', 'rallonge']],
  ['climatiseur', ['climatiseur', 'climatisation', 'clim', 'split']],
]

function sansAccent(texte: string): string {
  return texte
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
}

export function typeProduit(titre: string): TypeProduit {
  const propre = ` ${sansAccent(String(titre ?? ''))} `
  let meilleur: TypeProduit = 'carton'
  let place = Infinity
  let longueur = 0
  for (const [type, mots] of MOTS) {
    for (const mot of mots) {
      // Singulier ou pluriel : « onduleurs », « câbles », « écrans ».
      const trouve = new RegExp(` ${mot}(?:s|x)? `).exec(propre)
      if (!trouve) continue
      if (trouve.index < place ||
          (trouve.index === place && mot.length > longueur)) {
        meilleur = type
        place = trouve.index
        longueur = mot.length
      }
    }
  }
  return meilleur
}

// Traits sur grille 24 (un seul chemin par icône, comme TRACES).
export const TRACES_PRODUIT: Record<TypeProduit, string> = {
  onduleur: 'M4 6h16v12H4zM7 12c1.7-3.2 3.3-3.2 5 0s3.3 3.2 5 0',
  batterie: 'M3 8.5h15v7H3zM21 11v2M11.5 9.8 8.8 12.6h2.9l-2.2 2.6',
  solaire: 'M4 5h16v10H4zM4 10h16M9.3 5v10M14.7 5v10M12 15v3.5M8 21l4-2.5L16 21',
  groupe: 'M3 9.5h18V18H3zM8 9.5V6.5h8v3M8.3 13.8a2.4 2.4 0 1 0 0 .1M14 12h4.5M14 15.5h4.5M6.5 21v-3M17.5 21v-3',
  ordinateur: 'M6 4.5h12V14H6zM4 18.5h16l-1.6-4.5H5.6z',
  ecran: 'M3 4.5h18V16H3zM12 16v3.5M8 21h8',
  imprimante: 'M7 8V3.5h10V8M4 11.5A1.5 1.5 0 0 1 5.5 10h13A1.5 1.5 0 0 1 20 11.5V16h-3M4 16h3M7 14h10v6.5H7zM9.5 17.5h5',
  toner: 'M9 9V6h6v3M4 9h16v7.5H4zM4 12.8h16M8 19.5h.1M16 19.5h.1',
  scanner: 'M6.5 15 9 4.5h10L16.5 15M3.5 15h17v4.5h-17zM17.5 17.2h.1',
  reseau: 'M12 3.2a2.3 2.3 0 1 0 0 4.6 2.3 2.3 0 0 0 0-4.6M5 16.2a2.3 2.3 0 1 0 0 4.6 2.3 2.3 0 0 0 0-4.6M19 16.2a2.3 2.3 0 1 0 0 4.6 2.3 2.3 0 0 0 0-4.6M12 7.8v4.2M12 12l-5.6 3.6M12 12l5.6 3.6',
  camera: 'M3 8h18v11H3zM8 8l1.6-2.6h4.8L16 8M12 10a3.6 3.6 0 1 0 0 7.2 3.6 3.6 0 0 0 0-7.2',
  telephone: 'M8 3h8v18H8zM11 18h2',
  serveur: 'M4 4h16v6.5H4zM4 13.5h16V20H4zM7 7.2h.1M7 16.7h.1M11 7.2h6M11 16.7h6',
  stockage: 'M12 3.2c3.9 0 7 1.3 7 2.8s-3.1 2.8-7 2.8-7-1.3-7-2.8 3.1-2.8 7-2.8M5 6v12c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8V6M5 12c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8',
  cable: 'M7 3v5M11 3v5M5.5 8h7v3a3.5 3.5 0 0 1-7 0zM9 14.5V17c0 2.8 6 2.2 6 5',
  climatiseur: 'M3 5h18v7.5H3zM6 9.8h12M7.5 15.5c0 1.8-1 2.3-1 4M12 15.5v4M16.5 15.5c0 1.8 1 2.3 1 4',
  carton: 'M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8',
}

// Petites icônes de ton (statuts) et d'état de preuve, même esprit.
export const TRACES_TON: Record<'vert' | 'orange' | 'rouge' | 'bleu', string> = {
  vert: 'M5 12.5l4.5 4.5L19 7.5',
  orange: 'M12 4.5 20.5 19h-17zM12 10.5V14M12 16.8h.1',
  rouge: 'M6.5 6.5l11 11M17.5 6.5l-11 11',
  bleu: 'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16M12 11v5M12 8h.1',
}

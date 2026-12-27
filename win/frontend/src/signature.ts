// Lot 18-2 F : logique pure de la page Signature et cachet — fond blanc
// rendu transparent (curseur), cadre de recadrage, taille réduite,
// largeur en millimètres bornée. Le dessin et l'import vivent dans
// SignatureCachet.tsx ; le PNG final est revérifié et réécrit propre
// par documents.py avant d'être gardé dans les données.

export type GenreSignature = 'signature' | 'cachet'

export const LARGEUR_MM_MIN = 20
export const LARGEUR_MM_MAX = 90

export function bornerLargeurMm(valeur: number, defaut: number): number {
  if (!Number.isFinite(valeur)) return defaut
  return Math.max(LARGEUR_MM_MIN, Math.min(LARGEUR_MM_MAX, Math.round(valeur)))
}

/** Taille réduite en gardant les proportions (jamais agrandie). */
export function tailleReduite(
  largeur: number,
  hauteur: number,
  max: number,
): { largeur: number; hauteur: number } {
  const ratio = Math.min(1, max / Math.max(largeur, hauteur, 1))
  return {
    largeur: Math.max(1, Math.round(largeur * ratio)),
    hauteur: Math.max(1, Math.round(hauteur * ratio)),
  }
}

/**
 * Fond blanc → transparent, en place sur les pixels RGBA d'une toile.
 * force 0 : rien ne change. force 100 : même le blanc cassé d'une photo
 * devient transparent. La couleur de l'encre (bleue, noire, ou celle du
 * cachet) est gardée : on retire la part de blanc mélangée au pixel
 * (déprémultiplication), on ne repeint rien.
 */
export function fondBlancTransparent(
  pixels: Uint8ClampedArray,
  force: number,
): void {
  const f = Math.max(0, Math.min(100, force))
  if (f === 0) return
  // Seuil de blanc : 255 (seul le blanc pur part) → 175 (blanc cassé).
  const seuil = 255 - f * 0.8
  for (let i = 0; i + 3 < pixels.length; i += 4) {
    const r = pixels[i] as number
    const g = pixels[i + 1] as number
    const b = pixels[i + 2] as number
    const a = pixels[i + 3] as number
    if (a === 0) continue
    const m = Math.min(r, g, b)
    if (m >= seuil) {
      pixels[i + 3] = 0
      continue
    }
    // Part d'encre dans le pixel : 1 = encre pure, 0 = blanc du seuil.
    const encre = (seuil - m) / seuil
    const alpha = Math.max(0.02, encre)
    pixels[i] = Math.max(0, Math.min(255, (r - (1 - alpha) * 255) / alpha))
    pixels[i + 1] = Math.max(0, Math.min(255, (g - (1 - alpha) * 255) / alpha))
    pixels[i + 2] = Math.max(0, Math.min(255, (b - (1 - alpha) * 255) / alpha))
    pixels[i + 3] = Math.round(a * encre)
  }
}

export interface Cadre {
  /** Fractions 0..1 de l'image affichée. */
  x: number
  y: number
  largeur: number
  hauteur: number
}

export const CADRE_PLEIN: Cadre = { x: 0, y: 0, largeur: 1, hauteur: 1 }

/** Cadre ramené dans l'image, taille minimale 5 %. */
export function bornerCadre(cadre: Cadre): Cadre {
  const largeur = Math.max(0.05, Math.min(1, cadre.largeur))
  const hauteur = Math.max(0.05, Math.min(1, cadre.hauteur))
  return {
    largeur,
    hauteur,
    x: Math.max(0, Math.min(1 - largeur, cadre.x)),
    y: Math.max(0, Math.min(1 - hauteur, cadre.y)),
  }
}

/** Cadre en fractions → rectangle en pixels de l'image d'origine. */
export function cadrePixels(
  cadre: Cadre,
  largeurImage: number,
  hauteurImage: number,
): { x: number; y: number; largeur: number; hauteur: number } {
  const c = bornerCadre(cadre)
  return {
    x: Math.round(c.x * largeurImage),
    y: Math.round(c.y * hauteurImage),
    largeur: Math.max(1, Math.round(c.largeur * largeurImage)),
    hauteur: Math.max(1, Math.round(c.hauteur * hauteurImage)),
  }
}

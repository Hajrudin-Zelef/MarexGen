// @vitest-environment node
/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

// Lot 14f : contraste du texte sur le halo AU POINT LE PLUS FORT
// (color-mix(in srgb, var(--accent) var(--halo-alpha), var(--fond-page))),
// pas seulement sur le fond uni : 7 palettes × 2 thèmes, texte secondaire
// compris. cwd = win/frontend.
const theme = readFileSync('src/theme.css', 'utf8')
const chat = readFileSync('src/chat.css', 'utf8')
const menus = readFileSync('src/menus.css', 'utf8')
const PALETTES = ['bleu', 'violet', 'vert', 'vert_pur', 'bleu_ocean', 'jaune_or', 'rouge']

function bloc(selecteur: string): Record<string, string> {
  const i = theme.indexOf(selecteur + ' {')
  if (i < 0) throw new Error(`bloc CSS absent : ${selecteur}`)
  const fin = theme.indexOf('\n}', i)
  const vars: Record<string, string> = {}
  for (const m of theme.slice(i, fin).matchAll(/--([a-z0-9-]+):\s*([^;]+);/g)) {
    vars[m[1] as string] = (m[2] as string).trim()
  }
  return vars
}

function resoudre(ctx: Record<string, string>, valeur: string): string {
  let v = valeur
  for (let i = 0; i < 8 && v.startsWith('var('); i++) {
    const nom = v.slice(4, -1).trim().replace(/^--/, '')
    const suite = ctx[nom]
    if (suite === undefined) throw new Error(`variable CSS absente : ${nom}`)
    v = suite
  }
  return v
}

function rgb(hex: string): [number, number, number] {
  const h = hex.replace('#', '')
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)]
}

function lum(hex: string): number {
  const [r, g, b] = rgb(hex).map((c) => {
    const x = c / 255
    return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4
  }) as [number, number, number]
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contraste(a: string, b: string): number {
  const la = lum(a)
  const lb = lum(b)
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05)
}

function melange(accent: string, fond: string, alpha: number): string {
  const [r1, g1, b1] = rgb(accent)
  const [r2, g2, b2] = rgb(fond)
  const c = (x: number, y: number) => Math.round(x * alpha + y * (1 - alpha))
  return '#' + [c(r1, r2), c(g1, g2), c(b1, b2)].map((n) => n.toString(16).padStart(2, '0')).join('')
}

const base = bloc(':root')
const sombre = { ...base, ...bloc("[data-theme='sombre']") }

describe('lot 14f : contraste sur le halo (7 palettes × 2 thèmes)', () => {
  it('texte et texte secondaire ≥ 4,5:1 sur le halo au point le plus fort', () => {
    const echecs: string[] = []
    for (const palette of PALETTES) {
      const ctxClair = { ...base, ...bloc(`[data-palette='${palette}']`) }
      const ctxSombre = { ...sombre, ...bloc(`[data-theme='sombre'][data-palette='${palette}']`) }
      for (const [nom, ctx] of [['clair', ctxClair], ['sombre', ctxSombre]] as const) {
        const fond = resoudre(ctx, ctx['fond-page'] as string)
        const accent = resoudre(ctx, ctx['accent'] as string)
        const alpha = parseFloat(resoudre(ctx, ctx['halo-alpha'] as string).replace('%', '')) / 100
        const halo = melange(accent, fond, alpha)
        for (const cle of ['texte', 'texte-secondaire']) {
          const ratio = contraste(resoudre(ctx, ctx[cle] as string), halo)
          if (ratio < 4.5) echecs.push(`${palette}/${nom} --${cle} ${ratio.toFixed(2)}`)
        }
      }
    }
    expect(echecs).toEqual([])
  })

  it('halo CSS : radial-gradient fixe, color-mix(var(--accent)), sans blur', () => {
    expect(chat).toContain('color-mix(in srgb, var(--accent) var(--halo-force), transparent)')
    expect(chat).toMatch(/\.zone-chat \{\s*--halo-force: var\(--halo-alpha\);\s*background: radial-gradient/)
    expect(chat).not.toMatch(/backdrop-filter|filter:\s*blur/)
  })

  it('fonds : #0b0b0f en sombre, blanc en clair ; variables de barre définies', () => {
    expect(resoudre(sombre, sombre['fond-page'] as string)).toBe('#0b0b0f')
    expect(resoudre(base, base['fond-page'] as string)).toBe('#ffffff')
    for (const cle of ['barre-fond', 'barre-bordure', 'barre-ombre', 'halo-alpha']) {
      expect(base[cle]).toBeTruthy()
      expect(sombre[cle]).toBeTruthy()
    }
  })

  it('le halo ne change pas la position des enfants (panneaux et Paramètres sont en absolute)', () => {
    expect(chat).not.toMatch(/\.zone-chat > \* \{[^}]*position/)
  })
})

describe('lot 14g : couleurs des modes Plan (jaune), Build (bleu), Auto (vert)', () => {
  it('3 variables en clair et en sombre, indépendantes de la palette, contraste ≥ 3:1', () => {
    for (const cle of ['perm-plan', 'perm-build', 'perm-auto']) {
      expect(base[cle]).toBeTruthy()
      expect(sombre[cle]).toBeTruthy()
    }
    // Les blocs de palette ne les redéfinissent pas (indépendantes).
    for (const palette of PALETTES) {
      const blocClair = bloc(`[data-palette='${palette}']`)
      const blocSombre = bloc(`[data-theme='sombre'][data-palette='${palette}']`)
      for (const cle of ['perm-plan', 'perm-build', 'perm-auto']) {
        expect(blocClair[cle]).toBeUndefined()
        expect(blocSombre[cle]).toBeUndefined()
      }
    }
    const echecs: string[] = []
    for (const [nom, ctx] of [['clair', base], ['sombre', sombre]] as const) {
      const barre = resoudre(ctx, ctx['barre-fond'] as string)
      for (const cle of ['perm-plan', 'perm-build', 'perm-auto']) {
        const couleur = resoudre(ctx, ctx[cle] as string)
        const fond = melange(couleur, barre, 0.1) // fond léger 10 % du bouton
        const ratio = contraste(couleur, fond)
        if (ratio < 3) echecs.push(`${nom} --${cle} ${ratio.toFixed(2)}`)
      }
    }
    expect(echecs).toEqual([])
  })

  it('CSS du bouclier : icône, bordure et fond léger de chaque mode sur sa variable', () => {
    const modes: Array<[string, string]> = [
      ['lecture', 'perm-plan'],
      ['ecriture', 'perm-build'],
      ['auto', 'perm-auto'],
    ]
    for (const [classe, cle] of modes) {
      const i = menus.indexOf(`.bouton-permission.${classe}`)
      expect(i).toBeGreaterThan(-1)
      const rule = menus.slice(i, menus.indexOf('}', i))
      expect(rule).toContain(`color: var(--${cle})`)
      expect(rule).toContain(`border-color: var(--${cle})`)
      expect(rule).toContain(`color-mix(in srgb, var(--${cle}) 10%, transparent)`)
    }
  })
})

// @vitest-environment node
/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

// Lot 14f : contraste du texte sur le halo AU POINT LE PLUS FORT
// (color-mix(in srgb, var(--accent) var(--halo-alpha), var(--fond-page))),
// pas seulement sur le fond uni : 8 palettes × 2 thèmes, texte secondaire
// compris. cwd = win/frontend.
const theme = readFileSync('src/theme.css', 'utf8')
const chat = readFileSync('src/chat.css', 'utf8')
const menus = readFileSync('src/menus.css', 'utf8')
const PALETTES = ['bleu', 'violet', 'vert', 'vert_pur', 'vert_sauge', 'bleu_ocean', 'jaune_or', 'rouge']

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

describe('lot 14f : contraste sur le halo (8 palettes × 2 thèmes)', () => {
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

describe('lot 16A B3 : rôles du texte de réponse (8 palettes × 2 thèmes)', () => {
  const ROLES_TEXTE = ['role-texte', 'role-titre', 'role-sous-titre', 'role-gras', 'role-lien']

  it('chaque rôle texte ≥ 4,5:1 sur le fond et le halo de conversation', () => {
    const echecs: string[] = []
    for (const palette of PALETTES) {
      const ctxClair = { ...base, ...bloc(`[data-palette='${palette}']`) }
      const ctxSombre = { ...sombre, ...bloc(`[data-theme='sombre'][data-palette='${palette}']`) }
      for (const [nom, ctx] of [['clair', ctxClair], ['sombre', ctxSombre]] as const) {
        const fond = resoudre(ctx, ctx['fond-page'] as string)
        const accent = resoudre(ctx, ctx['accent'] as string)
        // En conversation le halo vaut alpha/3 (chat.css .en-conversation).
        const alpha = parseFloat(resoudre(ctx, ctx['halo-alpha'] as string).replace('%', '')) / 100 / 3
        const halo = melange(accent, fond, alpha)
        for (const cle of ROLES_TEXTE) {
          const couleur = resoudre(ctx, ctx[cle] as string)
          for (const [surface, fondSurface] of [['fond', fond], ['halo', halo]] as const) {
            const ratio = contraste(couleur, fondSurface)
            if (ratio < 4.5) echecs.push(`${palette}/${nom} --${cle} sur ${surface} ${ratio.toFixed(2)}`)
          }
        }
        const codeInline = contraste(
          resoudre(ctx, ctx['role-code-inline'] as string),
          resoudre(ctx, ctx['role-code-inline-fond'] as string),
        )
        if (codeInline < 4.5) echecs.push(`${palette}/${nom} --role-code-inline ${codeInline.toFixed(2)}`)
        // Les rôles non-texte existent partout (puces exclues du contraste).
        for (const cle of ['role-puce', 'role-citation', 'role-tableau-ligne',
                           'role-bloc-fond', 'role-bloc-bord']) {
          if (!ctx[cle]) echecs.push(`${palette}/${nom} --${cle} absent`)
        }
      }
    }
    expect(echecs).toEqual([])
  })

  it('référence palette bleue claire : valeurs exactes de la maquette', () => {
    const bleu = bloc("[data-palette='bleu']")
    expect(bleu['role-texte']).toBe('#3a3f48')
    expect(bleu['role-titre']).toBe('#1f3a68')
    expect(bleu['role-sous-titre']).toBe('#46618f')
    expect(bleu['role-gras']).toBe('#14161a')
    expect(bleu['role-code-inline']).toBe('#34507f')
    expect(bleu['role-code-inline-fond']).toBe('#f3f5f8')
    expect(bleu['role-puce']).toBe('#9fb0cc')
    expect(bleu['role-bloc-fond']).toBe('#fafbfc')
    expect(bleu['role-bloc-bord']).toBe('#eceef1')
  })

  it('CSS chat : interligne 1,75, titres sans trait, puces et citation en rôles', () => {
    expect(chat).toMatch(/\.bloc-assistant \{\s*color: var\(--role-texte\);\s*line-height: 1\.75;/)
    expect(chat).toContain('color: var(--role-titre)')
    expect(chat).toContain('.bloc-assistant li::marker { color: var(--role-puce); }')
    expect(chat).toContain('border-left: 2px solid var(--role-citation)')
    expect(chat).toContain('background: var(--role-bloc-fond)')
    // Repli réel : la règle vise le <pre> du bloc, plus le conteneur absent.
    expect(chat).toContain('.code-bloc pre.code-reduit')
    expect(chat).not.toContain('.code-pliable pre')
  })
})

describe('lot 16A B2 : thème de code maison (remplace github.css)', () => {
  it('valeurs exactes clair et sombre', () => {
    const clair: Record<string, string> = {
      'code-mot-cle': '#0000ff', 'code-controle': '#af00db', 'code-chaine': '#a31515',
      'code-commentaire': '#008000', 'code-nombre': '#098658', 'code-fonction': '#795e26',
      'code-type': '#267f99', 'code-variable': '#001080', 'code-cle-json': '#0451a5',
    }
    const sombreValeurs: Record<string, string> = {
      'code-mot-cle': '#569cd6', 'code-controle': '#c586c0', 'code-chaine': '#ce9178',
      'code-commentaire': '#6a9955', 'code-nombre': '#b5cea8', 'code-fonction': '#dcdcaa',
      'code-type': '#4ec9b0', 'code-variable': '#9cdcfe', 'code-cle-json': '#9cdcfe',
    }
    for (const [cle, valeur] of Object.entries(clair)) expect(base[cle]).toBe(valeur)
    for (const [cle, valeur] of Object.entries(sombreValeurs)) expect(sombre[cle]).toBe(valeur)
  })

  it('mapping hljs sur les variables, github.css plus importé', () => {
    for (const cle of ['code-mot-cle', 'code-controle', 'code-chaine', 'code-commentaire',
                       'code-nombre', 'code-fonction', 'code-type', 'code-variable',
                       'code-cle-json']) {
      expect(theme).toContain(`var(--${cle})`)
    }
    const chatTsx = readFileSync('src/Chat.tsx', 'utf8')
    expect(chatTsx).not.toContain('github.css')
  })
})

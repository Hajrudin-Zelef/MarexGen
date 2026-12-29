import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

// Les fichiers repris de Mon PC / du robot sont des copies byte pour byte
// des originaux de win/, rangées dans la même arborescence pour que leurs
// imports internes se résolvent sans modification. Ce test les compare
// un à un : ils ne doivent pas se séparer en silence.
const ici = dirname(fileURLToPath(import.meta.url))
const racine = join(ici, '..', '..', '..')

const PAIRES: Array<[string, string]> = [
  ['components/Robot.tsx', 'components/Robot.tsx'],
  ['components/robot.css', 'components/robot.css'],
  ['components/panneaux/monpc.css', 'components/panneaux/monpc.css'],
  ['components/panneaux/monpc-effets.css', 'components/panneaux/monpc-effets.css'],
  ['components/panneaux/monpc-effets.ts', 'components/panneaux/monpc-effets.ts'],
  ['components/panneaux/monpc-dessins.tsx', 'components/panneaux/monpc-dessins.tsx'],
  ['phrases-robot.ts', 'phrases-robot.ts'],
  ['assets/robot-corps.webp', 'assets/robot-corps.webp'],
  ['assets/robot-tete.webp', 'assets/robot-tete.webp'],
]

describe('fichiers repris identiques aux originaux de win/', () => {
  for (const [copie, original] of PAIRES) {
    it(copie, () => {
      const a = readFileSync(join(ici, 'repris', copie))
      const b = readFileSync(join(racine, 'win', 'frontend', 'src', original))
      expect(a.equals(b)).toBe(true)
    })
  }

  it('animations réduites coupées, pas de trait gauche sur les cartes', () => {
    const theme = readFileSync(join(ici, 'theme.css'), 'utf8')
    const outils = readFileSync(join(ici, 'outils.css'), 'utf8')
    expect(theme).toContain('prefers-reduced-motion')
    expect(outils).not.toMatch(/border-left/)
  })
})

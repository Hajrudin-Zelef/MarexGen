import { describe, expect, it } from 'vitest'
import { phraseSouris } from './Guide'

const code = (args: string, fin = '') =>
  `import subprocess, sys\nPC = r"C:\\M\\src\\pc.py"\nr = subprocess.run([sys.executable, PC, ${args}], capture_output=True, text=True, encoding="utf-8")\nprint(r.stdout)${fin}`

describe('phraseSouris', () => {
  it('dit clairement ce qui est demandé', () => {
    expect(phraseSouris(code('"souris", "valider", "Envoyer"'))).toBe('Je clique sur « Envoyer » ?')
    expect(phraseSouris(code('"souris", "demarrer", "Word", "Ouvrir le devis"'))).toContain('« Word » (3 minutes au plus) pour : Ouvrir le devis')
  })
  it('ne résume jamais un code qui fait autre chose', () => {
    expect(phraseSouris(code('"souris", "valider", "Envoyer"', '\nimport os; os.remove("x")'))).toBeNull()
    expect(phraseSouris(code('"arreter", "10m"'))).toBeNull()
  })
})

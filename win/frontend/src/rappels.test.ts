import { describe, expect, it } from 'vitest'
import { fusionnerRappels, heureRappel, lireRappels } from './rappels'

describe('rappels', () => {
  it('lit la liste du pont et ignore les entrées abîmées', () => {
    const liste = lireRappels([
      { id: 'a1', quand: '2026-12-23T15:00:00+00:00', texte: 'Appeler Awa', fait: false },
      { id: 'b2', quand: '2026-12-22T09:00:00+00:00', texte: 'Réunion', fait: true, manque: true },
      { id: '', texte: 'sans id' },
      null,
      'texte',
    ])
    expect(liste).toEqual([
      { id: 'a1', quand: '2026-12-23T15:00:00+00:00', texte: 'Appeler Awa', fait: false, manque: false },
      { id: 'b2', quand: '2026-12-22T09:00:00+00:00', texte: 'Réunion', fait: true, manque: true },
    ])
    expect(lireRappels(null)).toEqual([])
  })

  it("affiche l'heure telle qu'écrite, sans décalage de fuseau", () => {
    expect(heureRappel('2026-12-23T15:00:00+05:00')).toBe('mer. 23/12 à 15:00')
    expect(heureRappel('2026-12-27 08:05')).toBe('dim. 27/12 à 08:05')
    expect(heureRappel('demain')).toBe('demain')
  })

  it('fusionne sans doublon', () => {
    const a = lireRappels([{ id: 'x', quand: 'q', texte: 'A' }])
    const b = lireRappels([
      { id: 'x', quand: 'q', texte: 'A' },
      { id: 'y', quand: 'q', texte: 'B' },
    ])
    expect(fusionnerRappels(a, b).map((r) => r.id)).toEqual(['x', 'y'])
  })
})

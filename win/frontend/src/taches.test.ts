import { describe, expect, it } from 'vitest'
import { extrairePropositions, libelleMessageUtilisateur, lireTaches } from './taches'

describe('taches (lot 9)', () => {
  it('extrait les propositions, formes tolérées, sans doublon ni tâche déjà ouverte', () => {
    const texte = [
      'Voici ce que je vois.',
      'TÂCHE PROPOSÉE : Relancer le client Sotaserv',
      '- **Tâche proposée** : Envoyer la fiche Mediatec',
      'tache proposee: relancer le client sotaserv',
      'TÂCHE PROPOSÉE :   ',
      'Une TÂCHE PROPOSÉE : au milieu d’une phrase ne compte pas',
      'TÂCHE PROPOSÉE : Déjà là',
    ].join('\n')
    expect(extrairePropositions(texte, [{ id: '1', texte: 'déjà là', fait: false }])).toEqual([
      'Relancer le client Sotaserv',
      'Envoyer la fiche Mediatec',
    ])
  })

  it('3 propositions au plus', () => {
    const texte = ['a', 'b', 'c', 'd'].map((x) => `TÂCHE PROPOSÉE : ${x}`).join('\n')
    expect(extrairePropositions(texte)).toEqual(['a', 'b', 'c'])
  })

  it('lireTaches ignore les entrées malformées', () => {
    expect(lireTaches(null)).toEqual([])
    expect(lireTaches([{ id: 'a', texte: 'x', fait: 1 }, { id: 2, texte: 'y' }, 'z', null])).toEqual([
      { id: 'a', texte: 'x', fait: true, date: '' }, // lot 18-4 A : date facultative
    ])
  })
})

describe('résumé du matin rejoué', () => {
  it('le message interne s’affiche « Résumé du matin », le reste tel quel', () => {
    expect(libelleMessageUtilisateur('RÉSUMÉ DU MATIN — 22/12/2026 23:37.\nFais mon résumé…')).toBe('Résumé du matin')
    expect(libelleMessageUtilisateur('résumé du matin — demain ?')).toBe('résumé du matin — demain ?')
    expect(libelleMessageUtilisateur('Bonjour')).toBe('Bonjour')
  })
})

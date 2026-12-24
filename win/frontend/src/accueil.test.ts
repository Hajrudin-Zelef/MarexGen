import { describe, expect, it } from 'vitest'
import { RACCOURCIS_ACCUEIL, salutation } from './components/Accueil'

describe('lot 14f : salutation et raccourcis de l’accueil', () => {
  it('« Bonjour » de 5 h à 18 h, « Bonsoir » sinon ; prénom vide = sans prénom', () => {
    expect(salutation(4, 'Awa')).toBe('Bonsoir, Awa')
    expect(salutation(5, 'Awa')).toBe('Bonjour, Awa')
    expect(salutation(12, 'Awa')).toBe('Bonjour, Awa')
    expect(salutation(17, 'Awa')).toBe('Bonjour, Awa')
    expect(salutation(18, 'Awa')).toBe('Bonsoir, Awa')
    expect(salutation(23, 'Awa')).toBe('Bonsoir, Awa')
    expect(salutation(10, '')).toBe('Bonjour')
    expect(salutation(10, '   ')).toBe('Bonjour')
    expect(salutation(22, 'Awa')).toBe('Bonsoir, Awa')
  })

  it('libellés du brief ; textes insérés dans la barre (précision 6)', () => {
    expect(RACCOURCIS_ACCUEIL.map((r) => r.libelle)).toEqual([
      'Chercher dans mes documents',
      'Comparer des produits',
      'État de mon PC',
    ])
    expect(RACCOURCIS_ACCUEIL.map((r) => r.texte)).toEqual([
      'Cherche dans mes documents : ',
      'Compare ces produits : ',
      "Quel est l'état de mon PC ?",
    ])
  })
})

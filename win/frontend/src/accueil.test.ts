import { describe, expect, it } from 'vitest'
import { RACCOURCIS_ACCUEIL, salutation } from './components/Accueil'

describe('lot 14f : salutation et raccourcis de l’accueil', () => {
  it('« Bonjour » de 5 h à 18 h, « Bonsoir » sinon ; prénom vide = sans prénom', () => {
    expect(salutation(4, 'Koffi')).toBe('Bonsoir, Koffi')
    expect(salutation(5, 'Koffi')).toBe('Bonjour, Koffi')
    expect(salutation(12, 'Koffi')).toBe('Bonjour, Koffi')
    expect(salutation(17, 'Koffi')).toBe('Bonjour, Koffi')
    expect(salutation(18, 'Koffi')).toBe('Bonsoir, Koffi')
    expect(salutation(23, 'Koffi')).toBe('Bonsoir, Koffi')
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

// Tests du registre des commandes slash (lot 4) : parsing + métadonnées.
import { describe, expect, it } from 'vitest'
import { analyserSlash, COMMANDES_SLASH } from './slash'

describe('analyserSlash (parseur)', () => {
  it('texte normal → null (pas une commande)', () => {
    expect(analyserSlash('bonjour SAM')).toBeNull()
    expect(analyserSlash('')).toBeNull()
    expect(analyserSlash('(un slash / au milieu')).toBeNull()
  })

  it('/models → commande sans argument', () => {
    expect(analyserSlash('/models')).toEqual({ nom: 'models', args: [] })
  })

  it('nom insensible à la casse, argument conservé tel quel', () => {
    expect(analyserSlash('/Permission Lecture')).toEqual({ nom: 'permission', args: ['Lecture'] })
  })

  it('/memoriser capte tout le reste comme un seul argument', () => {
    expect(analyserSlash('/memoriser retenir : les chats')).toEqual({
      nom: 'memoriser',
      args: ['retenir : les chats'],
    })
  })

  it('aliases : /summarize → compact, /sortir → exit', () => {
    expect(analyserSlash('/summarize')?.nom).toBe('compact')
    expect(analyserSlash('/sortir')?.nom).toBe('exit')
  })

  it('// → message littéral (échappement)', () => {
    expect(analyserSlash('//models')).toEqual({ litteral: '/models' })
  })

  it('commande inconnue → marquée inconnue, jamais null', () => {
    const resultat = analyserSlash('/pirate')
    expect(resultat?.nom).toBe('pirate')
    expect(resultat?.inconnue).toBe(true)
  })
})

describe('COMMANDES_SLASH (registre)', () => {
  it('chaque commande a nom + description FR, aliases uniques', () => {
    const noms = new Set<string>()
    for (const commande of COMMANDES_SLASH) {
      expect(commande.nom).toMatch(/^[a-z]+$/)
      expect(commande.description.length).toBeGreaterThan(10)
      expect(noms.has(commande.nom)).toBe(false)
      noms.add(commande.nom)
      for (const alias of commande.alias ?? []) {
        expect(noms.has(alias)).toBe(false)
        noms.add(alias)
      }
    }
  })

  it('le lot 4 final est couvert, sans connect ni thinking', () => {
    const noms = COMMANDES_SLASH.map((c) => c.nom)
    for (const attendue of [
      'nouvelle', 'sessions', 'compact', 'exit', 'models', 'permission',
      'chat', 'agent', 'web', 'skills', 'theme', 'contexte', 'credit',
      'memoriser', 'memoire', 'oublier', 'help',
    ]) {
      expect(noms).toContain(attendue)
    }
    expect(noms).not.toContain('connect')
    expect(noms).not.toContain('thinking')
  })
})

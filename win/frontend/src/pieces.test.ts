import { describe, expect, it } from 'vitest'
import { ajouterFichiers, composerMessage } from './pieces'

describe('pièces jointes (lot 10)', () => {
  it('message seul : inchangé (espaces de bord retirés)', () => {
    expect(composerMessage('  bonjour  ', null, [])).toBe('bonjour')
  })

  it('texte copié en bloc délimité, retours à la ligne gardés, mention de la coupure', () => {
    const m = composerMessage('Explique cette erreur.', { texte: 'Traceback:\n  ligne 2\n', tronque: true }, [])
    expect(m).toBe(
      'Explique cette erreur.\n\n--- texte copié (coupé à 50 000 caractères) ---\nTraceback:\n  ligne 2\n--- fin du texte copié ---',
    )
  })

  it('fichiers joints par chemin (espaces conservés, dossier signalé), étiquettes sans chemin ignorées', () => {
    const m = composerMessage('Analyse', null, [
      { nom: 'devis été.pdf', taille: 5, chemin: 'C:\\Users\\SAV MEDIATEC\\devis été.pdf' },
      { nom: 'Docs', taille: 0, chemin: 'C:\\Docs', dossier: true },
      { nom: 'ancien.txt', taille: 3 },
    ])
    expect(m).toContain('- "C:\\Users\\SAV MEDIATEC\\devis été.pdf"\n- "C:\\Docs" (dossier)]')
    expect(m).not.toContain('ancien.txt')
    expect(m.startsWith('Analyse\n\n[Fichiers joints')).toBe(true)
  })

  it('ajouterFichiers évite les doublons de chemin', () => {
    const a = { nom: 'a', taille: 1, chemin: 'C:\\a' }
    expect(ajouterFichiers([a], [a, { nom: 'b', taille: 2, chemin: 'C:\\b' }]).map((f) => f.nom)).toEqual(['a', 'b'])
  })
})

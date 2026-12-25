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

import { estExecutable, extraireBlocFichiers, urlFichier } from './pieces'

describe('lot 14j-1 : bloc joint exact et types', () => {
  it('reconnaît exactement le bloc de composerMessage en fin de message', () => {
    const msg = composerMessage('Analyse', null, [
      { nom: 'devis été.pdf', taille: 5, chemin: 'C:\\Users\\SAV MEDIATEC\\devis été.pdf' },
      { nom: 'Docs', taille: 0, chemin: 'C:\\Docs', dossier: true },
    ])
    const ex = extraireBlocFichiers(msg)
    expect(ex).not.toBeNull()
    expect(ex?.texte).toBe('Analyse')
    expect(ex?.fichiers).toEqual([
      { nom: 'devis été.pdf', taille: 0, chemin: 'C:\\Users\\SAV MEDIATEC\\devis été.pdf', dossier: false },
      { nom: 'Docs', taille: 0, chemin: 'C:\\Docs', dossier: true },
    ])
  })

  it('laisse tel quel un texte ressemblant (pas exact, pas à la fin)', () => {
    expect(extraireBlocFichiers('Fichiers joints : C:\\a.txt')).toBeNull()
    expect(extraireBlocFichiers('x\n\n[Fichiers joints par l\'utilisateur — ouvre-les et lis-les avant de répondre ; si un fichier est illisible, dis-le au lieu d’inventer :\n- "C:\\a.txt"]\nfin')).toBeNull()
    expect(extraireBlocFichiers('x\n\n[Fichiers joints par l\'utilisateur — ouvre-les et lis-les avant de répondre ; si un fichier est illisible, dis-le au lieu d’inventer :\n- "C:\\a.txt"] ')).toBeNull()
    expect(extraireBlocFichiers('x\n\n[Fichiers joints par l\'utilisateur — ouvre-les et lis-les avant de répondre ; si un fichier est illisible, dis-le au lieu d’inventer :\n- pas une ligne valide]')).toBeNull()
  })

  it('exécutables normalisés (points/espaces finaux, casse) et URL encodée', () => {
    for (const nom of ['A.EXE.  ', 'x.PSM1', 'a.appref-ms', 'b.application', 'c.msc', 'd.chm', 'e.url', 'f.scf', 'g.inf', 'h.msix', 'i.appx']) {
      expect(estExecutable(nom), nom).toBe(true)
    }
    expect(estExecutable('facture.pdf')).toBe(false)
    expect(estExecutable('photo.jpg. ')).toBe(false)
    expect(urlFichier('abc 123')).toBe('/fichier/abc%20123')
  })
})

import { carteFichierDe, extraireCartesFichier } from './pieces'

describe('lot 14j-2 : carte fichier, barres obliques inverses', () => {
  it('répare le seul champ chemin si le JSON est invalide', () => {
    const brut = '{"type":"fichier","chemin":"C:\\Users\\SAV\\rapport.pdf"}'
    expect(() => JSON.parse(brut)).toThrow()
    expect(carteFichierDe(brut)).toEqual({ chemin: 'C:\\Users\\SAV\\rapport.pdf', nom: 'rapport.pdf', lire: false })
    expect(carteFichierDe('{"type":"fichier","chemin":"C:\\\\temp\\\\a.csv"}')).toEqual({
      chemin: 'C:\\temp\\a.csv', nom: 'a.csv', lire: false,
    })
    expect(carteFichierDe('{"type":"fiche","titre":"x"}')).toBeNull()
    expect(carteFichierDe('pas une carte')).toBeNull()
  })

  it('extrait les chemins des cartes d’une réponse, 10 au plus, dédoublonnés', () => {
    const texte = ':::carte {"type":"fichier","chemin":"C:\\a\\1.pdf"} :::\n' +
      ':::carte {"type":"fichier","chemin":"C:\\a\\1.pdf"} :::\n' +
      ':::carte {"type":"fichier","chemin":"C:\\\\a\\\\2.csv"} :::\n' +
      ':::carte {"type":"fiche","titre":"x"} :::'
    expect(extraireCartesFichier(texte)).toEqual(['C:\\a\\1.pdf', 'C:\\a\\2.csv'])
    const beaucoup = Array.from({ length: 14 }, (_, i) =>
      `:::carte {"type":"fichier","chemin":"C:\\\\t\\\\f${i}.txt"} :::`).join('\n')
    expect(extraireCartesFichier(beaucoup)).toHaveLength(10)
  })
})

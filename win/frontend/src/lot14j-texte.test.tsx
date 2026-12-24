import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import Apercu, { ApercuTexte } from './components/Apercu'
import { PieceFichier } from './components/FichierCarte'
import { composerMessage, extraireBlocFichiers } from './pieces'
import { app } from './wails'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('lot 14j-1 : aperçu texte long et coloration', () => {
  it('1 Mo : seules les lignes visibles sont montées (numéros de ligne)', () => {
    const lignes = Array.from({ length: 50000 }, (_, i) => `ligne ${i} ${'x'.repeat(15)}`)
    const texte = lignes.join('\n')
    expect(texte.length).toBeGreaterThan(1_000_000)
    render(<ApercuTexte texte={texte} nom="gros.txt" />)
    const montees = document.querySelectorAll('.apercu-ligne')
    expect(montees.length).toBeLessThan(120)
    expect(document.querySelector('.apercu-ligne-numero')?.textContent).toBe('1')
    expect(document.body.textContent).not.toContain('ligne 49999')
  })

  it('coloration pour un petit fichier de code, coupée au-delà de 200 Ko', () => {
    const { unmount } = render(<ApercuTexte texte={'def bonjour():\n    return 1'} nom="a.py" />)
    expect(document.querySelector('.hljs-keyword')).toBeTruthy()
    unmount()
    const grosCode = Array.from({ length: 12000 }, (_, i) => `def f${i}():\n    return ${i}`).join('\n')
    expect(grosCode.length).toBeGreaterThan(200_000)
    render(<ApercuTexte texte={grosCode} nom="gros.py" />)
    expect(document.querySelector('.hljs-keyword')).toBeNull()
  })
})

describe('lot 14j-1 : corrections de l’aperçu et du bloc joint', () => {
  const rien = () => undefined
  it('fichiers envoyés sans texte : bloc reconnu après le nettoyage du pont', () => {
    const msg = composerMessage('', null, [{ nom: 'a.png', taille: 1, chemin: 'C:\\a.png' }]).trim()
    expect(extraireBlocFichiers(msg)).toEqual({ texte: '', fichiers: [{ nom: 'a.png', taille: 0, chemin: 'C:\\a.png', dossier: false }] })
  })

  it('l’aperçu s’ouvre sur l’image cliquée, sans bouton Copier', async () => {
    const images = [1, 2, 3].map((n) => ({ id: `i${n}`, nom: `${n}.png`, taille: 1 }))
    vi.spyOn(app, 'ApercuFichier').mockImplementation(async (id) => ({ id, nom: `${id}.png`, taille: 1, type: 'image' }))
    render(<Apercu fichier={images[2]!} images={images} surFermer={rien} surOuvrirAvec={rien} surAfficherDossier={rien} />)
    await screen.findByText('3 / 3')
    expect(document.querySelector('img.apercu-image')?.getAttribute('src')).toBe('/fichier/i3')
    expect(screen.queryByRole('button', { name: 'Copier' })).toBeNull()
  })

  it('téléchargement refusé : la raison est affichée', async () => {
    vi.spyOn(app, 'ApercuFichier').mockResolvedValue({ id: 'a', nom: 'a.txt', taille: 1, type: 'texte', texte: 'x' })
    vi.spyOn(app, 'TelechargerFichier').mockResolvedValue({ erreur: 'disque plein' })
    render(<Apercu fichier={{ id: 'a', nom: 'a.txt', taille: 1 }} surFermer={rien} surOuvrirAvec={rien} surAfficherDossier={rien} />)
    await screen.findByText('x')
    fireEvent.click(screen.getByRole('button', { name: 'Télécharger' }))
    expect(await screen.findByText('disque plein')).toBeTruthy()
  })

  it('dossier joint : carte Dossier, jamais « introuvable »', () => {
    render(<PieceFichier fichier={{ nom: 'photos.png', taille: 0, chemin: 'C:\\photos.png', dossier: true }} variante="message" />)
    expect(screen.getByText('DOSSIER')).toBeTruthy()
    expect(document.body.textContent).not.toContain('introuvable')
  })
})

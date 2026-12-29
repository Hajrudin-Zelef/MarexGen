// Lot 19-1 : Paramètres > « Préparer un autre PC » — clé collée à la
// main (jamais préremplie, effacée après création), code affiché une
// fois, recherche web optionnelle.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'

vi.mock('./wails', () => ({
  app: { ActivationPreparer: vi.fn() },
}))

import { app } from './wails'
import { PreparerAutrePC } from './components/panneaux/ParametresFournisseurs'

const preparer = vi.mocked(app.ActivationPreparer)

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

function remplir(champ: string, valeur: string): void {
  fireEvent.change(screen.getByLabelText(champ), { target: { value: valeur } })
}

describe('Préparer un autre PC', () => {
  it('champs vides au départ, textes de limite présents', () => {
    render(<PreparerAutrePC />)

    expect(screen.getByRole('heading', { name: 'Préparer un autre PC' })).toBeTruthy()
    expect((screen.getByLabelText('Nom de la personne') as HTMLInputElement).value).toBe('')
    expect((screen.getByLabelText('Clé à donner') as HTMLInputElement).value).toBe('')
    expect((screen.getByLabelText('Clé de recherche web (optionnel)') as HTMLInputElement).value).toBe('')
    expect(screen.getByText(/Crée une clé séparée pour cette personne, avec une limite de dépense/)).toBeTruthy()
    expect(screen.getByText(/limite de dépense qui te protège/)).toBeTruthy()
    const fournisseurs = screen.getByLabelText('Fournisseur') as HTMLSelectElement
    expect([...fournisseurs.options].map((o) => o.value)).toEqual([
      'deepseek', 'openrouter', 'opencode', 'freeai', 'freellmapi',
    ])
    const moteurs = screen.getByLabelText('Recherche web (optionnel)') as HTMLSelectElement
    expect([...moteurs.options].map((o) => o.value)).toEqual([
      '', 'nws', 'tavily', 'exa', 'brave', 'you', 'parallel', 'oxylabs', 'searxng', 'jina',
    ])
  })

  it('crée sans recherche : code + fichier affichés, clé effacée', async () => {
    preparer.mockResolvedValue({ code: 'ABCD1234EFGH', fichier: 'Activation-test.marexgen' })
    render(<PreparerAutrePC />)

    remplir('Nom de la personne', 'Test')
    remplir('Clé à donner', 'sk-a-donner')
    fireEvent.click(screen.getByRole('button', { name: 'Créer' }))

    // Lot 19-2 : sans clé de recherche, confirmation d'abord.
    expect(await screen.findByText(
      'Sans cette clé, SAM ne pourra pas chercher sur internet. Continuer ?')).toBeTruthy()
    expect(preparer).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Continuer sans clé' }))

    await waitFor(() =>
      expect(preparer).toHaveBeenCalledWith('Test', 'deepseek', 'sk-a-donner', '', '', '', ''))
    expect(await screen.findByText('ABCD1234EFGH')).toBeTruthy()
    expect(screen.getByText(/Activation-test\.marexgen/)).toBeTruthy()
    expect(screen.getByText('Donne le code autrement que le fichier.')).toBeTruthy()
    expect((screen.getByLabelText('Clé à donner') as HTMLInputElement).value).toBe('')
  })

  it('crée avec moteur et clé de recherche, les deux clés effacées', async () => {
    preparer.mockResolvedValue({ code: 'WXYZ9876KLMN', fichier: 'Activation-test.marexgen' })
    render(<PreparerAutrePC />)

    remplir('Nom de la personne', 'Test')
    fireEvent.change(screen.getByLabelText('Fournisseur'), { target: { value: 'openrouter' } })
    remplir('Clé à donner', 'sk-a-donner')
    fireEvent.change(screen.getByLabelText('Recherche web (optionnel)'), { target: { value: 'tavily' } })
    remplir('Clé de recherche web (optionnel)', 'tvly-test')
    fireEvent.click(screen.getByRole('button', { name: 'Créer' }))

    await waitFor(() =>
      expect(preparer).toHaveBeenCalledWith('Test', 'openrouter', 'sk-a-donner', 'tavily', 'tvly-test', '', ''))
    expect(await screen.findByText('WXYZ9876KLMN')).toBeTruthy()
    expect((screen.getByLabelText('Clé à donner') as HTMLInputElement).value).toBe('')
    expect((screen.getByLabelText('Clé de recherche web (optionnel)') as HTMLInputElement).value).toBe('')
  })

  it('refuse sans nom, sans clé, ou recherche à moitié remplie', async () => {
    render(<PreparerAutrePC />)

    fireEvent.click(screen.getByRole('button', { name: 'Créer' }))
    expect((await screen.findByRole('alert')).textContent).toContain('nom de la personne')

    remplir('Nom de la personne', 'Test')
    fireEvent.click(screen.getByRole('button', { name: 'Créer' }))
    expect((await screen.findByRole('alert')).textContent).toContain('Colle la clé')

    remplir('Clé à donner', 'sk-a-donner')
    fireEvent.change(screen.getByLabelText('Recherche web (optionnel)'), { target: { value: 'exa' } })
    fireEvent.click(screen.getByRole('button', { name: 'Créer' }))
    expect((await screen.findByRole('alert')).textContent).toContain('Recherche web')
    expect(preparer).not.toHaveBeenCalled()
  })

  it('erreur du pont affichée, aucun code montré', async () => {
    preparer.mockResolvedValue({ erreur: 'Dossier introuvable.' })
    render(<PreparerAutrePC />)

    remplir('Nom de la personne', 'Test')
    remplir('Clé à donner', 'sk-a-donner')
    fireEvent.click(screen.getByRole('button', { name: 'Créer' }))
    // Lot 19-2 : confirmation sans clé de recherche, puis création.
    fireEvent.click(await screen.findByRole('button', { name: 'Continuer sans clé' }))

    expect((await screen.findByRole('alert')).textContent).toContain('Dossier introuvable')
    expect(screen.queryByText(/Donne le code/)).toBeNull()
  })
})

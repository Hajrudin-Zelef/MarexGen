import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import PremierLancement from './PremierLancement'
import { app } from './wails'

vi.mock('./wails', () => ({
  app: { CreerCoffre: vi.fn(), Authentifier: vi.fn() },
}))

const creerCoffre = vi.mocked(app.CreerCoffre)
const authentifier = vi.mocked(app.Authentifier)

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

function remplir(champ: string, valeur: string): void {
  fireEvent.change(screen.getByLabelText(champ), { target: { value: valeur } })
}

function formulaireValide(): void {
  remplir('Mot de passe du coffre', 'secret-coffre')
  remplir('Confirmer le mot de passe', 'secret-coffre')
  remplir('Mot de passe de l’application', 'secret-app')
  remplir('Clé DeepSeek (directe)', 'sk-test')
}

describe('PremierLancement', () => {
  it('affiche le formulaire de création (mots de passe + 3 volets clés)', () => {
    render(<PremierLancement onReussite={() => {}} />)

    expect(screen.getByLabelText('Mot de passe du coffre')).toBeTruthy()
    expect(screen.getByLabelText('Confirmer le mot de passe')).toBeTruthy()
    expect(screen.getByLabelText('Mot de passe de l’application')).toBeTruthy()
    expect(screen.getByLabelText('Clé OpenRouter')).toBeTruthy()
    expect(screen.getByLabelText('Clé DeepSeek (directe)')).toBeTruthy()
    expect(screen.getByLabelText('Clé OpenCode Go')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Créer mon coffre' })).toBeTruthy()
  })

  it('refuse sans appeler le pont quand les mots de passe sont vides', async () => {
    render(<PremierLancement onReussite={() => {}} />)

    fireEvent.click(screen.getByRole('button', { name: 'Créer mon coffre' }))

    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(creerCoffre).not.toHaveBeenCalled()
  })

  it('refuse quand la confirmation diffère', async () => {
    render(<PremierLancement onReussite={() => {}} />)

    remplir('Mot de passe du coffre', 'un')
    remplir('Confirmer le mot de passe', 'deux')
    remplir('Mot de passe de l’application', 'app')
    fireEvent.click(screen.getByRole('button', { name: 'Créer mon coffre' }))

    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(creerCoffre).not.toHaveBeenCalled()
  })

  it('refuse sans clé (le pont refuserait aussi)', async () => {
    render(<PremierLancement onReussite={() => {}} />)

    remplir('Mot de passe du coffre', 'secret-coffre')
    remplir('Confirmer le mot de passe', 'secret-coffre')
    remplir('Mot de passe de l’application', 'secret-app')
    fireEvent.click(screen.getByRole('button', { name: 'Créer mon coffre' }))

    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(creerCoffre).not.toHaveBeenCalled()
  })

  it('crée puis connecte : CreerCoffre, Authentifier, onReussite', async () => {
    creerCoffre.mockResolvedValue({ nom: 'ok' })
    authentifier.mockResolvedValue({ nom: 'auth_ok' })
    const onReussite = vi.fn()
    render(<PremierLancement onReussite={onReussite} />)

    formulaireValide()
    fireEvent.click(screen.getByRole('button', { name: 'Créer mon coffre' }))

    await waitFor(() => expect(creerCoffre).toHaveBeenCalledWith(
      'secret-coffre', 'secret-app',
      { openrouter_api_key: '', deepseek_api_key: 'sk-test', opencode_go_api_key: '' },
    ))
    await waitFor(() => expect(authentifier).toHaveBeenCalledWith('secret-coffre'))
    await waitFor(() => expect(onReussite).toHaveBeenCalledOnce())
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('affiche l’erreur du pont quand le coffre existe déjà (sans authentifier)', async () => {
    creerCoffre.mockResolvedValue({ nom: 'erreur', message: 'un coffre existe déjà' })
    const onReussite = vi.fn()
    render(<PremierLancement onReussite={onReussite} />)

    formulaireValide()
    fireEvent.click(screen.getByRole('button', { name: 'Créer mon coffre' }))

    const alerte = await screen.findByRole('alert')
    expect(alerte.textContent).toContain('un coffre existe déjà')
    expect(authentifier).not.toHaveBeenCalled()
    expect(onReussite).not.toHaveBeenCalled()
  })

  it('affiche une erreur si la connexion post-création échoue', async () => {
    creerCoffre.mockResolvedValue({ nom: 'ok' })
    authentifier.mockResolvedValue({ nom: 'auth_erreur', message: 'Aucune clé API' })
    const onReussite = vi.fn()
    render(<PremierLancement onReussite={onReussite} />)

    formulaireValide()
    fireEvent.click(screen.getByRole('button', { name: 'Créer mon coffre' }))

    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(onReussite).not.toHaveBeenCalled()
  })
})

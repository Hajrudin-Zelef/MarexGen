import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import App from './App'
import { app } from './wails'

vi.mock('./Chat', () => ({
  default: () => <div>Chat monté</div>,
}))
vi.mock('./Login', () => ({
  default: ({ onReussite }: { onReussite: () => void }) => (
    <button type="button" onClick={onReussite}>Se connecter</button>
  ),
}))
vi.mock('./PremierLancement', () => ({
  default: ({ onReussite }: { onReussite: () => void }) => (
    <button type="button" onClick={onReussite}>Créer mon coffre</button>
  ),
}))
vi.mock('./wails', () => ({
  app: { SessionRetenue: vi.fn(), CoffreExiste: vi.fn() },
  souscrire: vi.fn(),
  surDepotFichiers: vi.fn(() => () => undefined),
}))

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.resetAllMocks()
})

describe('reprise après actualisation (reste sur la page)', () => {
  it('sans marque et coffre configuré : écran Login', async () => {
    vi.mocked(app.CoffreExiste).mockResolvedValue(true)

    render(<App />)

    expect(await screen.findByRole('button', { name: 'Se connecter' })).toBeTruthy()
    expect(app.SessionRetenue).not.toHaveBeenCalled()
  })

  it('marque + session Go retenue : Chat direct, sans ressaisie', async () => {
    localStorage.setItem('marexgen:connecte', '1')
    vi.mocked(app.SessionRetenue).mockResolvedValue(true)

    render(<App />)

    expect(await screen.findByText('Chat monté')).toBeTruthy()
  })

  it('marque mais Go redémarré : retour Login (coffre présent)', async () => {
    localStorage.setItem('marexgen:connecte', '1')
    vi.mocked(app.SessionRetenue).mockResolvedValue(false)
    vi.mocked(app.CoffreExiste).mockResolvedValue(true)

    render(<App />)

    expect(await screen.findByRole('button', { name: 'Se connecter' })).toBeTruthy()
  })
})

describe('premier lancement (coffre absent → écran de création)', () => {
  it('sans marque et coffre configuré : écran Login', async () => {
    vi.mocked(app.CoffreExiste).mockResolvedValue(true)

    render(<App />)

    expect(await screen.findByRole('button', { name: 'Se connecter' })).toBeTruthy()
  })

  it('sans marque et coffre absent : écran de création', async () => {
    vi.mocked(app.CoffreExiste).mockResolvedValue(false)

    render(<App />)

    expect(await screen.findByRole('button', { name: 'Créer mon coffre' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Se connecter' })).toBeNull()
  })

  it('sans marque et pont injoignable : écran Login (erreur inline existante)', async () => {
    vi.mocked(app.CoffreExiste).mockRejectedValue(new Error('pont absent'))

    render(<App />)

    expect(await screen.findByRole('button', { name: 'Se connecter' })).toBeTruthy()
  })

  it('reprise : pas de requête coffre (le Chat suffit)', async () => {
    localStorage.setItem('marexgen:connecte', '1')
    vi.mocked(app.SessionRetenue).mockResolvedValue(true)

    render(<App />)

    expect(await screen.findByText('Chat monté')).toBeTruthy()
    expect(app.CoffreExiste).not.toHaveBeenCalled()
  })
})

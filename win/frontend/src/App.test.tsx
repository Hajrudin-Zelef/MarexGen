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
vi.mock('./wails', () => ({
  app: { SessionRetenue: vi.fn() },
  souscrire: vi.fn(),
}))

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.resetAllMocks()
})

describe('reprise après actualisation (reste sur la page)', () => {
  it('sans marque de connexion : écran Login', async () => {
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

  it('marque mais Go redémarré : retour Login', async () => {
    localStorage.setItem('marexgen:connecte', '1')
    vi.mocked(app.SessionRetenue).mockResolvedValue(false)

    render(<App />)

    expect(await screen.findByRole('button', { name: 'Se connecter' })).toBeTruthy()
  })
})

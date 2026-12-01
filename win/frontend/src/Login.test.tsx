import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import Login from './Login'
import { app } from './wails'

vi.mock('./wails', () => ({
  app: { Authentifier: vi.fn() },
}))

const authentifier = vi.mocked(app.Authentifier)

beforeEach(() => {
  authentifier.mockReset()
})

afterEach(() => {
  // Pas de globals Vitest → cleanup RTL à la main (sinon plusieurs renders
  // empilés dans document.body rendent getBy* ambigu).
  cleanup()
})

function remplirEtSoumettre(motDePasse: string): void {
  fireEvent.change(screen.getByLabelText('Mot de passe'), {
    target: { value: motDePasse },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
}

describe('Login', () => {
  it('affiche le logo, le titre, le sous-titre et le champ mot de passe', () => {
    render(<Login onReussite={() => {}} />)

    expect(screen.getByAltText('Logo MarexGen')).toBeTruthy()
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('MarexGen')
    expect(screen.getByText('Agent IA personnel')).toBeTruthy()
    expect(screen.getByLabelText('Mot de passe')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Se connecter' })).toBeTruthy()
  })

  it('affiche l’erreur du pont en ligne dans la carte quand le mot de passe est refusé', async () => {
    authentifier.mockResolvedValue({ nom: 'auth_erreur', message: 'Mot de passe refusé.' })
    const onReussite = vi.fn()
    render(<Login onReussite={onReussite} />)

    remplirEtSoumettre('faux')

    const alerte = await screen.findByRole('alert')
    expect(alerte.textContent).toContain('Mot de passe refusé.')
    // L’erreur est DANS la carte de connexion (spec §4.1), pas en bandeau externe.
    expect(alerte.closest('.carte-login')).toBeTruthy()
    expect(onReussite).not.toHaveBeenCalled()
  })

  it('affiche une erreur en ligne quand Authentifier rejette (pont absent)', async () => {
    authentifier.mockRejectedValue(new Error('runtime Wails indisponible'))
    const onReussite = vi.fn()
    render(<Login onReussite={onReussite} />)

    remplirEtSoumettre('peu-importe')

    const alerte = await screen.findByRole('alert')
    expect(alerte.textContent).toBeTruthy()
    expect(alerte.closest('.carte-login')).toBeTruthy()
    expect(onReussite).not.toHaveBeenCalled()
  })

  it('appelle onReussite une seule fois quand l’authentification réussit', async () => {
    authentifier.mockResolvedValue({ nom: 'auth_ok' })
    const onReussite = vi.fn()
    render(<Login onReussite={onReussite} />)

    remplirEtSoumettre('bon-mot-de-passe')

    await waitFor(() => expect(onReussite).toHaveBeenCalledOnce())
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('envoie bien le mot de passe saisi au binding Authentifier', async () => {
    authentifier.mockResolvedValue({ nom: 'auth_ok' })
    render(<Login onReussite={() => {}} />)

    remplirEtSoumettre('le-bon-mdp')

    await waitFor(() => expect(authentifier).toHaveBeenCalledWith('le-bon-mdp'))
  })
})

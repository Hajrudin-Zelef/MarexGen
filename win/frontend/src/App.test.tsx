import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import App from './App'
import { app, surDepotFichiers } from './wails'

// Props du dernier Chat monté : vérifie le témoin « reprise » (item accueil).
let propsChat: Record<string, unknown> | undefined
vi.mock('./Chat', () => ({
  default: (p: Record<string, unknown>) => {
    propsChat = p
    return <div>Chat monté</div>
  },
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
  app: { SessionRetenue: vi.fn(), CoffreExiste: vi.fn(), LicenceEtat: vi.fn(async () => ({
      etat: 'valable', message: '', type: 'vie', creation: '', fin: '',
      numero: '', identifiant: '', numero_pc: 'GD6K-H9MC-TM5B-D5ZA',
      jours_restants: 0, avertissement: '', vendeur: false,
      peut_travailler: true,
    })), LicenceActiver: vi.fn() },
  souscrire: vi.fn(),
  surDepotFichiers: vi.fn(() => () => undefined),
}))

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.resetAllMocks()
  propsChat = undefined
})

beforeEach(() => {
  vi.mocked(app.LicenceEtat).mockResolvedValue({
      etat: 'valable', message: '', type: 'vie', creation: '', fin: '',
      numero: '', identifiant: '', numero_pc: 'GD6K-H9MC-TM5B-D5ZA',
      jours_restants: 0, avertissement: '', vendeur: false,
      peut_travailler: true,
    })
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
    // Lot 19-1 : jamais de fenêtre blanche, préparation annoncée.
    expect(screen.getByText('Préparation de MarexGen…')).toBeTruthy()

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

describe('glisser-déposer : retour visible (correctif)', () => {
  function evenement(nom: string): Event {
    const e = new Event(nom, { bubbles: true, cancelable: true })
    Object.defineProperty(e, 'dataTransfer', { value: { types: ['Files'] } })
    return e
  }

  it('voile au survol ; fichier lâché sans chemin → avis ; chemin reçu → pas d’avis', async () => {
    let rappel: ((chemins: string[]) => void) | null = null
    vi.mocked(surDepotFichiers).mockImplementation((cb) => {
      rappel = cb
      return () => undefined
    })
    localStorage.setItem('marexgen:connecte', '1')
    vi.mocked(app.SessionRetenue).mockResolvedValue(true)
    render(<App />)
    await screen.findByText('Chat monté')
    vi.useFakeTimers()
    try {
      act(() => {
        window.dispatchEvent(evenement('dragover'))
      })
      expect(screen.getByText('Lâche ici pour joindre')).toBeTruthy()
      act(() => {
        window.dispatchEvent(evenement('drop'))
      })
      expect(screen.queryByText('Lâche ici pour joindre')).toBeNull()
      act(() => {
        rappel!(['C:\\a.pdf'])
        vi.advanceTimersByTime(5000)
      })
      expect(screen.queryByRole('alert')).toBeNull()
      act(() => {
        window.dispatchEvent(evenement('drop'))
        vi.advanceTimersByTime(5000)
      })
      expect(screen.getByRole('alert').textContent).toContain('Joindre des fichiers')
      fireEvent.click(screen.getByRole('button', { name: 'Fermer l’avis' }))
      expect(screen.queryByRole('alert')).toBeNull()
    } finally {
      vi.useRealTimers()
    }
  })
})

describe('image lâchée sans chemin (page web, capture)', () => {
  it('son contenu part au Chat au lieu d’un avis', async () => {
    localStorage.setItem('marexgen:connecte', '1')
    vi.mocked(app.SessionRetenue).mockResolvedValue(true)
    render(<App />)
    await screen.findByText('Chat monté')
    const image = new File(['abc'], 'photo.png', { type: 'image/png' })
    const e = new Event('drop', { bubbles: true, cancelable: true })
    Object.defineProperty(e, 'dataTransfer', { value: { types: ['Files'], files: [image] } })
    vi.useFakeTimers()
    try {
      act(() => {
        window.dispatchEvent(e)
        vi.advanceTimersByTime(5000)
      })
      expect(screen.queryByRole('alert')).toBeNull()
      expect(propsChat?.depot).toMatchObject({ chemins: [], contenus: [image] })
    } finally {
      vi.useRealTimers()
    }
  })
})

describe('accueil au démarrage (pas la dernière session)', () => {
  it('login frais : Chat reçoit reprise=false (on atterrit sur l’accueil)', async () => {
    vi.mocked(app.CoffreExiste).mockResolvedValue(true)

    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Se connecter' }))

    expect(await screen.findByText('Chat monté')).toBeTruthy()
    expect(propsChat).toMatchObject({ reprise: false })
  })

  it('reprise après actualisation : Chat reçoit reprise=true (session rouverte)', async () => {
    localStorage.setItem('marexgen:connecte', '1')
    vi.mocked(app.SessionRetenue).mockResolvedValue(true)

    render(<App />)

    expect(await screen.findByText('Chat monté')).toBeTruthy()
    expect(propsChat).toMatchObject({ reprise: true })
  })

  it('déconnexion puis reconnexion : reprise repasse à false', async () => {
    localStorage.setItem('marexgen:connecte', '1')
    vi.mocked(app.SessionRetenue).mockResolvedValue(true)
    vi.mocked(app.CoffreExiste).mockResolvedValue(true)

    render(<App />)
    await screen.findByText('Chat monté')
    const props = propsChat as unknown as { surDeconnexion: () => void }
    act(() => props.surDeconnexion())

    fireEvent.click(await screen.findByRole('button', { name: 'Se connecter' }))

    expect(await screen.findByText('Chat monté')).toBeTruthy()
    expect(propsChat).toMatchObject({ reprise: false })
  })
})

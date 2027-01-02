// Lot 16C « Présence de SAM » (partie écran) : bulle discrète sans
// vol de focus, départ automatique gelé au survol/focus, gestes
// (fermer, pas intéressé, pause), info avec/sans image, proverbe,
// une seule bulle à la fois, section Paramètres > Présence.
// Le contrat bindings est celui figé pour le lot (PresenceReglages,
// PresenceDefinirReglages, PresencePause, PresenceFermer,
// PresencePasInteresse, PresenceEtatSam, événement
// « presence:message »).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'

vi.mock('./wails', () => {
  const cache = new Map<string, ReturnType<typeof vi.fn>>()
  const app = new Proxy(
    {},
    {
      get: (_cible, prop) => {
        if (typeof prop !== 'string') return undefined
        if (!cache.has(prop)) cache.set(prop, vi.fn(async () => undefined))
        return cache.get(prop)
      },
    },
  )
  return { app, souscrire: vi.fn(), surDepotFichiers: vi.fn() }
})

import { app, souscrire } from './wails'
import PresenceBulle, { DUREE_BULLE_MS } from './components/PresenceBulle'
import ParametresPresence from './components/panneaux/ParametresPresence'
import { REGLAGES_PRESENCE_DEFAUT } from './presence'
import type { ReglagesPresence } from './presence'

const ecouteurs = new Map<string, (data: unknown) => void>()

function emettre(message: Record<string, unknown>): void {
  const cb = ecouteurs.get('presence:message')
  if (!cb) throw new Error('aucun abonné à presence:message')
  act(() => cb(message))
}

const ASTUCE = {
  id: 'astuce-1',
  sorte: 'astuce',
  titre: 'Astuce du jour',
  texte: 'Ctrl+K ouvre la recherche de sessions.',
}

beforeEach(() => {
  ecouteurs.clear()
  vi.clearAllMocks()
  vi.mocked(souscrire).mockImplementation((nom: string, cb: (data: unknown) => void) => {
    ecouteurs.set(nom, cb)
    return () => {
      ecouteurs.delete(nom)
    }
  })
  vi.mocked(app.PresenceReglages).mockResolvedValue({ ...REGLAGES_PRESENCE_DEFAUT })
  vi.mocked(app.PresenceDefinirReglages).mockImplementation(
    async (r: ReglagesPresence) => ({ ...r }),
  )
  vi.mocked(app.PresencePause).mockImplementation(async (mode: string) => ({
    ...REGLAGES_PRESENCE_DEFAUT,
    pauseJusqua:
      mode === 'reprendre' ? '' : new Date(Date.now() + 3_600_000).toISOString(),
  }))
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

describe('bulle de présence', () => {
  it('arrive sans voler le focus, annoncée en aria-live polite', () => {
    render(
      <>
        <input aria-label="Saisie" />
        <PresenceBulle />
      </>,
    )
    const saisie = screen.getByLabelText('Saisie')
    saisie.focus()
    emettre(ASTUCE)
    expect(screen.getByText('Astuce du jour')).toBeTruthy()
    expect(document.activeElement).toBe(saisie)
    const zone = screen.getByRole('status')
    expect(zone.getAttribute('aria-live')).toBe('polite')
    expect(zone.textContent).toContain('Ctrl+K')
  })

  it('fermer appelle PresenceFermer et fait partir la bulle', () => {
    render(<PresenceBulle />)
    emettre(ASTUCE)
    fireEvent.click(screen.getByRole('button', { name: 'Fermer ce message' }))
    expect(app.PresenceFermer).toHaveBeenCalledWith('astuce-1')
    expect(screen.queryByText('Astuce du jour')).toBeNull()
  })

  it('« Pas intéressé » appelle PresencePasInteresse', () => {
    render(<PresenceBulle />)
    emettre(ASTUCE)
    fireEvent.click(screen.getByRole('button', { name: 'Pas intéressé' }))
    expect(app.PresencePasInteresse).toHaveBeenCalledWith('astuce-1')
    expect(screen.queryByText('Astuce du jour')).toBeNull()
  })

  it('menu Pause : 1 heure et jusqu’à demain appellent PresencePause', () => {
    render(<PresenceBulle />)
    emettre(ASTUCE)
    fireEvent.click(screen.getByRole('button', { name: /Pause/ }))
    fireEvent.click(screen.getByRole('menuitem', { name: 'Pause 1 heure' }))
    expect(app.PresencePause).toHaveBeenCalledWith('1h')
    expect(screen.queryByText('Astuce du jour')).toBeNull()

    emettre({ ...ASTUCE, id: 'astuce-2' })
    fireEvent.click(screen.getByRole('button', { name: /Pause/ }))
    fireEvent.click(screen.getByRole('menuitem', { name: 'Pause jusqu’à demain' }))
    expect(app.PresencePause).toHaveBeenCalledWith('demain')
    expect(screen.queryByText('Astuce du jour')).toBeNull()
  })

  it('part seule après le délai, sans prévenir Go', () => {
    vi.useFakeTimers()
    render(<PresenceBulle />)
    emettre(ASTUCE)
    act(() => vi.advanceTimersByTime(DUREE_BULLE_MS - 1))
    expect(screen.getByText('Astuce du jour')).toBeTruthy()
    act(() => vi.advanceTimersByTime(1))
    expect(screen.queryByText('Astuce du jour')).toBeNull()
    expect(app.PresenceFermer).not.toHaveBeenCalled()
  })

  it('minuteur gelé au survol, repris ensuite sans repartir de zéro', () => {
    vi.useFakeTimers()
    const { container } = render(<PresenceBulle />)
    emettre(ASTUCE)
    act(() => vi.advanceTimersByTime(15_000))
    const bulle = container.querySelector('.presence-bulle')
    if (!bulle) throw new Error('bulle absente')
    fireEvent.mouseEnter(bulle)
    act(() => vi.advanceTimersByTime(120_000))
    expect(screen.getByText('Astuce du jour')).toBeTruthy()
    fireEvent.mouseLeave(bulle)
    // Il restait ~5 s : elle part peu après, pas 20 s plus tard.
    act(() => vi.advanceTimersByTime(6_000))
    expect(screen.queryByText('Astuce du jour')).toBeNull()
  })

  it('minuteur gelé quand le focus clavier est dans la bulle', () => {
    vi.useFakeTimers()
    render(<PresenceBulle />)
    emettre(ASTUCE)
    act(() => screen.getByRole('button', { name: 'Fermer ce message' }).focus())
    act(() => vi.advanceTimersByTime(120_000))
    expect(screen.getByText('Astuce du jour')).toBeTruthy()
    act(() => (document.activeElement as HTMLElement).blur())
    act(() => vi.advanceTimersByTime(DUREE_BULLE_MS))
    expect(screen.queryByText('Astuce du jour')).toBeNull()
  })

  it('Échap, focus dans la bulle, la ferme', () => {
    render(<PresenceBulle />)
    emettre(ASTUCE)
    const fermer = screen.getByRole('button', { name: 'Fermer ce message' })
    fermer.focus()
    fireEvent.keyDown(fermer, { key: 'Escape' })
    expect(app.PresenceFermer).toHaveBeenCalledWith('astuce-1')
    expect(screen.queryByText('Astuce du jour')).toBeNull()
  })

  it('une seule bulle à la fois : le nouveau message remplace l’ancien', () => {
    const { container } = render(<PresenceBulle />)
    emettre(ASTUCE)
    emettre({ id: 'bien-1', sorte: 'bien-etre', titre: 'Petite pause ?', texte: 'Lève-toi.' })
    expect(screen.queryByText('Astuce du jour')).toBeNull()
    expect(screen.getByText('Petite pause ?')).toBeTruthy()
    expect(container.querySelectorAll('.presence-bulle')).toHaveLength(1)
  })

  it('message illisible ou vide : aucune bulle', () => {
    render(<PresenceBulle />)
    emettre({})
    emettre({ sorte: 'astuce', titre: 'Sans id', texte: 'x' })
    emettre({ id: 'vide', sorte: 'astuce', titre: '', texte: '' })
    expect(screen.queryByRole('button', { name: 'Fermer ce message' })).toBeNull()
  })
})

describe('bulle info et proverbe', () => {
  it('info avec image et source : clic sur le titre ouvre le lien', () => {
    const { container } = render(<PresenceBulle />)
    emettre({
      id: 'info-1',
      sorte: 'info',
      titre: 'Un titre d’article',
      texte: 'Le résumé.',
      source: 'Le Journal',
      image: 'https://exemple.test/photo.jpg',
      sujet: 'tech',
      lien: 'https://exemple.test/article',
    })
    expect(screen.getByText(/Info · Le Journal/)).toBeTruthy()
    const image = container.querySelector('img.presence-image')
    expect(image?.getAttribute('src')).toBe('https://exemple.test/photo.jpg')
    fireEvent.click(screen.getByRole('button', { name: /Ouvrir l’info/ }))
    expect(app.OuvrirLien).toHaveBeenCalledWith('https://exemple.test/article')
    expect(screen.queryByText('Un titre d’article')).toBeNull()
  })

  it('info sans image : icône du sujet ; image cassée : icône aussi', () => {
    const { container } = render(<PresenceBulle />)
    emettre({
      id: 'info-2',
      sorte: 'info',
      titre: 'Match du dimanche',
      texte: '',
      source: 'Sport Plus',
      sujet: 'sport',
      lien: 'https://exemple.test/match',
    })
    expect(container.querySelector('img.presence-image')).toBeNull()
    expect(container.querySelector('.presence-pastille')?.textContent).toBe('⚽')

    emettre({
      id: 'info-3',
      sorte: 'info',
      titre: 'Autre article',
      texte: '',
      image: 'https://exemple.test/cassee.jpg',
      sujet: 'sciences',
      lien: 'https://exemple.test/autre',
    })
    const image = container.querySelector('img.presence-image')
    if (!image) throw new Error('image absente')
    fireEvent.error(image)
    expect(container.querySelector('img.presence-image')).toBeNull()
    expect(container.querySelector('.presence-pastille')?.textContent).toBe('🔬')
  })

  it('proverbe : origine affichée quand elle est présente', () => {
    render(<PresenceBulle />)
    emettre({
      id: 'prov-1',
      sorte: 'proverbe',
      titre: '',
      texte: 'Petit à petit, l’oiseau fait son nid.',
      origine: 'Proverbe français',
    })
    expect(screen.getByText(/Petit à petit/)).toBeTruthy()
    expect(screen.getByText('— Proverbe français')).toBeTruthy()
  })
})

describe('Paramètres > Présence', () => {
  it('réglages chargés depuis le binding', async () => {
    vi.mocked(app.PresenceReglages).mockResolvedValue({
      active: true,
      frequenceMinutes: 60,
      nuitDebut: 23,
      nuitFin: 6,
      astuce: true,
      bienEtre: false,
      proverbe: true,
      info: false,
      pauseJusqua: '',
    })
    render(<ParametresPresence />)
    expect(await screen.findByLabelText(/Présence de SAM activée/)).toHaveProperty(
      'checked',
      true,
    )
    expect(
      screen.getByRole('button', { name: 'Toutes les heures' }).getAttribute('aria-pressed'),
    ).toBe('true')
    expect(screen.getByLabelText('Début de la nuit')).toHaveProperty('value', '23:00')
    expect(screen.getByLabelText('Fin de la nuit')).toHaveProperty('value', '06:00')
    expect(screen.getByLabelText(/Bien-être/)).toHaveProperty('checked', false)
    expect(screen.getByLabelText(/Infos/)).toHaveProperty('checked', false)
    expect(screen.getByText('Pas en pause.')).toBeTruthy()
  })

  it('fréquence, sorte, nuit et activation partent par PresenceDefinirReglages', async () => {
    render(<ParametresPresence />)
    await screen.findByLabelText(/Présence de SAM activée/)

    fireEvent.click(screen.getByRole('button', { name: 'Toutes les 10 minutes' }))
    await waitFor(() =>
      expect(app.PresenceDefinirReglages).toHaveBeenCalledWith(
        expect.objectContaining({ frequenceMinutes: 10 }),
      ),
    )

    fireEvent.click(screen.getByLabelText(/Proverbes/))
    await waitFor(() =>
      expect(app.PresenceDefinirReglages).toHaveBeenCalledWith(
        expect.objectContaining({ proverbe: false }),
      ),
    )

    fireEvent.change(screen.getByLabelText('Début de la nuit'), {
      target: { value: '23:30' },
    })
    await waitFor(() =>
      expect(app.PresenceDefinirReglages).toHaveBeenCalledWith(
        expect.objectContaining({ nuitDebut: 23 }),
      ),
    )

    fireEvent.click(screen.getByLabelText(/Présence de SAM activée/))
    await waitFor(() =>
      expect(app.PresenceDefinirReglages).toHaveBeenCalledWith(
        expect.objectContaining({ active: false }),
      ),
    )
    // Coupée : les autres contrôles sont désactivés, réglages conservés.
    expect(screen.getByRole('button', { name: 'Toutes les 10 minutes' })).toHaveProperty(
      'disabled',
      true,
    )
    expect(screen.getByLabelText(/Astuces/)).toHaveProperty('disabled', true)
  })

  it('pause : état affiché, reprendre relit l’état renvoyé', async () => {
    vi.mocked(app.PresenceReglages).mockResolvedValue({
      ...REGLAGES_PRESENCE_DEFAUT,
      pauseJusqua: new Date(Date.now() + 2 * 3_600_000).toISOString(),
    })
    render(<ParametresPresence />)
    expect(await screen.findByText(/En pause jusqu/)).toBeTruthy()

    fireEvent.click(screen.getByRole('tab', { name: 'Pause et nuit' }))
    fireEvent.click(screen.getByRole('button', { name: 'Reprendre maintenant' }))
    await waitFor(() => expect(app.PresencePause).toHaveBeenCalledWith('reprendre'))
    expect(await screen.findByText('Pas en pause.')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Pause 1 heure' }))
    await waitFor(() => expect(app.PresencePause).toHaveBeenCalledWith('1h'))
    expect(await screen.findByText(/En pause jusqu/)).toBeTruthy()
  })
})

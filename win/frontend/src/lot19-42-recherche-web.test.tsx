// Lot 19-42 : la page DuckDuckGo dans Actualités.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import RechercheWeb, { mesurer } from './components/panneaux/RechercheWeb'
import { app, souscrire } from './wails'

let recevoir: (d: unknown) => void = () => undefined
vi.mock('./wails', () => ({
  app: {
    RechercheWebOuvrir: vi.fn(async () => ({ valeur: 'ok' })),
    RechercheWebPlacer: vi.fn(async () => undefined),
    RechercheWebAction: vi.fn(async () => undefined),
  },
  souscrire: vi.fn(),
}))

const boite = (left: number, top: number, width: number, height: number) =>
  ({ left, top, width, height, right: left + width, bottom: top + height }) as DOMRect

afterEach(() => {
  cleanup()
  document.body.innerHTML = ''
  vi.clearAllMocks()
  Reflect.deleteProperty(document, 'elementFromPoint')
})

describe('lot 19-42 : recherche web', () => {
  it('ouvre la question, suit les boutons, ferme en partant', async () => {
    vi.mocked(souscrire).mockImplementation((_nom, cb) => { recevoir = cb; return () => undefined })
    const surFermer = vi.fn()
    const vue = render(<RechercheWeb depart="raid 5" visible surFermer={surFermer} />)
    expect(vi.mocked(app.RechercheWebOuvrir).mock.calls[0]?.[0]).toBe('raid 5')
    const bouton = (name: string) => screen.getByRole('button', { name }) as HTMLButtonElement
    act(() => recevoir({ site: 'exemple.fr', erreur: '' }))
    for (const nom of ['Retour', 'Page suivante', 'Actualiser la page']) fireEvent.click(bouton(nom))
    expect(vi.mocked(app.RechercheWebAction).mock.calls).toEqual([['retour'], ['avancer'], ['actualiser']])
    expect(screen.getByText('exemple.fr')).toBeTruthy()

    fireEvent.change(screen.getByRole('searchbox'), { target: { value: ' onduleur ' } })
    fireEvent.submit(screen.getByRole('search'))
    const appels = vi.mocked(app.RechercheWebOuvrir).mock.calls
    expect(appels[1]?.[0]).toBe('onduleur')
    expect(appels[1]![1].rang).toBeGreaterThan(appels[0]![1].rang)
    fireEvent.click(bouton('Fermer'))
    act(() => recevoir({ fermer: true })) // « Retour » depuis les premiers résultats
    expect(surFermer).toHaveBeenCalledTimes(2)
    vue.unmount()
    expect(app.RechercheWebAction).toHaveBeenLastCalledWith('fermer')
  })

  it('une erreur se dit, avec « Réessayer »', async () => {
    vi.mocked(souscrire).mockImplementation(() => () => undefined)
    vi.mocked(app.RechercheWebOuvrir).mockResolvedValueOnce({ erreur: 'Pas ici.' })
    render(<RechercheWeb depart="x" visible surFermer={vi.fn()} />)
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('Pas ici.'))
    fireEvent.click(screen.getByRole('button', { name: 'Réessayer' }))
    expect(app.RechercheWebOuvrir).toHaveBeenCalledTimes(2)
  })

  it('rognée sous un menu de la barre, cachée sous une fenêtre ou sur une autre page', () => {
    document.body.innerHTML = '<aside class="barre"><div class="tiroir ouvert"></div></aside><div id="z"></div><div id="m"></div>'
    const zone = document.getElementById('z') as HTMLElement
    zone.getBoundingClientRect = () => boite(92, 100, 900, 600)
    const menu = document.querySelector('.tiroir') as HTMLElement
    menu.getBoundingClientRect = () => boite(102, 300, 218, 120)
    document.elementFromPoint = () => zone
    expect(mesurer(zone, true)).toMatchObject({ x: 92, y: 100, largeur: 900, hauteur: 600, gauche: 240, visible: true })
    menu.classList.remove('ouvert')
    expect(mesurer(zone, true).gauche).toBe(0)
    document.elementFromPoint = () => document.getElementById('m')
    expect(mesurer(zone, true).visible).toBe(false)
    document.elementFromPoint = () => zone
    expect(mesurer(zone, false).visible).toBe(false)
  })
})

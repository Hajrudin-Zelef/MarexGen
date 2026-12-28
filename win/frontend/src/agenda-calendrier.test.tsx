// Calendrier de l'Agenda : jours fériés de Côte d'Ivoire (dates officielles
// 2025 et 2026 annoncées par le gouvernement), mois, heures, glisser.
import { cleanup, createEvent, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { joursFeries, prochainsFeries } from './jours-feries'
import { colonnes, numeroSemaine } from './components/panneaux/AgendaCalendrier'
import Agenda from './components/panneaux/Agenda'
import type { ElementAgenda } from './agenda'

const mocks = vi.hoisted(() => ({ agendaOutil: vi.fn() }))
vi.mock('./wails', () => ({
  app: { AgendaOutil: mocks.agendaOutil, DocumentsOutil: vi.fn(async () => ({})), IconeFichier: vi.fn(async () => '') },
  souscrire: () => () => {},
}))

const base = {
  genre: 'rendez-vous', journee_entiere: false, duree_minutes: 60, lieu: 'Agence', client: 'Client Exemple',
  priorite: 'normale', important: false, note: '', document: '', rappels: [], repetition: null,
  statut: 'a_faire', origine: 'ecran', repete: false, conflit: false, en_retard: false, statut_affiche: 'À faire',
}
const rdv = (id: string, debut: string, plus = {}) =>
  ({ ...base, id, titre: `Rendez-vous ${id}`, debut, occurrence: debut, ...plus }) as unknown as ElementAgenda

describe('jours fériés', () => {
  const noms = (annee: number) => new Map(joursFeries(annee).map((f) => [f.date, f.nom]))
  it('dates officielles 2025 et 2026', () => {
    expect(noms(2025).get('2025-03-27')).toContain('Nuit du Destin')
    const a = noms(2026)
    expect(a.get('2026-03-16')).toContain('Nuit du Destin')
    expect(a.get('2026-03-20')).toContain('Ramadan')
    expect(a.get('2026-04-06')).toBe('Lundi de Pâques')
    expect(a.get('2026-05-14')).toBe('Ascension')
    expect(a.get('2026-05-25')).toBe('Lundi de Pentecôte')
    expect(a.get('2026-08-25')).toContain('Maouloud')
  })
  it('lendemain férié seulement pour les fêtes du décret', () => {
    // 2027 : 1er août... la Fête nationale tombe un samedi, l'Assomption un dimanche.
    expect(noms(2027).has('2027-08-16')).toBe(false)
    expect(noms(2033).get('2033-08-08')).toBe('Lendemain : Fête nationale')
    expect(prochainsFeries('2026-12-26', 1)[0]?.date).toBe('2027-01-01')
  })
})

describe('calendrier', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.useFakeTimers({ toFake: ['Date'], now: new Date('2027-01-06T09:00:00') })
    mocks.agendaOutil.mockReset()
    mocks.agendaOutil.mockImplementation(async (c: string) => c === 'lister'
      ? { occurrences: [rdv('A', '2027-01-06T10:00:00+00:00', { note: 'Prendre les clés' }), rdv('B', '2027-01-12T15:00:00+00:00')], clients: [], documents: [] }
      : { element: {} })
  })
  afterEach(() => { cleanup(); vi.useRealTimers() })

  it('mois : fériés, programme détaillé, jour choisi sans relire', async () => {
    render(<Agenda />)
    const cote = await screen.findByRole('complementary', { name: 'Programme du jour choisi' })
    expect(await within(cote).findByText(/Prendre les clés/)).toBeTruthy()
    fireEvent.click(screen.getByRole('region', { name: 'vendredi 1 janvier 2027' }))
    expect(within(cote).getByText('Jour férié : Jour de l’An')).toBeTruthy()
    fireEvent.click(screen.getByRole('region', { name: 'mardi 12 janvier 2027' }))
    expect(within(cote).getByText('Rendez-vous B')).toBeTruthy()
    expect(mocks.agendaOutil).toHaveBeenCalledTimes(1)
    // Genre masqué : le rendez-vous disparaît du programme.
    fireEvent.click(screen.getByRole('button', { name: 'Rendez-vous' }))
    expect(within(cote).queryByText('Rendez-vous B')).toBeNull()
  })

  it('semaine : glisser change le jour et l’heure, décalage horaire gardé', async () => {
    const { container } = render(<Agenda />)
    fireEvent.click(await screen.findByRole('button', { name: 'Semaine' }))
    await waitFor(() => expect(container.querySelector('.cal-colonne .cal-evt')).toBeTruthy())
    fireEvent.dragStart(container.querySelector('.cal-colonne .cal-evt')!)
    // jsdom ne connaît pas clientY pour « drop » : posé à la main.
    const colonne = container.querySelectorAll('.cal-colonne')[4]!
    const lacher = createEvent.drop(colonne)
    Object.defineProperty(lacher, 'clientY', { value: 52 * 14.6 })
    fireEvent(colonne, lacher)
    await waitFor(() => expect(mocks.agendaOutil).toHaveBeenCalledWith('ecrire', expect.objectContaining({
      element: expect.objectContaining({ debut: '2027-01-08T14:30:00+00:00' }),
    })))
  })

  it('en même temps : côte à côte ; semaine ISO', () => {
    const p = colonnes([rdv('1', '2027-01-06T10:00'), rdv('2', '2027-01-06T10:30'), rdv('3', '2027-01-06T14:00')])
    expect(p.map((x) => [x.col, x.total])).toEqual([[0, 2], [1, 2], [0, 1]])
    expect(numeroSemaine(new Date(2027, 0, 1))).toBe(53)
    expect(numeroSemaine(new Date(2027, 0, 4))).toBe(1)
  })
})

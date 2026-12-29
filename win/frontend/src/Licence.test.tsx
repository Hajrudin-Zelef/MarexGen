// Lot 19-3 : écran licence, Ma licence, Donner une licence.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { DonnerLicence, EcranLicence, MaLicence } from './Licence'
import { app, type VerdictLicence } from './wails'

vi.mock('./wails', () => ({
  app: {
    LicenceEtat: vi.fn(),
    LicenceActiver: vi.fn(),
    LicenceVendeurEtat: vi.fn(),
    LicenceVendeurDeverrouiller: vi.fn(),
    LicenceVendeurCreer: vi.fn(),
    LicenceVendeurRegistre: vi.fn(),
    LicenceVendeurRenouveler: vi.fn(),
  },
}))

const verdict = (partiel: Partial<VerdictLicence>): VerdictLicence => ({
  etat: 'absente', message: 'Il te faut une licence pour utiliser MarexGen.',
  type: '', creation: '', fin: '', numero: '', identifiant: '',
  numero_pc: 'GD6K-H9MC-TM5B-D5ZA', jours_restants: 0, avertissement: '',
  vendeur: false, peut_travailler: false, ...partiel,
})

afterEach(() => { cleanup(); vi.resetAllMocks() })
beforeEach(() => {
  vi.mocked(app.LicenceEtat).mockResolvedValue(verdict({}))
  vi.mocked(app.LicenceVendeurEtat).mockResolvedValue({ visible: false })
})

describe('licence', () => {
  it('écran Il te faut une licence : numéro, champ, Activer', async () => {
    const surVerdict = vi.fn()
    vi.mocked(app.LicenceActiver).mockResolvedValue(
      verdict({ etat: 'valable', type: 'vie', peut_travailler: true }))
    render(<EcranLicence verdict={verdict({})} surVerdict={surVerdict} />)
    expect(screen.getByText('Il te faut une licence')).toBeTruthy()
    expect(screen.getByText('GD6K-H9MC-TM5B-D5ZA')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Ta licence'),
      { target: { value: 'MGX1-test' } })
    fireEvent.click(screen.getByRole('button', { name: 'Activer' }))
    await waitFor(() => expect(surVerdict).toHaveBeenCalled())
    // Vendeur absent : pas de bouton Donner une licence.
    expect(screen.queryByText('Donner une licence')).toBeNull()
  })

  it('vendeur visible : Donner une licence même sans licence', () => {
    render(<EcranLicence verdict={verdict({ vendeur: true })}
      surVerdict={() => {}} />)
    expect(screen.getByRole('button', { name: 'Donner une licence' }))
      .toBeTruthy()
  })

  it('Ma licence : type, fin, numéro', async () => {
    vi.mocked(app.LicenceEtat).mockResolvedValue(verdict({
      etat: 'valable', type: 'annuelle', fin: '2028-01-15',
      peut_travailler: true }))
    render(<MaLicence />)
    expect(await screen.findByText(/Annuelle/)).toBeTruthy()
    expect(screen.getByText(/15\/01\/2028/)).toBeTruthy()
    expect(screen.getByText('GD6K-H9MC-TM5B-D5ZA')).toBeTruthy()
  })

  it('Donner une licence : mot de passe une fois, créer, registre', async () => {
    vi.mocked(app.LicenceVendeurDeverrouiller).mockResolvedValue({
      visible: true, deverrouille: true, registre: [] })
    vi.mocked(app.LicenceVendeurCreer).mockResolvedValue({
      licence: 'MGX1-TEST',
      registre: [{ id: '1', nom: 'Exemple', numero: 'GD6K-H9MC-TM5B-D5ZA',
        type: 'annuelle', date: '2027-01-15', fin: '2028-01-15' }] })
    render(<DonnerLicence />)
    fireEvent.change(screen.getByLabelText('Mot de passe de ta clé'),
      { target: { value: 'secret' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ouvrir' }))
    expect(await screen.findByLabelText('Nom de la personne')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Nom de la personne'),
      { target: { value: 'Exemple' } })
    fireEvent.change(screen.getByLabelText('Numéro de son PC'),
      { target: { value: 'GD6K-H9MC-TM5B-D5ZA' } })
    fireEvent.click(screen.getByRole('button', { name: 'Créer la licence' }))
    expect(await screen.findByDisplayValue('MGX1-TEST')).toBeTruthy()
    expect(screen.getByText(/Exemple/)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Renouveler' })).toBeTruthy()
  })

  it('licence plus courte : le dit, ne remercie pas, garde l’ancienne', async () => {
    const ancienne = verdict({ etat: 'valable', type: 'vie', message: '', peut_travailler: true })
    vi.mocked(app.LicenceEtat).mockResolvedValue(ancienne)
    vi.mocked(app.LicenceActiver).mockResolvedValue({ ...ancienne, message: 'je garde l’ancienne.' })
    render(<MaLicence />)
    fireEvent.change(await screen.findByLabelText('Nouvelle licence'), { target: { value: 'MGX1-X' } })
    fireEvent.click(screen.getByRole('button', { name: 'Activer' }))
    expect(await screen.findByText('je garde l’ancienne.')).toBeTruthy()
    expect(screen.queryByText(/Merci/)).toBeNull()
  })
})

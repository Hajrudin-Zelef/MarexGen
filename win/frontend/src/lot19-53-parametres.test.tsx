// Lot 19-53 : Paramètres en onglets, bouton Enregistrer visible,
// saisie jamais perdue.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'

vi.mock('./wails', () => ({
  app: {
    DocumentsLire: vi.fn(),
    DocumentsEnregistrer: vi.fn(),
    DocumentsChoisirLogo: vi.fn(),
    DocumentsOutil: vi.fn(async () => ({ sites: [], clients: [] })),
    PrixOutil: vi.fn(),
  },
  souscrire: vi.fn(),
  surDepotFichiers: vi.fn(),
}))

import { app } from './wails'
import OngletsVolet, { demanderOnglet } from './components/panneaux/OngletsVolet'
import ParametresDocuments from './components/panneaux/ParametresDocuments'

const ETAT = {
  reglages: {
    societe: { nom: 'Votre entreprise', logo: '' },
    service: { nom: 'Votre service' },
    responsable: { nom: 'Responsable' },
    devis: { prefixe: 'DEV' },
  },
  annee: 2027,
  prochain_numero: 'DEV2027-007',
  types: [],
  avertissements: [],
}
const REGLAGES = { marge_pct: '', marges_categories: [], arrondi: 100, tva_achat_pct: 18 }

beforeEach(() => {
  vi.mocked(app.DocumentsLire).mockResolvedValue(ETAT as never)
  vi.mocked(app.PrixOutil!).mockImplementation((async (commande: string, d: any) =>
    commande === 'fournisseurs-ecrire'
      ? { sites: d.sites.map((s: any, i: number) => ({ ...s, id: `f${i}` })), reglages: REGLAGES }
      : { sites: [], reglages: REGLAGES }) as never)
})
afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

const page = () => within(screen.getByRole('tabpanel'))
const aller = (nom: string) => fireEvent.click(screen.getByRole('tab', { name: nom }))

describe('onglets d’un volet', () => {
  const pages = [
    { id: 'a', nom: 'Un', contenu: <p>page un</p> },
    { id: 'b', nom: 'Deux', contenu: <input aria-label="champ" /> },
  ]
  it('un seul onglet visible, flèches du clavier, saisie gardée', () => {
    render(<OngletsVolet volet="t" nom="Essai" onglets={pages} />)
    expect(screen.queryByRole('textbox')).toBeNull()
    fireEvent.keyDown(screen.getByRole('tab', { name: 'Un' }), { key: 'ArrowRight' })
    expect(document.activeElement).toBe(screen.getByRole('tab', { name: 'Deux', selected: true }))
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'gardé' } })
    aller('Un')
    aller('Deux')
    expect((screen.getByRole('textbox') as HTMLInputElement).value).toBe('gardé')
  })
  it('onglet demandé par un autre volet : servi une seule fois', () => {
    demanderOnglet('t', 'b')
    const rendu = render(<OngletsVolet volet="t" nom="Essai" onglets={pages} />)
    expect(screen.getByRole('tab', { name: 'Deux', selected: true })).toBeTruthy()
    rendu.unmount()
    render(<OngletsVolet volet="t" nom="Essai" onglets={pages} />)
    expect(screen.getByRole('tab', { name: 'Un', selected: true })).toBeTruthy()
  })
})

describe('Paramètres > Documents', () => {
  it('fournisseur : ajouté et enregistré dans son onglet', async () => {
    render(<ParametresDocuments />)
    await screen.findByDisplayValue('Votre entreprise')
    aller('Fournisseurs')
    expect(page().getByText('Tout est enregistré')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter un fournisseur' }))
    const champs = screen.getAllByRole('textbox')
    fireEvent.change(champs[0]!, { target: { value: 'Fournisseur A' } })
    fireEvent.change(champs[1]!, { target: { value: 'https://a.example' } })
    expect(page().getByText('Changements pas encore enregistrés')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer les fournisseurs' }))
    await waitFor(() => expect(app.PrixOutil).toHaveBeenCalledWith('fournisseurs-ecrire',
      expect.objectContaining({ sites: [expect.objectContaining({ nom: 'Fournisseur A', adresse: 'https://a.example' })] })))
    expect(await screen.findByText(/Fournisseurs enregistrés/)).toBeTruthy()
    expect(page().getByText('Tout est enregistré')).toBeTruthy()
  })

  it('longue liste : recherche, rayons et mots gardés à l’enregistrement', async () => {
    const sites = Array.from({ length: 12 }, (_, i) => ({
      id: `s${i}`, nom: `Site ${i}`, adresse: `https://s${i}.example`, recherche: '', prix: 'inconnu',
      devise: 'XOF', pays: '', genre: i === 3 ? 'contact' : 'boutique',
      rayons: i === 3 ? ['solaire'] : ['reseau'], mots: ['switch'],
    }))
    vi.mocked(app.PrixOutil!).mockImplementation((async (commande: string, d: any) =>
      commande === 'fournisseurs-ecrire' ? { ...d } : { sites, reglages: REGLAGES }) as never)
    render(<ParametresDocuments />)
    await screen.findByDisplayValue('Votre entreprise')
    aller('Fournisseurs')
    fireEvent.change(await page().findByLabelText('Rechercher un fournisseur'), { target: { value: 'solaire' } })
    expect(page().getAllByRole('button', { name: /^Modifier/ })).toHaveLength(1)
    fireEvent.click(page().getByRole('button', { name: 'Modifier Site 3' }))
    fireEvent.click(page().getByRole('checkbox', { name: 'Services' }))
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer les fournisseurs' }))
    await waitFor(() => expect(app.PrixOutil).toHaveBeenCalledWith('fournisseurs-ecrire', expect.anything()))
    const envoyes = vi.mocked(app.PrixOutil!).mock.calls.find((c) => c[0] === 'fournisseurs-ecrire')?.[1] as any
    expect(envoyes.sites).toHaveLength(12)
    expect(envoyes.sites[3]).toMatchObject({ genre: 'contact', rayons: ['solaire', 'services'], mots: ['switch'] })
  })

  it('page quittée sans enregistrer : la saisie revient, puis part une fois enregistrée', async () => {
    const rendu = render(<ParametresDocuments />)
    fireEvent.change(await screen.findByDisplayValue('Votre entreprise'), { target: { value: 'Autre nom' } })
    rendu.unmount()
    render(<ParametresDocuments />)
    expect(await screen.findByDisplayValue('Autre nom')).toBeTruthy()
    expect(page().getByText('Changements pas encore enregistrés')).toBeTruthy()
    vi.mocked(app.DocumentsEnregistrer).mockResolvedValue({
      ...ETAT, reglages: { ...ETAT.reglages, societe: { nom: 'Autre nom', logo: '' } },
    } as never)
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    await waitFor(() => expect(page().getByText('Tout est enregistré')).toBeTruthy())
  })

  it('choisir le logo ou un refus ne fait pas perdre la saisie', async () => {
    render(<ParametresDocuments />)
    fireEvent.change(await screen.findByDisplayValue('Votre entreprise'), { target: { value: 'En cours' } })
    vi.mocked(app.DocumentsChoisirLogo).mockResolvedValue({
      ...ETAT, reglages: { ...ETAT.reglages, societe: { nom: 'Votre entreprise', logo: 'x.png' } },
    } as never)
    fireEvent.click(screen.getByRole('button', { name: 'Choisir le logo…' }))
    expect(await screen.findByText('Logo enregistré.')).toBeTruthy()
    expect(screen.getByDisplayValue('En cours')).toBeTruthy()
    vi.mocked(app.DocumentsEnregistrer).mockResolvedValue({ erreur: 'Refusé.' } as never)
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    expect(await screen.findByText('Refusé.')).toBeTruthy()
    expect(screen.getByDisplayValue('En cours')).toBeTruthy()
    expect(vi.mocked(app.DocumentsEnregistrer).mock.calls[0]?.[0]).toMatchObject({
      reglages: { societe: { nom: 'En cours', logo: 'x.png' } },
    })
  })
})

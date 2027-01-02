import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import Prix from './components/panneaux/Prix'
import { viderRecherche } from './components/panneaux/prixRecherche'
import { app, souscrire } from './wails'

vi.mock('./wails', () => ({
  app: { PrixOutil: vi.fn(), OuvrirLien: vi.fn() },
  souscrire: vi.fn(),
}))

const outil = vi.mocked(app.PrixOutil!)
const offre = (fournisseur: string, prix: number, plus = {}) => ({
  cle: 'x', designation: `Onduleur ${fournisseur}`, fournisseur, url: `https://${fournisseur}.example/p`,
  prix, prix_xof: prix, devise: 'XOF', taxe: 'ht', exacte: true, date: '2027-01-02T14:02', ...plus,
})
const site = (s: string, etat: string, raison = '') => ({ site: s, url: `https://${s}.example`, etat, raison })

let emettre: (ligne: any) => void
let finir: (r: any) => void
let reponses: Record<string, any>

beforeEach(() => {
  vi.clearAllMocks()
  viderRecherche()
  localStorage.clear()
  reponses = {
    'fournisseurs-lire': { sites: [{}], reglages: { marge_pct: 20, arrondi: 100, tva_achat_pct: 18 } },
    calculer: { vente_ht: 2400000, benefice: 400000, etapes: [], avertissements: [] },
  }
  vi.mocked(souscrire).mockImplementation((_nom, cb) => { emettre = (l) => act(() => cb(l)); return () => undefined })
  outil.mockImplementation((commande: string) => commande === 'chercher'
    ? new Promise((ok) => { finir = ok }) : Promise.resolve(reponses[commande] ?? {}))
})
afterEach(cleanup)

const chercher = (mots = 'onduleur 10 kVA') => {
  fireEvent.change(screen.getByLabelText('Produit cherché'), { target: { value: mots } })
  fireEvent.click(screen.getByRole('button', { name: 'Chercher' }))
  return (outil.mock.calls.filter(([c]) => c === 'chercher').at(-1)?.[1] as any).suivi as string
}
const noms = (liste: string) => within(screen.getByRole('list', { name: liste })).getAllByRole('radio')
  .map((r) => r.getAttribute('aria-label'))

it('chaque site s’affiche dès sa réponse, trié, puis la raison des sites sans prix', async () => {
  reponses.historique = { offres: [offre('lent', 9, { date: '2026-12-20T10:00' }), offre('cher', 8)] }
  render(<Prix surAjouterDevis={vi.fn()} brouillonDevisId="" />)
  const suivi = chercher()
  emettre({ suivi, etape: { sites: ['cher', 'bas', 'lent'].map((s) => site(s, 'attente')), sites_total: 93, a_contacter: [] } })
  emettre({ suivi, etape: { site: { ...site('cher', 'prix'), offres: [offre('cher', 3000000)] } } })
  expect(noms('Offres')).toEqual(['Choisir Onduleur cher'])
  expect(screen.getByText('1 site sur 3…')).toBeTruthy()
  // Le dernier prix connu attend, sauf chez ceux qui viennent de répondre.
  await waitFor(() => expect(noms('Prix déjà vus')).toEqual(['Choisir Onduleur lent']))
  emettre({ suivi: 'autre', etape: { site: { ...site('bas', 'prix'), offres: [offre('faux', 1)] } } })
  emettre({ suivi, etape: { site: { ...site('bas', 'prix'), offres: [offre('bas', 2000000)] } } })
  expect(noms('Offres')).toEqual(['Choisir Onduleur bas', 'Choisir Onduleur cher'])
  await act(async () => finir({
    offres: [offre('bas', 2000000), offre('cher', 3000000), offre('approche', 5, { exacte: false })],
    sites: [site('cher', 'prix'), site('bas', 'prix'), site('lent', 'rien', 'rien trouvé pour ce produit')],
    sites_total: 93, a_contacter: [{ site: 'Installateur', url: 'https://i.example' }],
  }))
  expect(screen.getByText('rien trouvé pour ce produit')).toBeTruthy()
  expect(noms('Offres proches')).toEqual(['Choisir Onduleur approche'])
  expect(screen.getAllByText('La moins chère')).toHaveLength(1)
  fireEvent.click(screen.getByRole('button', { name: 'Ouvrir le site de Installateur' }))
  expect(app.OuvrirLien).toHaveBeenCalledWith('https://i.example')
})

it('HT ou TTC inconnu : demandé, puis calcul ; la recherche reste quand on revient', async () => {
  const ecran = render(<Prix surAjouterDevis={vi.fn()} brouillonDevisId="" />)
  chercher()
  await act(async () => finir({ offres: [offre('a', 2000000, { taxe: 'inconnu' }), offre('b', 2500000, { taxe: 'ttc' })], sites: [] }))
  // Taxes différentes : aucune offre n'est dite la moins chère.
  expect(screen.queryByText(/moins chère|plus bas/)).toBeNull()
  fireEvent.click(screen.getByLabelText('Choisir Onduleur a'))
  expect(screen.getByText('Choisis HT ou TTC pour calculer.')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Prix HT' }))
  await waitFor(() => expect(screen.getByText(/^2\s400\s000 FCFA$/)).toBeTruthy())
  expect(outil).toHaveBeenCalledWith('calculer', expect.objectContaining({ taxe: 'ht', marge_pct: 20, transport: '' }))
  ecran.unmount()
  render(<Prix surAjouterDevis={vi.fn()} brouillonDevisId="" />)
  expect(noms('Offres')).toHaveLength(2)
  expect(screen.getByLabelText<HTMLInputElement>('Produit cherché').value).toBe('onduleur 10 kVA')
})

it('recherches récentes en un clic ; une réponse dépassée est ignorée', async () => {
  render(<Prix surAjouterDevis={vi.fn()} brouillonDevisId="" />)
  chercher('toner')
  const ancienne = finir
  chercher('switch')
  await act(async () => ancienne({ offres: [offre('vieux', 1)], sites: [] }))
  expect(screen.queryByLabelText('Choisir Onduleur vieux')).toBeNull()
  await act(async () => finir({ erreur: 'panne' }))
  expect(screen.getByRole('alert').textContent).toBe('panne')
  fireEvent.click(screen.getByRole('button', { name: 'toner' }))
  expect(outil).toHaveBeenLastCalledWith('fournisseurs-lire', {})
  expect(outil.mock.calls.filter(([c]) => c === 'chercher').at(-1)?.[1]).toMatchObject({ mots: 'toner' })
})

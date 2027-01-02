// Lot 18-9 (écran) : recherche, moins chère si comparables, calcul,
// ajout au devis sans secret. Exemples neutres seulement.
import {
  cleanup, fireEvent, render, screen, waitFor,
} from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Prix from './components/panneaux/Prix'
import { viderRecherche } from './components/panneaux/prixRecherche'
import { app } from './wails'

vi.mock('./wails', () => ({
  app: { PrixOutil: vi.fn(), OuvrirLien: vi.fn() },
  souscrire: vi.fn(() => () => undefined),
}))

const outil = vi.mocked(app.PrixOutil)

const OFFRES = [
  {
    id: '', cle: 'switch-24', designation: 'Switch 24 ports PoE',
    marque: 'Marque exemple', reference: 'SW-24',
    fournisseur: 'Fournisseur A', url: 'https://a.exemple.test/sw-24',
    prix: 180, devise: 'EUR', taxe: 'ht', a_partir_de: false,
    a_choisir: false, a_verifier: false, stock: 'En stock', delai: '',
    date: '2026-12-28T10:30', lu_par: 'code', prix_xof: 118072,
    taux: 655.957, taux_date: '2026-12-28',
  },
  {
    id: '', cle: 'switch-24', designation: 'Switch 24 ports PoE',
    marque: 'Marque exemple', reference: 'SW-24',
    fournisseur: 'Fournisseur B', url: 'https://b.exemple.test/sw-24',
    prix: 200, devise: 'EUR', taxe: 'ht', a_partir_de: false,
    a_choisir: false, a_verifier: false, stock: '', delai: '3 jours',
    date: '2026-12-28T10:31', lu_par: 'code', prix_xof: 131191,
    taux: 655.957, taux_date: '2026-12-28',
  },
]

beforeEach(() => {
  vi.clearAllMocks()
  viderRecherche()
  localStorage.clear()
  outil.mockImplementation(async (commande: string) => {
    if (commande === 'fournisseurs-lire') {
      return {
        sites: [{ id: 'a' }, { id: 'b' }],
        reglages: {
          marge_pct: 20, marges_categories: [], arrondi: 100,
          tva_achat_pct: 18,
        },
        avertissements: [],
      }
    }
    if (commande === 'chercher') {
      return {
        offres: OFFRES,
        a_ouvrir: [{ site: 'Fournisseur C', a_ouvrir: true, url: 'https://c.exemple.test/' }],
        erreurs: [], date_lecture: '2026-12-28T10:31',
      }
    }
    if (commande === 'calculer') {
      return {
        achat_ht_xof: 118072, transport: 0, douane: 0, cout: 118072,
        marge_pct: 20, benefice: 23614, vente_ht: 141700,
        etapes: ['Achat HT : 118 072 FCFA', 'Vente HT : 141 700 FCFA'],
        avertissements: ['transport non compris'],
        taux: 655.957, taux_date: '2026-12-28',
      }
    }
    if (commande === 'noter') return { ajoutees: 1, doublons: 0, offres: OFFRES }
    return {}
  })
})
afterEach(cleanup)

describe('lot 18-9 — écran Prix', () => {
  it('recherche, moins chère, calcul, ajout au devis sans secret', async () => {
    const surAjouterDevis = vi.fn()
    render(<Prix surAjouterDevis={surAjouterDevis} brouillonDevisId="brouillon-1" />)
    fireEvent.change(screen.getByLabelText(/Produit cherché/), {
      target: { value: 'switch 24 ports' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Chercher' }))
    expect(await screen.findByText('Fournisseur A')).toBeTruthy()
    expect(screen.getByText('Fournisseur B')).toBeTruthy()
    expect(screen.getByText(/refuse la lecture automatique/)).toBeTruthy()
    // Même taxe HT, prix FCFA connus : la moins chère est marquée, une fois.
    expect(screen.getAllByText('La moins chère')).toHaveLength(1)

    fireEvent.click(screen.getAllByLabelText(/Choisir Switch/)[0]!)
    expect(await screen.findByText(/Prix de vente HT/)).toBeTruthy()
    expect(screen.getByText('Visible par toi seul.')).toBeTruthy()
    await waitFor(() => expect(outil).toHaveBeenCalledWith(
      'calculer',
      expect.objectContaining({ achat: 180, taxe: 'ht', marge_pct: 20 }),
    ))

    fireEvent.click(screen.getByRole('button', { name: 'Ajouter au devis' }))
    await waitFor(() => expect(surAjouterDevis).toHaveBeenCalledTimes(1))
    // noter d'abord (lien gardé côté prix), puis la ligne du devis.
    const noter = outil.mock.calls.findIndex(([c]) => c === 'noter')
    expect(noter).toBeGreaterThanOrEqual(0)
    expect(outil.mock.invocationCallOrder[noter]!)
      .toBeLessThan(surAjouterDevis.mock.invocationCallOrder[0]!)
    expect(outil).toHaveBeenCalledWith('noter', {
      offres: [expect.objectContaining({
        lien_devis: {
          brouillon_id: 'brouillon-1',
          designation: 'Switch 24 ports PoE',
          quantite: 1,
          prix_unitaire: 141700,
        },
      })],
    })
    const ligne = surAjouterDevis.mock.calls[0]![0]
    expect(ligne).toEqual({
      designation: 'Switch 24 ports PoE',
      detail: 'Marque exemple · Réf. SW-24',
      quantite: 1,
      prix_unitaire: 141700,
    })
    // Secret : aucun achat, transport, douane, marge ni bénéfice.
    expect(Object.keys(ligne).sort()).toEqual(
      ['designation', 'detail', 'prix_unitaire', 'quantite'],
    )
  })

  it('site qui refuse la lecture : le prix vu est ajouté à la liste', async () => {
    render(<Prix surAjouterDevis={vi.fn()} brouillonDevisId="" />)
    fireEvent.change(screen.getByLabelText(/Produit cherché/), { target: { value: 'switch' } })
    fireEvent.click(screen.getByRole('button', { name: 'Chercher' }))
    fireEvent.click(await screen.findByRole('button', { name: /vu un prix/ }))
    fireEvent.change(screen.getByLabelText('Prix'), { target: { value: '1 250,50' } })
    outil.mockImplementationOnce(async () => ({
      offres: [{ ...OFFRES[0]!, designation: 'Switch vu', fournisseur: 'Fournisseur C' }],
    }))
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    expect(await screen.findByText('Switch vu')).toBeTruthy()
    expect(outil).toHaveBeenLastCalledWith('noter', {
      offres: [expect.objectContaining({
        designation: 'switch', fournisseur: 'Fournisseur C', prix: 1250.5,
        devise: 'XOF', taxe: 'inconnu', url: 'https://c.exemple.test/', lu_par: 'utilisateur',
      })],
    })
  })
})

// Lot 18-2 (patch B) : volet Tableur + défauts du vrai PC (aperçu A4,
// suivi, nos produits). Moteur : tableur.test.ts.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Tableur from './components/panneaux/Tableur'
import { afficherCelluleSuivi } from './components/panneaux/Suivi'
import { app } from './wails'

vi.mock('./wails', () => ({
  app: {
    TableurOutil: vi.fn(),
    TableurOuvrirPC: vi.fn(),
    IconeFichier: vi.fn(),
  },
}))

const outil = vi.mocked(app.TableurOutil)

beforeEach(() => {
  vi.clearAllMocks()
  outil.mockResolvedValue({})
  vi.mocked(app.IconeFichier).mockResolvedValue('')
})
afterEach(cleanup)

function rendre(props: Partial<Parameters<typeof Tableur>[0]> = {}) {
  const vue = render(
    <Tableur
      visible
      surDemanderSam={vi.fn()}
      propositionSam={null}
      surPropositionSamTraitee={vi.fn()}
      surCreerDevis={vi.fn()}
      {...props}
    />,
  )
  // Ruban replié au départ : ces essais portent sur ses boutons.
  fireEvent.click(screen.getByRole('button', { name: /Afficher les boutons/ }))
  return vue
}

describe('volet Tableur', () => {
  it('affiche grille, barre de formule, feuilles et outils', async () => {
    rendre()
    expect(screen.getByRole('grid')).toBeTruthy()
    expect(screen.getByLabelText('Barre de formule')).toBeTruthy()
    expect(screen.getByRole('button', { name: /Somme automatique/ })).toBeTruthy()
    expect(screen.getByRole('button', { name: /Créer un devis/ })).toBeTruthy()
    expect(document.querySelector('.tableur-entete-col')?.textContent).toContain('A')
    await waitFor(() => expect(outil).toHaveBeenCalledWith('brouillon-lire', { id: 'volet-tableur' }))
  })

  it('saisie et formule calculée par le code', async () => {
    rendre()
    const barre = screen.getByLabelText('Barre de formule')
    fireEvent.change(barre, { target: { value: '10' } })
    fireEvent.keyDown(barre, { key: 'Enter' })
    // A2 sélectionnée après Entrée ; on y met une formule sur A1.
    const barre2 = screen.getByLabelText('Barre de formule')
    fireEvent.change(barre2, { target: { value: '=A1*2' } })
    fireEvent.keyDown(barre2, { key: 'Enter' })
    await waitFor(() =>
      expect(document.querySelector('[data-ref="A2"]')?.textContent).toBe('20'),
    )
  })

  it('clavier : flèches, Suppr, annuler', async () => {
    rendre()
    const grille = screen.getByRole('grid')
    fireEvent.keyDown(grille, { key: 'ArrowDown' })
    expect(screen.getByLabelText('Cellule sélectionnée').textContent).toBe('A2')
    fireEvent.keyDown(grille, { key: 'Tab' })
    expect(screen.getByLabelText('Cellule sélectionnée').textContent).toBe('B2')
    fireEvent.keyDown(grille, { key: '5' })
    const edition = screen.getByLabelText('Éditer B2')
    fireEvent.keyDown(edition, { key: 'Enter' })
    await waitFor(() =>
      expect(document.querySelector('[data-ref="B2"]')?.textContent).toBe('5'),
    )
    fireEvent.keyDown(grille, { key: 'z', ctrlKey: true })
    await waitFor(() =>
      expect(document.querySelector('[data-ref="B2"]')?.textContent).toBe(''),
    )
  })

  it('proposition SAM surlignée, acceptée seulement sur clic', async () => {
    const traitee = vi.fn()
    const { rerender } = rendre({ surPropositionSamTraitee: traitee })
    rerender(
      <Tableur
        visible
        surDemanderSam={vi.fn()}
        propositionSam='{"cellules":{"A1":"=SOMME(B1:B2)"}}'
        surPropositionSamTraitee={traitee}
        surCreerDevis={vi.fn()}
      />,
    )
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Accepter' })).toBeTruthy(),
    )
    fireEvent.click(screen.getByRole('button', { name: 'Accepter' }))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Annuler la proposition/ })).toBeTruthy(),
    )
  })

  it('modèle devis : formules vivantes TVA', async () => {
    rendre()
    fireEvent.click(screen.getByRole('tab', { name: 'Fichier' }))
    fireEvent.change(screen.getByLabelText('Nouveau classeur'), {
      target: { value: 'devis' },
    })
    await waitFor(() => expect(screen.getByText(/Total TTC/)).toBeTruthy())
  })
})

describe('défauts du vrai PC', () => {
  it('suivi : date 26/12/2026 et document sans .json', () => {
    expect(afficherCelluleSuivi('date', 'date', '2026-12-26')).toBe('26/12/2026')
    expect(afficherCelluleSuivi('document', undefined, 'devis-1.json')).toBe('devis-1')
    expect(afficherCelluleSuivi('client', undefined, 'Exemple')).toBe('Exemple')
  })
})

describe('tri sûr et A:A à l’écran (points 6-8)', () => {
  const classeurBrouillon = (cellules: Record<string, unknown>) => ({
    classeur: {
      feuilles: [{ nom: 'Feuille1', cellules }],
      feuilleActive: 0,
    },
    nom: 'Test',
  })

  it('tri refusé : explication affichée, rien n’a bougé', async () => {
    outil.mockImplementation(async (commande: string) =>
      commande === 'brouillon-lire'
        ? classeurBrouillon({
          A1: { v: 'Article' }, B1: { v: 'Qté' }, C1: { v: 'Prix' },
          A2: { v: 'datte' }, B2: { v: 2 }, C2: { v: 100 },
          D2: { f: 'B3*C2' },
          A3: { v: 'Avocat' }, B3: { v: 3 }, C3: { v: 500 },
          D3: { f: 'B3*C3' },
        })
        : {})
    rendre()
    await waitFor(() => expect(screen.getByText('datte')).toBeTruthy())
    fireEvent.click(screen.getByRole('tab', { name: 'Données' }))
    fireEvent.click(screen.getByRole('button', { name: /Trier A/ }))
    await waitFor(() =>
      expect(screen.getByText(/Tri refusé.*autre ligne/)).toBeTruthy())
    expect(document.querySelector('[data-ref="A2"]')?.textContent).toBe('datte')
  })

  it('A:A : dernière valeur affichée avec avertissement', async () => {
    outil.mockImplementation(async (commande: string) =>
      commande === 'brouillon-lire'
        ? classeurBrouillon({
          A2: { v: 100 },
          B1: { v: 12345, f: 'SOMME(A:A)', f_excel: 'SUM(A:A)' },
        })
        : {})
    rendre()
    await waitFor(() =>
      expect(document.querySelector('[data-ref="B1"]')?.textContent)
        .toContain('12'))
    fireEvent.mouseDown(document.querySelector('[data-ref="B1"]')!)
    await waitFor(() =>
      expect(screen.getByText(/conservée telle quelle/)).toBeTruthy())
  })
})

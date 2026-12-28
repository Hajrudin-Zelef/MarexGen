// Lot 18-6 : fiche technique dans le volet Documents — carte
// Commercial, formulaire produits/options/accessoires/sections
// (ajouter, retirer, déplacer), photo par le sélecteur Windows.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Documents from './components/panneaux/Documents'
import { app } from './wails'

vi.mock('./wails', () => ({
  app: {
    DocumentsOutil: vi.fn(),
    DocumentsImporterSuivi: vi.fn(),
    IconeFichier: vi.fn(async () => ''),
    ChoisirFichiers: vi.fn(async () => [
      { nom: 'produit.jpg', chemin: 'C:\\photos\\produit.jpg', taille: 10 },
    ]),
  },
}))

const outil = vi.mocked(app.DocumentsOutil)

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
  outil.mockImplementation(async (commande: string) => {
    switch (commande) {
      case 'liste':
        return { documents: [], clients: [], annees: [], avertissements: [] }
      case 'brouillons-lister':
        return { brouillons: [] }
      case 'clients-lister':
        return { clients: [] }
      case 'formulaire':
        return {
          type: 'fiche_technique',
          nom: 'Fiche technique',
          champs: [
            { cle: 'titre', libelle: 'Titre de la fiche', genre: 'texte', obligatoire: true },
            { cle: 'client.nom', libelle: 'Nom du client', genre: 'texte', obligatoire: true },
            { cle: 'date', libelle: 'Date', genre: 'date', obligatoire: true },
          ],
          tableaux: [],
        }
      case 'apercu-donnees':
        return { html: '<html><body>Aperçu</body></html>', manquants: [] }
      case 'brouillon-ecrire':
        return { brouillon: { id: 'b1', version: 1 } }
      case 'signature-cachet-lire':
        return { signature: { present: false }, cachet: { present: false } }
      default:
        return {}
    }
  })
})

afterEach(() => cleanup())

describe('lot 18-6 : fiche technique', () => {
  it('carte, produits, options, accessoires, sections et photo', async () => {
    render(
      <Documents
        visible
        surLireDocument={vi.fn()}
        surOuvrirAvec={vi.fn()}
        surAfficherDossier={vi.fn()}
        surDemanderSam={vi.fn()}
        propositionSam={null}
        surPropositionSamTraitee={vi.fn()}
      />,
    )
    fireEvent.click(
      await screen.findByRole('button', { name: /Fiche technique/ }),
    )
    expect(await screen.findByLabelText(/Titre de la fiche/)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Ajouter un produit' }))
    expect(await screen.findByText('Produit 1')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter un produit' }))
    expect(await screen.findByText('Produit 2')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Monter le produit 2' }))
    fireEvent.click(screen.getByRole('button', { name: 'Retirer le produit 1' }))
    await waitFor(() =>
      expect(screen.queryByText('Produit 2')).toBeNull(),
    )

    fireEvent.click(
      screen.getAllByRole('button', { name: 'Ajouter une photo' })[0] as HTMLElement,
    )
    await waitFor(() => expect(app.ChoisirFichiers).toHaveBeenCalled())
    expect(await screen.findByText('produit.jpg')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Ajouter une option' }))
    expect(await screen.findByText('Option A')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter un critère' }))
    expect(await screen.findByLabelText('Critère 1')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Ajouter un accessoire' }))
    expect(await screen.findByText('Accessoire 1')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter une section' }))
    expect(await screen.findByText('Section 1')).toBeTruthy()
  })
})

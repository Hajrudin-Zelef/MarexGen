// Lot 18-2 F : signature et cachet — logique pure (fond transparent,
// cadre, largeur), page deux volets, cases décochées par défaut dans
// le formulaire Documents, marque dans la liste, Insertion Tableur.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  bornerCadre,
  bornerLargeurMm,
  cadrePixels,
  fondBlancTransparent,
  tailleReduite,
} from './signature'
import SignatureCachet from './components/panneaux/SignatureCachet'
import Documents from './components/panneaux/Documents'
import { app } from './wails'

vi.mock('./wails', () => ({
  app: {
    DocumentsOutil: vi.fn(),
    DocumentsImporterSuivi: vi.fn(),
    IconeFichier: vi.fn(),
    DocumentsLire: vi.fn(),
    DocumentsEnregistrer: vi.fn(),
    DocumentsVierge: vi.fn(),
    DocumentsChoisirLogo: vi.fn(),
    DocumentsImporterTheme: vi.fn(),
  },
}))

const outil = vi.mocked(app.DocumentsOutil)

const ABSENT = {
  present: false, abime: false, largeur_mm: 45,
  largeur_px: 0, hauteur_px: 0, image: '',
}
const PRESENT = {
  present: true, abime: false, largeur_mm: 45,
  largeur_px: 400, hauteur_px: 120,
  image: 'data:image/png;base64,iVBORw0KGgo=',
}

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
  vi.mocked(app.IconeFichier).mockResolvedValue('')
})

afterEach(() => cleanup())

describe('logique pure', () => {
  it('fond blanc transparent : blanc part, encre et cachet gardés', () => {
    const pixels = new Uint8ClampedArray([
      255, 255, 255, 255,   // blanc pur
      29, 63, 174, 255,     // encre bleue
      176, 48, 58, 255,     // cachet rouge
      240, 240, 240, 255,   // blanc cassé de photo
    ])
    fondBlancTransparent(pixels, 60)
    expect(pixels[3]).toBe(0)
    expect(pixels[7]).toBeGreaterThan(200)
    expect(pixels[4]).toBeLessThan(80)          // toujours bleu
    expect(pixels[6]).toBeGreaterThan(140)
    expect(pixels[11]).toBeGreaterThan(180)     // toujours rouge
    expect(pixels[8]).toBeGreaterThan(140)
    expect(pixels[15]).toBe(0)
    const intact = new Uint8ClampedArray([255, 255, 255, 255])
    fondBlancTransparent(intact, 0)
    expect([...intact]).toEqual([255, 255, 255, 255])
  })

  it('cadre borné, pixels, taille réduite, largeur mm', () => {
    expect(bornerCadre({ x: 0.9, y: -1, largeur: 0.5, hauteur: 2 }))
      .toEqual({ x: 0.5, y: 0, largeur: 0.5, hauteur: 1 })
    expect(cadrePixels({ x: 0.25, y: 0.5, largeur: 0.5, hauteur: 0.25 }, 800, 400))
      .toEqual({ x: 200, y: 200, largeur: 400, hauteur: 100 })
    expect(tailleReduite(2400, 1200, 1200)).toEqual({ largeur: 1200, hauteur: 600 })
    expect(tailleReduite(300, 100, 1200)).toEqual({ largeur: 300, hauteur: 100 })
    expect(bornerLargeurMm(500, 45)).toBe(90)
    expect(bornerLargeurMm(2, 45)).toBe(20)
    expect(bornerLargeurMm(NaN, 45)).toBe(45)
  })
})

describe('page Signature et cachet', () => {
  it('deux volets, aide, cachet en import seulement', async () => {
    outil.mockResolvedValue({
      signature: ABSENT,
      cachet: { ...ABSENT, largeur_mm: 50 },
    })
    render(<SignatureCachet />)
    expect(await screen.findByText(/pas une signature électronique certifiée/))
      .toBeTruthy()
    expect(screen.getByRole('region', { name: 'Signature' })).toBeTruthy()
    const cachet = screen.getByRole('region', { name: 'Cachet' })
    expect(cachet.querySelector('canvas')).toBeNull()
    expect(screen.getByLabelText('Cadre pour dessiner ta signature')).toBeTruthy()
    expect(screen.getByRole('radio', { name: /Bleu/ })).toBeTruthy()
    expect(screen.getByRole('radio', { name: /Noir/ })).toBeTruthy()
    expect((screen.getByRole('button', {
      name: 'Annuler le dernier trait',
    }) as HTMLButtonElement).disabled).toBe(true)
    expect(screen.getAllByRole('button', { name: 'Choisir une image…' }))
      .toHaveLength(2)
  })

  it('faux PNG importé : message clair, rien enregistré', async () => {
    outil.mockResolvedValue({ signature: ABSENT, cachet: ABSENT })
    const { container } = render(<SignatureCachet />)
    await screen.findByText(/Aucune signature/)
    const entree = container.querySelectorAll('input[type="file"]')[1]
    const faux = new File(['ceci est du texte'], 'cachet.png', {
      type: 'image/png',
    })
    fireEvent.change(entree as Element, { target: { files: [faux] } })
    expect(await screen.findByText(/vraie image/)).toBeTruthy()
    expect(outil).not.toHaveBeenCalledWith(
      'signature-cachet-enregistrer', expect.anything())
  })

  it('supprimer demande confirmation, « Non » par défaut', async () => {
    outil.mockImplementation(async (commande: string) => {
      if (commande === 'signature-cachet-supprimer') {
        return { signature: ABSENT, cachet: ABSENT }
      }
      return { signature: PRESENT, cachet: ABSENT }
    })
    render(<SignatureCachet />)
    fireEvent.click(await screen.findByRole('button', {
      name: 'Supprimer la signature',
    }))
    const non = await screen.findByRole('button', { name: 'Non, garder' })
    await waitFor(() => expect(document.activeElement).toBe(non))
    fireEvent.click(non)
    expect(outil).not.toHaveBeenCalledWith(
      'signature-cachet-supprimer', expect.anything())
    fireEvent.click(screen.getByRole('button', {
      name: 'Supprimer la signature',
    }))
    fireEvent.click(await screen.findByRole('button', { name: 'Supprimer' }))
    await waitFor(() => expect(outil).toHaveBeenCalledWith(
      'signature-cachet-supprimer', { genre: 'signature', confirme: true }))
  })
})

describe('documents : cases et marque', () => {
  function brancher() {
    outil.mockImplementation(async (commande: string, args: any) => {
      switch (commande) {
        case 'liste':
          return {
            documents: [{
              type: 'devis', titre: 'Devis DEV2027-001 — Client Exemple',
              date: '2027-01-05', version_doc: 1,
              signe: { signature: true, cachet: true },
              chemin_json: 'C:\\data\\devis.json',
              chemin_pdf: 'C:\\data\\devis.pdf',
              chemin_word: '', chemin_excel: '',
              fichiers: { pdf: { id: 'p1', nom: 'devis.pdf', taille: 10, chemin: 'C:\\data\\devis.pdf' } },
            }],
            clients: [], annees: [2027], avertissements: [],
          }
        case 'brouillons-lister':
          return { brouillons: [] }
        case 'clients-lister':
          return { clients: [] }
        case 'formulaire':
          return {
            type: 'devis', nom: 'Devis',
            champs: [
              { cle: 'client.nom', libelle: 'Nom du client', genre: 'texte', obligatoire: true },
              { cle: 'date', libelle: 'Date du devis', genre: 'date', obligatoire: true },
            ],
            tableaux: [{
              cle: 'lignes', libelle: 'Lignes du devis', obligatoire: true,
              colonnes: [
                { cle: 'designation', libelle: 'Désignation', genre: 'texte' },
                { cle: 'quantite', libelle: 'Qté', genre: 'nombre' },
                { cle: 'prix_unitaire', libelle: 'Prix unitaire HT', genre: 'nombre' },
                { cle: 'total_ht', libelle: 'Total HT', genre: 'calcule' },
              ],
            }],
          }
        case 'signature-cachet-lire':
          return { signature: PRESENT, cachet: PRESENT }
        case 'apercu-donnees':
          return { html: '<html><body>Aperçu</body></html>', manquants: [] }
        case 'brouillon-ecrire':
          return { brouillon: { id: 'b1', version: 1 } }
        case 'brouillon-supprimer':
          return { supprime: true }
        case 'creer':
          return {
            titre: 'Devis DEV2027-002 — Client Exemple',
            chemin_json: 'C:\\data\\devis2.json',
            signe: { signature: Boolean(args._signature), cachet: Boolean(args._cachet) },
            fichiers: {},
            avertissements: [],
          }
        default:
          return {}
      }
    })
  }

  it('marque signée, cases décochées, génération signée puis décochées', async () => {
    brancher()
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
    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    expect(await screen.findByText('Signé · cachet')).toBeTruthy()
    // Page ouverte depuis le petit menu de Documents.
    expect(screen.getByRole('tab', { name: 'Signature' })).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Nouveau' }))
    fireEvent.click(screen.getByRole('button', { name: 'Devis' }))
    const caseSignature = await screen.findByLabelText(/Ajouter ma signature/)
    const caseCachet = screen.getByLabelText(/Ajouter le cachet/)
    expect((caseSignature as HTMLInputElement).checked).toBe(false)
    expect((caseCachet as HTMLInputElement).checked).toBe(false)
    fireEvent.click(caseSignature)
    fireEvent.change(screen.getByLabelText(/Nom du client/), {
      target: { value: 'Client Exemple' },
    })
    fireEvent.change(screen.getByLabelText(/Désignation ligne 1/), {
      target: { value: 'Article exemple' },
    })
    fireEvent.change(screen.getByLabelText(/Prix unitaire HT ligne 1/), {
      target: { value: '1000' },
    })
    const generer = screen.getByRole('button', { name: 'Générer' })
    await waitFor(() => expect((generer as HTMLButtonElement).disabled).toBe(false))
    fireEvent.click(generer)
    await waitFor(() => expect(outil).toHaveBeenCalledWith(
      'creer', expect.objectContaining({ _signature: true })))
    const appel = outil.mock.calls.find(([c]) => c === 'creer')
    expect(appel?.[1]).not.toHaveProperty('_cachet')
    // Après génération, les cases se décochent toutes seules.
    await waitFor(() =>
      expect((screen.getByLabelText(/Ajouter ma signature/) as HTMLInputElement)
        .checked).toBe(false))
  })
})

// Lot 18-1 (patch A) : carte document du chat et section
// Paramètres > Documents (saisie minimale, Imprimer vierge).
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'

vi.mock('./wails', () => ({
  app: {
    DocumentsLire: vi.fn(),
    DocumentsEnregistrer: vi.fn(),
    DocumentsVierge: vi.fn(),
    DocumentsChoisirLogo: vi.fn(),
    DocumentsImporterTheme: vi.fn(),
    DocumentsOutil: vi.fn(async () => ({ sites: [] })),
    DocumentsImporterSuivi: vi.fn(),
    IconeFichier: vi.fn(async () => ''),
  },
  souscrire: vi.fn(),
  surDepotFichiers: vi.fn(),
}))

import { app } from './wails'
import { carteDocumentDe, extraireCartesFichier } from './pieces'
import CarteDocument from './components/CarteDocument'
import ParametresDocuments from './components/panneaux/ParametresDocuments'

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

const SOURCE =
  '{"type":"document","titre":"Devis DEV2027-001","pdf":"C:\\\\data\\\\devis.pdf",' +
  '"word":"C:\\\\data\\\\devis.docx","dossier":"C:\\\\data"}'

describe('lot 18-1 : carte document', () => {
  it('reconnaît la carte et extrait pdf + word', () => {
    const carte = carteDocumentDe(SOURCE)
    expect(carte?.titre).toBe('Devis DEV2027-001')
    expect(carte?.pdf).toBe('C:\\data\\devis.pdf')
    expect(carte?.word).toBe('C:\\data\\devis.docx')
    expect(extraireCartesFichier(`Voici.\n:::carte ${SOURCE} :::`)).toEqual([
      'C:\\data\\devis.pdf',
      'C:\\data\\devis.docx',
    ])
    expect(carteDocumentDe('{"type":"fichier","chemin":"x"}')).toBeNull()
  })

  it('boutons Lire, Word, PDF, Ouvrir le dossier', () => {
    const surApercu = vi.fn()
    const surOuvrir = vi.fn()
    const surDossier = vi.fn()
    render(
      <CarteDocument
        source={SOURCE}
        fichiersConnus={{
          'C:\\data\\devis.pdf': { id: 'pdf1', nom: 'devis.pdf', taille: 10 },
          'C:\\data\\devis.docx': { id: 'word1', nom: 'devis.docx', taille: 10 },
        }}
        surApercuFichier={surApercu}
        surOuvrirAvec={surOuvrir}
        surAfficherDossier={surDossier}
      />,
    )
    expect(screen.getByText('Devis DEV2027-001')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Lire' }))
    expect(surApercu).toHaveBeenCalledWith(
      expect.objectContaining({ id: 'pdf1' }),
    )
    fireEvent.click(screen.getByRole('button', { name: 'Word' }))
    expect(surOuvrir).toHaveBeenCalledWith(
      expect.objectContaining({ id: 'word1' }),
    )
    fireEvent.click(screen.getByRole('button', { name: 'PDF' }))
    expect(surOuvrir).toHaveBeenCalledWith(
      expect.objectContaining({ id: 'pdf1' }),
    )
    fireEvent.click(screen.getByRole('button', { name: 'Ouvrir le dossier' }))
    expect(surDossier).toHaveBeenCalled()
  })
})

const ETAT = {
  reglages: {
    version: 1,
    theme: {},
    societe: { nom: 'Votre entreprise', logo: '' },
    service: { nom: 'Votre service', email: 'Votre e-mail' },
    responsable: { nom: 'Responsable du service', fonction: '', email: '' },
    devis: { prefixe: 'DEV' },
  },
  annee: 2027,
  prochain_numero: 'DEV2027-007',
  types: [
    { type: 'devis', nom: 'Devis' },
    { type: 'intervention', nom: "Fiche d'intervention" },
  ],
  avertissements: [],
}

describe('lot 18-1 : Paramètres Documents', () => {
  it('affiche société/service/responsable et le prochain numéro', async () => {
    vi.mocked(app.DocumentsLire).mockResolvedValue(ETAT)
    render(<ParametresDocuments />)
    expect(await screen.findByText('DEV2027-007')).toBeTruthy()
    expect(screen.getByDisplayValue('Votre entreprise')).toBeTruthy()
    expect(screen.getByDisplayValue('Votre service')).toBeTruthy()
    expect(screen.getByDisplayValue('DEV')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Modèles' }))
    expect(screen.getByRole('button', { name: 'Imprimer vierge' })).toBeTruthy()
  })

  it('enregistre et imprime un vierge dans l’aperçu', async () => {
    vi.mocked(app.DocumentsLire).mockResolvedValue(ETAT)
    vi.mocked(app.DocumentsEnregistrer).mockResolvedValue(ETAT)
    vi.mocked(app.DocumentsVierge).mockResolvedValue({
      fichier: { id: 'v1', nom: 'Vierge_Devis.pdf', taille: 10, chemin: 'C:\\data\\Vierge_Devis.pdf' },
    })
    const surLire = vi.fn()
    render(<ParametresDocuments surLireDocument={surLire} />)
    await screen.findByText('DEV2027-007')
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    await waitFor(() => expect(app.DocumentsEnregistrer).toHaveBeenCalled())
    const envoi = vi.mocked(app.DocumentsEnregistrer).mock.calls[0]?.[0] as {
      prochain_numero?: number
    }
    expect(envoi.prochain_numero).toBe(7)
    fireEvent.click(screen.getByRole('tab', { name: 'Modèles' }))
    fireEvent.click(screen.getByRole('button', { name: 'Imprimer vierge' }))
    await waitFor(() =>
      expect(surLire).toHaveBeenCalledWith(
        expect.objectContaining({ id: 'v1', nom: 'Vierge_Devis.pdf' }),
      ),
    )
  })

  it('avertissement modèle abîmé affiché', async () => {
    vi.mocked(app.DocumentsLire).mockResolvedValue({
      ...ETAT,
      avertissements: ['Le modèle « Devis » est abîmé : le modèle d’origine est utilisé.'],
    })
    render(<ParametresDocuments />)
    expect(await screen.findByRole('alert')).toBeTruthy()
  })
})

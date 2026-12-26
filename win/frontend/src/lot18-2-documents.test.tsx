// Lot 18-2 (patch A) : volet Documents, suivi, icônes, corrections
// 5 (Paramètres), 6 (Imprimer) et 7 (icônes avec extension écrite).
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  appliquerOperationLigne,
  champsManquants,
  extrairePropositionDocument,
  masquerPropositionDocument,
  totauxDevis,
  type SchemaFormulaire,
} from './documents'
import IconeFichier from './components/IconeFichier'
import CarteDocument from './components/CarteDocument'
import Documents from './components/panneaux/Documents'
import ParametresDocuments from './components/panneaux/ParametresDocuments'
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
const icone = vi.mocked(app.IconeFichier)

const SCHEMA_DEVIS: SchemaFormulaire = {
  type: 'devis',
  nom: 'Devis',
  champs: [
    { cle: 'client.nom', libelle: 'Nom du client', genre: 'texte', obligatoire: true },
    { cle: 'date', libelle: 'Date du devis', genre: 'date', obligatoire: true },
    { cle: 'objet', libelle: 'Objet', genre: 'texte_long', obligatoire: false },
  ],
  tableaux: [
    {
      cle: 'lignes',
      libelle: 'Lignes du devis',
      obligatoire: true,
      colonnes: [
        { cle: 'designation', libelle: 'Désignation', genre: 'texte' },
        { cle: 'quantite', libelle: 'Qté', genre: 'nombre' },
        { cle: 'prix_unitaire', libelle: 'Prix unitaire HT', genre: 'nombre' },
        { cle: 'total_ht', libelle: 'Total HT', genre: 'calcule' },
      ],
    },
  ],
}

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear() // point 12 : dernier onglet persisté, repartir propre
  icone.mockResolvedValue('')
})

afterEach(() => cleanup())

describe('logique du volet', () => {
  it('totaux en direct, mêmes règles que le code', () => {
    const totaux = totauxDevis({
      tva_pct: 18,
      lignes: [
        { designation: 'A', quantite: 3, prix_unitaire: 333 },
        { designation: 'B', quantite: 1, prix_unitaire: 10000, remise_pct: 10 },
      ],
    })
    expect(totaux.lignes).toEqual([999, 9000])
    expect(totaux.totalHt).toBe(9999)
    expect(totaux.montantTva).toBe(1800)
    expect(totaux.totalTtc).toBe(11799)
  })

  it('40 lignes', () => {
    const totaux = totauxDevis({
      lignes: Array.from({ length: 40 }, (_, i) => ({
        designation: `Article ${i}`,
        quantite: 1,
        prix_unitaire: 1000,
      })),
    })
    expect(totaux.totalHt).toBe(40000)
    expect(totaux.totalTtc).toBe(47200)
  })

  it('obligatoires vides signalés', () => {
    const manquants = champsManquants(SCHEMA_DEVIS, { lignes: [{}] })
    expect(manquants.map((m) => m.cle)).toEqual([
      'client.nom',
      'date',
      'lignes.0.designation',
    ])
  })

  it('ajouter, retirer, déplacer, copier une ligne', () => {
    const vide = () => ({ designation: '' })
    let lignes: any[] = [{ designation: 'A' }, { designation: 'B' }]
    lignes = appliquerOperationLigne(lignes, { genre: 'copier', index: 0 }, vide)
    expect(lignes.map((l) => l.designation)).toEqual(['A', 'A', 'B'])
    lignes = appliquerOperationLigne(lignes, { genre: 'deplacer', index: 2, sens: -1 }, vide)
    expect(lignes.map((l) => l.designation)).toEqual(['A', 'B', 'A'])
    lignes = appliquerOperationLigne(lignes, { genre: 'retirer', index: 0 }, vide)
    expect(lignes.map((l) => l.designation)).toEqual(['B', 'A'])
    lignes = appliquerOperationLigne(lignes, { genre: 'ajouter' }, vide)
    expect(lignes).toHaveLength(3)
  })

  it('proposition SAM extraite et masquée dans le chat', () => {
    const texte =
      'Voici.\n:::proposition-document\nTexte proposé.\n:::\n'
    expect(extrairePropositionDocument(texte)).toBe('Texte proposé.')
    expect(masquerPropositionDocument(texte)).toBe('Voici.')
  })
})

describe('icônes fichier (correction 7)', () => {
  it('sans icône Windows : extension écrite, jamais un carré vide', async () => {
    render(<IconeFichier extension=".docx" taille={22} />)
    expect(await screen.findByText('DOCX')).toBeTruthy()
  })

  it('icône Windows affichée quand Go la rend', async () => {
    icone.mockResolvedValue('data:image/png;base64,iVBORw0KGgo=')
    const { container } = render(<IconeFichier extension=".pdf" taille={22} />)
    await waitFor(() =>
      expect(container.querySelector('img.icone-fichier')).toBeTruthy(),
    )
    expect(icone).toHaveBeenCalledWith('.pdf', expect.any(Number))
  })

  it('carte document : icônes et texte des boutons, Excel compris', async () => {
    const source =
      ':::carte {"type":"document","titre":"Devis DEV2027-001","pdf":"C:\\\\d\\\\a.pdf","word":"C:\\\\d\\\\a.docx","excel":"C:\\\\d\\\\a.xlsx","dossier":"C:\\\\d"} :::'
    render(
      <CarteDocument
        source={source}
        fichiersConnus={{
          'C:\\d\\a.pdf': { id: '1', nom: 'a.pdf', taille: 1 },
          'C:\\d\\a.docx': { id: '2', nom: 'a.docx', taille: 1 },
          'C:\\d\\a.xlsx': { id: '3', nom: 'a.xlsx', taille: 1 },
        }}
      />,
    )
    for (const libelle of ['Lire', 'Word', 'PDF', 'Excel', 'Ouvrir le dossier']) {
      expect(screen.getByRole('button', { name: new RegExp(libelle) })).toBeTruthy()
    }
    expect(await screen.findByText('XLSX')).toBeTruthy()
    expect(await screen.findByText('DOSSIER')).toBeTruthy()
  })
})

describe('volet Documents', () => {
  function brancherOutil() {
    outil.mockImplementation(async (commande: string) => {
      switch (commande) {
        case 'liste':
          return {
            documents: [
              {
                type: 'devis',
                titre: 'Devis DEV2027-001 — Client Test',
                date: '2027-01-05',
                version_doc: 1,
                chemin_json: 'C:\\data\\devis.json',
                chemin_pdf: 'C:\\data\\devis.pdf',
                chemin_word: '',
                chemin_excel: '',
                fichiers: {
                  pdf: { id: 'p1', nom: 'devis.pdf', taille: 10, chemin: 'C:\\data\\devis.pdf' },
                },
              },
            ],
            clients: ['Client Test'],
            annees: [2027],
            avertissements: [],
          }
        case 'brouillons-lister':
          return { brouillons: [] }
        case 'clients-lister':
          return { clients: [{ nom: 'Client Test', contact: 'Mme Test', telephone: '0700', adresse: 'Rue' }] }
        case 'formulaire':
          return SCHEMA_DEVIS
        case 'apercu-donnees':
          return { html: '<html><body>Aperçu</body></html>', manquants: [] }
        case 'brouillon-ecrire':
          return { brouillon: { id: 'b1', version: 1 } }
        case 'creer':
          return {
            titre: 'Devis DEV2027-002 — Client Test',
            chemin_json: 'C:\\data\\devis2.json',
            fichiers: {
              pdf: { id: 'p2', nom: 'devis2.pdf', taille: 10, chemin: 'C:\\data\\devis2.pdf' },
              word: { id: 'w2', nom: 'devis2.docx', taille: 10, chemin: 'C:\\data\\devis2.docx' },
            },
            suivi: {
              proposee: {
                date: '2027-01-05',
                client: 'Client Test',
                travail: 'Objet',
                statut: 'À faire',
                montant: 2360,
                par_sam: true,
              },
            },
          }
        case 'suivi-lire':
          return {
            annee: 2027,
            annees: [2027],
            reglages: { ajouter_sans_demander: false },
            travaux: [],
            formations: [],
            certifications: [],
            resume: { par_statut: {}, par_mois: [], par_client: [] },
            avertissements: [],
          }
        default:
          return {}
      }
    })
  }

  it('liste, nouveau devis, formulaire, génération, proposition suivi', async () => {
    brancherOutil()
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
    expect(await screen.findByText(/DEV2027-001/)).toBeTruthy()
    expect(screen.getByRole('tab', { name: /Tableur/ })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Devis' }))
    const client = await screen.findByLabelText(/Nom du client/)
    fireEvent.change(client, { target: { value: 'Client Test' } })
    // Client connu : contact proposé automatiquement.
    fireEvent.change(screen.getByLabelText(/Désignation ligne 1/), {
      target: { value: 'Article' },
    })
    fireEvent.change(screen.getByLabelText(/Prix unitaire HT ligne 1/), {
      target: { value: '1000' },
    })
    expect(await screen.findByText(/Total TTC/)).toBeTruthy()
    const generer = screen.getByRole('button', { name: 'Générer' })
    await waitFor(() => expect((generer as HTMLButtonElement).disabled).toBe(false))
    fireEvent.click(generer)
    expect(await screen.findByText(/DEV2027-002/)).toBeTruthy()
    expect(screen.getByText(/ligne de suivi/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Voir la proposition' }))
    expect(await screen.findByText(/SAM propose d'ajouter au suivi/)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Accepter' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Refuser' })).toBeTruthy()
  })

  it('une frappe pendant l’enregistrement ne crée pas un second brouillon', async () => {
    brancherOutil()
    const normal = outil.getMockImplementation()!
    const ecrits: any[] = []
    let liberer: (v: unknown) => void = () => {}
    outil.mockImplementation(async (commande: string, args: any) => {
      if (commande !== 'brouillon-ecrire') return normal(commande, args)
      ecrits.push(args)
      if (ecrits.length === 1) await new Promise((r) => { liberer = r })
      return { brouillon: { id: 'b1', version: ecrits.length } }
    })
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
    fireEvent.click(await screen.findByRole('button', { name: 'Devis' }))
    const client = await screen.findByLabelText(/Nom du client/)
    fireEvent.change(client, { target: { value: 'A' } })
    await waitFor(() => expect(ecrits).toHaveLength(1), { timeout: 5000 })
    fireEvent.change(client, { target: { value: 'AB' } })
    await new Promise((r) => setTimeout(r, 2500))
    expect(ecrits).toHaveLength(1)
    liberer(null)
    await waitFor(() => expect(ecrits).toHaveLength(2), { timeout: 5000 })
    expect(ecrits[1].id).toBe('b1')
    expect(ecrits[1].donnees.client.nom).toBe('AB')
  }, 20000)

  it('obligatoires vides : Générer bloqué, clic pour y aller', async () => {
    brancherOutil()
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
    fireEvent.click(await screen.findByRole('button', { name: 'Devis' }))
    expect(await screen.findByText(/Il manque/)).toBeTruthy()
    const generer = screen.getByRole('button', { name: 'Générer' })
    expect((generer as HTMLButtonElement).disabled).toBe(true)
  })
})

describe('Paramètres > Documents (correction 5)', () => {
  it('style des autres pages, logo sans nom technique, Nos sites', async () => {
    vi.mocked(app.DocumentsLire).mockResolvedValue({
      reglages: {
        version: 1,
        theme: {},
        societe: { logo: 'logo-abc123.png', nom: 'Société Test' },
        service: {},
        responsable: {},
        devis: { prefixe: 'DEV' },
      },
      annee: 2027,
      prochain_numero: 'DEV2027-001',
      types: [{ type: 'devis', nom: 'Devis' }],
      avertissements: [],
    } as any)
    outil.mockResolvedValue({
      sites: [
        {
          id: 's1',
          adresse: 'https://boutique.example',
          nom: 'Boutique Test',
          usage: 'e-commerce',
          prix: 'ht',
        },
      ],
    })
    const { container } = render(<ParametresDocuments />)
    expect(await screen.findByText('Nos sites')).toBeTruthy()
    expect(screen.queryByText(/logo-abc123/)).toBeNull()
    expect(screen.getByText(/Un logo est enregistré/)).toBeTruthy()
    expect(container.querySelector('.documents-parametres')).toBeTruthy()
    expect(screen.getByDisplayValue('https://boutique.example')).toBeTruthy()
    expect(screen.getByLabelText('Prix HT ou TTC')).toBeTruthy()
  })
})

describe('relecture lot 18-2 A', () => {
  const RAPPORT: SchemaFormulaire = {
    type: 'rapport',
    nom: 'Rapport hebdomadaire',
    champs: [],
    tableaux: [
      {
        cle: 'lignes',
        libelle: 'Lignes',
        obligatoire: true,
        colonnes: [{ cle: 'travail', libelle: 'Travail', genre: 'texte' }],
      },
    ],
  }
  it('un rapport rempli ne réclame pas la désignation d’un devis', () => {
    expect(champsManquants(RAPPORT, { lignes: [{ travail: 'T' }] })).toEqual([])
    expect(champsManquants(RAPPORT, { lignes: [{ travail: '' }] })).toHaveLength(1)
  })
})

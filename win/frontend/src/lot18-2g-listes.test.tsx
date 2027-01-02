// Lot 18-2 G : listes — supprimer (corbeille, question Oui/Non, Non par
// défaut), affichage Détail/Liste/Miniatures, pages 10/50/100/200.
// Fausses données seulement.
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  choixListeValide,
  formaterTaille,
  paginer,
  tranchePage,
} from './listes'
import Documents from './components/panneaux/Documents'
import Suivi from './components/panneaux/Suivi'
import Memoire from './components/panneaux/Memoire'
import Taches from './components/panneaux/Taches'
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
    TableurOutil: vi.fn(),
    ClasseurLister: vi.fn(async () => ({ fiches: [], rayons: [], corbeille: [] })),
  },
}))

const outil = vi.mocked(app.DocumentsOutil)
const icone = vi.mocked(app.IconeFichier)

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
  icone.mockResolvedValue('')
})

afterEach(() => cleanup())

describe('logique pure des pages', () => {
  it('200 et 1 000 éléments, dernière page, liste vide, ≤ 10', () => {
    expect(paginer(200, 1, 50)).toMatchObject({
      page: 1, pages: 4, debut: 1, fin: 50, visible: true,
    })
    expect(paginer(1000, 20, 50)).toMatchObject({
      page: 20, pages: 20, debut: 951, fin: 1000,
    })
    expect(paginer(132, 1, 50)).toMatchObject({ debut: 1, fin: 50, pages: 3 })
    expect(paginer(0, 3, 50)).toMatchObject({
      page: 1, debut: 0, fin: 0, visible: false,
    })
    expect(paginer(10, 1, 50).visible).toBe(false)
    expect(paginer(11, 1, 10).visible).toBe(true)
  })

  it('suppression du dernier élément : page précédente, pas de page vide', () => {
    // 51 éléments, page 2 (1 élément) ; après suppression : 50, page 1.
    expect(paginer(50, 2, 50).page).toBe(1)
    expect(tranchePage(Array.from({ length: 50 }, (_, i) => i), 2, 50))
      .toHaveLength(50)
  })

  it('choix gardés validés, miniatures refusées sans image, taille', () => {
    expect(choixListeValide(null, true)).toEqual({
      affichage: 'liste', parPage: 50,
    })
    expect(choixListeValide({ affichage: 'miniatures', parPage: 33 }, false))
      .toEqual({ affichage: 'liste', parPage: 50 })
    expect(choixListeValide({ affichage: 'detail', parPage: 200 }, false))
      .toEqual({ affichage: 'detail', parPage: 200 })
    expect(formaterTaille(812)).toBe('812 o')
    expect(formaterTaille(45 * 1024)).toBe('45 Ko')
    expect(formaterTaille(1.2 * 1024 * 1024)).toBe('1,2 Mo')
  })
})

function docTest(i: number) {
  return {
    type: 'devis',
    nom_type: 'Devis',
    titre: `Devis DEV2027-${String(i + 1).padStart(3, '0')} — Client Test`,
    client: 'Client Test',
    objet: 'Objet test',
    date: '2027-01-05',
    annee: 2027,
    numero: `DEV2027-${String(i + 1).padStart(3, '0')}`,
    version_doc: 1,
    taille: 46080,
    cree_le: '2027-01-05T10:00:00',
    chemin_json: `/data/devis/2027/doc${i}.json`,
    chemin_word: `/data/devis/2027/doc${i}.docx`,
    chemin_pdf: '',
    chemin_excel: '',
    fichiers: {
      word: { id: `w${i}`, nom: `doc${i}.docx`, taille: 10, chemin: `/data/doc${i}.docx` },
    },
  }
}

function brancherDocuments(nombre: number, brouillons: any[] = []) {
  let documents = Array.from({ length: nombre }, (_, i) => docTest(i))
  outil.mockImplementation(async (commande: string, args: any) => {
    switch (commande) {
      case 'liste':
        return {
          documents: documents.filter(
            (d) =>
              !args?.recherche ||
              d.titre.toLowerCase().includes(String(args.recherche).toLowerCase()),
          ),
          clients: ['Client Test'],
          annees: [2027],
          avertissements: [],
        }
      case 'brouillons-lister':
        return { brouillons }
      case 'clients-lister':
        return { clients: [] }
      case 'document-supprimer':
        documents = documents.filter((d) => d.chemin_json !== args.chemin_json)
        return { supprime: true }
      case 'brouillon-supprimer':
        return { supprime: true }
      case 'document-miniature':
        return { html: '<html><body>Miniature test</body></html>' }
      default:
        return {}
    }
  })
  return () => documents
}

function rendreDocuments() {
  return render(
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
}

describe('Documents créés : pages, affichage, suppression', () => {
  it('200 documents : 50 au départ, pages, dernière, par page', async () => {
    brancherDocuments(200)
    rendreDocuments()
    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    expect(await screen.findByText(/DEV2027-001/)).toBeTruthy()
    expect(screen.getByText('1 à 50 sur 200')).toBeTruthy()
    expect(screen.queryByText(/DEV2027-051/)).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Page suivante' }))
    expect(await screen.findByText(/DEV2027-051/)).toBeTruthy()
    expect(screen.getByText('51 à 100 sur 200')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Dernière page' }))
    expect(screen.getByText('151 à 200 sur 200')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Première page' }))
    expect(screen.getByText('1 à 50 sur 200')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Éléments par page — des documents créés'), {
      target: { value: '10' },
    })
    expect(screen.getByText('1 à 10 sur 200')).toBeTruthy()
    // Recherche : retour à la page 1.
    fireEvent.click(screen.getByRole('button', { name: 'Page suivante' }))
    expect(screen.getByText('11 à 20 sur 200')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Rechercher un document'), {
      target: { value: 'DEV2027-199' },
    })
    expect(await screen.findByText(/DEV2027-199/)).toBeTruthy()
    await waitFor(() =>
      expect(screen.queryByText(/sur 200/)).toBeNull(),
    )
  })

  it('1 000 documents : seule la page est rendue', async () => {
    brancherDocuments(1000)
    rendreDocuments()
    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    expect(await screen.findByText('1 à 50 sur 1000')).toBeTruthy()
    expect(screen.getAllByRole('button', { name: /^Supprimer Devis/ }))
      .toHaveLength(50)
  })

  it('liste vide et ≤ 10 : menu Afficher en haut, pas de barre du bas', async () => {
    // Lot 18-1 B §4 : le menu est toujours visible en haut ; en bas,
    // « 1 à 50 sur 132 » et les flèches seulement au-delà de 10 lignes.
    brancherDocuments(0)
    rendreDocuments()
    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    expect(await screen.findByText('Aucun document pour ces filtres.'))
      .toBeTruthy()
    expect(screen.getByLabelText('Éléments par page — des documents créés'))
      .toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Page suivante' })).toBeNull()
    cleanup()
    brancherDocuments(10)
    rendreDocuments()
    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    expect(await screen.findByText(/DEV2027-010/)).toBeTruthy()
    expect(screen.getByLabelText('Éléments par page — des documents créés'))
      .toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Page suivante' })).toBeNull()
  })

  it('Détail : colonnes nom, type, client, date, taille', async () => {
    brancherDocuments(3)
    rendreDocuments()
    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    expect(await screen.findByText(/DEV2027-001/)).toBeTruthy()
    const groupe = screen.getByRole('group', {
      name: 'Affichage des documents créés',
    })
    fireEvent.click(within(groupe).getByRole('button', { name: 'Détail' }))
    for (const colonne of ['Nom', 'Type', 'Client', 'Date', 'Taille']) {
      expect(screen.getByRole('columnheader', { name: colonne })).toBeTruthy()
    }
    expect(screen.getAllByText('45 Ko').length).toBeGreaterThan(0)
    expect(screen.getAllByText('05/01/2027').length).toBeGreaterThan(0)
    // Choix gardé pour ce volet.
    expect(JSON.parse(localStorage.getItem('marexgen:liste:documents')!))
      .toMatchObject({ affichage: 'detail', parPage: 50 })
  })

  it('Miniatures : demandées seulement dans ce mode, puis en cache', async () => {
    brancherDocuments(2)
    rendreDocuments()
    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    expect(await screen.findByText(/DEV2027-001/)).toBeTruthy()
    expect(outil.mock.calls.some(([c]) => c === 'document-miniature'))
      .toBe(false)
    const groupe = screen.getByRole('group', {
      name: 'Affichage des documents créés',
    })
    fireEvent.click(within(groupe).getByRole('button', { name: 'Miniatures' }))
    await waitFor(() =>
      expect(
        outil.mock.calls.filter(([c]) => c === 'document-miniature'),
      ).toHaveLength(2),
    )
    expect(screen.getAllByTitle(/Miniature de Devis/)).toHaveLength(2)
    // Retour Liste puis Miniatures : cache, aucune nouvelle demande.
    fireEvent.click(within(groupe).getByRole('button', { name: 'Liste' }))
    fireEvent.click(within(groupe).getByRole('button', { name: 'Miniatures' }))
    expect(
      outil.mock.calls.filter(([c]) => c === 'document-miniature'),
    ).toHaveLength(2)
  })

  it('corbeille : question, Non par défaut, Oui supprime une version', async () => {
    const restants = brancherDocuments(2)
    rendreDocuments()
    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    const corbeilles = await screen.findAllByRole('button', {
      name: /^Supprimer Devis/,
    })
    fireEvent.click(corbeilles[0]!)
    const question = await screen.findByRole('alertdialog', {
      name: 'Supprimer ?',
    })
    expect(within(question).getByText(/corbeille de Windows/)).toBeTruthy()
    expect(within(question).getByText(/jamais réutilisé/)).toBeTruthy()
    // « Non » est le choix par défaut (focus), Échap ne change rien.
    expect(document.activeElement).toBe(
      within(question).getByRole('button', { name: 'Non' }),
    )
    fireEvent.click(within(question).getByRole('button', { name: 'Non' }))
    expect(restants()).toHaveLength(2)
    expect(
      outil.mock.calls.some(([c]) => c === 'document-supprimer'),
    ).toBe(false)
    fireEvent.click(
      (await screen.findAllByRole('button', { name: /^Supprimer Devis/ }))[0]!,
    )
    fireEvent.click(
      within(await screen.findByRole('alertdialog', { name: 'Supprimer ?' }))
        .getByRole('button', { name: 'Oui' }),
    )
    await waitFor(() => expect(restants()).toHaveLength(1))
    expect(outil).toHaveBeenCalledWith('document-supprimer', {
      chemin_json: '/data/devis/2027/doc0.json',
      confirme: true,
    })
    expect(await screen.findByText(/corbeille de Windows/)).toBeTruthy()
  })

  it('brouillon : corbeille à la place du bouton en toutes lettres', async () => {
    brancherDocuments(0, [
      {
        id: 'b1', type: 'devis', nom_type: 'Devis', client: 'Client Test',
        objet: 'Objet', modifie_le: '2027-01-05T10:00:00', base: '',
      },
    ])
    rendreDocuments()
    fireEvent.click(screen.getByRole('tab', { name: 'Brouillons' }))
    const corbeille = await screen.findByRole('button', {
      name: 'Supprimer Devis — Client Test · Objet',
    })
    expect(screen.queryByRole('button', { name: 'Supprimer' })).toBeNull()
    fireEvent.click(corbeille)
    fireEvent.click(
      within(await screen.findByRole('alertdialog', { name: 'Supprimer ?' }))
        .getByRole('button', { name: 'Oui' }),
    )
    await waitFor(() =>
      expect(outil).toHaveBeenCalledWith('brouillon-supprimer', {
        id: 'b1',
        confirme: true,
      }),
    )
  })
})

describe('Suivi, clients, mémoire, agenda', () => {
  it('suivi : recherche, détail/liste, corbeille avec question', async () => {
    const lignes = Array.from({ length: 60 }, (_, i) => ({
      id: `l${i}`, date: '2027-01-05', client: 'Client Test',
      travail: `Travail ${i}`, statut: 'À faire', montant: 1000,
    }))
    outil.mockImplementation(async (commande: string) => {
      if (commande === 'suivi-lire')
        return {
          annee: 2027, annees: [2027],
          reglages: { ajouter_sans_demander: false },
          travaux: lignes, formations: [], certifications: [],
          resume: { par_statut: {}, par_mois: [], par_client: [] },
          avertissements: [],
        }
      return { supprimee: lignes[0] }
    })
    render(<Suivi />)
    expect(await screen.findByText('Travail 0')).toBeTruthy()
    expect(screen.getByText('1 à 50 sur 60')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Rechercher dans le suivi'), {
      target: { value: 'Travail 59' },
    })
    expect(await screen.findByText('Travail 59')).toBeTruthy()
    expect(screen.queryByText('Travail 0')).toBeNull()
    fireEvent.change(screen.getByLabelText('Rechercher dans le suivi'), {
      target: { value: '' },
    })
    const corbeille = (await screen.findAllByRole('button', {
      name: /^Supprimer Travail/,
    }))[0]!
    fireEvent.click(corbeille)
    fireEvent.click(
      within(await screen.findByRole('alertdialog', { name: 'Supprimer ?' }))
        .getByRole('button', { name: 'Non' }),
    )
    expect(
      outil.mock.calls.some(([c]) => c === 'suivi-supprimer'),
    ).toBe(false)
  })

  it('clients : liste, détail, corbeille avec question', async () => {
    vi.mocked(app.DocumentsLire).mockResolvedValue({
      reglages: {
        societe: {}, service: {}, responsable: {}, devis: { prefixe: 'DEV' },
      },
      prochain_numero: 'DEV2027-001',
      annee: 2027,
      types: [],
      avertissements: [],
    } as any)
    outil.mockImplementation(async (commande: string) => {
      if (commande === 'sites-lire') return { sites: [] }
      if (commande === 'clients-lister')
        return {
          clients: [
            { id: 'c1', nom: 'Client Test', contact: 'Mme Test', telephone: '0700', adresse: 'Rue Test' },
          ],
        }
      return { supprime: true }
    })
    render(<ParametresDocuments />)
    expect(await screen.findByText('Client Test')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Clients' }))
    const groupe = screen.getByRole('group', { name: 'Affichage des clients' })
    expect(within(groupe).queryByRole('button', { name: 'Miniatures' }))
      .toBeNull()
    fireEvent.click(within(groupe).getByRole('button', { name: 'Détail' }))
    expect(screen.getByRole('columnheader', { name: 'Téléphone' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Supprimer Client Test' }))
    fireEvent.click(
      within(await screen.findByRole('alertdialog', { name: 'Supprimer ?' }))
        .getByRole('button', { name: 'Oui' }),
    )
    await waitFor(() =>
      expect(outil).toHaveBeenCalledWith('client-supprimer', {
        id: 'c1',
        confirme: true,
      }),
    )
  })

  it('mémoire et agenda : pages, recherche, pas de miniatures', async () => {
    const items = Array.from({ length: 60 }, (_, i) => `Souvenir ${i}`)
    render(
      <Memoire items={items} surMemoriser={vi.fn()} surOublier={vi.fn()} />,
    )
    fireEvent.click(screen.getByRole('tab', { name: 'Cette discussion' }))
    expect(screen.getByText('1 à 50 sur 60')).toBeTruthy()
    const groupe = screen.getByRole('group', { name: 'Affichage de la mémoire' })
    expect(within(groupe).queryByRole('button', { name: 'Miniatures' }))
      .toBeNull()
    fireEvent.change(screen.getByLabelText('Rechercher dans la mémoire'), {
      target: { value: 'Souvenir 59' },
    })
    expect(await screen.findByText('Souvenir 59')).toBeTruthy()
    // Le numéro reste celui de la liste complète.
    expect(screen.getByRole('button', { name: 'Oublier 60' })).toBeTruthy()
    cleanup()
    const taches = Array.from({ length: 60 }, (_, i) => ({
      id: `t${i}`, texte: `Tâche ${i}`, fait: false,
    }))
    render(
      <Taches
        taches={taches as any}
        resumeMatin={false}
        surAjouter={vi.fn()}
        surBasculer={vi.fn()}
        surSupprimer={vi.fn()}
        surResumeMatin={vi.fn()}
        surLancerResume={vi.fn()}
      />,
    )
    expect(screen.getByText('1 à 50 sur 60')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Dernière page' }))
    expect(screen.getByText('51 à 60 sur 60')).toBeTruthy()
  })
})

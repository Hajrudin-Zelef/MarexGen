// Lot 18-5 A (frontend) : contrats, devis de contrat, planning,
// relevé — volet Documents, éditeur de modèles (articles), préfixes
// CMT/CLM. Backend simulé : aucun nom réel, que des exemples neutres.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  excelDisponible,
  lireEtatContrat,
  lireProblemes,
  nouvelIdArticle,
  numeroArticle,
  releveCompteur,
  renvoisCasses,
  totauxDevis,
  TYPES_DOCUMENTS,
  type BlocModele,
  type SchemaFormulaire,
} from './documents'
import Documents from './components/panneaux/Documents'
import EditeurModeles from './components/panneaux/EditeurModeles'
import ParametresDocuments from './components/panneaux/ParametresDocuments'
import { app } from './wails'

vi.mock('./wails', () => ({
  app: {
    DocumentsOutil: vi.fn(),
    DocumentsImporterSuivi: vi.fn(),
    IconeFichier: vi.fn(async () => ''),
    DocumentsLire: vi.fn(),
    DocumentsEnregistrer: vi.fn(),
    DocumentsVierge: vi.fn(),
    DocumentsChoisirLogo: vi.fn(),
    DocumentsImporterTheme: vi.fn(),
  },
}))

const outil = vi.mocked(app.DocumentsOutil)

const SCHEMAS: Record<string, SchemaFormulaire> = {
  contrat_maintenance: {
    type: 'contrat_maintenance',
    nom: 'Contrat de maintenance',
    champs: [
      { cle: 'client.nom', libelle: 'Nom du client', genre: 'texte', obligatoire: true },
      { cle: 'date_debut', libelle: 'Date de début', genre: 'date', obligatoire: true },
      {
        cle: 'equipement_type', libelle: "Type d'équipement", genre: 'choix',
        obligatoire: false,
        options: [{ valeur: 'onduleurs', libelle: 'Onduleurs' }],
      },
    ],
    tableaux: [],
  },
  planning: {
    type: 'planning',
    nom: 'Planning annuel',
    champs: [
      { cle: 'client.nom', libelle: 'Nom du client', genre: 'texte', obligatoire: true },
    ],
    tableaux: [
      {
        cle: 'sites', libelle: 'Sites', obligatoire: true,
        colonnes: [
          { cle: 'site', libelle: 'Site', genre: 'texte' },
          { cle: 'janvier', libelle: 'Janvier', genre: 'date' },
        ],
      },
    ],
  },
  releve: {
    type: 'releve',
    nom: 'Relevé de compteur',
    champs: [
      { cle: 'client.nom', libelle: 'Nom du client', genre: 'texte', obligatoire: true },
    ],
    tableaux: [
      {
        cle: 'compteurs', libelle: 'Compteurs', obligatoire: true,
        colonnes: [
          { cle: 'ancien', libelle: 'Ancien relevé', genre: 'nombre' },
          { cle: 'nouveau', libelle: 'Nouveau relevé', genre: 'nombre' },
          { cle: 'copies', libelle: 'Copies faites', genre: 'calcule' },
          {
            cle: 'choix_compteur', libelle: 'Si nouveau plus petit', genre: 'choix',
            options: [{ valeur: 'remplace', libelle: 'Compteur remplacé' }],
          },
        ],
      },
    ],
  },
  devis_contrat: {
    type: 'devis_contrat',
    nom: 'Devis de contrat',
    champs: [
      { cle: 'client.nom', libelle: 'Nom du client', genre: 'texte', obligatoire: true },
    ],
    tableaux: [
      {
        cle: 'lignes', libelle: 'Lignes', obligatoire: true,
        colonnes: [
          { cle: 'designation', libelle: 'Désignation', genre: 'texte' },
          { cle: 'visites_par_an', libelle: 'Visites par an', genre: 'nombre' },
          { cle: 'quantite', libelle: 'Qté', genre: 'nombre' },
          { cle: 'prix_unitaire', libelle: 'Prix unitaire HT', genre: 'nombre' },
          { cle: 'total_ht', libelle: 'Total HT', genre: 'calcule' },
        ],
      },
    ],
  },
}

function mockBase(extra: Record<string, any> = {}) {
  outil.mockImplementation(async (commande: string, args: any) => {
    if (commande in extra) {
      const v = extra[commande]
      return typeof v === 'function' ? v(args) : v
    }
    switch (commande) {
      case 'liste':
        return { documents: [], clients: [], annees: [], avertissements: [] }
      case 'brouillons-lister':
        return { brouillons: [] }
      case 'clients-lister':
        return { clients: [] }
      case 'formulaire':
        return SCHEMAS[args.type] ?? {
          type: args.type, nom: args.type, champs: [], tableaux: [],
        }
      case 'apercu-donnees':
        return { html: '<html><body>Aperçu</body></html>' }
      case 'signature-cachet-lire':
        return { signature: { present: false }, cachet: { present: false } }
      case 'brouillon-ecrire':
        return { brouillon: { id: 'b1', version: 1 } }
      case 'brouillon-supprimer':
        return {}
      case 'creer':
        return { titre: 'Document créé', fichiers: {}, chemin_json: 'x.json' }
      default:
        return {}
    }
  })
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

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
})
afterEach(() => cleanup())

describe('logique pure 18-5 A', () => {
  it('11 types, Excel pour devis, devis de contrat et planning', () => {
    expect(TYPES_DOCUMENTS.map(([t]) => t)).toContain('contrat_maintenance')
    expect(TYPES_DOCUMENTS).toHaveLength(11)
    expect(excelDisponible('planning')).toBe(true)
    expect(excelDisponible('devis_contrat')).toBe(true)
    expect(excelDisponible('contrat_location')).toBe(false)
  })

  it('devis de contrat : visites × quantité × prix unitaire', () => {
    const t = totauxDevis(
      {
        tva_pct: 18,
        lignes: [
          { designation: 'Visites', visites_par_an: 4, quantite: 3, prix_unitaire: 10000 },
        ],
      },
      true,
    )
    expect(t.lignes).toEqual([120000])
    expect(t.totalTtc).toBe(141600)
    // Sans visites (devis ordinaire) : inchangé.
    expect(totauxDevis({ lignes: [{ quantite: 2, prix_unitaire: 500 }] }).totalHt).toBe(1000)
  })

  it('problèmes structurés ou texte, bloquants et avertissements', () => {
    const p = lireProblemes({
      erreur: 'Validation refusée',
      erreurs: [
        { champ: 'client.nom', message: 'Crochet restant dans le nom' },
        { champ: 'visites', message: 'Visite un dimanche', bloquant: false },
      ],
      avertissements: ['Jour férié noté dans ton agenda'],
    })
    expect(p.bloquants).toEqual([
      { champ: 'client.nom', message: 'Crochet restant dans le nom' },
    ])
    expect(p.avertissements.map((a) => a.message)).toEqual([
      'Visite un dimanche',
      'Jour férié noté dans ton agenda',
    ])
    expect(lireProblemes({ erreur: 'Texte simple' }).bloquants).toEqual([
      { message: 'Texte simple' },
    ])
  })

  it('état contrat et relevé de compteur', () => {
    expect(lireEtatContrat({ etat_contrat: 'Signé' })).toBe('signe')
    expect(lireEtatContrat({ etat: 'validé' })).toBe('valide')
    expect(lireEtatContrat({})).toBe('brouillon')
    expect(
      releveCompteur({
        compteurs: [
          { ancien: 100, nouveau: 250 },
          { ancien: 250, nouveau: 10 },
          { ancien: 900, nouveau: 30, choix_compteur: 'remplace' },
        ],
      }),
    ).toEqual({ lignes: [150, null, 30], copies: 180, aChoisir: [1] })
  })

  it('articles : numérotation, id stable, renvoi vers un retiré signalé', () => {
    const bloc = (id: string, texte = ''): BlocModele => ({
      id, genre: 'article', titre: id, visible: true, largeur: 'pleine',
      alignement: 'gauche', options: { texte },
    })
    const blocs = [
      bloc('article-1', 'Voir {article:article-2} et {annexe:annexe-1}.'),
      bloc('article-2'),
      { ...bloc('annexe-1'), genre: 'annexe' },
    ]
    expect(numeroArticle(blocs, 'article-2')).toBe(2)
    expect(renvoisCasses(blocs)).toEqual([])
    const sans = blocs.filter((b) => b.id !== 'article-2')
    expect(renvoisCasses(sans)).toEqual([
      { blocId: 'article-1', titre: 'article-1', cible: 'article-2' },
    ])
    expect(nouvelIdArticle(blocs)).toBe('article-3')
  })
})

describe('volet Documents 18-5 A', () => {
  it('Nouveau et filtre montrent les 5 nouveaux types', async () => {
    mockBase()
    rendreDocuments()
    for (const nom of [
      'Contrat de maintenance', 'Contrat de location', 'Devis de contrat',
      'Planning annuel', 'Relevé de compteur',
    ]) {
      expect(await screen.findByRole('button', { name: nom })).toBeTruthy()
    }
    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    fireEvent.click(screen.getByRole('button', { name: 'Filtres' }))
    const filtre = screen.getByLabelText('Filtrer par type') as HTMLSelectElement
    expect([...filtre.options].map((o) => o.value)).toContain('planning')
  })

  it('planning : Excel pré-coché et envoyé à la génération', async () => {
    mockBase()
    rendreDocuments()
    fireEvent.click(await screen.findByRole('button', { name: 'Planning annuel' }))
    const client = await screen.findByLabelText(/Nom du client/)
    fireEvent.change(client, { target: { value: 'Client Exemple' } })
    fireEvent.change(screen.getByLabelText('Site ligne 1'), {
      target: { value: 'Site Exemple' },
    })
    const excel = screen.getByLabelText(/Excel/) as HTMLInputElement
    expect(excel.checked).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Générer' }))
    await waitFor(() =>
      expect(outil).toHaveBeenCalledWith(
        'creer',
        expect.objectContaining({
          type: 'planning',
          _formats: expect.arrayContaining(['word', 'pdf', 'excel']),
        }),
      ),
    )
  })

  it('contrat signé ouvert : lecture seule, avenant en brouillon lié', async () => {
    mockBase({
      liste: {
        documents: [
          {
            type: 'contrat_maintenance', nom_type: 'Contrat de maintenance',
            titre: 'Contrat CMT2027-001', date: '2027-01-05', version_doc: 1,
            client: 'Client Exemple', etat_contrat: 'signe',
            chemin_json: 'c.json', chemin_pdf: 'c.pdf',
            fichiers: { pdf: { id: 'p', nom: 'c.pdf', taille: 1, chemin: 'c.pdf' } },
          },
        ],
        clients: [], annees: [], avertissements: [],
      },
      'document-ouvrir': {
        type: 'contrat_maintenance', base: 'c.json',
        donnees: {
          client: { nom: 'Client Exemple' }, date_debut: '2027-01-05',
          etat_contrat: 'signe',
        },
        numero: 'CMT2027-001',
      },
    })
    rendreDocuments()
    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    expect(await screen.findByText('Signé')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Modifier' }))
    const client = (await screen.findByLabelText(/Nom du client/)) as HTMLInputElement
    expect(client.matches(':disabled')).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Créer un avenant' }))
    await waitFor(() =>
      expect(
        screen.getByLabelText(/Nom du client/).matches(':disabled'),
      ).toBe(false),
    )
    expect(screen.getByText(/Avenant lié au contrat CMT2027-001/)).toBeTruthy()
    expect(
      (screen.getByLabelText('État du contrat') as HTMLSelectElement).value,
    ).toBe('brouillon')
    // Généré : lié au contrat d'origine, que le backend vérifie.
    fireEvent.click(screen.getByRole('button', { name: 'Générer' }))
    await waitFor(() =>
      expect(outil).toHaveBeenCalledWith(
        'creer',
        expect.objectContaining({
          _base: 'c.json', avenant_de: 'CMT2027-001', etat_contrat: 'brouillon',
        }),
      ),
    )
  })

  it('validation bloquante : message cliquable vers le champ, saisie gardée', async () => {
    mockBase({
      creer: {
        erreur: 'Validation refusée',
        erreurs: [
          { champ: 'client.nom', message: 'Un crochet reste dans le nom du client' },
        ],
        avertissements: ['Une visite tombe un dimanche'],
      },
    })
    rendreDocuments()
    fireEvent.click(
      await screen.findByRole('button', { name: 'Contrat de maintenance' }),
    )
    const client = (await screen.findByLabelText(/Nom du client/)) as HTMLInputElement
    fireEvent.change(client, { target: { value: '[Client]' } })
    fireEvent.click(screen.getByRole('button', { name: 'Générer' }))
    const message = await screen.findByRole('button', {
      name: 'Un crochet reste dans le nom du client',
    })
    expect(screen.getByText('Une visite tombe un dimanche')).toBeTruthy()
    expect(client.value).toBe('[Client]')
    fireEvent.click(message)
    expect(document.activeElement).toBe(client)
  })

  it('relevé plus petit : choix compteur remplacé ou remis à zéro', async () => {
    mockBase()
    rendreDocuments()
    fireEvent.click(await screen.findByRole('button', { name: 'Relevé de compteur' }))
    fireEvent.change(await screen.findByLabelText(/Nom du client/), {
      target: { value: 'Client Exemple' },
    })
    fireEvent.change(screen.getByLabelText(/Ancien relevé/), {
      target: { value: '250' },
    })
    fireEvent.change(screen.getByLabelText(/Nouveau relevé/), {
      target: { value: '10' },
    })
    expect(await screen.findByText(/Ligne 1 : le nouveau relevé est plus petit/)).toBeTruthy()
    fireEvent.change(screen.getByLabelText(/Si nouveau plus petit ligne 1/), {
      target: { value: 'remplace' },
    })
    await waitFor(() => expect(screen.queryByText(/Ligne 1 : le nouveau/)).toBeNull())
  })
})

describe('éditeur de modèles : articles de contrat', () => {
  it('articles numérotés, renvoi cassé signalé, ajout d’article', async () => {
    const blocs = [
      { id: 'entete', genre: 'entete', titre: 'En-tête', visible: true },
      {
        id: 'article-1', genre: 'article', titre: 'Objet', visible: true,
        options: { texte: 'Voir {article:article-9}.' },
      },
      {
        id: 'article-2', genre: 'article', titre: 'Durée', visible: true,
        options: { texte: 'Durée du contrat.' },
      },
      { id: 'signatures', genre: 'signatures', titre: 'Signatures', visible: true },
      { id: 'pied', genre: 'pied', titre: 'Pied', visible: true },
    ]
    const candidat = {
      version: 1,
      types: {
        devis: { utilise: 'principal', modeles: [{ id: 'principal', nom: 'Modèle principal', blocs: [] }] },
        contrat_maintenance: {
          utilise: 'principal',
          modeles: [{ id: 'principal', nom: 'Modèle principal', blocs }],
        },
      },
    }
    mockBase({
      'modeles-lire': { candidat, applique: candidat, types: [], originaux: {} },
      'modeles-apercu': { html: '<html><body>Exemple</body></html>', blocs: [] },
      'modeles-brouillon-ecrire': {},
    })
    render(<EditeurModeles surFermer={vi.fn()} />)
    fireEvent.click(
      await screen.findByRole('button', { name: 'Contrat de maintenance' }),
    )
    expect(await screen.findByText(/Renvoi cassé dans « Objet »/)).toBeTruthy()
    expect(screen.getByRole('button', { name: /Article 1 — Objet/ })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /Article 2 — Durée/ }))
    expect(await screen.findByLabelText(/Texte de l'article/)).toBeTruthy()
    const choix = screen.getByLabelText(/Ajouter un bloc/) as HTMLSelectElement
    fireEvent.change(choix, { target: { value: 'article' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    expect(
      await screen.findByRole('button', { name: /Article 3 — Nouvel article/ }),
    ).toBeTruthy()
  })
})

describe('réglages : préfixes CMT et CLM', () => {
  it('lus et enregistrés à côté du préfixe devis', async () => {
    vi.mocked(app.DocumentsLire).mockResolvedValue({
      reglages: {
        version: 1, theme: {}, societe: {}, service: {}, responsable: {},
        devis: { prefixe: 'DEV' },
        contrat_maintenance: { prefixe: 'CMT' },
        contrat_location: { prefixe: 'CLM' },
      },
      annee: 2027, prochain_numero: 'DEV2027-001', types: [],
    } as any)
    vi.mocked(app.DocumentsEnregistrer).mockImplementation(
      async (d: any) => ({ reglages: d.reglages, annee: 2027 }) as any,
    )
    mockBase()
    render(<ParametresDocuments />)
    const cmt = await screen.findByDisplayValue('CMT')
    expect(screen.getByDisplayValue('CLM')).toBeTruthy()
    fireEvent.change(cmt, { target: { value: 'CTM' } })
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    await waitFor(() =>
      expect(app.DocumentsEnregistrer).toHaveBeenCalledWith(
        expect.objectContaining({
          reglages: expect.objectContaining({
            contrat_maintenance: { prefixe: 'CTM' },
            contrat_location: { prefixe: 'CLM' },
          }),
        }),
      ),
    )
  })
})

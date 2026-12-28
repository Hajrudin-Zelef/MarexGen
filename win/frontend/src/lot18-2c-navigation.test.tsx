// Lot 18-2 C points 11 et 12 : liste Documents en icônes seules,
// menu de gauche en 6 entrées, onglets, dernier onglet, pastilles.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Sidebar, { SidebarRail } from './components/Sidebar'
import Documents, { formaterDateDocument } from './components/panneaux/Documents'
import {
  ONGLETS_AGENDA,
  ecrireOnglet,
  lireOnglet,
  nombreRetardAgenda,
} from './navigation'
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
    TableurOutil: vi.fn(async () => ({})),
    TableurOuvrirPC: vi.fn(async () => ({})),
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

describe('point 12 : navigation (unités)', () => {
  it('dernier onglet persisté et relu, valeur inconnue ignorée', () => {
    expect(lireOnglet('agenda', ONGLETS_AGENDA, 'taches')).toBe('taches')
    ecrireOnglet('agenda', 'rappels')
    expect(lireOnglet('agenda', ONGLETS_AGENDA, 'taches')).toBe('rappels')
    localStorage.setItem('marexgen:onglet-agenda', 'nimporte')
    expect(lireOnglet('agenda', ONGLETS_AGENDA, 'taches')).toBe('taches')
  })

  it('pastille Agenda : rappels échus, zéro si rien', () => {
    const maintenant = new Date('2026-12-26T12:00:00')
    expect(nombreRetardAgenda([], maintenant)).toBe(0)
    expect(
      nombreRetardAgenda(
        [
          { id: 'r1', quand: '2026-12-26T09:00:00', texte: 'échu', fait: false, manque: false },
          { id: 'r2', quand: '2026-12-27T09:00:00', texte: 'demain', fait: false, manque: false },
          { id: 'r3', quand: '2026-12-25T09:00:00', texte: 'fait', fait: true, manque: false },
        ],
        maintenant,
      ),
    ).toBe(1)
  })

  it('date document au format 26/12/2026', () => {
    expect(formaterDateDocument('2026-12-26')).toBe('26/12/2026')
    expect(formaterDateDocument('2026-12-26T10:30:00')).toBe('26/12/2026')
    expect(formaterDateDocument('26/12/2026')).toBe('26/12/2026')
    expect(formaterDateDocument('')).toBe('')
  })
})

describe('point 12 : menu de gauche 6 entrées', () => {
  const props = {
    sessions: [],
    pageActive: 'accueil' as const,
    surPage: vi.fn(),
    surPanneau: vi.fn(),
    surNouvelleSession: vi.fn(),
    surOuvrirSession: vi.fn(),
    surDemanderSuppression: vi.fn(),
    surRenommerSession: vi.fn(),
    modeleActif: null,
    relance: null,
    surDeconnexion: vi.fn(),
    surActualiser: vi.fn(),
    largeur: 240,
    surLargeur: vi.fn(),
    surReplier: vi.fn(),
  }

  it('ordre exact, pastille Agenda nombre, Actualités simple point sans 99+', () => {
    const surPage = vi.fn()
    render(<Sidebar {...props} surPage={surPage} nouveautesActu={150} retardAgenda={3} />)
    const nav = document.querySelector('.colonne-gauche nav') as HTMLElement
    const noms = within(nav)
      .getAllByRole('button')
      .map((b) => b.getAttribute('aria-label') ?? b.textContent?.trim())
    expect(noms).toEqual([
      'Accueil',
      'Documents',
      'Agenda, 3 en retard',
      'Actualités, 150 nouveautés',
      'Mon PC',
      'Mémoire',
    ])
    // Actualités : un point, aucun nombre visible, pas de 99+.
    expect(nav.querySelector('.nav-point-actu')).not.toBeNull()
    expect(nav.textContent).not.toContain('99+')
    expect(nav.textContent).not.toContain('150')
    // Agenda : le nombre est visible.
    expect(within(nav).getByText('3')).toBeTruthy()
    fireEvent.click(within(nav).getByRole('button', { name: /Agenda/ }))
    expect(surPage).toHaveBeenCalledWith('agenda')
  })

  it('zéro retard et zéro nouveauté : aucune pastille', () => {
    render(<Sidebar {...props} nouveautesActu={0} retardAgenda={0} />)
    const nav = document.querySelector('.colonne-gauche nav') as HTMLElement
    expect(nav.querySelector('.nav-pastille')).toBeNull()
    expect(nav.querySelector('.nav-point-actu')).toBeNull()
  })

  it('menu replié : icônes seules, même ordre, nom au survol', () => {
    const surPage = vi.fn()
    render(
      <SidebarRail
        pageActive="agenda"
        surPage={surPage}
        surDeplier={vi.fn()}
        nouveautesActu={2}
        retardAgenda={1}
      />,
    )
    const boutons = screen
      .getAllByRole('button')
      .filter((b) => b.classList.contains('nav-item'))
    expect(boutons.map((b) => b.getAttribute('title'))).toEqual([
      'Accueil',
      'Documents',
      'Agenda',
      'Actualités',
      'Mon PC',
      'Mémoire',
    ])
    expect(boutons[2]!.className).toContain('actif')
    fireEvent.click(boutons[5]!)
    expect(surPage).toHaveBeenCalledWith('memoire')
  })
})

function brancherListe() {
  outil.mockImplementation(async (commande: string) => {
    switch (commande) {
      case 'liste':
        return {
          documents: [
            {
              type: 'devis',
              titre: 'Devis exemple complet',
              date: '2026-12-26',
              version_doc: 1,
              chemin_json: 'C:\\data\\a.json',
              chemin_pdf: 'C:\\data\\a.pdf',
              chemin_word: 'C:\\data\\a.docx',
              chemin_excel: 'C:\\data\\a.xlsx',
              fichiers: {
                pdf: { id: 'p1', nom: 'a.pdf', taille: 10, chemin: 'C:\\data\\a.pdf' },
                word: { id: 'w1', nom: 'a.docx', taille: 10, chemin: 'C:\\data\\a.docx' },
                excel: { id: 'x1', nom: 'a.xlsx', taille: 10, chemin: 'C:\\data\\a.xlsx' },
              },
            },
            {
              type: 'rapport',
              titre: 'Rapport exemple PDF seul',
              date: '2026-12-20',
              version_doc: 1,
              chemin_json: 'C:\\data\\b.json',
              chemin_pdf: 'C:\\data\\b.pdf',
              chemin_word: '',
              chemin_excel: '',
              fichiers: {
                pdf: { id: 'p2', nom: 'b.pdf', taille: 10, chemin: 'C:\\data\\b.pdf' },
              },
            },
          ],
          clients: [],
          annees: [2026],
          avertissements: [],
        }
      case 'brouillons-lister':
        return { brouillons: [] }
      case 'clients-lister':
        return { clients: [] }
      case 'formulaire':
        return { type: 'devis', nom: 'Devis', champs: [], tableaux: [] }
      case 'apercu-donnees':
        return { html: '<html><body>Aperçu</body></html>', manquants: [] }
      case 'brouillon-ecrire':
        return { brouillon: { id: 'b1', version: 1 } }
      case 'creer':
        return {
          titre: 'Devis exemple créé',
          chemin_json: 'C:\\data\\c.json',
          fichiers: {
            pdf: { id: 'p3', nom: 'c.pdf', taille: 10, chemin: 'C:\\data\\c.pdf' },
            word: { id: 'w3', nom: 'c.docx', taille: 10, chemin: 'C:\\data\\c.docx' },
          },
        }
      case 'suivi-lire':
        return {
          annee: 2026,
          annees: [2026],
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

describe('point 11 : liste Documents créés en icônes seules', () => {
  it('ordre des 9 boutons (corbeille au bout, lot 18-2 G), places vides, séparateur, date, info-bulle survol et clavier', async () => {
    brancherListe()
    rendreDocuments()
    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    expect(await screen.findByText('Devis exemple complet')).toBeTruthy()
    expect(screen.getByText(/26\/12\/2026/)).toBeTruthy()

    const cartes = document.querySelectorAll('.documents-carte')
    expect(cartes).toHaveLength(2)
    const actions = cartes[0]!.querySelector('.documents-actions-liste') as HTMLElement
    const noms = within(actions)
      .getAllByRole('button')
      .map((b) => b.getAttribute('aria-label'))
    expect(noms).toEqual([
      'Lire',
      'Word',
      'PDF',
      'Excel',
      'Ouvrir le dossier',
      'Modifier',
      'Dupliquer',
      'Imprimer vierge',
      'Supprimer Devis exemple complet',
    ])
    // Boutons carrés icônes seules : aucun libellé visible (le repli
    // d'icône Windows écrit l'extension, aria-hidden).
    for (const bouton of within(actions).getAllByRole('button')) {
      expect(bouton.className).toContain('documents-bouton-icone')
    }
    expect(actions.querySelector('.documents-actions-separateur')).not.toBeNull()

    // PDF seul : Word et Excel absents, sans trou entre les icônes.
    const actions2 = cartes[1]!.querySelector('.documents-actions-liste') as HTMLElement
    expect(actions2.children).toHaveLength(8) // 7 boutons et le séparateur
    expect(
      within(actions2)
        .getAllByRole('button')
        .map((b) => b.getAttribute('aria-label')),
    ).toEqual(['Lire', 'PDF', 'Ouvrir le dossier', 'Modifier', 'Dupliquer', 'Imprimer vierge', 'Supprimer Rapport exemple PDF seul'])

    // Nom au survol, rapide.
    const modifier = within(actions).getByRole('button', { name: 'Modifier' })
    fireEvent.mouseEnter(modifier)
    expect(within(actions).getByRole('tooltip').textContent).toBe('Modifier')
    fireEvent.mouseLeave(modifier)
    expect(within(actions).queryByRole('tooltip')).toBeNull()
    // Nom au clavier (focus).
    fireEvent.focus(within(actions).getByRole('button', { name: 'Imprimer vierge' }))
    expect(within(actions).getByRole('tooltip').textContent).toBe('Imprimer vierge')
  })

  it('après Générer, les mêmes boutons gardent leur texte', async () => {
    brancherListe()
    rendreDocuments()
    fireEvent.click(await screen.findByRole('button', { name: 'Devis' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Générer' }))
    expect(await screen.findByText(/Devis exemple créé/)).toBeTruthy()
    const resultat = document.querySelector('.documents-resultat') as HTMLElement
    for (const nom of ['Lire', 'Word', 'PDF', 'Ouvrir le dossier']) {
      const bouton = within(resultat).getByRole('button', { name: new RegExp(nom) })
      expect(bouton.textContent).toContain(nom)
      expect(bouton.className).not.toContain('documents-bouton-icone')
    }
  })

  it('point 12 : dernier onglet Documents retrouvé, filtre conservé au changement d’onglet', async () => {
    brancherListe()
    const premier = rendreDocuments()
    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    expect(await screen.findByText('Devis exemple complet')).toBeTruthy()
    const recherche = screen.getByLabelText('Rechercher un document') as HTMLInputElement
    fireEvent.change(recherche, { target: { value: 'exemple' } })
    fireEvent.click(screen.getByRole('tab', { name: 'Suivi annuel' }))
    await waitFor(() =>
      expect(screen.getByRole('tab', { name: 'Suivi annuel' }).getAttribute('aria-selected')).toBe(
        'true',
      ),
    )
    fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
    expect((screen.getByLabelText('Rechercher un document') as HTMLInputElement).value).toBe('exemple')
    // Dernier onglet = Tableur, retrouvé après remontage (redémarrage).
    fireEvent.click(screen.getByRole('tab', { name: 'Tableur' }))
    expect(localStorage.getItem('marexgen:onglet-documents')).toBe('tableur')
    premier.unmount()
    rendreDocuments()
    expect(screen.getByRole('tab', { name: 'Tableur' }).getAttribute('aria-selected')).toBe('true')
  })
})

describe('petit menu de Documents', () => {
  it('Nouveau : 12 cartes, groupes, récents ; saisie gardée en changeant de page', async () => {
    brancherListe()
    rendreDocuments()
    expect(await screen.findByText('Devis exemple complet')).toBeTruthy()
    expect(document.querySelectorAll('.doc-garde')).toHaveLength(12)
    for (const garde of document.querySelectorAll('.doc-garde svg')) {
      expect(garde.childElementCount).toBeGreaterThan(5)
    }
    fireEvent.click(screen.getByRole('button', { name: 'Commercial' }))
    expect(document.querySelectorAll('.doc-garde')).toHaveLength(3)
    fireEvent.click(screen.getByRole('button', { name: 'Devis' }))
    expect(await screen.findByRole('button', { name: 'Générer' })).toBeTruthy()
    // Un tour par Contrats puis Signature : le formulaire revient.
    for (const page of ['Contrats', 'Signature']) {
      fireEvent.click(screen.getByRole('tab', { name: page }))
      await waitFor(() => expect(screen.queryByRole('button', { name: 'Générer' })).toBeNull())
      fireEvent.click(screen.getByRole('tab', { name: 'Documents' }))
      expect(await screen.findByRole('button', { name: 'Générer' })).toBeTruthy()
    }
    // Depuis le formulaire, « Nouveau » revient aux cartes.
    fireEvent.click(screen.getByRole('tab', { name: 'Nouveau' }))
    await waitFor(() => expect(document.querySelectorAll('.doc-garde')).toHaveLength(3))
  })
})

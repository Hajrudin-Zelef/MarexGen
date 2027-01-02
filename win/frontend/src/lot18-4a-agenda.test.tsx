// Lot 18-4 A : agenda, notes, carte de SAM, réglages alertes.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fenetreVue, lundiDe, numeroPropositionAgenda } from './agenda'
import Agenda from './components/panneaux/Agenda'
import Notes from './components/panneaux/Notes'
import ParametresAlertes from './components/panneaux/ParametresAlertes'
import { CarteAgenda } from './components/CarteAgenda'

const mocks = vi.hoisted(() => ({
  agendaOutil: vi.fn(),
  notesOutil: vi.fn(),
  proposition: vi.fn(),
  propositionAction: vi.fn(async () => ({ ok: true })),
  alertesReglages: vi.fn(),
  alertesDefinir: vi.fn(async (r: unknown) => ({ reglages: r })),
  alertesTester: vi.fn(async () => ({
    ok: true, programmation: true, message: 'Test envoyé.',
  })),
  dicteeDemarrer: vi.fn(async () => ({})),
  dicteeArreter: vi.fn(async () => ({ texte: 'texte dicté' })),
  supprimerTache: vi.fn(),
  definirDateTache: vi.fn(),
}))
vi.mock('./wails', () => ({
  app: {
    AgendaOutil: mocks.agendaOutil,
    NotesOutil: mocks.notesOutil,
    AgendaProposition: mocks.proposition,
    AgendaPropositionAction: mocks.propositionAction,
    AlertesReglages: mocks.alertesReglages,
    AlertesDefinirReglages: mocks.alertesDefinir,
    AlertesTester: mocks.alertesTester,
    DicteeDemarrer: mocks.dicteeDemarrer,
    DicteeArreter: mocks.dicteeArreter,
    SupprimerTache: mocks.supprimerTache,
    DefinirDateTache: mocks.definirDateTache,
  },
}))

const aujourdhui = new Date()
const isoJour = `${aujourdhui.getFullYear()}-${String(aujourdhui.getMonth() + 1).padStart(2, '0')}-${String(aujourdhui.getDate()).padStart(2, '0')}`
const occurrence = {
  id: 'e1', genre: 'rendez-vous', titre: 'Visite de chantier',
  debut: `${isoJour}T10:00:00+01:00`, journee_entiere: false,
  duree_minutes: 60, lieu: '', client: 'Client exemple',
  priorite: 'normale', important: false, note: '', document: '',
  rappels: [{ genre: 'veille', heure: '18:00' }, { minutes: 60 }],
  repetition: null, statut: 'a_faire', origine: '',
  occurrence: isoJour, repete: false, conflit: false,
  en_retard: false, statut_affiche: 'À faire',
}

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('agenda (lot 18-4 A)', () => {
  it('semaine du lundi au dimanche, dates françaises', () => {
    const mercredi = new Date(2027, 0, 6)
    expect(lundiDe(mercredi).getDate()).toBe(4)
    const fenetre = fenetreVue('semaine', mercredi)
    expect(fenetre.jours).toHaveLength(7)
    expect(fenetre.jours[0]?.getDay()).toBe(1) // lundi
    expect(fenetre.jours[6]?.getDay()).toBe(0) // dimanche
  })

  it('vue Semaine : élément montré, clic case = ajouter', async () => {
    mocks.agendaOutil.mockResolvedValue({
      occurrences: [occurrence], clients: ['Client exemple'], documents: [],
    })
    render(<Agenda />)
    expect((await screen.findAllByText(/Visite de chantier/)).length).toBeGreaterThan(0)
    expect(screen.getByRole('button', { name: 'Semaine' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Mois' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    expect(screen.getByLabelText(/Titre/)).toBeTruthy()
    expect(screen.getByLabelText(/Client/)).toBeTruthy()
  })

  it('carte de SAM : date complète, rien avant le clic', async () => {
    mocks.proposition.mockResolvedValue({
      action: 'ajouter',
      resume: 'Ajouter : Visite — mardi 5 janvier 2027 à 10 h',
      date_complete: 'mardi 5 janvier 2027 à 10 h',
      element: { titre: 'Visite', debut: '2027-01-05T10:00:00+01:00' },
    })
    const source = JSON.stringify({ type: 'agenda', proposition: 'ABC123' })
    expect(numeroPropositionAgenda(source)).toBe('ABC123')
    render(<CarteAgenda source={source} />)
    expect(await screen.findByText('mardi 5 janvier 2027 à 10 h')).toBeTruthy()
    expect(mocks.propositionAction).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    await waitFor(() => expect(mocks.propositionAction)
      .toHaveBeenCalledWith('ABC123', 'ajouter', {}))
    expect(await screen.findByText("C'est fait.")).toBeTruthy()
  })

  it('notes : liste, épingle, recherche, dictée', async () => {
    mocks.notesOutil.mockResolvedValue({
      notes: [{
        id: 'n1', titre: 'Réunion de chantier', texte: '# Points',
        etiquettes: ['chantier'], client: 'Client exemple',
        epingle: true, cree: '', modifie: '', fichier: 'note.md',
        empreinte: 'abc',
      }],
    })
    render(<Notes />)
    expect(await screen.findByText(/Réunion de chantier/)).toBeTruthy()
    expect(screen.getByLabelText(/Rechercher dans les notes/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', {
      name: 'Ouvrir la note : Réunion de chantier',
    }))
    expect(screen.getByRole('button', { name: 'Dicter' })).toBeTruthy()
  })

  it('réglages alertes : ntfy coupé par défaut, Tester, phrase internet', async () => {
    mocks.alertesReglages.mockResolvedValue({
      ntfy_actif: false, ntfy_serveur: '', ntfy_canal: '',
      ntfy_avec_titre: false,
      types: { rendez_vous: true, echeances: true },
      rappels_defaut: [{ genre: 'veille', heure: '18:00' }, { minutes: 60 }],
      auto_devis: true, auto_travail: true, auto_certification: true,
      programmation_ok: false, programmation_verifiee: false,
      jeton_present: false,
    })
    render(<ParametresAlertes />)
    const actif = await screen.findByLabelText(
      /Envoyer les alertes sur mon téléphone/)
    expect((actif as HTMLInputElement).checked).toBe(false)
    expect(screen.getByText(/sans internet, l'ancienne alerte/)).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Téléphone' }))
    fireEvent.click(screen.getByRole('button', { name: 'Tester' }))
    await waitFor(() => expect(mocks.alertesTester).toHaveBeenCalled())
  })

  it('notes : la frappe pendant un enregistrement n’est jamais perdue', async () => {
    const note = {
      id: 'n1', titre: 'Chantier', texte: 'A', etiquettes: [], client: '',
      epingle: false, cree: '', modifie: '', fichier: 'n.md', empreinte: 'e0',
    }
    const ecrites: Array<Record<string, any>> = []
    let finir: (() => void) | null = null
    mocks.notesOutil.mockImplementation((commande: string, d: any) => {
      if (commande === 'lister') return Promise.resolve({ notes: [note] })
      ecrites.push(d.note)
      return new Promise((resolve) => {
        finir = () => resolve({
          note: { ...d.note, empreinte: `e${ecrites.length}` }, conflit: false,
        })
      })
    })
    render(<Notes />)
    fireEvent.click(await screen.findByRole('button', { name: 'Ouvrir la note : Chantier' }))
    const texte = screen.getByLabelText(/Texte/) as HTMLTextAreaElement
    fireEvent.change(texte, { target: { value: 'AB' } })
    await waitFor(() => expect(ecrites).toHaveLength(1), { timeout: 2000 })
    fireEvent.change(texte, { target: { value: 'ABC' } })
    // Virgule possible dans les étiquettes.
    const etiquettes = screen.getByLabelText(/Étiquettes/) as HTMLInputElement
    fireEvent.change(etiquettes, { target: { value: 'pose, ' } })
    expect(etiquettes.value).toBe('pose, ')
    // Fermer tout de suite : la suite part quand même, sans faux conflit.
    fireEvent.click(screen.getByRole('button', { name: 'Fermer' }))
    finir!()
    await waitFor(() => expect(ecrites).toHaveLength(2))
    expect(ecrites[1]).toMatchObject({
      texte: 'ABC', etiquettes: ['pose'], empreinte_base: 'e1',
    })
    finir!()
  })

  it('échéance automatique : ni modifiable ni supprimable', async () => {
    mocks.agendaOutil.mockResolvedValue({
      occurrences: [{
        ...occurrence, id: 'auto-devis-1', source: 'devis',
        origine: 'automatique', titre: 'Fin de validité du devis D1',
      }], clients: [], documents: [],
    })
    render(<Agenda />)
    fireEvent.click(await screen.findByRole('button', { name: /Modifier : Fin/ }))
    expect(screen.getByRole('alert').textContent).toMatch(/règle-la à sa source/)
    expect(screen.queryByRole('button', { name: /Supprimer : Fin/ })).toBeNull()
  })

  it('carte déjà utilisée : son état, pas de boutons', async () => {
    mocks.proposition.mockResolvedValue({
      action: 'reporter', etat: 'fait', resume: 'Reporter : Visite', element: {},
    })
    render(<CarteAgenda source='{"type":"agenda","proposition":"ABC124"}' />)
    expect(await screen.findByText("C'est fait.")).toBeTruthy()
    expect(screen.queryByRole('button')).toBeNull()
  })
})

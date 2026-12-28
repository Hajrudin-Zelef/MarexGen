// Lot 18-4 B : Mémoire pleine/compact, documents à faire, rapport,
// bilan, rythmes, case rapport de la semaine.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Agenda from './components/panneaux/Agenda'
import PanneauOnglets from './components/PanneauOnglets'
import ParametresAlertes from './components/panneaux/ParametresAlertes'
import { CarteAgenda } from './components/CarteAgenda'
import Suivi from './components/panneaux/Suivi'

const mocks = vi.hoisted(() => ({
  agendaOutil: vi.fn(),
  documentsOutil: vi.fn(),
  proposition: vi.fn(),
  propositionAction: vi.fn(async () => ({ ok: true })),
  alertesReglages: vi.fn(),
  alertesDefinir: vi.fn(async (r: unknown) => ({ reglages: r })),
  alertesTester: vi.fn(async () => ({ ok: true, message: 'Test envoyé.' })),
}))
vi.mock('./wails', () => ({
  app: {
    AgendaOutil: mocks.agendaOutil,
    DocumentsOutil: mocks.documentsOutil,
    AgendaProposition: mocks.proposition,
    AgendaPropositionAction: mocks.propositionAction,
    AlertesReglages: mocks.alertesReglages,
    AlertesDefinirReglages: mocks.alertesDefinir,
    AlertesTester: mocks.alertesTester,
    IconeFichier: vi.fn(async () => ''),
  },
}))

const aujourdhui = new Date()
const isoJour = `${aujourdhui.getFullYear()}-${String(aujourdhui.getMonth() + 1).padStart(2, '0')}-${String(aujourdhui.getDate()).padStart(2, '0')}`

const base = {
  genre: 'echeance', debut: isoJour, journee_entiere: true,
  duree_minutes: 0, lieu: 'Agence', client: 'Client exemple',
  priorite: 'normale', important: false, note: '', document: '',
  rappels: [{ genre: 'veille', heure: '18:00' }], repetition: null,
  statut: 'a_faire', origine: 'automatique', occurrence: isoJour,
  repete: false, conflit: false, en_retard: false,
  statut_affiche: 'À faire',
}

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('lot 18-4 B', () => {
  it('Mémoire : onglets utilisables en pleine page et en compact', () => {
    const onglets = [
      { cle: 'memoire', nom: 'Mémoire', contenu: <p>Contenu mémoire</p> },
      { cle: 'contexte', nom: 'Contexte', contenu: <p>Contenu contexte</p> },
      { cle: 'corpus', nom: 'Corpus', contenu: <p>Contenu corpus</p> },
    ]
    const surOnglet = vi.fn()
    const { container, rerender } = render(
      <PanneauOnglets titre="Mémoire" visible onglets={onglets}
        actif="memoire" surOnglet={surOnglet} surFermer={() => {}}
        pleine />,
    )
    expect(container.querySelector('.panneau-plein')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Corpus' }))
    expect(surOnglet).toHaveBeenCalledWith('corpus')
    // Compact : volet, mêmes onglets.
    rerender(
      <PanneauOnglets titre="Mémoire" visible onglets={onglets}
        actif="corpus" surOnglet={surOnglet} surFermer={() => {}}
        pleine={false} style={{ width: 420 }} />,
    )
    expect(container.querySelector('.panneau-plein')).toBeNull()
    fireEvent.click(screen.getByRole('tab', { name: 'Contexte' }))
    expect(surOnglet).toHaveBeenCalledWith('contexte')
  })

  it('document à faire : clic prérempli, Pas besoin', async () => {
    mocks.agendaOutil.mockImplementation((commande: string) => (
      commande === 'lister'
        ? Promise.resolve({
          occurrences: [{
            ...base, id: 'auto-doc-e1-fiche', source: 'document',
            titre: "Fiche d'intervention à faire",
            type_document: 'intervention', sorte: 'fiche',
            rdv_id: 'e1', rdv_occurrence: isoJour,
            titre_rdv: 'Dépannage', debut_rdv: `${isoJour}T10:00:00+01:00`,
            journee_rdv: false,
          }],
          clients: [], documents: [],
        })
        : Promise.resolve({ ok: true })
    ))
    const surOuvrirDocument = vi.fn()
    render(<Agenda surOuvrirDocument={surOuvrirDocument} />)
    fireEvent.click(await screen.findByRole('button', {
      name: /Modifier : Fiche d'intervention à faire/,
    }))
    expect(surOuvrirDocument).toHaveBeenCalledWith('intervention',
      expect.objectContaining({
        objet: 'Dépannage', site: 'Agence', heure_debut: '10:00',
        _agenda_element_id: 'e1', _agenda_occurrence: isoJour,
      }))
    fireEvent.click(screen.getByRole('button', { name: 'Pas besoin' }))
    await waitFor(() => expect(mocks.agendaOutil)
      .toHaveBeenCalledWith('pas-besoin',
        { element_id: 'e1', occurrence: isoJour, sorte: 'fiche' }))
  })

  it('rapport de la semaine : Préparer ouvre le brouillon', async () => {
    mocks.agendaOutil.mockResolvedValue({
      occurrences: [{
        ...base, id: 'auto-rapport-1', source: 'rapport-semaine',
        titre: 'Rapport de la semaine à faire', semaine_debut: isoJour,
      }],
      clients: [], documents: [],
    })
    mocks.documentsOutil.mockResolvedValue({
      vide: false, message: 'Rapport préparé : 2 ligne(s).',
      brouillon: { id: 'b1' },
    })
    const surOuvrirBrouillon = vi.fn()
    render(<Agenda surOuvrirBrouillon={surOuvrirBrouillon} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Préparer' }))
    await waitFor(() => expect(mocks.documentsOutil)
      .toHaveBeenCalledWith('rapport-preparer', { semaine_debut: isoJour }))
    await waitFor(() => expect(surOuvrirBrouillon)
      .toHaveBeenCalledWith('b1'))
  })

  it('formulaire : type, rapport demandé, une semaine sur deux', async () => {
    mocks.agendaOutil.mockResolvedValue({
      occurrences: [], clients: [], documents: [],
    })
    render(<Agenda />)
    fireEvent.click(await screen.findByRole('button', { name: 'Ajouter' }))
    expect(screen.getByLabelText(/Type/)).toBeTruthy()
    fireEvent.change(screen.getByLabelText(/Type/),
      { target: { value: 'intervention' } })
    const rapport = screen.getByLabelText(/Rapport demandé/) as HTMLInputElement
    expect(rapport.checked).toBe(false)
    fireEvent.change(screen.getByLabelText(/Répétition/),
      { target: { value: 'semaine' } })
    expect(screen.getByLabelText(/Rythme/)).toBeTruthy()
    expect(screen.getByRole('option', { name: 'Une semaine sur deux' }))
      .toBeTruthy()
  })

  it('carte SAM : rythme, 3 dates, type et rapport demandé', async () => {
    mocks.proposition.mockResolvedValue({
      action: 'ajouter',
      resume: 'Ajouter : Contrôle — un samedi sur deux',
      date_complete: 'samedi 9 janvier 2027',
      rythme: 'un samedi sur deux',
      prochaines_dates: ['samedi 9 janvier 2027', 'samedi 23 janvier 2027',
        'samedi 6 février 2027'],
      element: {
        titre: 'Contrôle', type_rdv: 'intervention',
        rapport_demande: true,
      },
    })
    render(<CarteAgenda source='{"type":"agenda","proposition":"ABC125"}' />)
    expect((await screen.findAllByText(/un samedi sur deux/)).length).toBeGreaterThan(0)
    expect(screen.getByText(/23 janvier 2027/)).toBeTruthy()
    expect(screen.getByText(/Intervention/)).toBeTruthy()
    expect(screen.getByText(/rapport demandé/)).toBeTruthy()
  })

  it('réglages alertes : case rapport de la semaine', async () => {
    mocks.alertesReglages.mockResolvedValue({
      ntfy_actif: false, ntfy_serveur: '', ntfy_canal: '',
      ntfy_avec_titre: false,
      types: { rendez_vous: true, echeances: true },
      rappels_defaut: [{ genre: 'veille', heure: '18:00' }],
      auto_devis: true, auto_travail: true, auto_certification: true,
      auto_rapport: true,
      programmation_ok: false, programmation_verifiee: false,
      jeton_present: false,
    })
    render(<ParametresAlertes />)
    const caseRapport = await screen.findByLabelText(
      /Rapport de la semaine à faire/) as HTMLInputElement
    expect(caseRapport.checked).toBe(true)
  })

  it('bilan : bouton Suivi, période, chiffres affichés', async () => {
    mocks.documentsOutil.mockImplementation((commande: string) => (
      commande === 'bilan'
        ? Promise.resolve({
          existe: false, periode: 'janvier 2027',
          resume: {
            par_statut: { 'Terminé': 2, 'En cours': 1, 'Bloqué': 0 },
            montant_genere: 100000, montant_a_venir: 50000,
          },
          fichiers: {}, html: '<p>Bilan</p>',
        })
        : Promise.resolve({
          travaux: [], formations: [], certifications: [],
          resume: {}, annees: [2027], reglages: {},
        })
    ))
    render(<Suivi />)
    fireEvent.click(await screen.findByRole('button', { name: 'Bilan' }))
    expect(await screen.findByLabelText('Période du bilan')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Générer le bilan' }))
    await waitFor(() => expect(mocks.documentsOutil).toHaveBeenCalledWith(
      'bilan', expect.objectContaining({ periode: 'mois' })))
    expect(await screen.findByText(/2 terminé/)).toBeTruthy()
  })
})

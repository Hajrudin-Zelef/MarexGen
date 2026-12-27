// Lot 18-5 B (frontend) : onglet Contrats, question de
// renouvellement, visites, échéances, dépassement, réglages.
// Exemples neutres seulement.
import {
  cleanup, fireEvent, render, screen, waitFor,
} from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Contrats from './components/panneaux/Contrats'
import ParametresAlertes from './components/panneaux/ParametresAlertes'
import { app } from './wails'

vi.mock('./wails', () => ({
  app: {
    DocumentsOutil: vi.fn(),
    AlertesReglages: vi.fn(),
    AlertesDefinirReglages: vi.fn(),
    AlertesTester: vi.fn(),
  },
}))

const outil = vi.mocked(app.DocumentsOutil)

const CONTRAT = {
  id: 'CMT-EX-1', numero: 'CMT-EX-1', type: 'contrat_maintenance',
  type_libelle: 'Contrat de maintenance', client: 'Client exemple',
  etat: 'question', etat_base: 'signe', etat_libelle: 'Renouvelé ou terminé ?',
  question_renouvellement: true, peut_resilier: true,
  debut: '2026-01-05', fin: '2027-01-04', preavis_limite: '2026-10-04', chemin_json: 'documents/cmt.json', resilie_le: '',
  montant_ttc: 1200, reste_a_payer: 300,
  prochaine_visite: { date: '2027-01-20', site: 'Agence A' },
  prochaine_echeance: { date: '2027-02-05', montant: 300 },
  echeances_en_retard: 1, prochaine_date: '2027-01-20',
  avenants: [{
    id: 'CMT-EX-2', numero: 'CMT-EX-2', etat_libelle: 'Brouillon',
    debut: '2027-06-01', fin: '2028-05-31',
    chemin_json: 'documents/avenant.json',
  }],
  visites: [{
    id: 'v1', date: '2027-01-20', site: 'Agence A', etat: 'a_faire',
    periode: '', a_programmer: false, fiche: '', rdv_date: '',
  }],
  echeances: [{
    id: 'e1', numero: 1, date: '2026-12-05', montant: 300,
    payee_le: '', en_retard: true,
  }],
  releves: [], a_faire_bientot: true,
}

function afficher(extra: Record<string, unknown> = {}) {
  const actions = {
    visible: true,
    surOuvrir: vi.fn(), surAvenant: vi.fn(), surNouveau: vi.fn(),
    surBrouillon: vi.fn(), surMettreAgenda: vi.fn(),
  }
  outil.mockImplementation(async (commande: string) => {
    if (commande === 'contrats-lister') {
      return { contrats: [CONTRAT], clients: ['Client exemple'], avertissements: [] }
    }
    return extra[commande] ?? { contrats: [CONTRAT], clients: ['Client exemple'], avertissements: [] }
  })
  render(<Contrats {...actions} />)
  return actions
}

beforeEach(() => {
  vi.clearAllMocks()
})
afterEach(cleanup)

describe('lot 18-5 B — onglet Contrats', () => {
  it('ligne par contrat, question, filtres', async () => {
    afficher()
    expect((await screen.findAllByText('Client exemple')).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Renouvelé ou terminé/).length).toBeGreaterThan(0)
    expect(screen.getByText(/reste/)).toBeTruthy()
    fireEvent.change(screen.getByLabelText(/État/), {
      target: { value: 'signe' },
    })
    expect(screen.getByText(/Aucun contrat ici/)).toBeTruthy()
    fireEvent.change(screen.getByLabelText(/État/), {
      target: { value: 'question' },
    })
    expect(screen.getAllByText('Client exemple').length).toBeGreaterThan(0)
  })

  it('renouveler et détail : visite, échéance, avenant', async () => {
    const actions = afficher()
    await screen.findAllByText('Client exemple')
    fireEvent.click(screen.getByRole('button', { name: 'Renouvelé' }))
    await waitFor(() => expect(outil).toHaveBeenCalledWith(
      'contrats-action',
      { action: 'renouveler', contrat_id: 'CMT-EX-1' }))
    fireEvent.click(screen.getByRole('button', { name: 'Détail' }))
    expect(screen.getByText(/CMT-EX-2 — Brouillon/)).toBeTruthy()
    expect(screen.getAllByText(/en retard/).length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', {
      name: 'Mettre dans l’agenda',
    }))
    expect(actions.surMettreAgenda).toHaveBeenCalledWith(
      expect.objectContaining({ contrat_id: 'CMT-EX-1', visite_id: 'v1' }))
    fireEvent.click(screen.getByRole('button', { name: 'Payée' }))
    await waitFor(() => expect(outil).toHaveBeenCalledWith(
      'contrats-action',
      expect.objectContaining({ action: 'payee', echeance_id: 'e1' })))
  })

  it('réglages : interrupteur Contrats et jours', async () => {
    vi.mocked(app.AlertesReglages).mockResolvedValue({
      types: {}, rappels_defaut: [], auto_devis: true,
      auto_travail: true, auto_certification: true,
      auto_rapport: true, rapport_jour: 'vendredi',
      rapport_heure: '16:00', auto_contrats: true,
      contrats_visite_jours: 7, contrats_preavis_jours: 30,
      contrats_echeance_jours: 30, contrats_releve_jours: 0,
      silence_debut: '22:00', silence_fin: '07:00',
      resume_matin: true, resume_heure: '08:00',
    } as never)
    vi.mocked(app.AlertesDefinirReglages).mockImplementation(
      async (r: unknown) => r as never)
    render(<ParametresAlertes />)
    const visite = await screen.findByLabelText(/Visite/)
    expect((visite as HTMLInputElement).value).toBe('7')
    fireEvent.change(visite, { target: { value: '10' } })
    fireEvent.blur(visite)
    await waitFor(() => expect(app.AlertesDefinirReglages)
      .toHaveBeenCalledWith(expect.objectContaining({
        contrats_visite_jours: 10,
      })))
  })
})

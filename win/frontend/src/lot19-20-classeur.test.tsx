// Lot 19-20 : écran du classeur (Mémoire > Classeur) — lire, corriger,
// effacer en deux clics, récupérer, rendre privée, recherche, rayons,
// pagination, onglet « Cette discussion » inchangé.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'

vi.mock('./wails', () => ({
  app: {
    ClasseurLister: vi.fn(async () => ({ fiches: [], rayons: [], corbeille: [] })),
    ClasseurLire: vi.fn(async () => ({})),
    ClasseurCorriger: vi.fn(async () => ({})),
    ClasseurFaitSupprimer: vi.fn(async () => ({})),
    ClasseurRenommer: vi.fn(async () => ({})),
    ClasseurPrivee: vi.fn(async () => ({})),
    ClasseurSupprimer: vi.fn(async () => ({})),
    ClasseurRestaurer: vi.fn(async () => ({})),
    ClasseurAnnulerNote: vi.fn(async () => ({ annule: 1 })),
  },
  souscrire: vi.fn(),
  surDepotFichiers: vi.fn(),
}))

import { app } from './wails'
import Classeur from './components/panneaux/Classeur'
import Memoire from './components/panneaux/Memoire'
import { PARAMETRES_DEFAUT } from './parametres'
import { TEXTE_CLASSEUR_VIDE, jourClasseur } from './classeur'

const ETAT = {
  fiches: [
    { cle: 'materiel/onduleur', rayon: 'materiel', nom: 'onduleur', titre: 'Onduleur X 10 kVA', autres_noms: [], privee: false, maj: '2026-12-31', nb_faits: 1, apercu: 'Batteries changées.' },
    { cle: 'pannes/switch', rayon: 'pannes', nom: 'switch', titre: 'Switch du local', autres_noms: [], privee: false, maj: '2026-12-30', nb_faits: 2 },
  ],
  rayons: [
    { id: 'materiel', nom: 'Matériel', nombre: 1 },
    { id: 'pannes', nom: 'Pannes', nombre: 1 },
  ],
  corbeille: [
    { id: '20261230-divers-ancienne.md', titre: 'Ancienne fiche', rayon: 'divers', date: '2026-12-30T10:00:00', jours_restants: 29 },
  ],
}

const FICHE = {
  cle: 'materiel/onduleur', rayon: 'materiel', nom: 'onduleur',
  titre: 'Onduleur X 10 kVA', autres_noms: [], liens: [],
  privee: false, maj: '2026-12-31', nb_faits: 2,
  faits: [
    { index: 0, date: '2026-12-31', origine: 'dit', texte: 'Batteries changées.' },
    { index: 1, date: '2026-12-30', origine: 'constaté', texte: 'Test de charge réussi.' },
  ],
}

beforeEach(() => {
  localStorage.clear()
  vi.clearAllMocks()
  vi.mocked(app.ClasseurLister).mockResolvedValue(ETAT)
  vi.mocked(app.ClasseurLire).mockResolvedValue({ fiche: FICHE })
  vi.mocked(app.ClasseurCorriger).mockResolvedValue({
    fiche: {
      ...FICHE,
      faits: [{ index: 0, date: '2026-12-31', origine: 'constaté', texte: 'Batteries changées le 30 décembre.' }, FICHE.faits[1]],
    },
  })
  vi.mocked(app.ClasseurFaitSupprimer).mockResolvedValue({
    fiche: { ...FICHE, nb_faits: 1, faits: [FICHE.faits[0]] },
  })
  vi.mocked(app.ClasseurRenommer).mockResolvedValue({ fiche: { ...FICHE, titre: 'Onduleur salle serveur' } })
  vi.mocked(app.ClasseurPrivee).mockResolvedValue({ fiche: { ...FICHE, privee: true } })
  vi.mocked(app.ClasseurSupprimer).mockResolvedValue({ ok: true, corbeille: '20261231-materiel-onduleur.md' })
  vi.mocked(app.ClasseurRestaurer).mockResolvedValue({ fiche: { ...FICHE, cle: 'materiel/onduleur-2' } })
})

afterEach(() => cleanup())

describe('lot 19-20 : volet Mémoire > Classeur', () => {
  it('Classeur ouvert par défaut, vide : phrase exacte ; Cette discussion inchangé', async () => {
    expect(PARAMETRES_DEFAUT.classeur_actif).toBe(true)
    vi.mocked(app.ClasseurLister).mockResolvedValue({ fiches: [], rayons: [], corbeille: [] })
    render(
      <Memoire items={['aimer les chats']} surMemoriser={vi.fn()} surOublier={vi.fn()} />,
    )
    expect(screen.getByRole('tab', { name: 'Classeur' }).getAttribute('aria-selected')).toBe('true')
    expect(await screen.findByText(TEXTE_CLASSEUR_VIDE)).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Cette discussion' }))
    expect(screen.getByText('aimer les chats')).toBeTruthy()
    expect(screen.getByLabelText('Nouveau souvenir')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Classeur' }))
    expect(await screen.findByText(TEXTE_CLASSEUR_VIDE)).toBeTruthy()
  })

  it('recherche, rayons avec compteurs, pagination', async () => {
    vi.mocked(app.ClasseurLister).mockResolvedValue({
      ...ETAT,
      fiches: Array.from({ length: 60 }, (_, i) => ({
        cle: `divers/fiche-${i}`, rayon: 'divers', nom: `fiche-${i}`,
        titre: `Fiche ${i}`, autres_noms: [], privee: false, maj: '2026-12-31', nb_faits: 1,
      })),
      rayons: [{ id: 'divers', nom: 'Divers', nombre: 60 }],
    })
    render(<Classeur />)
    await waitFor(() => expect(app.ClasseurLister).toHaveBeenCalledWith('', ''))
    expect(await screen.findByText('1 à 50 sur 60')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Dernière page' }))
    expect(await screen.findByText('51 à 60 sur 60')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Divers (60)' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Divers (60)' }))
    await waitFor(() => expect(app.ClasseurLister).toHaveBeenLastCalledWith('', 'divers'))
    fireEvent.change(screen.getByLabelText('Rechercher dans le classeur'), {
      target: { value: 'onduleur' },
    })
    await waitFor(() => expect(app.ClasseurLister).toHaveBeenLastCalledWith('onduleur', 'divers'))
  })

  it('ouvrir, corriger un fait, l’effacer, renommer, rendre privée', async () => {
    render(<Classeur />)
    const titre = await screen.findByRole('button', { name: 'Onduleur X 10 kVA' })
    fireEvent.click(titre)
    await waitFor(() => expect(app.ClasseurLire).toHaveBeenCalledWith('materiel/onduleur'))
    expect(await screen.findByText('Batteries changées.')).toBeTruthy()
    expect(screen.getByText('Test de charge réussi.')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Corriger la note 1' }))
    fireEvent.change(screen.getByLabelText('Texte de la note'), {
      target: { value: 'Batteries changées le 30 décembre.' },
    })
    fireEvent.change(screen.getByLabelText('Origine de la note'), { target: { value: 'constaté' } })
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    await waitFor(() => expect(app.ClasseurCorriger).toHaveBeenCalledWith(
      'materiel/onduleur', 0, 'Batteries changées le 30 décembre.', 'constaté', '2026-12-31'))
    expect(await screen.findByText('Batteries changées le 30 décembre.')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Effacer la note 2' }))
    expect(app.ClasseurFaitSupprimer).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: "Confirmer l'effacement de la note 2" }))
    await waitFor(() => expect(app.ClasseurFaitSupprimer).toHaveBeenCalledWith('materiel/onduleur', 1))
    await waitFor(() => expect(screen.queryByText('Test de charge réussi.')).toBeNull())

    fireEvent.click(screen.getByRole('button', { name: 'Renommer' }))
    fireEvent.change(screen.getByLabelText('Nouveau titre de la fiche'), {
      target: { value: 'Onduleur salle serveur' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer le titre' }))
    await waitFor(() => expect(app.ClasseurRenommer).toHaveBeenCalledWith(
      'materiel/onduleur', 'Onduleur salle serveur'))

    const privee = screen.getByRole('switch', { name: 'Fiche privée' })
    expect(privee.getAttribute('aria-checked')).toBe('false')
    fireEvent.click(privee)
    await waitFor(() => expect(app.ClasseurPrivee).toHaveBeenCalledWith('materiel/onduleur', true))
    await waitFor(() => expect(
      screen.getByRole('switch', { name: 'Fiche privée' }).getAttribute('aria-checked'),
    ).toBe('true'))
  })

  it('effacer une fiche en deux clics, récupérer depuis la corbeille', async () => {
    render(<Classeur />)
    await screen.findByRole('button', { name: 'Onduleur X 10 kVA' })
    expect(await screen.findByRole('button', { name: 'Récupérer Ancienne fiche' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Onduleur X 10 kVA' }))
    await screen.findByText('Batteries changées.')

    const effacer = screen.getByRole('button', { name: 'Effacer la fiche' })
    fireEvent.click(effacer)
    expect(app.ClasseurSupprimer).not.toHaveBeenCalled()
    const confirmer = screen.getByRole('button', { name: "Confirmer l'effacement de la fiche" })
    fireEvent.click(confirmer)
    await waitFor(() => expect(app.ClasseurSupprimer).toHaveBeenCalledWith('materiel/onduleur'))

    // Retour à la liste après suppression : la corbeille se récupère.
    expect(await screen.findByRole('button', { name: 'Onduleur X 10 kVA' })).toBeTruthy()
    const recuperer = screen.getByRole('button', { name: 'Récupérer Ancienne fiche' })
    fireEvent.click(recuperer)
    await waitFor(() => expect(app.ClasseurRestaurer).toHaveBeenCalledWith(
      '20261230-divers-ancienne.md'))
  })

  it('fiche demandée par une ligne du chat ouverte directement', async () => {
    render(<Classeur ficheDemandee="materiel/onduleur" />)
    await waitFor(() => expect(app.ClasseurLire).toHaveBeenCalledWith('materiel/onduleur'))
    expect(await screen.findByText('Batteries changées.')).toBeTruthy()
  })

  it('limite affichée une fois dans le volet, refermable', async () => {
    const fermer = vi.fn()
    render(<Classeur messageLimite="Le classeur est plein (500 fiches)." surFermerLimite={fermer} />)
    const message = await screen.findByRole('status')
    expect(message.textContent).toContain('500 fiches')
    fireEvent.click(within(message).getByRole('button', { name: 'Fermer le message' }))
    expect(fermer).toHaveBeenCalled()
  })

  it('fiches rangées par rayon avec un aperçu ; dates en clair', async () => {
    render(<Classeur />)
    const pannes = await screen.findByRole('region', { name: 'Pannes' })
    expect(within(pannes).getByText('Switch du local')).toBeTruthy()
    expect(within(pannes).queryByText('Onduleur X 10 kVA')).toBeNull()
    expect(screen.getByText('Batteries changées.')).toBeTruthy()
    const jour = new Date(2026, 11, 31, 9)
    expect(jourClasseur('2026-12-31', jour)).toBe("aujourd'hui")
    expect(jourClasseur('2026-12-30', jour)).toBe('hier')
    expect(jourClasseur('2026-12-01', jour)).toBe('01/12/2026')
  })
})

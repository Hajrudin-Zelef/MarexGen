// Lot 19-4 : page Paramètres > Mises à jour, pastille près du nom de
// SAM, défaut 4 (« Préparer un autre PC » vendeur seulement + mot de
// passe de la clé demandé par la page).
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'

vi.mock('./wails', () => ({
  app: {
    MiseAJourEtat: vi.fn(),
    MiseAJourChercher: vi.fn(),
    MiseAJourAnnuler: vi.fn(),
    MiseAJourAppliquer: vi.fn(),
    MiseAJourPrevenir: vi.fn(),
    ActivationPreparer: vi.fn(),
    LicenceVendeurEtat: vi.fn(),
    LicenceVendeurDeverrouiller: vi.fn(),
  },
}))

import { app } from './wails'
import ParametresMiseAJour from './components/panneaux/ParametresMiseAJour'
import { PreparerAutrePC } from './components/panneaux/ParametresFournisseurs'
import AvatarMenu from './components/AvatarMenu'

const etat = vi.mocked(app.MiseAJourEtat)
const appliquer = vi.mocked(app.MiseAJourAppliquer)
const prevenir = vi.mocked(app.MiseAJourPrevenir)
const annuler = vi.mocked(app.MiseAJourAnnuler)
const preparer = vi.mocked(app.ActivationPreparer)
const vendeurEtat = vi.mocked(app.LicenceVendeurEtat)
const deverrouiller = vi.mocked(app.LicenceVendeurDeverrouiller)

function etatBase(surcharge: Record<string, unknown> = {}) {
  return {
    version_actuelle: '1.0.0', installee: true, licence_ok: true,
    prevenir: true, disponible: false, version_disponible: '', date: '',
    nouveautes: [], taille: 0, complet: false, prete: false,
    telechargement: false, recu: 0, sam_en_cours: false,
    attente_sam: false, bandeau: false, pastille: false, ecartee: false,
    message: '', erreur: '', message_a_jour: '', nouveautes_montrees: null,
    ...surcharge,
  }
}

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

describe('Paramètres > Mises à jour', () => {
  it('version actuelle, dev expliqué, rien proposé', async () => {
    etat.mockResolvedValue(etatBase({ installee: false }) as never)
    render(<ParametresMiseAJour />)
    expect(await screen.findByText(/Version actuelle/)).toBeTruthy()
    expect(screen.getByText('1.0.0')).toBeTruthy()
    expect(screen.getByText(/dossier de développement/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: /Mettre à jour/ })).toBeNull()
  })

  it('mise à jour prête : taille avant le clic, nouveautés, appliquer', async () => {
    const dispo = etatBase({
      disponible: true, version_disponible: '1.1.0', taille: 24 * 1024 * 1024,
      nouveautes: ['Plus rapide.', 'Nouveau bouton.'],
    })
    etat.mockResolvedValue(dispo as never)
    appliquer.mockResolvedValue(dispo as never)
    render(<ParametresMiseAJour />)
    expect(await screen.findByText(/Version 1\.1\.0 prête \(24 Mo\)/)).toBeTruthy()
    expect(screen.getByText('Plus rapide.')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Mettre à jour (24 Mo)' }))
    await waitFor(() => expect(appliquer).toHaveBeenCalledWith(false))
  })

  it('téléchargement : barre et Annuler ; SAM en cours : attendre', async () => {
    const enCours = etatBase({
      disponible: true, version_disponible: '1.1.0',
      taille: 100 * 1024 * 1024, recu: 40 * 1024 * 1024,
      telechargement: true,
    })
    etat.mockResolvedValue(enCours as never)
    annuler.mockResolvedValue(etatBase() as never)
    render(<ParametresMiseAJour />)
    const barre = await screen.findByRole('progressbar')
    expect(barre.getAttribute('aria-valuenow')).toBe('40')
    fireEvent.click(screen.getByRole('button', { name: 'Annuler' }))
    await waitFor(() => expect(annuler).toHaveBeenCalled())

    cleanup()
    etat.mockResolvedValue(etatBase({
      disponible: true, version_disponible: '1.1.0',
      taille: 24 * 1024 * 1024, sam_en_cours: true,
    }) as never)
    appliquer.mockResolvedValue(etatBase() as never)
    render(<ParametresMiseAJour />)
    expect(await screen.findByText(/SAM est en train de travailler/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', {
      name: 'Attendre la fin, puis mettre à jour',
    }))
    await waitFor(() => expect(appliquer).toHaveBeenCalledWith(true))
  })

  it('case « Me prévenir »', async () => {
    etat.mockResolvedValue(etatBase() as never)
    prevenir.mockResolvedValue(etatBase({ prevenir: false }) as never)
    render(<ParametresMiseAJour />)
    const casePrevenir = await screen.findByLabelText(/Me prévenir/)
    expect((casePrevenir as HTMLInputElement).checked).toBe(true)
    fireEvent.click(casePrevenir)
    await waitFor(() => expect(prevenir).toHaveBeenCalledWith(false))
  })
})

describe('Pastille près du nom de SAM', () => {
  it('visible seulement si une mise à jour est prête', () => {
    const { rerender } = render(
      <AvatarMenu modeleActif={null} relance={null} surPanneau={() => undefined}
        surDeconnexion={() => undefined} majPrete />,
    )
    expect(screen.getByLabelText('Mise à jour prête')).toBeTruthy()
    rerender(
      <AvatarMenu modeleActif={null} relance={null} surPanneau={() => undefined}
        surDeconnexion={() => undefined} />,
    )
    expect(screen.queryByLabelText('Mise à jour prête')).toBeNull()
  })
})

describe('Préparer un autre PC (défaut 4)', () => {
  it('pas vendeur : ni numéro, ni type, ni mot de passe de clé', async () => {
    vendeurEtat.mockResolvedValue({ visible: false })
    render(<PreparerAutrePC />)
    expect(await screen.findByRole('heading', { name: 'Préparer un autre PC' })).toBeTruthy()
    await waitFor(() => expect(vendeurEtat).toHaveBeenCalled())
    expect(screen.queryByLabelText(/Numéro de son PC/)).toBeNull()
    expect(screen.queryByLabelText('Licence')).toBeNull()
    expect(screen.queryByLabelText('Mot de passe de ta clé')).toBeNull()
  })

  it('vendeur, clé pas encore ouverte : la page demande le mot de passe', async () => {
    vendeurEtat.mockResolvedValue({ visible: true, deverrouille: false })
    deverrouiller.mockResolvedValue({ visible: true, deverrouille: true })
    preparer.mockResolvedValue({ code: 'ABCD1234EFGH', fichier: 'Activation-test.marexgen' })
    render(<PreparerAutrePC />)
    const mdp = await screen.findByLabelText('Mot de passe de ta clé')
    expect(screen.getByLabelText(/Numéro de son PC/)).toBeTruthy()
    expect(screen.getByLabelText('Licence')).toBeTruthy()
    fireEvent.change(mdp, { target: { value: 'mot-de-passe-cle' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ouvrir' }))
    await waitFor(() => expect(deverrouiller).toHaveBeenCalledWith('mot-de-passe-cle'))
    await waitFor(() =>
      expect(screen.queryByLabelText('Mot de passe de ta clé')).toBeNull())
    // Création avec licence dans le fichier.
    fireEvent.change(screen.getByLabelText('Nom de la personne'),
      { target: { value: 'Test' } })
    fireEvent.change(screen.getByLabelText('Clé à donner'),
      { target: { value: 'sk-a-donner' } })
    fireEvent.change(screen.getByLabelText(/Numéro de son PC/),
      { target: { value: 'GD6K-H9MC-TM5B-D5ZA' } })
    fireEvent.click(screen.getByRole('button', { name: 'Créer' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Continuer sans clé' }))
    await waitFor(() => expect(preparer).toHaveBeenCalledWith(
      'Test', 'deepseek', 'sk-a-donner', '', '', 'GD6K-H9MC-TM5B-D5ZA', 'annuelle'))
  })
})

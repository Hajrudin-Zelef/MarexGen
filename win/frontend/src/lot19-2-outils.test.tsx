// Lot 19-2 (partie B, écran) : page Paramètres > Outils (9 outils,
// Prêt/Manque, bouton Ouvrir MarexGen-Tools, message si absent),
// carte « outil manquant » / « recherche sans clé » de SAM, et
// confirmation avant de préparer un autre PC sans clé de recherche.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'

vi.mock('./wails', () => ({
  app: {
    OutilsEtat: vi.fn(),
    OuvrirMarexGenTools: vi.fn(),
    FournisseursEtat: vi.fn(),
    FournisseurTester: vi.fn(),
    FournisseurCleEnregistrer: vi.fn(),
    FournisseurCleSupprimer: vi.fn(),
    ActivationPreparer: vi.fn(),
  },
  souscrire: vi.fn(),
  surDepotFichiers: vi.fn(),
}))

import { app } from './wails'
import ParametresOutils from './components/panneaux/ParametresOutils'
import { PreparerAutrePC } from './components/panneaux/ParametresFournisseurs'
import { carteAideDe, OUTILS } from './outils'

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(app.OutilsEtat).mockResolvedValue({
    outils: OUTILS.map((o) => ({
      ...o,
      pret: o.id === 'vlc',
      etat: o.id === 'vlc' ? 'Prêt' : 'Manque',
      chemin: o.id === 'vlc' ? 'C:\\Outils\\vlc\\vlc.exe' : '',
    })),
  })
  vi.mocked(app.OuvrirMarexGenTools).mockResolvedValue({
    erreur: "Demande le fichier MarexGen-Tools à la personne qui t'a donné MarexGen.",
  })
  vi.mocked(app.ActivationPreparer).mockResolvedValue({
    code: 'ABCD-EFGH-IJKL',
    fichier: 'activation.marexgen',
  })
})

afterEach(() => cleanup())

describe('lot 19-2 : page Outils', () => {
  it('liste les 9 outils, Prêt ou Manque, avec leur usage', async () => {
    render(<ParametresOutils />)
    for (const o of OUTILS) {
      expect(await screen.findByText(o.nom)).toBeTruthy()
    }
    expect(screen.getByText(/lire les vidéos et la musique — Prêt/)).toBeTruthy()
    expect(screen.getByText(/écrire ce que tu dis au micro — Manque/)).toBeTruthy()
    expect(screen.getByText(/MarexGen ne télécharge rien/)).toBeTruthy()
  })

  it('bouton Ouvrir MarexGen-Tools : absent = message exact', async () => {
    render(<ParametresOutils />)
    await screen.findByText('VLC')
    fireEvent.click(screen.getByRole('button', { name: 'Ouvrir MarexGen-Tools' }))
    expect(
      await screen.findByText(
        "Demande le fichier MarexGen-Tools à la personne qui t'a donné MarexGen.",
      ),
    ).toBeTruthy()
    expect(app.OuvrirMarexGenTools).toHaveBeenCalledTimes(1)
  })
})

describe('lot 19-2 : carte aide de SAM', () => {
  it('outil-manquant : id connu seulement', () => {
    expect(carteAideDe('{"type":"outil-manquant","outil":"vlc"}')).toEqual({
      genre: 'outil-manquant',
      outil: OUTILS.find((o) => o.id === 'vlc'),
    })
    expect(carteAideDe('{"type":"outil-manquant","outil":"inconnu"}')).toBeNull()
    expect(carteAideDe('{"type":"outil-manquant"}')).toBeNull()
    expect(carteAideDe('pas du json')).toBeNull()
  })

  it('recherche-sans-cle', () => {
    expect(carteAideDe('{"type":"recherche-sans-cle"}')).toEqual({
      genre: 'recherche-sans-cle',
    })
  })
})

describe('lot 19-2 : préparer un autre PC sans clé de recherche', () => {
  function remplirSansCle() {
    render(<PreparerAutrePC />)
    fireEvent.change(screen.getByLabelText('Nom de la personne'), {
      target: { value: 'Personne' },
    })
    fireEvent.change(screen.getByLabelText('Clé à donner'), {
      target: { value: 'cle-fournisseur' },
    })
  }

  it('confirmation avant création, rien créé sans elle', async () => {
    remplirSansCle()
    fireEvent.click(screen.getByRole('button', { name: 'Créer' }))
    expect(
      await screen.findByText(
        'Sans cette clé, SAM ne pourra pas chercher sur internet. Continuer ?',
      ),
    ).toBeTruthy()
    expect(app.ActivationPreparer).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Continuer sans clé' }))
    await waitFor(() => expect(app.ActivationPreparer).toHaveBeenCalledTimes(1))
    expect(await screen.findByText(/ABCD-EFGH-IJKL/)).toBeTruthy()
  })

  it('avec clé de recherche : pas de confirmation', async () => {
    remplirSansCle()
    fireEvent.change(screen.getByLabelText('Recherche web (optionnel)'), {
      target: { value: 'nws' },
    })
    fireEvent.change(screen.getByLabelText('Clé de recherche web (optionnel)'), {
      target: { value: 'cle-recherche' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Créer' }))
    await waitFor(() => expect(app.ActivationPreparer).toHaveBeenCalledTimes(1))
    expect(screen.queryByText(/Sans cette clé/)).toBeNull()
  })
})

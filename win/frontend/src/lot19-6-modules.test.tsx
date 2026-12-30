// Lot 19-6 (écran) : Paramètres > Modules (interrupteurs effet
// immédiat, avertissement rappels, Chromium taille/barre/Annuler/
// retrait confirmé, bouton Tools, données gardées), menu et accueil
// sans les modules éteints, carte Allumer de SAM.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'

vi.mock('./wails', () => ({
  app: {
    ModuleDefinir: vi.fn(),
    ChromiumAnnuler: vi.fn(),
    ModulesEtat: vi.fn(),
    OuvrirMarexGenTools: vi.fn(),
  },
  souscrire: vi.fn(),
  surDepotFichiers: vi.fn(),
}))

import { app } from './wails'
import ParametresModules from './components/panneaux/ParametresModules'
import Sidebar, { SidebarRail } from './components/Sidebar'
import Accueil from './components/Accueil'
import { carteModuleEteintDe, formatPlace, type EtatModules } from './modules'

function etatTest(partiel: Partial<EtatModules> = {}): EtatModules {
  return {
    modules: [
      { id: 'documents', nom: 'Documents', phrase: 'Devis, fiches, rapports, tableaux et prix', contient: 'Documents, Tableur, Contrats, Suivi, Prix, signature', place: 0, allume: true },
      { id: 'agenda', nom: 'Agenda', phrase: 'Rendez-vous, rappels, tâches et notes', contient: 'Agenda, Rappels, Tâches, Notes, résumé du matin', place: 0, allume: true },
      { id: 'actualites', nom: 'Actualités', phrase: 'Lire les nouvelles et les blogs dans MarexGen', contient: 'Actualités, Blogs, lecture', place: 0, allume: false },
      { id: 'monpc', nom: 'Mon PC', phrase: "Surveiller et dépanner l'ordinateur", contient: 'Mon PC, Gardien, alertes PC', place: 0, allume: true },
      { id: 'chromium', nom: 'Chromium', phrase: 'Navigateur de secours pour SAM, à télécharger', contient: 'ms-playwright', place: 188743680, allume: false },
    ],
    profil: 'personnaliser',
    dev: false,
    rappels_a_venir: 0,
    chromium: { present: false, taille: 0, telechargement: false, pourcent: 0 },
    ...partiel,
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(app.ModuleDefinir).mockImplementation(async (_id, _allume) => etatTest())
  vi.mocked(app.ChromiumAnnuler).mockResolvedValue(etatTest())
  vi.mocked(app.ModulesEtat).mockResolvedValue(etatTest())
  vi.mocked(app.OuvrirMarexGenTools).mockResolvedValue({})
})

afterEach(() => cleanup())

describe('lot 19-6 : Paramètres > Modules', () => {
  it('liste unique, interrupteurs, données gardées, bouton Tools', async () => {
    const surEtat = vi.fn()
    render(<ParametresModules etat={etatTest()} surEtat={surEtat} />)
    expect(screen.getByText(/Tes données sont gardées/)).toBeTruthy()
    expect(screen.getByText('Devis, fiches, rapports, tableaux et prix')).toBeTruthy()
    expect(screen.getByText(/180 Mo/)).toBeTruthy()
    expect(
      screen.getByRole('button', { name: 'Actualités éteint' }).getAttribute('aria-pressed'),
    ).toBe('false')
    fireEvent.click(screen.getByRole('button', { name: 'Actualités éteint' }))
    expect(app.ModuleDefinir).toHaveBeenCalledWith('actualites', true)
    fireEvent.click(screen.getByRole('button', { name: 'Ouvrir MarexGen-Tools' }))
    expect(app.OuvrirMarexGenTools).toHaveBeenCalledTimes(1)
    expect(await screen.findByText(/MarexGen-Tools est ouvert/)).toBeTruthy()
  })

  it('agenda avec rappels : avertissement, Éteindre ou Annuler', () => {
    render(
      <ParametresModules etat={etatTest({ rappels_a_venir: 3 })} surEtat={vi.fn()} />,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Agenda allumé' }))
    expect(screen.getByText('3 rappels ne sonneront plus.')).toBeTruthy()
    expect(app.ModuleDefinir).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Annuler' }))
    expect(screen.queryByText('3 rappels ne sonneront plus.')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Agenda allumé' }))
    fireEvent.click(screen.getByRole('button', { name: 'Éteindre' }))
    expect(app.ModuleDefinir).toHaveBeenCalledWith('agenda', false)
  })

  it('chromium : barre et Annuler pendant le téléchargement', () => {
    const etat = etatTest({
      chromium: { present: false, taille: 0, telechargement: true, pourcent: 45 },
    })
    etat.modules = etat.modules.map((m) =>
      m.id === 'chromium' ? { ...m, allume: true } : m)
    render(<ParametresModules etat={etat} surEtat={vi.fn()} />)
    const barre = screen.getByRole('progressbar', { name: 'Téléchargement de Chromium' })
    expect(barre.getAttribute('aria-valuenow')).toBe('45')
    fireEvent.click(screen.getByRole('button', { name: 'Annuler' }))
    expect(app.ChromiumAnnuler).toHaveBeenCalledTimes(1)
  })

  it('chromium installé : taille, retrait seulement après confirmation', () => {
    const etat = etatTest({
      chromium: { present: true, taille: 190000000, telechargement: false, pourcent: 100 },
    })
    etat.modules = etat.modules.map((m) =>
      m.id === 'chromium' ? { ...m, allume: true } : m)
    render(<ParametresModules etat={etat} surEtat={vi.fn()} />)
    expect(screen.getByText(/Installé · 181 Mo/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Chromium allumé' }))
    expect(screen.getByText(/Retirer Chromium libère 181 Mo/)).toBeTruthy()
    expect(app.ModuleDefinir).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Retirer' }))
    expect(app.ModuleDefinir).toHaveBeenCalledWith('chromium', false)
  })
})

describe('lot 19-6 : menu, petite barre, accueil', () => {
  const propsSidebar = {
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

  it('module éteint absent du menu de gauche et du rail', () => {
    render(<Sidebar {...propsSidebar} modulesEteints={['actualites', 'monpc']} />)
    expect(screen.queryByRole('button', { name: 'Actualités' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Mon PC' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Documents' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Mémoire' })).toBeTruthy()
    cleanup()
    render(
      <SidebarRail
        pageActive="accueil"
        surPage={vi.fn()}
        surDeplier={vi.fn()}
        modulesEteints={['agenda']}
      />,
    )
    expect(screen.queryByRole('button', { name: 'Agenda' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Documents' })).toBeTruthy()
  })

  it('carte État de mon PC absente si Mon PC éteint', () => {
    render(<Accueil prenom="" surRaccourci={vi.fn()} modulesEteints={['monpc']} />)
    expect(screen.queryByRole('button', { name: 'État de mon PC' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Comparer des produits' })).toBeTruthy()
  })
})

describe('lot 19-6 : carte Allumer et tailles', () => {
  it('carte module-eteint : forme stricte', () => {
    expect(
      carteModuleEteintDe('{"type":"module-eteint","module":"documents","nom":"Documents"}'),
    ).toEqual({ module: 'documents', nom: 'Documents' })
    expect(carteModuleEteintDe('{"type":"module-eteint"}')).toBeNull()
    expect(carteModuleEteintDe('{"type":"outil-manquant","outil":"vlc"}')).toBeNull()
    expect(carteModuleEteintDe('pas du json')).toBeNull()
  })

  it('formatPlace en français simple', () => {
    expect(formatPlace(0)).toBe('')
    expect(formatPlace(188743680)).toBe('180 Mo')
    expect(formatPlace(1500000000)).toBe('1,4 Go')
  })
})

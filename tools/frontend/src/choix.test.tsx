// Lot 19-6, écran Tools : bandeau « J'installe tes applis : 2 sur
// 5 », démarrage tout seul après la licence seulement, reprise au
// bouton après un échec. Faux bindings, rien de vrai installé.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { doitLancerChoix, titreChoix, type VueOutil } from './outils'

function vue(partiel: Partial<VueOutil>): VueOutil {
  return {
    id: 'vlc', nom: 'VLC', usage: 'Lit tes vidéos.', version: '3.0.24',
    place: 1000, coche: true, remarque: '', etat: 'non-installe',
    raison: '', chemin: '', dossier: '', supprimable: false, ...partiel,
  }
}

const licence = (etat: string) => ({
  etat, message: etat === 'valable' ? '' : 'Il te faut une licence.',
  type: 'vie', fin: '', numero_pc: 'GD6K-H9MC-TM5B-D5ZA',
  peut_travailler: etat === 'valable',
})

function poserPont(surcharges: Record<string, unknown> = {}) {
  const app = {
    Outils: vi.fn(async () => [vue({}), vue({ id: 'filee', nom: 'Filee' })]),
    LicenceEtat: vi.fn(async () => licence('valable')),
    LicenceActiver: vi.fn(async () => licence('valable')),
    Installer: vi.fn(async (id: string) => ({ id, ok: true, etat: 'pret', message: 'Prêt.' })),
    VersionApp: vi.fn(async () => '1.0.0'),
    VerifierMisesAJour: vi.fn(async () => true),
    TelechargerInstaller: vi.fn(async (id: string) => ({ id, ok: true, etat: 'pret', message: 'Prêt.' })),
    RelierBrowse: vi.fn(async () => true),
    Supprimer: vi.fn(async (id: string) => ({ id, ok: true, etat: 'non-installe', message: '' })),
    UtiliserMaCopie: vi.fn(async (id: string) => ({ id, ok: true, etat: 'copie', message: '' })),
    OuvrirDossier: vi.fn(async (id: string) => ({ id, ok: true, etat: 'pret', message: '' })),
    ConfirmerLiaison: vi.fn(async () => {}),
    Journal: vi.fn(async () => []),
    Licences: vi.fn(async () => []),
    ApplisChoisies: vi.fn(async () => ({
      present: true, total: 5, faites: 2, restantes: ['vlc', 'filee', 'ffmpeg'],
    })),
    InstallerApplisChoisies: vi.fn(async () => ({
      total: 5, faites: 5, restantes: [],
      resultats: [
        { id: 'vlc', ok: true, etat: 'pret', message: 'VLC est prêt.' },
        { id: 'filee', ok: true, etat: 'pret', message: 'Filee est prêt.' },
        { id: 'ffmpeg', ok: true, etat: 'pret', message: 'ffmpeg est prêt.' },
      ],
      message: 'Tes applis sont installées.',
    })),
    ...surcharges,
  }
  vi.stubGlobal('go', { main: { App: app } })
  vi.stubGlobal('runtime', { EventsOn: vi.fn() })
  return app
}

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

describe('applis choisies (lot 19-6)', () => {
  it('titre et règle de démarrage', () => {
    const etat = { present: true, total: 5, faites: 2, restantes: ['vlc'] }
    expect(titreChoix(etat)).toBe("J'installe tes applis : 2 sur 5")
    expect(doitLancerChoix(true, etat, false, false)).toBe(true)
    expect(doitLancerChoix(false, etat, false, false)).toBe(false)
    expect(doitLancerChoix(true, etat, true, false)).toBe(false)
    expect(doitLancerChoix(true, { ...etat, restantes: [] }, false, false)).toBe(false)
  })

  it('licence valable : bandeau réel et installation sans question', async () => {
    const app = poserPont()
    render(<App />)
    expect(await screen.findByText("J'installe tes applis : 2 sur 5")).toBeTruthy()
    await waitFor(() => expect(app.InstallerApplisChoisies).toHaveBeenCalledTimes(1))
    // Tout fait : le bandeau disparaît.
    await waitFor(() =>
      expect(screen.queryByText(/J'installe tes applis/)).toBeNull())
  })

  it('sans licence : bandeau là, rien ne part', async () => {
    const app = poserPont({ LicenceEtat: vi.fn(async () => licence('absente')) })
    render(<App />)
    expect(await screen.findByText("J'installe tes applis : 2 sur 5")).toBeTruthy()
    expect(screen.getByText(/dès que ta licence sera là/)).toBeTruthy()
    expect(app.InstallerApplisChoisies).not.toHaveBeenCalled()
  })

  it('échec (pas d’internet) : reste à installer, reprise au bouton', async () => {
    const installer = vi.fn(async () => ({
      total: 5, faites: 4, restantes: ['vlc'],
      resultats: [{
        id: 'vlc', ok: false, etat: 'probleme',
        message: "Pas d'internet pour l'instant : VLC reste à installer.",
      }],
      message: 'Certaines applis restent à installer.',
    }))
    const app = poserPont({ InstallerApplisChoisies: installer })
    render(<App />)
    const bouton = await screen.findByRole('button', {
      name: 'Installer les applis restantes',
    })
    expect(screen.getByText("J'installe tes applis : 4 sur 5")).toBeTruthy()
    expect(app.InstallerApplisChoisies).toHaveBeenCalledTimes(1)
    fireEvent.click(bouton)
    await waitFor(() => expect(app.InstallerApplisChoisies).toHaveBeenCalledTimes(2))
  })
})

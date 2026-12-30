import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { VueOutil } from './outils'

function vue(partiel: Partial<VueOutil>): VueOutil {
  return {
    id: 'vlc', nom: 'VLC', usage: 'Lit tes vidéos et tes musiques.',
    version: '3.0.24', place: 82_765_861, coche: true, remarque: '',
    etat: 'non-installe', raison: '', chemin: '', dossier: '',
    supprimable: false, ...partiel,
  }
}

// Double des bindings Wails.
function poserPont(vues: VueOutil[], surcharges: Record<string, unknown> = {}) {
  const app = {
    Outils: vi.fn(async () => vues),
    LicenceEtat: vi.fn(async () => ({
      etat: 'valable', message: '', type: 'vie', fin: '',
      numero_pc: 'GD6K-H9MC-TM5B-D5ZA', peut_travailler: true,
    })),
    LicenceActiver: vi.fn(async () => ({
      etat: 'valable', message: '', type: 'vie', fin: '',
      numero_pc: 'GD6K-H9MC-TM5B-D5ZA', peut_travailler: true,
    })),
    Installer: vi.fn(async (id: string) => ({ id, ok: true, etat: 'pret', message: 'Prêt.' })),
    VersionApp: vi.fn(async () => '1.0.0'),
    VerifierMisesAJour: vi.fn(async () => true),
    TelechargerInstaller: vi.fn(async (id: string) => ({ id, ok: true, etat: 'pret', message: 'Prêt.' })),
    RelierBrowse: vi.fn(async () => true),
    Supprimer: vi.fn(async (id: string) => ({ id, ok: true, etat: 'non-installe', message: 'Supprimé.' })),
    UtiliserMaCopie: vi.fn(async (id: string) => ({ id, ok: true, etat: 'copie', message: 'Noté.' })),
    OuvrirDossier: vi.fn(async (id: string) => ({ id, ok: true, etat: 'pret', message: '' })),
    ConfirmerLiaison: vi.fn(async () => {}),
    Journal: vi.fn(async () => ['ligne de journal']),
    Licences: vi.fn(async () => [{ id: 'vlc', nom: 'VLC', version: '3.0.24', editeur: 'VideoLAN', licence: 'GPLv2', enClair: 'Gratuit, même au travail.', source: 'https://example.invalid/src', texte: 'Licence : GPLv2' }]),
    ...surcharges,
  }
  vi.stubGlobal('go', { main: { App: app } })
  vi.stubGlobal('runtime', { EventsOn: vi.fn() })
  return app
}

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

describe('écran des outils', () => {
  it('montre les états des cartes, sans mot technique', async () => {
    poserPont([
      vue({}),
      vue({ id: 'browse', nom: 'Browse', etat: 'a-relier', usage: 'Lit des pages.' }),
      vue({ id: 'filee', nom: 'Filee', etat: 'deja-sur-pc', usage: 'Range tes fichiers.' }),
      vue({ id: 'ffmpeg', nom: 'ffmpeg', etat: 'pret', supprimable: true, dossier: 'C:\\Outils\\ffmpeg' }),
    ])
    render(<App />)
    expect(await screen.findByText('Outils de MarexGen')).toBeTruthy()
    expect(screen.getByText('Non installé')).toBeTruthy()
    expect(screen.getByText('À relier')).toBeTruthy()
    expect(screen.getByText('Déjà sur ce PC')).toBeTruthy()
    expect(screen.getByText('Prêt')).toBeTruthy()
    expect(screen.getAllByText(/environ 83 Mo/).length).toBeGreaterThan(0)
    // Déjà sur ce PC : pas de bouton Supprimer pour lui.
    expect(screen.getAllByText('Supprimer')).toHaveLength(1)
  })

  it('suppression seulement après confirmation', async () => {
    const app = poserPont([
      vue({ etat: 'pret', supprimable: true, dossier: 'C:\\Outils\\vlc' }),
    ])
    render(<App />)
    fireEvent.click(await screen.findByText('Supprimer'))
    expect(app.Supprimer).not.toHaveBeenCalled()
    fireEvent.click(screen.getByText('Oui, supprimer'))
    await waitFor(() => expect(app.Supprimer).toHaveBeenCalledWith('vlc'))
  })

  it('page Browse : relie, puis se ferme seule ; réessai sinon', async () => {
    const relier = vi.fn(async () => true).mockResolvedValueOnce(false)
    poserPont([vue({ id: 'browse', nom: 'Browse', etat: 'a-relier' })], { RelierBrowse: relier })
    render(<App />)
    fireEvent.click(await screen.findByText('Terminer la liaison'))
    fireEvent.click(screen.getByRole('button', { name: 'Relier mon navigateur' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Réessayer' }))
    expect(await screen.findByText('Outils de MarexGen')).toBeTruthy()
    expect(relier).toHaveBeenCalledTimes(2)
  })

  it('Tout installer : la page Browse attend la fin des autres', async () => {
    const app = poserPont(
      [vue({ id: 'browse', nom: 'Browse' }), vue({})],
      { Installer: vi.fn(async (id: string) => ({ id, ok: true, etat: id === 'browse' ? 'a-relier' : 'pret', message: '' })) },
    )
    render(<App />)
    await screen.findByText('VLC')
    fireEvent.click(screen.getAllByRole('button', { name: 'Tout installer' })[0]!)
    expect(await screen.findByText('Relier Browse à ton navigateur')).toBeTruthy()
    expect(app.Installer).toHaveBeenCalledTimes(2)
  })

  it('journal replié par défaut, licences accessibles', async () => {
    poserPont([vue({})])
    render(<App />)
    await screen.findByText('VLC')
    expect(screen.queryByText('ligne de journal')).toBeNull()
    fireEvent.click(screen.getByText('Détails'))
    expect(await screen.findByText('ligne de journal')).toBeTruthy()
    fireEvent.click(screen.getByText('Licences des programmes'))
    fireEvent.click(await screen.findByText('Lire le texte officiel'))
    expect(await screen.findByText(/Licence : GPLv2/)).toBeTruthy()
  })
})

describe('licence (lot 19-3)', () => {
  it('sans licence : robot désolé, numéro, champ, installer bloqué', async () => {
    poserPont([vue({})], {
      LicenceEtat: vi.fn(async () => ({
        etat: 'absente', message: 'Il te faut une licence.',
        type: '', fin: '', numero_pc: 'GD6K-H9MC-TM5B-D5ZA',
        peut_travailler: false,
      })),
    })
    const { container } = render(<App />)
    // Défaut 3 (lot 19-4) : la phrase une seule fois, dans la bulle du
    // robot (mots en spans, d'où le texte complet), et pas de bouton
    // Fermer dans cette bulle.
    await waitFor(() =>
      expect(container.textContent).toContain("Active d'abord MarexGen"),
    )
    const occurrences = (container.textContent ?? '').split("Active d'abord MarexGen").length - 1
    expect(occurrences).toBe(1)
    expect(screen.queryByRole('button', { name: 'Fermer' })).toBeNull()
    expect(screen.getByText('GD6K-H9MC-TM5B-D5ZA')).toBeTruthy()
    expect(screen.getByLabelText('Ta licence')).toBeTruthy()
    const installer = screen.getByRole('button', { name: 'Installer' })
    expect((installer as HTMLButtonElement).disabled).toBe(true)
  })

  it('licence finie : message, installer bloqué, supprimer possible', async () => {
    poserPont([vue({ etat: 'pret', supprimable: true, dossier: 'C:\\Outils\\vlc' }),
      vue({ id: 'filee', nom: 'Filee' })], {
      LicenceEtat: vi.fn(async () => ({
        etat: 'finie',
        message: 'Ta licence est finie depuis le 01/01/2026. Tes documents sont toujours là.',
        type: 'annuelle', fin: '2026-01-01',
        numero_pc: 'GD6K-H9MC-TM5B-D5ZA', peut_travailler: false,
      })),
    })
    const { container } = render(<App />)
    // Message une seule fois, dans la bulle du robot (défaut 3).
    await waitFor(() => expect(container.textContent).toContain('finie depuis'))
    expect((container.textContent ?? '').split('finie depuis').length - 1).toBe(1)
    expect(screen.queryByRole('button', { name: 'Fermer' })).toBeNull()
    expect((screen.getByRole('button', { name: 'Installer' }) as HTMLButtonElement).disabled).toBe(true)
    expect((screen.getByRole('button', { name: 'Supprimer' }) as HTMLButtonElement).disabled).toBe(false)
  })
})

describe('téléchargement et mises à jour (lot 19-4)', () => {
  it('paquet absent : Télécharger et installer avec la taille, version affichée', async () => {
    const app = poserPont([
      vue({
        paquetPresent: false, distantVersion: '3.0.25', distantTaille: 147_000_000,
      }),
    ])
    render(<App />)
    const bouton = await screen.findByRole('button', {
      name: 'Télécharger et installer (147 Mo)',
    })
    expect(screen.getByText('Version 3.0.25 à télécharger.')).toBeTruthy()
    expect(await screen.findByText('MarexGen-Tools 1.0.0')).toBeTruthy()
    fireEvent.click(bouton)
    await waitFor(() =>
      expect(app.TelechargerInstaller).toHaveBeenCalledWith('vlc', '3.0.25', 147_000_000),
    )
    expect(app.Installer).not.toHaveBeenCalled()
  })

  it('taille pas encore connue : confirmation avec la taille avant de télécharger', async () => {
    const telecharger = vi.fn(async (id: string, version: string, _taille: number) =>
      version === ''
        ? { id, ok: false, etat: 'a-confirmer', message: '', version: '3.0.25', taille: 147_000_000 }
        : { id, ok: true, etat: 'pret', message: 'VLC est prêt.' },
    )
    poserPont([vue({ paquetPresent: false })], { TelechargerInstaller: telecharger })
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Télécharger et installer' }))
    expect(await screen.findByText(/Télécharger et installer VLC 3\.0\.25 \(147 Mo\)/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Oui, télécharger' }))
    await waitFor(() =>
      expect(telecharger).toHaveBeenLastCalledWith('vlc', '3.0.25', 147_000_000),
    )
  })

  it('mise à jour sur la carte et Tout mettre à jour ; Hex sans bouton', async () => {
    const app = poserPont([
      vue({
        etat: 'pret', origine: 'tools', versionInstallee: '3.0.24',
        majVersion: '3.0.25', majTaille: 147_000_000, supprimable: true,
        dossier: 'C:\\Outils\\vlc',
      }),
      vue({
        id: 'hex', nom: 'Hex', etat: 'pret', autoMaj: true, origine: 'tools',
        versionInstallee: '3.9.1', distantVersion: '4.0.0', distantTaille: 30_000_000,
      }),
      vue({
        id: 'browse', nom: 'Browse', etat: 'pret', autoMaj: true, origine: 'tools',
        versionInstallee: '0.5.2', distantVersion: '0.6.0', distantTaille: 5_000_000,
      }),
    ])
    render(<App />)
    expect(await screen.findByText(/Version 3\.0\.25 prête à installer \(147 Mo\)/)).toBeTruthy()
    expect(screen.getByText('Hex se met à jour tout seul.')).toBeTruthy()
    expect(screen.getByText('Browse se met à jour tout seul.')).toBeTruthy()
    // Un seul bouton Mettre à jour (VLC), aucun pour Hex/Browse.
    expect(screen.getAllByRole('button', { name: 'Mettre à jour' })).toHaveLength(1)
    fireEvent.click(screen.getByRole('button', { name: 'Tout mettre à jour' }))
    await waitFor(() =>
      expect(app.TelechargerInstaller).toHaveBeenCalledWith('vlc', '3.0.25', 147_000_000),
    )
    expect(app.TelechargerInstaller).toHaveBeenCalledTimes(1)
  })
})

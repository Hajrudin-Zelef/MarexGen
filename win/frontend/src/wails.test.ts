import { afterEach, describe, expect, it, vi } from 'vitest'
import { app, souscrire } from './wails'

// Doubles du runtime Wails : window.go.main.App (bindings Task 7) et
// window.runtime (événements pont:*). wails.ts doit lire window à chaque appel
// pour que ces stubs soient pris en compte.
const appGo = {
  Authentifier: vi.fn(),
  ListerSessions: vi.fn(),
}
const runtime = {
  EventsOn: vi.fn(),
  EventsOff: vi.fn(),
}

function installerRuntime(): void {
  vi.stubGlobal('window', {
    go: { main: { App: appGo } },
    runtime,
  })
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.resetAllMocks()
})

describe('app (bindings typés)', () => {
  it('Authentifier délègue au binding Go avec le mot de passe', async () => {
    installerRuntime()
    appGo.Authentifier.mockResolvedValue({ nom: 'auth_ok' })

    const rep = await app.Authentifier('mot-de-passe')

    expect(appGo.Authentifier).toHaveBeenCalledOnce()
    expect(appGo.Authentifier).toHaveBeenCalledWith('mot-de-passe')
    expect(rep).toEqual({ nom: 'auth_ok' })
  })

  it('ListerSessions délègue au binding Go et transmet la liste', async () => {
    installerRuntime()
    const liste = [{ id: 'a', titre: 'Titre', 'modifié': '2026-12-01T10:00:00Z' }]
    appGo.ListerSessions.mockResolvedValue(liste)

    const sessions = await app.ListerSessions()

    expect(appGo.ListerSessions).toHaveBeenCalledOnce()
    expect(sessions).toEqual(liste)
  })

  it('ListerSessions normalise le null Go (slice nil) en tableau vide', async () => {
    installerRuntime()
    appGo.ListerSessions.mockResolvedValue(null)

    const sessions = await app.ListerSessions()

    expect(sessions).toEqual([]) // ruling Task 7 : la UI ne voit jamais null
  })
})

describe('souscrire (événements pont:*)', () => {
  it('enregistre le callback via EventsOn et renvoie un désabonnement via EventsOff', () => {
    installerRuntime()
    const cb = vi.fn()

    const desabonner = souscrire('pont:tour_fin', cb)

    expect(runtime.EventsOn).toHaveBeenCalledOnce()
    expect(runtime.EventsOn).toHaveBeenCalledWith('pont:tour_fin', cb)

    desabonner()

    expect(runtime.EventsOff).toHaveBeenCalledOnce()
    expect(runtime.EventsOff).toHaveBeenCalledWith('pont:tour_fin')
  })

  it('le désabonnement est lié au nom souscrit', () => {
    installerRuntime()
    const cb = vi.fn()

    const desabonner = souscrire('pont:texte_delta', cb)
    desabonner()

    expect(runtime.EventsOff).toHaveBeenCalledWith('pont:texte_delta')
  })
})

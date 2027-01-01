import { afterEach, describe, expect, it, vi } from 'vitest'
import { app, souscrire } from './wails'

// Doubles du runtime Wails : window.go.main.App (bindings Task 7) et
// window.runtime (événements pont:*). wails.ts doit lire window à chaque appel
// pour que ces stubs soient pris en compte.
const appGo = {
  Authentifier: vi.fn(),
  ListerSessions: vi.fn(),
  ParametresLire: vi.fn(),
  ParametresEcrire: vi.fn(),
  ListerCompetences: vi.fn(),
  Autoriser: vi.fn(),
  ReprendreEtape: vi.fn(),
  RechercheSpontaneeRefuser: vi.fn(),
  ListerDepenses: vi.fn(),
  CoffreStatut: vi.fn(),
  ListerNavigateurs: vi.fn(),
  BrowseStatut: vi.fn(),
  Partager: vi.fn(),
  SessionRetenue: vi.fn(),
  CreerCoffre: vi.fn(),
  CoffreExiste: vi.fn(),
  ActivationPreparer: vi.fn(),
  ActivationChoisir: vi.fn(),
  PremierLancementActivation: vi.fn(),
  PremierLancementCle: vi.fn(),
  ArreterPartage: vi.fn(),
  StatutPartage: vi.fn(),
  DicteeDemarrer: vi.fn(),
  DicteeArreter: vi.fn(),
  StatutDictee: vi.fn(),
  EnvoyerVocal: vi.fn(),
  CompterMemos: vi.fn(),
  LicenceEtat: vi.fn(),
  LicenceActiver: vi.fn(),
  LicenceVendeurEtat: vi.fn(),
}
const runtime = {
  EventsOn: vi.fn(),
  EventsOff: vi.fn(),
  Quit: vi.fn(),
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

  it('lot 19-1 : les quatre bindings d’activation délèguent à Go', async () => {
    installerRuntime()
    appGo.ActivationPreparer.mockResolvedValue({ code: 'ABCD1234EFGH', fichier: 'Activation-test.marexgen' })
    appGo.ActivationChoisir.mockResolvedValue({ nom: 'Activation-test.marexgen' })
    appGo.PremierLancementActivation.mockResolvedValue({ nom: 'ok', fournisseur: 'deepseek' })
    appGo.PremierLancementCle.mockResolvedValue({ nom: 'ok', fournisseur: 'openrouter' })

    expect(await app.ActivationPreparer('Test', 'deepseek', 'sk-x', 'tavily', 'tvly-x', 'GD6K-H9MC-TM5B-D5ZA', 'annuelle'))
      .toEqual({ code: 'ABCD1234EFGH', fichier: 'Activation-test.marexgen' })
    expect(appGo.ActivationPreparer).toHaveBeenCalledWith('Test', 'deepseek', 'sk-x', 'tavily', 'tvly-x', 'GD6K-H9MC-TM5B-D5ZA', 'annuelle')
    expect(await app.ActivationChoisir()).toEqual({ nom: 'Activation-test.marexgen' })
    expect(await app.PremierLancementActivation('mdp', 'ABCD1234EFGH', ''))
      .toEqual({ nom: 'ok', fournisseur: 'deepseek' })
    expect(appGo.PremierLancementActivation).toHaveBeenCalledWith('mdp', 'ABCD1234EFGH', '')
    expect(await app.PremierLancementCle('mdp', 'openrouter', 'sk-x', 'MGX1-test'))
      .toEqual({ nom: 'ok', fournisseur: 'openrouter' })
    expect(appGo.PremierLancementCle).toHaveBeenCalledWith('mdp', 'openrouter', 'sk-x', 'MGX1-test')
  })

  it('lot 19-1 : binding absent → erreur claire, pas de rejet', async () => {
    vi.stubGlobal('window', { go: { main: { App: {} } }, runtime })

    expect((await app.ActivationPreparer('Test', 'deepseek', 'sk-x', '', '', '', '')).erreur).toBeTruthy()
    expect((await app.ActivationChoisir()).erreur).toBeTruthy()
    expect((await app.PremierLancementActivation('mdp', 'CODE', '')).nom).toBe('erreur')
    expect((await app.PremierLancementCle('mdp', 'deepseek', 'sk-x', '')).nom).toBe('erreur')
  })

  it('lot 19-3 : bindings licence délèguent, absent = jamais valable', async () => {
    installerRuntime()
    appGo.LicenceEtat.mockResolvedValue({ etat: 'valable', numero_pc: 'GD6K-H9MC-TM5B-D5ZA' })
    expect((await app.LicenceEtat()).etat).toBe('valable')
    vi.stubGlobal('window', { go: { main: { App: {} } }, runtime })
    expect((await app.LicenceEtat()).etat).not.toBe('valable')
    expect((await app.LicenceVendeurEtat()).visible).toBe(false)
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

describe('paramètres (bindings lot 1)', () => {
  it('ParametresLire délègue au binding Go et transmet l’objet', async () => {
    installerRuntime()
    const reglages = {
      theme: 'sombre',
      palette: 'violet',
      modele_prioritaire: '',
      web_defaut: false,
      mode_agent: 'agent',
      permission: 'lecture',
      skills_actifs: ['code-review'],
    }
    appGo.ParametresLire.mockResolvedValue(reglages)

    const lus = await app.ParametresLire()

    expect(appGo.ParametresLire).toHaveBeenCalledOnce()
    expect(lus).toEqual(reglages)
  })

  it('ParametresLire transmet le null Go (pont muet) sans fabriquer de défauts', async () => {
    installerRuntime()
    appGo.ParametresLire.mockResolvedValue(null)

    const lus = await app.ParametresLire()

    expect(lus).toBeNull() // l'UI garde son amorçage local
  })

  it('ParametresEcrire transmet la clé et la valeur au binding Go', async () => {
    installerRuntime()
    appGo.ParametresEcrire.mockResolvedValue({ nom: 'ok' })

    const rep = await app.ParametresEcrire('web_defaut', false)

    expect(appGo.ParametresEcrire).toHaveBeenCalledWith('web_defaut', false)
    expect(rep).toEqual({ nom: 'ok' })
  })
})

describe('paramètres (robustesse du seam)', () => {
  it('ParametresLire retourne null si le binding rejette', async () => {
    installerRuntime()
    appGo.ParametresLire.mockRejectedValue(new Error('pont mort'))

    const lus = await app.ParametresLire()

    expect(lus).toBeNull()
  })

  it('ParametresEcrire normalise un rejet Wails en réponse erreur', async () => {
    installerRuntime()
    appGo.ParametresEcrire.mockRejectedValue(new Error('IPC fermé'))

    const rep = await app.ParametresEcrire('theme', 'sombre')

    expect(rep.nom).toBe('erreur')
    expect(rep.message).toContain('IPC fermé')
  })
})

describe('compétences et volet (bindings lot 2)', () => {
  it('ListerCompetences délègue au binding Go (envoi sec)', async () => {
    installerRuntime()
    appGo.ListerCompetences.mockResolvedValue(undefined)

    await app.ListerCompetences()

    expect(appGo.ListerCompetences).toHaveBeenCalledOnce()
  })

  it('Autoriser transmet les quatre booléens au binding Go (reporter = Plus tard)', async () => {
    installerRuntime()
    appGo.Autoriser.mockResolvedValue(undefined)

    await app.Autoriser(true, false, true, false)
    await app.Autoriser(false, false, false, true)

    expect(appGo.Autoriser).toHaveBeenCalledWith(true, false, true, false)
    expect(appGo.Autoriser).toHaveBeenLastCalledWith(false, false, false, true)
  })

  it('ReprendreEtape / RechercheSpontaneeRefuser délèguent l’id au binding Go', async () => {
    installerRuntime()
    appGo.ReprendreEtape.mockResolvedValue(undefined)
    appGo.RechercheSpontaneeRefuser.mockResolvedValue(undefined)

    await app.ReprendreEtape('etape-1')
    await app.RechercheSpontaneeRefuser('rech-1')

    expect(appGo.ReprendreEtape).toHaveBeenCalledWith('etape-1')
    expect(appGo.RechercheSpontaneeRefuser).toHaveBeenCalledWith('rech-1')
  })
})

describe('compte & info (bindings lot 3)', () => {
  it('ListerDepenses délègue au binding Go (envoi sec)', async () => {
    installerRuntime()
    appGo.ListerDepenses.mockResolvedValue(undefined)

    await app.ListerDepenses()

    expect(appGo.ListerDepenses).toHaveBeenCalledOnce()
  })

  it('CoffreStatut délègue au binding Go (envoi sec)', async () => {
    installerRuntime()
    appGo.CoffreStatut.mockResolvedValue(undefined)

    await app.CoffreStatut()

    expect(appGo.CoffreStatut).toHaveBeenCalledOnce()
  })

  it('CreerCoffre transmet mots de passe et clés au binding Go', async () => {
    installerRuntime()
    appGo.CreerCoffre.mockResolvedValue({ nom: 'ok' })
    const cles = { openrouter_api_key: '', deepseek_api_key: 'sk-test', opencode_go_api_key: '' }

    await expect(app.CreerCoffre('secret-coffre', 'secret-app', cles)).resolves.toEqual({ nom: 'ok' })
    expect(appGo.CreerCoffre).toHaveBeenCalledWith('secret-coffre', 'secret-app', cles)
  })

  it('CoffreExiste transmet le booléen du binding Go', async () => {
    installerRuntime()
    appGo.CoffreExiste.mockResolvedValue(false)

    await expect(app.CoffreExiste()).resolves.toBe(false)
    expect(appGo.CoffreExiste).toHaveBeenCalledOnce()
  })

  it('ListerNavigateurs délègue au binding Go (envoi sec)', async () => {
    installerRuntime()
    appGo.ListerNavigateurs.mockResolvedValue(undefined)

    await app.ListerNavigateurs()

    expect(appGo.ListerNavigateurs).toHaveBeenCalledOnce()
  })
})

describe('quitter (lot 4)', () => {
  it('quitter appelle le runtime Wails Quit', () => {
    installerRuntime()

    app.quitter()

    expect(runtime.Quit).toHaveBeenCalledOnce()
  })

  it('quitter lève une erreur explicite hors WebView2', () => {
    vi.stubGlobal('window', {})

    expect(() => app.quitter()).toThrow('Wails indisponible')
  })
})

describe('garde-fou suppression (binding M5)', () => {
  it('CompterMemos transmet l’id de session au binding Go', async () => {
    installerRuntime()
    appGo.CompterMemos.mockResolvedValue(undefined)

    await app.CompterMemos('sess_1')

    expect(appGo.CompterMemos).toHaveBeenCalledWith('sess_1')
  })
})

describe('browse_statut (phase 2)', () => {
  it('BrowseStatut délègue au binding Go (envoi sec)', async () => {
    installerRuntime()
    appGo.BrowseStatut.mockResolvedValue(undefined)

    await app.BrowseStatut()

    expect(appGo.BrowseStatut).toHaveBeenCalledOnce()
  })
})

describe('partage téléphone (phase 2)', () => {
  it('Partager délègue au binding Go et transmet le résultat', async () => {
    installerRuntime()
    const info = { disponible: true, actif: true, url: 'https://a.opentunnel.xyz', jeton: 'j' }
    appGo.Partager.mockResolvedValue(info)

    await expect(app.Partager()).resolves.toEqual(info)
    expect(appGo.Partager).toHaveBeenCalledOnce()
  })

  it('StatutPartage délègue au binding Go', async () => {
    installerRuntime()
    appGo.StatutPartage.mockResolvedValue({ disponible: false, actif: false })

    await app.StatutPartage()

    expect(appGo.StatutPartage).toHaveBeenCalledOnce()
  })

  it('ArreterPartage délègue au binding Go (envoi sec)', async () => {
    installerRuntime()
    appGo.ArreterPartage.mockResolvedValue(undefined)

    await app.ArreterPartage()

    expect(appGo.ArreterPartage).toHaveBeenCalledOnce()
  })
})

describe('dictée vocale (phase 2)', () => {
  it('StatutDictee délègue au binding Go', async () => {
    installerRuntime()
    appGo.StatutDictee.mockResolvedValue({ disponible: true })

    await expect(app.StatutDictee()).resolves.toEqual({ disponible: true })
    expect(appGo.StatutDictee).toHaveBeenCalledOnce()
  })

  it('DicteeDemarrer transmet le résultat du binding Go', async () => {
    installerRuntime()
    appGo.DicteeDemarrer.mockResolvedValue({})

    await expect(app.DicteeDemarrer()).resolves.toEqual({})
    expect(appGo.DicteeDemarrer).toHaveBeenCalledOnce()
  })

  it('DicteeArreter transmet la transcription', async () => {
    installerRuntime()
    appGo.DicteeArreter.mockResolvedValue({ texte: 'bonjour' })

    await expect(app.DicteeArreter()).resolves.toEqual({ texte: 'bonjour' })
    expect(appGo.DicteeArreter).toHaveBeenCalledOnce()
  })
})

describe('actualiser (rechargement interface)', () => {
  it('actualiser appelle le runtime Wails WindowReload', () => {
    const recharger = vi.fn()
    vi.stubGlobal('window', { runtime: { WindowReload: recharger } })

    app.actualiser()

    expect(recharger).toHaveBeenCalledOnce()
    vi.unstubAllGlobals()
  })
})

describe('session retenue (rechargement interface)', () => {
  it('SessionRetenue délègue au binding Go', async () => {
    installerRuntime()
    appGo.SessionRetenue.mockResolvedValue(true)

    await expect(app.SessionRetenue()).resolves.toBe(true)
    expect(appGo.SessionRetenue).toHaveBeenCalledOnce()
  })
})

describe('lot 10 : surDepotFichiers', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('hors WebView2 : sans effet, désabonnement sans erreur', async () => {
    const { surDepotFichiers } = await import('./wails')
    vi.stubGlobal('window', {})
    const off = surDepotFichiers(() => undefined)
    expect(() => off()).not.toThrow()
  })

  it('abonnement sans cible CSS, chemins vides filtrés, dépôt vide ignoré, écouteur de Go jamais retiré', async () => {
    const { surDepotFichiers } = await import('./wails')
    let rappel: ((x: number, y: number, chemins: string[]) => void) | null = null
    const OnFileDrop = vi.fn((cb: (x: number, y: number, chemins: string[]) => void) => {
      rappel = cb
    })
    const OnFileDropOff = vi.fn()
    vi.stubGlobal('window', { runtime: { OnFileDrop, OnFileDropOff } })
    const recus: string[][] = []
    const off = surDepotFichiers((c) => recus.push(c))
    expect(OnFileDrop).toHaveBeenCalledWith(expect.any(Function), false)
    rappel!(1, 2, ['C:\\a.txt', '', '  '])
    rappel!(1, 2, [])
    expect(recus).toEqual([['C:\\a.txt']])
    off()
    rappel!(1, 2, ['C:\\b.txt'])
    expect(recus).toHaveLength(1)
    surDepotFichiers((c) => recus.push(c))
    rappel!(1, 2, ['C:\\c.txt'])
    expect(recus).toEqual([['C:\\a.txt'], ['C:\\c.txt']])
    expect(OnFileDrop).toHaveBeenCalledTimes(1)
    expect(OnFileDropOff).not.toHaveBeenCalled()
  })
})

describe('lot 15 : fournisseurs (bindings et replis)', () => {
  it('délègue aux bindings Go et normalise les champs absents', async () => {
    const go = {
      FournisseursEtat: vi.fn(async () => ({
        fournisseurs: [{ id: 'openrouter', nom: 'OpenRouter', groupe: 'ligne', url: 'https://openrouter.ai/api/v1', modeles: ['auto/chat:free'], actif: true, etat: 'pret', meme_url: false, contexte: 0, delai: 0 }],
      })),
      FournisseurTester: vi.fn(async () => ({ fournisseur: 'openrouter', etat: 'pret', message: 'ok', modele: 'auto/chat:free', duree_ms: 42 })),
      FournisseurCleEnregistrer: vi.fn(async () => ({ enregistree: true, indice: '••••abcd' })),
      FournisseurCleSupprimer: vi.fn(async () => ({ enregistree: false })),
    }
    vi.stubGlobal('window', { go: { main: { App: go } }, runtime })
    const etat = await app.FournisseursEtat()
    expect(etat.fournisseurs[0]?.modeles).toEqual(['auto/chat:free'])
    expect(etat.fournisseurs[0]?.indice_cle).toBe('')
    const test = await app.FournisseurTester('openrouter')
    expect(test.catalogue).toEqual([])
    expect(test.duree_ms).toBe(42)
    await expect(app.FournisseurCleEnregistrer('openrouter', 'cle-factice', 'openrouter.ai')).resolves.toEqual({
      enregistree: true, indice: '••••abcd', erreur: undefined,
    })
    await expect(app.FournisseurCleSupprimer('openrouter')).resolves.toEqual({
      enregistree: false, erreur: undefined,
    })
  })

  it('binding absent : replis sûrs, aucune clé prétendue enregistrée', async () => {
    vi.stubGlobal('window', {})
    await expect(app.FournisseursEtat()).resolves.toEqual({ fournisseurs: [] })
    const test = await app.FournisseurTester('ollama')
    expect(test.etat).toBe('injoignable')
    expect(test.catalogue).toEqual([])
    const cle = await app.FournisseurCleEnregistrer('ollama', 'cle-factice', '127.0.0.1')
    expect(cle.enregistree).toBe(false)
    await expect(app.FournisseurCleSupprimer('ollama')).resolves.toMatchObject({ enregistree: false })
  })
})

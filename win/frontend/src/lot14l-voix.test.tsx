import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import Parametres from './components/panneaux/Parametres'
import { texteSansEtapes } from './components/Etapes'
import { PARAMETRES_DEFAUT } from './parametres'
import { app } from './wails'
import {
  abonnerEtatVoix, arreter, choisirVoix, decouperTexte, etatVoix, lire, lireVoixDisponibles,
  pause, reprendre, texteALire, aUnMediaAutomatique,
} from './voix'
import { enregistrerMedia, jouerMedia, jouerYoutube, oublierMedia } from './media'

vi.mock('./wails', () => ({
  app: { LicenceVendeurEtat: async () => ({ visible: false }),
    OuvrirReglagesVocaux: vi.fn(async () => ({ valeur: 'ms-settings:speech' })),
    OuvrirLien: vi.fn(async () => undefined),
    RaccourciParler: vi.fn(async () => ({ valeur: 'Ctrl+Maj+F9' })),
    DefinirRaccourciParler: vi.fn(async (t: string) => ({ valeur: t })),
  },
  souscrire: vi.fn(),
}))

class FausseUtterance {
  text: string
  voice: unknown = null
  lang = ''
  rate = 1
  onend: (() => void) | null = null
  onerror: ((e: { error?: string }) => void) | null = null
  constructor(text: string) {
    this.text = text
  }
}

interface FausseVoix {
  name: string
  lang: string
  localService: boolean
}

function voix(nom: string, lang: string, local: boolean): FausseVoix {
  return { name: nom, lang, localService: local }
}

function installerSynthese(voixInitiales: FausseVoix[]) {
  const synth = {
    voix: [...voixInitiales],
    spoken: [] as FausseUtterance[],
    pauses: 0,
    resumes: 0,
    cancels: 0,
    ecouteurs: {} as Record<string, Array<() => void>>,
    getVoices() {
      return this.voix
    },
    speak(u: FausseUtterance) {
      this.spoken.push(u)
    },
    cancel() {
      this.cancels += 1
    },
    pause() {
      this.pauses += 1
    },
    resume() {
      this.resumes += 1
    },
    addEventListener(nom: string, cb: () => void) {
      ;(this.ecouteurs[nom] ??= []).push(cb)
    },
    declencher(nom: string) {
      for (const cb of this.ecouteurs[nom] ?? []) cb()
    },
  }
  Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true, writable: true })
  Object.defineProperty(window, 'SpeechSynthesisUtterance', {
    value: FausseUtterance, configurable: true, writable: true,
  })
  return synth
}

beforeEach(() => {
  vi.mocked(app.OuvrirReglagesVocaux).mockReset().mockResolvedValue({ valeur: 'ms-settings:speech' })
})

afterEach(() => {
  arreter()
  cleanup()
  vi.restoreAllMocks()
  // Retire les faux globals pour les tests suivants.
  try { delete (window as unknown as { speechSynthesis?: unknown }).speechSynthesis } catch { /* ignoré */ }
  try { delete (window as unknown as { SpeechSynthesisUtterance?: unknown }).SpeechSynthesisUtterance } catch { /* ignoré */ }
})

describe('lot 14l : moteur vocal', () => {
  it('choix de voix : choisie, fr-FR, fr-CA, aucune ; voix en ligne jamais prise seule', () => {
    const frFr = voix('Hortense', 'fr-FR', true)
    const frCa = voix('Élodie', 'fr-CA', true)
    const en = voix('Zira', 'en-US', true)
    const enLigne = voix('Online FR', 'fr-FR', false)
    expect(choisirVoix([frCa as never, frFr as never, en as never, enLigne as never])?.name).toBe('Hortense')
    expect(choisirVoix([frCa as never, frFr as never], { voixNom: 'Élodie' })?.name).toBe('Élodie')
    expect(choisirVoix([frCa as never, frFr as never], { voixNom: 'Disparue' })?.name).toBe('Hortense')
    expect(choisirVoix([frCa as never, en as never])?.name).toBe('Élodie')
    expect(choisirVoix([en as never, enLigne as never])).toBeNull()
    expect(choisirVoix([enLigne as never])).toBeNull()

    const synth = installerSynthese([en, enLigne])
    const etats: string[] = []
    const off = abonnerEtatVoix((e) => { if (e.erreur) etats.push(e.erreur) })
    lire('r1', 'Bonjour')
    expect(synth.spoken.length).toBe(0)
    expect(etatVoix().erreur).toBe('Aucune voix française sur ce PC')
    expect(etats).toContain('Aucune voix française sur ce PC')
    off()
  })

  it('voix arrivées en retard : attend voiceschanged puis parle', () => {
    const synth = installerSynthese([])
    lire('r1', 'Bonjour', { vitesse: 1.2 })
    expect(synth.spoken.length).toBe(0)
    synth.voix = [voix('Hortense', 'fr-FR', true)]
    synth.declencher('voiceschanged')
    expect(synth.spoken.length).toBe(1)
    expect(synth.spoken[0]?.text).toBe('Bonjour')
    expect((synth.spoken[0]?.voice as FausseVoix).name).toBe('Hortense')
    expect(synth.spoken[0]?.rate).toBe(1.2)
    expect(etatVoix().etat).toBe('lecture')
    expect(etatVoix().id).toBe('r1')
  })

  it('découpage : phrases <=180, nombres intacts, sans ponctuation, 12 000 caractères', () => {
    const longue = `${'Une phrase assez longue pour dépasser la limite. '.repeat(8)}Fin.`
    for (const m of decouperTexte(longue)) expect(m.length).toBeLessThanOrEqual(180)
    expect(decouperTexte(longue).length).toBeGreaterThan(1)
    const nombres = `${'a'.repeat(168)} 3.5 12:30 ${'b'.repeat(30)}`
    const morceaux = decouperTexte(nombres)
    expect(morceaux.every((m) => m.length <= 180)).toBe(true)
    expect(morceaux.join(' ')).toContain('3.5')
    expect(morceaux.join(' ')).toContain('12:30')
    expect(morceaux.some((m) => m.endsWith('3.') || m.startsWith('5 '))).toBe(false)
    const sansPonctuation = Array.from({ length: 80 }, (_, i) => `mot${i}`).join(' ')
    const morceaux2 = decouperTexte(sansPonctuation)
    expect(morceaux2.every((m) => m.length <= 180)).toBe(true)
    expect(morceaux2.join(' ')).toBe(sansPonctuation)
    const tresLong = `${'Phrase. '.repeat(2000)}fin`
    const lu = texteALire(tresLong)
    expect(lu.length).toBeLessThanOrEqual(12000)
    expect(lu).toContain("La suite est à l'écran")
    expect(lu.endsWith("La suite est à l'écran.")).toBe(true)
  })

  it('un seul morceau à la fois, onend tardif ignoré, pause/reprise/arrêt/erreurs', () => {
    const synth = installerSynthese([voix('Hortense', 'fr-FR', true)])
    const texte = `${'Première phrase assez longue. '.repeat(10)}Dernière.`
    lire('r1', texte)
    const premier = synth.spoken[0]!
    expect(synth.spoken.length).toBe(1)
    premier.onend?.()
    expect(synth.spoken.length).toBe(2)
    // onend tardif de l'ancienne lecture après une nouvelle : rien
    const ancien = synth.spoken[0]!
    lire('r2', 'Nouveau texte')
    expect(synth.spoken.length).toBe(3)
    const nouveau = synth.spoken[2]!
    ancien.onend?.()
    expect(synth.spoken.length).toBe(3)
    expect(synth.spoken[2]).toBe(nouveau)

    pause()
    expect(synth.pauses).toBe(1)
    expect(etatVoix().etat).toBe('pause')
    const avant = synth.resumes
    reprendre()
    expect(synth.resumes).toBe(avant + 1)
    expect(etatVoix().etat).toBe('lecture')

    // canceled/interrupted = arrêt normal
    nouveau.onerror?.({ error: 'interrupted' })
    expect(etatVoix().etat).toBe('arret')
    expect(etatVoix().erreur).toBeNull()
    lire('r3', 'Encore')
    synth.spoken[synth.spoken.length - 1]!.onerror?.({ error: 'network' })
    expect(etatVoix().etat).toBe('arret')
    expect(etatVoix().erreur).toBe('La lecture vocale a échoué')
    expect(synth.cancels).toBeGreaterThan(0)

    lire('r4', 'Stop')
    const n = synth.spoken.length
    arreter()
    expect(synth.spoken.length).toBe(n)
    synth.spoken[n - 1]?.onend?.()
    expect(synth.spoken.length).toBe(n)
    expect(etatVoix().etat).toBe('arret')
  })

  it('arrêter pendant une pause ne rend pas la lecture suivante muette', () => {
    const synth = installerSynthese([voix('Hortense', 'fr-FR', true)])
    // Comme Chromium : cancel() garde la pause, speak() en pause reste muet.
    let enPause = false
    const parles: string[] = []
    synth.pause = () => { enPause = true }
    synth.resume = () => { enPause = false }
    synth.speak = (u) => { if (!enPause) parles.push(u.text) }
    lire('a', 'Un.')
    pause()
    arreter()
    lire('b', 'Deux.')
    pause()
    lire('c', 'Trois.')
    expect(parles).toEqual(['Un.', 'Deux.', 'Trois.'])
  })

  it('aucune voix installée : le dit au lieu d’attendre sans fin', () => {
    vi.useFakeTimers()
    try {
      const synth = installerSynthese([])
      lire('a', 'Bonjour.')
      vi.advanceTimersByTime(3100)
      expect(etatVoix().erreur).toBe('Aucune voix française sur ce PC')
      lire('b', 'Bonjour.')
      arreter()
      vi.advanceTimersByTime(3100)
      expect(etatVoix().erreur).toBeNull()
      expect(synth.spoken).toHaveLength(0)
    } finally {
      vi.useRealTimers()
    }
  })

  it('API speechSynthesis absente : tout est inactif, aucune exception', () => {
    delete (window as unknown as { speechSynthesis?: unknown }).speechSynthesis
    delete (window as unknown as { SpeechSynthesisUtterance?: unknown }).SpeechSynthesisUtterance
    expect(() => {
      lire('r1', 'Bonjour')
      pause()
      reprendre()
      arreter()
      lireVoixDisponibles()
    }).not.toThrow()
  })
})

describe('lot 14l : texteALire', () => {
  it('lit paragraphes, titres, listes, liens sans adresse, titres de cartes', () => {
    const md = [
      '# Titre **important**',
      '',
      'Bonjour [le site](https://exemple.test/page) et https://direct.test/x',
      '- premier élément',
      '- second élément',
      ':::carte {"type":"encadre","titre":"Différences","elements":[{"titre":"Prix","valeur":"10"}]} :::',
      ':::carte {"type":"youtube","id":"dQw4w9WgXcQ","titre":"Ma vidéo","lire":true} :::',
    ].join('\n')
    const lu = texteALire(md)
    expect(lu).toContain('Titre important')
    expect(lu).toContain('Bonjour le site et')
    expect(lu).not.toContain('https://')
    expect(lu).not.toContain('exemple.test')
    expect(lu).toContain('premier élément\nsecond élément')
    expect(lu).toContain('Différences')
    expect(lu).toContain('Ma vidéo')
    expect(lu).not.toContain('Prix')
    expect(lu).not.toContain('*')
    expect(lu).not.toContain('#')
  })

  it('code, tableaux, cartes voix/sources/fichier, CHOIX, sources, méta, étapes, émojis', () => {
    const md = [
      '# Étape : Cherche',
      'Voici le résultat 😀 👋.',
      '```python',
      'print("secret code")',
      '```',
      '| Col1 | Col2 |',
      '|---|---|',
      '| a | b |',
      ':::carte {"type":"voix","inconnu":1} :::',
      ':::carte {"type":"sources","liens":[{"titre":"Source","url":"https://x.test"}]} :::',
      ':::carte {"type":"fichier","chemin":"C:\\\\a.txt"} :::',
      'Sources : [x](https://x.test)',
      'CHOIX : oui | non',
      '↳ modele · 1.2s',
      'Texte avec secret masqué [secret masqué] visible.',
    ].join('\n')
    const lu = texteALire(md)
    expect(lu).toContain('bloc de code')
    expect(lu).not.toContain('print')
    expect(lu).not.toContain('secret code')
    expect(lu).toContain('tableau')
    expect(lu).not.toContain('Col1')
    expect(lu).not.toContain('|')
    expect(lu).not.toContain('CHOIX')
    expect(lu).not.toContain('oui | non')
    expect(lu).not.toContain('Sources')
    expect(lu).not.toContain('modele')
    expect(lu).not.toContain('Étape')
    expect(lu).not.toContain('😀')
    expect(lu).not.toContain('👋')
    expect(lu).toContain('Voici le résultat')
    expect(lu).toContain('[secret masqué]')
    expect(lu).toContain('Texte avec secret masqué')
    expect(texteALire(':::carte {"type":"voix"} :::')).toBe('')
    expect(texteALire('')).toBe('')
    expect(texteALire('   \n  ')).toBe('')
  })

  it('code exécuté, sorties et phrases de travail ne sont jamais lus', () => {
    const tour = [
      'Je cherche la musique.',
      '```python', '# Étape : Cherche', 'print(1)', '```',
      '<tool_result>', 'C:\\secret\\sortie.txt', '</tool_result>',
      'Voici le résultat.',
    ].join('\n')
    expect(texteALire(texteSansEtapes([tour]))).toBe('Voici le résultat.')
    expect(texteALire(texteSansEtapes(['Exemple :\n```json\n{}\n```\nFin.']))).toBe('Exemple :\nbloc de code\nFin.')
  })

  it('garde les étapes numérotées d’un mode d’emploi, saute les séparateurs', () => {
    expect(texteALire('### Étape 1 : Ouvre le capot\n\n---\n\nFin.')).toBe('Étape 1 : Ouvre le capot\nFin.')
  })

  it('aUnMediaAutomatique détecte les cartes média/YouTube en lecture', () => {
    expect(aUnMediaAutomatique(':::carte {"type":"fichier","chemin":"C:\\\\film.mp4","lire":true} :::')).toBe(true)
    expect(aUnMediaAutomatique(':::carte {"type":"youtube","id":"dQw4w9WgXcQ","lire":true} :::')).toBe(true)
    expect(aUnMediaAutomatique(':::carte {"type":"fichier","chemin":"C:\\\\film.mp4"} :::')).toBe(false)
    expect(aUnMediaAutomatique(':::carte {"type":"voix"} :::')).toBe(false)
  })
})

describe('lot 14l : volet Voix', () => {
  const parametres = { ...PARAMETRES_DEFAUT, voix_auto: false, voix_nom: '', voix_vitesse: 1 }
  function rendreSection(surParametre = vi.fn(), p = parametres) {
    return render(
      <Parametres
        parametres={p}
        surParametre={surParametre}
        modeles={null}
        competences={null}
        surChoisirModele={vi.fn()}
        surBasculerSkill={vi.fn()}
        depenses={null}
        coffre={true}
        cache={null}
        navigateurs={null}
        browse={null}
        dictee={{ disponible: false }}
        partage={null}
        surPartager={vi.fn()}
        surArreterPartage={vi.fn()}
        section="dictee"
        surSection={vi.fn()}
      />,
    )
  }

  it('liste les voix locales françaises, autres langues, en ligne avec avertissement, réglages', async () => {
    const synth = installerSynthese([
      voix('Microsoft Hortense', 'fr-FR', true),
      voix('Microsoft Élodie', 'fr-CA', true),
      voix('Zira', 'en-US', true),
      voix('Online FR', 'fr-FR', false),
    ])
    const surParametre = vi.fn()
    rendreSection(surParametre)
    expect(screen.getByRole('button', { name: 'Voix' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Dictée vocale' })).toBeNull()
    expect(screen.getByRole('heading', { name: 'Voix' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'SAM parle' })).toBeTruthy()
    expect(await screen.findByRole('button', { name: 'Microsoft Hortense' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Microsoft Élodie' })).toBeTruthy()
    expect(screen.getByText('Autres langues')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Zira' })).toBeTruthy()
    expect(screen.getByText('En ligne')).toBeTruthy()
    expect(screen.getByText('Le texte lu est envoyé à Microsoft')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Online FR' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Microsoft Élodie' }))
    expect(surParametre).toHaveBeenCalledWith('voix_nom', 'Microsoft Élodie')
    fireEvent.change(screen.getByLabelText('Vitesse'), { target: { value: '1.2' } })
    expect(surParametre).toHaveBeenCalledWith('voix_vitesse', 1.2)
    fireEvent.click(screen.getByRole('button', { name: 'Lire les réponses à voix haute' }))
    expect(surParametre).toHaveBeenCalledWith('voix_auto', true)

    fireEvent.click(screen.getByRole('button', { name: 'Essayer' }))
    await waitFor(() => expect(synth.spoken.length).toBe(1))
    expect(synth.spoken[0]?.text).toBe('Bonjour, je suis SAM.')
    expect((synth.spoken[0]?.voice as FausseVoix).name).toBe('Microsoft Hortense')

    // Réglages du moment pour Essayer
    cleanup()
    const synth2 = installerSynthese([
      voix('Microsoft Hortense', 'fr-FR', true),
      voix('Microsoft Élodie', 'fr-CA', true),
    ])
    rendreSection(vi.fn(), { ...parametres, voix_nom: 'Microsoft Élodie', voix_vitesse: 1.3 })
    fireEvent.click(await screen.findByRole('button', { name: 'Essayer' }))
    await waitFor(() => expect(synth2.spoken.length).toBe(1))
    expect((synth2.spoken[0]?.voice as FausseVoix).name).toBe('Microsoft Élodie')
    expect(synth2.spoken[0]?.rate).toBe(1.3)
  })

  it('voix arrivées après ouverture du volet (voiceschanged)', async () => {
    const synth = installerSynthese([])
    rendreSection()
    expect(await screen.findByText('Aucune voix française sur ce PC')).toBeTruthy()
    synth.voix = [voix('Hortense', 'fr-FR', true)]
    synth.declencher('voiceschanged')
    expect(await screen.findByRole('button', { name: 'Hortense' })).toBeTruthy()
    expect(screen.queryByText('Aucune voix française sur ce PC')).toBeNull()
  })

  it('aucune voix française : message + Ajouter une voix (binding Go), dictee conservée', async () => {
    installerSynthese([voix('Zira', 'en-US', true)])
    rendreSection()
    expect(await screen.findByText('Aucune voix française sur ce PC')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter une voix' }))
    expect(app.OuvrirReglagesVocaux).toHaveBeenCalledOnce()
    expect(screen.getByRole('heading', { name: 'Tu parles à SAM' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Dicter' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Vocal' })).toBeTruthy()
    expect(screen.getByText(/Il manque Hex, l’outil gratuit qui écrit ce que tu dis/)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Télécharger Hex' })).toBeTruthy()
  })
})

describe('lot 14l : une seule source de son', () => {
  it('Écouter met en pause les médias et arrête YouTube ; lancer un média/YouTube arrête la voix', () => {
    const synth = installerSynthese([voix('Hortense', 'fr-FR', true)])
    const audio = document.createElement('audio')
    const pause = vi.spyOn(audio, 'pause').mockImplementation(() => undefined)
    enregistrerMedia(audio)
    let stopYoutube = 0
    jouerYoutube(() => { stopYoutube += 1 }) // enregistre un lecteur YouTube actif
    lire('r1', 'Bonjour')
    expect(pause).toHaveBeenCalled()
    expect(stopYoutube).toBeGreaterThan(0)
    expect(synth.spoken.length).toBe(1)

    const avant = synth.cancels
    jouerMedia(audio)
    expect(synth.cancels).toBeGreaterThan(avant)
    expect(etatVoix().etat).toBe('arret')

    lire('r2', 'Encore')
    const avant2 = synth.cancels
    jouerYoutube(() => undefined)
    expect(synth.cancels).toBeGreaterThan(avant2)
    oublierMedia(audio)
  })
})

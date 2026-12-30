// Lot 15 « API et Modèles » (partie écran) : cartes fournisseurs
// En ligne / Sur mon PC, états, clé masquée (indice seulement),
// Tester au clic (résultat, modèle, durée, catalogue), Enregistrer
// (réglages + clé), retour au coffre, même URL 8080, changement
// d'hôte avec clé appli, réglages relais et modèle documents.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'

vi.mock('./wails', () => ({
  app: {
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
import type { FournisseurEtat } from './wails'
import type { Modele } from './components/panneaux/Modeles'
import ParametresFournisseurs from './components/panneaux/ParametresFournisseurs'
import {
  FOURNISSEURS_DEFAUT,
  MODELES_OPENROUTER,
  PARAMETRES_DEFAUT,
  hoteDe,
  libelleEtatFournisseur,
} from './parametres'
import type { Parametres } from './parametres'

function etat(partiel: Partial<FournisseurEtat> & { id: string }): FournisseurEtat {
  const defaut = FOURNISSEURS_DEFAUT[partiel.id]
  return {
    nom: partiel.id,
    groupe: 'ligne',
    url: defaut?.url ?? '',
    modeles: defaut?.modeles ?? ['', ''],
    actif: defaut?.actif ?? true,
    etat: 'pret',
    indice_cle: '',
    source_cle: '',
    meme_url: false,
    contexte: defaut?.contexte ?? 0,
    delai: defaut?.delai ?? 0,
    message: '',
    ...partiel,
  }
}

const ETATS: FournisseurEtat[] = [
  etat({ id: 'deepseek', nom: 'DeepSeek', url: 'https://api.deepseek.com/v1', modeles: ['deepseek-chat', ''], indice_cle: '••••wxyz', source_cle: 'coffre' }),
  etat({ id: 'openrouter', nom: 'OpenRouter', url: 'https://openrouter.ai/api/v1', etat: 'cle_absente' }),
  etat({ id: 'opencode', nom: 'OpenCode Go', etat: 'limite' }),
  etat({ id: 'freeai', nom: 'FreeAI', indice_cle: '••••abcd', source_cle: 'appli' }),
  etat({ id: 'freellmapi', nom: 'FreeLLMAPI', etat: 'injoignable' }),
  etat({ id: 'llamacpp', nom: 'llama.cpp', groupe: 'pc', etat: 'eteint', meme_url: true }),
  etat({ id: 'ollama', nom: 'Ollama', groupe: 'pc', etat: 'eteint' }),
  etat({ id: 'lmstudio', nom: 'LM Studio', groupe: 'pc', etat: 'eteint' }),
  etat({ id: 'strata', nom: 'Strata', groupe: 'pc', etat: 'eteint', meme_url: true }),
  etat({ id: 'basalt', nom: 'Basalt', groupe: 'pc', etat: 'eteint' }),
]

function rendre(parametres: Parametres = PARAMETRES_DEFAUT, modeles: Modele[] | null = null) {
  const surParametre = vi.fn()
  const surChoisirModele = vi.fn()
  const page = (liste: Modele[] | null) => (
    <ParametresFournisseurs
      parametres={parametres}
      surParametre={surParametre}
      modeles={liste}
      surChoisirModele={surChoisirModele}
    />
  )
  const { rerender } = render(page(modeles))
  return { surParametre, surChoisirModele, relire: (liste: Modele[]) => rerender(page(liste)) }
}

async function onglet(nom: 'Clés' | 'Sur mon PC') {
  await waitFor(() => expect(app.FournisseursEtat).toHaveBeenCalled())
  fireEvent.click(screen.getByRole('button', { name: nom }))
  await screen.findByRole('heading', { name: nom === 'Clés' ? 'En ligne' : 'IA sur mon PC' })
}

function regler(nom: string) {
  fireEvent.click(screen.getByRole('button', { name: `Régler ${nom}` }))
}

const slot = (label: string, fournisseur: string, fournisseur_id: string, prioritaire = false): Modele => ({
  label, fournisseur, fournisseur_id, prioritaire,
})

function carte(id: string): HTMLElement {
  const el = document.querySelector(`[data-fournisseur="${id}"]`)
  if (!el) throw new Error(`carte ${id} absente`)
  return el as HTMLElement
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(app.FournisseursEtat).mockResolvedValue({ fournisseurs: ETATS })
  vi.mocked(app.FournisseurTester).mockResolvedValue({
    fournisseur: 'freeai',
    etat: 'pret',
    message: 'Réponse reçue',
    modele: 'auto/chat:free',
    duree_ms: 1234,
    catalogue: ['auto/chat:free', 'auto/coding:free', 'auto/reasoning:free'],
  })
  vi.mocked(app.FournisseurCleEnregistrer).mockResolvedValue({ enregistree: true, indice: '••••1234' })
  vi.mocked(app.FournisseurCleSupprimer).mockResolvedValue({ enregistree: false })
})

afterEach(() => cleanup())

describe('libellés d’état et hôte', () => {
  it('mappe les états du brief, variantes tolérées', () => {
    expect(libelleEtatFournisseur('pret')).toBe('Prêt')
    expect(libelleEtatFournisseur('cle_absente')).toBe('Clé absente')
    expect(libelleEtatFournisseur('cle-refusee')).toBe('Clé refusée')
    expect(libelleEtatFournisseur('solde')).toBe('Solde insuffisant')
    expect(libelleEtatFournisseur('limite')).toBe('Limite atteinte')
    expect(libelleEtatFournisseur('injoignable')).toBe('Injoignable')
    expect(libelleEtatFournisseur('eteint')).toBe('Éteint')
    expect(libelleEtatFournisseur('')).toBe('État inconnu')
  })

  it('hoteDe extrait l’hôte sans port', () => {
    expect(hoteDe('https://www.freeai.com/api/v1')).toBe('www.freeai.com')
    expect(hoteDe('http://127.0.0.1:8080/v1')).toBe('127.0.0.1')
    expect(hoteDe('')).toBeNull()
    expect(hoteDe('pas une url')).toBeNull()
  })
})

describe('cartes fournisseurs', () => {
  it('cartes repliées, états affichés, clé en indice seulement, aucun test automatique', async () => {
    rendre()
    await onglet('Clés')
    expect(within(carte('deepseek')).getByText('Prêt')).toBeTruthy()
    expect(within(carte('openrouter')).getByText('Clé absente')).toBeTruthy()
    expect(within(carte('opencode')).getByText('Limite atteinte')).toBeTruthy()
    expect(within(carte('freellmapi')).getByText('Injoignable')).toBeTruthy()
    expect(within(carte('deepseek')).queryByLabelText('Clé de DeepSeek')).toBeNull()
    regler('DeepSeek')
    expect(within(carte('deepseek')).getByText(/••••wxyz/)).toBeTruthy()
    const champCle = within(carte('deepseek')).getByLabelText('Clé de DeepSeek') as HTMLInputElement
    expect(champCle.type).toBe('password')
    expect(champCle.value).toBe('')
    await onglet('Sur mon PC')
    expect(carte('ollama').querySelector('.fournisseur-etat')?.textContent).toBe('Éteint')
    regler('Ollama')
    expect((within(carte('ollama')).getByLabelText('Contexte de Ollama') as HTMLInputElement).value).toBe('8192')
    expect((within(carte('ollama')).getByLabelText('Délai de Ollama') as HTMLInputElement).value).toBe('180')
    expect(app.FournisseurTester).not.toHaveBeenCalled()
  })

  it('même URL 8080 signalée sur les cartes concernées', async () => {
    rendre()
    await onglet('Sur mon PC')
    expect(within(carte('llamacpp')).getByText(/Même URL/)).toBeTruthy()
    expect(within(carte('strata')).getByText(/Même URL/)).toBeTruthy()
    expect(within(carte('ollama')).queryByText(/Même URL/)).toBeNull()
  })

  it('Tester au clic : résultat, modèle, durée et catalogue en datalist', async () => {
    rendre()
    await onglet('Clés')
    regler('FreeAI')
    fireEvent.click(within(carte('freeai')).getByRole('button', { name: 'Tester FreeAI' }))
    expect(await within(carte('freeai')).findByText(/Test : Prêt/)).toBeTruthy()
    expect(within(carte('freeai')).getByText(/Modèle : auto\/chat:free/)).toBeTruthy()
    expect(within(carte('freeai')).getByText(/Durée : 1,2 s/)).toBeTruthy()
    expect(within(carte('freeai')).getByText(/Catalogue lu au test : 3 modèles/)).toBeTruthy()
    const options = carte('freeai').querySelectorAll('datalist option')
    expect([...options].map((o) => (o as HTMLOptionElement).value)).toContain('auto/reasoning:free')
    expect(app.FournisseurTester).toHaveBeenCalledWith('freeai')
  })

  it('Enregistrer persiste réglages et clé saisie, puis vide le champ clé', async () => {
    const { surParametre } = rendre()
    await onglet('Clés')
    regler('OpenRouter')
    fireEvent.change(within(carte('openrouter')).getByLabelText('Modèle 1 de OpenRouter'), {
      target: { value: 'modele/un' },
    })
    fireEvent.change(within(carte('openrouter')).getByLabelText('Clé de OpenRouter'), {
      target: { value: 'cle-factice-test' },
    })
    fireEvent.click(within(carte('openrouter')).getByRole('button', { name: 'Enregistrer OpenRouter' }))
    await waitFor(() => expect(app.FournisseurCleEnregistrer).toHaveBeenCalledWith('openrouter', 'cle-factice-test', 'openrouter.ai'))
    const appel = surParametre.mock.calls.find((c) => c[0] === 'fournisseurs')
    expect(appel).toBeTruthy()
    const dict = appel?.[1] as Record<string, { modeles: string[]; url: string }>
    expect(dict.openrouter?.modeles).toEqual(['modele/un', ''])
    expect(dict.openrouter?.url).toBe('https://openrouter.ai/api/v1')
    // les autres fournisseurs restent dans le dict persisté
    expect(dict.freeai?.modeles).toEqual(['auto/chat:free', 'auto/coding:free'])
    await waitFor(() =>
      expect((within(carte('openrouter')).getByLabelText('Clé de OpenRouter') as HTMLInputElement).value).toBe(''),
    )
    expect(await within(carte('openrouter')).findByText(/••••1234/)).toBeTruthy()
  })

  it('« Revenir à la clé du coffre » seulement si source appli, appelle le binding', async () => {
    rendre()
    await onglet('Clés')
    regler('FreeAI')
    regler('DeepSeek')
    expect(within(carte('deepseek')).queryByRole('button', { name: 'Revenir à la clé du coffre' })).toBeNull()
    fireEvent.click(within(carte('freeai')).getByRole('button', { name: 'Revenir à la clé du coffre' }))
    await waitFor(() => expect(app.FournisseurCleSupprimer).toHaveBeenCalledWith('freeai'))
    expect(await within(carte('freeai')).findByText(/retour à la clé du coffre/)).toBeTruthy()
  })

  it('changement d’hôte avec clé appli : averti, rien enregistré sans ressaisie', async () => {
    const { surParametre } = rendre()
    await onglet('Clés')
    regler('FreeAI')
    fireEvent.change(within(carte('freeai')).getByLabelText('URL de FreeAI'), {
      target: { value: 'https://autre-hote.example/v1' },
    })
    fireEvent.click(within(carte('freeai')).getByRole('button', { name: 'Enregistrer FreeAI' }))
    expect(await within(carte('freeai')).findByText(/Ressaisis la clé/)).toBeTruthy()
    expect(surParametre).not.toHaveBeenCalledWith('fournisseurs', expect.anything())
    expect(app.FournisseurCleEnregistrer).not.toHaveBeenCalled()
    // ressaisie → enregistrement accepté, clé envoyée au nouvel hôte
    fireEvent.change(within(carte('freeai')).getByLabelText('Clé de FreeAI'), {
      target: { value: 'cle-factice-nouvelle' },
    })
    fireEvent.click(within(carte('freeai')).getByRole('button', { name: 'Enregistrer FreeAI' }))
    await waitFor(() =>
      expect(app.FournisseurCleEnregistrer).toHaveBeenCalledWith('freeai', 'cle-factice-nouvelle', 'autre-hote.example'),
    )
    expect(surParametre).toHaveBeenCalledWith('fournisseurs', expect.anything())
  })

  it('actif/éteint d’une locale persisté à l’Enregistrer', async () => {
    const { surParametre } = rendre()
    await onglet('Sur mon PC')
    regler('Ollama')
    fireEvent.click(within(carte('ollama')).getByRole('button', { name: 'Activer Ollama' }))
    fireEvent.change(within(carte('ollama')).getByLabelText('Modèle 1 de Ollama'), {
      target: { value: 'llama3.2:3b' },
    })
    fireEvent.click(within(carte('ollama')).getByRole('button', { name: 'Enregistrer Ollama' }))
    await waitFor(() => expect(surParametre).toHaveBeenCalledWith('fournisseurs', expect.anything()))
    const dict = surParametre.mock.calls.find((c) => c[0] === 'fournisseurs')?.[1] as Record<
      string,
      { actif: boolean; modeles: string[]; contexte: number; delai: number }
    >
    expect(dict.ollama).toEqual({
      actif: true,
      url: 'http://127.0.0.1:11434/v1',
      modeles: ['llama3.2:3b', ''],
      contexte: 8192,
      delai: 180,
    })
    expect(app.FournisseurCleEnregistrer).not.toHaveBeenCalled()
  })
})

describe('modèle de SAM', () => {
  const LISTE = [
    slot('deepseek-flash', 'DeepSeek', 'deepseek', true),
    slot('z-ai/glm-5.3-flash', 'OpenRouter', 'openrouter'),
  ]

  it('toute la liste OpenRouter visible, sans doublon, modèle utilisé marqué', async () => {
    rendre(PARAMETRES_DEFAUT, LISTE)
    expect(new Set(MODELES_OPENROUTER.map((m) => m.id)).size).toBe(MODELES_OPENROUTER.length)
    for (const m of MODELES_OPENROUTER) {
      expect(screen.getByRole('button', { name: `Choisir ${m.nom}` })).toBeTruthy()
    }
    expect(screen.queryByRole('button', { name: 'Choisir deepseek-flash' })).toBeNull()
    expect(screen.getByText('deepseek-flash').closest('li')?.textContent).toContain('Utilisé')
  })

  it('modèle déjà configuré : choisi tout de suite, rien réécrit', () => {
    const { surParametre, surChoisirModele } = rendre(PARAMETRES_DEFAUT, LISTE)
    fireEvent.click(screen.getByRole('button', { name: 'Choisir GLM 5.3 Flash (défaut)' }))
    expect(surChoisirModele).toHaveBeenCalledWith(1)
    expect(surParametre).not.toHaveBeenCalled()
  })

  it('nouveau modèle : posé en modèle 2, puis choisi au retour de la liste', async () => {
    vi.mocked(app.FournisseursEtat).mockResolvedValue({
      fournisseurs: ETATS.map((f) =>
        f.id === 'openrouter' ? { ...f, modeles: ['modele/un', 'z-ai/glm-5.3-flash'] as [string, string] } : f),
    })
    const { surParametre, surChoisirModele, relire } = rendre(PARAMETRES_DEFAUT, LISTE)
    await onglet('Clés')
    fireEvent.click(screen.getByRole('button', { name: 'Modèle de SAM' }))
    fireEvent.click(screen.getByRole('button', { name: 'Choisir Qwen4 35B A3B' }))
    const dict = surParametre.mock.calls[0]?.[1] as Record<string, { modeles: string[]; url: string }>
    expect(dict.openrouter?.modeles).toEqual(['modele/un', 'qwen/qwen4-35b-a3b'])
    expect(dict.openrouter?.url).toBe('https://openrouter.ai/api/v1')
    expect(surChoisirModele).not.toHaveBeenCalled()
    relire([LISTE[0] as Modele, slot('qwen/qwen4-35b-a3b', 'OpenRouter', 'openrouter')])
    await waitFor(() => expect(surChoisirModele).toHaveBeenCalledWith(1))
  })

  it('sans clé OpenRouter : liste visible, boutons bloqués', () => {
    rendre(PARAMETRES_DEFAUT, [slot('deepseek-flash', 'DeepSeek', 'deepseek', true)])
    expect((screen.getByRole('button', { name: 'Choisir Reka Edge' }) as HTMLButtonElement).disabled).toBe(true)
  })
})

describe('réglages relais et documents', () => {
  it('relais par défaut, bascule vers arrêt persistée', async () => {
    const { surParametre } = rendre()
    expect(screen.getByRole('button', { name: 'Prendre le relais' }).getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: 'M’arrêter et me le dire' }))
    expect(surParametre).toHaveBeenCalledWith('relais_modele', 'arret')
  })

  it('modèle pour les documents : select parmi les modèles configurés', async () => {
    const { surParametre } = rendre()
    await waitFor(() => expect(app.FournisseursEtat).toHaveBeenCalled())
    const select = screen.getByLabelText('Modèle pour les documents') as HTMLSelectElement
    const valeurs = [...select.options].map((o) => o.value)
    expect(valeurs).toContain('freeai/auto/chat:free')
    expect(valeurs).toContain('freellmapi/auto')
    expect(valeurs).toContain('strata/strata')
    fireEvent.change(select, { target: { value: 'freeai/auto/coding:free' } })
    expect(surParametre).toHaveBeenCalledWith('modele_documents', 'freeai/auto/coding:free')
  })
})

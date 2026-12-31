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
  PARAMETRES_DEFAUT,
  hoteDe,
  libelleEtatFournisseur,
} from './parametres'
import type { Parametres } from './parametres'
import type { Samagent } from './samagent'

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
  etat({ id: 'opencode', nom: 'OpenCode Go', url: 'https://opencode.ai/zen/go/v1', etat: 'limite', indice_cle: '••••abcd', source_cle: 'appli' }),
  etat({ id: 'llamacpp', nom: 'llama.cpp', groupe: 'pc', etat: 'eteint', meme_url: true }),
  etat({ id: 'ollama', nom: 'Ollama', groupe: 'pc', etat: 'eteint' }),
  etat({ id: 'lmstudio', nom: 'LM Studio', groupe: 'pc', etat: 'eteint' }),
  etat({ id: 'strata', nom: 'Strata', groupe: 'pc', etat: 'eteint', meme_url: true }),
  etat({ id: 'basalt', nom: 'Basalt', groupe: 'pc', etat: 'eteint' }),
]

function rendre(parametres: Parametres = PARAMETRES_DEFAUT, modeles: Modele[] | null = null) {
  const surParametre = vi.fn()
  const page = (liste: Modele[] | null) => (
    <ParametresFournisseurs
      parametres={parametres}
      surParametre={surParametre}
      modeles={liste}
    />
  )
  render(page(modeles))
  return { surParametre }
}

async function onglet(nom: 'Clés' | 'Sur mon PC') {
  await waitFor(() => expect(app.FournisseursEtat).toHaveBeenCalled())
  fireEvent.click(screen.getByRole('button', { name: nom }))
  await screen.findByRole('heading', { name: nom === 'Clés' ? 'En ligne' : 'IA sur mon PC' })
}

function regler(nom: string) {
  fireEvent.click(screen.getByRole('button', { name: `Régler ${nom}` }))
}

function carte(id: string): HTMLElement {
  const el = document.querySelector(`[data-fournisseur="${id}"]`)
  if (!el) throw new Error(`carte ${id} absente`)
  return el as HTMLElement
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(app.FournisseursEtat).mockResolvedValue({ fournisseurs: ETATS })
  vi.mocked(app.FournisseurTester).mockResolvedValue({
    fournisseur: 'opencode',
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
    expect(hoteDe('https://openrouter.ai/api/v1')).toBe('openrouter.ai')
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
    regler('OpenCode Go')
    fireEvent.click(within(carte('opencode')).getByRole('button', { name: 'Tester OpenCode Go' }))
    expect(await within(carte('opencode')).findByText(/Test : Prêt/)).toBeTruthy()
    expect(within(carte('opencode')).getByText(/Modèle : auto\/chat:free/)).toBeTruthy()
    expect(within(carte('opencode')).getByText(/Durée : 1,2 s/)).toBeTruthy()
    expect(within(carte('opencode')).getByText(/Catalogue lu au test : 3 modèles/)).toBeTruthy()
    const options = carte('opencode').querySelectorAll('datalist option')
    expect([...options].map((o) => (o as HTMLOptionElement).value)).toContain('auto/reasoning:free')
    expect(app.FournisseurTester).toHaveBeenCalledWith('opencode')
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
    expect(dict.openrouter?.modeles).toEqual(['modele/un', ...(FOURNISSEURS_DEFAUT.openrouter?.modeles.slice(1) ?? [])])
    expect(dict.openrouter?.url).toBe('https://openrouter.ai/api/v1')
    // les autres fournisseurs restent dans le dict persisté
    expect(dict.opencode?.modeles).toEqual(FOURNISSEURS_DEFAUT.opencode?.modeles)
    await waitFor(() =>
      expect((within(carte('openrouter')).getByLabelText('Clé de OpenRouter') as HTMLInputElement).value).toBe(''),
    )
    expect(await within(carte('openrouter')).findByText(/••••1234/)).toBeTruthy()
  })

  it('« Revenir à la clé du coffre » seulement si source appli, appelle le binding', async () => {
    rendre()
    await onglet('Clés')
    regler('OpenCode Go')
    regler('DeepSeek')
    expect(within(carte('deepseek')).queryByRole('button', { name: 'Revenir à la clé du coffre' })).toBeNull()
    fireEvent.click(within(carte('opencode')).getByRole('button', { name: 'Revenir à la clé du coffre' }))
    await waitFor(() => expect(app.FournisseurCleSupprimer).toHaveBeenCalledWith('opencode'))
    expect(await within(carte('opencode')).findByText(/retour à la clé du coffre/)).toBeTruthy()
  })

  it('changement d’hôte avec clé appli : averti, rien enregistré sans ressaisie', async () => {
    const { surParametre } = rendre()
    await onglet('Clés')
    regler('OpenCode Go')
    fireEvent.change(within(carte('opencode')).getByLabelText('URL de OpenCode Go'), {
      target: { value: 'https://autre-hote.example/v1' },
    })
    fireEvent.click(within(carte('opencode')).getByRole('button', { name: 'Enregistrer OpenCode Go' }))
    expect(await within(carte('opencode')).findByText(/Ressaisis la clé/)).toBeTruthy()
    expect(surParametre).not.toHaveBeenCalledWith('fournisseurs', expect.anything())
    expect(app.FournisseurCleEnregistrer).not.toHaveBeenCalled()
    // ressaisie → enregistrement accepté, clé envoyée au nouvel hôte
    fireEvent.change(within(carte('opencode')).getByLabelText('Clé de OpenCode Go'), {
      target: { value: 'cle-factice-nouvelle' },
    })
    fireEvent.click(within(carte('opencode')).getByRole('button', { name: 'Enregistrer OpenCode Go' }))
    await waitFor(() =>
      expect(app.FournisseurCleEnregistrer).toHaveBeenCalledWith('opencode', 'cle-factice-nouvelle', 'autre-hote.example'),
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

describe('mes modèles', () => {
  const pret = (ref: string): Modele => ({
    label: ref.slice(ref.indexOf('/') + 1), fournisseur: '', fournisseur_id: ref.slice(0, ref.indexOf('/')),
    ref, prioritaire: false,
  })
  const LISTE = ['deepseek/deepseek-flash', 'openrouter/tencent/hy4', 'opencode/minimax-m3'].map(pret)
  const ecrit = (surParametre: ReturnType<typeof vi.fn>) => surParametre.mock.lastCall?.[1] as Samagent

  it('quatre cartes : Chat et Agent séparés, clé absente grisée', () => {
    rendre(PARAMETRES_DEFAUT, LISTE)
    expect((screen.getByLabelText('Principal de Samagent pro, Mode Chat') as HTMLSelectElement).value)
      .toBe('deepseek/deepseek-v4-pro')
    const agent = screen.getByLabelText('Principal de Samagent pro, Mode Agent') as HTMLSelectElement
    expect(agent.value).toBe('opencode/minimax-m3')
    const option = [...agent.options].find((o) => o.value === 'opencode/hy4-flash')
    expect(option?.disabled).toBe(true)
    expect(option?.textContent).toContain('clé absente')
  })

  it('ajoute, déplace et retire un secours sans doublon ni trou', () => {
    const { surParametre } = rendre(PARAMETRES_DEFAUT, LISTE)
    fireEvent.change(screen.getByLabelText('Secours 2 de Samagent pro, Mode Agent'), { target: { value: 'openrouter/tencent/hy4' } })
    expect(ecrit(surParametre).agent.pro.modeles)
      .toEqual(['opencode/minimax-m3', 'deepseek/deepseek-flash', 'openrouter/tencent/hy4'])
    fireEvent.change(screen.getByLabelText('Principal de Samagent pro, Mode Agent'), { target: { value: 'deepseek/deepseek-flash' } })
    expect(ecrit(surParametre).agent.pro.modeles).toEqual(['deepseek/deepseek-flash'])
    fireEvent.change(screen.getByLabelText('Secours 1 de Samagent nano, Mode Chat'), { target: { value: '' } })
    expect(ecrit(surParametre).chat.nano.modeles).toEqual(['deepseek/deepseek-flash', 'openrouter/qwen/qwen4-35b-a3b'])
  })

  it('« Ajouter un modèle » : case en plus, une case vide ne s’enregistre pas', async () => {
    const { surParametre } = rendre()
    await onglet('Clés')
    regler('DeepSeek')
    const ajouter = within(carte('deepseek')).getByRole('button', { name: 'Ajouter un modèle à DeepSeek' })
    fireEvent.click(ajouter)
    fireEvent.click(ajouter)
    fireEvent.change(screen.getByLabelText('Modèle 3 de DeepSeek'), { target: { value: 'nouveau' } })
    fireEvent.click(within(carte('deepseek')).getByRole('button', { name: 'Enregistrer DeepSeek' }))
    await waitFor(() => expect(surParametre).toHaveBeenCalled())
    expect(surParametre.mock.lastCall?.[1].deepseek.modeles).toEqual(['deepseek-chat', '', 'nouveau'])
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
    expect(valeurs).toContain('openrouter/tencent/hy4')
    expect(valeurs).toContain('opencode/minimax-m3')
    expect(valeurs).toContain('strata/strata')
    fireEvent.change(select, { target: { value: 'openrouter/tencent/hy4' } })
    expect(surParametre).toHaveBeenCalledWith('modele_documents', 'openrouter/tencent/hy4')
  })
})

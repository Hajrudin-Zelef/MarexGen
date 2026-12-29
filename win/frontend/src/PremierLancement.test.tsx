// Lot 19-1 : premier lancement en trois étapes — Bienvenue (un seul
// mot de passe), Active SAM (fichier + code, ou propre clé), C'est
// prêt (test réel, Réessayer si échec, Commencer quand même possible).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import PremierLancement from './PremierLancement'
import { app } from './wails'

vi.mock('./wails', () => ({
  app: {
    ActivationChoisir: vi.fn(),
    PremierLancementActivation: vi.fn(),
    PremierLancementCle: vi.fn(),
    Authentifier: vi.fn(),
    FournisseurTester: vi.fn(),
    DocumentsLire: vi.fn(),
    DocumentsEnregistrer: vi.fn(),
    DocumentsChoisirLogo: vi.fn(),
    LicenceEtat: vi.fn(async () => ({
      etat: 'absente', message: '', type: '', creation: '', fin: '',
      numero: '', identifiant: '', numero_pc: 'GD6K-H9MC-TM5B-D5ZA',
      jours_restants: 0, avertissement: '', vendeur: false,
      peut_travailler: false,
    })),
  },
}))

const choisir = vi.mocked(app.ActivationChoisir)
const activerFichier = vi.mocked(app.PremierLancementActivation)
const activerCle = vi.mocked(app.PremierLancementCle)
const authentifier = vi.mocked(app.Authentifier)
const tester = vi.mocked(app.FournisseurTester)

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

beforeEach(() => {
  vi.mocked(app.LicenceEtat).mockResolvedValue({
    etat: 'absente', message: '', type: '', creation: '', fin: '',
    numero: '', identifiant: '', numero_pc: 'GD6K-H9MC-TM5B-D5ZA',
    jours_restants: 0, avertissement: '', vendeur: false,
    peut_travailler: false,
  })
})

function remplir(champ: string, valeur: string): void {
  fireEvent.change(screen.getByLabelText(champ), { target: { value: valeur } })
}

function etape2(): void {
  remplir('Mot de passe', 'secret-unique')
  remplir('Confirmer le mot de passe', 'secret-unique')
  fireEvent.click(screen.getByRole('button', { name: 'Continuer' }))
}

async function plusTard(): Promise<void> {
  fireEvent.click(await screen.findByRole('button', { name: 'Plus tard' }))
}

function testOk() {
  return {
    fournisseur: 'deepseek', etat: 'pret', message: '', modele: 'm',
    duree_ms: 10, catalogue: [],
  }
}

describe('PremierLancement', () => {
  it('lot 19-3 : étape 2, numéro de ce PC en haut et champ licence', async () => {
    render(<PremierLancement onReussite={() => {}} />)
    etape2()
    expect(await screen.findByText('GD6K-H9MC-TM5B-D5ZA')).toBeTruthy()
    expect(screen.getByText(/Envoie ce numéro/)).toBeTruthy()
    expect(screen.getByLabelText(/Licence \(si on te/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'J’ai ma propre clé' }))
    expect(screen.getByLabelText('Ta licence')).toBeTruthy()
  })

  it('étape 1 Bienvenue : un seul mot de passe, phrase de garde', () => {
    render(<PremierLancement onReussite={() => {}} />)

    expect(screen.getByRole('heading', { name: 'Bienvenue' })).toBeTruthy()
    expect(screen.getByText('Étape 1 sur 4')).toBeTruthy()
    expect(screen.getByLabelText('Mot de passe')).toBeTruthy()
    expect(screen.getByLabelText('Confirmer le mot de passe')).toBeTruthy()
    expect(screen.getByText('Garde-le bien : personne ne peut le retrouver.')).toBeTruthy()
    expect(screen.queryByLabelText(/application/)).toBeNull()
    expect(screen.queryByLabelText(/Clé/)).toBeNull()
  })

  it('étape 1 refuse vide ou confirmation différente, sans pont', async () => {
    render(<PremierLancement onReussite={() => {}} />)

    fireEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    expect((await screen.findByRole('alert')).textContent).toContain('Choisis un mot de passe')

    remplir('Mot de passe', 'un')
    remplir('Confirmer le mot de passe', 'deux')
    fireEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    expect((await screen.findByRole('alert')).textContent).toContain('diffèrent')
    expect(screen.getByRole('heading', { name: 'Bienvenue' })).toBeTruthy()
  })

  it('étape 2 : retour arrière garde le mot de passe saisi', () => {
    render(<PremierLancement onReussite={() => {}} />)
    etape2()

    expect(screen.getByRole('heading', { name: 'Active SAM' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Retour' }))

    expect(screen.getByRole('heading', { name: 'Bienvenue' })).toBeTruthy()
    expect((screen.getByLabelText('Mot de passe') as HTMLInputElement).value).toBe('secret-unique')
  })

  it('activation par fichier : choisir, code, connexion, test, Commencer', async () => {
    choisir.mockResolvedValue({ nom: 'Activation-test.marexgen' })
    activerFichier.mockResolvedValue({ nom: 'ok', fournisseur: 'openrouter' })
    authentifier.mockResolvedValue({ nom: 'auth_ok' })
    tester.mockResolvedValue({ ...testOk(), fournisseur: 'openrouter' })
    const onReussite = vi.fn()
    render(<PremierLancement onReussite={onReussite} />)
    etape2()

    fireEvent.click(screen.getByRole('button', { name: 'Choisir le fichier d’activation' }))
    expect(await screen.findByText(/Activation-test\.marexgen/)).toBeTruthy()
    remplir('Code d’activation', 'ABCD1234EFGH')
    fireEvent.click(screen.getByRole('button', { name: 'Activer' }))

    await waitFor(() => expect(activerFichier).toHaveBeenCalledWith('secret-unique', 'ABCD1234EFGH', ''))
    await waitFor(() => expect(authentifier).toHaveBeenCalledWith('secret-unique'))
    await plusTard()
    expect(await screen.findByRole('heading', { name: 'C’est prêt' })).toBeTruthy()
    await waitFor(() => expect(tester).toHaveBeenCalledWith('openrouter'))
    expect(await screen.findByText(/La connexion marche/)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Commencer' }))
    expect(onReussite).toHaveBeenCalledOnce()
  })

  it('choix annulé : rien ne change, pas d’erreur', async () => {
    choisir.mockResolvedValue({ annule: true })
    render(<PremierLancement onReussite={() => {}} />)
    etape2()

    fireEvent.click(screen.getByRole('button', { name: 'Choisir le fichier d’activation' }))

    await waitFor(() => expect(choisir).toHaveBeenCalledOnce())
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.queryByText(/Fichier :/)).toBeNull()
  })

  it('sans fichier ni code : refus avant le pont', async () => {
    render(<PremierLancement onReussite={() => {}} />)
    etape2()

    fireEvent.click(screen.getByRole('button', { name: 'Activer' }))

    expect((await screen.findByRole('alert')).textContent).toContain('Choisis d’abord le fichier')
    expect(activerFichier).not.toHaveBeenCalled()
  })

  it('erreur de création affichée, on reste à l’étape 2 et on peut revenir', async () => {
    choisir.mockResolvedValue({ nom: 'Activation-test.marexgen' })
    activerFichier.mockResolvedValue({ nom: 'erreur', message: 'Code faux ou fichier abîmé.' })
    const onReussite = vi.fn()
    render(<PremierLancement onReussite={onReussite} />)
    etape2()

    fireEvent.click(screen.getByRole('button', { name: 'Choisir le fichier d’activation' }))
    await screen.findByText(/Activation-test\.marexgen/)
    remplir('Code d’activation', 'FAUX')
    fireEvent.click(screen.getByRole('button', { name: 'Activer' }))

    expect((await screen.findByRole('alert')).textContent).toContain('Code faux')
    expect(authentifier).not.toHaveBeenCalled()
    expect(onReussite).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Retour' }))
    expect(screen.getByRole('heading', { name: 'Bienvenue' })).toBeTruthy()
  })

  it('« J’ai ma propre clé » : un fournisseur, un seul champ clé', async () => {
    activerCle.mockResolvedValue({ nom: 'ok', fournisseur: 'deepseek' })
    authentifier.mockResolvedValue({ nom: 'auth_ok' })
    tester.mockResolvedValue(testOk())
    render(<PremierLancement onReussite={() => {}} />)
    etape2()

    fireEvent.click(screen.getByRole('button', { name: 'J’ai ma propre clé' }))

    const choix = screen.getByLabelText('Fournisseur') as HTMLSelectElement
    expect([...choix.options].map((o) => o.value)).toEqual([
      'deepseek', 'openrouter', 'opencode', 'freeai', 'freellmapi',
    ])
    expect(screen.getAllByLabelText(/clé/i)).toHaveLength(1)
    remplir('Ta clé', 'sk-test')
    fireEvent.click(screen.getByRole('button', { name: 'Activer' }))

    await waitFor(() => expect(activerCle).toHaveBeenCalledWith('secret-unique', 'deepseek', 'sk-test', ''))
    await plusTard()
    expect(await screen.findByText(/La connexion marche/)).toBeTruthy()
  })

  it('échec du test : raison simple, Réessayer, rien perdu, Commencer quand même', async () => {
    activerCle.mockResolvedValue({ nom: 'ok', fournisseur: 'deepseek' })
    authentifier.mockResolvedValue({ nom: 'auth_ok' })
    tester.mockResolvedValueOnce({
      fournisseur: 'deepseek', etat: 'injoignable', message: 'dial tcp: timeout',
      modele: '', duree_ms: 0, catalogue: [],
    })
    tester.mockResolvedValueOnce(testOk())
    const onReussite = vi.fn()
    render(<PremierLancement onReussite={onReussite} />)
    etape2()
    fireEvent.click(screen.getByRole('button', { name: 'J’ai ma propre clé' }))
    remplir('Ta clé', 'sk-test')
    fireEvent.click(screen.getByRole('button', { name: 'Activer' }))

    await plusTard()
    const alerte = await screen.findByRole('alert')
    expect(alerte.textContent).toContain('Pas de connexion à internet')
    expect(alerte.textContent).not.toContain('dial tcp')
    expect(screen.getByText(/Rien n’est perdu/)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Commencer quand même' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Réessayer' }))
    expect(await screen.findByText(/La connexion marche/)).toBeTruthy()
    expect(tester).toHaveBeenCalledTimes(2)
    // Réessayer ne recrée rien.
    expect(activerCle).toHaveBeenCalledOnce()

    fireEvent.click(screen.getByRole('button', { name: 'Commencer' }))
    expect(onReussite).toHaveBeenCalledOnce()
  })

  it('échec du test, clé refusée puis solde vide : raisons distinctes', async () => {
    activerCle.mockResolvedValue({ nom: 'ok', fournisseur: 'deepseek' })
    authentifier.mockResolvedValue({ nom: 'auth_ok' })
    tester.mockResolvedValueOnce({
      fournisseur: 'deepseek', etat: 'cle_refusee', message: '401',
      modele: '', duree_ms: 0, catalogue: [],
    })
    tester.mockResolvedValueOnce({
      fournisseur: 'deepseek', etat: 'solde', message: '402',
      modele: '', duree_ms: 0, catalogue: [],
    })
    render(<PremierLancement onReussite={() => {}} />)
    etape2()
    fireEvent.click(screen.getByRole('button', { name: 'J’ai ma propre clé' }))
    remplir('Ta clé', 'sk-test')
    fireEvent.click(screen.getByRole('button', { name: 'Activer' }))

    await plusTard()
    expect((await screen.findByRole('alert')).textContent).toContain('La clé a été refusée')
    fireEvent.click(screen.getByRole('button', { name: 'Réessayer' }))
    await waitFor(() =>
      expect(screen.getByRole('alert').textContent).toContain('solde de la clé est vide'))
  })

  it('connexion refusée après création : Réessayer ne recrée pas le coffre', async () => {
    activerCle.mockResolvedValue({ nom: 'ok', fournisseur: 'deepseek' })
    authentifier.mockResolvedValueOnce({ nom: 'auth_erreur', message: 'Connexion impossible.' })
    authentifier.mockResolvedValueOnce({ nom: 'auth_ok' })
    tester.mockResolvedValue(testOk())
    render(<PremierLancement onReussite={() => {}} />)
    etape2()
    fireEvent.click(screen.getByRole('button', { name: 'J’ai ma propre clé' }))
    remplir('Ta clé', 'sk-test')
    fireEvent.click(screen.getByRole('button', { name: 'Activer' }))

    expect((await screen.findByRole('alert')).textContent).toContain('Connexion impossible')
    fireEvent.click(screen.getByRole('button', { name: 'Réessayer' }))
    await plusTard()

    expect(await screen.findByText(/La connexion marche/)).toBeTruthy()
    expect(activerCle).toHaveBeenCalledOnce()
    expect(authentifier).toHaveBeenCalledTimes(2)
  })

  it('société : enregistrée sans perdre les autres réglages', async () => {
    activerCle.mockResolvedValue({ nom: 'ok', fournisseur: 'deepseek' })
    authentifier.mockResolvedValue({ nom: 'auth_ok' })
    tester.mockResolvedValue(testOk())
    const reglages = { version: 1, theme: { a: 1 }, societe: { logo: 'logo.png' },
      service: {}, responsable: {}, devis: { prefixe: 'DEV' } }
    vi.mocked(app.DocumentsLire).mockResolvedValue({ reglages, annee: 2026 })
    vi.mocked(app.DocumentsEnregistrer).mockResolvedValue({ reglages })
    render(<PremierLancement onReussite={() => {}} />)
    etape2()
    fireEvent.click(screen.getByRole('button', { name: 'J’ai ma propre clé' }))
    remplir('Ta clé', 'sk-test')
    fireEvent.click(screen.getByRole('button', { name: 'Activer' }))
    await screen.findByRole('heading', { name: 'Ta société' })
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    expect((await screen.findByRole('alert')).textContent).toContain('Plus tard')
    remplir('Nom de la société', 'Exemple')
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    expect(await screen.findByRole('heading', { name: 'C’est prêt' })).toBeTruthy()
    expect(app.DocumentsEnregistrer).toHaveBeenCalledWith({
      reglages: { ...reglages, societe: { logo: 'logo.png', nom: 'Exemple' } }, annee: 2026,
    })
  })
})

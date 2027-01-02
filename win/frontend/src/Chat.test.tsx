import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import App from './App'
import Chat from './Chat'
import { app, souscrire, surDepotFichiers } from './wails'
import type { SessionInfo } from './wails'
import { clesReaction } from './components/Conversation'
import type { Bloc } from './scrollback/reducteur'
import { RangeeSources, sourcesDesEtapes } from './components/Etapes'
import { PARAMETRES_DEFAUT, PERMISSIONS } from './parametres'
import { SAMAGENT_DEFAUT, type Samagent } from './samagent'
import { lire as lireVoixMoteur } from './voix'

// Double du seam Task 8 : les bindings en vi.fn() et un `souscrire` qui
// enregistre UN callback par nom d'événement (contrat wails.ts : EventsOff
// retire tous les listeners du nom — un abonné par nom et par écran).
vi.mock('./wails', () => ({
  app: {
    LicenceEtat: vi.fn(), LicenceVendeurEtat: vi.fn(),
    Authentifier: vi.fn(),
    EnvoyerMessage: vi.fn(),
    Arreter: vi.fn(),
    MasquerDirect: vi.fn(),
    EcranPageInfo: vi.fn(async () => ({ url: '', jeton: '' })),
    SessionRetenue: vi.fn(),
    GodmodeDefinir: vi.fn(),
    GodmodeDeverrouiller: vi.fn(),
    GodmodeVerrouiller: vi.fn(),
    GodmodeStatut: vi.fn(),
    MoteurStatut: vi.fn(async (nom: string) =>
      nom === 'nws' ? { enregistree: true, indice: '••••wxyz' } : { enregistree: false }),
    MoteurEnregistrer: vi.fn(async () => ({ enregistree: true, indice: '••••abcd' })),
    MoteurSupprimer: vi.fn(async () => ({ enregistree: false })),
    MoteurTester: vi.fn(async () => ({ moteur: 'tavily', statut: 'ok', message: '1 résultat(s)' })),
    MoteursStatut: vi.fn(async () => ({ etat: {} as Record<string, { cause?: string; fin?: number }> })),
    FournisseursEtat: vi.fn(async () => ({ fournisseurs: [] })),
    FournisseurTester: vi.fn(async () => ({
      fournisseur: '', etat: 'injoignable', message: '', modele: '', duree_ms: 0, catalogue: [],
    })),
    FournisseurCleEnregistrer: vi.fn(async () => ({ enregistree: true, indice: '••••abcd' })),
    FournisseurCleSupprimer: vi.fn(async () => ({ enregistree: false as const })),
    CacheStatut: vi.fn(),
    CacheVider: vi.fn(),
    RelancerPont: vi.fn(),
    BasculerCompact: vi.fn(),
    CacherFenetre: vi.fn(),
    DefinirMode: vi.fn(),
    DefinirOpacite: vi.fn(),
    Continuer: vi.fn(),
    NouvelleSession: vi.fn(),
    ListerSessions: vi.fn(),
    OuvrirSession: vi.fn(),
    RenommerSession: vi.fn(),
    SupprimerSession: vi.fn(),
    NoterReponse: vi.fn(async () => ({ nom: 'ok' })),
    RaccourciParler: vi.fn(async () => ({ valeur: 'Ctrl+Maj+F9' })),
    DefinirRaccourciParler: vi.fn(async (t: string) => ({ valeur: t })),
    EnvoyerMessageVocal: vi.fn(),
    ParlerTermine: vi.fn(async () => undefined),
    EnregistrerPartage: vi.fn(async () => ({ valeur: 'C:/sortie.md' })),
    ListerMemoire: vi.fn(),
    Memoriser: vi.fn(),
    Oublier: vi.fn(),
    ClasseurLister: vi.fn(async () => ({ fiches: [], rayons: [], corbeille: [] })),
    ClasseurLire: vi.fn(async () => ({ fiche: null })),
    ClasseurCorriger: vi.fn(async () => ({})),
    ClasseurFaitSupprimer: vi.fn(async () => ({})),
    ClasseurRenommer: vi.fn(async () => ({})),
    ClasseurPrivee: vi.fn(async () => ({})),
    ClasseurSupprimer: vi.fn(async () => ({})),
    ClasseurRestaurer: vi.fn(async () => ({})),
    ClasseurAnnulerNote: vi.fn(async () => ({ annule: 1 })),
    ContexteInfo: vi.fn(),
    Compacter: vi.fn(),
    ListerCompetences: vi.fn(),
    Autoriser: vi.fn(),
    ReprendreEtape: vi.fn(),
    RechercheSpontaneeRefuser: vi.fn(),
    ListerDepenses: vi.fn(),
    CoffreStatut: vi.fn(),
    CreerCoffre: vi.fn(),
    CoffreExiste: vi.fn(),
    ListerNavigateurs: vi.fn(),
    BrowseStatut: vi.fn(),
    Partager: vi.fn(),
    ArreterPartage: vi.fn(),
    StatutPartage: vi.fn(),
    DicteeDemarrer: vi.fn(),
    DicteeArreter: vi.fn(),
    StatutDictee: vi.fn(),
    EnvoyerVocal: vi.fn(),
    actualiser: vi.fn(),
    quitter: vi.fn(),
    CompterMemos: vi.fn(),
    ListerModeles: vi.fn(),
    ChoisirModele: vi.fn(),
    SessionReglages: vi.fn(),
    Deconnecter: vi.fn(),
    ParametresLire: vi.fn(),
    ParametresEcrire: vi.fn(),
    ListerTaches: vi.fn(),
    AjouterTache: vi.fn(),
    BasculerTache: vi.fn(),
    SupprimerTache: vi.fn(),
    LancerResumeMatin: vi.fn(),
    LireResume: vi.fn(),
    LirePressePapiers: vi.fn(),
    JoindreContenu: vi.fn(),
    DecrireFichiers: vi.fn(),
    ChoisirFichiers: vi.fn(),
    ApercuFichier: vi.fn(),
    TelechargerFichier: vi.fn(),
    OuvrirAvec: vi.fn(),
    AfficherDansDossier: vi.fn(),
    MediaUrl: vi.fn(async () => ({ valeur: 'http://127.0.0.1:4321/media/test' })),
    YoutubeUrl: vi.fn(async () => ({ valeur: 'http://localhost:4321/youtube/dQw4w9WgXcQ' })),
    LireDansVlc: vi.fn(async () => ({ valeur: '' })),
    VlcDisponible: vi.fn(async () => true),
    CorpusStatut: vi.fn(),
    CorpusReindexer: vi.fn(),
    CorpusChercher: vi.fn(),
    ChoisirDossierCorpus: vi.fn(),
    OuvrirDossierCorpus: vi.fn(),
    OuvrirLien: vi.fn(),
    OuvrirReglagesVocaux: vi.fn(async () => ({ valeur: 'ms-settings:speech' })),
    RappelsManques: vi.fn(),
    ListerRappels: vi.fn(),
    AgendaOutil: vi.fn(async () => ({ occurrences: [], clients: [], documents: [] })),
    NotesOutil: vi.fn(async () => ({ notes: [] })),
    AgendaProposition: vi.fn(async () => ({ erreur: 'introuvable' })),
    AgendaPropositionAction: vi.fn(async () => ({ ok: true })),
    AgendaAlerteAction: vi.fn(async () => ({ ok: true })),
    AjouterTacheAvecDate: vi.fn(),
    DefinirDateTache: vi.fn(),
    AlertesReglages: vi.fn(async () => ({
      ntfy_actif: false, ntfy_serveur: '', ntfy_canal: '', ntfy_avec_titre: false,
      types: {}, rappels_defaut: [], auto_devis: true, auto_travail: true,
      auto_certification: true, programmation_ok: false,
      programmation_verifiee: false, jeton_present: false,
    })),
    AlertesDefinirReglages: vi.fn(async (r: unknown) => ({ reglages: r })),
    AlertesTester: vi.fn(async () => ({ ok: true })),
    AjouterRappel: vi.fn(),
    SupprimerRappel: vi.fn(),
    Raccourci: vi.fn(),
    DefinirRaccourci: vi.fn(),
    DocumentsOutil: vi.fn(async () => ({})),
    DocumentsImporterSuivi: vi.fn(async () => ({})),
    IconeFichier: vi.fn(async () => ''),
    DocumentsLire: vi.fn(async () => ({})),
    DocumentsEnregistrer: vi.fn(async () => ({})),
    DocumentsVierge: vi.fn(async () => ({})),
    DocumentsChoisirLogo: vi.fn(async () => ({})),
    DocumentsImporterTheme: vi.fn(async () => ({})),
    TableurOutil: vi.fn(async () => ({})),
    TableurOuvrirPC: vi.fn(async () => ({})),
    GardienEtat: vi.fn(async () => ({})),
    GardienAppliquer: vi.fn(async () => ({})),
    MonPCEtat: vi.fn(async () => null),
    MonPCReglagesAlertes: vi.fn(async () => ({})),
    MonPCDefinirReglagesAlertes: vi.fn(async () => ({})),
    MonPCVerifierMaintenant: vi.fn(async () => null),
    MonPCOuvrirPageWindows: vi.fn(async () => ({})),
    ActualitesEtat: vi.fn(async () => null),
    ActualitesMarquerVues: vi.fn(async () => ({})),
    ActualitesActualiser: vi.fn(async () => ({})),
    // Lot 19-6 : modules au choix + applis choisies. Défaut = tout
    // allumé, aucune carte d'applis (scénarios existants inchangés).
    ModulesEtat: vi.fn(async () => ({
      modules: [], profil: 'complet', dev: false, rappels_a_venir: 0,
      chromium: { present: false, taille: 0, telechargement: false, pourcent: 0 },
    })),
    ModuleDefinir: vi.fn(async () => ({
      modules: [], profil: 'personnaliser', dev: false, rappels_a_venir: 0,
      chromium: { present: false, taille: 0, telechargement: false, pourcent: 0 },
    })),
    ChromiumAnnuler: vi.fn(async () => ({
      modules: [], profil: 'personnaliser', dev: false, rappels_a_venir: 0,
      chromium: { present: false, taille: 0, telechargement: false, pourcent: 0 },
    })),
    ApplisChoisiesCarte: vi.fn(async () => ({
      visible: false, titre: '', faites: 0, total: 0,
      restantes: [], noms_restantes: [], message: '', peut_reprendre: false,
    })),
    LancerApplisChoisies: vi.fn(async () => ({
      visible: false, titre: '', faites: 0, total: 0,
      restantes: [], noms_restantes: [], message: '', peut_reprendre: false,
    })),
  },
  souscrire: vi.fn(),
  surDepotFichiers: vi.fn(),
}))

const ecouteurs = new Map<string, (data: unknown) => void>()

// emettre : simule un message du pont relayé par win/app.go sous « pont: » + nom.
function emettre(nomPont: string, data: Record<string, unknown> = {}): void {
  const cb = ecouteurs.get(`pont:${nomPont}`)
  if (!cb) throw new Error(`aucun abonné à pont:${nomPont}`)
  cb(data)
}

beforeEach(() => {
  localStorage.clear()
  ecouteurs.clear()
  vi.mocked(souscrire).mockImplementation((nom: string, cb: (data: unknown) => void) => {
    ecouteurs.set(nom, cb)
    return () => {
      ecouteurs.delete(nom)
    }
  })
  vi.mocked(app.ListerSessions).mockResolvedValue([])
  vi.mocked(app.LicenceVendeurEtat).mockResolvedValue({ visible: false })
  vi.mocked(app.LicenceEtat).mockResolvedValue({
    etat: 'valable', message: '', type: 'vie', creation: '', fin: '', numero: '',
    identifiant: '', numero_pc: '', jours_restants: 0, avertissement: '',
    vendeur: false, peut_travailler: true,
  })
  vi.mocked(app.ListerModeles).mockResolvedValue(undefined)
  vi.mocked(app.CoffreExiste).mockResolvedValue(true) // scénario existant : coffre configuré → Login
  vi.mocked(app.StatutPartage).mockResolvedValue({ disponible: false, actif: false })
  vi.mocked(app.StatutDictee).mockResolvedValue({ disponible: false })
  vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT })
  vi.mocked(app.ParametresEcrire).mockResolvedValue({ nom: 'ok' })
  vi.mocked(app.RappelsManques).mockResolvedValue([])
  vi.mocked(app.Raccourci).mockResolvedValue({ valeur: 'Ctrl+Espace' })
  vi.mocked(app.VlcDisponible).mockResolvedValue(true)
  vi.mocked(app.EcranPageInfo).mockResolvedValue({ url: '', jeton: '' })
})

afterEach(() => {
  // Pas de globals Vitest → cleanup RTL à la main (convention Login.test).
  cleanup()
})

// connecter : passe l'écran de connexion (auth_ok) et attend le chat.
async function connecter(): Promise<void> {
  vi.mocked(app.Authentifier).mockResolvedValue({ nom: 'auth_ok' })
  render(<App />)
  // Routage premier lancement (Task 4) : attendre la réponse CoffreExiste
  // (coffre configuré ici → Login) avant de remplir le formulaire.
  fireEvent.change(await screen.findByLabelText('Mot de passe'), { target: { value: 'bon' } })
  fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
  await screen.findByText('Parler à SAM')
  fireEvent.click(screen.getByRole('button', { name: 'Demander à SAM' })) // de l’Accueil au chat
  // Les souscriptions « pont:* » sont posées dans un effet de Chat : attendre
  // leur enregistrement, sinon le premier emettre() du test peut courir avant
  // que l'effet n'ait flushé (flocon observé au hasard selon la machine).
  await waitFor(() => expect(ecouteurs.has('pont:erreur')).toBe(true))
  // Les paramètres sont lus dans le même effet de montage : attendre leur
  // application pour que les bascules de la barre soient initialisées avant
  // toute interaction du test (thème, palette, web, permission).
  await waitFor(() => expect(app.ParametresLire).toHaveBeenCalledTimes(1))
  await waitFor(() => expect(document.querySelector('.ecran-chat')).toBeTruthy())
}

describe('conversation (scrollback Task 9 branché sur les pont:*)', () => {
  it('(a) pont:texte_delta apparaît dans la conversation', async () => {
    await connecter()

    emettre('texte_delta', { texte: 'Bonjour le monde' })

    expect(await screen.findByText('Bonjour le monde')).toBeTruthy()
  })

  it('(b) pont:tour_fin affiche la ligne méta (modèle · temps · tokens)', async () => {
    await connecter()

    emettre('tour_fin', {
      meta: {
        repondu: true,
        code_execute: false,
        temps: 3.2,
        modele: 'DeepSeek Chat',
        tokens_entree: 120,
        tokens_sortie: 45,
        tokens_total: 165,
      },
    })

    const meta = await screen.findByText(/DeepSeek Chat · 3\.2s/)
    expect(meta.textContent).toContain('↑ 120 ↓ 45 ⇅ 165 tokens')
  })

  it('lot 15 : pont:modele_relais = ligne visible ; pied = modèle réel · fournisseur', async () => {
    await connecter()
    emettre('tour_debut')
    emettre('modele_relais', {
      texte: "GLM 5.3 n'a pas répondu (limite de débit). DeepSeek Flash prend le relais.",
    })
    const ligne = await screen.findByText(/prend le relais/)
    expect(ligne.className).toContain('bloc-relais')
    emettre('texte_delta', { texte: 'Réponse de secours' })
    emettre('tour_fin', {
      meta: {
        repondu: true,
        code_execute: false,
        temps: 2,
        modele: 'Auto',
        modele_reel: 'auto/chat:free',
        fournisseur: 'OpenRouter',
      },
    })
    // pied replié derrière « Données » (lot 14m) : texte complet en infobulle
    expect(await screen.findByTitle(/auto\/chat:free · OpenRouter · 2\.0s/)).toBeTruthy()
  })

  it('bloc de code markdown rendu avec coloration (pre>code) — au gel (tour_fin)', async () => {
    await connecter()

    emettre('tour_debut')
    emettre('texte_delta', { texte: "Voici :\n```python\nprint('x')\n```" })
    emettre('tour_fin', { meta: { repondu: true, code_execute: true, temps: 1 } })

    await screen.findByText('Voici :')
    // Lot 11d : code python = étape repliée sous « 1 étapes ».
    fireEvent.click(screen.getByRole('button', { name: /1 étape(?!s)/ }))
    fireEvent.click(screen.getByRole('button', { name: /Exécute du code/ }))
    expect(document.querySelector('pre code')).toBeTruthy()
  })

  it('lot 16A : code de 40 lignes → replié, bouton « Afficher les 16 lignes restantes »', async () => {
    await connecter()

    emettre('tour_debut')
    emettre(
      'texte_delta',
      { texte: "Analyse :\n```text\n" + Array.from({ length: 40 }, (_, i) => `ligne_${i} = ${i}`).join('\n') + "\n```" },
    )
    emettre('tour_fin', { meta: { repondu: true, code_execute: true, temps: 1 } })

    const bouton = await screen.findByRole('button', { name: 'Afficher les 16 lignes restantes' })
    expect(document.querySelector('pre.code-reduit')).toBeTruthy() // replié par défaut
    fireEvent.click(bouton)
    expect(document.querySelector('pre.code-reduit')).toBeNull() // déplié
    expect(screen.getByRole('button', { name: 'Réduire' })).toBeTruthy()
  })

  it('code court (≤ 30 lignes) : rendu normal sans bouton', async () => {
    await connecter()

    emettre('tour_debut')
    emettre('texte_delta', { texte: "```text\nprint('x')\nprint('y')\n```" })
    emettre('tour_fin', { meta: { repondu: true, code_execute: true, temps: 1 } })

    await waitFor(() => expect(document.querySelector('pre code')).toBeTruthy())
    expect(screen.queryByRole('button', { name: /Afficher les/ })).toBeNull()
  })

  it('lot 16A : bloc VIVANT en markdown throttlé (même rendu, pas de re-parse par delta)', async () => {
    await connecter()

    emettre('texte_delta', { texte: "Voici :\n```python\nprint('x')\n```" })

    const vivant = await screen.findByText(/Voici :/)
    expect(vivant.closest('.bloc-vivant')).toBeTruthy()
    expect(document.querySelector('pre code')).toBeNull() // code python = étape, pas un bloc
  })

  it('statut périodique affiché sans ANSI, puis retiré par statut_efface', async () => {
    await connecter()

    emettre('tour_debut')
    emettre('statut', { texte: '[33m⠧ réflexion · DeepSeek · 3s[0m' })

    expect(await screen.findByText(/réflexion · DeepSeek · 3s/)).toBeTruthy()
    expect(document.body.textContent).not.toContain('[33m')

    emettre('statut_efface')

    await waitFor(() => expect(screen.queryByText(/réflexion/)).toBeNull())
  })

  it('lignes d’information du CLI rendues en console ; le pied de page ↳ (doublon de tour_fin) est filtré', async () => {
    await connecter()

    emettre('ligne', { texte: '[2m   ↳ 12.0s · coût\u001b[0m\n' })
    emettre('ligne_propre', { texte: '[33m  ⏹ Interrompu.[0m\n' })

    expect(await screen.findByText(/Interrompu\./)).toBeTruthy()
    expect(screen.queryByText(/coût/)).toBeNull()
  })

  it('pont:erreur → bloc d’erreur dans la conversation', async () => {
    await connecter()

    emettre('erreur', { message: 'coffre verrouillé' })

    expect(await screen.findByText('coffre verrouillé')).toBeTruthy()
  })

  it('revue finale : pont:erreur pendant un tour débloque la barre (tour avorté sans tour_fin)', async () => {
    await connecter()

    emettre('tour_debut')
    await screen.findByRole('button', { name: 'Arrêter' })

    emettre('erreur', { message: 'Erreur pendant le traitement : boom' })

    await waitFor(() => expect(screen.queryByRole('button', { name: 'Arrêter' })).toBeNull())
  })

  it('revue finale : tour_fin SANS meta → pas de crash, le tour se termine, conversation intacte', async () => {
    await connecter()

    emettre('texte_delta', { texte: 'réponse en cours' })
    emettre('tour_fin', {})

    await waitFor(() => expect(screen.queryByRole('button', { name: 'Arrêter' })).toBeNull())
    // pas de crash : la conversation reste rendue (l'ancien code plantait le
    // rendu dans formaterMeta sur meta.temps) et pas de ligne méta « ↳ »
    expect(screen.queryByText('réponse en cours')).toBeTruthy()
    expect(screen.queryByText(/↳/)).toBeNull()
  })

  it('revue finale : re-authentification du pont échouée → signalée dans la conversation', async () => {
    await connecter()

    emettre('auth_erreur', { message: 'coffre indisponible : fichier absent' })

    expect(await screen.findByText(/SAM n’a pas pu redémarrer/)).toBeTruthy()
  })
})

describe('tour : Arrêter, suite proposée, file d’attente', () => {
  it('pendant un tour, le bouton Arrêter appelle Arreter(), puis disparaît à tour_fin', async () => {
    await connecter()

    emettre('tour_debut')
    const arreter = await screen.findByRole('button', { name: 'Arrêter' })
    fireEvent.click(arreter)

    expect(app.Arreter).toHaveBeenCalledOnce()

    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })

    await waitFor(() => expect(screen.queryByRole('button', { name: 'Arrêter' })).toBeNull())
  })

  it('pont:suite_proposee → prompt « continuer ou non » ; Non appelle Continuer(false)', async () => {
    await connecter()

    emettre('suite_proposee')
    const non = await screen.findByRole('button', { name: 'Non, arrêter' })
    fireEvent.click(non)

    expect(app.Continuer).toHaveBeenCalledWith(false)
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Non, arrêter' })).toBeNull())
  })

  it('pont:ok {file:true} → badge de file d’attente, décompté au tour_debut', async () => {
    await connecter()

    emettre('ok', { name: 'ok', id: 1, file: true })
    expect(await screen.findByText(/1 en file/)).toBeTruthy()

    emettre('tour_debut')

    await waitFor(() => expect(screen.queryByText(/en file/)).toBeNull())
  })
})

describe('(d) pont:crash → bandeau d’information (jamais muet)', () => {
  it('affiche un bandeau role=alert avec la tentative de relance, fermable', async () => {
    await connecter()

    emettre('crash', { tentative: 2 })

    const bandeau = await screen.findByRole('alert')
    expect(bandeau.textContent).toContain('2')
    expect(bandeau.textContent).toContain('redémarré')

    fireEvent.click(screen.getByRole('button', { name: 'Fermer' }))

    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  })

  it('lot stabilité : pont épuisé → bouton « Relancer l’agent », absent sinon', async () => {
    vi.mocked(app.RelancerPont).mockResolvedValue(undefined)
    await connecter()

    // Crash ordinaire : pas de bouton de relance manuelle.
    emettre('crash', { tentative: 2, etat: 'actif' })
    await screen.findByRole('alert')
    expect(screen.queryByRole('button', { name: 'Relancer l’agent' })).toBeNull()

    // Épuisement du superviseur : le bouton apparaît et appelle le binding.
    emettre('crash', { tentative: 5, etat: 'epuise' })
    const bouton = await screen.findByRole('button', { name: 'Relancer l’agent' })
    fireEvent.click(bouton)
    expect(app.RelancerPont).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Relancer l’agent' })).toBeNull())
  })

  it('lot stabilité : attente_expiree ferme le volet d’autorisation', async () => {
    await connecter()

    emettre('tour_debut')
    emettre('autorisation_demandee', {
      code: "open('sortie.txt', 'w').write('x')",
      langage: 'python',
      permission: 'ecriture',
      mode: 'agent',
    })
    await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })

    emettre('attente_expiree', { genre: 'autorisation' })

    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: 'Confirmation d’écriture' })).toBeNull(),
    )
  })
})

describe('sélecteur de modèle (ListerModeles → pont:ok {modeles})', () => {
  const modeles = [
    { label: 'DeepSeek Chat', fournisseur: 'DeepSeek', prioritaire: true },
    { label: 'Kimi K2', fournisseur: 'OpenRouter', prioritaire: false },
  ]

  it('la barre ne montre que Samagent nano et pro, et écrit le choix du mode', async () => {
    await connecter()
    emettre('ok', { name: 'ok', id: 2, modeles })
    fireEvent.click(await screen.findByRole('button', { name: 'Modèle : Samagent nano' }))
    const options = screen.getAllByRole('option')
    expect(options.map((o) => o.querySelector('strong')?.textContent)).toEqual(['Samagent nano', 'Samagent pro'])
    fireEvent.click(options[1] as HTMLElement)
    expect(await screen.findByRole('button', { name: 'Modèle : Samagent pro' })).toBeTruthy()
    const appel = vi.mocked(app.ParametresEcrire).mock.calls.find((c) => c[0] === 'samagent')
    expect((appel?.[1] as Samagent).agent.choix).toBe('pro')
    expect((appel?.[1] as Samagent).chat.choix).toBe('nano')
  })
})

describe('menu « + » (retour test Win11 : fichiers/skills/contexte/recherche web)', () => {
  async function ouvrirMenuPlus(): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    const declencheur = screen.getByText('Importer des fichiers')
    return declencheur.closest('.menu-plus') as HTMLElement
  }

  it('le menu s\'ouvre avec ses entrées ; Recherche web bascule ; + devient × ; Échap ferme', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, web_defaut: false })
    const menu = await ouvrirMenuPlus()

    await waitFor(() => expect(screen.getByLabelText('Recherche web désactivée')).toBeTruthy())
    const plus = screen.getByRole('button', { name: 'Ajouter' })
    expect(plus.textContent).toBe('×')

    const entrees = Array.from(menu.querySelectorAll('.menu-entree')).map((e) => e.textContent ?? '')
    expect(entrees).toHaveLength(7)
    expect(entrees[0]).toContain('Importer des fichiers')
    expect(entrees[1]).toContain('Presse-papiers')
    expect(entrees[2]).toContain('Recherche web')
    expect(entrees[3]).toContain('Permission')
    expect(entrees[4]).toContain('Réflexion')
    expect(entrees[5]).toContain('Compétences')
    expect(entrees[6]).toContain('Réglages de SAM')
    expect(entrees[2]).toContain('désactivée')

    fireEvent.click(within(menu).getByText('Recherche web'))
    expect(within(menu).getByText('activée')).toBeTruthy()
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('web_defaut', true))
    await waitFor(() => expect(screen.queryByLabelText('Recherche web désactivée')).toBeNull())

    // Échap referme le menu et + redevient +
    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => expect(document.querySelector('.menu-plus')).toBeNull())
    expect(screen.getByRole('button', { name: 'Ajouter' }).textContent).toBe('+')
  })

  it('Réglages de SAM dans le menu + : ouvre la colonne', async () => {
    const menu = await ouvrirMenuPlus()
    fireEvent.click(within(menu).getByText('Réglages de SAM'))
    expect(document.querySelector('.menu-plus')).toBeNull()
    expect(screen.getByRole('dialog', { name: 'Réglages de SAM' })).toBeTruthy()
  })
})

describe('panneau Mémoire', () => {
  it('ListerMemoire au clic, items rendus, Mémoriser/Oublier branchés', async () => {
    await connecter()

    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    await waitFor(() => expect(app.ListerMemoire).toHaveBeenCalledOnce())
    // Lot 19-20 : le Classeur est l'onglet par défaut ; l'ancien écran est
    // dans « Cette discussion ».
    fireEvent.click(await screen.findByRole('tab', { name: 'Cette discussion' }))

    emettre('ok', { name: 'ok', id: 4, items: ['préfère le français', 'jamais de secrets en clair'] })
    expect(await screen.findByText('préfère le français')).toBeTruthy()

    // saisie vide : pas d’appel
    fireEvent.click(screen.getByRole('button', { name: 'Mémoriser' }))
    expect(app.Memoriser).not.toHaveBeenCalled()

    fireEvent.change(screen.getByLabelText('Nouveau souvenir'), { target: { value: 'nouveau mémo' } })
    fireEvent.click(screen.getByRole('button', { name: 'Mémoriser' }))
    expect(app.Memoriser).toHaveBeenCalledWith('nouveau mémo')

    fireEvent.click(screen.getByRole('button', { name: 'Oublier 1' }))
    // garde-fou : 1er clic = confirmation, pas d'envoi
    expect(app.Oublier).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: /Confirmer/ }))
    expect(app.Oublier).toHaveBeenCalledWith('1')

    // Revue finale : la réponse porte supprime_memo (numéro) — la liste
    // mémoire se rafraîchit à la réception ; une chaîne (supprime de session)
    // ne touche plus la mémoire.
    emettre('ok', { name: 'ok', id: 12, supprime_memo: 1 })
    await waitFor(() => expect(app.ListerMemoire).toHaveBeenCalledTimes(2))
  })
})

describe('Mémoire > Contexte', () => {
  it('ContexteInfo au clic, infos rendues, Compacter branché', async () => {
    await connecter()

    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Contexte' }))
    await waitFor(() => expect(app.ContexteInfo).toHaveBeenCalledOnce())

    emettre('ok', {
      name: 'ok',
      id: 5,
      utilise: 5000,
      fenetre: 128000,
      pourcentage: 3,
      modele: 'DeepSeek Chat',
      plafond: 100000,
      seuil: 70000,
      tokens_systeme: 800,
    })
    expect(await screen.findByText(/5 000 \/ 128 000 tokens \(3 %\)/)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Compacter' }))
    expect(app.Compacter).toHaveBeenCalledOnce()
  })
})

describe('accueil (lot 14f) : salutation, raccourcis, modes', () => {
  it('raccourcis remplissent la barre sans envoyer ; le champ garde le focus', async () => {
    await connecter()
    const champ = screen.getByLabelText('Message') as HTMLTextAreaElement
    vi.mocked(app.EnvoyerMessage).mockClear()
    fireEvent.click(screen.getByRole('button', { name: 'Chercher dans mes documents' }))
    expect(champ.value).toBe('Cherche dans mes documents : ')
    await waitFor(() => expect(document.activeElement).toBe(champ))
    fireEvent.click(screen.getByRole('button', { name: 'Comparer des produits' }))
    expect(champ.value).toBe('Compare ces produits : ')
    fireEvent.click(screen.getByRole('button', { name: 'État de mon PC' }))
    expect(champ.value).toBe("Quel est l'état de mon PC ?")
    fireEvent.click(screen.getByRole('button', { name: 'Naviguer vers…' }))
    expect(champ.value).toBe('Naviguer vers ')
    // lot 14h : 4 cartes dans la grille 2×2
    expect(document.querySelectorAll('.grille-cartes .carte-raccourci').length).toBe(4)
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
  })

  it('« Nouvelle session » (colonne gauche) et « Compacter » (Mémoire > Contexte) restent accessibles', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Nouvelle discussion' }))
    expect(app.NouvelleSession).toHaveBeenCalledOnce()
    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Contexte' }))
    await waitFor(() => expect(app.ContexteInfo).toHaveBeenCalled())
    emettre('ok', {
      name: 'ok', id: 5, utilise: 5000, fenetre: 128000, pourcentage: 3,
      modele: 'DeepSeek Chat', plafond: 100000, seuil: 70000, tokens_systeme: 800,
    })
    fireEvent.click(await screen.findByRole('button', { name: 'Compacter' }))
    expect(app.Compacter).toHaveBeenCalledOnce()
  })
})

describe('envoi d’un message', () => {
  it('EnvoyerMessage binding + message utilisateur affiché immédiatement', async () => {
    await connecter()

    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'salut SAM' } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))

    expect(app.EnvoyerMessage).toHaveBeenCalledWith('salut SAM')
    expect(await screen.findByText('salut SAM')).toBeTruthy()
  })
})

describe('sessions récentes', () => {
  it('listées dans la colonne gauche, ouverture via OuvrirSession, reset du transcript', async () => {
    const liste: SessionInfo[] = [
      { id: 's1', titre: 'Première session', 'modifié': '2026-12-01T10:00:00Z' },
    ]
    vi.mocked(app.ListerSessions).mockResolvedValue(liste)
    await connecter()

    expect(await screen.findByText('Première session')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Première session' }))
    await waitFor(() => expect(app.OuvrirSession).toHaveBeenCalledWith('s1'))

    // le pont confirme le chargement → le déroulé repart de zéro
    emettre('texte_delta', { texte: 'ancien contenu' })
    expect(await screen.findByText('ancien contenu')).toBeTruthy()
    emettre('session_chargee', { titre: 'Première session' })
    await waitFor(() => expect(screen.queryByText('ancien contenu')).toBeNull())
  })

  it('NouvelleSession (réponse ok {session}) reset le transcript et rafraîchit la liste', async () => {
    vi.mocked(app.ListerSessions).mockResolvedValue([
      { id: 's1', titre: 'Ancienne', 'modifié': '2026-12-01T10:00:00Z' },
    ])
    await connecter()

    emettre('texte_delta', { texte: 'conversation en cours' })
    expect(await screen.findByText('conversation en cours')).toBeTruthy()

    fireEvent.click(screen.getAllByRole('button', { name: 'Nouvelle discussion' })[0]!)
    emettre('ok', { name: 'ok', id: 6, session: 's2', titre: '' })

    await waitFor(() => expect(screen.queryByText('conversation en cours')).toBeNull())
    await waitFor(() => expect(app.ListerSessions).toHaveBeenCalledTimes(2)) // montage + refresh
  })

  it('Suppression : liste rafraîchie à la réception de ok {supprime}, pas à la résolution du binding', async () => {
    // envoi sec : la promesse Go se résout AVANT que le pont (file_tours) n'ait
    // traité la commande — un ListerSessions lancé là renverrait l'état d'avant.
    vi.mocked(app.ListerSessions).mockResolvedValue([
      { id: 's1', titre: 'À supprimer', 'modifié': '2026-12-01T10:00:00Z' },
    ])
    vi.mocked(app.SupprimerSession).mockResolvedValue(undefined)
    await connecter()
    expect(await screen.findByText('À supprimer')).toBeTruthy()

    // garde-fou : clic poubelle → compteur, pas de suppression directe
    fireEvent.click(screen.getByRole('button', { name: 'Supprimer À supprimer' }))
    expect(app.CompterMemos).toHaveBeenCalledWith('s1')
    expect(app.SupprimerSession).not.toHaveBeenCalled()

    emettre('ok', { session: 's1', nombre: 0 })
    const volet = await screen.findByRole('dialog', { name: /Supprimer À supprimer/ })
    fireEvent.click(within(volet).getByRole('button', { name: /^Supprimer$/ }))
    await waitFor(() => expect(app.SupprimerSession).toHaveBeenCalledWith('s1'))
    expect(app.ListerSessions).toHaveBeenCalledTimes(1) // montage seulement, pas de refresh prématuré

    emettre('ok', { name: 'ok', id: 9, supprime: 's1' })
    await waitFor(() => expect(app.ListerSessions).toHaveBeenCalledTimes(2)) // montage + refresh
  })

  it('Renommage : liste rafraîchie à la réception de ok {renomme}, pas avant', async () => {
    vi.mocked(app.ListerSessions).mockResolvedValue([
      { id: 's1', titre: 'Ancienne', 'modifié': '2026-12-01T10:00:00Z' },
    ])
    vi.mocked(app.RenommerSession).mockResolvedValue(undefined)
    await connecter()
    expect(await screen.findByText('Ancienne')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Renommer Ancienne' }))
    const champ = await screen.findByLabelText('Nouveau titre')
    fireEvent.change(champ, { target: { value: 'Neuf' } })
    fireEvent.keyDown(champ, { key: 'Enter' })
    await waitFor(() => expect(app.RenommerSession).toHaveBeenCalledWith('s1', 'Neuf'))
    expect(app.ListerSessions).toHaveBeenCalledTimes(1)

    emettre('ok', { name: 'ok', id: 10, renomme: 's1' })
    await waitFor(() => expect(app.ListerSessions).toHaveBeenCalledTimes(2))
  })

  it('Rouverture : session_chargee rejoue le transcript (figé), le tour suivant s\u2019ajoute après', async () => {
    await connecter()

    emettre('session_chargee', {
      titre: 'Reprise',
      messages: [
        { role: 'user', content: 'question de départ' },
        { role: 'assistant', content: 'réponse initiale' },
        { role: 'computer', content: 'bruit console' }, // non rejoué
        { role: 'user', content: 'relance' },
      ],
    })

    const blocs = await waitFor(() => {
      const trouves = Array.from(document.querySelectorAll('.flux .bloc-message, .flux .bulle-utilisateur'))
      expect(trouves.length).toBe(3)
      return trouves
    })
    expect(blocs.map((b) => b.textContent)).toEqual([
      'question de départ',
      'réponse initiale',
      'relance',
    ])

    // tour suivant : s'ajoute après le transcript rejoué (blocs figés)
    emettre('texte_delta', { texte: 'réponse du nouveau tour' })
    const blocs2 = await waitFor(() => {
      const trouves = Array.from(document.querySelectorAll('.flux .bloc-message, .flux .bulle-utilisateur'))
      expect(trouves.length).toBe(4)
      return trouves
    })
    expect(blocs2[blocs2.length - 1]!.textContent).toContain('réponse du nouveau tour')
  })

  it('Rouverture : le replay ne gonfle pas le compteur « nouveau contenu » (retourAuBas après rejouage)', async () => {
    await connecter()

    // lot 14f : l'accueil (session vide) n'a pas de journal — ouvrir une conversation
    emettre('session_chargee', {
      titre: 'Amorce',
      messages: [
        { role: 'user', content: 'bonjour' },
        { role: 'assistant', content: 'salut' },
      ],
    })
    await screen.findByText('salut')
    const log = screen.getByRole('log', { name: 'Déroulé de la conversation' })
    // jsdom ne calcule pas la mise en page : simule un transcript plus haut que
    // la vue, scrollTop manipulable (le suivi auto le recolle au bas = 900).
    Object.defineProperty(log, 'scrollHeight', { configurable: true, value: 900 })
    Object.defineProperty(log, 'clientHeight', { configurable: true, value: 300 })
    Object.defineProperty(log, 'scrollTop', { configurable: true, writable: true, value: 0 })

    fireEvent.scroll(log) // remontée utilisateur (auBas faux) → gel du suivi

    emettre('session_chargee', {
      titre: 'Reprise',
      messages: [
        { role: 'user', content: 'question de départ' },
        { role: 'assistant', content: 'réponse initiale' },
        { role: 'user', content: 'relance' },
      ],
    })
    // le rejouage est rendu (effet de suivi passé : scroll « programmé » posé)
    await screen.findByText('réponse initiale')

    // l'utilisateur remonte de nouveau après le chargement : le compteur doit
    // être à zéro (le transcript rejoué a déjà été lu), pas gonflé par le replay
    log.scrollTop = 0
    fireEvent.scroll(log) // consommé : scroll programmatique du suivi auto
    fireEvent.scroll(log) // geste réel : remontée
    await waitFor(() => expect(screen.queryByText(/Nouveau contenu/)).toBeNull())
  })
})

describe('retour test Win11 : profil + déconnexion (menu avatar)', () => {
  it('tour_fin rafraîchit la liste des sessions (checkpoint sur disque)', async () => {
    await connecter()
    expect(app.ListerSessions).toHaveBeenCalledTimes(1) // montage

    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })

    await waitFor(() => expect(app.ListerSessions).toHaveBeenCalledTimes(2))
  })

  async function ouvrirMenuAvatar(): Promise<HTMLElement> {
    await connecter()
    expect(screen.getByRole('img', { name: 'Avatar SAM' })).toBeTruthy()
    // le nom accessible du déclencheur contient l'alt de l'avatar + le nom SAM
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const declencheur = await screen.findByText('Paramètres')
    return declencheur.closest('.menu-avatar') as HTMLElement
  }

  it('l\'avatar SAM déclenche le menu avec Paramètres/Profil/Préférences/À propos', async () => {
    const menu = await ouvrirMenuAvatar()

    expect(menu.textContent).toContain('Paramètres')
    expect(menu.textContent).toContain('Profil')
    expect(menu.textContent).toContain('Préférences')
    expect(menu.textContent).toContain('À propos de MarexGen')
  })

  it('menu → À propos ouvre le panneau correspondant', async () => {
    const menu = await ouvrirMenuAvatar()

    fireEvent.click(within(menu).getByText('À propos de MarexGen'))

    expect(await screen.findByRole('dialog', { name: 'À propos de MarexGen' })).toBeTruthy()
  })

  it('Déconnexion → Deconnecter appelé et retour à l\'écran de connexion', async () => {
    vi.mocked(app.Deconnecter).mockResolvedValue(undefined)
    const menu = await ouvrirMenuAvatar()

    fireEvent.click(within(menu).getByText('Déconnexion'))

    await screen.findByLabelText('Mot de passe') // écran Login de retour
    expect(app.Deconnecter).toHaveBeenCalledTimes(1)
  })
})

describe('(c) mot de passe faux → retour à la connexion avec erreur inline', () => {
  it('rest sur Login, erreur DANS la carte, chat jamais monté', async () => {
    vi.mocked(app.Authentifier).mockResolvedValue({ nom: 'auth_erreur', message: 'Mot de passe refusé.' })
    render(<App />)

    fireEvent.change(await screen.findByLabelText('Mot de passe'), { target: { value: 'faux' } })
    fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }))

    const alerte = await screen.findByRole('alert')
    expect(alerte.textContent).toContain('Mot de passe refusé.')
    expect(alerte.closest('.carte-login')).toBeTruthy()
    expect(screen.queryByText('Parler à SAM')).toBeNull()
  })
})

describe('paramètres & apparence (lot 1 : socle + thème sombre)', () => {
  async function ouvrirParametres(): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    const menu = entree.closest('.menu-avatar') as HTMLElement
    fireEvent.click(within(menu).getByText('Paramètres'))
    return document.querySelector('.modale-carte') as HTMLElement
  }

  it('le panneau Paramètres expose ses 11 sections, Apparence par défaut', async () => {
    const panneau = await ouvrirParametres()

    for (const nom of [
      'Apparence',
      'Agent',
      'Navigateur',
      'Voix',
      'API et Modèles',
      'Compétences',
      'Crédit API',
      'Coffre',
      'FAQ',
      'Connecteurs',
      'Remote',
    ]) {
      expect(within(panneau).getByRole('button', { name: nom })).toBeTruthy()
    }
    expect(within(panneau).getByRole('heading', { name: 'Apparence' })).toBeTruthy()
    expect(within(panneau).getByRole('button', { name: 'Clair' }).getAttribute('aria-pressed')).toBe('true')
  })

  it('thème Sombre → data-theme immédiat + persistance settings_set', async () => {
    const panneau = await ouvrirParametres()

    fireEvent.click(within(panneau).getByRole('button', { name: 'Sombre' }))

    expect(document.querySelector('.ecran-chat')?.getAttribute('data-theme')).toBe('sombre')
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('theme', 'sombre'))
    // miroir local : permet d'appliquer le thème avant la réponse du pont au
    // prochain lancement (pas de flash clair → sombre).
    expect(localStorage.getItem('marexgen:theme')).toBe('sombre')
  })

  it('amorce le thème depuis localStorage avant la réponse du pont (pas de flash)', async () => {
    localStorage.setItem('marexgen:theme', 'sombre')
    localStorage.setItem('marexgen:palette', 'violet')
    vi.mocked(app.ParametresLire).mockImplementation(() => new Promise(() => {}))
    vi.mocked(app.Authentifier).mockResolvedValue({ nom: 'auth_ok' })

    render(<App />)
    fireEvent.change(await screen.findByLabelText('Mot de passe'), { target: { value: 'bon' } })
    fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    await screen.findByText('Parler à SAM')
  fireEvent.click(screen.getByRole('button', { name: 'Demander à SAM' })) // de l’Accueil au chat

    expect(document.querySelector('.ecran-chat')?.getAttribute('data-theme')).toBe('sombre')
    expect(document.querySelector('.ecran-chat')?.getAttribute('data-palette')).toBe('violet')
    // amorce : web_defaut=true par défaut → pas de globe barré en barre
    expect(screen.queryByLabelText('Recherche web désactivée')).toBeNull()
  })

  it('palette Violet → data-palette immédiat + persistance settings_set', async () => {
    const panneau = await ouvrirParametres()

    fireEvent.click(within(panneau).getByRole('button', { name: 'Violet' }))

    expect(document.querySelector('.ecran-chat')?.getAttribute('data-palette')).toBe('violet')
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('palette', 'violet'))
  })

  it('au montage : thème/palette persistés appliqués et globe initialisé depuis web_defaut', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({
      ...PARAMETRES_DEFAUT,
      theme: 'sombre',
      palette: 'vert',
      web_defaut: true,
    })
    await connecter()

    await waitFor(() => expect(document.querySelector('.ecran-chat')?.getAttribute('data-theme')).toBe('sombre'))
    expect(document.querySelector('.ecran-chat')?.getAttribute('data-palette')).toBe('vert')
    expect(screen.queryByLabelText('Recherche web désactivée')).toBeNull()
  })

  it('icône Permissions : Auto (défaut lot 19-5) → Plan → Build → Auto, persisté', async () => {
    await connecter()

    // Auto (défaut) : le bouclier est toujours là, libellé « Auto »
    expect(screen.getByRole('button', { name: 'Permissions : Auto' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    const menu = () => document.querySelector('.menu-plus') as HTMLElement
    expect(within(menu()).getByText('Auto')).toBeTruthy()

    fireEvent.click(within(menu()).getByText('Permission'))
    expect(await screen.findByRole('button', { name: 'Permissions : Plan' })).toBeTruthy()
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenLastCalledWith('permission', 'lecture'))

    fireEvent.click(within(menu()).getByText('Permission'))
    expect((await screen.findByRole('button', { name: 'Permissions : Build' })).className).toContain('ecriture')
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenLastCalledWith('permission', 'ecriture'))

    fireEvent.click(within(menu()).getByText('Permission'))
    expect(await screen.findByRole('button', { name: 'Permissions : Auto' })).toBeTruthy()
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenLastCalledWith('permission', 'auto'))
  })

  it('section Agent : mode et permission persistés ; recherche web en Navigateur', async () => {
    const panneau = await ouvrirParametres()

    fireEvent.click(within(panneau).getByRole('button', { name: 'Agent' }))

    fireEvent.click(within(panneau).getByRole('button', { name: 'Chat' }))
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('mode_agent', 'chat'))

    fireEvent.click(within(panneau).getByRole('button', { name: 'Plan' }))
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('permission', 'lecture'))

    fireEvent.click(within(panneau).getByRole('button', { name: 'Navigateur' }))
    fireEvent.click(within(panneau).getByRole('button', { name: 'Recherche web par défaut' }))
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('web_defaut', false))
  })

  it('réconciliation : une réponse pont:ok {parametres} recale l’UI (thème)', async () => {
    const panneau = await ouvrirParametres()

    fireEvent.click(within(panneau).getByRole('button', { name: 'Sombre' }))
    expect(document.querySelector('.ecran-chat')?.getAttribute('data-theme')).toBe('sombre')

    // le pont répond avec sa vérité validée (ex. thème clair)
    emettre('ok', { parametres: { ...PARAMETRES_DEFAUT, theme: 'clair' } })

    await waitFor(() =>
      expect(document.querySelector('.ecran-chat')?.getAttribute('data-theme')).toBe('clair'),
    )
  })

  it('course au montage : une action utilisateur n’est pas écrasée par la lecture initiale', async () => {
    let resoudre!: (p: typeof PARAMETRES_DEFAUT) => void
    vi.mocked(app.ParametresLire).mockImplementation(
      () => new Promise((resolve) => { resoudre = resolve }),
    )
    await connecter()

    // action utilisateur avant la réponse de lecture : menu + → Recherche web
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    fireEvent.click(within(document.querySelector('.menu-plus') as HTMLElement).getByText('Recherche web'))
    expect(await screen.findByLabelText('Recherche web désactivée')).toBeTruthy()

    // lecture initiale périmée (web=true, l'amorce) : ne doit PAS écraser le clic
    emettre('ok', { source: 'lecture', parametres: { ...PARAMETRES_DEFAUT, web_defaut: true } })
    resoudre({ ...PARAMETRES_DEFAUT, web_defaut: true })
    await Promise.resolve()

    expect(screen.getByLabelText('Recherche web désactivée')).toBeTruthy()
  })

  it('une réponse d’écriture est appliquée même reçue avant la résolution de la lecture', async () => {
    let resoudre!: (p: typeof PARAMETRES_DEFAUT) => void
    vi.mocked(app.ParametresLire).mockImplementation(
      () => new Promise((resolve) => { resoudre = resolve }),
    )
    await connecter()

    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    fireEvent.click(within(document.querySelector('.menu-plus') as HTMLElement).getByText('Recherche web'))
    // réponse du settings_set (source écriture) avant que la lecture ne résolve
    emettre('ok', {
      source: 'ecriture',
      parametres: { ...PARAMETRES_DEFAUT, theme: 'sombre', web_defaut: false },
    })
    await waitFor(() =>
      expect(document.querySelector('.ecran-chat')?.getAttribute('data-theme')).toBe('sombre'),
    )

    // la lecture périmée arrive ensuite : elle ne doit rien écraser
    resoudre({ ...PARAMETRES_DEFAUT, theme: 'clair', web_defaut: true })
    await Promise.resolve()

    expect(document.querySelector('.ecran-chat')?.getAttribute('data-theme')).toBe('sombre')
    expect(screen.getByLabelText('Recherche web désactivée')).toBeTruthy()
  })

  it('écritures settings_set sérialisées : la dernière action est la dernière écrite', async () => {
    const panneau = await ouvrirParametres()
    const evenements: string[] = []
    vi.mocked(app.ParametresEcrire).mockImplementation(async (_cle, valeur) => {
      evenements.push(`debut:${String(valeur)}`)
      // la première écriture est lente : sans sérialisation, la seconde la
      // dépasserait et le fichier finirait sur le clic perdant.
      if (valeur === 'violet') await new Promise((r) => setTimeout(r, 20))
      evenements.push(`fin:${String(valeur)}`)
      return { nom: 'ok' }
    })

    fireEvent.click(within(panneau).getByRole('button', { name: 'Violet' }))
    fireEvent.click(within(panneau).getByRole('button', { name: 'Rouge' }))

    await waitFor(() =>
      expect(evenements).toEqual(['debut:violet', 'fin:violet', 'debut:rouge', 'fin:rouge']),
    )
  })

  it('pont:erreur de COMMANDE (avec id) ne termine pas le tour en cours', async () => {
    await connecter()

    emettre('tour_debut')
    await screen.findByRole('button', { name: 'Arrêter' })

    emettre('erreur', { id: 42, message: 'clé de paramètre inconnue' })

    expect(screen.getByRole('button', { name: 'Arrêter' })).toBeTruthy()
  })
})

describe('volet de confirmation d’écriture (T17)', () => {
  const DEMANDE = {
    code: "open('sortie.txt', 'w').write('x')",
    langage: 'python',
    permission: 'ecriture',
    mode: 'agent',
  }

  it('autorisation_demandee affiche le volet ; Autoriser une fois débloque', async () => {
    vi.mocked(app.Autoriser).mockResolvedValue(undefined)
    await connecter()

    emettre('tour_debut')
    emettre('autorisation_demandee', DEMANDE)

    const volet = await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })
    expect(volet.textContent).toContain("open('sortie.txt', 'w')")

    fireEvent.click(within(volet).getByRole('button', { name: 'Autoriser une fois' }))

    expect(app.Autoriser).toHaveBeenCalledWith(true, false, false, false)
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Confirmation d’écriture' })).toBeNull())
  })

  it('Autoriser cette session retient pour la session', async () => {
    vi.mocked(app.Autoriser).mockResolvedValue(undefined)
    await connecter()

    emettre('autorisation_demandee', DEMANDE)

    const volet = await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })
    fireEvent.click(within(volet).getByRole('button', { name: 'Autoriser cette session' }))

    expect(app.Autoriser).toHaveBeenCalledWith(true, true, false, false)
  })

  it('en Plan : Passer en Build et autoriser (elever)', async () => {
    vi.mocked(app.Autoriser).mockResolvedValue(undefined)
    await connecter()

    emettre('autorisation_demandee', { ...DEMANDE, permission: 'lecture' })

    const volet = await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })
    expect(volet.textContent).toContain('Plan')
    fireEvent.click(within(volet).getByRole('button', { name: 'Passer en Build et autoriser' }))

    expect(app.Autoriser).toHaveBeenCalledWith(true, false, true, false)
  })

  it('Refuser bloque sans élever, le refus reste visible', async () => {
    vi.mocked(app.Autoriser).mockResolvedValue(undefined)
    await connecter()

    emettre('tour_debut')
    emettre('autorisation_demandee', DEMANDE)

    const volet = await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })
    fireEvent.click(within(volet).getByRole('button', { name: 'Refuser' }))

    expect(app.Autoriser).toHaveBeenCalledWith(false, false, false, false)
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Confirmation d’écriture' })).toBeNull())

    // le pont écrit le refus dans le transcript (ligne_propre → console)
    emettre('ligne_propre', { texte: '  ✗ Écriture refusée par la permission.' })
    expect(await screen.findByText(/Écriture refusée par la permission/)).toBeTruthy()
  })

  it('le volet se referme à la fin du tour (filet : arrêt pendant l’attente)', async () => {
    await connecter()

    emettre('autorisation_demandee', DEMANDE)
    await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })

    emettre('tour_fin', { meta: { repondu: false, code_execute: false, temps: 1 } })

    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Confirmation d’écriture' })).toBeNull())
  })
})

describe('sections API et Compétences (T10/T11)', () => {
  const COMPETENCES = [
    { nom: 'code-review', description: 'Revue indépendante du code' },
    { nom: 'tdd-workflow', description: 'Écrire le test d’abord' },
  ]

  async function ouvrirParametresSection(section: string): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    const menu = entree.closest('.menu-avatar') as HTMLElement
    fireEvent.click(within(menu).getByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement
    fireEvent.click(within(panneau).getByRole('button', { name: section }))
    return panneau
  }

  it('ouverture du panneau demande les compétences ; la section les liste', async () => {
    const panneau = await ouvrirParametresSection('Compétences')

    // déjà demandé au montage (M6 : menu « + » indépendant du panneau)
    expect(app.ListerCompetences).toHaveBeenCalled()
    emettre('ok', { competences: COMPETENCES })

    expect(await within(panneau).findByText('code-review')).toBeTruthy()
    expect(within(panneau).getByText('Revue indépendante du code')).toBeTruthy()
  })

  it('cocher un skill persiste via settings_set skills_actifs', async () => {
    const panneau = await ouvrirParametresSection('Compétences')
    emettre('ok', { competences: COMPETENCES })
    await within(panneau).findByText('code-review')

    fireEvent.click(within(panneau).getByRole('button', { name: /Activer code-review/ }))

    await waitFor(() =>
      expect(app.ParametresEcrire).toHaveBeenCalledWith('skills_actifs', ['code-review']),
    )
  })

  it('section API : principal et secours des alias, écrits dans samagent', async () => {
    const panneau = await ouvrirParametresSection('API et Modèles')
    const principal = within(panneau).getByLabelText('Principal de Samagent pro, Mode Agent') as HTMLSelectElement
    expect(principal.value).toBe('opencode/minimax-m3')
    act(() => emettre('ok', { modeles: [
      { label: 'mimo-v2.6-pro', ref: 'openrouter/xiaomi/mimo-v2.6-pro', fournisseur: 'OpenRouter', prioritaire: false },
    ] }))
    fireEvent.change(principal, { target: { value: 'openrouter/xiaomi/mimo-v2.6-pro' } })
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('samagent', expect.anything()))
    const appel = vi.mocked(app.ParametresEcrire).mock.calls.find((c) => c[0] === 'samagent')
    expect((appel?.[1] as Samagent).agent.pro.modeles)
      .toEqual(['openrouter/xiaomi/mimo-v2.6-pro', 'deepseek/deepseek-flash'])
  })

  it('élévation via autorisation_reponse recale le bouclier (M1)', async () => {
    // vérité initiale du pont : lecture seule
    vi.mocked(app.ParametresLire).mockResolvedValue({
      ...PARAMETRES_DEFAUT,
      permission: 'lecture',
    })
    await connecter()
    // lecture seule : le bouclier reste visible avec son libellé
    expect(screen.getByRole('button', { name: 'Permissions : Plan' })).toBeTruthy()

    // réponse du volet (élévation persistée côté pont)
    emettre('ok', {
      source: 'autorisation',
      parametres: { ...PARAMETRES_DEFAUT, permission: 'ecriture' },
    })

    expect(await screen.findByRole('button', { name: 'Permissions : Build' })).toBeTruthy()
  })
})

describe('volet : navigation clavier et détails (revue lot 2)', () => {
  it('le menu « + » propose les skills réels du pont', async () => {
    await connecter()
    emettre('ok', { competences: [
      { nom: 'code-review', description: 'Revue indépendante du code' },
      { nom: 'tdd-workflow', description: 'Écrire le test d’abord' },
    ] })

    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    fireEvent.click(screen.getByText('Compétences'))

    expect(await screen.findByText('code-review')).toBeTruthy()
    expect(screen.getByText('tdd-workflow')).toBeTruthy()
  })

  it('Échap dans le volet = Refuser', async () => {
    vi.mocked(app.Autoriser).mockResolvedValue(undefined)
    await connecter()

    emettre('autorisation_demandee', {
      code: 'rm x',
      langage: 'bash',
      permission: 'ecriture',
      mode: 'agent',
    })
    const volet = await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })

    fireEvent.keyDown(volet, { key: 'Escape' })

    expect(app.Autoriser).toHaveBeenCalledWith(false, false, false, false)
  })

  it('en lecture seule : Autoriser une fois sans élever, et Autoriser cette session', async () => {
    vi.mocked(app.Autoriser).mockResolvedValue(undefined)
    await connecter()

    emettre('autorisation_demandee', {
      code: 'rm x',
      langage: 'bash',
      permission: 'lecture',
      mode: 'agent',
    })
    const volet = await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })

    fireEvent.click(within(volet).getByRole('button', { name: 'Autoriser une fois' }))
    expect(app.Autoriser).toHaveBeenCalledWith(true, false, false, false)

    emettre('autorisation_demandee', {
      code: 'rm x',
      langage: 'bash',
      permission: 'lecture',
      mode: 'agent',
    })
    const volet2 = await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })
    fireEvent.click(within(volet2).getByRole('button', { name: 'Autoriser cette session' }))
    expect(app.Autoriser).toHaveBeenCalledWith(true, true, false, false)
  })
})

describe('compétences : double-clic rapide et état vide (revue lot 2)', () => {
  const COMPETENCES = [
    { nom: 'code-review', description: 'Revue indépendante du code' },
    { nom: 'tdd-workflow', description: 'Écrire le test d’abord' },
  ]

  async function ouvrirCompetences(): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement
    fireEvent.click(within(panneau).getByRole('button', { name: 'Compétences' }))
    emettre('ok', { competences: COMPETENCES })
    await within(panneau).findByText('code-review')
    return panneau
  }

  it('deux activations rapides : la 2e écriture contient les deux skills', async () => {
    const panneau = await ouvrirCompetences()

    fireEvent.click(within(panneau).getByRole('button', { name: 'Activer code-review' }))
    fireEvent.click(within(panneau).getByRole('button', { name: 'Activer tdd-workflow' }))

    await waitFor(() =>
      expect(app.ParametresEcrire).toHaveBeenLastCalledWith('skills_actifs', [
        'code-review',
        'tdd-workflow',
      ]),
    )
  })

  it('liste vide : message explicite, pas un chargement infini', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement
    fireEvent.click(within(panneau).getByRole('button', { name: 'Compétences' }))

    emettre('ok', { competences: [] })

    expect(await within(panneau).findByText('Aucune compétence trouvée.')).toBeTruthy()
  })
})

describe('compte & info (lot 3 : crédit, coffre, FAQ, navigateur, prompt)', () => {
  async function ouvrirParametresSectionLot3(section: string): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement
    fireEvent.click(within(panneau).getByRole('button', { name: section }))
    return panneau
  }

  it('Crédit : demande au pont et affiche total + session, avec la note honnête', async () => {
    const panneau = await ouvrirParametresSectionLot3('Crédit API')

    expect(app.ListerDepenses).toHaveBeenCalled()
    emettre('ok', { total: 0.002, session: 0.001 })

    expect(await within(panneau).findByText(/0,002/)).toBeTruthy()
    expect(within(panneau).getByText(/solde des fournisseurs n’est pas consultable/)).toBeTruthy()
  })

  it('Coffre : configuré vs rappel setup, sans jamais les clés', async () => {
    const panneau = await ouvrirParametresSectionLot3('Coffre')

    expect(app.CoffreStatut).toHaveBeenCalled()
    emettre('ok', { configure: true })
    expect(await within(panneau).findByText(/Coffre configuré/)).toBeTruthy()
    expect(panneau.textContent).not.toContain('sk-')

    emettre('ok', { configure: false })
    expect(await within(panneau).findByText(/setup_coffre/)).toBeTruthy()
  })

  it('FAQ : volet, permissions, navigateur et prompt documentés', async () => {
    const panneau = await ouvrirParametresSectionLot3('FAQ')

    for (const entree of [
      'Pourquoi SAM me demande avant d’écrire ?',
      'Plan, ça bloque quoi ?',
      'Où se passe la recherche web ?',
      'Prompt compact, ça change quoi ?',
    ]) {
      expect(within(panneau).getByText(entree)).toBeTruthy()
    }
  })

  it('Connecteurs et Remote : phase 2 en cours (Browse en Agent, tunnel en Remote)', async () => {
    const panneau = await ouvrirParametresSectionLot3('Connecteurs')
    expect(within(panneau).getByText(/Browse/)).toBeTruthy()

    fireEvent.click(within(panneau).getByRole('button', { name: 'Remote' }))
    expect(within(panneau).getByText(/téléphone/)).toBeTruthy()
  })

  it('Navigateur : Chrome détecté puis choisi', async () => {
    const panneau = await ouvrirParametresSectionLot3('Navigateur')
    emettre('ok', { navigateurs: ['chromium', 'chrome'] })

    await waitFor(() =>
      expect(within(panneau).getByRole('button', { name: /Chrome/ })).toBeTruthy(),
    )
    expect(
      within(panneau).getByRole('button', { name: /Chrome/ }).textContent,
    ).toContain('détecté')
    expect(
      within(panneau).getByRole('button', { name: /Edge/ }).getAttribute('disabled'),
    ).not.toBeNull() // non détecté : non cliquable, repli chromium

    fireEvent.click(within(panneau).getByRole('button', { name: /Chrome/ }))

    await waitFor(() =>
      expect(app.ParametresEcrire).toHaveBeenCalledWith('navigateur', 'chrome'),
    )
  })

  it('Agent : bascule prompt compact (repli vers complet)', async () => {
    const panneau = await ouvrirParametresSectionLot3('Agent')

    fireEvent.click(within(panneau).getByRole('button', { name: /Prompt compact/ }))

    await waitFor(() =>
      expect(app.ParametresEcrire).toHaveBeenCalledWith('prompt_compact', false),
    )
  })

  it('Contexte : tokens système réels affichés à côté de l’estimation', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Contexte' }))

    emettre('ok', {
      utilise: 5000, fenetre: 128000, pourcentage: 3, modele: 'a-mini',
      plafond: 200000, seuil: 0.6, tokens_systeme: 3000, systeme_reel: 1842,
    })

    const panneauContexte = await screen.findByRole('dialog', { name: 'Mémoire' })
    const ligne = within(panneauContexte).getByText(
      (_, element) => element?.tagName === 'P' && (element.textContent?.includes('mesuré') ?? false),
    )
    expect(ligne.textContent).toContain('prompt système')
    expect(ligne.textContent).toMatch(/1\s?842/)
  })
})

describe('slash (lot 4 : registre + exécution)', () => {
  async function envoyerSlash(commande: string): Promise<void> {
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: commande } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
  }

  it('autocomplétion : / ouvre la liste, filtre, Entrée complète, Échap ferme', async () => {
    await connecter()
    const champ = screen.getByLabelText('Message')

    fireEvent.change(champ, { target: { value: '/' } })
    expect(await screen.findByRole('listbox', { name: 'Commandes' })).toBeTruthy()
    expect(screen.getByRole('option', { name: /\/models/ })).toBeTruthy()

    fireEvent.change(champ, { target: { value: '/mod' } })
    await waitFor(() => expect(screen.queryByRole('option', { name: /\/memoire/ })).toBeNull())
    expect(screen.getByRole('option', { name: /\/models/ })).toBeTruthy()

    fireEvent.keyDown(champ, { key: 'Enter' })
    expect((champ as HTMLInputElement).value).toBe('/models ')

    // Échap sur menu déjà fermé (espace tapé) : ne touche à rien
    fireEvent.keyDown(champ, { key: 'Escape' })
    expect((champ as HTMLInputElement).value).toBe('/models ')
    await waitFor(() => expect(screen.queryByRole('listbox', { name: 'Commandes' })).toBeNull())
  })

  it('autocomplétion : Échap ferme le menu sans effacer la frappe', async () => {
    await connecter()
    const champ = screen.getByLabelText('Message')

    fireEvent.change(champ, { target: { value: '/mod' } })
    expect(await screen.findByRole('listbox', { name: 'Commandes' })).toBeTruthy()

    fireEvent.keyDown(champ, { key: 'Escape' })
    expect((champ as HTMLInputElement).value).toBe('/mod')
    await waitFor(() => expect(screen.queryByRole('listbox', { name: 'Commandes' })).toBeNull())
  })

  it('autocomplétion : les aliases sont suggérés (/summ → /compact)', async () => {
    await connecter()
    const champ = screen.getByLabelText('Message')

    fireEvent.change(champ, { target: { value: '/summ' } })

    expect(await screen.findByRole('option', { name: /\/compact/ })).toBeTruthy()
  })

  it('autocomplétion : la frappe réinitialise la position', async () => {
    await connecter()
    const champ = screen.getByLabelText('Message')

    fireEvent.change(champ, { target: { value: '/m' } })
    await screen.findByRole('listbox', { name: 'Commandes' })
    fireEvent.keyDown(champ, { key: 'ArrowDown' })
    fireEvent.change(champ, { target: { value: '/mo' } })

    const options = await screen.findAllByRole('option')
    expect(options[0]?.getAttribute('aria-selected')).toBe('true')
  })

  it('/compact et /summarize → Compacter, rien envoyé au pont', async () => {
    await connecter()
    await envoyerSlash('/compact')
    expect(app.Compacter).toHaveBeenCalledTimes(1)
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()

    await envoyerSlash('/summarize')
    expect(app.Compacter).toHaveBeenCalledTimes(2)
  })

  it('/nouvelle → NouvelleSession', async () => {
    await connecter()
    await envoyerSlash('/nouvelle')
    expect(app.NouvelleSession).toHaveBeenCalledTimes(1)
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
  })

  it('/sessions → liste des sessions dans la conversation', async () => {
    await connecter()
    vi.mocked(app.ListerSessions).mockResolvedValue([
      { id: 'a', titre: 'Titre Test', 'modifié': '2026-12-01' },
    ])
    await envoyerSlash('/sessions')

    expect(await screen.findByText(/Titre Test/)).toBeTruthy()
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
  })

  it('/sessions en panne → erreur visible, pas de rejet muet', async () => {
    vi.mocked(app.ListerSessions).mockRejectedValue(new Error('pont coupé'))
    await connecter()
    await envoyerSlash('/sessions')

    expect(await screen.findByText(/Sessions indisponibles/)).toBeTruthy()
  })

  it('/models → panneau Paramètres section API', async () => {
    await connecter()
    await envoyerSlash('/models')

    expect(await screen.findByRole('dialog', { name: 'Paramètres' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'API et Modèles' })).toBeTruthy()
  })

  it('/permission lecture → bouclier persisté ; /permission bad → erreur', async () => {
    await connecter()
    await envoyerSlash('/permission lecture')
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('permission', 'lecture'))

    await envoyerSlash('/permission root')
    expect(await screen.findByText(/Valeur invalide/)).toBeTruthy()
  })

  it('/permission sans argument → section Agent', async () => {
    await connecter()
    await envoyerSlash('/permission')

    expect(await screen.findByRole('dialog', { name: 'Paramètres' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Agent' })).toBeTruthy()
  })

  it('/chat et /agent → mode persisté', async () => {
    await connecter()
    await envoyerSlash('/chat')
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('mode_agent', 'chat'))

    await envoyerSlash('/agent')
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('mode_agent', 'agent'))
  })

  it('/web off → globe coupé et persisté ; /web → toggle', async () => {
    await connecter()
    await envoyerSlash('/web off')

    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('web_defaut', false))
    expect(screen.getByLabelText('Recherche web désactivée')).toBeTruthy()

    await envoyerSlash('/web')
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('web_defaut', true))
    await waitFor(() => expect(screen.queryByLabelText('Recherche web désactivée')).toBeNull())
  })

  it('/skills → section Compétences ; /credit → section Crédit', async () => {
    await connecter()
    await envoyerSlash('/skills')
    expect(await screen.findByRole('heading', { name: 'Compétences' })).toBeTruthy()

    await envoyerSlash('/credit')
    expect(await screen.findByRole('heading', { name: 'Crédit API' })).toBeTruthy()
  })

  it('menu avatar → Paramètres rouvre sur Apparence (pas la dernière section)', async () => {
    await connecter()
    await envoyerSlash('/credit')
    expect(await screen.findByRole('heading', { name: 'Crédit API' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Fermer le panneau' }))

    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))

    expect(await screen.findByRole('heading', { name: 'Apparence' })).toBeTruthy()
  })

  it('/theme sombre → thème appliqué et persisté', async () => {
    await connecter()
    await envoyerSlash('/theme sombre')

    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('theme', 'sombre'))
    expect(document.querySelector('.ecran-chat')?.getAttribute('data-theme')).toBe('sombre')
  })

  it('/contexte → Mémoire > Contexte ; /memoire → Mémoire > Mémoire', async () => {
    await connecter()
    await envoyerSlash('/contexte')
    expect(await screen.findByRole('dialog', { name: 'Mémoire' })).toBeTruthy()
    expect(screen.getByRole('tab', { name: 'Contexte' }).getAttribute('aria-selected')).toBe('true')
    // Lot 18-4 B : Mémoire en pleine page, on la ferme pour revenir
    // au chat avant le slash suivant.
    fireEvent.click(screen.getByRole('button', { name: 'Fermer le panneau' }))

    await envoyerSlash('/memoire')
    expect(await screen.findByRole('dialog', { name: 'Mémoire' })).toBeTruthy()
    expect(screen.getByRole('tab', { name: 'Mémoire' }).getAttribute('aria-selected')).toBe('true')
  })

  it('/memoriser texte → Memoriser ; sans texte → erreur', async () => {
    await connecter()
    await envoyerSlash('/memoriser retenir les chats')
    expect(app.Memoriser).toHaveBeenCalledWith('retenir les chats')

    await envoyerSlash('/memoriser')
    expect(await screen.findByText(/Texte manquant/)).toBeTruthy()
  })

  it('/oublier 2 → Oublier ; /oublier x → erreur', async () => {
    await connecter()
    await envoyerSlash('/oublier 2')
    expect(app.Oublier).toHaveBeenCalledWith('2')

    await envoyerSlash('/oublier x')
    await envoyerSlash('/oublier 0')
    await waitFor(() => expect(screen.getAllByText(/Numéro invalide/).length).toBe(2))
  })

  it('args excédentaires → erreur (permission, web, theme)', async () => {
    await connecter()
    await envoyerSlash('/permission lecture now')
    await envoyerSlash('/theme sombre clair')
    await waitFor(() => expect(screen.getAllByText(/Trop d’arguments/).length).toBe(2))
    expect(app.ParametresEcrire).not.toHaveBeenCalledWith('permission', 'lecture')
  })

  it('/help → panneau Aide listant les commandes', async () => {
    await connecter()
    await envoyerSlash('/help')

    expect(await screen.findByRole('dialog', { name: 'Aide' })).toBeTruthy()
    expect(screen.getByText('/models')).toBeTruthy()
    expect(screen.getByText('/permission [auto|lecture|ecriture]')).toBeTruthy()
  })

  it('/exit et /sortir → quitter ; rien envoyé au pont', async () => {
    await connecter()
    await envoyerSlash('/exit')
    expect(app.quitter).toHaveBeenCalledTimes(1)

    await envoyerSlash('/sortir')
    expect(app.quitter).toHaveBeenCalledTimes(2)
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
  })

  it('/exit hors WebView2 → erreur visible au lieu d’un crash', async () => {
    vi.mocked(app.quitter).mockImplementation(() => {
      throw new Error('Runtime Wails indisponible')
    })
    await connecter()
    await envoyerSlash('/exit')

    expect(await screen.findByText(/Runtime Wails indisponible/)).toBeTruthy()
  })

  it('/inconnu → erreur visible, rien envoyé', async () => {
    await connecter()
    await envoyerSlash('/pirate')

    expect(await screen.findByText(/Commande inconnue : \/pirate/)).toBeTruthy()
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
  })

  it('//test → envoyé littéralement comme /test', async () => {
    await connecter()
    await envoyerSlash('//test')

    expect(app.EnvoyerMessage).toHaveBeenCalledWith('/test')
  })
})

describe('garde-fous suppression + modale (M6-M8)', () => {
  async function ouvrirMemoire(): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    await waitFor(() => expect(app.ListerMemoire).toHaveBeenCalled())
    fireEvent.click(await screen.findByRole('tab', { name: 'Cette discussion' }))
    emettre('ok', { items: ['aimer les chats', 'parler français'] })
    await screen.findByText('aimer les chats')
    return document.querySelector('.panneau') as HTMLElement
  }

  it('Oublier en deux temps : confirmer envoie, Échap annule', async () => {
    const panneau = await ouvrirMemoire()

    fireEvent.click(within(panneau).getByRole('button', { name: 'Oublier 1' }))
    expect(app.Oublier).not.toHaveBeenCalled()
    expect(within(panneau).getByRole('button', { name: /Confirmer/ })).toBeTruthy()

    fireEvent.keyDown(within(panneau).getByRole('button', { name: /Confirmer/ }), {
      key: 'Escape',
    })
    expect(within(panneau).getByRole('button', { name: 'Oublier 1' })).toBeTruthy()
    expect(app.Oublier).not.toHaveBeenCalled()

    fireEvent.click(within(panneau).getByRole('button', { name: 'Oublier 2' }))
    fireEvent.click(within(panneau).getByRole('button', { name: /Confirmer/ }))
    expect(app.Oublier).toHaveBeenCalledWith('2')
  })

  it('volet suppression : compteur puis Supprimer / Annuler', async () => {
    vi.mocked(app.ListerSessions).mockResolvedValue([
      { id: 'sess_a', titre: 'Session A', 'modifié': '2026-12-02' },
    ])
    await connecter()
    await screen.findByText('Session A')

    fireEvent.click(screen.getByRole('button', { name: 'Supprimer Session A' }))
    expect(app.CompterMemos).toHaveBeenCalledWith('sess_a')
    expect(app.SupprimerSession).not.toHaveBeenCalled()

    emettre('ok', { session: 'sess_a', nombre: 2 })
    const volet = await screen.findByRole('dialog', { name: /Supprimer Session A/ })
    expect(volet.textContent).toContain('2 souvenirs')

    fireEvent.click(within(volet).getByRole('button', { name: 'Annuler' }))
    expect(app.SupprimerSession).not.toHaveBeenCalled()
    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: /Supprimer Session A/ })).toBeNull(),
    )
  })

  it('volet suppression : Supprimer envoie, active supprimée → nouvelle vierge', async () => {
    vi.mocked(app.ListerSessions).mockResolvedValue([
      { id: 'sess_a', titre: 'Session A', 'modifié': '2026-12-02' },
    ])
    await connecter()
    await screen.findByText('Session A')
    // la session restaurée au démarrage devient l'active (session_chargee)
    emettre('session_chargee', { titre: 'Session A', session: 'sess_a', messages: [] })

    fireEvent.click(screen.getByRole('button', { name: 'Supprimer Session A' }))
    emettre('ok', { session: 'sess_a', nombre: 1 })
    const volet = await screen.findByRole('dialog', { name: /Supprimer Session A/ })

    fireEvent.click(within(volet).getByRole('button', { name: /^Supprimer$/ }))
    expect(app.SupprimerSession).toHaveBeenCalledWith('sess_a')
    await waitFor(() => expect(app.NouvelleSession).toHaveBeenCalled())
  })

  it('paramètres en modale : overlay et Échap ferment, aside intact pour mémoire', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))

    const dialogue = await screen.findByRole('dialog', { name: 'Paramètres' })
    expect(dialogue.closest('.modale-carte')).toBeTruthy()

    fireEvent.keyDown(document.querySelector('.modale-overlay') as HTMLElement, {
      key: 'Escape',
    })
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Paramètres' })).toBeNull())

    // la modale ne touche pas à l'aside des autres panneaux
    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    const aside = await screen.findByRole('dialog', { name: 'Mémoire' })
    expect(aside.tagName).toBe('ASIDE')
  })
})

describe('correctifs revue mémoire-sessions (M3-M4, mineur-3)', () => {
  it('M3 : changer de session rafraîchit le panneau Mémoire ouvert', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    await waitFor(() => expect(app.ListerMemoire).toHaveBeenCalledTimes(1))
    const avant = vi.mocked(app.ListerMemoire).mock.calls.length

    emettre('session_chargee', { titre: 'Session B', session: 'sess_b', messages: [] })

    await waitFor(() => {
      expect(app.ListerMemoire).toHaveBeenCalled()
      expect(vi.mocked(app.ListerMemoire).mock.calls.length).toBeGreaterThan(avant)
    })
  })

  it('M4 : le focus de la modale est posé une fois, pas à chaque rendu', async () => {
    const focusEspion = vi.spyOn(HTMLElement.prototype, 'focus')
    try {
      await connecter()
      fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
      const entree = await screen.findByText('Paramètres')
      fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))
      await screen.findByRole('dialog', { name: 'Paramètres' })
      const appelsOuverture = focusEspion.mock.calls.length
      expect(appelsOuverture).toBeGreaterThan(0)

      // re-rendu (réponse pont quelconque) : pas de nouveau focus()
      emettre('ok', { competences: [] })
      await waitFor(() =>
        expect(app.ParametresEcrire).toHaveBeenCalledTimes(0),
      )
      expect(focusEspion.mock.calls.length).toBe(appelsOuverture)
    } finally {
      focusEspion.mockRestore()
    }
  })

  it('mineur-3 : Échap dans le volet suppression = Annuler', async () => {
    vi.mocked(app.ListerSessions).mockResolvedValue([
      { id: 'sess_a', titre: 'Session A', 'modifié': '2026-12-02' },
    ])
    await connecter()
    await screen.findByText('Session A')

    fireEvent.click(screen.getByRole('button', { name: 'Supprimer Session A' }))
    emettre('ok', { session: 'sess_a', nombre: 3 })
    const volet = await screen.findByRole('dialog', { name: /Supprimer Session A/ })

    fireEvent.keyDown(volet, { key: 'Escape' })
    expect(app.SupprimerSession).not.toHaveBeenCalled()
    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: /Supprimer Session A/ })).toBeNull(),
    )
  })
})

describe('correctifs revue (M3 surOK, m4 doc)', () => {
  it('M3 : nouvelle session rafraîchit aussi le panneau Mémoire ouvert', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    await waitFor(() => expect(app.ListerMemoire).toHaveBeenCalledTimes(1))
    // Lot 18-4 B : pleine page, on ferme pour la nouvelle session ;
    // le panneau reste monté et se rafraîchit quand même.
    fireEvent.click(screen.getByRole('button', { name: 'Fermer le panneau' }))

    fireEvent.click(screen.getByRole('button', { name: 'Nouvelle discussion' }))
    emettre('ok', { session: 'sess_nouvelle', titre: '' })

    // Rouverte, la Mémoire montre les données fraîches.
    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    await waitFor(() => expect(app.ListerMemoire).toHaveBeenCalledTimes(2))
  })
})

describe('halo de génération (aurore blanc + accent)', () => {
  it('le flux porte en-generation pendant le tour, plus après', async () => {
    await connecter()

    emettre('tour_debut')
    emettre('texte_delta', { texte: 'génération en cours' })

    const vivant = await screen.findByText(/génération en cours/)
    expect(vivant.closest('.flux')?.classList.contains('en-generation')).toBe(true)

    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })

    await waitFor(() => expect(document.querySelector('.flux.en-generation')).toBeNull())
  })
})

describe('browse (phase 2 : vrai navigateur)', () => {
  async function ouvrirSectionAgent(): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement
    fireEvent.click(within(panneau).getByRole('button', { name: 'Navigateur' }))
    return panneau
  }

  it('Navigateur : statut Browse non installé + piste installation', async () => {
    const panneau = await ouvrirSectionAgent()
    emettre('ok', { installe: false, relais: false, navigateurs: [] })

    await waitFor(() =>
      expect(panneau.textContent).toContain('Browse non installé'),
    )
    expect(panneau.textContent).toContain('browse pair')
  })
})

describe('partage téléphone (phase 2 : OpenTunnel)', () => {
  async function ouvrirSectionRemote(): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement
    fireEvent.click(within(panneau).getByRole('button', { name: 'Remote' }))
    return panneau
  }

  it('Remote : binaire absent → repli honnête, pas de bouton Partager actif', async () => {
    vi.mocked(app.StatutPartage).mockResolvedValue({ disponible: false, actif: false })
    const panneau = await ouvrirSectionRemote()

    await waitFor(() =>
      expect(panneau.textContent).toContain('opentunnel non détecté'),
    )
    // Pas de partage possible : ni bouton Partager, ni URL publique affichée.
    expect(within(panneau).queryByRole('button', { name: 'Partager' })).toBeNull()
    expect(panneau.textContent).not.toContain('URL publique')
  })

  it('Remote : Partager affiche URL + jeton, Arrêter coupe', async () => {
    vi.mocked(app.StatutPartage).mockResolvedValue({ disponible: true, actif: false })
    vi.mocked(app.Partager).mockResolvedValue({
      disponible: true, actif: true,
      url: 'https://abc.opentunnel.xyz', jeton: 'jeton-secret',
    })
    const panneau = await ouvrirSectionRemote()

    fireEvent.click(within(panneau).getByRole('button', { name: 'Partager' }))
    await waitFor(() =>
      expect(panneau.textContent).toContain('https://abc.opentunnel.xyz'),
    )
    expect(panneau.textContent).toContain('jeton-secret')

    vi.mocked(app.ArreterPartage).mockResolvedValue(undefined)
    fireEvent.click(within(panneau).getByRole('button', { name: /Arrêter/ }))
    await waitFor(() => expect(app.ArreterPartage).toHaveBeenCalledOnce())
  })
})

describe('dictée vocale (phase 2 : Hex)', () => {
  it('Dictee : micro insère la transcription, sans envoyer', async () => {
    vi.mocked(app.StatutDictee).mockResolvedValue({ disponible: true })
    vi.mocked(app.DicteeDemarrer).mockResolvedValue({})
    vi.mocked(app.DicteeArreter).mockResolvedValue({ texte: 'bonjour SAM' })
    await connecter()

    fireEvent.click(screen.getByRole('button', { name: /Dicter/ }))
    await waitFor(() => expect(app.DicteeDemarrer).toHaveBeenCalledOnce())

    fireEvent.click(screen.getByRole('button', { name: /Arrêter la dictée/ }))
    const champ = await screen.findByLabelText('Message')
    await waitFor(() => expect((champ as HTMLInputElement).value).toContain('bonjour SAM'))
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
  })

  it('Dictee : silence → retour au repos sans erreur', async () => {
    vi.mocked(app.StatutDictee).mockResolvedValue({ disponible: true })
    vi.mocked(app.DicteeDemarrer).mockResolvedValue({})
    vi.mocked(app.DicteeArreter).mockResolvedValue({ texte: '' })
    await connecter()

    fireEvent.click(screen.getByRole('button', { name: /Dicter/ }))
    await waitFor(() => expect(app.DicteeDemarrer).toHaveBeenCalledOnce())
    fireEvent.click(screen.getByRole('button', { name: /Arrêter la dictée/ }))
    await waitFor(() => expect(screen.getByRole('button', { name: /Dicter/ })).toBeTruthy())
  })

  it('Dictee : sans Hex, le micro mène à la page qui l’installe', async () => {
    await connecter()
    const micro = screen.getByRole('button', { name: /Dicter/ })
    expect(micro.title).toMatch(/Hex/)
    fireEvent.click(micro)
    expect(await screen.findByRole('button', { name: 'Télécharger Hex' })).toBeTruthy()
    expect(app.DicteeDemarrer).not.toHaveBeenCalled()
  })
})

describe('barre d’enregistrement (dictée style WhatsApp)', () => {
  async function lancerDictee(): Promise<void> {
    vi.mocked(app.StatutDictee).mockResolvedValue({ disponible: true })
    vi.mocked(app.DicteeDemarrer).mockResolvedValue({})
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Dicter/ }))
    await waitFor(() => expect(app.DicteeDemarrer).toHaveBeenCalledOnce())
  }

  it('enregistrement : barre visible (Stop + Annuler + chrono), champ masqué', async () => {
    vi.mocked(app.DicteeArreter).mockResolvedValue({ texte: '' })
    await lancerDictee()

    expect(screen.getByRole('button', { name: /Arrêter la dictée/ })).toBeTruthy()
    expect(screen.getByRole('button', { name: /Annuler la dictée/ })).toBeTruthy()
    expect(screen.getByText(/0:00/)).toBeTruthy()
    expect(screen.queryByLabelText('Message')).toBeNull()
  })

  it('Annuler : texte jeté, champ inchangé, aucun envoi', async () => {
    vi.mocked(app.DicteeArreter).mockResolvedValue({ texte: 'à jeter' })
    await lancerDictee()

    fireEvent.click(screen.getByRole('button', { name: /Annuler la dictée/ }))
    // DicteeArreter est quand même appelé (libère le micro Hex)…
    await waitFor(() => expect(app.DicteeArreter).toHaveBeenCalledOnce())
    // …mais le texte est jeté et on revient à la barre normale.
    expect(screen.getByRole('button', { name: /Dicter/ })).toBeTruthy()
    expect(screen.getByLabelText('Message')).toBeTruthy()
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
  })

  it('Stop : transcript inséré puis retour barre normale', async () => {
    vi.mocked(app.DicteeArreter).mockResolvedValue({ texte: 'note à moi-même' })
    await lancerDictee()

    fireEvent.click(screen.getByRole('button', { name: /Arrêter la dictée/ }))
    const champ = await screen.findByLabelText('Message')
    await waitFor(() => expect((champ as HTMLInputElement).value).toContain('note à moi-même'))
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
  })
})

describe('réglage audio (dicter vs vocal)', () => {
  async function ouvrirSectionAgent(): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement
    fireEvent.click(within(panneau).getByRole('button', { name: 'Voix' }))
    return panneau
  }

  it('Voix : champ Audio propose Dicter et Vocal, Vocal persiste', async () => {
    const panneau = await ouvrirSectionAgent()

    expect(within(panneau).getByText(/Audio/)).toBeTruthy()
    fireEvent.click(within(panneau).getByRole('tab', { name: 'Tu parles à SAM' }))
    fireEvent.click(within(panneau).getByRole('button', { name: 'Vocal' }))

    await waitFor(() =>
      expect(app.ParametresEcrire).toHaveBeenCalledWith('mode_audio', 'vocal'),
    )
  })
})

describe('vocal (mode_audio vocal : SAM transcrit)', () => {
  class FauxEnregistreur {
    static typesDemandes: string[] = []
    ondataavailable: ((e: { data: Blob }) => void) | null = null
    onstop: (() => void) | null = null
    state = 'inactive'
    constructor(
      _flux: unknown,
      options?: { mimeType?: string },
    ) {
      FauxEnregistreur.typesDemandes.push(options?.mimeType ?? '')
    }
    start() {
      this.state = 'recording'
    }
    stop() {
      this.state = 'inactive'
      this.ondataavailable?.({ data: new Blob(['vocal-bytes'], { type: 'audio/webm' }) })
      this.onstop?.()
    }
  }

  function simulerMicro(refus = false) {
    vi.stubGlobal(
      'MediaRecorder',
      Object.assign(FauxEnregistreur, {
        isTypeSupported: (mime: string) => mime.includes('webm'),
      }),
    )
    Object.defineProperty(window.navigator, 'mediaDevices', {
      value: {
        getUserMedia: refus
          ? vi.fn().mockRejectedValue(new Error('refusé'))
          : vi.fn().mockResolvedValue({ getTracks: () => [] }),
      },
      configurable: true,
    })
  }

  async function passerEnVocal(): Promise<void> {
    vi.mocked(app.StatutDictee).mockResolvedValue({ disponible: true })
    await connecter()
    emettre('ok', {
      parametres: { ...PARAMETRES_DEFAUT, mode_audio: 'vocal' },
      source: 'ecriture',
    })
    await waitFor(() => expect(app.StatutDictee).toHaveBeenCalled())
  }

  it('Vocal : Stop envoie l’audio, rien n’est inséré', async () => {
    simulerMicro()
    FauxEnregistreur.typesDemandes = []
    vi.mocked(app.EnvoyerVocal).mockResolvedValue({})
    await passerEnVocal()

    fireEvent.click(screen.getByRole('button', { name: /Dicter/ }))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Arrêter la dictée/ })).toBeTruthy(),
    )
    expect(FauxEnregistreur.typesDemandes.length).toBe(1)

    fireEvent.click(screen.getByRole('button', { name: /Arrêter la dictée/ }))
    await waitFor(() => expect(app.EnvoyerVocal).toHaveBeenCalledOnce())
    const appels = vi.mocked(app.EnvoyerVocal).mock.calls
    expect(appels).toHaveLength(1)
    const [b64, ext, duree] = (appels[0] ?? []) as [unknown, unknown, unknown]
    expect(typeof b64).toBe('string')
    expect(atob(b64 as string)).toBe('vocal-bytes')
    expect(ext).toBe('webm')
    expect(duree as number).toBeGreaterThanOrEqual(0)
    // Rien d'inséré dans la saisie, aucun envoi texte.
    expect((screen.getByLabelText('Message') as HTMLInputElement).value).toBe('')
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
    expect(app.DicteeDemarrer).not.toHaveBeenCalled()
    vi.unstubAllGlobals()
  })

  it('Vocal : Annuler ne rien envoie (ni Hex, ni tour)', async () => {
    simulerMicro()
    await passerEnVocal()

    fireEvent.click(screen.getByRole('button', { name: /Dicter/ }))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Annuler la dictée/ })).toBeTruthy(),
    )
    fireEvent.click(screen.getByRole('button', { name: /Annuler la dictée/ }))

    await waitFor(() => expect(screen.getByRole('button', { name: /Dicter/ })).toBeTruthy())
    expect(app.EnvoyerVocal).not.toHaveBeenCalled()
    expect(app.DicteeArreter).not.toHaveBeenCalled()
    vi.unstubAllGlobals()
  })

  it('Vocal : micro refusé → erreur visible, pas d’enregistrement', async () => {
    simulerMicro(true)
    await passerEnVocal()

    fireEvent.click(screen.getByRole('button', { name: /Dicter/ }))
    expect(await screen.findByText(/micro du navigateur refusé ou indisponible/)).toBeTruthy()
    expect(app.DicteeDemarrer).not.toHaveBeenCalled()
    expect(app.EnvoyerVocal).not.toHaveBeenCalled()
    vi.unstubAllGlobals()
  })
})

describe('paramètres plein écran', () => {
  async function ouvrirModale(): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))
    return document.querySelector('.modale-carte') as HTMLElement
  }

  it('modale plein écran : carte plein écran, X ferme', async () => {
    const panneau = await ouvrirModale()

    expect(panneau.classList.contains('plein-ecran')).toBe(true)
    // Les 11 sections sont listées (onglets : Agent allégé + Navigateur + Voix).
    for (const nom of [
      'Apparence',
      'Agent',
      'Navigateur',
      'Voix',
      'API et Modèles',
      'Compétences',
      'Crédit API',
      'Coffre',
      'FAQ',
      'Connecteurs',
      'Remote',
    ]) {
      expect(within(panneau).getByRole('button', { name: nom })).toBeTruthy()
    }
    expect(within(panneau).getByRole('heading', { name: 'Apparence' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Fermer le panneau' }))
    await waitFor(() => expect(document.querySelector('.modale-carte')).toBeNull())
  })
})

describe('sidebar : icône actualiser', () => {
  it('Actualiser délègue au binding applicatif', async () => {
    await connecter()

    fireEvent.click(screen.getByRole('button', { name: 'Actualiser l’application' }))

    expect(app.actualiser).toHaveBeenCalledOnce()
  })
})

describe('lot 19-31 : barre fine et tiroirs', () => {
  const tiroirs = () => [...document.querySelectorAll('.tiroir.ouvert')].map((t) => t.getAttribute('aria-label'))

  it('un menu à la fois ; Échap, clic dehors ou choix le ferment', async () => {
    await connecter()
    const bouton = (nom: string) => screen.getByRole('button', { name: nom })
    expect(tiroirs()).toEqual([])
    fireEvent.click(bouton('Parler à SAM'))
    expect(tiroirs()).toEqual(['Tes discussions'])
    fireEvent.click(bouton('Travail'))
    expect(tiroirs()).toEqual(['Mon travail'])
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(tiroirs()).toEqual([])
    fireEvent.click(bouton('Parler à SAM'))
    fireEvent.mouseDown(document.querySelector('main') as HTMLElement)
    expect(tiroirs()).toEqual([])
    fireEvent.click(bouton('Travail'))
    fireEvent.click(bouton('Mémoire'))
    expect(tiroirs()).toEqual([])
    expect(await screen.findByRole('dialog', { name: 'Mémoire' })).toBeTruthy()
  })

  it('« Travail » s’ouvre au survol, reste ouvert au clic, se ferme en partant', async () => {
    await connecter()
    const groupe = document.querySelector('.barre-groupe') as HTMLElement
    const souris = (type: string, bouge: boolean) =>
      fireEvent(groupe, Object.assign(new MouseEvent(type, { bubbles: bouge }), { pointerType: 'mouse' }))
    souris('pointerover', true)
    await waitFor(() => expect(tiroirs()).toEqual(['Mon travail']))
    fireEvent.click(screen.getByRole('button', { name: 'Travail' }), { detail: 1 })
    expect(tiroirs()).toEqual(['Mon travail'])
    souris('pointerout', true)
    expect(tiroirs()).toEqual(['Mon travail'])
    await waitFor(() => expect(tiroirs()).toEqual([]))
  })

  it('un tiroir fermé est inerte', async () => {
    await connecter()
    const tiroir = document.querySelector('.tiroir[aria-label="Mon travail"]') as HTMLElement
    expect(tiroir.hasAttribute('inert')).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Travail' }))
    expect(tiroir.hasAttribute('inert')).toBe(false)
  })

  it('accueil : retards d’abord, puis les heures ; ni fait, ni annulé, ni un autre jour', async () => {
    const d = new Date()
    const jour = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
    const rdv = (id: string, heure: string, plus = {}) => ({
      id, titre: `Rdv ${id}`, debut: `${jour}T${heure}`, occurrence: '', statut: 'a_venir',
      journee_entiere: false, en_retard: false, client: '', ...plus,
    })
    vi.mocked(app.AgendaOutil).mockResolvedValue({
      occurrences: [
        rdv('b', '15:00'), rdv('a', '09:30'), rdv('f', '10:00', { statut: 'fait' }),
        rdv('x', '10:00', { statut: 'annule' }), rdv('r', '08:00', { en_retard: true }),
        rdv('d', '10:00', { debut: '2020-01-01T10:00' }),
      ],
    })
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Accueil' }))
    const bloc = await screen.findByRole('region', { name: 'Ta journée' })
    await waitFor(() => expect(within(bloc).getAllByRole('listitem').map((li) => li.textContent))
      .toEqual(['En retard Rdv r', '09:30 Rdv a', '15:00 Rdv b']))
  })
})

describe('lot 19-39 : taille du texte du chat', () => {
  it('Ctrl + molette dans la discussion seulement ; Ctrl+0 revient à 100 %', async () => {
    localStorage.removeItem('marexgen:zoom-texte')
    await connecter()
    emettre('tour_debut')
    emettre('texte_delta', { texte: 'Texte à agrandir' })
    const bloc = await screen.findByText('Texte à agrandir')
    const taille = () => (document.querySelector('.ecran-chat') as HTMLElement).style.getPropertyValue('--zoom-texte')
    expect(taille()).toBe('1')
    expect(fireEvent.wheel(bloc, { deltaY: -100 })).toBe(true)
    expect(taille()).toBe('1')
    expect(fireEvent.wheel(bloc, { deltaY: -100, ctrlKey: true })).toBe(false)
    expect(taille()).toBe('1.1')
    expect(screen.getByText('Texte 110 %')).toBeTruthy()
    expect(localStorage.getItem('marexgen:zoom-texte')).toBe('110')
    fireEvent.wheel(document.querySelector('.colonne-gauche') as HTMLElement, { deltaY: -100, ctrlKey: true })
    expect(taille()).toBe('1.1')
    fireEvent.keyDown(window, { key: '0', ctrlKey: true })
    expect(taille()).toBe('1')
  })
})

describe('lot 19-37 : accueil en vitrine et liste des discussions', () => {
  const LARGEUR = window.innerWidth
  const clic = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
  const avecSessions = () => vi.mocked(app.ListerSessions).mockResolvedValue([
    { id: 's1', titre: 'Réseau agence', 'modifié': new Date().toISOString() },
    { id: 's2', titre: 'Devis onduleur', 'modifié': '2026-01-02T09:00:00Z' },
  ])
  beforeEach(() => {
    localStorage.removeItem('marexgen:discussions-repliees')
    localStorage.removeItem('marexgen:discussions-largeur')
  })
  afterEach(() => {
    window.innerWidth = LARGEUR
  })

  it('l’appli s’ouvre sur l’Accueil ; Reprendre ouvre la dernière discussion', async () => {
    avecSessions()
    vi.mocked(app.Authentifier).mockResolvedValue({ nom: 'auth_ok' })
    render(<App />)
    fireEvent.change(await screen.findByLabelText('Mot de passe'), { target: { value: 'bon' } })
    clic('Se connecter')
    const reprise = await screen.findByRole('region', { name: 'Dernière discussion' })
    expect(reprise.textContent).toContain('Réseau agence')
    expect(screen.queryByRole('textbox', { name: 'Message' })).toBeNull()
    clic('Reprendre')
    expect(app.OuvrirSession).toHaveBeenCalledWith('s1')
    expect(screen.getByRole('textbox', { name: 'Message' })).toBeTruthy()
  })

  it('l’Accueil ne ferme pas la discussion et dit ce que fait SAM', async () => {
    await connecter()
    emettre('tour_debut')
    emettre('texte_delta', { texte: 'Je commence' })
    clic('Accueil')
    expect(await screen.findByText('SAM y travaille')).toBeTruthy()
    vi.mocked(app.OuvrirSession).mockClear()
    vi.mocked(app.NouvelleSession).mockClear()
    clic('Reprendre')
    expect(await screen.findByText('Je commence')).toBeTruthy()
    expect(app.OuvrirSession).not.toHaveBeenCalled()
    expect(app.NouvelleSession).not.toHaveBeenCalled()
  })

  it('un avis se voit sur l’Accueil ou dans le chat, jamais deux fois', async () => {
    await connecter()
    act(() => ecouteurs.get('rappels:du')?.({
      rappels: [{ id: 'd1', quand: '2026-12-22T15:00:00+00:00', texte: 'Appeler exemple' }],
    }))
    expect(screen.getAllByText('Appeler exemple')).toHaveLength(1)
    clic('Accueil')
    expect(screen.getAllByText('Appeler exemple')).toHaveLength(1)
    expect(document.querySelector('.page-accueil')?.textContent).toContain('Appeler exemple')
  })

  it('lot 19-40 : Retour à l’Accueil, aussi au clavier et à la souris', async () => {
    await connecter()
    clic('Accueil')
    expect(screen.queryByRole('button', { name: /^Retour/ })).toBeNull()
    clic(/^(Ajouter un rendez-vous|Ouvrir l’agenda)$/)
    await screen.findByRole('dialog', { name: 'Agenda' })
    fireEvent.click(screen.getByRole('tab', { name: 'Tâches' })) // même page : pas une étape de plus
    clic('Retour à l’Accueil')
    expect(document.querySelector('.page-accueil')).toBeTruthy()
    expect(screen.queryByRole('button', { name: /^Retour/ })).toBeNull()

    clic('Demander à SAM')
    expect(screen.getByRole('textbox', { name: 'Message' })).toBeTruthy()
    fireEvent.keyDown(window, { key: 'ArrowLeft', altKey: true })
    expect(document.querySelector('.page-accueil')).toBeTruthy()

    clic('Mémoire')
    clic('Agenda')
    clic('Retour à la Mémoire')
    await screen.findByRole('dialog', { name: 'Mémoire' })
    fireEvent.mouseUp(window, { button: 3 })
    expect(document.querySelector('.page-accueil')).toBeTruthy()

    clic('Parler à SAM')
    clic('Nouvelle discussion') // choisi dans la barre : un nouveau départ
    expect(screen.queryByRole('button', { name: /^Retour/ })).toBeNull()
  })

  it('lot 19-40 : l’état du PC, les problèmes d’abord', async () => {
    const section = (cle: string, nom: string, niveau: string) => ({ cle, nom, niveau, phrase: `phrase ${cle}`, present: true })
    vi.mocked(app.MonPCEtat).mockResolvedValue({
      niveau: 'rouge', phrase: '', sections: [
        section('maj', 'Windows', 'vert'), section('place', 'Place', 'orange'),
        section('batterie', 'Batterie', 'rouge'), section('reseau', 'Réseau', 'inconnu'), section('disque', 'Disque', 'vert'),
      ],
    } as never)
    await connecter()
    clic('Accueil')
    expect(await screen.findByRole('heading', { name: 'Ton PC a besoin de toi' })).toBeTruthy()
    expect(document.querySelector('.bulle-etat')?.getAttribute('class')).toContain('rouge')
    expect([...document.querySelectorAll('.vitrine-etat li strong')].map((x) => x.textContent))
      .toEqual(['Batterie', 'Place', 'Windows'])
  })

  it('Créer ouvre Documents', async () => {
    vi.mocked(app.DocumentsOutil).mockResolvedValue({ erreur: 'indisponible' })
    await connecter()
    clic('Accueil')
    clic('Devis')
    expect(screen.getByRole('button', { name: 'Documents' }).className).toContain('actif')
    await waitFor(() => expect(app.DocumentsOutil).toHaveBeenCalledWith('formulaire', { type: 'devis' }))
  })

  it('fenêtre large : liste à côté du chat, recherche, largeur, repli gardé', async () => {
    window.innerWidth = 1400
    avecSessions()
    await connecter()
    const colonne = screen.getByRole('complementary', { name: 'Tes discussions' })
    await within(colonne).findByRole('button', { name: 'Réseau agence' })
    fireEvent.change(within(colonne).getByLabelText('Chercher une discussion'), { target: { value: 'RESEAU' } })
    expect(within(colonne).queryByRole('button', { name: 'Devis onduleur' })).toBeNull()
    expect(within(colonne).getByRole('button', { name: 'Réseau agence' })).toBeTruthy()

    const poignee = within(colonne).getByRole('separator', { name: 'Largeur de la liste' })
    fireEvent.mouseDown(poignee, { button: 0, clientX: 300 })
    fireEvent.mouseMove(window, { clientX: 900 })
    fireEvent.mouseUp(window)
    expect(poignee.getAttribute('aria-valuenow')).toBe('420')
    fireEvent.doubleClick(poignee)
    expect(poignee.getAttribute('aria-valuenow')).toBe('260')

    clic('Replier la liste')
    expect(screen.queryByRole('complementary', { name: 'Tes discussions' })).toBeNull()
    expect(localStorage.getItem('marexgen:discussions-repliees')).toBe('1')
    clic('Parler à SAM')
    expect(screen.getByRole('complementary', { name: 'Tes discussions' })).toBeTruthy()

    clic('Accueil')
    expect(screen.queryByRole('complementary', { name: 'Tes discussions' })).toBeNull()
    clic('Parler à SAM')
    expect(screen.getByRole('textbox', { name: 'Message' })).toBeTruthy()
    expect(screen.getByRole('complementary', { name: 'Tes discussions' })).toBeTruthy()

    window.innerWidth = 1000
    fireEvent(window, new Event('resize'))
    expect(screen.queryByRole('complementary', { name: 'Tes discussions' })).toBeNull()
    clic('Parler à SAM')
    expect(document.querySelector('.tiroir.ouvert')?.getAttribute('aria-label')).toBe('Tes discussions')
  })

  it('supprimer depuis l’Accueil : la question se voit', async () => {
    avecSessions()
    await connecter()
    clic('Accueil')
    clic('Parler à SAM')
    fireEvent.click(await screen.findByRole('button', { name: 'Supprimer Devis onduleur' }))
    expect(app.CompterMemos).toHaveBeenCalledWith('s2')
    expect(document.querySelector('.page-accueil')).toBeNull()
  })
})

describe('paramètres : bouton Retour (historique des sections)', () => {
  async function ouvrirAccueil(): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))
    return document.querySelector('.modale-carte') as HTMLElement
  }

  it('Retour masqué au départ, remonte l’historique puis disparaît', async () => {
    const panneau = await ouvrirAccueil()

    // Ouverture sur Apparence, sans historique : pas de Retour.
    expect(within(panneau).getByRole('heading', { name: 'Apparence' })).toBeTruthy()
    expect(within(panneau).queryByRole('button', { name: /Retour/ })).toBeNull()

    fireEvent.click(within(panneau).getByRole('button', { name: 'Agent' }))
    await waitFor(() =>
      expect(within(panneau).getByRole('heading', { name: 'Agent' })).toBeTruthy(),
    )
    fireEvent.click(within(panneau).getByRole('button', { name: 'Remote' }))
    await waitFor(() =>
      expect(within(panneau).getByRole('heading', { name: 'Remote' })).toBeTruthy(),
    )

    fireEvent.click(within(panneau).getByRole('button', { name: /Retour/ }))
    await waitFor(() =>
      expect(within(panneau).getByRole('heading', { name: 'Agent' })).toBeTruthy(),
    )

    fireEvent.click(within(panneau).getByRole('button', { name: /Retour/ }))
    await waitFor(() =>
      expect(within(panneau).getByRole('heading', { name: 'Apparence' })).toBeTruthy(),
    )
    // Historique épuisé : Retour redisparaît.
    expect(within(panneau).queryByRole('button', { name: /Retour/ })).toBeNull()
  })
})

describe('reprise de session après actualisation', () => {
  it('ouvrir une session la mémorise (reste sur la page au rechargement)', async () => {
    const liste: SessionInfo[] = [
      { id: 's1', titre: 'Première session', 'modifié': '2026-12-01T10:00:00Z' },
    ]
    vi.mocked(app.ListerSessions).mockResolvedValue(liste)
    await connecter()

    fireEvent.click(screen.getByRole('button', { name: 'Première session' }))
    await waitFor(() => expect(app.OuvrirSession).toHaveBeenCalledWith('s1'))
    expect(localStorage.getItem('marexgen:session_active')).toBe('s1')
  })

  it('le pont qui annonce une session (new_session) : vide, pas mémorisée ; mémorisée à la première réponse', async () => {
    await connecter()

    emettre('ok', { session: 'sess_nouvelle' })
    await waitFor(() =>
      expect(localStorage.getItem('marexgen:session_active')).toBeNull(),
    )
    emettre('tour_fin', { session: 'sess_nouvelle' })
    await waitFor(() => expect(localStorage.getItem('marexgen:session_active')).toBe('sess_nouvelle'))
  })

  it('login frais : la session mémorisée n’est pas rouverte (accueil)', async () => {
    localStorage.setItem('marexgen:session_active', 's9')
    vi.mocked(app.ListerSessions).mockResolvedValue([])
    await connecter()

    // connecter() attend déjà la fin du montage (ParametresLire) : si
    // l'auto-ouverture existait encore, OuvrirSession serait déjà appelé.
    expect(app.OuvrirSession).not.toHaveBeenCalled()
  })

  it('reprise (marque + Go vivant) : la session mémorisée est rouverte', async () => {
    localStorage.setItem('marexgen:connecte', '1')
    localStorage.setItem('marexgen:session_active', 's9')
    vi.mocked(app.SessionRetenue).mockResolvedValue(true)
    vi.mocked(app.ListerSessions).mockResolvedValue([])

    render(<App />)

    await waitFor(() => expect(app.OuvrirSession).toHaveBeenCalledWith('s9'))
  })
})

describe('colonnes redimensionnables (panneau)', () => {
  it('panneau latéral : glisser élargit vers la gauche et persiste', async () => {
    await connecter()
    // Lot 18-4 B : Mémoire pleine page en fenêtre complète ; le volet
    // redimensionnable, c'est le mode compact.
    ecouteurs.get('fenetre:mode')!({ mode: 'compact', opacite: 100 })
    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    const panneau = await screen.findByRole('dialog', { name: 'Mémoire' })

    const poignee = within(panneau).getByRole('separator', { name: /panneau/i })
    fireEvent.mouseDown(poignee, { clientX: 900 })
    fireEvent.mouseMove(window, { clientX: 800 })
    fireEvent.mouseUp(window)

    expect((panneau as HTMLElement).style.width).toBe('440px')
    expect(localStorage.getItem('marexgen:panneau-largeur')).toBe('440')
  })
})

describe('paramètres réorganisés (Agent allégé + Navigateur + Voix)', () => {
  async function ouvrirSection(section: string): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement
    fireEvent.click(within(panneau).getByRole('button', { name: section }))
    return panneau
  }

  it('11 sections listées avec Navigateur et Dictée vocale', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement

    for (const nom of [
      'Apparence', 'Agent', 'Navigateur', 'Voix', 'API et Modèles',
      'Compétences', 'Crédit API', 'Coffre', 'FAQ', 'Connecteurs', 'Remote',
    ]) {
      expect(within(panneau).getByRole('button', { name: nom })).toBeTruthy()
    }
  })

  it('Agent allégé : mode, permission, prompt — sans navigateur ni dictée', async () => {
    const panneau = await ouvrirSection('Agent')

    expect(within(panneau).getByRole('heading', { name: 'Agent' })).toBeTruthy()
    expect(within(panneau).getByRole('button', { name: 'Chat' })).toBeTruthy()
    expect(within(panneau).getByRole('button', { name: 'Plan' })).toBeTruthy()
    expect(within(panneau).getByRole('button', { name: /Prompt compact/ })).toBeTruthy()
    expect(within(panneau).queryByRole('button', { name: /Chrome/ })).toBeNull()
    expect(within(panneau).queryByText(/Browse/)).toBeNull()
    expect(within(panneau).queryByText(/Hex/)).toBeNull()
    expect(within(panneau).queryByRole('button', { name: 'Vocal' })).toBeNull()
    expect(within(panneau).queryByText(/Recherche web par défaut/)).toBeNull()
  })

  it('Navigateur regroupe recherche web, choix et Browse', async () => {
    const panneau = await ouvrirSection('Navigateur')

    expect(within(panneau).getByRole('heading', { name: 'Navigateur' })).toBeTruthy()
    expect(within(panneau).getByRole('button', { name: /Recherche web par défaut/ })).toBeTruthy()
    emettre('ok', { navigateurs: ['chromium', 'chrome'] })
    await waitFor(() =>
      expect(within(panneau).getByRole('button', { name: /Chrome/ })).toBeTruthy(),
    )
    emettre('ok', { installe: false, relais: false, navigateurs: [] })
    await waitFor(() =>
      expect(within(panneau).getByText(/Browse non installé/)).toBeTruthy(),
    )
  })

  it('Dictée vocale regroupe Hex et Audio', async () => {
    const panneau = await ouvrirSection('Voix')

    expect(within(panneau).getByRole('heading', { name: 'Voix' })).toBeTruthy()
    emettre('ok', { installe: false, relais: false, navigateurs: [] })
    expect(app.StatutDictee).toHaveBeenCalled()
    fireEvent.click(within(panneau).getByRole('tab', { name: 'Tu parles à SAM' }))
    fireEvent.click(within(panneau).getByRole('button', { name: 'Vocal' }))
    await waitFor(() =>
      expect(app.ParametresEcrire).toHaveBeenCalledWith('mode_audio', 'vocal'),
    )
  })
})

describe('garde-fou réorganisation : aucun réglage perdu', () => {
  it('chaque clé de parametres_defaut a son contrôle visible dans la bonne section', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement
    const aller = (nom: string) =>
      fireEvent.click(within(panneau).getByRole('button', { name: nom }))

    // theme, palette
    aller('Apparence')
    expect(within(panneau).getByRole('button', { name: 'Sombre' })).toBeTruthy()
    expect(within(panneau).getByRole('button', { name: 'Violet' })).toBeTruthy()

    // mode_agent, permission, prompt_compact
    aller('Agent')
    expect(within(panneau).getByRole('button', { name: 'Chat' })).toBeTruthy()
    expect(within(panneau).getByRole('button', { name: 'Plan' })).toBeTruthy()
    expect(within(panneau).getByRole('button', { name: /Prompt compact/ })).toBeTruthy()

    // web_defaut, navigateur
    aller('Navigateur')
    expect(within(panneau).getByRole('button', { name: /Recherche web par défaut/ })).toBeTruthy()
    emettre('ok', { navigateurs: ['chromium', 'chrome'] })
    await waitFor(() =>
      expect(within(panneau).getByRole('button', { name: /Chrome/ })).toBeTruthy(),
    )

    // mode_audio
    aller('Voix')
    fireEvent.click(within(panneau).getByRole('tab', { name: 'Tu parles à SAM' }))
    expect(within(panneau).getByRole('button', { name: 'Vocal' })).toBeTruthy()
    expect(within(panneau).getByRole('button', { name: 'Dicter' })).toBeTruthy()

    // samagent (les modèles des alias)
    aller('API et Modèles')
    emettre('ok', { modeles: [
      { label: 'a-mini', fournisseur: 'Faux', prioritaire: true },
      { label: 'b-midi', fournisseur: 'Faux', prioritaire: false },
    ] })
    await waitFor(() =>
      expect(within(panneau).getByLabelText('Principal de Samagent nano, Mode Chat')).toBeTruthy(),
    )

    // skills_actifs
    aller('Compétences')
    emettre('ok', { competences: [{ nom: 'code-review', description: 'Revue' }] })
    await waitFor(() =>
      expect(within(panneau).getByRole('button', { name: /Activer code-review/ })).toBeTruthy(),
    )
  })
})

describe('modes de fenêtre (lots 7/7b)', () => {
  const mode = (m: string, opacite = 100) => {
    const cb = ecouteurs.get('fenetre:mode')
    expect(cb).toBeTruthy()
    cb!({ mode: m, opacite })
  }

  it('compact : classe posée, Chat non démonté, toute la conversation visible, boutons', async () => {
    await connecter()
    const racine = document.querySelector('.ecran-chat')!
    expect(racine.classList.contains('compact')).toBe(false)
    fireEvent.click(screen.getByRole('button', { name: 'Mode compact' }))
    expect(app.BasculerCompact).toHaveBeenCalledWith(true)

    emettre('tour_debut', {})
    emettre('texte_delta', { texte: 'Premier message' })
    emettre('tour_fin', {})
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: 'Second message' })

    mode('compact')
    await waitFor(() => expect(racine.classList.contains('compact')).toBe(true))
    expect(document.querySelector('.ecran-chat')).toBe(racine)
    // Plus aucune règle ne cache les anciens messages.
    expect(screen.getByText(/Premier message/)).toBeTruthy()
    expect(await screen.findByText(/Second message/)).toBeTruthy()

    const barre = within(document.querySelector('.barre-compacte') as HTMLElement)
    const arreter = barre.getByRole('button', { name: 'Arrêter' }) as HTMLButtonElement
    await waitFor(() => expect(arreter.disabled).toBe(false))
    fireEvent.click(arreter)
    expect(app.Arreter).toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Agrandir' }))
    expect(app.BasculerCompact).toHaveBeenCalledWith(false)
    fireEvent.click(screen.getByRole('button', { name: 'Réduire' }))
    expect(app.CacherFenetre).toHaveBeenCalledTimes(1)

    mode('complet')
    await waitFor(() => expect(racine.classList.contains('compact')).toBe(false))
    expect(document.querySelector('.ecran-chat')).toBe(racine)
  })

  it('zoom borné 70–160 % et mémorisé', async () => {
    localStorage.removeItem('marexgen:zoom-compact')
    await connecter()
    mode('compact')
    const plus = await screen.findByRole('button', { name: 'Agrandir le texte' })
    const moins = screen.getByRole('button', { name: 'Réduire le texte' })
    for (let i = 0; i < 10; i++) fireEvent.click(plus)
    await waitFor(() => expect(screen.getByLabelText('Zoom').textContent).toBe('160%'))
    expect((plus as HTMLButtonElement).disabled).toBe(true)
    expect(localStorage.getItem('marexgen:zoom-compact')).toBe('160')
    for (let i = 0; i < 12; i++) fireEvent.click(moins)
    await waitFor(() => expect(screen.getByLabelText('Zoom').textContent).toBe('70%'))
    const racine = document.querySelector('.ecran-chat') as HTMLElement
    expect(racine.style.getPropertyValue('--zoom-compact')).toBe('0.7')
  })

  it('jauge d’opacité → DefinirOpacite', async () => {
    await connecter()
    mode('compact', 80)
    const jauge = (await screen.findByLabelText('Opacité')) as HTMLInputElement
    expect(jauge.value).toBe('80')
    fireEvent.change(jauge, { target: { value: '45' } })
    expect(app.DefinirOpacite).toHaveBeenCalledWith(45)
  })

  it('mini : barre avec compteur, clic → compact', async () => {
    await connecter()
    mode('mini')
    const barre = await screen.findByRole('button', { name: 'Ouvrir MarexGen' })
    emettre('tour_debut', {})
    emettre('tour_fin', {})
    emettre('autorisation_demandee', { code: 'x' })
    await waitFor(() => expect(screen.getByLabelText('2 notification(s)')).toBeTruthy())
    expect(screen.getByText('Attend ton accord')).toBeTruthy()
    fireEvent.click(barre)
    expect(app.DefinirMode).toHaveBeenCalledWith('compact')
    mode('compact')
    await waitFor(() => expect(document.querySelector('.ecran-chat.compact')).toBeTruthy())
    mode('mini')
    await screen.findByRole('button', { name: 'Ouvrir MarexGen' })
    expect(screen.queryByLabelText(/notification\(s\)/)).toBeNull()
  })

  it('le frontend ne passe jamais seul en mini (décision Go, inactivite.go)', async () => {
    await connecter()
    act(() => mode('compact'))
    await waitFor(() => expect(document.querySelector('.ecran-chat.compact')).toBeTruthy())
    vi.useFakeTimers()
    try {
      act(() => {
        window.dispatchEvent(new Event('blur'))
        document.documentElement.dispatchEvent(new MouseEvent('mouseleave'))
      })
      act(() => vi.advanceTimersByTime(60_000))
      expect(app.DefinirMode).not.toHaveBeenCalledWith('mini')
    } finally {
      vi.useRealTimers()
    }
  })
})


describe('lot 9 : tâches et résumé du matin', () => {
  it('résumé du matin rejoué : la ligne courte, pas le message interne', async () => {
    await connecter()
    emettre('session_chargee', {
      titre: 'Résumé du matin — 22/12/2026',
      messages: [
        { role: 'user', content: 'RÉSUMÉ DU MATIN — 22/12/2026 23:37.\nFais mon résumé du matin…' },
        { role: 'assistant', content: 'Voici ton résumé.' },
      ],
    })
    const blocs = await waitFor(() => {
      const trouves = Array.from(document.querySelectorAll('.flux .bloc-message, .flux .bulle-utilisateur'))
      expect(trouves.length).toBe(2)
      return trouves
    })
    expect(blocs.map((b) => b.textContent)).toEqual(['Résumé du matin', 'Voici ton résumé.'])
  })

  it('une tâche proposée par SAM n’est ajoutée qu’au clic, et peut être ignorée', async () => {
    await connecter()
    await waitFor(() => expect(app.ListerTaches).toHaveBeenCalled()) // chargée au montage

    emettre('tour_debut')
    emettre('texte_delta', { texte: 'Je vois un devis en cours.\nTÂCHE PROPOSÉE : Relancer Sotaserv\n' })
    emettre('texte_delta', { texte: 'TÂCHE PROPOSÉE : Envoyer la fiche' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })

    const bandeaux = await screen.findAllByText(/SAM propose une tâche/)
    expect(bandeaux).toHaveLength(2)
    expect(app.AjouterTache).not.toHaveBeenCalled()
    fireEvent.click(screen.getAllByRole('button', { name: 'Ajouter aux tâches' })[0] as HTMLElement)
    expect(app.AjouterTache).toHaveBeenCalledWith('Relancer Sotaserv')
    fireEvent.click(screen.getByRole('button', { name: 'Ignorer' }))
    expect(screen.queryByText(/SAM propose une tâche/)).toBeNull()
    expect(app.AjouterTache).toHaveBeenCalledTimes(1)
  })

  it('pas de proposition pour une tâche déjà ouverte', async () => {
    await connecter()
    act(() => emettre('ok', { taches: [{ id: 't1', texte: 'Relancer Sotaserv', fait: false }] }))
    emettre('tour_debut')
    emettre('texte_delta', { texte: 'TÂCHE PROPOSÉE : relancer sotaserv' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    // Lot 11c : ligne masquée à l'affichage, pas de bandeau (déjà ouverte).
    await waitFor(() => expect(document.querySelector('.actions-reponse')).not.toBeNull())
    expect(screen.queryByText(/TÂCHE PROPOSÉE/)).toBeNull()
    expect(screen.queryByText(/SAM propose une tâche/)).toBeNull()
  })

  it('Agenda > Tâches : liste, cocher, ajouter, supprimer en deux temps, résumé', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Agenda' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Tâches' }))
    const panneau = await screen.findByRole('dialog', { name: 'Agenda' })
    await waitFor(() => expect(app.ListerTaches).toHaveBeenCalledTimes(2))
    act(() =>
      emettre('ok', {
        taches: [
          { id: 'a', texte: 'Fiche Mediatec', fait: false },
          { id: 'b', texte: 'Café', fait: true },
        ],
      }),
    )
    expect(await within(panneau).findByText('1 à faire')).toBeTruthy()
    fireEvent.click(within(panneau).getByRole('checkbox', { name: 'Marquer comme fait : Fiche Mediatec' }))
    expect(app.BasculerTache).toHaveBeenCalledWith('a')

    fireEvent.click(within(panneau).getByRole('button', { name: 'Supprimer : Café' }))
    expect(app.SupprimerTache).not.toHaveBeenCalled()
    fireEvent.click(within(panneau).getByRole('button', { name: 'Confirmer la suppression : Café' }))
    expect(app.SupprimerTache).toHaveBeenCalledWith('b')

    fireEvent.change(within(panneau).getByLabelText('Nouvelle tâche'), { target: { value: '  Appeler Awa ' } })
    fireEvent.click(within(panneau).getByRole('button', { name: 'Ajouter' }))
    expect(app.AjouterTache).toHaveBeenCalledWith('Appeler Awa')

    const caseResume = within(panneau).getByRole('checkbox', { name: /Résumé du matin chaque jour/ })
    expect((caseResume as HTMLInputElement).checked).toBe(true)
    fireEvent.click(caseResume)
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('resume_matin', false))
    fireEvent.click(within(panneau).getByRole('button', { name: 'Faire le résumé maintenant' }))
    expect(app.LancerResumeMatin).toHaveBeenCalledTimes(1)
  })

  it('le résumé du matin (lancé par le pont) est annoncé dans la conversation', async () => {
    await connecter()
    emettre('tour_debut', { resume_matin: true })
    emettre('texte_delta', { texte: 'Bonjour, 2 tâches aujourd’hui.' })
    emettre('tour_fin', { resume_matin: true, meta: { repondu: true, code_execute: false, temps: 2 } })
    expect(await screen.findByText('Résumé du matin')).toBeTruthy()
    expect(await screen.findByText(/2 tâches aujourd’hui/)).toBeTruthy()
  })
})


describe('lot 10 : glisser-déposer, fichiers joints et presse-papiers', () => {
  let deposer: ((chemins: string[]) => void) | null = null
  beforeEach(() => {
    deposer = null
    vi.mocked(surDepotFichiers).mockImplementation((cb: (chemins: string[]) => void) => {
      deposer = cb
      return () => undefined
    })
  })

  function envoyerTexte(texte: string) {
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: texte } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
  }

  const coller = (fichiers: File[], texte = '', cible: Element = screen.getByLabelText('Message')) =>
    fireEvent.paste(cible, { clipboardData: { files: fichiers, getData: () => texte } })

  it('Ctrl+V : image copiée jointe ; texte ou autre champ laissés tranquilles', async () => {
    vi.mocked(app.JoindreContenu).mockResolvedValue({ nom: 'image.png', chemin: 'C:\\d\\joint-1-image.png', taille: 2048 })
    await connecter()
    const image = new File(['abc'], 'image.png', { type: 'image/png' })
    expect(coller([image], 'texte de Word')).toBe(true)
    expect(coller([])).toBe(true)
    expect(app.JoindreContenu).not.toHaveBeenCalled()
    expect(coller([image])).toBe(false)
    expect(await screen.findByText(/image\.png · 2 Ko/)).toBeTruthy()
    expect(app.JoindreContenu).toHaveBeenCalledWith('image.png', 'YWJj')
  })

  it('fichier lâché → décrit par Go, joint, envoyé par CHEMIN puis retiré de la barre', async () => {
    vi.mocked(app.DecrireFichiers).mockResolvedValue([
      { nom: 'devis été.pdf', chemin: 'C:\\Users\\SAV MEDIATEC\\devis été.pdf', taille: 2048 },
      { nom: 'absent.txt', taille: 0, erreur: 'introuvable' },
    ])
    await connecter()
    expect(deposer).not.toBeNull()
    act(() => deposer?.(['C:\\Users\\SAV MEDIATEC\\devis été.pdf', 'C:\\absent.txt']))
    expect(await screen.findByText(/devis été\.pdf · 2 Ko/)).toBeTruthy()
    expect(screen.getByText('« absent.txt » : introuvable')).toBeTruthy()
    expect(app.DecrireFichiers).toHaveBeenCalledWith(['C:\\Users\\SAV MEDIATEC\\devis été.pdf', 'C:\\absent.txt'])

    envoyerTexte('Résume ce devis')
    const envoye = vi.mocked(app.EnvoyerMessage).mock.calls.at(-1)?.[0] ?? ''
    expect(envoye.startsWith('Résume ce devis\n\n[Fichiers joints')).toBe(true)
    expect(envoye).toContain('- "C:\\Users\\SAV MEDIATEC\\devis été.pdf"')
    await waitFor(() => expect(screen.queryByText(/devis été\.pdf · 2 Ko/)).toBeNull())
  })

  it('un dépôt pendant l’écran de connexion est ignoré', async () => {
    vi.mocked(app.Authentifier).mockResolvedValue({ nom: 'auth_ok' })
    render(<App />)
    await screen.findByLabelText('Mot de passe')
    act(() => deposer?.(['C:\\x.txt']))
    fireEvent.change(screen.getByLabelText('Mot de passe'), { target: { value: 'bon' } })
    fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    await screen.findByText('Parler à SAM')
  fireEvent.click(screen.getByRole('button', { name: 'Demander à SAM' })) // de l’Accueil au chat
    await waitFor(() => expect(ecouteurs.has('pont:erreur')).toBe(true))
    expect(app.DecrireFichiers).not.toHaveBeenCalled()
  })

  it('menu « + » → Ajouter des fichiers… passe par le sélecteur Windows (chemins complets)', async () => {
    vi.mocked(app.ChoisirFichiers).mockResolvedValue([{ nom: 'notes.md', chemin: 'D:\\notes.md', taille: 10 }])
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    fireEvent.click(screen.getByText('Importer des fichiers'))
    expect(await screen.findByText(/notes\.md · 10 o/)).toBeTruthy()
    expect(app.ChoisirFichiers).toHaveBeenCalledTimes(1)
  })

  it('presse-papiers texte : consigne préremplie, bloc délimité envoyé, retours à la ligne gardés', async () => {
    vi.mocked(app.LirePressePapiers).mockResolvedValue({ genre: 'texte', texte: 'Traceback:\n  KeyError: x' })
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    fireEvent.click(screen.getByText('Presse-papiers'))
    fireEvent.click(screen.getByText('Expliquer cette erreur'))
    expect(await screen.findByText(/Texte copié · 2 ligne\(s\)/)).toBeTruthy()
    const champ = screen.getByLabelText('Message') as HTMLInputElement
    expect(champ.value).toBe('Explique cette erreur et dis-moi comment la corriger.')
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    expect(app.EnvoyerMessage).toHaveBeenCalledWith(
      'Explique cette erreur et dis-moi comment la corriger.\n\n--- texte copié ---\nTraceback:\n  KeyError: x\n--- fin du texte copié ---',
    )
    await waitFor(() => expect(screen.queryByText(/Texte copié ·/)).toBeNull())
  })

  it('presse-papiers image : capture jointe ; vide ou erreur : avis visible', async () => {
    vi.mocked(app.LirePressePapiers)
      .mockResolvedValueOnce({ genre: 'image', fichier: 'C:\\data\\captures\\capture-1.png', nom: 'capture-1.png', taille: 3000 })
      .mockResolvedValueOnce({ genre: 'vide' })
      .mockResolvedValueOnce({ erreur: 'presse-papiers illisible : occupé' })
    await connecter()
    const ouvrir = () => {
      fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
      fireEvent.click(screen.getByText('Presse-papiers'))
      fireEvent.click(screen.getByText('Joindre sans consigne'))
    }
    ouvrir()
    expect(await screen.findByText(/capture-1\.png · 3 Ko/)).toBeTruthy()
    ouvrir()
    expect(await screen.findByText(/presse-papiers est vide/)).toBeTruthy()
    ouvrir()
    expect(await screen.findByText('presse-papiers illisible : occupé')).toBeTruthy()
  })

  it('une commande slash ne consomme pas les pièces jointes', async () => {
    vi.mocked(app.ChoisirFichiers).mockResolvedValue([{ nom: 'a.txt', chemin: 'C:\\a.txt', taille: 1 }])
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    fireEvent.click(screen.getByText('Importer des fichiers'))
    await screen.findByText(/a\.txt · 1 o/)
    envoyerTexte('/compact')
    expect(app.Compacter).toHaveBeenCalled()
    expect(screen.getByText(/a\.txt · 1 o/)).toBeTruthy()
  })
})


describe('lot 11 : Mémoire > Corpus', () => {
  async function ouvrirCorpus(): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Corpus' }))
    const panneau = await screen.findByRole('dialog', { name: 'Mémoire' })
    await waitFor(() => expect(app.CorpusStatut).toHaveBeenCalled())
    return panneau
  }

  it('choisir un dossier : réglage écrit, indexation affichée, puis état à jour avec erreurs et scans', async () => {
    vi.mocked(app.ChoisirDossierCorpus).mockResolvedValue({ valeur: 'C:\\Users\\SAV MEDIATEC\\Docs' })
    const panneau = await ouvrirCorpus()
    act(() => emettre('ok', { corpus: { dossier: 'C:\\data\\rag', par_defaut: true, fichiers: 0, sous_dossiers: [] } }))
    expect(await within(panneau).findByText(/Dossier par défaut/)).toBeTruthy()
    fireEvent.click(within(panneau).getByRole('button', { name: 'Choisir un dossier…' }))
    await waitFor(() =>
      expect(app.ParametresEcrire).toHaveBeenCalledWith('corpus_dossier', 'C:\\Users\\SAV MEDIATEC\\Docs'),
    )
    expect(await within(panneau).findByText('Indexation en cours…')).toBeTruthy()
    act(() =>
      emettre('corpus_indexe', {
        corpus: {
          dossier: 'C:\\Users\\SAV MEDIATEC\\Docs', fichiers: 12, morceaux: 340, a_jour: true, en_cours: false,
          erreurs: 1, liste_erreurs: [{ fichier: 'ancien.docx', erreur: 'fichier .docx abîmé' }],
          pages_scannees: 3, fichiers_scannes: [{ fichier: 'scan.pdf', pages: 3 }],
          derniere_indexation: '2026-12-22T21:40:00+00:00', erreur: '',
          sous_dossiers: [
            { nom: 'technique', fichiers: 10, morceaux: 300 },
            { nom: '(racine)', fichiers: 2, morceaux: 40 },
          ],
        },
      }),
    )
    expect(await within(panneau).findByText(/12 documents, 340 morceaux/)).toBeTruthy()
    expect(within(panneau).getByText('1 fichier(s) non lu(s)')).toBeTruthy()
    expect(within(panneau).getByText('ancien.docx : fichier .docx abîmé')).toBeTruthy()
    expect(within(panneau).getByText(/3 page\(s\) scannée\(s\)/)).toBeTruthy()
    expect(within(panneau).getByText('technique : 10 documents, 300 morceaux')).toBeTruthy()
    expect(within(panneau).getByText('(racine) : 2 documents, 40 morceaux')).toBeTruthy()

    fireEvent.click(within(panneau).getByRole('button', { name: 'Réindexer' }))
    expect(app.CorpusReindexer).toHaveBeenCalledTimes(1)
  })

  it('tester une recherche : résultats avec fichier et page, ou « Rien trouvé »', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, corpus_dossier: 'D:\\Docs' })
    const panneau = await ouvrirCorpus()
    fireEvent.change(await within(panneau).findByLabelText('Tester une recherche'), { target: { value: ' toner ' } })
    fireEvent.click(within(panneau).getByRole('button', { name: 'Chercher' }))
    expect(app.CorpusChercher).toHaveBeenCalledWith('toner', '')
    act(() =>
      emettre('ok', {
        corpus_resultats: [{ fichier: 'stock.pdf', page: 2, section: '', extrait: 'Toner Canon C3530 : 4 en stock' }],
      }),
    )
    expect(await within(panneau).findByText('stock.pdf')).toBeTruthy()
    expect(within(panneau).getByText('page 2')).toBeTruthy()
    expect(within(panneau).getByText('Toner Canon C3530 : 4 en stock')).toBeTruthy()
    act(() => emettre('ok', { corpus_resultats: [] }))
    expect(await within(panneau).findByText('Rien trouvé.')).toBeTruthy()
  })

  it('revenir au dossier par défaut ; ouvrir le dossier ; erreur du sélecteur visible', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, corpus_dossier: 'D:\\Docs' })
    vi.mocked(app.ChoisirDossierCorpus).mockResolvedValue({ erreur: 'sélecteur de dossier indisponible' })
    vi.mocked(app.OuvrirDossierCorpus).mockResolvedValue({ valeur: 'D:\\Docs' })
    const panneau = await ouvrirCorpus()
    act(() => emettre('ok', { corpus: { dossier: 'D:\\Docs', par_defaut: false, fichiers: 3, a_jour: true, sous_dossiers: [{ nom: 'clients', fichiers: 3, morceaux: 9 }] } }))
    fireEvent.click(await within(panneau).findByRole('button', { name: 'Ouvrir le dossier' }))
    expect(app.OuvrirDossierCorpus).toHaveBeenCalledWith('D:\\Docs')
    // Recherche filtrée par sous-dossier.
    fireEvent.change(within(panneau).getByLabelText('Tester une recherche'), { target: { value: 'contrat' } })
    fireEvent.change(within(panneau).getByLabelText('Sous-dossier'), { target: { value: 'clients' } })
    fireEvent.click(within(panneau).getByRole('button', { name: 'Chercher' }))
    expect(app.CorpusChercher).toHaveBeenCalledWith('contrat', 'clients')
    fireEvent.click(within(panneau).getByRole('button', { name: 'Revenir au dossier par défaut' }))
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('corpus_dossier', ''))
    fireEvent.click(within(panneau).getByRole('button', { name: 'Choisir un dossier…' }))
    expect(await within(panneau).findByRole('alert')).toBeTruthy()
  })
})

describe('lot 12 : rappels et raccourci', () => {
  async function ouvrirRappels(): Promise<HTMLElement> {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Agenda' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Rappels' }))
    const panneau = await screen.findByRole('dialog', { name: 'Agenda' })
    await waitFor(() => expect(app.ListerRappels).toHaveBeenCalled())
    return panneau
  }

  it('liste, ajout et suppression en deux temps', async () => {
    const panneau = await ouvrirRappels()
    expect(within(panneau).getByText(/Aucun rappel/)).toBeTruthy()
    act(() =>
      emettre('ok', {
        rappels: [
          { id: 'a1', quand: '2026-12-23T15:00:00+00:00', texte: 'Appeler Awa', fait: false },
          { id: 'b2', quand: '2026-12-22T09:00:00+00:00', texte: 'Réunion', fait: true },
        ],
      }),
    )
    expect(await within(panneau).findByText('1 à venir')).toBeTruthy()
    expect(within(panneau).getByText('mer. 23/12 à 15:00')).toBeTruthy()

    fireEvent.change(within(panneau).getByLabelText('Date et heure du rappel'), {
      target: { value: '2026-12-24T08:30' },
    })
    fireEvent.change(within(panneau).getByLabelText('Texte du rappel'), { target: { value: ' Fiche Canon ' } })
    fireEvent.click(within(panneau).getByRole('button', { name: 'Ajouter' }))
    expect(app.AjouterRappel).toHaveBeenCalledWith('2026-12-24T08:30', 'Fiche Canon')

    fireEvent.click(within(panneau).getByRole('button', { name: 'Supprimer : Appeler Awa' }))
    expect(app.SupprimerRappel).not.toHaveBeenCalled()
    fireEvent.click(within(panneau).getByRole('button', { name: 'Confirmer la suppression : Appeler Awa' }))
    expect(app.SupprimerRappel).toHaveBeenCalledWith('a1')
  })

  it('raccourci : affiché, changé, refusé avec message, désactivé', async () => {
    const panneau = await ouvrirRappels()
    expect(await within(panneau).findByText('Actif : Ctrl+Espace')).toBeTruthy()
    const champ = within(panneau).getByLabelText('Raccourci clavier') as HTMLInputElement
    expect(champ.value).toBe('Ctrl+Espace')

    vi.mocked(app.DefinirRaccourci).mockResolvedValueOnce({
      valeur: 'Ctrl+Espace',
      erreur: 'raccourci déjà utilisé par une autre application',
    })
    fireEvent.change(champ, { target: { value: 'Ctrl+K' } })
    fireEvent.click(within(panneau).getByRole('button', { name: 'Enregistrer' }))
    expect(app.DefinirRaccourci).toHaveBeenCalledWith('Ctrl+K')
    expect(await within(panneau).findByRole('alert')).toBeTruthy()
    expect(within(panneau).getByText('raccourci déjà utilisé par une autre application')).toBeTruthy()

    vi.mocked(app.DefinirRaccourci).mockResolvedValueOnce({})
    fireEvent.click(within(panneau).getByRole('button', { name: 'Désactiver' }))
    expect(app.DefinirRaccourci).toHaveBeenLastCalledWith('')
    expect(await within(panneau).findByText('Raccourci désactivé.')).toBeTruthy()
  })

  it('rappels manqués au démarrage et rappel arrivé : un seul bandeau, sans doublon, fermable', async () => {
    vi.mocked(app.RappelsManques).mockResolvedValue([
      { id: 'm1', quand: '2026-12-22T09:00:00+00:00', texte: 'Réunion', manque: true },
    ])
    await connecter()
    expect(await screen.findByText('Réunion')).toBeTruthy()
    expect(screen.getByText(/manqué/)).toBeTruthy()
    const du = ecouteurs.get('rappels:du')
    if (!du) throw new Error('aucun abonné à rappels:du')
    act(() =>
      du({
        rappels: [
          { id: 'm1', quand: '2026-12-22T09:00:00+00:00', texte: 'Réunion', manque: true },
          { id: 'd1', quand: '2026-12-22T15:00:00+00:00', texte: 'Appeler Awa' },
        ],
      }),
    )
    expect(await screen.findByText('Appeler Awa')).toBeTruthy()
    expect(screen.getAllByText('Réunion')).toHaveLength(1)
    expect(screen.getByText(/2 rappels/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Fermer' }))
    expect(screen.queryByText('Appeler Awa')).toBeNull()
  })
})

describe('lot 11c : rendu propre', () => {
  it('appel repliable : déplié pendant le tour, replié après, en-tête corpus', async () => {
    await connecter()
    emettre('tour_debut')
    emettre('exec_output', { texte: 'Résultats du corpus pour « bourrage » (2) :\n[1] manuel.pdf — technique — page 3\nExtrait.' })
    await screen.findByRole('button', { name: /Cherche dans tes documents/ })
    expect(screen.getByText(/Extrait\./)).toBeTruthy() // tail en direct
    emettre('tour_fin', { meta: { repondu: true, code_execute: true, temps: 1 } })
    fireEvent.click(await screen.findByRole('button', { name: /1 étape(?!s)/ }))
    expect((await screen.findAllByText(/Extrait\./)).length).toBeGreaterThan(0)
  })

  it('TÂCHE PROPOSÉE masquée en flux et au rechargement, bandeau présent', async () => {
    await connecter()
    emettre('tour_debut')
    emettre('texte_delta', { texte: 'Voici le point.\nTÂCHE PROPOSÉE : Relancer Sotaserv' })
    expect(await screen.findByText(/Voici le point/)).toBeTruthy()
    expect(screen.queryByText(/TÂCHE PROPOSÉE/)).toBeNull()
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    expect(await screen.findByText(/SAM propose une tâche/)).toBeTruthy()
    expect(screen.queryByText(/TÂCHE PROPOSÉE/)).toBeNull()
    emettre('session_chargee', {
      titre: 'Reprise',
      messages: [{ role: 'assistant', content: 'Point fait.\nTÂCHE PROPOSÉE : Autre chose' }],
    })
    expect(await screen.findByText(/Point fait/)).toBeTruthy()
    expect(screen.queryByText(/TÂCHE PROPOSÉE/)).toBeNull()
  })

  it('bulle de l’utilisateur, tableau, code copiable, lien externe, actions et relancer', async () => {
    const ecrire = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText: ecrire } })
    await connecter()
    emettre('session_chargee', {
      titre: 'Reprise',
      messages: [
        { role: 'user', content: 'Compare les toners' },
        {
          role: 'assistant',
          content:
            'Voici :\n\n| Modèle | Stock |\n|---|---|\n| C3530 | 4 |\n\n```python\nprint("salut")\n```\n\n[Voir](https://mediatec-ci.com)',
        },
      ],
    })
    const bulle = await screen.findByText('Compare les toners')
    expect(bulle.className).toContain('bulle-utilisateur')
    expect(screen.getByRole('columnheader', { name: 'Modèle' })).toBeTruthy()
    expect(screen.getByText('4').className).toContain('nombre')
    fireEvent.click(screen.getByRole('button', { name: /1 étape(?!s)/ }))
    fireEvent.click(screen.getByRole('button', { name: /Exécute du code/ }))
    // Lot 16A : code déplié coloré (spans hljs), texte complet présent.
    expect(document.querySelector('.etape-details')?.textContent).toContain('print("salut")')
    fireEvent.click(screen.getByRole('link', { name: 'Voir' }))
    expect(app.OuvrirLien).toHaveBeenCalledWith('https://mediatec-ci.com')
    fireEvent.click(screen.getByRole('button', { name: 'Relancer' }))
    expect(app.EnvoyerMessage).toHaveBeenCalledWith('Compare les toners')
  })

  it('cartes encadre/fiche/sources, JSON invalide en code, image en échec masquée', async () => {
    await connecter()
    const encadre = '```carte\n{"type":"encadre","titre":"Stock","elements":[{"titre":"Toner C3530","valeur":"4","ton":"vert"}]}\n```'
    const fiche = '```carte\n{"type":"fiche","image":"https://exemple.com/a.png","titre":"Canon C3530","badge":{"texte":"En stock","ton":"vert"},"valeur":"450 000 FCFA","details":["A3 couleur"]}\n```'
    const sources = '```carte\n{"type":"sources","liens":[{"titre":"Produit","url":"https://mediatec-ci.com/p"},{"titre":"Autre","url":"https://mediatec-ci.com/q"}]}\n```'
    const invalide = '```carte\n{pas du json}\n```'
    emettre('session_chargee', {
      titre: 'Cartes',
      messages: [{ role: 'assistant', content: [encadre, fiche, sources, invalide].join('\n\n') }],
    })
    expect(await screen.findByText('Toner C3530')).toBeTruthy()
    expect(screen.getByText('Canon C3530')).toBeTruthy()
    expect(screen.getByText('En stock')).toBeTruthy()
    expect(screen.getByText('450 000 FCFA')).toBeTruthy()
    const image = document.querySelector('.carte-image') as HTMLImageElement
    expect(image).not.toBeNull()
    fireEvent.error(image)
    expect(document.querySelector('.carte-image')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /mediatec-ci\.com \+1/ }))
    expect(app.OuvrirLien).toHaveBeenCalledWith('https://mediatec-ci.com/p')
    expect(screen.getByText(/pas du json/)).toBeTruthy()
  })

  it('Mémoire > Corpus : Effacer et cartes', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, corpus_dossier: 'D:\\Docs' })
    await connecter()
    expect(await screen.findByRole('button', { name: 'Mémoire' })).toBeTruthy()
    fireEvent.click(await screen.findByRole('button', { name: 'Mémoire' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Corpus' }))
    const panneau = await screen.findByRole('dialog', { name: 'Mémoire' })
    fireEvent.change(within(panneau).getByLabelText('Tester une recherche'), { target: { value: 'toner' } })
    fireEvent.click(within(panneau).getByRole('button', { name: 'Chercher' }))
    act(() =>
      emettre('ok', {
        corpus_resultats: [
          { dossier: 'technique', fichier: 'technique/manuel.pdf', page: 3, section: '', extrait: 'Extrait du manuel.' },
        ],
      }),
    )
    expect(await within(panneau).findByText('manuel.pdf')).toBeTruthy()
    expect(within(panneau).getByText('technique')).toBeTruthy()
    fireEvent.click(within(panneau).getByRole('button', { name: 'Effacer' }))
    expect((within(panneau).getByLabelText('Tester une recherche') as HTMLInputElement).value).toBe('')
    expect(within(panneau).queryByText('manuel.pdf')).toBeNull()
  })
})

describe('lot 11c-bis : cartes :::carte et appels repliables', () => {
  it(':::carte complet → carte ; JSON invalide → code ; ```carte toujours rendu', async () => {
    await connecter()
    const contenu = [
      'Voici le stock.',
      ':::carte',
      '{"type":"encadre","titre":"Stock","elements":[{"titre":"Toner C3530","valeur":"4","ton":"vert"}]}',
      ':::',
      ':::carte',
      '{pas du json}',
      ':::',
      '```carte',
      '{"type":"fiche","titre":"Canon C3530","valeur":"450 000 FCFA"}',
      '```',
    ].join('\n')
    emettre('session_chargee', {
      titre: 'Cartes',
      messages: [{ role: 'assistant', content: contenu }],
    })
    expect(await screen.findByText('Toner C3530')).toBeTruthy()
    expect(screen.getByText('Canon C3530')).toBeTruthy()
    expect(screen.getByText(/pas du json/)).toBeTruthy()
    expect(screen.queryByText(/:::carte/)).toBeNull()
  })

  it(':::carte non fermé en flux → « Carte en préparation… », pas le JSON brut', async () => {
    await connecter()
    emettre('tour_debut')
    emettre('texte_delta', { texte: 'Je prépare.\n:::carte\n{"type":"encadre","ele' })
    expect(await screen.findByText('Carte en préparation…')).toBeTruthy()
    expect(screen.queryByText(/encadre/)).toBeNull()
  })

  it('code python figé → « Code exécuté (N lignes) » replié, clic déplie puis replie ; ```text normal', async () => {
    await connecter()
    const contenu = [
      'Je vérifie.',
      '```python',
      'print("bourrage")',
      'print("capot")',
      '```',
      'Exemple :',
      '```text',
      'texte d’explication',
      '```',
    ].join('\n')
    emettre('session_chargee', {
      titre: 'Appels',
      messages: [{ role: 'assistant', content: contenu }],
    })
    fireEvent.click(await screen.findByRole('button', { name: /1 étape(?!s)/ }))
    const entete = screen.getByRole('button', { name: /Exécute du code \(python\)/ })
    expect(entete.getAttribute('aria-expanded')).toBe('false')
    expect(document.body.textContent).not.toContain('print("bourrage")')
    expect(screen.getByText(/texte d’explication/)).toBeTruthy()
    fireEvent.click(entete)
    expect(entete.getAttribute('aria-expanded')).toBe('true')
    // Lot 16A : code déplié coloré (spans hljs), texte complet présent.
    expect(document.querySelector('.etape-details')?.textContent).toContain('print("bourrage")')
    fireEvent.click(entete)
    expect(entete.getAttribute('aria-expanded')).toBe('false')
    expect(document.body.textContent).not.toContain('print("bourrage")')
  })

  it('session rechargée : sorties computer repliées, en-tête corpus', async () => {
    await connecter()
    emettre('session_chargee', {
      titre: 'Reprise',
      messages: [
        { role: 'user', content: 'Cherche le bourrage' },
        { role: 'assistant', content: 'Je cherche.\n```python\nchercher("bourrage")\n```' },
        {
          role: 'computer',
          content: 'Résultats du corpus pour « bourrage » (2) :\n[1] manuel.pdf — technique — page 3\nExtrait.',
        },
        { role: 'assistant', content: 'Voici la procédure.' },
      ],
    })
    fireEvent.click(await screen.findByRole('button', { name: /1 étape(?!s)/ }))
    const entete = screen.getByRole('button', { name: /Exécute du code/ })
    expect(entete.getAttribute('aria-expanded')).toBe('false')
    expect(screen.getByText('Voici la procédure.')).toBeTruthy()
    fireEvent.click(entete)
    expect((await screen.findAllByText(/Extrait\./)).length).toBeGreaterThan(0)
  })

  it(':::carte sur une ligne et fermeture collée au JSON → cartes', async () => {
    await connecter()
    const contenu = [
      'Comparatif :',
      ':::carte {"type":"encadre","elements":[{"titre":"Toner A","valeur":"4","ton":"vert"}]} :::',
      ':::carte {"type":"fiche","titre":"Canon C5840",',
      '"valeur":"2 400 000 FCFA"} :::',
      'Fin.',
    ].join('\n')
    emettre('session_chargee', { titre: 'En ligne', messages: [{ role: 'assistant', content: contenu }] })
    expect(await screen.findByText('Toner A')).toBeTruthy()
    expect(screen.getByText('Canon C5840')).toBeTruthy()
    expect(screen.queryByText(/:::/)).toBeNull()
    expect(screen.getByText('Fin.')).toBeTruthy()
  })
})

describe('lot 11d : étapes visibles et Arrêté', () => {
  it('étapes en direct : titre # Étape, tail 3 lignes, repli N étapes en fin de tour', async () => {
    await connecter()
    emettre('tour_debut')
    emettre('texte_delta', {
      texte: 'Je cherche.\n```python\n# Étape : Cherche dans tes documents\nchercher("bourrage")\n',
    })
    expect(await screen.findByText(/Cherche dans tes documents…/)).toBeTruthy()
    expect(screen.queryByText(/chercher\("bourrage"\)/)).toBeNull() // pas en brut
    emettre('exec_output', { texte: 'ligne1\nligne2\nligne3\nligne4\n' })
    expect(await screen.findByText('ligne4')).toBeTruthy()
    expect(screen.queryByText('ligne1')).toBeNull() // tail 3
    emettre('texte_delta', { texte: '```\nVoici la procédure.' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: true, temps: 2 } })
    const replie = await screen.findByRole('button', { name: /1 étape(?!s)/ })
    expect(screen.queryByText('ligne4')).toBeNull()
    fireEvent.click(replie)
    expect(await screen.findByText(/Cherche dans tes documents/)).toBeTruthy()
    expect(screen.getByText('ligne4')).toBeTruthy() // tail figé déplié
  })

  it('titres reconnus corpus/web/URL, défaut, erreur ✗, clic déplie', async () => {
    await connecter()
    const contenu = [
      '```python',
      'import subprocess; subprocess.run(["python", "corpus.py", "chercher", "bourrage C3530"])',
      '```',
      '```python',
      'import urllib.request; urllib.request.urlopen("https://amd.com/page")',
      '```',
      '```python',
      'print(1/0)',
      '```',
      'Réponse finale.',
    ].join('\n')
    emettre('session_chargee', {
      titre: 'Étapes',
      messages: [
        { role: 'assistant', content: contenu },
        { role: 'computer', content: 'Traceback\nZeroDivisionError: division by zero' },
      ],
    })
    fireEvent.click(await screen.findByRole('button', { name: /3 étapes/ }))
    expect(await screen.findByText(/Cherche dans tes documents « bourrage C3530 »/)).toBeTruthy()
    expect(screen.getByText(/Lit amd\.com/)).toBeTruthy()
    expect(screen.getByText(/Exécute du code \(python\) — ZeroDivisionError/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /Lit amd\.com/ }))
    expect(await screen.findByText(/urlopen/)).toBeTruthy()
  })

  it('Arrêté affiché et bouton Envoyer revenu', async () => {
    await connecter()
    emettre('tour_debut')
    emettre('texte_delta', { texte: 'Je cherche…' })
    emettre('tour_fin', { meta: { repondu: false, code_execute: true, temps: 3, arrete: true } })
    expect(await screen.findByText(/Arrêté/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Arrêter' })).toBeNull()
  })

  it('réglages Garde-fous dans Paramètres', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    fireEvent.click(await screen.findByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement
    fireEvent.click(within(panneau).getByRole('button', { name: 'Agent' }))
    const exec = await screen.findByLabelText(/Exécutions de code max/)
    fireEvent.change(exec, { target: { value: '5' } })
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('executions_max', 5))
    expect(screen.getByLabelText(/Lignes d’aperçu/)).toBeTruthy()
  })
})

describe('lot 11e : cartes complètes et finitions', () => {
  it('valeur longue réduite + infobulle, fiche image no-referrer, pluriel 1 étape', async () => {
    await connecter()
    const longue = 'Valeur vraiment très longue qui dépasse largement'
    emettre('tour_debut')
    emettre('texte_delta', {
      texte:
        '```python\n# Étape : Cherche\nx=1\n```\n' +
        `:::carte {"type":"fiche","image":"https://encrypted-tbn0.gstatic.com/images?q=tbn:abc","titre":"Threadripper 9975WX","valeur":"${longue}"} :::\n`,
    })
    emettre('tour_fin', { meta: { repondu: true, code_execute: true, temps: 1 } })
    expect(await screen.findByRole('button', { name: /1 étape(?!s)/ })).toBeTruthy()
    const valeur = document.querySelector('.carte-valeur.normale')
    expect(valeur?.textContent).toBe(longue)
    expect(valeur?.getAttribute('title')).toBe(longue)
    const img = document.querySelector('img.carte-image') as HTMLImageElement
    expect(img.getAttribute('referrerpolicy')).toBe('no-referrer')
    expect(img.getAttribute('loading')).toBe('lazy')
  })

  it('<tool_result> retiré du texte, en étape ; dans une fence il reste du code', async () => {
    await connecter()
    emettre('session_chargee', {
      titre: 'Outil',
      messages: [
        {
          role: 'assistant',
          content:
            'Avant.\n<tool_result>{"ok":true,"detail":"secret outil"}</tool_result>\nAprès.\n```text\n<tool_result>exemple</tool_result>\n```\n',
        },
      ],
    })
    expect(screen.queryByText(/secret outil/)).toBeNull()
    fireEvent.click(await screen.findByRole('button', { name: /1 étape(?!s)/ }))
    expect(await screen.findByRole('button', { name: /Résultat d'outil/ })).toBeTruthy()
    expect(screen.getByText(/exemple/)).toBeTruthy()
  })

  it('<tool_result> non fermé : la réponse après une ligne vide reste visible', async () => {
    await connecter()
    emettre('session_chargee', {
      titre: 'Outil2',
      messages: [
        { role: 'assistant', content: '<tool_result>{"ok":true,"x":"brut outil"}\n\nLa vraie réponse.' },
      ],
    })
    expect(await screen.findByText('La vraie réponse.')).toBeTruthy()
    expect(screen.queryByText(/brut outil/)).toBeNull()
  })
})

describe('lot 11g : 4 nouvelles cartes', () => {
  it('schema, liste numérotée, statuts, chiffres, icone graphème ⚙️', async () => {
    await connecter()
    const cartes = [
      ':::carte {"type":"schema","titre":"Flux","etapes":[{"titre":"Collecte"},{"titre":"Index"}],"tuiles":[{"icone":"⚙️🔧","titre":"Pont"}]} :::',
      ':::carte {"type":"liste","titre":"Offre","numerotee":true,"elements":[{"titre":"Installation","texte":"sur site"},{"titre":"Formation"}]} :::',
      ':::carte {"type":"statuts","lignes":[{"titre":"API","badge":{"texte":"OK","ton":"vert"}}]} :::',
      ':::carte {"type":"chiffres","tuiles":[{"valeur":"128","libelle":"cœurs"}]} :::',
    ].join('\n')
    emettre('session_chargee', { titre: 'Cartes', messages: [{ role: 'assistant', content: cartes }] })
    expect(await screen.findByText('Collecte')).toBeTruthy()
    expect(screen.getByText('01')).toBeTruthy()
    expect(screen.getByText('API')).toBeTruthy()
    expect(screen.getByText('128')).toBeTruthy()
    const icone = document.querySelector('.carte-icone')
    expect(icone?.textContent).toBe('⚙️') // graphème entier, pas coupé
  })

  it('limites tronquées, champs manquants tolérés, type inconnu en texte', async () => {
    await connecter()
    const etapes = Array.from({ length: 12 }, (_, i) => `{"titre":"E${i}"}`).join(',')
    const cartes = [
      `:::carte {"type":"schema","etapes":[${etapes}]} :::`,
      ':::carte {"type":"liste","elements":[{"texte":"sans titre"},{"titre":"Gardé"}]} :::',
      ':::carte {"type":"inconnu","x":1} :::',
    ].join('\n')
    emettre('session_chargee', { titre: 'Limites', messages: [{ role: 'assistant', content: cartes }] })
    expect(await screen.findByText('E7')).toBeTruthy()
    expect(screen.queryByText('E8')).toBeNull()
    expect(screen.getByText('Gardé')).toBeTruthy()
    expect(screen.getByText(/inconnu/)).toBeTruthy()
  })

  it('carte sans élément valide = texte brut, jamais vide', async () => {
    await connecter()
    emettre('session_chargee', {
      titre: 'Vide',
      messages: [{ role: 'assistant', content: ':::carte {"type":"statuts","lignes":[{"texte":"sans titre"}]} :::' }],
    })
    expect(await screen.findByText(/sans titre/)).toBeTruthy()
    expect(document.querySelector('.carte-statuts')).toBeNull()
  })
})

describe('lot 11h : sécurité et Godmode', () => {
  it('secret_bloque retire le message de l\'écran et rend la saisie', async () => {
    await connecter()
    const champ = screen.getByPlaceholderText('Demander à SAM') as HTMLInputElement
    fireEvent.change(champ, { target: { value: 'ma clé sk-or-v1-abcdef0123456789abcdef01' } })
    fireEvent.submit(champ.closest('form') as HTMLFormElement)
    emettre('secret_bloque')
    expect(await screen.findByText(/Ce message contient un secret/)).toBeTruthy()
    await waitFor(() =>
      expect((screen.getByPlaceholderText('Demander à SAM') as HTMLInputElement).value).toContain('sk-or-v1-'),
    )
    expect(document.querySelector('.flux')?.textContent ?? '').not.toContain('ma clé sk-or-v1')
  })

  it('bulle secret_bloque et composer mot de passe contour or', async () => {
    await connecter()
    emettre('secret_bloque')
    expect(await screen.findByText(/Ce message contient un secret/)).toBeTruthy()
    emettre('godmode', { actif: false, attente: true })
    const champ = await screen.findByPlaceholderText('Mot de passe Godmode')
    expect(champ.getAttribute('type')).toBe('password')
    expect(champ.className).toContain('godmode-actif')
    emettre('godmode', { actif: true, attente: false })
    const champ2 = await screen.findByPlaceholderText('Demander à SAM')
    expect(champ2.className).toContain('godmode-actif')
    emettre('godmode', { actif: false, attente: false })
    await waitFor(() =>
      expect(screen.getByPlaceholderText('Demander à SAM').className).not.toContain('godmode-actif'),
    )
  })
})

describe('alerte secret visible (rouge + icône)', () => {
  it('la bulle du secret porte l’icône ⚠️ et la classe rouge', async () => {
    await connecter()

    emettre('secret_bloque')

    const message = await screen.findByText(/Ce message contient un secret/)
    const bulle = message.closest('div.bulle-systeme')
    expect(bulle).toBeTruthy()
    expect(bulle?.className).toContain('bulle-alerte')
    expect(bulle?.textContent).toContain('⚠️')
  })
})

describe('lot 14b : volet Recherche web, 9 moteurs', () => {
  async function ouvrirRecherche() {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const entree = await screen.findByText('Paramètres')
    fireEvent.click(within(entree.closest('.menu-avatar') as HTMLElement).getByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement
    fireEvent.click(within(panneau).getByRole('button', { name: 'Recherche web' }))
    await within(panneau).findByRole('heading', { name: 'Recherche web' })
    return panneau
  }

  it('9 cartes dans l’ordre du réglage, NWS d’abord, Jina en dernier', async () => {
    const panneau = await ouvrirRecherche()
    const noms = Array.from(panneau.querySelectorAll('[data-moteur]'))
      .map((e) => (e as HTMLElement).dataset.moteur)
    expect(noms).toEqual(['nws', 'tavily', 'exa', 'brave', 'you', 'parallel',
      'oxylabs', 'searxng', 'jina'])
    // monter/descendre : bornes bloquées
    const nws = panneau.querySelector('[data-moteur="nws"]') as HTMLElement
    const jina = panneau.querySelector('[data-moteur="jina"]') as HTMLElement
    expect((within(nws).getByLabelText('Monter NWS') as HTMLButtonElement).disabled).toBe(true)
    expect((within(jina).getByLabelText('Descendre Jina') as HTMLButtonElement).disabled).toBe(true)
  })

  it('interrupteur bloqué sans clé, URL SearXNG obligatoire, clé ••••XXXX', async () => {
    const panneau = await ouvrirRecherche()
    const nws = panneau.querySelector('[data-moteur="nws"]') as HTMLElement
    const tavily = panneau.querySelector('[data-moteur="tavily"]') as HTMLElement
    const searxng = panneau.querySelector('[data-moteur="searxng"]') as HTMLElement
    // NWS a une clé (mock) → activable ; Tavily sans clé → désactivé bloqué.
    await waitFor(() =>
      expect((within(nws).getByLabelText('Activer NWS') as HTMLButtonElement).disabled).toBe(false))
    expect((within(tavily).getByLabelText('Activer Tavily') as HTMLButtonElement).disabled).toBe(true)
    expect(within(nws).getByText(/Clé enregistrée ••••wxyz/)).toBeTruthy()
    // SearXNG : URL obligatoire (vide → activation bloquée), champ présent,
    // clé facultative.
    expect(within(searxng).getByLabelText(/URL de l'instance \(obligatoire\)/)).toBeTruthy()
    expect((within(searxng).getByLabelText('Activer SearXNG') as HTMLButtonElement).disabled).toBe(true)
    expect(within(searxng).getByLabelText(/Clé API \(facultative\)/)).toBeTruthy()
  })

  it('statut Test « OK » sur la carte et mise de côté affichée', async () => {
    vi.mocked(app.MoteursStatut).mockResolvedValueOnce({
      etat: { exa: { cause: 'refus', fin: 0 }, brave: { cause: 'limite', fin: 1000 } },
    })
    const panneau = await ouvrirRecherche()
    const tavily = panneau.querySelector('[data-moteur="tavily"]') as HTMLElement
    const exa = panneau.querySelector('[data-moteur="exa"]') as HTMLElement
    fireEvent.click(within(tavily).getByRole('button', { name: 'Tester' }))
    expect(await within(tavily).findByText(/OK — 1 résultat\(s\)/)).toBeTruthy()
    expect(within(exa).getByText(/Mis de côté : clé refusée/)).toBeTruthy()
    // Limite de 10 min déjà passée : plus rien d'affiché.
    const brave = panneau.querySelector('[data-moteur="brave"]') as HTMLElement
    expect(within(brave).queryByText(/Mis de côté/)).toBeNull()
  })
})

describe('lot 13 : titre étape web.py', () => {
  it('web.py prime sur « # Étape »', async () => {
    const { titreEtape } = await import('./components/Etapes')
    const py = '# Étape : Recherche\nsubprocess.run([py, r"C:\\x\\web.py", "chercher", "q"])'
    expect(titreEtape(py, 'python')).toBe('Recherché sur le web')
    expect(titreEtape(py.replace('"chercher"', '"corpus"'), 'python')).toBe('Recherché dans ton corpus externe')
  })
})

describe('lot 14 : sources consultées', () => {
  const etape = (code: string, sortie = '', enCours = false) => ({ titre: '', code, sortie, enCours, erreur: '' })

  it('rangée depuis la sortie web.py, doublons retirés, carte modèle masquée', async () => {
    await connecter()
    const contenu = [
      '```python',
      'import subprocess; subprocess.run(["python", "web.py", "chercher", "q"])',
      '```',
      'Voici la réponse.',
      ':::carte',
      '{"type":"sources","liens":[{"titre":"Carte du modèle","url":"https://exemple.com/a"}]}',
      ':::',
    ].join('\n')
    emettre('session_chargee', {
      titre: 'Sources',
      messages: [
        { role: 'assistant', content: contenu },
        { role: 'computer', type: 'console', content:
          '[1] Titre — avec tiret — exemple.com\n    extrait\n    https://exemple.com/a\n' +
          '[2] Autre — exemple.com\n    https://exemple.com/a\nDurée : 1,2 s\n1 résultat(s)' },
      ],
    })
    expect(await screen.findByTitle('Titre — avec tiret')).toBeTruthy()
    expect(screen.getAllByText('exemple.com')).toHaveLength(1)
    expect(screen.queryByText('Carte du modèle')).toBeNull()
    fireEvent.click(screen.getByTitle('Titre — avec tiret'))
    expect(app.OuvrirLien).toHaveBeenCalledWith('https://exemple.com/a')
    fireEvent.click(screen.getByText(/1 étape/))
    expect(screen.getByText(/Recherché sur le web : 1 résultat · 1,2 s/)).toBeTruthy()
  })

  it('sorties rattachées à la dernière étape, pages browse, liens douteux', () => {
    const sources = sourcesDesEtapes([
      etape('run("web.py")'),
      etape(
        'browse navigate https://canon.fr/x, https://www.google.com/search?q=a https://s.fr/{q}',
        '[1] A — a.fr\r\n    extrait\r\n    https://a.fr/1\r\n[2] Sans lien\r\n    javascript:alert(1)\r\n[3] Coupé — c.fr\r\n    ext',
      ),
    ])
    expect(sources.map((s) => s.url)).toEqual(['https://a.fr/1', 'https://canon.fr/x'])
    expect(sourcesDesEtapes([etape('browse navigate https://a.fr', '', true)])).toEqual([])
    expect(sourcesDesEtapes([etape("['sites.py', 'ouvrir', 'github']", '{"tab": 4, "url": "https://github.com/", "titre": "GitHub"}')])).toEqual([
      { titre: 'GitHub', domaine: 'github.com', url: 'https://github.com/' },
    ])
    expect(sourcesDesEtapes([etape('print("browser https://a.fr")')])).toEqual([])
  })

  it('6 pastilles puis +N ; logo en échec → lettre ; adresse locale → aucune requête', () => {
    const urls = ['http://192.168.1.5/x', ...Array.from({ length: 7 }, (_, i) => `https://s${i}.fr/`)]
    const { container } = render(<RangeeSources etapes={[etape(`browse ${urls.join(' ')}`)]} />)
    expect(container.querySelectorAll('.source-pastille')).toHaveLength(7)
    const logos = container.querySelectorAll('img')
    expect(logos).toHaveLength(5)
    expect(logos[0]?.getAttribute('src')).toBe('https://s0.fr/favicon.ico')
    fireEvent.error(logos[0] as Element)
    expect(container.querySelectorAll('img')).toHaveLength(4)
    expect(container.querySelectorAll('.source-lettre')).toHaveLength(6)
    Object.defineProperty(logos[1], 'naturalWidth', { value: 16 })
    fireEvent.load(logos[1] as Element)
    expect(container.querySelectorAll('.source-lettre')).toHaveLength(5)
    fireEvent.click(screen.getByText('+2'))
    expect(container.querySelectorAll('.source-pastille')).toHaveLength(8)
  })

  it('un site avec plusieurs pages : une pastille, le clic déplie les titres', () => {
    const sortie = [1, 2].map((n) => `[${n}] Page ${n} — a.fr\n    https://a.fr/${n}`).join('\n')
    render(<RangeeSources etapes={[etape('web.py', sortie)]} />)
    vi.mocked(app.OuvrirLien).mockClear()
    fireEvent.click(screen.getByText('a.fr'))
    expect(app.OuvrirLien).not.toHaveBeenCalled()
    fireEvent.click(screen.getByText('Page 2'))
    expect(app.OuvrirLien).toHaveBeenCalledWith('https://a.fr/2')
    fireEvent.click(screen.getByText('a.fr'))
    expect(screen.queryByText('Page 2')).toBeNull()
  })

  it('volet cache : taille affichée, vider, dossier refusé → le dossier actif reste affiché', async () => {
    await connecter()
    emettre('ok', { parametres: { ...PARAMETRES_DEFAUT }, source: 'ecriture' })
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    fireEvent.click(await screen.findByText('Paramètres'))
    const nav = await screen.findByRole('navigation', { name: 'Sections des paramètres' })
    fireEvent.click(within(nav).getByRole('button', { name: 'Recherche web' }))
    await waitFor(() => expect(app.CacheStatut).toHaveBeenCalled())
    emettre('ok', { cache: { dossier: 'C:\\cache', taille: 2097152, fichiers: 3 } })
    expect(await screen.findByText('C:\\cache — 3 recherches, 2,0 Mo')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Vider' }))
    expect(app.CacheVider).toHaveBeenCalled()
    vi.mocked(app.CacheStatut).mockClear()
    vi.mocked(app.ChoisirDossierCorpus).mockResolvedValue({ valeur: 'Z:\\refus' })
    fireEvent.click(screen.getByRole('button', { name: 'Choisir un dossier…' }))
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('cache_dossier', 'Z:\\refus'))
    await waitFor(() => expect(app.CacheStatut).toHaveBeenCalled())
    expect(screen.getByText(/C:\\cache/)).toBeTruthy()
  })
})

describe('lot 14e : réponses en un clic (ligne CHOIX)', () => {
  function repondre(contenu: string, meta: Record<string, unknown> = {}) {
    emettre('texte_delta', { texte: contenu })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1.2, ...meta } })
  }

  it('boutons sous la dernière réponse ; la ligne CHOIX n’est jamais affichée', async () => {
    await connecter()
    repondre('Voici la réponse.\nCHOIX : Oui, ouvre la page | Non merci')
    const bouton = await screen.findByRole('button', { name: 'Oui, ouvre la page' })
    expect(screen.getByRole('button', { name: 'Non merci' })).toBeTruthy()
    expect(screen.queryByText(/CHOIX/)).toBeNull()
    expect(bouton.closest('.rangee-choix')?.getAttribute('aria-label')).toBe('Réponses suggérées')
  })

  it('pendant le flux, la ligne incomplète est cachée (« CHO »), pas une phrase', async () => {
    await connecter()
    emettre('texte_delta', { texte: 'En cours.\nCHO' })
    expect(await screen.findByText(/En cours\./)).toBeTruthy()
    expect(screen.queryByText(/CHO$/)).toBeNull()
  })

  it('double-clic = un seul envoi ; boutons disparus dès qu’un message part', async () => {
    await connecter()
    repondre('Réponse.\nCHOIX : Oui | Non')
    const bouton = await screen.findByRole('button', { name: 'Oui' })
    vi.mocked(app.EnvoyerMessage).mockClear()
    fireEvent.click(bouton)
    fireEvent.click(bouton)
    expect(
      vi.mocked(app.EnvoyerMessage).mock.calls.filter((c) => c[0] === 'Oui'),
    ).toHaveLength(1)
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Oui' })).toBeNull())
  })

  it('disparus quand un message part par la barre de saisie', async () => {
    await connecter()
    repondre('Réponse.\nCHOIX : Oui | Non')
    expect(await screen.findByRole('button', { name: 'Oui' })).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'autre chose' } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Oui' })).toBeNull())
  })

  it('un clic ne touche ni au texte saisi ni aux fichiers joints', async () => {
    let deposer: ((chemins: string[]) => void) | null = null
    vi.mocked(surDepotFichiers).mockImplementation((cb: (chemins: string[]) => void) => {
      deposer = cb
      return () => undefined
    })
    vi.mocked(app.DecrireFichiers).mockResolvedValue([
      { nom: 'devis.pdf', chemin: 'C:\\devis.pdf', taille: 2048 },
    ])
    await connecter()
    act(() => deposer?.(['C:\\devis.pdf']))
    expect(await screen.findByText(/devis\.pdf · 2 Ko/)).toBeTruthy()
    const champ = screen.getByLabelText('Message') as HTMLInputElement
    fireEvent.change(champ, { target: { value: 'brouillon en cours' } })
    repondre('Réponse.\nCHOIX : Oui | Non')
    fireEvent.click(await screen.findByRole('button', { name: 'Oui' }))
    expect(
      vi.mocked(app.EnvoyerMessage).mock.calls.filter((c) => c[0] === 'Oui'),
    ).toHaveLength(1)
    expect((screen.getByLabelText('Message') as HTMLInputElement).value).toBe('brouillon en cours')
    expect(screen.getByText(/devis\.pdf · 2 Ko/)).toBeTruthy()
  })

  it('seulement sous la DERNIÈRE réponse', async () => {
    await connecter()
    repondre('Première.\nCHOIX : Ancien choix | Autre')
    expect(await screen.findByRole('button', { name: 'Ancien choix' })).toBeTruthy()
    repondre('Deuxième sans choix.')
    await waitFor(() => expect(screen.getByText(/Deuxième sans choix/)).toBeTruthy())
    expect(screen.queryByRole('button', { name: 'Ancien choix' })).toBeNull()
  })

  it('aucun bouton pendant un tour, une autorisation, « continuer ou non » ou l’attente Godmode', async () => {
    await connecter()
    // Tour en cours (flux non figé) : rien.
    emettre('texte_delta', { texte: 'Réponse.\nCHOIX : Oui | Non' })
    expect(await screen.findByText(/Réponse\./)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Oui' })).toBeNull()
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1.2 } })
    expect(await screen.findByRole('button', { name: 'Oui' })).toBeTruthy()
    // Autorisation demandée → masqués.
    emettre('autorisation_demandee', { code: 'x', langage: 'python', permission: 'ecriture', mode: 'agent' })
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Oui' })).toBeNull())
  })

  it('masqués quand « continuer ou non » est affiché, ou en attente du mot de passe Godmode', async () => {
    await connecter()
    repondre('Réponse.\nCHOIX : Oui | Non')
    expect(await screen.findByRole('button', { name: 'Oui' })).toBeTruthy()
    emettre('suite_proposee')
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Oui' })).toBeNull())
  })

  it('masqués en attente du mot de passe Godmode', async () => {
    await connecter()
    repondre('Réponse.\nCHOIX : Oui | Non')
    expect(await screen.findByRole('button', { name: 'Oui' })).toBeTruthy()
    emettre('godmode', { actif: false, attente: true })
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Oui' })).toBeNull())
  })

  it('aucun bouton après un arrêt (méta Arrêté) ; reviennent au rechargement', async () => {
    await connecter()
    repondre('Synthèse partielle.\nCHOIX : Oui | Non', { arrete: true })
    expect(await screen.findByText(/Arrêté/)).toBeTruthy()
    emettre('statut', { texte: 'info après l’arrêt' })
    expect(screen.queryByRole('button', { name: 'Oui' })).toBeNull()
    emettre('session_chargee', {
      titre: 'Reprise',
      messages: [{ role: 'assistant', content: 'Ancienne réponse.\nCHOIX : Oui | Non' }],
    })
    expect(await screen.findByRole('button', { name: 'Oui' })).toBeTruthy()
  })

  it('Copier n’inclut jamais la ligne CHOIX', async () => {
    const ecrire = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText: ecrire } })
    await connecter()
    repondre('Texte gardé.\nCHOIX : Oui | Non')
    await screen.findByRole('button', { name: 'Oui' })
    fireEvent.click(screen.getByRole('button', { name: 'Copier la réponse' }))
    const copie = String(ecrire.mock.calls[0]?.[0] ?? '')
    expect(copie).toContain('Texte gardé.')
    expect(copie).not.toContain('CHOIX')
  })

  it('interrupteur éteint : rien ne s’affiche', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, choix_actifs: false })
    await connecter()
    repondre('Réponse.\nCHOIX : Oui | Non')
    expect(await screen.findByText(/Réponse\./)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Oui' })).toBeNull()
  })
})

describe('lot 14f : nouvel accueil, nouvelle barre, halo', () => {
  it('salutation : prénom réglé ; vide = « Bonjour » seul', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, prenom_accueil: 'Awa' })
    await connecter()
    expect(await screen.findByRole('heading', { name: /^(Bonjour|Bonsoir), Awa$/ })).toBeTruthy()
  })

  it('ancien fichier avec la clé prenom (« AncienPrenom ») : l’accueil affiche « Bonjour » seul', async () => {
    // La clé prenom n'existe plus : prenom_accueil reste au défaut vide.
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, prenom: 'AncienPrenom' } as typeof PARAMETRES_DEFAUT)
    await connecter()
    expect(await screen.findByRole('heading', { name: /^(Bonjour|Bonsoir)$/ })).toBeTruthy()
  })

  it('Envoyer visible au bon moment ; fichier seul = désactivé + « Écris ta demande »', async () => {
    let deposer: ((chemins: string[]) => void) | null = null
    vi.mocked(surDepotFichiers).mockImplementation((cb: (chemins: string[]) => void) => {
      deposer = cb
      return () => undefined
    })
    vi.mocked(app.DecrireFichiers).mockResolvedValue([
      { nom: 'devis.pdf', chemin: 'C:\\devis.pdf', taille: 2048 },
    ])
    await connecter()
    expect(screen.queryByRole('button', { name: 'Envoyer' })).toBeNull()
    act(() => deposer?.(['C:\\devis.pdf']))
    expect(await screen.findByText(/devis\.pdf · 2 Ko/)).toBeTruthy()
    const envoyer = screen.getByRole('button', { name: 'Envoyer' }) as HTMLButtonElement
    expect(envoyer.disabled).toBe(true)
    expect(envoyer.getAttribute('title')).toBe('Écris ta demande')
    const champ = screen.getByLabelText('Message')
    fireEvent.change(champ, { target: { value: 'Résume ce devis' } })
    const actif = screen.getByRole('button', { name: 'Envoyer' }) as HTMLButtonElement
    expect(actif.disabled).toBe(false)
    expect(actif.getAttribute('title')).toBeNull()
    fireEvent.change(champ, { target: { value: '' } })
    const seul = screen.getByRole('button', { name: 'Envoyer' }) as HTMLButtonElement
    expect(seul.disabled).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Retirer devis.pdf' }))
    expect(screen.queryByRole('button', { name: 'Envoyer' })).toBeNull()
  })

  it('Entrée envoie aussi pendant un tour (file d’attente) ; Maj+Entrée non ; composition non', async () => {
    await connecter()
    emettre('tour_debut', {})
    expect(await screen.findByRole('button', { name: 'Arrêter' })).toBeTruthy()
    const champ = screen.getByLabelText('Message') as HTMLTextAreaElement
    fireEvent.change(champ, { target: { value: 'en attente' } })
    vi.mocked(app.EnvoyerMessage).mockClear()
    fireEvent.keyDown(champ, { key: 'Enter', shiftKey: true })
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
    fireEvent.keyDown(champ, { key: 'Enter', isComposing: true })
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
    fireEvent.keyDown(champ, { key: 'Enter' })
    expect(app.EnvoyerMessage).toHaveBeenCalledWith('en attente')
  })

  it('le menu / garde la priorité sur Entrée (complète sans envoyer)', async () => {
    await connecter()
    const champ = screen.getByLabelText('Message') as HTMLTextAreaElement
    fireEvent.change(champ, { target: { value: '/' } })
    await screen.findByRole('listbox', { name: 'Commandes' })
    vi.mocked(app.EnvoyerMessage).mockClear()
    fireEvent.keyDown(champ, { key: 'Enter' })
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
    expect((screen.getByLabelText('Message') as HTMLTextAreaElement).value.startsWith('/')).toBe(true)
  })

  it('attente Godmode : vrai champ input type=password ; sinon textarea', async () => {
    await connecter()
    expect(screen.getByLabelText('Message').tagName).toBe('TEXTAREA')
    emettre('godmode', { actif: false, attente: true })
    const mdp = await screen.findByPlaceholderText('Mot de passe Godmode')
    expect(mdp.tagName).toBe('INPUT')
    expect(mdp.getAttribute('type')).toBe('password')
    expect(document.activeElement).toBe(mdp)
    emettre('godmode', { actif: false, attente: false })
    await waitFor(() => expect(screen.getByLabelText('Message').tagName).toBe('TEXTAREA'))
  })

  it('même instance de barre : le nœud du champ survit au premier message ; barre en bas', async () => {
    await connecter()
    expect((document.querySelector('main.zone-chat') as HTMLElement).className).toContain('accueil-vide')
    expect(screen.getByRole('heading', { name: /^(Bonjour|Bonsoir)/ })).toBeTruthy()
    const champ = screen.getByLabelText('Message')
    fireEvent.change(champ, { target: { value: 'premier message' } })
    fireEvent.keyDown(champ, { key: 'Enter' })
    await waitFor(() =>
      expect((document.querySelector('main.zone-chat') as HTMLElement).className).toContain('en-conversation'),
    )
    expect(screen.getByLabelText('Message')).toBe(champ) // pas de démontage
    expect(screen.queryByRole('heading', { name: /^(Bonjour|Bonsoir)/ })).toBeNull()
  })

  it('bouclier : classe du mode (Build) et couleur dédiée ; Godmode compris', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, permission: 'ecriture' })
    await connecter()
    const bouclier = await screen.findByRole('button', { name: 'Permissions : Build' })
    expect(bouclier.className).toContain('bouton-permission')
    expect(bouclier.className).toContain('ecriture')
    expect(screen.queryByLabelText('Recherche web désactivée')).toBeNull()
  })

  it('clic sur le bouclier : cycle des permissions persisté (correctif : c’était un span)', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, permission: 'ecriture' })
    await connecter()
    const bouclier = await screen.findByRole('button', { name: 'Permissions : Build' })
    fireEvent.click(bouclier)
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('permission', 'auto'))
    expect(await screen.findByRole('button', { name: 'Permissions : Auto' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Permissions : Auto' }))
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenLastCalledWith('permission', 'lecture'))
  })

  it('globe toujours visible à côté du bouclier ; cliquable (web ON et OFF)', async () => {
    await connecter()
    // web_defaut=true → globe présent, activé (correctif : il n’apparaissait que si coupé)
    const globe = await screen.findByRole('button', { name: 'Recherche web activée' })
    expect(globe.getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(globe)
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('web_defaut', false))
    expect(await screen.findByRole('button', { name: 'Recherche web désactivée' })).toBeTruthy()
  })

  it('bouclier toujours visible en lecture seule ; Godmode le signale', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, permission: 'lecture' })
    await connecter()
    expect(await screen.findByRole('button', { name: 'Permissions : Plan' })).toBeTruthy()
    emettre('godmode', { actif: true, attente: false })
    expect(await screen.findByRole('button', { name: /Godmode actif/ })).toBeTruthy()
  })

  it('bouclier : Auto → clic → Plan (toujours là) → clic → Build', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, permission: 'auto' })
    await connecter()
    const bouclier = await screen.findByRole('button', { name: 'Permissions : Auto' })
    fireEvent.click(bouclier)
    expect(await screen.findByRole('button', { name: 'Permissions : Plan' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Permissions : Plan' }))
    expect(await screen.findByRole('button', { name: 'Permissions : Build' })).toBeTruthy()
  })

  it('Chat | Agent : ligne du mode, toujours visible (accueil, conversation), cliquable', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, mode_agent: 'agent' })
    await connecter()
    const chat = await screen.findByRole('button', { name: 'Chat' })
    const agent = screen.getByRole('button', { name: 'Agent' })
    expect(chat.getAttribute('aria-pressed')).toBe('false')
    expect(agent.getAttribute('aria-pressed')).toBe('true')
    // dans la ligne de l'indicateur, pas sous la barre
    expect(chat.closest('.ligne-mode')).toBeTruthy()
    expect(document.querySelectorAll('.modes-barre').length).toBe(1)
    fireEvent.click(chat)
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('mode_agent', 'chat'))
    expect(screen.getByRole('button', { name: 'Chat' }).getAttribute('aria-pressed')).toBe('true')
    // En conversation : toujours visibles et cliquables
    emettre('session_chargee', {
      titre: 'Conv',
      messages: [{ role: 'assistant', content: 'salut' }],
    })
    await screen.findByText('salut')
    expect(screen.getByRole('button', { name: 'Agent' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Agent' }))
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenLastCalledWith('mode_agent', 'agent'))
    // L'entrée du menu + reste aussi
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    const menu = document.querySelector('.menu-plus') as HTMLElement
    expect(within(menu).getByText('Chat | Agent')).toBeTruthy()
    fireEvent.click(within(menu).getByText('Chat | Agent'))
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenLastCalledWith('mode_agent', 'chat'))
  })

  it('Paramètres › Apparence : prénom (30 max) et interrupteur « Fond avec halo »', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    fireEvent.click(await screen.findByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement
    const prenom = within(panneau).getByLabelText('Prénom (accueil)') as HTMLInputElement
    expect(prenom.value).toBe('') // défaut vide : aucun nom imposé
    expect(prenom.getAttribute('maxlength')).toBe('30')
    fireEvent.change(prenom, { target: { value: 'Awa Marie ' } })
    expect(app.ParametresEcrire).not.toHaveBeenCalledWith('prenom_accueil', expect.anything())
    fireEvent.blur(prenom)
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('prenom_accueil', 'Awa Marie'))
    const halo = within(panneau).getByRole('button', { name: 'Fond avec halo' })
    expect(halo.getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(halo)
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('fond_halo', false))
    expect((document.querySelector('main.zone-chat') as HTMLElement).className).toContain('fond-uni')
  })
})

describe('lot 14g : modes Plan, Build, Auto et Shift+Tab', () => {
  it('noms et descriptions des 3 modes', () => {
    const parId = Object.fromEntries(PERMISSIONS.map((p) => [p.id, p]))
    expect(parId.lecture?.nom).toBe('Plan')
    expect(parId.lecture?.description).toBe(
      "Lecture seule : SAM consulte, et demande ton accord avant d'écrire.",
    )
    expect(parId.ecriture?.nom).toBe('Build')
    expect(parId.ecriture?.description).toBe('SAM écrit, avec ton accord à chaque fois.')
    expect(parId.auto?.nom).toBe('Auto')
    expect(parId.auto?.description).toBe('SAM travaille tout seul ; il demande seulement avant de supprimer, modifier un de tes fichiers, envoyer ou payer.')
  })

  it('infobulle du bouclier : description + « (Shift+Tab) » à la fin, pas dans aria-label', async () => {
    await connecter()
    const bouclier = await screen.findByRole('button', { name: 'Permissions : Auto' })
    expect(bouclier.getAttribute('title')).toBe(
      'SAM travaille tout seul ; il demande seulement avant de supprimer, modifier un de tes fichiers, envoyer ou payer. (Shift+Tab)',
    )
    expect(bouclier.getAttribute('aria-label')).toBe('Permissions : Auto')
    expect(bouclier.getAttribute('aria-label')).not.toContain('Shift+Tab')
  })

  it('Shift+Tab 3 fois : Auto → Plan → Build → Auto, texte et curseur gardés', async () => {
    await connecter()
    const champ = screen.getByLabelText('Message') as HTMLTextAreaElement
    fireEvent.change(champ, { target: { value: 'brouillon en cours' } })
    champ.focus()
    champ.setSelectionRange(7, 7)

    expect(fireEvent.keyDown(champ, { key: 'Tab', shiftKey: true })).toBe(false) // preventDefault
    expect(await screen.findByRole('button', { name: 'Permissions : Plan' })).toBeTruthy()
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenLastCalledWith('permission', 'lecture'))
    expect(champ.value).toBe('brouillon en cours')
    expect(champ.selectionStart).toBe(7)
    expect(champ.selectionEnd).toBe(7)

    fireEvent.keyDown(champ, { key: 'Tab', shiftKey: true })
    expect(await screen.findByRole('button', { name: 'Permissions : Build' })).toBeTruthy()
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenLastCalledWith('permission', 'ecriture'))
    expect(champ.value).toBe('brouillon en cours')
    expect(champ.selectionStart).toBe(7)

    fireEvent.keyDown(champ, { key: 'Tab', shiftKey: true })
    expect(await screen.findByRole('button', { name: 'Permissions : Auto' })).toBeTruthy()
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenLastCalledWith('permission', 'auto'))
    expect(champ.value).toBe('brouillon en cours')
    expect(champ.selectionEnd).toBe(7)
  })

  it('Shift+Tab : repeat ignoré, Tab seul ignoré, champ mot de passe Godmode normal', async () => {
    await connecter()
    const champ = screen.getByLabelText('Message')

    // Touche maintenue (repeat) : avalée, aucun changement en plus.
    expect(fireEvent.keyDown(champ, { key: 'Tab', shiftKey: true, repeat: true })).toBe(false)
    expect(app.ParametresEcrire).not.toHaveBeenCalledWith('permission', expect.anything())
    expect(screen.getByRole('button', { name: 'Permissions : Auto' })).toBeTruthy()

    // Tab seul : rien (pas de preventDefault, pas de cycle).
    expect(fireEvent.keyDown(champ, { key: 'Tab' })).toBe(true)
    expect(app.ParametresEcrire).not.toHaveBeenCalledWith('permission', expect.anything())

    // Champ mot de passe Godmode : comportement normal (non intercepté).
    emettre('godmode', { actif: false, attente: true })
    const mdp = await screen.findByPlaceholderText('Mot de passe Godmode')
    expect(fireEvent.keyDown(mdp, { key: 'Tab', shiftKey: true })).toBe(true)
    expect(app.ParametresEcrire).not.toHaveBeenCalledWith('permission', expect.anything())
    expect(screen.getByRole('button', { name: /Permissions : Auto/ })).toBeTruthy()
    emettre('godmode', { actif: false, attente: false })
  })
})

describe('barre : indicateur de mode au-dessus de la barre', () => {
  function indicateur(): HTMLElement {
    return document.querySelector('.indicateur-mode') as HTMLElement
  }

  it('les 3 libellés et leur classe de couleur (Plan jaune, Build bleu, Auto vert)', async () => {
    await connecter()
    const plan = screen.getByRole('status')
    expect(plan.textContent).toContain('Mode Auto')
    expect(plan.className).toContain('indicateur-mode')
    expect(plan.className).toContain('auto')
    expect(plan.querySelector('.point-mode')).toBeTruthy()
    expect(plan.tagName).not.toBe('BUTTON') // non cliquable

    // Plan (clic sur le bouclier)
    fireEvent.click(screen.getByRole('button', { name: 'Permissions : Auto' }))
    expect(await screen.findByText('Mode Plan')).toBeTruthy()
    expect(indicateur().className).toContain('lecture')
    // Build (clic suivant)
    fireEvent.click(screen.getByRole('button', { name: 'Permissions : Plan' }))
    expect(await screen.findByText('Mode Build')).toBeTruthy()
    expect(indicateur().className).toContain('ecriture')
  })

  it('changement par Shift+Tab : texte coloré 1,5 s puis redevenu discret', async () => {
    await connecter()
    const champ = screen.getByLabelText('Message')
    vi.useFakeTimers()
    try {
      fireEvent.keyDown(champ, { key: 'Tab', shiftKey: true })
      expect(indicateur().textContent).toContain('Mode Plan')
      expect(indicateur().className).toContain('en-change')
      act(() => vi.advanceTimersByTime(1499))
      expect(indicateur().className).toContain('en-change')
      act(() => vi.advanceTimersByTime(1))
      expect(indicateur().className).not.toContain('en-change')
    } finally {
      vi.useRealTimers()
    }
  })

  it('changement par clic sur le bouclier et par le menu + : classe en-change présente', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Permissions : Auto' }))
    expect(indicateur().textContent).toContain('Mode Plan')
    expect(indicateur().className).toContain('en-change')

    // Stabiliser (le timeout précédent se termine), puis menu +
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    const menu = document.querySelector('.menu-plus') as HTMLElement
    fireEvent.click(within(menu).getByText('Permission'))
    expect(indicateur().textContent).toContain('Mode Build')
    expect(indicateur().className).toContain('en-change')
  })

  it('Godmode actif : « Mode Auto · Godmode »', async () => {
    await connecter()
    expect(screen.getByText('Mode Auto')).toBeTruthy()
    emettre('godmode', { actif: true, attente: false })
    expect(await screen.findByText('Mode Auto · Godmode')).toBeTruthy()
  })
})

describe('lot 14g : volet action sensible', () => {
  const SENSIBLE = {
    code: "rm -rf /tmp/x",
    langage: 'bash',
    permission: 'auto',
    mode: 'agent',
    sensible: 'suppression en masse',
    extrait: 'rm -rf /tmp/x',
  }

  it('affiche seulement « Action sensible : <raison> » + extrait, sans session ni élévation', async () => {
    vi.mocked(app.Autoriser).mockResolvedValue(undefined)
    await connecter()
    emettre('autorisation_demandee', SENSIBLE)
    const volet = await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })
    expect(volet.textContent).toContain('Action sensible : suppression en masse')
    expect(volet.textContent).toContain('rm -rf /tmp/x')
    expect(volet.textContent).not.toContain('SAM veut écrire')
    expect(within(volet).queryByRole('button', { name: 'Autoriser cette session' })).toBeNull()
    expect(within(volet).queryByRole('button', { name: /Passer en/ })).toBeNull()
    expect(within(volet).getByText('Détails')).toBeTruthy()
    fireEvent.click(within(volet).getByRole('button', { name: 'Autoriser' }))
    expect(app.Autoriser).toHaveBeenCalledWith(true, false, false, false)
  })

  it('même en Plan, une action sensible masque l’élévation et garde Refuser', async () => {
    vi.mocked(app.Autoriser).mockResolvedValue(undefined)
    await connecter()
    emettre('autorisation_demandee', { ...SENSIBLE, permission: 'lecture', extrait: '' })
    const volet = await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })
    expect(volet.textContent).toContain('Action sensible : suppression en masse')
    expect(volet.textContent).not.toContain('SAM veut écrire')
    expect(within(volet).queryByRole('button', { name: /Passer en/ })).toBeNull()
    fireEvent.click(within(volet).getByRole('button', { name: 'Refuser' }))
    expect(app.Autoriser).toHaveBeenCalledWith(false, false, false, false)
  })
})


describe('lot 14h : sessions (ligne active) et ligne de mode', () => {
  it('session en cours en évidence (classe, aria-current) ; sans titre = « Nouvelle session »', async () => {
    vi.mocked(app.ListerSessions).mockResolvedValue([
      { id: 's1', titre: 'Session A', 'modifié': '2026-12-24T10:00:00Z' },
      { id: 's2', titre: '', 'modifié': '2026-12-24T09:00:00Z' },
    ])
    await connecter()
    emettre('session_chargee', { session: 's1', titre: 'Session A', messages: [] })
    await waitFor(() => {
      const actif = document.querySelector('.session-item.actif')
      expect(actif?.getAttribute('aria-current')).toBe('true')
    })
    const actif = document.querySelector('.session-item.actif') as HTMLElement
    expect(within(actif).getByRole('button', { name: 'Session A' })).toBeTruthy()
    expect(within(document.querySelector('.liste-sessions') as HTMLElement).getByText('Nouvelle session')).toBeTruthy()
  })

  it('résumés du matin sur leur page ; un résumé discuté reste dans les discussions', async () => {
    vi.mocked(app.ListerSessions).mockResolvedValue([
      { id: 'd1', titre: 'RAID 5', 'modifié': '2026-12-31T10:00:00Z' },
      { id: 'r1', titre: 'Résumé du matin — 31/12/2026', 'modifié': '2026-12-31T06:00:00Z', resume: true },
      { id: 'r2', titre: 'Résumé du matin — 30/12/2026', 'modifié': '2026-12-30T06:00:00Z', resume: true, discute: true },
    ])
    await connecter()
    const titres = () => [...document.querySelectorAll('.tiroir.ouvert .session-titre')].map((b) => b.textContent)
    fireEvent.click(screen.getByRole('button', { name: 'Parler à SAM' }))
    await waitFor(() => expect(titres()).toEqual(['RAID 5', 'Résumé du matin — 30/12/2026']))
    emettre('resume_pret', { session: 'r1', titre: 'Résumé', discret: true })
    expect(await screen.findByRole('img', { name: '1 nouveauté' })).toBeTruthy()
    fireEvent.click(within(screen.getByRole('navigation', { name: 'Pages' })).getByRole('button', { name: /^Résumé du matin/ }))
    await waitFor(() => expect(app.LireResume).toHaveBeenCalledWith('r1'))
    emettre('ok', {
      resume_page: {
        id: 'r1', titre: 'Résumé du matin — 31/12/2026', date: '2026-12-31',
        priorite: 'Finir le devis', texte: 'Voici le résumé du jour.',
        donnees: {
          date: '2026-12-31', rendez_vous: [], taches: [], retards: [],
          semaine: [], rappels: [], alertes: [], pc: [],
        },
      },
    })
    expect(await screen.findByText('Voici le résumé du jour.')).toBeTruthy()
    expect(screen.queryByRole('dialog', { name: 'Résumés du matin' })).toBeNull()
    expect(document.querySelector('.page-resumes')).toBeTruthy()
  })

  it('Chat | Agent visible et cliquable en compact et pendant un tour, sans couper le tour', async () => {
    await connecter()
    const cb = ecouteurs.get('fenetre:mode')
    expect(cb).toBeTruthy()
    cb!({ mode: 'compact', opacite: 100 })
    await waitFor(() => expect(document.querySelector('.ecran-chat.compact')).toBeTruthy())
    expect(screen.getByRole('button', { name: 'Chat' }).closest('.ligne-mode')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Agent' }).closest('.ligne-mode')).toBeTruthy()

    emettre('tour_debut', {})
    await waitFor(() => expect(document.querySelector('.bouton-arreter')).toBeTruthy())
    const arret = document.querySelector('.bouton-arreter')
    fireEvent.click(screen.getByRole('button', { name: 'Chat' }))
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('mode_agent', 'chat'))
    expect(document.querySelector('.bouton-arreter')).toBe(arret)
  })
})


describe('lot 14h : refus visible dans le chat', () => {
  it('le message de refus apparaît une seule fois, sans couper le tour ni ressembler à une panne', async () => {
    await connecter()
    emettre('tour_debut', {})
    emettre('refus', { message: "Action refusée : ce code n'a pas été exécuté." })
    expect(await screen.findAllByText("Action refusée : ce code n'a pas été exécuté.")).toHaveLength(1)
    expect(document.querySelector('.bloc-refus')).toBeTruthy()
    expect(document.querySelector('.bloc-erreur')).toBeNull()
    expect(document.querySelector('.bouton-arreter')).toBeTruthy()
  })
})

describe('lot 14c : navigateur de SAM en direct', () => {
  function emettreDirect(data: Record<string, unknown>) {
    emettre('navigateur_direct', data)
  }

  it('bloc affiché, mis à jour, agrandi, masqué et disparu à la fin du tour', async () => {
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: '```python\nbrowse navigate "https://sam.test"\n```' })
    emettreDirect({
      etat: 'actif',
      titre: 'Page SAM',
      domaine: 'sam.test',
      image: 'data:image/jpeg;base64,AAAA',
    })
    const bloc = await waitFor(() => {
      const el = document.querySelector('.navigateur-direct') as HTMLElement | null
      expect(el).toBeTruthy()
      return el as HTMLElement
    })
    expect(bloc.textContent).toContain('En direct')
    expect(bloc.textContent).toContain('Page SAM')
    expect(bloc.textContent).toContain('sam.test')
    const img = () => bloc.querySelector('img.direct-image') as HTMLImageElement | null
    expect(img()?.getAttribute('src')).toBe('data:image/jpeg;base64,AAAA')

    emettreDirect({
      etat: 'actif',
      titre: 'Page SAM',
      domaine: 'sam.test',
      image: 'data:image/jpeg;base64,BBBB',
    })
    await waitFor(() => expect(img()?.getAttribute('src')).toBe('data:image/jpeg;base64,BBBB'))

    // cliquer sur l'image ne fait rien
    fireEvent.click(img() as HTMLImageElement)
    expect(document.querySelector('.direct-plein')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Agrandir' }))
    expect(document.querySelector('.direct-plein')).toBeTruthy()
    expect(document.querySelector('.direct-plein img')?.getAttribute('src')).toBe('data:image/jpeg;base64,BBBB')
    fireEvent.click(screen.getByRole('button', { name: 'Fermer' }))
    expect(document.querySelector('.direct-plein')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Masquer' }))
    expect(document.querySelector('.navigateur-direct')).toBeNull()
    expect(app.MasquerDirect).toHaveBeenCalledOnce()

    // un événement tardif reste masqué pour ce tour
    emettreDirect({ etat: 'actif', titre: 'Page SAM', domaine: 'sam.test', image: 'data:image/jpeg;base64,CCCC' })
    expect(document.querySelector('.navigateur-direct')).toBeNull()

    // tour suivant : réaffiché puis disparaît au tour_fin
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    emettre('tour_debut', {})
    emettreDirect({ etat: 'actif', titre: 'Page 2', domaine: 'sam.test', image: 'data:image/jpeg;base64,DDDD' })
    await waitFor(() => expect(document.querySelector('.navigateur-direct')).toBeTruthy())
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    await waitFor(() => expect(document.querySelector('.navigateur-direct')).toBeNull())
  })

  it('plein panneau : Échap le ferme, une demande d’accord aussi', async () => {
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: '```python\nprint(1)\n```' })
    emettreDirect({ etat: 'actif', titre: 'Page', domaine: 'sam.test', image: 'data:image/jpeg;base64,AAAA' })
    fireEvent.click(await screen.findByRole('button', { name: 'Agrandir' }))
    expect(document.querySelector('.direct-plein')).toBeTruthy()
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(document.querySelector('.direct-plein')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Agrandir' }))
    emettre('autorisation_demandee', { langage: 'python', extrait: 'x', texte: 'x' })
    await waitFor(() => expect(document.querySelector('.volet-autorisation')).toBeTruthy())
    expect(document.querySelector('.direct-plein')).toBeNull()
  })

  it('pause handoff : message et image effacée, reprise à l’événement actif suivant', async () => {
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: '```python\nprint(1)\n```' })
    emettreDirect({ etat: 'actif', titre: 'Page', domaine: 'sam.test', image: 'data:image/jpeg;base64,AAAA' })
    await waitFor(() => expect(document.querySelector('img.direct-image')).toBeTruthy())
    emettreDirect({ etat: 'pause', message: 'Pause : à toi de jouer dans Chrome' })
    expect(await screen.findByText('Pause : à toi de jouer dans Chrome')).toBeTruthy()
    expect(document.querySelector('img.direct-image')).toBeNull()
    emettreDirect({ etat: 'actif', titre: 'Page', domaine: 'sam.test', image: 'data:image/jpeg;base64,BBBB' })
    await waitFor(() => expect(document.querySelector('img.direct-image')?.getAttribute('src')).toBe('data:image/jpeg;base64,BBBB'))
  })

  it('mode compact : seulement la ligne « En direct — domaine », un clic ouvre l’image', async () => {
    await connecter()
    const cb = ecouteurs.get('fenetre:mode')
    expect(cb).toBeTruthy()
    cb!({ mode: 'compact', opacite: 100 })
    await waitFor(() => expect(document.querySelector('.ecran-chat.compact')).toBeTruthy())
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: '```python\nprint(1)\n```' })
    emettreDirect({ etat: 'actif', titre: 'Page', domaine: 'sam.test', image: 'data:image/jpeg;base64,AAAA' })
    const ligne = await screen.findByRole('button', { name: 'En direct — sam.test' })
    expect(document.querySelector('img.direct-image')).toBeNull()
    fireEvent.click(ligne)
    expect(document.querySelector('.direct-plein img')?.getAttribute('src')).toBe('data:image/jpeg;base64,AAAA')
    fireEvent.click(screen.getByRole('button', { name: 'Fermer' }))
    expect(document.querySelector('.direct-plein')).toBeNull()
  })

  it('réglage « Voir le navigateur en direct » dans Paramètres › Recherche web', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    fireEvent.click(await screen.findByText('Paramètres'))
    const nav = await screen.findByRole('navigation', { name: 'Sections des paramètres' })
    fireEvent.click(within(nav).getByRole('button', { name: 'Recherche web' }))
    const bouton = await screen.findByRole('button', { name: 'Voir le navigateur en direct' })
    expect(bouton.getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(bouton)
    await waitFor(() => expect(app.ParametresEcrire).toHaveBeenCalledWith('navigateur_direct', false))
    expect(bouton.getAttribute('aria-pressed')).toBe('false')
  })

  it('rien dans une session rechargée', async () => {
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: '```python\nprint(1)\n```' })
    emettreDirect({ etat: 'actif', titre: 'Page', domaine: 'sam.test', image: 'data:image/jpeg;base64,AAAA' })
    await waitFor(() => expect(document.querySelector('.navigateur-direct')).toBeTruthy())
    emettre('session_chargee', { titre: 'Ancienne', messages: [{ role: 'user', content: 'salut' }] })
    await waitFor(() => expect(document.querySelector('.navigateur-direct')).toBeNull())
  })

  it('lot 14d : page.py cité + service actif → bloc monté par sondage, browse reprend l’écran', async () => {
    // Service pas encore démarré au début du tour (tour court) : il
    // apparaît pendant « ouvrir », le sondage borné au tour le voit.
    let serviceActif = false
    vi.mocked(app.EcranPageInfo).mockImplementation(async () =>
      serviceActif
        ? { url: 'ws://127.0.0.1:51234/ecran', jeton: 'jeton-test' }
        : { url: '', jeton: '' },
    )
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', {
      texte: "```python\nPAGE = 'C:\\\\app\\\\src\\\\page.py'\nprint(subprocess.run([sys.executable, PAGE, \"ouvrir\", \"https://sam.test\"], capture_output=True, text=True).stdout)\n```",
    })
    // Service absent : aucun bloc (pas d'écran de chargement fantôme).
    await new Promise((r) => setTimeout(r, 500))
    expect(document.querySelector('.navigateur-direct')).toBeNull()
    serviceActif = true
    const bloc = await waitFor(
      () => {
        const el = document.querySelector('.navigateur-direct') as HTMLElement | null
        expect(el).toBeTruthy()
        return el as HTMLElement
      },
      { timeout: 3000 },
    )
    expect(bloc.textContent).toContain('En direct')
    // SAM passe à browse (REFUS_SITE) : l'événement browse reprend
    // l'écran, image data URL affichée.
    emettreDirect({
      etat: 'actif',
      titre: 'Page browse',
      domaine: 'sam.test',
      image: 'data:image/jpeg;base64,EEEE',
    })
    await waitFor(() =>
      expect(
        document.querySelector('img.direct-image')?.getAttribute('src'),
      ).toBe('data:image/jpeg;base64,EEEE'),
    )
    expect(document.querySelector('.navigateur-direct')?.textContent).toContain('Page browse')
    // Fin de tour : bloc disparu, sondage arrêté.
    emettre('tour_fin', { meta: { repondu: true, code_execute: true, temps: 1 } })
    await waitFor(() => expect(document.querySelector('.navigateur-direct')).toBeNull())
  })

  it('lot 14d : service resté actif sans page.py cité → aucun bloc', async () => {
    vi.mocked(app.EcranPageInfo).mockResolvedValue({
      url: 'ws://127.0.0.1:51234/ecran',
      jeton: 'jeton-test',
    })
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: '```python\nprint(1)\n```' })
    await new Promise((r) => setTimeout(r, 900))
    expect(document.querySelector('.navigateur-direct')).toBeNull()
    expect(app.EcranPageInfo).not.toHaveBeenCalled()
  })

  it('lot 14d : page.py coupé entre deux texte_delta → détecté quand même', async () => {
    vi.mocked(app.EcranPageInfo).mockResolvedValue({
      url: 'ws://127.0.0.1:51234/ecran',
      jeton: 'jeton-test',
    })
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: "PAGE = 'src/pag" })
    emettre('texte_delta', { texte: "e.py'\n" })
    await waitFor(
      () => expect(document.querySelector('.navigateur-direct')).toBeTruthy(),
      { timeout: 3000 },
    )
  })
})

describe('lot 14c : correctifs Conversation (refus et Sources)', () => {
  it('une seule ligne « 1 étape » après un refus, la sortie tardive rejoint le groupe d’avant', async () => {
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: '```python\nprint(1)\n```' })
    emettre('refus', { message: "Action refusée : ce code n'a pas été exécuté." })
    emettre('exec_output', { texte: 'sortie tardive\n' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: true, temps: 1 } })
    expect(await screen.findByText(/Action refusée/)).toBeTruthy()
    expect(screen.getAllByRole('button', { name: /1 étape(?!s)/ })).toHaveLength(1)
    fireEvent.click(screen.getByRole('button', { name: /1 étape(?!s)/ }))
    expect(document.body.textContent).toContain('sortie tardive')
  })

  it('ligne « Sources : » masquée avec pastilles, gardée sans pastille et dans Copier', async () => {
    const ecrire = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText: ecrire } })
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', {
      texte: '```python\nbrowse navigate https://a.fr\n```\n\nSources : a.fr, b.fr\n\nRéponse finale.',
    })
    emettre('tour_fin', { meta: { repondu: true, code_execute: true, temps: 1 } })
    expect(await screen.findByText('Réponse finale.')).toBeTruthy()
    expect(document.querySelector('.rangee-sources')).toBeTruthy()
    expect(document.querySelector('.bloc-assistant')?.textContent).not.toContain('Sources :')
    expect(document.querySelector('.bloc-assistant')?.textContent).not.toContain('a.fr, b.fr')
    fireEvent.click(screen.getByRole('button', { name: 'Copier la réponse' }))
    expect(ecrire).toHaveBeenCalledWith(expect.stringContaining('Sources : a.fr, b.fr'))
  })

  it('ligne « Sources : » gardée sans pastille', async () => {
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: 'Sources : a.fr, b.fr\n\nRéponse sans pastille.' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    expect(await screen.findByText('Réponse sans pastille.')).toBeTruthy()
    expect(document.querySelector('.rangee-sources')).toBeNull()
    expect(document.querySelector('.bloc-assistant')?.textContent).toContain('Sources : a.fr, b.fr')
  })
})

describe('lot 14j-1 : fichiers, aperçu et « Ouvrir avec »', () => {
  let deposer: ((chemins: string[]) => void) | null = null
  beforeEach(() => {
    deposer = null
    vi.mocked(surDepotFichiers).mockImplementation((cb: (chemins: string[]) => void) => {
      deposer = cb
      return () => undefined
    })
    vi.mocked(app.ApercuFichier).mockReset()
    vi.mocked(app.TelechargerFichier).mockReset()
    vi.mocked(app.OuvrirAvec).mockReset()
    vi.mocked(app.AfficherDansDossier).mockReset()
  })

  async function joindre(infos: Array<Record<string, unknown>>) {
    vi.mocked(app.DecrireFichiers).mockResolvedValue(infos as never)
    await connecter()
    act(() => deposer?.(infos.map((i) => String(i.chemin))))
    await waitFor(() => expect(app.DecrireFichiers).toHaveBeenCalled())
  }

  it('barre : vignettes images (loading lazy, taille réservée) et cartes, clic = aperçu', async () => {
    vi.mocked(app.ApercuFichier).mockResolvedValue({
      nom: 'photo.png', taille: 2000, type: 'image',
    })
    await joindre([
      { id: 'p1', nom: 'photo.png', chemin: 'C:\\photo.png', taille: 2000 },
      { id: 'p2', nom: 'devis.pdf', chemin: 'C:\\devis.pdf', taille: 2048 },
    ])
    const img = await waitFor(() => {
      const el = document.querySelector('.piece-vignette-img') as HTMLImageElement | null
      expect(el).toBeTruthy()
      return el as HTMLImageElement
    })
    expect(img.getAttribute('src')).toBe('/fichier/p1')
    expect(img.getAttribute('loading')).toBe('lazy')
    expect(document.querySelector('.pieces-jointes')).toBeTruthy()
    expect(screen.getByText('devis.pdf')).toBeTruthy()
    // clic vignette → aperçu
    fireEvent.click(screen.getByRole('button', { name: 'Aperçu photo.png' }))
    const dlg = await screen.findByRole('dialog', { name: 'Aperçu photo.png' })
    expect(within(dlg).getByRole('button', { name: 'Télécharger' })).toBeTruthy()
    expect(within(dlg).queryByRole('button', { name: 'Copier' })).toBeNull() // rien à copier d'une image
    expect(within(dlg).queryByText(/Chargement/)).toBeNull()
    const aprecuImg = await waitFor(() => {
      const el = dlg.querySelector('img.apercu-image') as HTMLImageElement | null
      expect(el).toBeTruthy()
      return el as HTMLImageElement
    })
    expect(aprecuImg.getAttribute('src')).toBe('/fichier/p1')
    // zoom
    fireEvent.click(within(dlg).getByRole('button', { name: 'Zoom avant' }))
    expect(aprecuImg.style.transform).toContain('scale(1.25)')
    // fermer et focus rendu
    const fermer = within(dlg).getByRole('button', { name: 'Fermer' })
    fireEvent.click(fermer)
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Aperçu photo.png' })).toBeNull())
  })

  it('une image puis plusieurs images dans le message ; +N au-delà de 6 ; bloc caché, gardé pour Relancer', async () => {
    const infos = [
      { id: 'i1', nom: 'un.png', chemin: 'C:\\un.png', taille: 100 },
      { id: 'i2', nom: 'deux.png', chemin: 'C:\\deux.png', taille: 100 },
      { id: 'i3', nom: 'trois.png', chemin: 'C:\\trois.png', taille: 100 },
      { id: 'i4', nom: 'quatre.png', chemin: 'C:\\quatre.png', taille: 100 },
      { id: 'i5', nom: 'cinq.png', chemin: 'C:\\cinq.png', taille: 100 },
      { id: 'i6', nom: 'six.png', chemin: 'C:\\six.png', taille: 100 },
      { id: 'i7', nom: 'sept.png', chemin: 'C:\\sept.png', taille: 100 },
      { id: 'i8', nom: 'huit.png', chemin: 'C:\\huit.png', taille: 100 },
      { id: 'd1', nom: 'notes.txt', chemin: 'C:\\notes.txt', taille: 20 },
    ]
    await joindre(infos)
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Regarde ces images' } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    await waitFor(() => expect(document.querySelector('.bulle-fichiers')).toBeTruthy())
    const bulle = document.querySelector('.bulle-utilisateur') as HTMLElement
    expect(bulle.textContent).toContain('Regarde ces images')
    expect(bulle.textContent).not.toContain('Fichiers joints par l')
    expect(bulle.querySelectorAll('.images-message img').length).toBe(6)
    expect(bulle.textContent).toContain('+2')
    expect(bulle.textContent).toContain('notes.txt')
    expect(bulle.querySelector('.images-message img')?.getAttribute('loading')).toBe('lazy')
    // Relancer garde le bloc brut dans la question
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: 'Réponse prête.' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    await screen.findByText('Réponse prête.')
    vi.mocked(app.EnvoyerMessage).mockClear()
    fireEvent.click(screen.getByRole('button', { name: 'Relancer' }))
    const renvoye = vi.mocked(app.EnvoyerMessage).mock.calls.at(-1)?.[0] ?? ''
    expect(renvoye).toContain('[Fichiers joints par l\'utilisateur')
    expect(renvoye).toContain('- "C:\\un.png"')
    expect(renvoye).toContain('- "C:\\notes.txt"')
  })

  it('session rouverte : même rendu, bloc exact masqué, texte ressemblant laissé tel quel', async () => {
    await connecter()
    vi.mocked(app.DecrireFichiers).mockResolvedValue([
      { id: 'r1', nom: 'photo.png', chemin: 'C:\\photo.png', taille: 100 },
    ] as never)
    const exact = 'Analyse\n\n[Fichiers joints par l\'utilisateur — ouvre-les et lis-les avant de répondre ; si un fichier est illisible, dis-le au lieu d’inventer :\n- "C:\\photo.png"]'
    emettre('session_chargee', {
      session: 's1',
      messages: [
        { role: 'user', content: exact },
        { role: 'user', content: 'Fichiers joints : C:\\photo.png' },
      ],
    })
    await waitFor(() => expect(app.DecrireFichiers).toHaveBeenCalledWith(['C:\\photo.png']))
    await waitFor(() => {
      const img = document.querySelector('.bulle-fichiers img') as HTMLImageElement | null
      expect(img).toBeTruthy()
      expect(img?.getAttribute('src')).toBe('/fichier/r1')
    })
    const bulles = document.querySelectorAll('.bulle-utilisateur')
    expect(bulles[0]?.textContent).toContain('Analyse')
    expect(bulles[0]?.textContent).not.toContain('Fichiers joints')
    expect(bulles[1]?.textContent).toContain('Fichiers joints : C:\\photo.png')
  })

  it('aperçu texte : lignes numérotées, coloration, HTML/SVG jamais exécutés, clavier et clic dehors', async () => {
    vi.mocked(app.ApercuFichier).mockResolvedValue({
      nom: 'page.html', taille: 50, type: 'texte', texte: '<script>alert(1)</script>\nconst x = 1',
    })
    await joindre([{ id: 'h1', nom: 'page.html', chemin: 'C:\\page.html', taille: 50 }])
    const bouton = screen.getByRole('button', { name: 'Aperçu page.html' }).closest('.piece-carte-bouton') as HTMLElement
      ?? screen.getByRole('button', { name: 'Aperçu page.html' })
    bouton.focus()
    fireEvent.click(screen.getByRole('button', { name: 'Aperçu page.html' }))
    const dlg = await screen.findByRole('dialog', { name: 'Aperçu page.html' })
    await waitFor(() => expect(dlg.querySelectorAll('.apercu-ligne').length).toBe(2))
    expect(dlg.querySelector('script')).toBeNull()
    expect(dlg.textContent).toContain('<script>alert(1)</script>')
    expect(dlg.querySelector('.apercu-ligne-numero')?.textContent).toBe('1')
    const ecrire = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText: ecrire } })
    fireEvent.click(within(dlg).getByRole('button', { name: 'Copier' }))
    expect(ecrire).toHaveBeenCalledWith('<script>alert(1)</script>\nconst x = 1')
    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(document.activeElement).toBe(bouton)
    // clic dehors
    fireEvent.click(screen.getByRole('button', { name: 'Aperçu page.html' }))
    const dlg2 = await screen.findByRole('dialog', { name: 'Aperçu page.html' })
    fireEvent.mouseDown(dlg2.parentElement as HTMLElement)
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })

  it('exécutable : pas d’Ouvrir avec, seulement Afficher dans le dossier', async () => {
    vi.mocked(app.ApercuFichier).mockResolvedValue({ nom: 'outil.EXE', taille: 10, type: 'autre', executable: true })
    await joindre([{ id: 'e1', nom: 'outil.EXE', chemin: 'C:\\outil.EXE', taille: 10, executable: true }])
    expect(screen.queryByRole('button', { name: 'Ouvrir avec' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Aperçu outil.EXE' }))
    const dlg = await screen.findByRole('dialog', { name: 'Aperçu outil.EXE' })
    await waitFor(() => expect(within(dlg).queryByRole('button', { name: 'Ouvrir avec' })).toBeNull())
    fireEvent.click(within(dlg).getByRole('button', { name: 'Afficher dans le dossier' }))
    expect(app.AfficherDansDossier).toHaveBeenCalledWith('e1')
    fireEvent.click(within(dlg).getByRole('button', { name: 'Fermer' }))
  })

  it('mode compact : aperçu disponible', async () => {
    await connecter()
    const cb = ecouteurs.get('fenetre:mode')
    cb?.({ mode: 'compact', opacite: 100 })
    await waitFor(() => expect(document.querySelector('.ecran-chat.compact')).toBeTruthy())
    vi.mocked(app.ApercuFichier).mockResolvedValue({ nom: 'notes.txt', taille: 5, type: 'texte', texte: 'salut' })
    // émission directe d'un message utilisateur avec pièce déjà connue
    vi.mocked(app.DecrireFichiers).mockResolvedValue([{ id: 'c1', nom: 'notes.txt', chemin: 'C:\\notes.txt', taille: 5 }] as never)
    emettre('ok', { session: 's' })
    vi.mocked(app.DecrireFichiers).mockResolvedValue([{ id: 'c1', nom: 'notes.txt', chemin: 'C:\\notes.txt', taille: 5 }] as never)
    emettre('session_chargee', {
      messages: [{ role: 'user', content: 'Lis\n\n[Fichiers joints par l\'utilisateur — ouvre-les et lis-les avant de répondre ; si un fichier est illisible, dis-le au lieu d’inventer :\n- "C:\\notes.txt"]' }],
    })
    const bouton = await screen.findByRole('button', { name: 'Aperçu notes.txt' })
    fireEvent.click(bouton)
    expect(await screen.findByRole('dialog', { name: 'Aperçu notes.txt' })).toBeTruthy()
  })

  it('aperçu : trop grand, Télécharger et Ouvrir avec', async () => {
    vi.mocked(app.ApercuFichier).mockResolvedValue({ nom: 'big.pdf', taille: 7000000, type: 'pdf', tropGrand: true })
    await joindre([{ id: 'b1', nom: 'big.pdf', chemin: 'C:\\big.pdf', taille: 7000000 }])
    fireEvent.click(screen.getByRole('button', { name: 'Aperçu big.pdf' }))
    const dlg = await screen.findByRole('dialog', { name: 'Aperçu big.pdf' })
    expect(await within(dlg).findByText('Trop grand pour l’aperçu')).toBeTruthy()
    expect(within(dlg).getByRole('button', { name: 'Ouvrir avec' })).toBeTruthy()
    fireEvent.click(within(dlg).getByRole('button', { name: 'Télécharger' }))
    expect(app.TelechargerFichier).toHaveBeenCalledWith('b1')
    fireEvent.click(within(dlg).getByRole('button', { name: 'Ouvrir avec' }))
    expect(app.OuvrirAvec).toHaveBeenCalledWith('b1')
  })

  it('aperçu PDF : lecteur intégré et repli Ouvrir avec', async () => {
    vi.mocked(app.ApercuFichier).mockResolvedValue({ nom: 'doc.pdf', taille: 100, type: 'pdf' })
    await joindre([{ id: 'pdf1', nom: 'doc.pdf', chemin: 'C:\\doc.pdf', taille: 100 }])
    fireEvent.click(screen.getByRole('button', { name: 'Aperçu doc.pdf' }))
    const dlg = await screen.findByRole('dialog', { name: 'Aperçu doc.pdf' })
    await waitFor(() => expect(dlg.querySelector('iframe.apercu-pdf')?.getAttribute('src')).toBe('/fichier/pdf1'))
    expect(within(dlg).getByRole('button', { name: 'Ouvrir avec' })).toBeTruthy()
  })

  it('aperçu Word/Excel : pas d’aperçu, carte Ouvrir avec', async () => {
    vi.mocked(app.ApercuFichier).mockResolvedValue({ nom: 'lettre.docx', taille: 100, type: 'autre' })
    await joindre([{ id: 'w1', nom: 'lettre.docx', chemin: 'C:\\lettre.docx', taille: 100 }])
    fireEvent.click(screen.getByRole('button', { name: 'Aperçu lettre.docx' }))
    const dlg = await screen.findByRole('dialog', { name: 'Aperçu lettre.docx' })
    expect(await within(dlg).findByText(/Aperçu indisponible/)).toBeTruthy()
    expect(within(dlg).getByRole('button', { name: 'Ouvrir avec' })).toBeTruthy()
  })

  it('aperçu introuvable : carte grise', async () => {
    vi.mocked(app.ApercuFichier).mockResolvedValue({ nom: 'disparu.png', taille: 0, type: 'introuvable', erreur: 'Fichier introuvable' })
    await joindre([{ id: 'x1', nom: 'disparu.png', chemin: 'C:\\disparu.png', taille: 0 }])
    fireEvent.click(screen.getByRole('button', { name: 'Aperçu disparu.png' }))
    const dlg = await screen.findByRole('dialog', { name: 'Aperçu disparu.png' })
    expect(await within(dlg).findByText('Fichier introuvable')).toBeTruthy()
  })
  it('cadre En direct : « Chargement de la page… » puis remplacé par l’image', async () => {
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: '```python\nbrowse navigate "https://sam.test"\n```' })
    emettre('navigateur_direct', { etat: 'actif', titre: 'Page', domaine: 'sam.test', image: '' })
    expect(await screen.findByText('Chargement de la page…')).toBeTruthy()
    emettre('navigateur_direct', { etat: 'actif', titre: 'Page', domaine: 'sam.test', image: 'data:image/jpeg;base64,AAAA' })
    await waitFor(() => expect(screen.queryByText('Chargement de la page…')).toBeNull())
    expect(document.querySelector('img.direct-image')?.getAttribute('src')).toBe('data:image/jpeg;base64,AAAA')
  })

  it('plusieurs images dans le message : aperçu avec flèches', async () => {
    vi.mocked(app.ApercuFichier).mockResolvedValue({ nom: 'un.png', taille: 100, type: 'image' })
    await joindre([
      { id: 'a1', nom: 'un.png', chemin: 'C:\\un.png', taille: 100 },
      { id: 'a2', nom: 'deux.png', chemin: 'C:\\deux.png', taille: 100 },
    ])
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Deux images' } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    await waitFor(() => expect(document.querySelector('.bulle-fichiers')).toBeTruthy())
    fireEvent.click(await screen.findByRole('button', { name: 'Aperçu un.png' }))
    const dlg = await screen.findByRole('dialog', { name: 'Aperçu un.png' })
    await waitFor(() => expect(dlg.querySelector('img.apercu-image')?.getAttribute('src')).toBe('/fichier/a1'))
    expect(within(dlg).getByText('1 / 2')).toBeTruthy()
    fireEvent.click(within(dlg).getByRole('button', { name: 'Image suivante' }))
    await waitFor(() => expect(within(dlg).getByText('2 / 2')).toBeTruthy())
    await waitFor(() => expect(dlg.querySelector('img.apercu-image')?.getAttribute('src')).toBe('/fichier/a2'))
  })

})

describe('lot 14j-2 : carte « fichier » de SAM', () => {
  beforeEach(() => {
    vi.mocked(app.DecrireFichiers).mockReset()
    vi.mocked(app.ApercuFichier).mockReset()
    vi.mocked(app.TelechargerFichier).mockReset()
    vi.mocked(app.OuvrirAvec).mockReset()
    vi.mocked(app.AfficherDansDossier).mockReset()
  })

  it('pendant l’écriture : nom en attente ; après tour_fin : carte complète et aperçu', async () => {
    await connecter()
    const chemin = 'C:\\Users\\SAV\\rapport.pdf'
    vi.mocked(app.DecrireFichiers).mockResolvedValue([
      { id: 'f1', nom: 'rapport.pdf', chemin, taille: 1234 },
    ] as never)
    vi.mocked(app.ApercuFichier).mockResolvedValue({ nom: 'rapport.pdf', taille: 1234, type: 'pdf' })
    emettre('tour_debut', {})
    emettre('texte_delta', {
      texte: 'Je crée le rapport.\n\n:::carte {"type":"fichier","chemin":"C:\\Users\\SAV\\rapport.pdf"} :::',
    })
    expect(await screen.findByText('rapport.pdf')).toBeTruthy()
    expect(document.querySelector('.carte-fichier-en-attente')?.textContent).toContain('Fichier en attente')
    expect(document.body.textContent).not.toContain(':::carte')
    // pas encore de vrai composant de fichier pendant l'écriture
    expect(screen.queryByRole('button', { name: 'Aperçu rapport.pdf' })).toBeNull()

    emettre('tour_fin', { meta: { repondu: true, code_execute: true, temps: 1 }, fichiers: [chemin] })
    await waitFor(() => expect(app.DecrireFichiers).toHaveBeenCalledWith([chemin]))
    const bouton = await screen.findByRole('button', { name: 'Aperçu rapport.pdf' })
    expect(document.querySelector('.carte-fichier-en-attente')).toBeNull()
    expect(screen.getByRole('button', { name: 'Ouvrir avec' })).toBeTruthy()
    fireEvent.click(bouton)
    const dlg = await screen.findByRole('dialog', { name: 'Aperçu rapport.pdf' })
    await waitFor(() => expect(dlg.querySelector('iframe.apercu-pdf')?.getAttribute('src')).toBe('/fichier/f1'))
    fireEvent.click(within(dlg).getByRole('button', { name: 'Fermer' }))
  })

  it('carte introuvable ou refusée : carte grise « Fichier introuvable »', async () => {
    await connecter()
    const chemin = 'C:\\Users\\SAV\\disparu.pdf'
    vi.mocked(app.DecrireFichiers).mockResolvedValue([
      { nom: 'disparu.pdf', chemin, taille: 0, erreur: 'chemin non autorisé' },
    ] as never)
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: ':::carte {"type":"fichier","chemin":"C:\\Users\\SAV\\disparu.pdf"} :::' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 }, fichiers: [chemin] })
    expect(await screen.findByText('Fichier introuvable')).toBeTruthy()
    expect(document.querySelector('.carte-fichier-introuvable')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Aperçu disparu.pdf' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Ouvrir avec' })).toBeNull()
  })

  it('session rouverte : même carte depuis un message assistant (carte utilisateur ignorée)', async () => {
    await connecter()
    const chemin = 'C:\\Users\\SAV\\notes.csv'
    vi.mocked(app.DecrireFichiers).mockResolvedValue([
      { id: 'c1', nom: 'notes.csv', chemin, taille: 20 },
    ] as never)
    emettre('session_chargee', {
      messages: [
        { role: 'user', content: ':::carte {"type":"fichier","chemin":"C:\\Users\\SAV\\user.pdf"} :::' },
        { role: 'assistant', content: 'Voici :\n:::carte {"type":"fichier","chemin":"C:\\Users\\SAV\\notes.csv"} :::' },
      ],
    })
    const bouton = await screen.findByRole('button', { name: 'Aperçu notes.csv' })
    expect(bouton).toBeTruthy()
    // seul le chemin assistant est résolu (pas la carte du message utilisateur)
    expect(app.DecrireFichiers).toHaveBeenCalledWith([chemin])
    expect(screen.queryByRole('button', { name: 'Aperçu user.pdf' })).toBeNull()
  })

  it('exécutable : Afficher dans le dossier seulement', async () => {
    await connecter()
    const chemin = 'C:\\Users\\SAV\\outil.exe'
    vi.mocked(app.DecrireFichiers).mockResolvedValue([
      { id: 'e1', nom: 'outil.exe', chemin, taille: 10, executable: true },
    ] as never)
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: ':::carte {"type":"fichier","chemin":"C:\\Users\\SAV\\outil.exe"} :::' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 }, fichiers: [chemin] })
    await screen.findByRole('button', { name: 'Aperçu outil.exe' })
    expect(screen.queryByRole('button', { name: 'Ouvrir avec' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Afficher dans le dossier' }))
    expect(app.AfficherDansDossier).toHaveBeenCalledWith('e1')
  })
})

describe('lot 14k : médias, YouTube et lecture automatique', () => {
  it('lire:true : lecture auto après un tour en direct, jamais à la réouverture', async () => {
    vi.mocked(app.DecrireFichiers).mockReset()
    vi.mocked(app.MediaUrl).mockReset().mockResolvedValue({ valeur: 'http://127.0.0.1:4321/media/m1' })
    const play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(() => Promise.resolve())
    const pause = vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined)
    await connecter()
    const chemin = 'C:\\Users\\SAV\\film.mp4'
    vi.mocked(app.DecrireFichiers).mockResolvedValue([
      { id: 'm1', nom: 'film.mp4', chemin, taille: 1000 },
    ] as never)
    emettre('tour_debut', {})
    emettre('texte_delta', {
      texte: ':::carte {"type":"fichier","chemin":"C:\\\\Users\\\\SAV\\\\film.mp4","lire":true} :::',
    })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 }, fichiers: [chemin] })
    await waitFor(() => expect(app.MediaUrl).toHaveBeenCalledWith('m1'))
    await waitFor(() => expect(document.querySelector('video.lecteur-video-element')).toBeTruthy())
    await waitFor(() => expect(play).toHaveBeenCalled())
    expect(document.querySelector('video')?.getAttribute('src')).toBe('http://127.0.0.1:4321/media/m1')
    play.mockClear()
    pause.mockClear()

    // Session rouverte : lecteur présent, aucune lecture automatique.
    emettre('session_chargee', {
      messages: [{ role: 'assistant', content: ':::carte {"type":"fichier","chemin":"C:\\\\Users\\\\SAV\\\\film.mp4","lire":true} :::' }],
    })
    await waitFor(() => expect(document.querySelector('video.lecteur-video-element')).toBeTruthy())
    await waitFor(() => expect(app.DecrireFichiers).toHaveBeenCalledWith([chemin]))
    await waitFor(() => expect(app.MediaUrl).toHaveBeenCalled())
    expect(play).not.toHaveBeenCalled()
  })

  it('YouTube : id invalide ignoré ; session rouverte sans iframe ni connexion', async () => {
    vi.mocked(app.YoutubeUrl).mockReset().mockResolvedValue({ valeur: 'http://localhost:4321/youtube/dQw4w9WgXcQ' })
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: ':::carte {"type":"youtube","id":"court","titre":"Mauvais"} :::' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    await waitFor(() => expect(document.querySelector('.bloc-message')).toBeTruthy())
    expect(document.body.textContent).not.toContain('Mauvais')
    expect(document.querySelector('iframe')).toBeNull()
    expect(app.YoutubeUrl).not.toHaveBeenCalled()

    emettre('session_chargee', {
      messages: [{
        role: 'assistant',
        content: ':::carte {"type":"youtube","id":"dQw4w9WgXcQ","titre":"Ma vidéo","lire":true} :::',
      }],
    })
    expect(await screen.findByRole('button', { name: 'Lire' })).toBeTruthy()
    expect(document.querySelector('iframe')).toBeNull()
    expect(app.YoutubeUrl).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Ouvrir sur YouTube' })).toBeTruthy()
  })

  it('YouTube : lecture auto après un tour en direct, bouton Ouvrir sur YouTube', async () => {
    vi.mocked(app.YoutubeUrl).mockReset().mockResolvedValue({ valeur: 'http://localhost:4321/youtube/dQw4w9WgXcQ' })
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', {
      texte: ':::carte {"type":"youtube","id":"dQw4w9WgXcQ","titre":"Clip","lire":true} :::',
    })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    await waitFor(() => expect(app.YoutubeUrl).toHaveBeenCalledWith('dQw4w9WgXcQ', expect.any(String)))
    const iframe = await waitFor(() => {
      const f = document.querySelector('iframe.youtube-iframe') as HTMLIFrameElement | null
      expect(f).toBeTruthy()
      return f as HTMLIFrameElement
    })
    expect(iframe.getAttribute('src')).toBe('http://localhost:4321/youtube/dQw4w9WgXcQ')
    fireEvent.click(screen.getByRole('button', { name: 'Ouvrir sur YouTube' }))
    expect(app.OuvrirLien).toHaveBeenCalledWith('https://www.youtube.com/watch?v=dQw4w9WgXcQ')
  })

  it('changement de session : arrête le son du lecteur', async () => {
    vi.mocked(app.DecrireFichiers).mockReset()
    vi.mocked(app.MediaUrl).mockReset().mockResolvedValue({ valeur: 'http://127.0.0.1:4321/media/m1' })
    vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(() => Promise.resolve())
    const pause = vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined)
    await connecter()
    const chemin = 'C:\\Users\\SAV\\film.mp4'
    vi.mocked(app.DecrireFichiers).mockResolvedValue([
      { id: 'm1', nom: 'film.mp4', chemin, taille: 1000 },
    ] as never)
    emettre('session_chargee', {
      messages: [{ role: 'assistant', content: ':::carte {"type":"fichier","chemin":"C:\\\\Users\\\\SAV\\\\film.mp4"} :::' }],
    })
    const video = await waitFor(() => {
      const v = document.querySelector('video.lecteur-video-element') as HTMLVideoElement | null
      expect(v).toBeTruthy()
      return v as HTMLVideoElement
    })
    fireEvent.play(video)
    pause.mockClear()
    emettre('session_chargee', { messages: [] })
    await waitFor(() => expect(pause).toHaveBeenCalled())
    expect(document.querySelector('video')).toBeNull()
  })

  it('bouton Lire dans VLC absent si VLC manque', async () => {
    vi.mocked(app.VlcDisponible).mockResolvedValue(false)
    vi.mocked(app.DecrireFichiers).mockReset()
    vi.mocked(app.MediaUrl).mockReset().mockResolvedValue({ valeur: 'http://127.0.0.1:4321/media/m1' })
    await connecter()
    const chemin = 'C:\\Users\\SAV\\film.mp4'
    vi.mocked(app.DecrireFichiers).mockResolvedValue([
      { id: 'm1', nom: 'film.mp4', chemin, taille: 1000 },
    ] as never)
    emettre('session_chargee', {
      messages: [{ role: 'assistant', content: ':::carte {"type":"fichier","chemin":"C:\\\\Users\\\\SAV\\\\film.mp4"} :::' }],
    })
    await waitFor(() => expect(document.querySelector('video')).toBeTruthy())
    expect(screen.queryByRole('button', { name: 'Lire dans VLC' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Ouvrir avec' })).toBeTruthy()
  })
})

describe('lot 14l : bouton Écouter, lecture automatique et arrêts', () => {
  class FausseUtterance {
    text: string
    voice: unknown = null
    lang = ''
    rate = 1
    onend: (() => void) | null = null
    onerror: ((e: { error?: string }) => void) | null = null
    constructor(text: string) { this.text = text }
  }
  function installerVoix() {
    const synth = {
      spoken: [] as FausseUtterance[],
      pauses: 0, resumes: 0, cancels: 0,
      getVoices() {
        return [
          { name: 'Hortense', lang: 'fr-FR', localService: true },
          { name: 'Élodie', lang: 'fr-CA', localService: true },
        ]
      },
      speak(u: FausseUtterance) { this.spoken.push(u) },
      cancel() { this.cancels += 1 },
      pause() { this.pauses += 1 },
      resume() { this.resumes += 1 },
      addEventListener() { /* ignoré */ },
    }
    Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true, writable: true })
    Object.defineProperty(window, 'SpeechSynthesisUtterance', { value: FausseUtterance, configurable: true, writable: true })
    return synth
  }
  afterEach(() => {
    try { delete (window as unknown as { speechSynthesis?: unknown }).speechSynthesis } catch { /* ignoré */ }
    try { delete (window as unknown as { SpeechSynthesisUtterance?: unknown }).SpeechSynthesisUtterance } catch { /* ignoré */ }
  })

  it('bouton Écouter absent pendant le flux, puis Écouter → Pause/Arrêter → Reprendre/Arrêter → Écouter', async () => {
    const synth = installerVoix()
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: 'Bonjour le monde.' })
    expect(screen.queryByRole('button', { name: 'Écouter' })).toBeNull()
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    const ecouter = await screen.findByRole('button', { name: 'Écouter' })
    fireEvent.click(ecouter)
    expect(synth.spoken.length).toBe(1)
    expect(synth.spoken[0]?.text).toContain('Bonjour le monde')
    expect(await screen.findByRole('button', { name: 'Pause' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Arrêter' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Écouter' })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
    expect(synth.pauses).toBe(1)
    const reprendre = await screen.findByRole('button', { name: 'Reprendre' })
    expect(screen.getByRole('button', { name: 'Arrêter' })).toBeTruthy()
    const reprises = synth.resumes
    fireEvent.click(reprendre)
    expect(synth.resumes).toBe(reprises + 1)
    expect(await screen.findByRole('button', { name: 'Pause' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Arrêter' }))
    expect(synth.cancels).toBeGreaterThan(0)
    expect(await screen.findByRole('button', { name: 'Écouter' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Pause' })).toBeNull()
  })

  it('mode compact : le bouton Écouter est présent', async () => {
    installerVoix()
    await connecter()
    const cb = ecouteurs.get('fenetre:mode')
    cb?.({ mode: 'compact', opacite: 100 })
    await waitFor(() => expect(document.querySelector('.ecran-chat.compact')).toBeTruthy())
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: 'Bonjour en compact.' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    expect(await screen.findByRole('button', { name: 'Écouter' })).toBeTruthy()
  })

  it('lecture auto seulement en direct, jamais session rouverte/erreur/refus/arrêt/média auto', async () => {
    installerVoix()
    vi.mocked(app.ParametresLire).mockResolvedValue({
      ...PARAMETRES_DEFAUT, voix_auto: true, voix_nom: 'Élodie', voix_vitesse: 1.2,
    })
    await connecter()
    const synth = (window as unknown as { speechSynthesis: { spoken: FausseUtterance[] } }).speechSynthesis
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: 'Réponse à lire.' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    await waitFor(() => expect(synth.spoken.length).toBe(1))
    expect(synth.spoken[0]?.text).toContain('Réponse à lire')
    expect(synth.spoken[0]?.rate).toBe(1.2)
    expect((synth.spoken[0]?.voice as { name?: string }).name).toBe('Élodie')

    // Session rouverte : rien.
    const avant = synth.spoken.length
    emettre('session_chargee', {
      messages: [{ role: 'assistant', content: 'Réponse à lire.' }],
    })
    await waitFor(() => expect(document.body.textContent).toContain('Réponse à lire'))
    expect(synth.spoken.length).toBe(avant)

    // Erreur pendant le tour : rien.
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: 'Réponse erreur.' })
    emettre('erreur', { message: 'boom' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    expect(synth.spoken.length).toBe(avant)

    // Refus : rien.
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: 'Réponse refus.' })
    emettre('refus', { message: 'Action refusée' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    expect(synth.spoken.length).toBe(avant)

    // Tour arrêté : rien.
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: 'Réponse arrêtée.' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1, arrete: true } })
    expect(synth.spoken.length).toBe(avant)

    // Une carte média lance déjà : pas de voix.
    const chemin = 'C:\\film.mp4'
    vi.mocked(app.DecrireFichiers).mockResolvedValue([
      { id: 'm1', nom: 'film.mp4', chemin, taille: 100 },
    ] as never)
    vi.mocked(app.MediaUrl).mockResolvedValue({ valeur: 'http://127.0.0.1:4321/media/m1' })
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: ':::carte {"type":"fichier","chemin":"C:\\\\film.mp4","lire":true} :::' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 }, fichiers: [chemin] })
    await waitFor(() => expect(app.DecrireFichiers).toHaveBeenCalledWith([chemin]))
    expect(synth.spoken.length).toBe(avant)
  })

  it('tour avec code exécuté : seule la réponse affichée est lue, en auto et au bouton', async () => {
    installerVoix()
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, voix_auto: true })
    await connecter()
    const synth = (window as unknown as { speechSynthesis: { spoken: FausseUtterance[] } }).speechSynthesis
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: '```python\n# Étape : Cherche\nprint(1)\n```\nVoici ta réponse.' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: true, temps: 1 } })
    await waitFor(() => expect(synth.spoken.map((u) => u.text)).toEqual(['Voici ta réponse.']))
    fireEvent.click(await screen.findByRole('button', { name: 'Arrêter' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Écouter' }))
    expect(synth.spoken.map((u) => u.text)).toEqual(['Voici ta réponse.', 'Voici ta réponse.'])
  })

  it('carte voix : lue même si voix_auto est non, invisible, rien à la réouverture', async () => {
    const synth = installerVoix()
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', {
      texte: 'Voici la réponse.\n:::carte {"type":"voix","inconnu":1} :::',
    })
    expect(document.body.textContent).not.toContain(':::carte')
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    await waitFor(() => expect(synth.spoken.length).toBe(1))
    expect(synth.spoken[0]?.text).toContain('Voici la réponse')
    expect(document.body.textContent).not.toContain('inconnu')
    expect(document.querySelector('.code-bloc')).toBeNull()
    const avant = synth.spoken.length
    emettre('session_chargee', {
      messages: [{ role: 'assistant', content: 'Voici.\n:::carte {"type":"voix"} :::' }],
    })
    await waitFor(() => expect(document.body.textContent).toContain('Voici.'))
    expect(synth.spoken.length).toBe(avant)
    expect(document.body.textContent).not.toContain(':::carte')
  })

  it('arrêts immédiats : envoi, micro, Échap, changement de session, démontage', async () => {
    const synth = installerVoix()
    vi.mocked(app.StatutDictee).mockResolvedValue({ disponible: true })
    vi.mocked(app.DicteeDemarrer).mockResolvedValue({})
    vi.mocked(app.DicteeArreter).mockResolvedValue({ texte: '' })
    await connecter()
    emettre('tour_debut', {})
    emettre('texte_delta', { texte: 'À lire.' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    const ecouter = await screen.findByRole('button', { name: 'Écouter' })

    // Envoi d'un message.
    fireEvent.click(ecouter)
    expect(synth.spoken.length).toBe(1)
    const avantEnvoi = synth.cancels
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Bonjour' } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    await waitFor(() => expect(synth.cancels).toBeGreaterThan(avantEnvoi))
    expect(await screen.findByRole('button', { name: 'Écouter' })).toBeTruthy()

    // Micro (Dicter).
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    fireEvent.click(await screen.findByRole('button', { name: 'Écouter' }))
    const avantMicro = synth.cancels
    fireEvent.click(screen.getByRole('button', { name: 'Dicter au micro' }))
    await waitFor(() => expect(synth.cancels).toBeGreaterThan(avantMicro))
    expect(app.DicteeDemarrer).toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Arrêter la dictée' }))

    // Échap.
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Écouter' })).toBeTruthy())
    fireEvent.click(screen.getByRole('button', { name: 'Écouter' }))
    const avantEchap = synth.cancels
    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => expect(synth.cancels).toBeGreaterThan(avantEchap))
    expect(await screen.findByRole('button', { name: 'Écouter' })).toBeTruthy()

    // Changement de session.
    fireEvent.click(screen.getByRole('button', { name: 'Écouter' }))
    const avantSession = synth.cancels
    emettre('session_chargee', { messages: [] })
    await waitFor(() => expect(synth.cancels).toBeGreaterThan(avantSession))

    // Fermeture de l'app / démontage.
    emettre('session_chargee', { messages: [{ role: 'assistant', content: 'À lire.' }] })
    fireEvent.click(await screen.findByRole('button', { name: 'Écouter' }))
    const avantFermeture = synth.cancels
    cleanup()
    await waitFor(() => expect(synth.cancels).toBeGreaterThan(avantFermeture))
  })
})

describe('lot 14l : autres arrêts (Stop, suppression, déconnexion)', () => {
  class FausseUtterance2 {
    text: string
    voice: unknown = null
    lang = ''
    rate = 1
    onend: (() => void) | null = null
    onerror: ((e: { error?: string }) => void) | null = null
    constructor(text: string) { this.text = text }
  }
  function installerVoix2() {
    const synth = {
      spoken: [] as FausseUtterance2[],
      cancels: 0,
      getVoices() { return [{ name: 'Hortense', lang: 'fr-FR', localService: true }] },
      speak(u: FausseUtterance2) { this.spoken.push(u) },
      cancel() { this.cancels += 1 },
      pause() {},
      resume() {},
      addEventListener() {},
    }
    Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true, writable: true })
    Object.defineProperty(window, 'SpeechSynthesisUtterance', { value: FausseUtterance2, configurable: true, writable: true })
    return synth
  }
  afterEach(() => {
    try { delete (window as unknown as { speechSynthesis?: unknown }).speechSynthesis } catch { /* ignoré */ }
    try { delete (window as unknown as { SpeechSynthesisUtterance?: unknown }).SpeechSynthesisUtterance } catch { /* ignoré */ }
  })

  it('bouton Stop du tour arrête la voix', async () => {
    const synth = installerVoix2()
    await connecter()
    emettre('tour_debut', {})
    lireVoixMoteur('r1', 'Bonjour')
    expect(synth.spoken.length).toBe(1)
    const avant = synth.cancels
    fireEvent.click(await screen.findByRole('button', { name: 'Arrêter' }))
    await waitFor(() => expect(synth.cancels).toBeGreaterThan(avant))
  })

  it('suppression de session et déconnexion arrêtent la voix', async () => {
    const synth = installerVoix2()
    vi.mocked(app.ListerSessions).mockResolvedValue([
      { id: 's1', titre: 'Session A', 'modifié': '2026-12-24T10:00:00Z' },
    ])
    vi.mocked(app.SupprimerSession).mockResolvedValue(undefined)
    vi.mocked(app.Deconnecter).mockResolvedValue(undefined)
    await connecter()
    emettre('session_chargee', { session: 's1', titre: 'Session A', messages: [] })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Supprimer Session A' })).toBeTruthy())
    lireVoixMoteur('r1', 'Bonjour')
    let avant = synth.cancels
    fireEvent.click(screen.getByRole('button', { name: 'Supprimer Session A' }))
    const volet = await screen.findByRole('dialog', { name: /Supprimer Session A/ })
    fireEvent.click(within(volet).getByRole('button', { name: /^Supprimer$/ }))
    await waitFor(() => expect(synth.cancels).toBeGreaterThan(avant))

    lireVoixMoteur('r2', 'Encore')
    avant = synth.cancels
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    const menu = (await screen.findByText('Paramètres')).closest('.menu-avatar') as HTMLElement
    fireEvent.click(within(menu).getByText('Déconnexion'))
    await waitFor(() => expect(synth.cancels).toBeGreaterThan(avant))
    await screen.findByLabelText('Mot de passe')
  })
})

describe('lot 14m : icônes, méta repliée, pouces, partage', () => {
  async function envoyerEtRepondre(
    question: string,
    reponse: string,
    meta: Record<string, unknown> = {},
  ): Promise<void> {
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: question } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    await screen.findByText(question)
    emettre('tour_debut')
    emettre('texte_delta', { texte: reponse })
    emettre('tour_fin', {
      meta: { repondu: true, code_execute: false, temps: 1, ...meta },
    })
    await waitFor(() => expect(document.querySelectorAll('.reponse').length).toBeGreaterThan(0))
  }

  it('ordre et noms des icônes ; Données repliée, infobulle, aria-expanded, réglage retenu', async () => {
    await connecter()
    await envoyerEtRepondre('Ma question', 'Ma réponse', { temps: 1.1, modele: 'M1' })

    const rangee = document.querySelector('.actions-reponse') as HTMLElement
    expect(rangee).not.toBeNull()
    const boutons = Array.from(rangee.querySelectorAll('button'))
    expect(boutons.map((b) => b.getAttribute('aria-label'))).toEqual([
      'Copier la réponse', 'Relancer', 'Pouce haut', 'Pouce bas', 'Écouter', 'Partager', 'Données',
    ])
    for (const b of boutons) {
      expect(b.getAttribute('title')).toBeTruthy()
      expect(b.querySelector('svg')).not.toBeNull()
      expect(b.textContent).toBe('') // icônes seules
    }
    // méta repliée : même texte via formaterMeta, cachée, infobulle complète
    expect(document.querySelector('.bloc-meta')).toBeNull()
    const donnees = screen.getByRole('button', { name: 'Données' })
    expect(donnees.getAttribute('aria-expanded')).toBe('false')
    expect(donnees.getAttribute('title')).toBe('↳ M1 · 1.1s')
    fireEvent.click(donnees)
    await waitFor(() => expect(document.querySelector('.bloc-meta')?.textContent).toBe('↳ M1 · 1.1s'))
    expect(screen.getByRole('button', { name: 'Données' }).getAttribute('aria-expanded')).toBe('true')
    expect(app.ParametresEcrire).toHaveBeenCalledWith('meta_ouverte', true)
  })

  it('meta_ouverte retenue (ParametresLire true) et méta rattachée à SA réponse sur plusieurs tours', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT, meta_ouverte: true })
    await connecter()
    await envoyerEtRepondre('Q1', 'R1', { temps: 1.1, modele: 'M1' })
    await envoyerEtRepondre('Q2', 'R2', { temps: 2.2, modele: 'M2' })

    const reponses = Array.from(document.querySelectorAll('.reponse'))
    expect(reponses).toHaveLength(2)
    expect(reponses[0]?.querySelector('.bloc-meta')?.textContent).toBe('↳ M1 · 1.1s')
    expect(reponses[1]?.querySelector('.bloc-meta')?.textContent).toBe('↳ M2 · 2.2s')
    for (const b of screen.getAllByRole('button', { name: 'Données' })) {
      expect(b.getAttribute('aria-expanded')).toBe('true')
    }
  })

  it('discussion rouverte : « Données » revient avec la réponse', async () => {
    await connecter()
    const question = [{ id: 'message-1', genre: 'message', role: 'user', contenu: 'Ma question', fige: true },
      { id: 'message-2', genre: 'message', role: 'assistant', contenu: 'R', fige: true }] as Bloc[]
    emettre('session_chargee', {
      titre: 'T', session: 's1',
      messages: [{ role: 'user', content: 'Ma question' }, { role: 'assistant', content: 'Ma réponse' }],
      metas: { [clesReaction(question).get(1)!]: { repondu: true, code_execute: false, temps: 1.1, modele: 'M1' } },
    })
    await screen.findByText('Ma réponse')
    fireEvent.click(screen.getByRole('button', { name: 'Données' }))
    await waitFor(() => expect(document.querySelector('.bloc-meta')?.textContent).toBe('↳ M1 · 1.1s'))
  })

  it('rangée présente (arrêté, carte seule) : méta affichée, « Arrêté » visible, Données seulement hors arrêt', async () => {
    await connecter()
    await envoyerEtRepondre('Stop', 'Réponse partielle', { temps: 1, arrete: true })
    expect(document.querySelector('.actions-reponse')).not.toBeNull()
    expect(document.querySelector('.bloc-meta')?.textContent).toContain('Arrêté')
    expect(screen.queryByRole('button', { name: 'Données' })).toBeNull()

    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Carte' } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    await screen.findByText('Carte')
    emettre('tour_debut')
    emettre('texte_delta', {
      texte: ':::carte {"type":"encadre","titre":"TitreCarte","elements":[{"titre":"L","valeur":"V"}]} :::',
    })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 2, modele: 'M2' } })
    expect(await screen.findByText('TitreCarte')).toBeTruthy()
    expect(document.querySelectorAll('.actions-reponse')).toHaveLength(2)
    // Carte seule = fin normale : méta repliée derrière Données.
    const donnees = screen.getAllByRole('button', { name: 'Données' })
    expect(donnees[donnees.length - 1]?.getAttribute('title')).toBe('↳ M2 · 2.0s')
  })

  it('session rouverte sans méta : rangée présente, pas d’icône Données', async () => {
    await connecter()
    emettre('session_chargee', {
      titre: 'Ancienne',
      messages: [
        { role: 'user', content: 'question ancienne' },
        { role: 'assistant', content: 'réponse ancienne' },
      ],
    })
    await screen.findByText('réponse ancienne')
    expect(document.querySelector('.actions-reponse')).not.toBeNull()
    expect(screen.queryByRole('button', { name: 'Données' })).toBeNull()
    expect(document.querySelector('.bloc-meta')).toBeNull()
  })

  it('pouces : un seul choix, changement, retrait, réouverture avec réactions', async () => {
    vi.mocked(app.NoterReponse).mockClear().mockResolvedValue({ nom: 'ok' })
    await connecter()
    emettre('session_chargee', {
      titre: 'Pouces',
      messages: [
        { role: 'user', content: 'Q1' },
        { role: 'assistant', content: 'R1' },
        { role: 'user', content: 'Q2' },
        { role: 'assistant', content: 'R2' },
      ],
      reactions: { 'd-7dafa11b0c16ca1a-1': 1 },
    })
    await screen.findByText('R2')
    const reponses = Array.from(document.querySelectorAll('.reponse')) as HTMLElement[]
    const haut2 = within(reponses[1]!).getByRole('button', { name: 'Pouce haut' })
    const bas2 = within(reponses[1]!).getByRole('button', { name: 'Pouce bas' })
    expect(haut2.getAttribute('aria-pressed')).toBe('true')
    expect(bas2.getAttribute('aria-pressed')).toBe('false')

    fireEvent.click(bas2)
    await waitFor(() => expect(app.NoterReponse).toHaveBeenLastCalledWith('d-7dafa11b0c16ca1a-1', -1))
    expect(bas2.getAttribute('aria-pressed')).toBe('true')
    expect(haut2.getAttribute('aria-pressed')).toBe('false')
    // remarques seulement sur la dernière réponse
    expect(within(reponses[0]!).queryByRole('button', { name: 'Trop long' })).toBeNull()
    expect(within(reponses[1]!).getByRole('button', { name: 'Trop long' })).toBeTruthy()
    expect(within(reponses[1]!).getByRole('button', { name: "C'est faux" })).toBeTruthy()
    expect(within(reponses[1]!).getByRole('button', { name: 'Pas ma question' })).toBeTruthy()
    expect(within(reponses[1]!).getByRole('button', { name: 'Pas assez précis' })).toBeTruthy()

    // deuxième clic enlève le pouce
    fireEvent.click(bas2)
    await waitFor(() => expect(app.NoterReponse).toHaveBeenLastCalledWith('d-7dafa11b0c16ca1a-1', 0))
    expect(bas2.getAttribute('aria-pressed')).toBe('false')
    expect(within(reponses[1]!).queryByRole('button', { name: 'Trop long' })).toBeNull()

    // réponse plus ancienne : pouce seulement, jamais de remarques
    const bas1 = within(reponses[0]!).getByRole('button', { name: 'Pouce bas' })
    fireEvent.click(bas1)
    await waitFor(() => expect(app.NoterReponse).toHaveBeenLastCalledWith('d-dd282c47d1cb95a1-1', -1))
    expect(within(reponses[0]!).queryByRole('button', { name: 'Trop long' })).toBeNull()

    // réouverture : l'état revient de la session
    emettre('session_chargee', {
      titre: 'Pouces',
      messages: [
        { role: 'user', content: 'Q1' },
        { role: 'assistant', content: 'R1' },
      ],
      reactions: { 'd-dd282c47d1cb95a1-1': 1 },
    })
    await screen.findByText('R1')
    expect(screen.getByRole('button', { name: 'Pouce haut' }).getAttribute('aria-pressed')).toBe('true')
  })

  it('pouce bas dernière réponse : un clic sur une remarque relance la même demande', async () => {
    await connecter()
    emettre('session_chargee', {
      titre: 'Relance',
      messages: [
        { role: 'user', content: 'Explique le stock' },
        { role: 'assistant', content: 'Réponse à améliorer' },
      ],
    })
    await screen.findByText('Réponse à améliorer')
    fireEvent.click(screen.getByRole('button', { name: 'Pouce bas' }))
    vi.mocked(app.EnvoyerMessage).mockClear()
    fireEvent.click(await screen.findByRole('button', { name: 'Pas assez précis' }))
    expect(app.EnvoyerMessage).toHaveBeenCalledWith('Explique le stock\n\nPas assez précis')
  })

  it('partage : menu, copie Markdown sans carte/CHOIX/code, sources en liens, enregistrement Go', async () => {
    const ecrire = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText: ecrire } })
    vi.mocked(app.EnregistrerPartage).mockClear().mockResolvedValue({ valeur: 'C:/sortie.md' })
    await connecter()
    emettre('session_chargee', {
      titre: 'Partage',
      messages: [
        { role: 'user', content: 'Résume ce document' },
        {
          role: 'assistant',
          content: [
            'Texte **affiché** avec secret masqué sk-or-v1-••••abcd.',
            '',
            '```python',
            'print("ne doit pas partir")',
            '```',
            '',
            ':::carte',
            '{"type":"sources","liens":[{"titre":"Source A","url":"https://exemple.com/a"}]}',
            ':::',
            '',
            'CHOIX : oui | non',
          ].join('\n'),
        },
      ],
    })
    await screen.findByText(/Texte/)
    fireEvent.click(screen.getByRole('button', { name: 'Partager' }))
    const menu = await screen.findByRole('menu', { name: 'Partager' })
    expect(within(menu).getByRole('menuitem', { name: 'Copier la demande et la réponse' })).toBeTruthy()
    expect(within(menu).getByRole('menuitem', { name: 'Enregistrer en fichier' })).toBeTruthy()
    fireEvent.click(within(menu).getByRole('menuitem', { name: 'Copier la demande et la réponse' }))
    await waitFor(() => expect(ecrire).toHaveBeenCalled())
    const texte = String(ecrire.mock.calls[0]?.[0] ?? '')
    expect(texte).toContain('## Demande\n\nRésume ce document')
    expect(texte).toContain('Texte **affiché** avec secret masqué sk-or-v1-••••abcd.')
    expect(texte).not.toContain(':::carte')
    expect(texte).not.toContain('CHOIX')
    expect(texte).not.toContain('print(')
    expect(texte).toContain('[Source A](https://exemple.com/a)')

    fireEvent.click(screen.getByRole('button', { name: 'Partager' }))
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Enregistrer en fichier' }))
    await waitFor(() => expect(app.EnregistrerPartage).toHaveBeenCalledWith(
      expect.stringContaining('## Réponse'), 'Résume ce document'))
  })
})

describe('lot 14m : raisonnement (cerveau) et volet Mes demandes', () => {
  class FausseUtterance {
    text: string
    voice: unknown = null
    lang = ''
    rate = 1
    onend: (() => void) | null = null
    onerror: ((e: { error?: string }) => void) | null = null
    constructor(text: string) { this.text = text }
  }
  function installerVoix() {
    const synth = {
      spoken: [] as FausseUtterance[],
      getVoices() {
        return [{ name: 'Hortense', lang: 'fr-FR', localService: true }]
      },
      speak(u: FausseUtterance) { this.spoken.push(u) },
      cancel() { /* ignoré */ },
      pause() { /* ignoré */ },
      resume() { /* ignoré */ },
      addEventListener() { /* ignoré */ },
    }
    Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true, writable: true })
    Object.defineProperty(window, 'SpeechSynthesisUtterance', { value: FausseUtterance, configurable: true, writable: true })
    return synth
  }
  afterEach(() => {
    try { delete (window as unknown as { speechSynthesis?: unknown }).speechSynthesis } catch { /* ignoré */ }
    try { delete (window as unknown as { SpeechSynthesisUtterance?: unknown }).SpeechSynthesisUtterance } catch { /* ignoré */ }
  })

  it('cerveau après le bouclier : éteint, allumé, sans réglage', async () => {
    await connecter()
    emettre('ok', { modeles: [
      { label: 'deepseek-flash', ref: 'deepseek/deepseek-flash', fournisseur: 'DeepSeek', prioritaire: true,
        niveaux: ['eteinte', 'defaut', 'high', 'max'] },
    ] })
    const cerveau = await screen.findByRole('button', { name: 'Réflexion éteinte : plus rapide' })
    expect(cerveau.getAttribute('aria-pressed')).toBe('false')
    const boutons = Array.from((document.querySelector('.barre-saisie') as HTMLElement).querySelectorAll('button'))
    const bouclier = boutons.findIndex((b) => (b.getAttribute('aria-label') ?? '').startsWith('Permissions'))
    expect(boutons[bouclier + 1]).toBe(cerveau)

    fireEvent.click(cerveau)
    const allume = await screen.findByRole('button', { name: 'Réflexion allumée (Défaut) : plus sûr, plus lent' })
    expect(allume.getAttribute('aria-pressed')).toBe('true')
    const dernier = () => vi.mocked(app.ParametresEcrire).mock.lastCall
    expect(dernier()?.[0]).toBe('samagent')
    expect((dernier()?.[1] as Samagent).agent.nano.reflexion).toBe('defaut')

    emettre('ok', { modeles: [
      { label: 'deepseek-flash', ref: 'deepseek/deepseek-flash', fournisseur: 'DeepSeek', prioritaire: true, niveaux: [] },
    ] })
    const gris = await screen.findByRole('button', { name: 'Réflexion : pas de réglage pour ce modèle' })
    expect((gris as HTMLButtonElement).disabled).toBe(true)
  })

  it('clé à molette : ouvre la colonne, demande la jauge, Échap la ferme', async () => {
    await connecter()
    const cle = screen.getByRole('button', { name: 'Réglages de SAM' })
    fireEvent.click(cle)
    const colonne = screen.getByRole('dialog', { name: 'Réglages de SAM' })
    expect(cle.getAttribute('aria-expanded')).toBe('true')
    await waitFor(() => expect(app.ContexteInfo).toHaveBeenCalled())
    expect(app.ListerDepenses).toHaveBeenCalled()

    fireEvent.click(within(colonne).getByRole('button', { name: 'Compacter maintenant' }))
    expect(app.Compacter).toHaveBeenCalled()
    emettre('ok', { compacte: true, avant: 12000, apres: 3000 })
    expect(await within(colonne).findByText(/Fait : 12\s000 → 3\s000 tokens/)).toBeTruthy()

    fireEvent.click(within(colonne).getByRole('button', { name: 'Courte' }))
    expect(app.SessionReglages).toHaveBeenCalledWith({ instructions: '', longueur: 'courte' })
    emettre('session_chargee', { session: 'x', messages: [], reglages: { instructions: 'Debian 12' } })
    await waitFor(() => expect((within(colonne).getByLabelText('Instructions perso') as HTMLTextAreaElement).value)
      .toBe('Debian 12'))

    fireEvent.keyDown(window, { key: 'Escape' })
    expect(screen.queryByRole('dialog', { name: 'Réglages de SAM' })).toBeNull()
  })

  it('compactage manuel et mémoire presque pleine : prévient, Plus tard referme', async () => {
    await connecter()
    emettre('ok', { parametres: { ...PARAMETRES_DEFAUT, samagent: {
      ...SAMAGENT_DEFAUT, avance: { ...SAMAGENT_DEFAUT.avance, compact_auto: false } } } })
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'bonjour' } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    emettre('ok', { utilise: 90, fenetre: 100, pourcentage: 90 })
    expect(await screen.findByText(/presque pleine/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Plus tard' }))
    expect(screen.queryByText(/presque pleine/)).toBeNull()
  })

  const messagesTrois = [
    { role: 'user', content: 'Première demande' },
    { role: 'assistant', content: 'Réponse un' },
    { role: 'user', content: 'Deuxième demande' },
    { role: 'assistant', content: 'Réponse deux' },
    { role: 'user', content: 'Troisième demande' },
    { role: 'assistant', content: 'Réponse trois' },
  ]

  function preparerZone(log: HTMLElement): void {
    Object.defineProperty(log, 'scrollHeight', { configurable: true, value: 3000 })
    Object.defineProperty(log, 'clientHeight', { configurable: true, value: 300 })
    Object.defineProperty(log, 'scrollTop', { configurable: true, writable: true, value: 2700 })
    Object.defineProperty(log, 'getBoundingClientRect', {
      configurable: true, value: () => ({ top: 0, bottom: 300, left: 0, right: 800, width: 800, height: 300, x: 0, y: 0, toJSON() {} }),
    })
    const users = Array.from(document.querySelectorAll<HTMLElement>('[data-demande-id]'))
    users.forEach((n, i) => {
      Object.defineProperty(n, 'getBoundingClientRect', {
        configurable: true,
        value: () => {
          const top = 100 + i * 800 - log.scrollTop
          return { top, bottom: top + 50, left: 0, right: 800, width: 800, height: 50, x: 0, y: top, toJSON() {} }
        },
      })
    })
  }

  it('volet : présence, liste flottante, clic (saut, suivi coupé, surbrillance), dernière en bas', async () => {
    await connecter()
    emettre('session_chargee', { titre: 'Volet', messages: messagesTrois })
    await screen.findByText('Réponse trois')
    const log = screen.getByRole('log', { name: 'Déroulé de la conversation' })
    preparerZone(log)
    fireEvent.scroll(log)

    const declencheur = await screen.findByRole('button', { name: 'Mes demandes' })
    expect(document.querySelectorAll('.mes-demande-tiret')).toHaveLength(3)
    fireEvent.mouseEnter(declencheur.parentElement as HTMLElement)
    const options = Array.from(
      document.querySelectorAll<HTMLElement>('.mes-demandes-liste [role="option"]'),
    )
    expect(options.map((o) => o.textContent)).toEqual([
      'Première demande', 'Deuxième demande', 'Troisième demande',
    ])
    // la demande visible à l'écran (bas) est bleue avec son tiret
    await waitFor(() => expect(options[2]?.className).toContain('visible'))
    expect(document.querySelectorAll('.mes-demande-tiret.visible')).toHaveLength(1)

    // clic sur une demande antérieure : saut immédiat en haut + surbrillance + suivi coupé
    fireEvent.click(options[1]!)
    expect(log.scrollTop).toBe(892) // 2e demande (top contenu 900) - 8
    const cible = document.querySelectorAll<HTMLElement>('[data-demande-id]')[1]!
    expect(cible.className).toContain('demande-surlignee')
    expect(screen.queryByRole('listbox', { name: 'Mes demandes' })).toBeNull()

    // pendant qu'une réponse s'écrit, la vue ne redescend pas toute seule
    const yApresClic = log.scrollTop
    emettre('tour_debut')
    emettre('texte_delta', { texte: 'Nouvelle réponse en cours' })
    await waitFor(() => expect(screen.getByText(/Nouvelle réponse/)).toBeTruthy())
    expect(log.scrollTop).toBe(yApresClic)
    expect(screen.getByRole('button', { name: /Nouveau contenu/ })).toBeTruthy()
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
  })

  it('volet : dernière demande quand on est en bas ne coupe pas le suivi', async () => {
    await connecter()
    emettre('session_chargee', { titre: 'Volet', messages: messagesTrois })
    await screen.findByText('Réponse trois')
    const log = screen.getByRole('log', { name: 'Déroulé de la conversation' })
    preparerZone(log)
    log.scrollTop = 2700
    fireEvent.scroll(log)
    const declencheur = screen.getByRole('button', { name: 'Mes demandes' })
    fireEvent.mouseEnter(declencheur.parentElement as HTMLElement)
    fireEvent.click(await screen.findByRole('option', { name: 'Troisième demande' }))
    // suivi conservé : le nouveau contenu recolle en bas (aucun bouton « Nouveau contenu »)
    emettre('texte_delta', { texte: 'Suite' })
    await waitFor(() => expect(screen.getByText(/Suite/)).toBeTruthy())
    expect(log.scrollTop).toBe(3000)
    expect(screen.queryByRole('button', { name: /Nouveau contenu/ })).toBeNull()
  })

  it('volet : clavier (flèches, Entrée), Échap ferme et rend le focus, prioritaire sur la voix', async () => {
    installerVoix()
    await connecter()
    emettre('session_chargee', { titre: 'Volet', messages: messagesTrois })
    await screen.findByText('Réponse trois')
    const log = screen.getByRole('log', { name: 'Déroulé de la conversation' })
    preparerZone(log)
    // lecture en cours pour vérifier la priorité d'Échap
    const ecouter = screen.getAllByRole('button', { name: 'Écouter' }).at(-1)!
    fireEvent.click(ecouter)
    await screen.findByRole('button', { name: 'Pause' })

    const declencheur = screen.getByRole('button', { name: 'Mes demandes' })
    declencheur.focus()
    fireEvent.focus(declencheur)
    expect(await screen.findByRole('listbox', { name: 'Mes demandes' })).toBeTruthy()
    fireEvent.keyDown(declencheur, { key: 'ArrowDown' })
    fireEvent.keyDown(declencheur, { key: 'ArrowDown' })
    fireEvent.keyDown(declencheur, { key: 'Enter' })
    expect(screen.queryByRole('listbox', { name: 'Mes demandes' })).toBeNull()
    expect(document.activeElement).toBe(declencheur)
    // Échap sur le volet ouvert ne coupe pas la voix
    fireEvent.mouseEnter(declencheur.parentElement as HTMLElement)
    await screen.findByRole('listbox', { name: 'Mes demandes' })
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('listbox', { name: 'Mes demandes' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Pause' })).toBeTruthy()
    // un second Échap (volet fermé) arrête bien la voix
    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Pause' })).toBeNull())
    expect(screen.getAllByRole('button', { name: 'Écouter' }).length).toBe(3)
  })

  it('volet absent avec moins de 2 demandes, en compact et fenêtre trop étroite', async () => {
    await connecter()
    emettre('session_chargee', {
      titre: 'Une seule', messages: [{ role: 'user', content: 'Seule' }, { role: 'assistant', content: 'R' }],
    })
    await screen.findByText('R')
    expect(screen.queryByRole('button', { name: 'Mes demandes' })).toBeNull()

    emettre('session_chargee', { titre: 'Volet', messages: messagesTrois })
    await screen.findByText('Réponse trois')
    expect(screen.getByRole('button', { name: 'Mes demandes' })).toBeTruthy()

    // fenêtre trop étroite
    const largeurAvant = window.innerWidth
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 500 })
    fireEvent(window, new Event('resize'))
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Mes demandes' })).toBeNull())
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: largeurAvant })
    fireEvent(window, new Event('resize'))
    expect(await screen.findByRole('button', { name: 'Mes demandes' })).toBeTruthy()

    // compact
    const cb = ecouteurs.get('fenetre:mode')
    cb?.({ mode: 'compact', opacite: 100 })
    await waitFor(() => expect(document.querySelector('.ecran-chat.compact')).toBeTruthy())
    expect(screen.queryByRole('button', { name: 'Mes demandes' })).toBeNull()
  })
})

describe('lot 14m-bis : colonne Raisonnement', () => {
  const CLE_Q1 = 'd-dd282c47d1cb95a1-1'
  async function tourAvecRaisonnement(largeur = 1400) {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: largeur })
    await connecter()
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Q1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    await screen.findByText('Q1')
    emettre('tour_debut')
    emettre('raisonnement_delta', { cle: CLE_Q1, texte: 'je réfléchis en secret' })
  }

  it('pouce bas : rotation dans le <g>, pas sur le svg', async () => {
    await connecter()
    emettre('session_chargee', { titre: 'T', messages: [
      { role: 'user', content: 'Q1' }, { role: 'assistant', content: 'R1' }] })
    await screen.findByText('R1')
    const bas = screen.getByRole('button', { name: 'Pouce bas' })
    expect(bas.querySelector('svg')?.getAttribute('transform')).toBeNull()
    expect(bas.querySelector('g')?.getAttribute('transform')).toBe('rotate(180 12 12)')
  })

  it('ouverture auto, défilement, fermeture en fin de tour, bouton ensuite', async () => {
    await tourAvecRaisonnement()
    const colonne = await screen.findByRole('dialog', { name: 'Réflexion' })
    expect(colonne.textContent).toContain('je réfléchis en secret')
    emettre('texte_delta', { texte: 'Réponse finale' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 3 },
      raisonnement: { cle: CLE_Q1, duree: 3 } })
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Réflexion' })).toBeNull())
    const bouton = await screen.findByRole('button', { name: 'Réflexion · 3 s' })
    fireEvent.click(bouton)
    expect(await screen.findByRole('dialog', { name: 'Réflexion' })).toBeTruthy()
    // Clic dans le vide ferme.
    fireEvent.mouseDown(document.body)
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Réflexion' })).toBeNull())
    // Réouverture puis Échap ferme.
    fireEvent.click(screen.getByRole('button', { name: 'Réflexion · 3 s' }))
    await screen.findByRole('dialog', { name: 'Réflexion' })
    fireEvent.keyDown(window, { key: 'Escape' })
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Réflexion' })).toBeNull())
  })

  it('fermée à la main pendant un tour : ne se rouvre pas ce tour', async () => {
    await tourAvecRaisonnement()
    await screen.findByRole('dialog', { name: 'Réflexion' })
    fireEvent.click(screen.getByRole('button', { name: 'Fermer la réflexion' }))
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Réflexion' })).toBeNull())
    emettre('raisonnement_delta', { cle: CLE_Q1, texte: ' suite' })
    expect(screen.queryByRole('dialog', { name: 'Réflexion' })).toBeNull()
  })

  it('fenêtre étroite : pas d’ouverture auto, bouton après le tour', async () => {
    await tourAvecRaisonnement(950)
    expect(screen.queryByRole('dialog', { name: 'Réflexion' })).toBeNull()
    emettre('texte_delta', { texte: 'Réponse' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 2 },
      raisonnement: { cle: CLE_Q1, duree: 2 } })
    fireEvent.click(await screen.findByRole('button', { name: 'Réflexion · 2 s' }))
    expect(await screen.findByRole('dialog', { name: 'Réflexion' })).toBeTruthy()
  })

  it('sans raisonnement : pas de bouton ; réouverture : bon texte sous la bonne réponse, absent copie/partage', async () => {
    const ecrire = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText: ecrire } })
    await connecter()
    emettre('session_chargee', { titre: 'T', messages: [
      { role: 'user', content: 'Q1' }, { role: 'assistant', content: 'R1' },
      { role: 'user', content: 'Q2' }, { role: 'assistant', content: 'R2' }],
      raisonnements: { [CLE_Q1]: { texte: 'raisonnement de Q1', duree: 4 } } })
    await screen.findByText('R2')
    const boutons = screen.getAllByRole('button', { name: /^Réflexion( · |$)/ })
    expect(boutons).toHaveLength(1)
    expect(boutons[0]?.textContent).toContain('4 s')
    fireEvent.click(boutons[0]!)
    const colonne = await screen.findByRole('dialog', { name: 'Réflexion' })
    expect(colonne.textContent).toContain('raisonnement de Q1')
    fireEvent.click(screen.getByRole('button', { name: 'Fermer la réflexion' }))
    const reponses = document.querySelectorAll('.reponse')
    fireEvent.click(within(reponses[0] as HTMLElement).getByRole('button', { name: 'Copier la réponse' }))
    expect(String(ecrire.mock.calls.at(-1)?.[0] ?? '')).not.toContain('raisonnement de Q1')
    fireEvent.click(within(reponses[0] as HTMLElement).getByRole('button', { name: 'Partager' }))
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Copier la demande et la réponse' }))
    expect(String(ecrire.mock.calls.at(-1)?.[0] ?? '')).not.toContain('raisonnement de Q1')
  })
})

describe('lot 14m-bis compact', () => {
  it('compact : pas d’ouverture automatique de la colonne', async () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1400 })
    render(<Chat surDeconnexion={vi.fn()} modeFenetre="compact" />)
    await waitFor(() => expect(ecouteurs.has('pont:raisonnement_delta')).toBe(true))
    emettre('tour_debut')
    emettre('raisonnement_delta', { cle: 'd-dd282c47d1cb95a1-1', texte: 'secret compact' })
    expect(screen.queryByRole('dialog', { name: 'Réflexion' })).toBeNull()
  })
})

describe('lot 14m-bis corrections v2', () => {
  const CLE_Q1 = 'd-dd282c47d1cb95a1-1'
  it('1. nouvelle conversation : raisonnements vidés, même question repart de vide', async () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1400 })
    await connecter()
    emettre('session_chargee', { titre: 'T', messages: [
      { role: 'user', content: 'Q1' }, { role: 'assistant', content: 'R1' }],
      raisonnements: { [CLE_Q1]: { texte: 'ancien raisonnement', duree: 2 } } })
    await screen.findByText('R1')
    expect(screen.getByRole('button', { name: /^Réflexion( · |$)/ })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Nouvelle discussion' }))
    await waitFor(() => expect(screen.queryByRole('button', { name: /^Réflexion( · |$)/ })).toBeNull())
    // Même première question dans la nouvelle conversation : pas d'ancien texte.
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Q1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    emettre('tour_debut')
    emettre('raisonnement_delta', { cle: CLE_Q1, texte: 'nouveau raisonnement' })
    const colonne = await screen.findByRole('dialog', { name: 'Réflexion' })
    expect(colonne.textContent).toContain('nouveau raisonnement')
    expect(colonne.textContent).not.toContain('ancien raisonnement')
  })

  it('2. remontée dans la colonne : les deltas suivants ne redescendent pas de force', async () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1400 })
    await connecter()
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Q1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    emettre('tour_debut')
    emettre('raisonnement_delta', { cle: CLE_Q1, texte: 'début' })
    const colonne = await screen.findByRole('dialog', { name: 'Réflexion' })
    const zone = colonne.querySelector('.colonne-raisonnement-texte') as HTMLElement
    Object.defineProperty(zone, 'scrollHeight', { configurable: true, value: 1000 })
    Object.defineProperty(zone, 'clientHeight', { configurable: true, value: 200 })
    zone.scrollTop = 0
    fireEvent.scroll(zone)
    emettre('raisonnement_delta', { cle: CLE_Q1, texte: ' suite' })
    await waitFor(() => expect(zone.textContent).toContain('suite'))
    expect(zone.scrollTop).toBe(0)
  })

  it('3. bouton au-dessus de la réponse : classe distincte du cerveau', async () => {
    await connecter()
    emettre('session_chargee', { titre: 'T', messages: [
      { role: 'user', content: 'Q1' }, { role: 'assistant', content: 'R1' }],
      raisonnements: { [CLE_Q1]: { texte: 'texte', duree: 2 } } })
    await screen.findByText('R1')
    const bouton = screen.getByRole('button', { name: /Réflexion ·/ })
    expect(bouton.className).toBe('bouton-raisonnement-reponse')
  })

  it('4. colonne ouverte : la conversation se resserre (classe avec-raisonnement)', async () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1400 })
    await connecter()
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Q1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    emettre('tour_debut')
    emettre('raisonnement_delta', { cle: CLE_Q1, texte: 'texte' })
    await screen.findByRole('dialog', { name: 'Réflexion' })
    expect(document.querySelector('.ecran-chat')?.className).toContain('avec-raisonnement')
  })

  it('5. après reset sans nouveau texte : pas de bouton', async () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1400 })
    await connecter()
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Q1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    emettre('tour_debut')
    emettre('raisonnement_delta', { cle: CLE_Q1, texte: 'premier modèle' })
    await screen.findByRole('dialog', { name: 'Réflexion' })
    emettre('raisonnement_reset', { cle: CLE_Q1 })
    emettre('texte_delta', { texte: 'Réponse sans raisonnement' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    await screen.findByText('Réponse sans raisonnement')
    expect(screen.queryByRole('button', { name: /^Réflexion( · |$)/ })).toBeNull()
    expect(screen.queryByRole('dialog', { name: 'Réflexion' })).toBeNull()
  })
})

describe('lot 14n : parler à SAM', () => {
  function appui(cacheAvant = true, modeAvant = 'complet') {
    const cb = ecouteurs.get('parler:appui')
    if (!cb) throw new Error('aucun abonné parler:appui')
    act(() => cb({ cacheAvant, modeAvant }))
  }
  async function preparer(transcript: string) {
    vi.mocked(app.DicteeDemarrer).mockClear().mockResolvedValue({})
    vi.mocked(app.DicteeArreter).mockClear().mockResolvedValue({ texte: transcript })
    vi.mocked(app.EnvoyerMessageVocal).mockClear()
    vi.mocked(app.ParlerTermine).mockClear()
    vi.mocked(app.StatutDictee).mockResolvedValue({ disponible: true })
    await connecter()
    await waitFor(() => expect(ecouteurs.has('parler:appui')).toBe(true))
  }

  it('appui, deuxième appui termine, envoi vocal, réponse, fenêtre remise', async () => {
    await preparer('quelle heure est-il')
    appui()
    expect(await screen.findByText(/Je t'écoute/)).toBeTruthy()
    await waitFor(() => expect(app.DicteeDemarrer).toHaveBeenCalledOnce())
    appui() // deuxième appui = terminer
    await waitFor(() => expect(app.EnvoyerMessageVocal).toHaveBeenCalledWith('quelle heure est-il'))
    expect(await screen.findByText('Je réfléchis')).toBeTruthy()
    emettre('tour_debut')
    emettre('texte_delta', { texte: 'Il est midi.' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    expect(await screen.findByText('Je réponds')).toBeTruthy()
  })

  it('« stop » seul : se rendort sans appeler le modèle, fenêtre remise', async () => {
    await preparer('stop')
    appui()
    await screen.findByText(/Je t'écoute/)
    appui()
    await waitFor(() => expect(app.ParlerTermine).toHaveBeenCalledWith(true, 'complet'))
    expect(app.EnvoyerMessageVocal).not.toHaveBeenCalled()
  })

  it('commande slash dictée refusée', async () => {
    await preparer('/hajrudin')
    appui()
    await screen.findByText(/Je t'écoute/)
    appui()
    expect(await screen.findByText('Les commandes ne passent pas par la voix.')).toBeTruthy()
    expect(app.EnvoyerMessageVocal).not.toHaveBeenCalled()
    expect(app.EnvoyerMessage).not.toHaveBeenCalledWith('/hajrudin')
  })

  it('annulation Échap sans envoi', async () => {
    await preparer('bonjour')
    appui()
    await screen.findByText(/Je t'écoute/)
    fireEvent.keyDown(window, { key: 'Escape' })
    await waitFor(() => expect(app.ParlerTermine).toHaveBeenCalled())
    expect(app.EnvoyerMessageVocal).not.toHaveBeenCalled()
  })

  it('appui pendant le travail : ne coupe rien', async () => {
    await preparer('bonjour')
    emettre('tour_debut')
    appui(false, 'complet')
    expect(await screen.findByText('Je suis encore dessus')).toBeTruthy()
    expect(app.DicteeDemarrer).not.toHaveBeenCalled()
  })

  it('autorisation : jamais acceptée à la voix, accord à l’écran', async () => {
    await preparer('oui')
    appui()
    await screen.findByText(/Je t'écoute/)
    appui()
    await waitFor(() => expect(app.EnvoyerMessageVocal).toHaveBeenCalledWith('oui'))
    emettre('tour_debut')
    emettre('autorisation_demandee', { code: 'x', langage: 'python', permission: 'ecriture', mode: 'agent' })
    expect(await screen.findByText('Attend ton accord')).toBeTruthy()
    expect(app.Autoriser).not.toHaveBeenCalled()
  })

  it('tirets Mes demandes sous le bouton Mode compact (top 52px)', async () => {
    const fs = await import('node:fs')
    const css = fs.readFileSync('src/chat.css', 'utf8')
    expect(css).toMatch(/\.mes-demandes \{\s*\n\s*position: absolute; top: 52px;/)
  })
})

describe('lot 14n corrections v2', () => {
  function appui(cacheAvant = true, modeAvant = 'complet') {
    const cb = ecouteurs.get('parler:appui')
    if (!cb) throw new Error('aucun abonné parler:appui')
    act(() => cb({ cacheAvant, modeAvant }))
  }
  async function preparer(transcript: string, disponible = true) {
    vi.mocked(app.DicteeDemarrer).mockClear().mockResolvedValue({})
    vi.mocked(app.DicteeArreter).mockClear().mockResolvedValue({ texte: transcript })
    vi.mocked(app.EnvoyerMessageVocal).mockClear()
    vi.mocked(app.ParlerTermine).mockClear()
    vi.mocked(app.StatutDictee).mockResolvedValue({ disponible })
    await connecter()
    await waitFor(() => expect(ecouteurs.has('parler:appui')).toBe(true))
  }
  function fauxMicro(niveaux: { valeur: number }) {
    const flux = { getTracks: () => [{ stop: vi.fn() }] }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn(async () => flux) },
    })
    class FauxAudio {
      createMediaStreamSource() { return { connect: vi.fn() } }
      createAnalyser() {
        return {
          fftSize: 512,
          getByteTimeDomainData(d: Uint8Array) {
            d.fill(128 + Math.round(niveaux.valeur * 128))
          },
        }
      }
      close() { return Promise.resolve() }
    }
    Object.defineProperty(window, 'AudioContext', { configurable: true, value: FauxAudio })
  }

  it('2. 8 s sans parole détectée : transcription quand même, silence = rendort', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      fauxMicro({ valeur: 0 })
      await preparer('')
      appui()
      await screen.findByText(/Je t'écoute/)
      await act(async () => { vi.advanceTimersByTime(8100) })
      await waitFor(() => expect(app.DicteeArreter).toHaveBeenCalled())
      await waitFor(() => expect(app.ParlerTermine).toHaveBeenCalled())
      expect(app.EnvoyerMessageVocal).not.toHaveBeenCalled()
    } finally { vi.useRealTimers() }
  })

  it('3. micro navigateur refusé : pas de coupure à 8 s', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      Object.defineProperty(navigator, 'mediaDevices', {
        configurable: true,
        value: { getUserMedia: vi.fn(async () => { throw new Error('refusé') }) },
      })
      await preparer('bonjour')
      appui()
      await screen.findByText(/micro du navigateur refusé/)
      await act(async () => { vi.advanceTimersByTime(9000) })
      expect(app.DicteeArreter).not.toHaveBeenCalled()
      appui() // deuxième appui termine
      await waitFor(() => expect(app.EnvoyerMessageVocal).toHaveBeenCalledWith('bonjour'))
    } finally { vi.useRealTimers() }
  })

  it('4. tour arrêté : retour au repos, fenêtre remise, demande tapée non lue', async () => {
    await preparer('bonjour')
    appui()
    await screen.findByText(/Je t'écoute/)
    appui()
    await waitFor(() => expect(app.EnvoyerMessageVocal).toHaveBeenCalled())
    emettre('tour_debut')
    emettre('texte_delta', { texte: 'Réponse partielle' })
    emettre('tour_fin', { meta: { repondu: true, arrete: true, code_execute: false, temps: 1 } })
    await waitFor(() => expect(app.ParlerTermine).toHaveBeenCalledWith(true, 'complet'))
    expect(screen.queryByText('Je réponds')).toBeNull()
  })

  it('5. appui pendant le travail et la lecture de « encore dessus » : pas d’écoute', async () => {
    await preparer('bonjour')
    emettre('tour_debut')
    appui(false, 'complet')
    expect(await screen.findByText('Je suis encore dessus')).toBeTruthy()
    appui(false, 'complet')
    expect(app.DicteeDemarrer).not.toHaveBeenCalled()
  })

  it('6. suite proposée : aucune écoute, « Réponds à l’écran »', async () => {
    await preparer('oui')
    emettre('suite_proposee', {})
    appui(false, 'complet')
    expect(await screen.findByText("Réponds à l'écran")).toBeTruthy()
    expect(app.DicteeDemarrer).not.toHaveBeenCalled()
    expect(app.EnvoyerMessageVocal).not.toHaveBeenCalled()
  })

  it('7b. autorisation en complet ouvert : pas de réduction en compact', async () => {
    await preparer('fais le')
    vi.mocked(app.DefinirMode).mockClear()
    appui(false, 'complet')
    await screen.findByText(/Je t'écoute/)
    appui(false, 'complet')
    await waitFor(() => expect(app.EnvoyerMessageVocal).toHaveBeenCalled())
    emettre('tour_debut')
    emettre('autorisation_demandee', { code: 'x', langage: 'python', permission: 'ecriture', mode: 'agent' })
    expect(await screen.findByText('Attend ton accord')).toBeTruthy()
    expect(app.DefinirMode).not.toHaveBeenCalledWith('compact')
  })

  it('8. barre mini : croix et voyant de niveau pendant l’écoute', async () => {
    const niveaux = { valeur: 0.2 }
    fauxMicro(niveaux)
    await preparer('bonjour')
    const cb = ecouteurs.get('fenetre:mode')
    act(() => cb?.({ mode: 'mini', opacite: 100 }))
    appui(true, 'mini')
    expect(await screen.findByRole('button', { name: 'Annuler l’écoute' })).toBeTruthy()
    await waitFor(() => expect(document.querySelector('.barre-mini .barre-parler-niveau')).toBeTruthy())
  })

  it('9. Hex absent : message et lien gardés 6 s', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      await preparer('', false)
      appui()
      expect(await screen.findByText(/Hex est absent/)).toBeTruthy()
      expect(screen.getByRole('button', { name: /Paramètres > Voix/ })).toBeTruthy()
      expect(app.ParlerTermine).not.toHaveBeenCalled()
      await act(async () => { vi.advanceTimersByTime(6100) })
      await waitFor(() => expect(app.ParlerTermine).toHaveBeenCalled())
    } finally { vi.useRealTimers() }
  })

  it('10. dictée bouton micro en cours : appui refusé, un seul DicteeDemarrer', async () => {
    await preparer('bonjour')
    vi.mocked(app.DicteeDemarrer).mockClear()
    const micro = screen.getByRole('button', { name: /Dicter|micro/i })
    fireEvent.click(micro)
    await waitFor(() => expect(app.DicteeDemarrer).toHaveBeenCalledOnce())
    appui(false, 'complet')
    expect(await screen.findByText('Le micro est déjà utilisé')).toBeTruthy()
    expect(app.DicteeDemarrer).toHaveBeenCalledOnce()
  })

  it('1. faux micro : parler tout de suite puis silence = envoi', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      const niveaux = { valeur: 0.25 }
      fauxMicro(niveaux)
      await preparer('bonjour tout de suite')
      appui()
      await screen.findByText(/Je t'écoute/)
      await act(async () => { vi.advanceTimersByTime(600) })
      niveaux.valeur = 0
      await act(async () => { vi.advanceTimersByTime(2200) })
      await waitFor(() => expect(app.EnvoyerMessageVocal).toHaveBeenCalledWith('bonjour tout de suite'))
    } finally { vi.useRealTimers() }
  })
})

describe('lot 14n-bis', () => {
  function appui(cacheAvant = true, modeAvant = 'complet') {
    const cb = ecouteurs.get('parler:appui')
    if (!cb) throw new Error('aucun abonné parler:appui')
    act(() => cb({ cacheAvant, modeAvant }))
  }

  it('3. raccourci refusé au démarrage : message visible une fois', async () => {
    vi.mocked(app.RaccourciParler).mockResolvedValue({
      valeur: 'Ctrl+Maj+F9', erreur: 'déjà utilisé',
    })
    await connecter()
    expect(await screen.findByText(/Le raccourci Ctrl\+Maj\+F9 est déjà pris/)).toBeTruthy()
    expect(screen.getByText(/Paramètres > Voix/)).toBeTruthy()
  })

  it('4. message en repos sur la barre mini, effacé après 6 s, appui annule le minuteur', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      vi.mocked(app.DicteeDemarrer).mockClear().mockResolvedValue({})
      vi.mocked(app.DicteeArreter).mockClear().mockResolvedValue({ texte: '/hajrudin' })
      vi.mocked(app.StatutDictee).mockResolvedValue({ disponible: true })
      await connecter()
      const cbMode = ecouteurs.get('fenetre:mode')
      act(() => cbMode?.({ mode: 'mini', opacite: 100 }))
      appui(true, 'mini')
      await screen.findByText(/Je t'écoute/)
      appui(true, 'mini') // termine, slash refusé, message en repos
      expect(await screen.findByText('Les commandes ne passent pas par la voix.')).toBeTruthy()
      // Nouvel appui avant 6 s : le minuteur ne coupe pas la nouvelle écoute.
      vi.mocked(app.DicteeArreter).mockResolvedValue({ texte: 'bonjour' })
      appui(true, 'mini')
      await screen.findByText(/Je t'écoute/)
      await act(async () => { vi.advanceTimersByTime(7000) })
      expect(screen.getByText(/Je t'écoute/)).toBeTruthy()
    } finally { vi.useRealTimers() }
  })

  it('5. suite de conversation : 3 tours sans raccourci, courte et longue', async () => {
    class FausseUtterance {
      text: string
      voice: unknown = null
      lang = ''
      rate = 1
      onend: (() => void) | null = null
      onerror: ((e: { error?: string }) => void) | null = null
      constructor(text: string) { this.text = text }
    }
    const synth = {
      spoken: [] as FausseUtterance[],
      getVoices: () => [{ name: 'Hortense', lang: 'fr-FR', localService: true }],
      speak(u: FausseUtterance) { this.spoken.push(u) },
      cancel() { /* rien */ },
      pause() { /* rien */ },
      resume() { /* rien */ },
      addEventListener() { /* rien */ },
    }
    Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true, writable: true })
    Object.defineProperty(window, 'SpeechSynthesisUtterance', { value: FausseUtterance, configurable: true, writable: true })
    try {
      const transcripts = ['première question', 'deuxième question', 'troisième question']
      let index = 0
      vi.mocked(app.DicteeDemarrer).mockClear().mockResolvedValue({})
      vi.mocked(app.DicteeArreter).mockClear().mockImplementation(
        async () => ({ texte: transcripts[index++] ?? '' }))
      vi.mocked(app.EnvoyerMessageVocal).mockClear()
      vi.mocked(app.StatutDictee).mockResolvedValue({ disponible: true })
      await connecter()
      await waitFor(() => expect(ecouteurs.has('parler:appui')).toBe(true))
      const reponses = ['Oui.', 'Voici une réponse longue qui explique les choses en détail, avec plusieurs phrases. Elle continue encore un peu pour dépasser la lecture courte. Et elle se termine ici.']
      appui()
      for (let tour = 0; tour < 3; tour++) {
        expect(await screen.findByText(/Je t'écoute/)).toBeTruthy()
        appui() // termine l'écoute (1er tour) / réécoute (tours suivants)
        await waitFor(() => expect(app.EnvoyerMessageVocal).toHaveBeenCalledTimes(tour + 1))
        emettre('tour_debut')
        emettre('texte_delta', { texte: reponses[tour % 2] })
        emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
        expect(await screen.findByText('Je réponds')).toBeTruthy()
        await waitFor(() => expect(synth.spoken.length).toBeGreaterThan(tour))
        // Fin de lecture de tous les morceaux.
        for (const u of synth.spoken) act(() => u.onend?.())
      }
      // Après le 3e tour, réécoute automatique affichée.
      expect(await screen.findByText(/Je t'écoute/)).toBeTruthy()
      expect(app.DicteeDemarrer).toHaveBeenCalledTimes(4)
    } finally {
      try { delete (window as unknown as { speechSynthesis?: unknown }).speechSynthesis } catch { /* ignoré */ }
      try { delete (window as unknown as { SpeechSynthesisUtterance?: unknown }).SpeechSynthesisUtterance } catch { /* ignoré */ }
    }
  })
})

describe('lot 18-2 C point 12 : menu 6 entrées et onglets', () => {
  it('menu exact, chaque ancien volet ouvert par menu puis onglet', async () => {
    await connecter()
    const nav = document.querySelector('.colonne-gauche nav') as HTMLElement
    expect(
      within(nav)
        .getAllByRole('button')
        .map((b) => b.textContent?.trim()),
    ).toEqual(['Parler à SAM', 'Accueil', 'Résumé du matin', 'Actualités', 'Mon PC', 'Travail', 'Documents', 'Agenda', 'Mémoire'])

    // Documents : Documents / Suivi annuel / Tableur
    fireEvent.click(within(nav).getByRole('button', { name: 'Documents' }))
    for (const onglet of ['Documents', 'Suivi annuel', 'Tableur']) {
      fireEvent.click(screen.getByRole('tab', { name: onglet }))
      expect(screen.getByRole('tab', { name: onglet }).getAttribute('aria-selected')).toBe('true')
    }
    expect(localStorage.getItem('marexgen:onglet-documents')).toBe('tableur')

    // Agenda : Agenda / Tâches / Rappels / Notes (lot 18-4 A)
    fireEvent.click(within(nav).getByRole('button', { name: 'Agenda' }))
    const agenda = await screen.findByRole('dialog', { name: 'Agenda' })
    expect(within(agenda).getAllByRole('tab').map((t) => t.textContent)).toEqual([
      'Agenda',
      'Tâches',
      'Rappels',
      'Notes',
    ])
    fireEvent.click(within(agenda).getByRole('tab', { name: 'Rappels' }))
    expect(within(agenda).getByRole('tab', { name: 'Rappels' }).getAttribute('aria-selected')).toBe('true')
    expect(localStorage.getItem('marexgen:onglet-agenda')).toBe('rappels')

    // Actualités et Mon PC : pages pleines inchangées
    fireEvent.click(within(nav).getByRole('button', { name: 'Actualités' }))
    await waitFor(() =>
      expect(within(nav).getByRole('button', { name: 'Actualités' }).className).toContain('actif'),
    )
    fireEvent.click(within(nav).getByRole('button', { name: 'Mon PC' }))
    await waitFor(() =>
      expect(within(nav).getByRole('button', { name: 'Mon PC' }).className).toContain('actif'),
    )

    // Mémoire : Mémoire / Contexte / Corpus
    fireEvent.click(within(nav).getByRole('button', { name: 'Mémoire' }))
    const memoire = await screen.findByRole('dialog', { name: 'Mémoire' })
    expect(within(memoire).getAllByRole('tab').map((t) => t.textContent)).toEqual([
      'Mémoire',
      'Contexte',
      'Corpus',
      'Classeur',
      'Cette discussion',
    ])
    for (const onglet of ['Contexte', 'Corpus', 'Mémoire']) {
      fireEvent.click(within(memoire).getByRole('tab', { name: onglet }))
      expect(within(memoire).getByRole('tab', { name: onglet }).getAttribute('aria-selected')).toBe('true')
    }
    expect(localStorage.getItem('marexgen:onglet-memoire')).toBe('memoire')

    // Retour Accueil, puis Agenda rouvre au dernier onglet (Rappels).
    fireEvent.click(within(nav).getByRole('button', { name: 'Accueil' }))
    fireEvent.click(within(nav).getByRole('button', { name: 'Agenda' }))
    const agenda2 = await screen.findByRole('dialog', { name: 'Agenda' })
    expect(within(agenda2).getByRole('tab', { name: 'Rappels' }).getAttribute('aria-selected')).toBe('true')
  })

  it('état conservé au changement d’onglet (texte Tâches, Rappels, Mémoire, Corpus)', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Agenda' }))
    const agenda = await screen.findByRole('dialog', { name: 'Agenda' })
    fireEvent.change(within(agenda).getByLabelText('Nouvelle tâche'), {
      target: { value: 'Tâche en cours de saisie' },
    })
    fireEvent.click(within(agenda).getByRole('tab', { name: 'Rappels' }))
    fireEvent.change(within(agenda).getByLabelText('Texte du rappel'), {
      target: { value: 'Rappel en cours' },
    })
    fireEvent.click(within(agenda).getByRole('tab', { name: 'Tâches' }))
    expect((within(agenda).getByLabelText('Nouvelle tâche') as HTMLInputElement).value).toBe(
      'Tâche en cours de saisie',
    )
    fireEvent.click(within(agenda).getByRole('tab', { name: 'Rappels' }))
    expect((within(agenda).getByLabelText('Texte du rappel') as HTMLInputElement).value).toBe(
      'Rappel en cours',
    )

    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    const memoire = await screen.findByRole('dialog', { name: 'Mémoire' })
    fireEvent.click(within(memoire).getByRole('tab', { name: 'Cette discussion' }))
    fireEvent.change(within(memoire).getByLabelText('Nouveau souvenir'), {
      target: { value: 'Souvenir en cours' },
    })
    fireEvent.click(within(memoire).getByRole('tab', { name: 'Corpus' }))
    fireEvent.change(within(memoire).getByLabelText('Tester une recherche'), {
      target: { value: 'toner' },
    })
    fireEvent.click(within(memoire).getByRole('tab', { name: 'Mémoire' }))
    expect((within(memoire).getByLabelText('Nouveau souvenir') as HTMLInputElement).value).toBe(
      'Souvenir en cours',
    )
    fireEvent.click(within(memoire).getByRole('tab', { name: 'Corpus' }))
    expect((within(memoire).getByLabelText('Tester une recherche') as HTMLInputElement).value).toBe(
      'toner',
    )
  })

  it('pastille Agenda : rappels échus seulement, rien si zéro', async () => {
    await connecter()
    const nav = document.querySelector('.colonne-gauche nav') as HTMLElement
    expect(nav.querySelector('.nav-pastille')).toBeNull()
    act(() =>
      emettre('ok', {
        taches: [
          { id: 'a', texte: 'Une', fait: false },
          { id: 'b', texte: 'Deux', fait: false },
          { id: 'c', texte: 'Faite', fait: true },
        ],
      }),
    )
    act(() =>
      emettre('ok', {
        rappels: [
          { id: 'r1', quand: '2020-01-01T09:00:00+00:00', texte: 'Échu', fait: false },
          { id: 'r2', quand: '2999-01-01T09:00:00+00:00', texte: 'Lointain', fait: false },
        ],
      }),
    )
    expect(await within(nav).findByText('1')).toBeTruthy()
    expect(within(nav).getByRole('button', { name: 'Agenda, 1 en retard' })).toBeTruthy()
  })

  it('chemins notifications et chat : rappels dus, proposition document, Mon PC', async () => {
    await connecter()
    // Bandeau rappels dus → Agenda > Rappels
    const du = ecouteurs.get('rappels:du')
    if (!du) throw new Error('aucun abonné à rappels:du')
    act(() =>
      du({
        rappels: [{ id: 'd1', quand: '2026-12-22T15:00:00+00:00', texte: 'Appeler exemple' }],
      }),
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Voir dans Agenda > Rappels' }))
    const agenda = await screen.findByRole('dialog', { name: 'Agenda' })
    expect(within(agenda).getByRole('tab', { name: 'Rappels' }).getAttribute('aria-selected')).toBe('true')
    fireEvent.click(within(agenda).getByRole('button', { name: 'Fermer le panneau' }))

    // Notification Mon PC et Gardien → page Mon PC
    const ouvrirMonPC = ecouteurs.get('monpc:ouvrir')
    if (!ouvrirMonPC) throw new Error('aucun abonné à monpc:ouvrir')
    act(() => ouvrirMonPC(undefined))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Mon PC' }).className).toContain('actif'),
    )
    fireEvent.click(screen.getByRole('button', { name: 'Accueil' }))
    fireEvent.click(screen.getByRole('button', { name: /^(Demander à SAM|Reprendre)$/ }))

    // Proposition de document SAM dans le chat → Documents
    emettre('tour_debut')
    emettre('texte_delta', {
      texte: 'Voici.\n:::proposition-document\nTexte proposé exemple.\n:::\n',
    })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    fireEvent.click(await screen.findByRole('button', { name: 'Voir dans Documents' }))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Documents' }).className).toContain('actif'),
    )
  })

  it('dernier onglet retrouvé après redémarrage (remontage)', async () => {
    localStorage.setItem('marexgen:onglet-agenda', 'rappels')
    localStorage.setItem('marexgen:onglet-memoire', 'corpus')
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: 'Agenda' }))
    const agenda = await screen.findByRole('dialog', { name: 'Agenda' })
    expect(within(agenda).getByRole('tab', { name: 'Rappels' }).getAttribute('aria-selected')).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    const memoire = await screen.findByRole('dialog', { name: 'Mémoire' })
    expect(within(memoire).getByRole('tab', { name: 'Corpus' }).getAttribute('aria-selected')).toBe('true')
  })
})

describe('lot 19-5 : SAM autonome (front)', () => {
  it('défauts : Auto, 150 étapes, 2 h, recherche spontanée activée', () => {
    expect(PARAMETRES_DEFAUT.permission).toBe('auto')
    expect(PARAMETRES_DEFAUT.executions_max).toBe(150)
    expect(PARAMETRES_DEFAUT.duree_max_tour).toBe(7200)
    expect(PARAMETRES_DEFAUT.recherche_spontanee).toBe(true)
  })

  const EFFETS = {
    code: "os.remove('a.txt')",
    langage: 'python',
    permission: 'auto',
    mode: 'agent',
    phrase: 'SAM veut supprimer 2 fichiers.',
    sensible: 'suppression',
    effets: [{
      genre: 'supprimer',
      phrase: 'Supprimer ces fichiers',
      cibles: ['C:/docs/a.txt', 'C:/docs/b.txt'],
    }],
  }

  it('volet effets §3 : phrase simple, liste, code replié, pas de session', async () => {
    vi.mocked(app.Autoriser).mockResolvedValue(undefined)
    await connecter()
    emettre('tour_debut')
    emettre('autorisation_demandee', EFFETS)
    const volet = await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })
    // Une seule action : la phrase dit tout, une seule fois.
    expect(volet.textContent?.split('SAM veut supprimer 2 fichiers.')).toHaveLength(2)
    expect(volet.textContent).not.toContain('Supprimer ces fichiers')
    const details = volet.querySelector('details.volet-details') as HTMLDetailsElement
    expect(details).toBeTruthy()
    expect(details.open).toBe(false)
    expect(details.textContent).toContain("os.remove('a.txt')")
    expect(within(volet).queryByRole('button', { name: 'Autoriser cette session' })).toBeNull()
    expect(within(volet).queryByRole('button', { name: /Passer en/ })).toBeNull()
    expect(within(volet).getByRole('button', { name: 'Autoriser' })).toBeTruthy()
    expect(within(volet).getByRole('button', { name: 'Refuser' })).toBeTruthy()
    fireEvent.click(within(volet).getByRole('button', { name: 'Plus tard' }))
    expect(app.Autoriser).toHaveBeenCalledWith(false, false, false, true)
    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: 'Confirmation d’écriture' })).toBeNull())
  })

  it('autorisation_reportee : carte de fin, Reprendre relance, Laisser range', async () => {
    vi.mocked(app.ReprendreEtape).mockResolvedValue(undefined)
    await connecter()
    emettre('autorisation_reportee', {
      id: 'etape-1',
      phrase: 'SAM veut supprimer 1 fichier.',
      effets: [{ genre: 'supprimer', phrase: 'Supprimer ce fichier', cibles: ['C:/docs/a.txt'] }],
    })
    const carte = await screen.findByText('SAM veut supprimer 1 fichier.')
    expect(carte.closest('.carte-reportee')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Reprendre' }))
    expect(app.ReprendreEtape).toHaveBeenCalledWith('etape-1')
    await waitFor(() => expect(screen.queryByText('SAM veut supprimer 1 fichier.')).toBeNull())

    emettre('autorisation_reportee', { id: 'etape-2', phrase: 'Autre étape reportée.', effets: [] })
    await screen.findByText('Autre étape reportée.')
    fireEvent.click(screen.getByRole('button', { name: 'Laisser' }))
    await waitFor(() => expect(screen.queryByText('Autre étape reportée.')).toBeNull())
    expect(app.ReprendreEtape).toHaveBeenCalledTimes(1)
  })

  it('recherche_spontanee : carte accueil, En parler envoie, Pas intéressé refuse', async () => {
    vi.mocked(app.RechercheSpontaneeRefuser).mockResolvedValue(undefined)
    await connecter()
    emettre('recherche_spontanee', {
      id: 'rech-1',
      sujet: 'les onduleurs',
      texte: 'Un nouveau modèle est sorti.',
      sources: [{ titre: 'Source exemple', url: 'https://exemple.com/article' }],
    })
    const carte = (await screen.findByText(/Tu parlais de les onduleurs/)).closest('.carte-spontanee') as HTMLElement
    expect(carte.textContent).toContain('Un nouveau modèle est sorti.')
    expect(within(carte).getByRole('link', { name: 'Source exemple' }).getAttribute('href'))
      .toBe('https://exemple.com/article')
    fireEvent.click(within(carte).getByRole('button', { name: 'En parler' }))
    await waitFor(() => expect(app.EnvoyerMessage).toHaveBeenCalled())
    expect(String(vi.mocked(app.EnvoyerMessage).mock.calls.at(-1)?.[0])).toContain('les onduleurs')
    await waitFor(() => expect(document.querySelector('.carte-spontanee')).toBeNull())

    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    emettre('recherche_spontanee', {
      id: 'rech-2', sujet: 'les prix', texte: 'Ça a baissé.', sources: [],
    })
    // La carte ne vit que sur l'accueil : la conversation est ouverte,
    // elle attendra le retour à l'accueil (pas d'affichage ici).
    expect(document.querySelector('.carte-spontanee')).toBeNull()
  })

  it('recherche_spontanee : Pas intéressé appelle le refus et retire la carte', async () => {
    vi.mocked(app.RechercheSpontaneeRefuser).mockResolvedValue(undefined)
    await connecter()
    emettre('recherche_spontanee', {
      id: 'rech-3', sujet: 'les disques', texte: 'Nouveau prix.', sources: [],
    })
    await screen.findByText(/Tu parlais de les disques/)
    fireEvent.click(screen.getByRole('button', { name: 'Pas intéressé' }))
    expect(app.RechercheSpontaneeRefuser).toHaveBeenCalledWith('rech-3')
    await waitFor(() => expect(document.querySelector('.carte-spontanee')).toBeNull())
  })

  it('migration Plan → Auto : phrase exacte et Revenir à Plan', async () => {
    vi.mocked(app.ParametresLire).mockResolvedValue({
      ...PARAMETRES_DEFAUT, permission: 'auto', permission_migration: true,
    })
    await connecter()
    const bandeau = await screen.findByText(
      'SAM travaille maintenant tout seul. Il te demande seulement avant de supprimer, modifier un de tes fichiers, envoyer ou payer.',
    )
    expect(bandeau.closest('.bandeau-migration')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Revenir à Plan' }))
    await waitFor(() =>
      expect(app.ParametresEcrire).toHaveBeenCalledWith('permission', 'lecture'))
    await waitFor(() => expect(document.querySelector('.bandeau-migration')).toBeNull())
  })

  it('Paramètres Agent : case recherche spontanée activée, limites 150 / 120 min', async () => {
    await connecter()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    fireEvent.click(await screen.findByText('Paramètres'))
    const panneau = document.querySelector('.modale-carte') as HTMLElement
    fireEvent.click(within(panneau).getByRole('button', { name: 'Agent' }))
    const caseRecherche = within(panneau).getByRole('button', {
      name: 'SAM cherche pour moi de temps en temps',
    })
    expect(caseRecherche.getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(caseRecherche)
    await waitFor(() =>
      expect(app.ParametresEcrire).toHaveBeenCalledWith('recherche_spontanee', false))
    const caseClasseur = within(panneau).getByRole('button', { name: 'SAM prend des notes' })
    expect(caseClasseur.getAttribute('aria-pressed')).toBe('true')
    expect(within(panneau).getByText(
      "Les fiches restent sur ce PC. Une fiche utile est envoyée au modèle d'IA avec ton message, sauf si elle est privée.",
    )).toBeTruthy()
    fireEvent.click(caseClasseur)
    await waitFor(() =>
      expect(app.ParametresEcrire).toHaveBeenCalledWith('classeur_actif', false))
    expect((within(panneau).getByLabelText(/Exécutions de code max/) as HTMLInputElement).value)
      .toBe('150')
    expect((within(panneau).getByLabelText(/Durée max/) as HTMLInputElement).value).toBe('120')
    // Plan / Build / Auto toujours à la même place
    for (const nom of ['Plan', 'Build', 'Auto']) {
      expect(within(panneau).getByRole('button', { name: nom })).toBeTruthy()
    }
  })

  it('Stop pendant le volet : fermé aussitôt, sans attendre la fin du tour', async () => {
    await connecter()
    emettre('tour_debut')
    emettre('autorisation_demandee', EFFETS)
    await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })
    fireEvent.click(screen.getByRole('button', { name: 'Arrêter' }))
    expect(app.Arreter).toHaveBeenCalled()
    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: 'Confirmation d’écriture' })).toBeNull())
  })
})


describe('lot 19-20 : classeur sous les réponses', () => {
  it('ligne « Noté dans », clic ouvre la fiche dans Mémoire > Classeur', async () => {
    vi.mocked(app.ClasseurLire).mockResolvedValue({
      fiche: {
        cle: 'materiel/onduleur', rayon: 'materiel', nom: 'onduleur',
        titre: 'Onduleur', autres_noms: [], liens: [], privee: false,
        maj: '2026-12-31', nb_faits: 1,
        faits: [{ index: 0, date: '2026-12-31', origine: 'dit', texte: 'Batteries changées.' }],
      },
    })
    await connecter()
    emettre('tour_debut')
    emettre('texte_delta', { texte: 'Bien noté.' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    emettre('classeur_note', {
      note_id: 'n1',
      notes: [{ cle: 'materiel/onduleur', titre: 'Onduleur', rayon: 'materiel', action: 'ajout' }],
    })
    const ligne = await screen.findByRole('button', { name: /📝 Noté dans : Onduleur/ })
    expect(screen.getByRole('button', { name: 'Annuler' })).toBeTruthy()
    fireEvent.click(ligne)
    const memoire = await screen.findByRole('dialog', { name: 'Mémoire' })
    expect(within(memoire).getByRole('tab', { name: 'Classeur' }).getAttribute('aria-selected'))
      .toBe('true')
    await waitFor(() => expect(app.ClasseurLire).toHaveBeenCalledWith('materiel/onduleur'))
    expect(await screen.findByText('Batteries changées.')).toBeTruthy()
  })

  it('Annuler retire la ligne et appelle le pont', async () => {
    await connecter()
    emettre('tour_debut')
    emettre('texte_delta', { texte: 'Bien noté.' })
    emettre('tour_fin', { meta: { repondu: true, code_execute: false, temps: 1 } })
    emettre('classeur_note', {
      note_id: 'n2',
      notes: [{ cle: 'pannes/switch', titre: 'Switch', rayon: 'pannes', action: 'ajout' }],
    })
    const annuler = await screen.findByRole('button', { name: 'Annuler' })
    fireEvent.click(annuler)
    await waitFor(() => expect(app.ClasseurAnnulerNote).toHaveBeenCalledWith('n2'))
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: /Noté dans : Switch/ })).toBeNull())
  })
})

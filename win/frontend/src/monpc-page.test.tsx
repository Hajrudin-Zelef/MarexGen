// Lot 16A : page « Mon PC » à la place du chat (même mécanique
// qu'Actualités), barre étroite et un écran par sujet, sections avec
// état écrit, lecture seule (boutons = pages Windows à clé fixe et
// « Demander à SAM » sans envoi), alertes dans la page et dans
// Paramètres > Mon PC.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'

// Même double du seam wails que actualites-page.test.tsx.
vi.mock('./wails', () => {
  const cache = new Map<string, ReturnType<typeof vi.fn>>()
  const app = new Proxy(
    {},
    {
      get: (_cible, prop) => {
        if (typeof prop !== 'string') return undefined
        if (!cache.has(prop)) cache.set(prop, vi.fn(async () => undefined))
        return cache.get(prop)
      },
    },
  )
  return { app, souscrire: vi.fn(), surDepotFichiers: vi.fn() }
})

import Chat from './Chat'
import { app, souscrire } from './wails'
import { PARAMETRES_DEFAUT } from './parametres'
import { REGLAGES_ALERTES_DEFAUT } from './monpc'
import type { EtatSante } from './monpc'

const ecouteurs = new Map<string, (data: unknown) => void>()

function emettrePont(nom: string, data: Record<string, unknown> = {}): void {
  const cb = ecouteurs.get(`pont:${nom}`)
  if (!cb) throw new Error(`aucun abonné à pont:${nom}`)
  act(() => cb(data))
}

const MAINTENANT = new Date().toISOString()

const ETAT: EtatSante = {
  version: 1,
  releveLe: MAINTENANT,
  niveau: 'rouge',
  phrase: 'Un point demande ton attention tout de suite : Sécurité.',
  sections: [
    { cle: 'maj', nom: 'Mises à jour Windows', niveau: 'vert', phrase: 'Aucune mise à jour de sécurité en attente.', present: true, releveLe: MAINTENANT },
    { cle: 'applis', nom: 'Applications', niveau: 'orange', phrase: '3 applications à mettre à jour.', present: true, releveLe: MAINTENANT },
    { cle: 'securite', nom: 'Sécurité', niveau: 'rouge', phrase: 'Aucun antivirus actif.', present: true, releveLe: MAINTENANT },
    { cle: 'disque', nom: 'Disque', niveau: 'vert', phrase: 'Disques sains.', present: true, releveLe: MAINTENANT },
    { cle: 'batterie', nom: 'Batterie', niveau: 'absent', phrase: '', present: false },
    { cle: 'plantages', nom: 'Plantages', niveau: 'orange', phrase: '2 arrêts brutaux en 30 jours.', present: true, releveLe: MAINTENANT },
    { cle: 'place', nom: 'Place occupée', niveau: 'inconnu', phrase: 'Place non mesurée.', present: true, releveLe: MAINTENANT, erreur: 'délai dépassé pendant la mesure' },
  ],
  maj: {
    cle: 'maj', nom: 'Mises à jour Windows', niveau: 'vert',
    phrase: 'Aucune mise à jour de sécurité en attente.', present: true,
    securite: [], autres: [],
    pilotes: [
      { titre: 'Pilote graphique' },
      { titre: 'Pilote réseau' },
    ],
    redemarrageEnAttente: false,
  },
  applis: {
    cle: 'applis', nom: 'Applications', niveau: 'orange',
    phrase: '3 applications à mettre à jour.', present: true,
    etat: 'ok', total: 3,
    prioritaires: [{ nom: 'Navigateur Exemple', id: 'ex.nav', version: '1.0', disponible: '2.0' }],
    autres: [
      { nom: 'Appli B', id: 'ex.b', version: '1', disponible: '2' },
      { nom: 'Appli C', id: 'ex.c', version: '1', disponible: '2' },
    ],
  },
  securite: {
    cle: 'securite', nom: 'Sécurité', niveau: 'rouge',
    phrase: 'Aucun antivirus actif.', present: true,
    antivirus: [{ nom: 'Antivirus Exemple', actif: false }],
    pareFeu: [
      { nom: 'Privé', actif: true },
      { nom: 'Public', actif: false },
    ],
    signaturesDate: MAINTENANT,
    signaturesAgeJours: 5,
  },
  disque: {
    cle: 'disque', nom: 'Disque', niveau: 'vert', phrase: 'Disques sains.', present: true,
    disques: [{
      nom: 'SSD Exemple', media: 'SSD', etat: 'Healthy', tailleOctets: 512 * 1024 ** 3,
      usureNote: 'non lisible sans droits administrateur',
    }],
  },
  batterie: {
    cle: 'batterie', nom: 'Batterie', niveau: 'absent', phrase: '', present: false,
  },
  plantages: {
    cle: 'plantages', nom: 'Plantages', niveau: 'orange',
    phrase: '2 arrêts brutaux en 30 jours.', present: true,
    applis: [{
      nom: 'appli.exe', nombre: 6, nombre7Jours: 5, derniereDate: MAINTENANT,
      module: 'module.dll', code: '0xc0000005',
      phraseCode: 'Accès mémoire invalide.',
    }],
    arrets: [{ date: MAINTENANT, ecranBleu: true }],
    arrets30Jours: 2, arrets7Jours: 2, ecransBleus: 1,
    constat: '2 arrêts brutaux constatés en 30 jours, dont 1 écran bleu.',
    causesPossibles: ['Alimentation instable'],
  },
  place: {
    cle: 'place', nom: 'Place occupée', niveau: 'inconnu',
    phrase: 'Place non mesurée.', present: true,
    erreur: 'délai dépassé pendant la mesure',
    elements: [
      { cle: 'temp', nom: 'Fichiers temporaires', tailleOctets: 2 * 1024 ** 3, nettoyableSansRisque: true },
      { cle: 'telechargements', nom: 'Téléchargements', tailleOctets: 5 * 1024 ** 3, nettoyableSansRisque: false },
    ],
    appDataTop: [{ nom: 'GrosDossier', tailleOctets: 3 * 1024 ** 3 }],
    totalNettoyableOctets: 2 * 1024 ** 3,
    totalATrierOctets: 5 * 1024 ** 3,
    releveLe: MAINTENANT,
  },
  historique: [
    { date: MAINTENANT, section: 'securite', de: 'vert', a: 'rouge', phrase: 'Aucun antivirus actif.' },
  ],
  reglages: REGLAGES_ALERTES_DEFAUT,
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
  vi.mocked(app.ListerSessions).mockResolvedValue([
    { id: 's1', titre: 'Session un', 'modifié': '' },
  ])
  vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT })
  vi.mocked(app.ActualitesEtat).mockResolvedValue({
    actif: true, articles: [], sources: [], nouveautes: 0, enCours: false,
  })
  vi.mocked(app.MonPCEtat).mockResolvedValue(ETAT)
  vi.mocked(app.MonPCReglagesAlertes).mockResolvedValue(REGLAGES_ALERTES_DEFAUT)
  vi.mocked(app.MonPCOuvrirPageWindows).mockImplementation(async (cle: string) => ({ valeur: cle }))
  vi.mocked(app.RappelsManques).mockResolvedValue([])
  vi.mocked(app.Raccourci).mockResolvedValue({ valeur: 'Ctrl+Espace' })
  vi.mocked(app.StatutDictee).mockResolvedValue({ disponible: false })
  vi.mocked(app.StatutPartage).mockResolvedValue({ disponible: false, actif: false })
  vi.mocked(app.VlcDisponible).mockResolvedValue(false)
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

async function ouvrirChat(): Promise<void> {
  render(<Chat surDeconnexion={vi.fn()} />)
  await screen.findByText('Parler à SAM')
  fireEvent.click(screen.getByRole('button', { name: 'Demander à SAM' })) // de l’Accueil au chat
  await waitFor(() => expect(ecouteurs.has('pont:erreur')).toBe(true))
  await screen.findByRole('textbox', { name: 'Message' })
}

async function ouvrirPage(): Promise<void> {
  fireEvent.click(screen.getByRole('button', { name: /^Mon PC$/ }))
  await screen.findByRole('heading', { level: 1, name: 'Mon PC' })
  await screen.findByText(/Un point demande ton attention/)
}

// Barre étroite de la page : le nom peut suivre un compteur (« 3 Que faire ? »).
function ecran(nom: RegExp): void {
  const menu = screen.getByRole('navigation', { name: 'Menu de Mon PC' })
  fireEvent.click(within(menu).getByRole('button', { name: nom }))
}

function ouvrirSection(nom: RegExp): void {
  ecran(/^Sections$/)
  fireEvent.click(screen.getByRole('button', { name: nom }))
}

const contenu = () => document.querySelector('.monpc-ecran') as HTMLElement

// Le même bouton est dans l'en-tête et sur l'écran.
const verifier = (nom = 'Vérifier maintenant') =>
  within(screen.getByRole('heading', { level: 1, name: 'Mon PC' }).closest('header') as HTMLElement)
    .getByRole('button', { name: nom }) as HTMLButtonElement

describe('lot 16A : page Mon PC à la place du chat', () => {
  it('page pleine : rien du chat, entrée active, chat monté inerte', async () => {
    await ouvrirChat()
    await ouvrirPage()

    expect(screen.queryByRole('textbox', { name: 'Message' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Mode compact' })).toBeNull()
    expect(screen.queryByRole('dialog', { name: 'Mon PC' })).toBeNull()
    const chat = document.querySelector('.chat-contenu') as HTMLElement & { inert?: boolean }
    expect(chat.className).toContain('chat-masque')
    expect(chat.inert === true || chat.hasAttribute('inert')).toBe(true)
    expect(chat.getAttribute('aria-hidden')).toBe('true')
    expect(screen.getByRole('button', { name: /^Mon PC$/ }).className).toContain('actif')
    expect(screen.getByRole('button', { name: 'Accueil' }).className).not.toContain('actif')
    // Entrée sous « Actualités » dans la barre latérale.
    const nav = document.querySelector('.colonne-gauche nav') as HTMLElement
    const libelles = within(nav).getAllByRole('button').map((b) => b.textContent)
    expect(libelles.indexOf('Mon PC')).toBe(libelles.indexOf('Actualités') + 1)
    // Tableau de bord : état général, heure du relevé, Gardien.
    expect(screen.getByText(/Relevé à/)).toBeTruthy()
    expect(screen.getByRole('heading', { level: 2, name: 'Ton PC a besoin de toi.' })).toBeTruthy()
    expect(document.querySelectorAll('.monpc-tuiles button')).toHaveLength(6)
    expect(screen.getByRole('heading', { name: 'Gardien du PC' })).toBeTruthy()
    // Aucun onglet : une barre étroite, l'écran affiché est annoncé.
    expect(screen.queryByRole('tab')).toBeNull()
    ecran(/^Vérifier$/)
    expect(screen.getByRole('button', { name: 'Vérifier', current: 'page' })).toBeTruthy()
    expect(screen.getByText(/en lecture seule/)).toBeTruthy()
  })

  it('retour Accueil, session et « + » ramènent au chat', async () => {
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Accueil' }))
    fireEvent.click(screen.getByRole('button', { name: 'Demander à SAM' }))
    await screen.findByRole('textbox', { name: 'Message' })
    expect(screen.queryByRole('heading', { level: 1, name: 'Mon PC' })).toBeNull()

    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Parler à SAM' }))
    fireEvent.click(screen.getByRole('button', { name: 'Session un' }))
    expect(app.OuvrirSession).toHaveBeenCalledWith('s1')
    await screen.findByRole('textbox', { name: 'Message' })

    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Parler à SAM' }))
    fireEvent.click(screen.getByRole('button', { name: 'Nouvelle discussion' }))
    expect(app.NouvelleSession).toHaveBeenCalled()
    await screen.findByRole('textbox', { name: 'Message' })
  })

  it('autre panneau quitte la page ; les alertes s’ouvrent dans la page', async () => {
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    await screen.findByRole('dialog', { name: 'Mémoire' })
    expect(screen.queryByRole('heading', { level: 1, name: 'Mon PC' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Fermer le panneau' }))

    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Réglages des alertes Mon PC' }))
    expect(await screen.findByRole('heading', { level: 2, name: 'Alertes Mon PC' })).toBeTruthy()
    expect(screen.queryByRole('dialog', { name: 'Paramètres' })).toBeNull()
    expect(screen.getByRole('heading', { level: 1, name: 'Mon PC' })).toBeTruthy()
  })

  it('sections : rouges d’abord, par famille, état écrit ; batterie absente masquée', async () => {
    await ouvrirChat()
    await ouvrirPage()

    const lignes = Array.from(document.querySelectorAll('.monpc-tuiles button')).map((e) => e.textContent)
    expect(lignes).toEqual([
      'Vérifier', 'Mises à jour Windows', 'SécuritéÀ corriger', 'Place occupéeNon lu',
      'PlantagesÀ surveiller', 'ApplicationsÀ surveiller',
    ])
    fireEvent.click(screen.getByRole('button', { name: 'Toutes les sections (6)' }))
    const noms = (famille: string) => within(screen.getByRole('region', { name: famille }))
      .getAllByRole('button').map((b) => b.getAttribute('aria-label')?.split(' : ')[0])
    expect(noms('Protection')).toEqual([
      'Sécurité — À corriger', 'Mises à jour Windows — OK', 'Applications — À surveiller',
    ])
    expect(noms('Santé du PC')).toEqual([
      'Disque — OK', 'Plantages — À surveiller', 'Place occupée — Non lu',
    ])
    expect(screen.queryByText('Batterie')).toBeNull()
  })

  it('un écran par section : sécurité, applis prioritaires, pilotes, plantages, disque', async () => {
    await ouvrirChat()
    await ouvrirPage()

    ouvrirSection(/^Sécurité —/)
    expect(screen.getByRole('heading', { level: 2, name: 'Sécurité' })).toBeTruthy()
    expect(within(contenu()).getByText(/Antivirus Exemple/)).toBeTruthy()
    expect(within(contenu()).getByText('inactif')).toBeTruthy()
    expect(within(contenu()).getByText('coupé')).toBeTruthy()
    // Fermer ramène à la liste.
    fireEvent.click(screen.getByRole('button', { name: 'Fermer' }))
    expect(screen.getByRole('heading', { level: 2, name: 'Sections' })).toBeTruthy()

    ouvrirSection(/^Applications —/)
    expect(within(contenu()).getByRole('heading', { name: 'À faire en premier (1)' })).toBeTruthy()
    expect(within(contenu()).getByText(/Navigateur Exemple/)).toBeTruthy()
    expect(within(contenu()).getByRole('heading', { name: 'Autres applications (2)' })).toBeTruthy()

    ouvrirSection(/^Mises à jour Windows —/)
    expect(within(contenu()).getByRole('heading', { name: 'Pilotes facultatifs (2)' })).toBeTruthy()

    ouvrirSection(/^Plantages —/)
    const detail = await screen.findByRole('region', { name: 'Détail' })
    expect(within(detail).getByText(/arrêts brutaux constatés/)).toBeTruthy()
    expect(within(detail).getByText(/appli\.exe/)).toBeTruthy()
    expect(within(detail).getAllByText(/écran bleu/).length).toBeGreaterThan(0)
    // Causes présentées comme telles, pas comme un diagnostic.
    expect(within(detail).getByText(/Causes possibles/)).toBeTruthy()
    expect(within(detail).getByText(/pas un diagnostic/)).toBeTruthy()
    expect(within(detail).getByText(/Alimentation instable/)).toBeTruthy()

    ouvrirSection(/^Disque —/)
    expect(within(contenu()).getByText(/non lisible sans droits administrateur/)).toBeTruthy()
  })

  it('place en erreur : raison + dernier résultat réussi gardé, avec sa date', async () => {
    await ouvrirChat()
    await ouvrirPage()
    ouvrirSection(/^Place occupée —/)
    const detail = contenu()
    expect(within(detail).getByText(/n'a pas pu être lue : délai dépassé/)).toBeTruthy()
    expect(within(detail).getByText(/Dernier relevé réussi/)).toBeTruthy()
    expect(within(detail).getByText(/Fichiers temporaires/)).toBeTruthy()
  })

  it('lecture partielle : avertissement affiché sur l’écran de la section', async () => {
    const etat = structuredClone(ETAT)
    etat.securite.niveau = 'inconnu'
    etat.securite.phrase = "Je n'ai pas pu vérifier l'antivirus."
    etat.securite.avertissement = "Je n'ai pas pu vérifier l'antivirus."
    etat.securite.antivirusIllisible = true
    const section = etat.sections.find((s) => s.cle === 'securite')
    if (section) {
      section.niveau = 'inconnu'
      section.phrase = etat.securite.phrase
      section.avertissement = etat.securite.avertissement
    }
    vi.mocked(app.MonPCEtat).mockResolvedValue(etat)
    await ouvrirChat()
    await ouvrirPage()
    ouvrirSection(/^Sécurité —/)
    const detail = contenu()
    expect(within(detail).getAllByText(/pas pu vérifier l'antivirus/).length).toBeGreaterThan(0)
    expect(within(detail).getByRole('note')).toBeTruthy()
  })

  it('place lisible : nettoyable sans risque, à trier, top AppData, date', async () => {
    const etat = structuredClone(ETAT)
    etat.place.niveau = 'orange'
    etat.place.phrase = '7 Go occupés.'
    delete etat.place.erreur
    const section = etat.sections.find((s) => s.cle === 'place')
    if (section) {
      section.niveau = 'orange'
      section.phrase = '7 Go occupés.'
      delete section.erreur
    }
    vi.mocked(app.MonPCEtat).mockResolvedValue(etat)
    await ouvrirChat()
    await ouvrirPage()
    ouvrirSection(/^Place occupée —/)
    expect(screen.getByRole('heading', { level: 2, name: /2,0 Go nettoyables sans risque/ })).toBeTruthy()
    const detail = await screen.findByRole('region', { name: 'Détail' })
    expect(within(detail).getByText(/Nettoyable sans risque par l'outil de Windows/)).toBeTruthy()
    expect(within(detail).getByText(/à trier à la main/)).toBeTruthy()
    expect(within(detail).getByText(/Fichiers temporaires/)).toBeTruthy()
    expect(within(detail).getByText(/GrosDossier/)).toBeTruthy()
    expect(within(detail).getByText(/Relevé du/)).toBeTruthy()
  })

  it('batterie présente : section affichée avec son pourcentage', async () => {
    const etat = structuredClone(ETAT)
    etat.batterie = {
      cle: 'batterie', nom: 'Batterie', niveau: 'orange',
      phrase: 'Batterie à 65 % de sa capacité d’origine.', present: true,
      capaciteActuelleMwh: 12000, capaciteOrigineMwh: 18500, santePourcent: 65,
    }
    const section = etat.sections.find((s) => s.cle === 'batterie')
    if (section) {
      section.niveau = 'orange'
      section.phrase = etat.batterie.phrase
      section.present = true
    }
    vi.mocked(app.MonPCEtat).mockResolvedValue(etat)
    await ouvrirChat()
    await ouvrirPage()
    ouvrirSection(/^Batterie —/)
    const detail = contenu()
    expect(within(detail).getByText(/Santé de la batterie : 65 %/)).toBeTruthy()
    fireEvent.click(within(detail).getByRole('button', { name: 'Ouvrir Batterie' }))
    expect(app.MonPCOuvrirPageWindows).toHaveBeenCalledWith('batterie')
  })

  it('applis : accord winget demandé et winget absent dits en clair', async () => {
    const accord = structuredClone(ETAT)
    accord.applis.etat = 'accord-demande'
    vi.mocked(app.MonPCEtat).mockResolvedValue(accord)
    await ouvrirChat()
    await ouvrirPage()
    ouvrirSection(/^Applications —/)
    expect(await screen.findByText(/ne les\s+accepte jamais à ta place/)).toBeTruthy()
    cleanup()

    const absent = structuredClone(ETAT)
    absent.applis.etat = 'winget-absent'
    vi.mocked(app.MonPCEtat).mockResolvedValue(absent)
    await ouvrirChat()
    await ouvrirPage()
    ouvrirSection(/^Applications —/)
    expect(await screen.findByText(/winget n'est pas installé/)).toBeTruthy()
  })

  it('boutons pages Windows : clés fixes seulement', async () => {
    await ouvrirChat()
    await ouvrirPage()
    const cas: Array<[RegExp, string, string]> = [
      [/^Mises à jour Windows —/, 'Ouvrir Windows Update', 'windows-update'],
      [/^Applications —/, 'Ouvrir Applications installées', 'applications'],
      [/^Sécurité —/, 'Ouvrir Sécurité Windows', 'securite'],
      [/^Place occupée —/, 'Ouvrir Stockage', 'stockage'],
    ]
    for (const [ligne, libelle, cle] of cas) {
      ouvrirSection(ligne)
      fireEvent.click(await screen.findByRole('button', { name: libelle }))
      expect(app.MonPCOuvrirPageWindows).toHaveBeenCalledWith(cle)
    }
    expect(app.MonPCOuvrirPageWindows).toHaveBeenCalledTimes(4)
  })

  it('historique 30 jours : le plus récent en haut ; rien = dit en clair', async () => {
    const etat = structuredClone(ETAT)
    etat.historique = [
      { date: MAINTENANT, section: 'disque', de: 'vert', a: 'orange', phrase: 'Changement ancien' },
      { date: MAINTENANT, section: 'securite', de: 'vert', a: 'rouge', phrase: 'Aucun antivirus actif.' },
    ]
    vi.mocked(app.MonPCEtat).mockResolvedValue(etat)
    await ouvrirChat()
    await ouvrirPage()
    ecran(/^Historique$/)
    const lignes = within(screen.getByRole('table')).getAllByRole('row').map((l) => l.textContent)
    expect(lignes).toHaveLength(3)
    expect(lignes[1]).toContain('OK → À corriger')
    expect(lignes[2]).toContain('Changement ancien')
    cleanup()

    vi.mocked(app.MonPCEtat).mockResolvedValue({ ...ETAT, historique: [] })
    await ouvrirChat()
    await ouvrirPage()
    ecran(/^Historique$/)
    expect(screen.getByText(/Aucun changement d'état ces 30 derniers jours/)).toBeTruthy()
  })

  it('Vérifier maintenant : enCours grisé, fin par monpc:maj', async () => {
    vi.mocked(app.MonPCVerifierMaintenant).mockResolvedValue({ ...ETAT, enCours: true })
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(verifier())
    await waitFor(() => expect(verifier('Vérification en cours…').disabled).toBe(true))

    vi.mocked(app.MonPCEtat).mockResolvedValue({
      ...ETAT, enCours: false, phrase: 'Relevé terminé, phrase à jour.',
    })
    const cb = ecouteurs.get('monpc:maj')
    if (!cb) throw new Error('aucun abonné à monpc:maj')
    act(() => cb('rouge'))
    await screen.findByText(/Relevé terminé, phrase à jour/)
    expect(verifier().disabled).toBe(false)
  })

  it('Vérifier maintenant refusé (anti-spam) : dit à l’écran', async () => {
    vi.mocked(app.MonPCVerifierMaintenant).mockResolvedValue({ ...ETAT, enCours: false })
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(verifier())
    expect(await screen.findByText(/moins d’une minute/)).toBeTruthy()
  })

  it('Demander à SAM : question posée dans la saisie, sans envoyer', async () => {
    await ouvrirChat()
    await ouvrirPage()
    ecran(/^SAM$/)
    fireEvent.click(screen.getByRole('button', { name: 'Demander à SAM par quoi commencer' }))
    const saisie = await screen.findByRole('textbox', { name: 'Message' }) as HTMLTextAreaElement
    expect(saisie.value).toContain('Regarde l\'état de mon PC')
    expect(saisie.value).toContain('par quoi commencer')
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
    expect(screen.queryByRole('heading', { level: 1, name: 'Mon PC' })).toBeNull()
  })

  it('Demander à SAM par section, brouillon préservé (ajout à la suite)', async () => {
    await ouvrirChat()
    const saisie = screen.getByRole('textbox', { name: 'Message' }) as HTMLTextAreaElement
    fireEvent.change(saisie, { target: { value: 'mon brouillon' } })
    await ouvrirPage()
    ouvrirSection(/^Sécurité —/)
    const detail = contenu()
    fireEvent.click(within(detail).getByRole('button', { name: 'Demander à SAM' }))

    const retour = await screen.findByRole('textbox', { name: 'Message' }) as HTMLTextAreaElement
    expect(retour.value.startsWith('mon brouillon ')).toBe(true)
    expect(retour.value).toContain('section « Sécurité »')
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
  })

  it('Demander à SAM bloqué pendant Godmode', async () => {
    await ouvrirChat()
    await ouvrirPage()
    ecran(/^SAM$/)
    emettrePont('godmode', { actif: false, attente: true })

    const bouton = screen.getByRole('button', { name: 'Demander à SAM par quoi commencer' })
    expect((bouton as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(bouton)
    // Toujours sur la page, rien envoyé, saisie inchangée.
    expect(screen.getByRole('heading', { level: 1, name: 'Mon PC' })).toBeTruthy()
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
    const champ = document.querySelector('.champ-message-saisie') as HTMLTextAreaElement
    expect(champ.value).toBe('')
    // Point sur Accueil : SAM attend une réponse.
    expect(screen.getByRole('button', { name: 'Parler à SAM, SAM attend ta réponse' })).toBeTruthy()
  })

  it('Demander à SAM bloqué pendant une autorisation', async () => {
    await ouvrirChat()
    await ouvrirPage()
    ecran(/Que faire/)
    emettrePont('autorisation_demandee', {
      code: "open('sortie.txt', 'w').write('x')",
      langage: 'python', permission: 'ecriture', mode: 'agent',
    })
    const bouton = await screen.findByRole('button', { name: 'Demander à SAM par quoi commencer' })
    expect((bouton as HTMLButtonElement).disabled).toBe(true)
    expect(screen.getByRole('button', { name: 'Parler à SAM, SAM attend ta réponse' })).toBeTruthy()
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
  })
})

describe('lot 16B : clic sur la bulle du bilan', () => {
  it('monpc:ouvrir ouvre la page Mon PC', async () => {
    await ouvrirChat()
    const cb = ecouteurs.get('monpc:ouvrir')
    if (!cb) throw new Error('aucun abonné à monpc:ouvrir')
    act(() => cb(undefined))
    await screen.findByRole('heading', { level: 1, name: 'Mon PC' })
    expect(screen.getByRole('button', { name: /^Mon PC$/ }).className).toContain('actif')
  })
})

describe('lot 16A : Paramètres > Mon PC', () => {
  it('écran « Alertes » de la page : mêmes réglages, en interrupteurs', async () => {
    await ouvrirChat()
    await ouvrirPage()
    ecran(/^Alertes$/)
    const pareFeu = await screen.findByRole('switch', { name: 'Pare-feu coupé' })
    expect((pareFeu as HTMLInputElement).checked).toBe(true)
    fireEvent.click(pareFeu)
    expect(app.MonPCDefinirReglagesAlertes).toHaveBeenCalledWith(
      expect.objectContaining({ pareFeuCoupe: false, toutCouper: false }),
    )
    expect(screen.getByRole('switch', { name: 'Gardien : son' })).toBeTruthy()
    expect(screen.getByRole('switch', { name: 'Bulle du bilan de la semaine (le lundi)' })).toBeTruthy()
  })

  it('8 cases + tout couper, branchées sur les bindings', async () => {
    await ouvrirChat()
    fireEvent.click(screen.getByRole('button', { name: /Avatar SAM/ }))
    fireEvent.click(within((await screen.findByText('Paramètres')).closest('.menu-avatar') as HTMLElement)
      .getByText('Paramètres'))
    const dialogue = await screen.findByRole('dialog', { name: 'Paramètres' })
    fireEvent.click(within(dialogue).getByRole('button', { name: 'Mon PC' }))

    const libelles = [
      'Aucun antivirus actif', 'Pare-feu coupé', 'Disque non sain', 'Écran bleu',
      'Arrêts brutaux répétés (3 en 7 jours)',
      'Redémarrage en attente depuis 3 jours',
      'Mise à jour de sécurité en attente depuis 7 jours',
      'Même application plantée 5 fois en 7 jours',
    ]
    for (const libelle of libelles) {
      const case_ = await within(dialogue).findByRole('checkbox', { name: libelle })
      expect((case_ as HTMLInputElement).checked).toBe(true)
    }
    expect(app.MonPCReglagesAlertes).toHaveBeenCalled()

    fireEvent.click(within(dialogue).getByRole('checkbox', { name: 'Pare-feu coupé' }))
    expect(app.MonPCDefinirReglagesAlertes).toHaveBeenCalledWith(
      expect.objectContaining({ pareFeuCoupe: false, toutCouper: false }),
    )

    fireEvent.click(
      within(dialogue).getByRole('checkbox', { name: 'Tout couper (aucune alerte Mon PC)' }),
    )
    expect(app.MonPCDefinirReglagesAlertes).toHaveBeenCalledWith(
      expect.objectContaining({ toutCouper: true }),
    )
    // Tout coupé : les cases d'alerte sont grisées, leurs réglages gardés.
    expect((within(dialogue).getByRole('checkbox', { name: 'Écran bleu' }) as HTMLInputElement).disabled)
      .toBe(true)
  })
})

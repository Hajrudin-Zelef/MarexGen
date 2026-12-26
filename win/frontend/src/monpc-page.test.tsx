// Lot 16A : page « Mon PC » à la place du chat (même mécanique
// qu'Actualités), sections triées rouges d'abord avec état écrit,
// détails dépliés, lecture seule (boutons = pages Windows à clé fixe
// et « Demander à SAM » sans envoi), Paramètres > Mon PC.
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
  await screen.findByText('Sessions récentes')
  await waitFor(() => expect(ecouteurs.has('pont:erreur')).toBe(true))
  await screen.findByRole('textbox', { name: 'Message' })
}

async function ouvrirPage(): Promise<void> {
  fireEvent.click(screen.getByRole('button', { name: /^Mon PC$/ }))
  await screen.findByRole('heading', { level: 1, name: 'Mon PC' })
  await screen.findByText(/Un point demande ton attention/)
}

function ligneSection(nom: RegExp): HTMLElement {
  return screen.getByRole('button', { name: nom })
}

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
    // État général : pastille, phrase, heure du relevé, lecture seule.
    expect(screen.getByText(/Relevé à/)).toBeTruthy()
    expect(screen.getByText(/en lecture seule/)).toBeTruthy()
    // Lot 16E : bloc Gardien en haut de la page.
    expect(screen.getByRole('heading', { name: 'Gardien du PC' })).toBeTruthy()
  })

  it('retour Accueil, session et « + » ramènent au chat', async () => {
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Accueil' }))
    await screen.findByRole('textbox', { name: 'Message' })
    expect(screen.queryByRole('heading', { level: 1, name: 'Mon PC' })).toBeNull()

    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Session un' }))
    expect(app.OuvrirSession).toHaveBeenCalledWith('s1')
    await screen.findByRole('textbox', { name: 'Message' })

    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Nouvelle session' }))
    expect(app.NouvelleSession).toHaveBeenCalled()
    await screen.findByRole('textbox', { name: 'Message' })
  })

  it('autre panneau et Paramètres quittent la page', async () => {
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))
    await screen.findByRole('dialog', { name: 'Mémoire' })
    expect(screen.queryByRole('heading', { level: 1, name: 'Mon PC' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Fermer le panneau' }))

    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Réglages des alertes Mon PC' }))
    await screen.findByRole('dialog', { name: 'Paramètres' })
    expect(screen.queryByRole('heading', { level: 1, name: 'Mon PC' })).toBeNull()
  })

  it('tri rouges, orange, non lu, OK ; état écrit ; batterie absente masquée', async () => {
    await ouvrirChat()
    await ouvrirPage()

    const lignes = Array.from(document.querySelectorAll('.monpc-ligne-nom'))
      .map((e) => e.textContent)
    expect(lignes).toEqual([
      'Sécurité', 'Applications', 'Plantages', 'Place occupée',
      'Mises à jour Windows', 'Disque',
    ])
    expect(screen.queryByText('Batterie')).toBeNull()
    // État écrit, pas seulement la couleur.
    expect(screen.getAllByText('À corriger').length).toBeGreaterThan(0)
    expect(screen.getAllByText('À surveiller').length).toBe(2)
    expect(screen.getByText('Non lu')).toBeTruthy()
    expect(screen.getAllByText('OK').length).toBe(2)
  })

  it('détail déplié : sécurité, applis prioritaires, pilotes repliés, plantages', async () => {
    await ouvrirChat()
    await ouvrirPage()

    fireEvent.click(ligneSection(/^Sécurité —/))
    const detailSecu = await screen.findByRole('region', { name: 'Détail : Sécurité' })
    expect(within(detailSecu).getByText(/Antivirus Exemple/)).toBeTruthy()
    expect(within(detailSecu).getByText(/inactif/)).toBeTruthy()
    expect(within(detailSecu).getByText(/coupé/)).toBeTruthy()
    expect(ligneSection(/^Sécurité —/).getAttribute('aria-expanded')).toBe('true')

    fireEvent.click(ligneSection(/^Applications —/))
    const detailApplis = await screen.findByRole('region', { name: 'Détail : Applications' })
    expect(within(detailApplis).getByText(/À faire en premier/)).toBeTruthy()
    expect(within(detailApplis).getByText(/Navigateur Exemple/)).toBeTruthy()
    expect(within(detailApplis).getByText(/Autres applications \(2\)/)).toBeTruthy()

    fireEvent.click(ligneSection(/^Mises à jour Windows —/))
    const detailMaj = await screen.findByRole('region', { name: 'Détail : Mises à jour Windows' })
    expect(within(detailMaj).getByText(/Pilotes facultatifs \(2\)/)).toBeTruthy()

    fireEvent.click(ligneSection(/^Plantages —/))
    const detailPlant = await screen.findByRole('region', { name: 'Détail : Plantages' })
    expect(within(detailPlant).getByText(/arrêts brutaux constatés/)).toBeTruthy()
    expect(within(detailPlant).getByText(/appli\.exe/)).toBeTruthy()
    expect(within(detailPlant).getAllByText(/écran bleu/).length).toBeGreaterThan(0)
    // Causes présentées comme telles, pas comme un diagnostic.
    expect(within(detailPlant).getByText(/Causes possibles/)).toBeTruthy()
    expect(within(detailPlant).getByText(/pas un diagnostic/)).toBeTruthy()
    expect(within(detailPlant).getByText(/Alimentation instable/)).toBeTruthy()

    fireEvent.click(ligneSection(/^Disque —/))
    const detailDisque = await screen.findByRole('region', { name: 'Détail : Disque' })
    expect(within(detailDisque).getByText(/non lisible sans droits administrateur/)).toBeTruthy()
  })

  it('place en erreur : raison + dernier résultat réussi gardé, avec sa date', async () => {
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(ligneSection(/^Place occupée —/))
    const detail = await screen.findByRole('region', { name: 'Détail : Place occupée' })
    expect(within(detail).getByText(/n'a pas pu être lue : délai dépassé/)).toBeTruthy()
    expect(within(detail).getByText(/Dernier relevé réussi/)).toBeTruthy()
    expect(within(detail).getByText(/Fichiers temporaires/)).toBeTruthy()
  })

  it('lecture partielle : avertissement affiché dans le détail', async () => {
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
    fireEvent.click(ligneSection(/^Sécurité —/))
    const detail = await screen.findByRole('region', { name: 'Détail : Sécurité' })
    expect(within(detail).getByText(/pas pu vérifier l'antivirus/)).toBeTruthy()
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
    fireEvent.click(ligneSection(/^Place occupée —/))
    const detail = await screen.findByRole('region', { name: 'Détail : Place occupée' })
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
    fireEvent.click(ligneSection(/^Batterie —/))
    const detail = await screen.findByRole('region', { name: 'Détail : Batterie' })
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
    fireEvent.click(ligneSection(/^Applications —/))
    expect(await screen.findByText(/ne les\s+accepte jamais à ta place/)).toBeTruthy()
    cleanup()

    const absent = structuredClone(ETAT)
    absent.applis.etat = 'winget-absent'
    vi.mocked(app.MonPCEtat).mockResolvedValue(absent)
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(ligneSection(/^Applications —/))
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
      fireEvent.click(ligneSection(ligne))
      fireEvent.click(await screen.findByRole('button', { name: libelle }))
      expect(app.MonPCOuvrirPageWindows).toHaveBeenCalledWith(cle)
      fireEvent.click(ligneSection(ligne))
    }
    expect(app.MonPCOuvrirPageWindows).toHaveBeenCalledTimes(4)
  })

  it('historique 30 jours affiché, repliable si long', async () => {
    await ouvrirChat()
    await ouvrirPage()
    expect(screen.getByRole('heading', { name: 'Historique (30 jours)' })).toBeTruthy()
    expect(screen.getByText(/OK → À corriger/)).toBeTruthy()
    cleanup()

    const long = structuredClone(ETAT)
    long.historique = Array.from({ length: 10 }, (_, i) => ({
      date: MAINTENANT, section: 'disque', de: 'vert', a: 'orange',
      phrase: `Changement ${i}`,
    }))
    vi.mocked(app.MonPCEtat).mockResolvedValue(long)
    await ouvrirChat()
    await ouvrirPage()
    expect(screen.getByText('Voir les 10 changements')).toBeTruthy()
  })

  it('Vérifier maintenant : enCours grisé, fin par monpc:maj', async () => {
    vi.mocked(app.MonPCVerifierMaintenant).mockResolvedValue({ ...ETAT, enCours: true })
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Vérifier maintenant' }))
    const bouton = await screen.findByRole('button', { name: 'Vérification en cours…' })
    expect((bouton as HTMLButtonElement).disabled).toBe(true)

    vi.mocked(app.MonPCEtat).mockResolvedValue({
      ...ETAT, enCours: false, phrase: 'Relevé terminé, phrase à jour.',
    })
    const cb = ecouteurs.get('monpc:maj')
    if (!cb) throw new Error('aucun abonné à monpc:maj')
    act(() => cb('rouge'))
    await screen.findByText(/Relevé terminé, phrase à jour/)
    expect((screen.getByRole('button', { name: 'Vérifier maintenant' }) as HTMLButtonElement).disabled)
      .toBe(false)
  })

  it('Vérifier maintenant refusé (anti-spam) : dit à l’écran', async () => {
    vi.mocked(app.MonPCVerifierMaintenant).mockResolvedValue({ ...ETAT, enCours: false })
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Vérifier maintenant' }))
    expect(await screen.findByText(/moins d’une minute/)).toBeTruthy()
  })

  it('Demander à SAM : question posée dans la saisie, sans envoyer', async () => {
    await ouvrirChat()
    await ouvrirPage()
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
    fireEvent.click(ligneSection(/^Sécurité —/))
    const detail = await screen.findByRole('region', { name: 'Détail : Sécurité' })
    fireEvent.click(within(detail).getByRole('button', { name: 'Demander à SAM' }))

    const retour = await screen.findByRole('textbox', { name: 'Message' }) as HTMLTextAreaElement
    expect(retour.value.startsWith('mon brouillon ')).toBe(true)
    expect(retour.value).toContain('section « Sécurité »')
    expect(app.EnvoyerMessage).not.toHaveBeenCalled()
  })

  it('Demander à SAM bloqué pendant Godmode', async () => {
    await ouvrirChat()
    await ouvrirPage()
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
    expect(screen.getByRole('button', { name: 'Accueil — SAM attend ta réponse' })).toBeTruthy()
  })

  it('Demander à SAM bloqué pendant une autorisation', async () => {
    await ouvrirChat()
    await ouvrirPage()
    emettrePont('autorisation_demandee', {
      code: "open('sortie.txt', 'w').write('x')",
      langage: 'python', permission: 'ecriture', mode: 'agent',
    })
    const bouton = await screen.findByRole('button', { name: 'Demander à SAM par quoi commencer' })
    expect((bouton as HTMLButtonElement).disabled).toBe(true)
    expect(screen.getByRole('button', { name: 'Accueil — SAM attend ta réponse' })).toBeTruthy()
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
  it('8 cases + tout couper, branchées sur les bindings', async () => {
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Réglages des alertes Mon PC' }))
    const dialogue = await screen.findByRole('dialog', { name: 'Paramètres' })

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

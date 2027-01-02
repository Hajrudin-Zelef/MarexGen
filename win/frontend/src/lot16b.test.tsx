import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'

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

import MonPC from './components/panneaux/MonPC'
import ParametresMonPC from './components/panneaux/ParametresMonPC'
import { app } from './wails'
import {
  ALERTES_MONPC,
  ETAT_MONPC_VIDE,
  NOMS_SECTIONS,
  PAGE_WINDOWS_SECTION,
  REGLAGES_ALERTES_DEFAUT,
  dureeUsageLisible,
  tailleLisible,
} from './monpc'
import type { BaseSection, BilanSemaine, EtatSante, NiveauSante, SectionImprimantes, SectionReseau } from './monpc'

const MAINTENANT = '2026-12-25T12:00:00+01:00'

function etatBase(): EtatSante {
  return {
    ...ETAT_MONPC_VIDE,
    niveau: 'orange',
    phrase: 'Un point à regarder : Réseau.',
    releveLe: MAINTENANT,
    sections: [],
    historique: [],
  }
}

function props(etat: EtatSante, surcharge: Partial<Parameters<typeof MonPC>[0]> = {}) {
  return {
    etat,
    demandeBloquee: false,
    visible: true,
    surVerifier: vi.fn(async () => etat),
    surDemander: vi.fn(),
    surIgnorerConseil: vi.fn(async () => etat),
    ...surcharge,
  }
}

function section(cle: string, nom: string, niveau: NiveauSante = 'orange', phrase = ''): BaseSection {
  return { cle, nom, niveau, phrase, present: true, releveLe: MAINTENANT }
}

// Barre étroite de la page : le nom peut suivre un compteur (« 3 Que faire ? »).
function ecran(nom: RegExp): void {
  const menu = screen.getByRole('navigation', { name: 'Menu de Mon PC' })
  fireEvent.click(within(menu).getByRole('button', { name: nom }))
}

async function ouvrirSection(nom: RegExp): Promise<HTMLElement> {
  ecran(/^Sections$/)
  fireEvent.click(screen.getByRole('button', { name: nom }))
  return screen.findByRole('region', { name: 'Détail' })
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(app.MonPCReglagesAlertes).mockResolvedValue({ ...REGLAGES_ALERTES_DEFAUT })
  vi.mocked(app.MonPCDefinirReglagesAlertes).mockImplementation(async (r) => r)
  vi.mocked(app.MonPCOuvrirPageWindows).mockImplementation(async (cle: string) => ({ valeur: cle }))
})
afterEach(() => cleanup())

describe('lot 16b : retouches 16a et miroirs', () => {
  it('arrondi identique partout (une décimale) et durées lisibles', () => {
    expect(tailleLisible(142.4 * 1024 ** 2)).toBe('142,4 Mo')
    expect(tailleLisible(2 * 1024 ** 3)).toBe('2,0 Go')
    expect(tailleLisible(512)).toBe('512 o')
    expect(dureeUsageLisible(0)).toBe('0 min')
    expect(dureeUsageLisible(45)).toBe('45 min')
    expect(dureeUsageLisible(125)).toBe('2 h 05')
  })

  it('nouvelles sections : noms, pages Windows et cases d’alerte', () => {
    expect(NOMS_SECTIONS.reseau).toBe('Réseau')
    expect(NOMS_SECTIONS.imprimantes).toBe('Imprimantes')
    expect(NOMS_SECTIONS.appareils).toBe('Appareils')
    expect(PAGE_WINDOWS_SECTION.reseau?.cle).toBe('reseau')
    expect(PAGE_WINDOWS_SECTION.imprimantes?.cle).toBe('imprimantes')
    expect(PAGE_WINDOWS_SECTION.appareils).toBeUndefined()
    expect(ALERTES_MONPC.some((a) => a.cle === 'imprimanteService')).toBe(true)
    expect(ALERTES_MONPC.some((a) => a.cle === 'travailImpressionBloque')).toBe(true)
    expect(ALERTES_MONPC.some((a) => a.cle === 'appareilEnErreur')).toBe(true)
    expect(REGLAGES_ALERTES_DEFAUT.bilanSemaineBulle).toBe(true)
  })
})

describe('lot 16b : page Mon PC — conseils, réseau, imprimantes, appareils, bilan', () => {
  it('conseils dans « Que faire ? » : page Windows, Demander à SAM, Ignorer ; rien si vide', async () => {
    const etat = etatBase()
    etat.conseils = [
      { id: 'applis-exposees', phrase: 'Mets à jour tes applications exposées.', raison: '2 applications exposées.',
        action: 'page', clePage: 'applications', gravite: 2 },
      { id: 'batterie-arrets', phrase: 'Fais contrôler la batterie et son connecteur.',
        raison: 'Cause possible, pas certaine : batterie sous 50 % et arrêts brutaux.', action: 'sam',
        question: 'Que vérifier pour la batterie ?', gravite: 3 },
    ]
    const surIgnorerConseil = vi.fn(async () => etat)
    const surDemander = vi.fn()
    const { rerender } = render(<MonPC {...props(etat, { surIgnorerConseil, surDemander })} />)
    ecran(/Que faire/)
    const conseils = screen.getByRole('heading', { name: 'Conseils (2)' }).closest('details') as HTMLDetailsElement
    conseils.open = true
    expect(within(conseils).getByRole('heading', { name: /Mets à jour tes applications exposées/ })).toBeTruthy()
    expect(within(conseils).getByText(/Cause possible, pas certaine/)).toBeTruthy()
    fireEvent.click(within(conseils).getByRole('button', { name: 'Ouvrir Applications installées' }))
    await waitFor(() => expect(app.MonPCOuvrirPageWindows).toHaveBeenCalledWith('applications'))
    fireEvent.click(within(conseils).getByRole('button', { name: 'Demander à SAM' }))
    expect(surDemander).toHaveBeenCalledWith('Que vérifier pour la batterie ?')
    fireEvent.click(within(conseils).getAllByRole('button', { name: 'Ignorer' })[0]!)
    await waitFor(() => expect(surIgnorerConseil).toHaveBeenCalledWith('applis-exposees'))

    const vide = etatBase()
    vide.conseils = []
    rerender(<MonPC {...props(vide)} />)
    expect(screen.queryByRole('heading', { name: /^Conseils/ })).toBeNull()
  })

  it('réseau : carte lisible, mesures, déconnexions, aucune adresse ; ping bloqué', async () => {
    const etat = etatBase()
    const reseau: SectionReseau = {
      ...section('reseau', 'Réseau', 'orange', 'Internet est lent, ton Wi-Fi est bon.'),
      carte: { type: 'wifi', debitMbps: 143, signalPourcent: 94, bande: '2,4 GHz', canal: 6 },
      boxMs: 3, boxMaxMs: 4, internetMs: 411.5, internetMaxMs: 679,
      dnsOk: true, dnsMs: 18, httpsOk: true, deconnexions7Jours: 7, probleme: 'connexion',
    }
    etat.sections = [section('reseau', 'Réseau', 'orange', reseau.phrase)]
    etat.reseau = reseau
    render(<MonPC {...props(etat)} />)
    const detail = await ouvrirSection(/^Réseau —/)
    expect(within(detail).getByText('Wi-Fi')).toBeTruthy()
    expect(within(detail).getByText(/143 Mbps/)).toBeTruthy()
    expect(within(detail).getByText(/signal 94 % · 2,4 GHz · canal 6/)).toBeTruthy()
    expect(within(detail).getByText(/moyenne 412 ms · max 679 ms/)).toBeTruthy()
    expect(within(detail).getByText(/7 déconnexions Wi-Fi en 7 jours/)).toBeTruthy()
    expect(within(detail).getByText(/la connexion est en cause/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Ouvrir Réseau' }))
    await waitFor(() => expect(app.MonPCOuvrirPageWindows).toHaveBeenCalledWith('reseau'))
    cleanup()

    const bloque = structuredClone(etat)
    bloque.reseau = {
      ...reseau, mesureBloquee: true, internetMs: undefined, internetMaxMs: undefined,
      boxMs: undefined, boxMaxMs: undefined, probleme: undefined, niveau: 'vert',
      phrase: 'Mesure bloquée par ce réseau.',
    }
    bloque.sections = [section('reseau', 'Réseau', 'vert', bloque.reseau.phrase)]
    render(<MonPC {...props(bloque)} />)
    const detail2 = await ouvrirSection(/^Réseau —/)
    expect(within(detail2).getByText(/Mesure bloquée par ce réseau/)).toBeTruthy()
  })

  it('imprimantes : réelles visibles, virtuelles à part, port muet, jamais « elle marche »', async () => {
    const etat = etatBase()
    const imprimantes: SectionImprimantes = {
      ...section('imprimantes', 'Imprimantes', 'vert', "Windows ne signale pas d'erreur sur les imprimantes."),
      serviceEtat: 'en cours', parDefaut: 'Universal Document Converter',
      imprimantes: [
        { nom: 'MGPRI011', virtuelle: false, parDefaut: false, reseau: true, portTeste: true, portRepond: true, travauxEnAttente: 2, travailPlusAncienMinutes: 20 },
        { nom: 'iR-ADV C5535', virtuelle: false, parDefaut: false, reseau: true, portTeste: true, portRepond: false, travauxEnAttente: 0 },
      ],
      virtuelles: [
        { nom: 'Universal Document Converter', virtuelle: true, parDefaut: true, travauxEnAttente: 0 },
        { nom: 'OneNote (Desktop)', virtuelle: true, parDefaut: false, travauxEnAttente: 0 },
      ],
    }
    etat.sections = [section('imprimantes', 'Imprimantes', 'vert', imprimantes.phrase)]
    etat.imprimantes = imprimantes
    render(<MonPC {...props(etat)} />)
    const detail = await ouvrirSection(/^Imprimantes —/)
    expect(within(detail).getByText(/MGPRI011/)).toBeTruthy()
    expect(within(detail).getByText(/ne répond pas d'ici : éteinte, ou tu n'es pas sur le même réseau/)).toBeTruthy()
    expect(within(detail).getAllByText(/Windows ne signale pas d'erreur/).length).toBeGreaterThan(0)
    expect(within(detail).getByText(/2 travaux en attente, le plus ancien depuis 20 min/)).toBeTruthy()
    expect(within(detail).queryByText(/travailx/)).toBeNull()
    expect(within(detail).queryByText(/elle marche/i)).toBeNull()
    expect(within(detail).getByRole('heading', { name: 'Imprimantes virtuelles (2)' })).toBeTruthy()
    expect(within(detail).getAllByText(/Universal Document Converter/).length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: 'Ouvrir Imprimantes' }))
    await waitFor(() => expect(app.MonPCOuvrirPageWindows).toHaveBeenCalledWith('imprimantes'))
  })

  it('appareils : phrases et codes, pas de bouton de page', async () => {
    const etat = etatBase()
    etat.sections = [section('appareils', 'Appareils', 'orange', '1 appareil en erreur : HP T87 System Firmware.')]
    etat.appareils = {
      ...section('appareils', 'Appareils', 'orange', '1 appareil en erreur : HP T87 System Firmware.'),
      appareils: [
        { nom: 'HP T87 System Firmware', code: 10, phrase: 'Cet appareil ne peut pas démarrer.' },
        { nom: 'Desactive', code: 22, phrase: 'Cet appareil est désactivé.', information: true },
      ],
    }
    render(<MonPC {...props(etat)} />)
    const detail = await ouvrirSection(/^Appareils —/)
    expect(within(detail).getByText(/HP T87 System Firmware/)).toBeTruthy()
    expect(within(detail).getByText(/code 10 · Cet appareil ne peut pas démarrer/)).toBeTruthy()
    expect(within(detail).getByText(/code 22 · Cet appareil est désactivé/)).toBeTruthy()
    expect(within(detail).getByText(/\(information\)/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: /^Ouvrir / })).toBeNull()
  })

  it('bilan de la semaine : trous et moins de 3 jours ; historique sur son écran', async () => {
    const bilan: BilanSemaine = {
      debut: '2026-12-19', fin: '2026-12-25',
      jours: [
        { date: '2026-12-24', minutes: 0 },
        { date: '2026-12-25', minutes: 125 },
      ],
      applications: [{ nom: 'chrome.exe', minutes: 45 }, { nom: 'word.exe', minutes: 20 }],
      arretsBrutaux: 2, plantages: 3,
      ameliorations: ['Disque : À surveiller → OK.'],
      degradations: ['Sécurité : OK → À corriger.'],
      joursDonnees: 2,
      avertissement: 'Moins de 3 jours de données (2) : le bilan est incomplet.',
    }
    const etat = etatBase()
    etat.bilan = bilan
    etat.historique = [{ date: MAINTENANT, section: 'securite', de: 'vert', a: 'rouge', phrase: 'x' }]
    render(<MonPC {...props(etat)} />)
    ecran(/^Bilan$/)
    expect(screen.getByRole('heading', { level: 2, name: 'Bilan de la semaine' })).toBeTruthy()
    const bloc = document.querySelector('.monpc-ecran') as HTMLElement
    expect(within(bloc).getByText(/Moins de 3 jours de données/)).toBeTruthy()
    expect(within(bloc).getByText('chrome.exe')).toBeTruthy()
    expect(within(bloc).getByText('PC allumé par jour')).toBeTruthy()
    expect(within(bloc).getByText('Applications le plus souvent au premier plan')).toBeTruthy()
    expect(within(bloc).getByText(/2 h 05/)).toBeTruthy()
    expect(bloc.textContent).toContain('Arrêts brutaux : 2')
    expect(bloc.textContent).toContain('Plantages : 3')
    expect(within(bloc).getByText(/Disque : À surveiller → OK/)).toBeTruthy()
    expect(within(bloc).getByText(/Sécurité : OK → À corriger/)).toBeTruthy()
    ecran(/^Historique$/)
    expect(screen.getByRole('heading', { level: 2, name: 'Historique (30 jours)' })).toBeTruthy()
    expect(screen.getByRole('table').textContent).toContain('OK → À corriger')
  })

  it('place : une seule mention par ligne (pas de doublon note/libellé)', async () => {
    const etat = etatBase()
    const place = {
      ...section('place', 'Place occupée', 'vert', '2,0 Go nettoyables, 3,0 Go à trier.'),
      elements: [
        { cle: 'temp', nom: 'Fichiers temporaires', tailleOctets: 2 * 1024 ** 3,
          nettoyableSansRisque: true, note: 'par Paramètres > Stockage' },
        { cle: 'telechargements', nom: 'Téléchargements', tailleOctets: 3 * 1024 ** 3,
          nettoyableSansRisque: false, note: 'à trier à la main' },
      ],
      appDataTop: [], totalNettoyableOctets: 2 * 1024 ** 3, totalATrierOctets: 3 * 1024 ** 3,
    }
    etat.sections = [place]
    etat.place = place
    render(<MonPC {...props(etat)} />)
    const detail = await ouvrirSection(/^Place occupée —/)
    const texte = detail.textContent ?? ''
    expect(texte).toContain('2,0 Go')
    expect(texte).not.toContain('à trier à trier')
    expect(texte).not.toContain('nettoyable sans risque via Windows · se nettoie')
    expect(within(detail).getByText(/nettoyable sans risque via Windows · par Paramètres/)).toBeTruthy()
    expect(within(detail).getAllByText(/à trier à la main/).length).toBeGreaterThan(0)
  })

  it('réseau : câble sans « Wi-Fi » dans le détail, avertissement affiché une seule fois, ms entières', async () => {
    const etat = etatBase()
    const reseau: SectionReseau = {
      ...section('reseau', 'Réseau', 'orange', 'Internet est lent, ta connexion par câble est bonne.'),
      carte: { type: 'cable', debitMbps: 1000 },
      boxMs: 12.3456, boxMaxMs: 20, internetMs: 411.5, internetMaxMs: 679,
      dnsOk: true, httpsOk: true, deconnexions7Jours: 0, probleme: 'connexion',
      avertissement: 'Localisation désactivée : les informations sans fil n\'ont pas pu être lues.',
    }
    etat.sections = [section('reseau', 'Réseau', 'orange', reseau.phrase)]
    etat.sections[0]!.avertissement = reseau.avertissement
    etat.reseau = reseau
    render(<MonPC {...props(etat)} />)
    const detail = await ouvrirSection(/^Réseau —/)
    const texte = detail.textContent ?? ''
    expect(texte).toContain('Câble')
    expect(texte).toContain('moyenne 12 ms')
    expect(texte.toLowerCase()).not.toContain('wi-fi')
    expect(screen.getAllByText(/Localisation désactivée/)).toHaveLength(1)
  })

  it('Paramètres > Mon PC : nouvelles alertes et bulle du bilan', async () => {
    render(<ParametresMonPC />)
    const appareil = await screen.findByRole('checkbox', { name: 'Nouvel appareil en erreur' })
    fireEvent.click(appareil)
    await waitFor(() => expect(app.MonPCDefinirReglagesAlertes).toHaveBeenCalledWith(
      expect.objectContaining({ appareilEnErreur: false })))
    fireEvent.click(screen.getByRole('tab', { name: 'Bilan de la semaine' }))
    const bulle = screen.getByRole('checkbox', { name: 'Bulle du bilan de la semaine (le lundi)' })
    fireEvent.click(bulle)
    await waitFor(() => expect(app.MonPCDefinirReglagesAlertes).toHaveBeenCalledWith(
      expect.objectContaining({ bilanSemaineBulle: false })))
  })
})

// Lot 17-bis : « Actualités » est une page pleine place du chat (pas un
// panneau) — chat monté caché et inerte derrière, retour par la barre
// latérale seulement, point sur « Parler à SAM » si SAM attend, onglet et
// position retrouvés, autres panneaux inchangés.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'

// Double du seam wails : tout binding répond undefined par défaut, les
// retours utiles sont posés dans beforeEach. souscrire enregistre les
// callbacks pour émettre les événements du pont.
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
import type { ArticleActu, EtatActu } from './actualites'

const ecouteurs = new Map<string, (data: unknown) => void>()

function emettre(nomPont: string, data: Record<string, unknown> = {}): void {
  const cb = ecouteurs.get(`pont:${nomPont}`)
  if (!cb) throw new Error(`aucun abonné à pont:${nomPont}`)
  act(() => cb(data))
}

function article(id: string, sujet: string, extra: Partial<ArticleActu> = {}): ArticleActu {
  return {
    id,
    titre: `Article ${id}`,
    description: `Texte de ${id}`,
    url: `https://exemple.fr/${id}`,
    sourceId: 's1',
    source: 'Exemple',
    sujet,
    date: new Date(Date.now() - 12 * 60000).toISOString(),
    ...extra,
  }
}

const ETAT: EtatActu = {
  actif: true,
  articles: [
    article('ia1', 'tech', { sousSujet: 'ia' }),
    article('sec1', 'tech', { sousSujet: 'securite' }),
    article('sport1', 'sport', { sousSujet: 'foot' }),
  ],
  sources: [
    { id: 's1', nom: 'Exemple', url: 'https://exemple.fr/feed', sujet: 'tech', actif: true },
  ],
  nouveautes: 0,
  dernierReleve: new Date().toISOString(),
  enCours: false,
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
  vi.mocked(app.ActualitesEtat).mockResolvedValue(ETAT)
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
  fireEvent.click(screen.getByRole('button', { name: /^Actualités/ }))
  await screen.findByRole('heading', { level: 1, name: 'Actualités' })
  await screen.findByText('Article ia1')
}

describe('lot 17-bis : page Actualités à la place du chat', () => {
  it('page pleine : rien du chat, entrée sidebar active, ni cadre ni fermeture', async () => {
    await ouvrirChat()
    await ouvrirPage()

    // Rien du chat n'apparaît : ni saisie, ni accueil, ni Mode compact.
    expect(screen.queryByRole('textbox', { name: 'Message' })).toBeNull()
    expect(screen.queryByRole('heading', { name: /Bonjour|Bonsoir/ })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Mode compact' })).toBeNull()
    // Pas de fermeture ; Retour ramène à la page d'avant (lot 19-40).
    expect(screen.queryByRole('button', { name: 'Fermer le panneau' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Retour à la discussion' })).toBeTruthy()
    // Pas un panneau latéral : pas de dialog Actualités.
    expect(screen.queryByRole('dialog', { name: 'Actualités' })).toBeNull()
    // Le chat reste monté derrière, caché et inerte.
    const chat = document.querySelector('.chat-contenu') as HTMLElement & { inert?: boolean }
    expect(chat.className).toContain('chat-masque')
    // inert : propriété dans WebView2, attribut sous jsdom.
    expect(chat.inert === true || chat.hasAttribute('inert')).toBe(true)
    expect(chat.getAttribute('aria-hidden')).toBe('true')
    expect(chat.querySelector('.champ-message-saisie')).toBeTruthy()
    // « Actualités » est l'entrée active, à la place d'« Accueil ».
    expect(screen.getByRole('button', { name: /^Actualités/ }).className).toContain('actif')
    expect(screen.getByRole('button', { name: 'Accueil' }).className).not.toContain('actif')
  })

  it('texte saisi conservé : Accueil ramène au chat tel quel', async () => {
    await ouvrirChat()
    const saisie = screen.getByRole('textbox', { name: 'Message' }) as HTMLTextAreaElement
    fireEvent.change(saisie, { target: { value: 'brouillon en cours' } })

    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Accueil' }))
    fireEvent.click(screen.getByRole('button', { name: 'Demander à SAM' }))

    const retour = await screen.findByRole('textbox', { name: 'Message' }) as HTMLTextAreaElement
    expect(retour.value).toBe('brouillon en cours')
    expect(screen.queryByRole('heading', { level: 1, name: 'Actualités' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Parler à SAM' }).className).toContain('actif')
  })

  it('une session et « + » ramènent au chat', async () => {
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Parler à SAM' }))
    fireEvent.click(screen.getByRole('button', { name: 'Session un' }))
    expect(app.OuvrirSession).toHaveBeenCalledWith('s1')
    await screen.findByRole('textbox', { name: 'Message' })
    expect(screen.queryByRole('heading', { level: 1, name: 'Actualités' })).toBeNull()

    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Parler à SAM' }))
    fireEvent.click(screen.getByRole('button', { name: 'Nouvelle discussion' }))
    expect(app.NouvelleSession).toHaveBeenCalled()
    await screen.findByRole('textbox', { name: 'Message' })
    expect(screen.queryByRole('heading', { level: 1, name: 'Actualités' })).toBeNull()
  })

  it('SAM attend une autorisation : point sur « Parler à SAM », rien dans la page', async () => {
    await ouvrirChat()
    await ouvrirPage()

    emettre('autorisation_demandee', {
      code: "open('sortie.txt', 'w').write('x')",
      langage: 'python',
      permission: 'ecriture',
      mode: 'agent',
    })

    const discussions = await screen.findByRole('button', { name: 'Parler à SAM, SAM attend ta réponse' })
    expect(discussions.querySelector('.nav-point-attente')).toBeTruthy()
    // Rien dans la page : le volet reste derrière, invisible.
    expect(screen.queryByRole('dialog', { name: 'Confirmation d’écriture' })).toBeNull()
    expect(document.querySelector('.page-actualites')?.textContent).not.toContain('sortie.txt')

    fireEvent.click(discussions)
    await screen.findByRole('dialog', { name: 'Confirmation d’écriture' })
  })

  it('réponse en cours : le flux continue derrière la page', async () => {
    await ouvrirChat()
    emettre('tour_debut')
    emettre('texte_delta', { texte: 'Réponse en cours' })
    await screen.findByText('Réponse en cours')

    await ouvrirPage()
    emettre('texte_delta', { texte: ' et sa suite' })
    // Cachée derrière la page (rien dans la page), pas perdue : le flux
    // a continué dans le chat monté.
    expect(document.querySelector('.page-actualites')?.textContent).not.toContain('Réponse en cours')
    // Lot 16A : rendu vivant throttlé à 5/s, la suite arrive sous 200 ms.
    await waitFor(() =>
      expect(document.querySelector('.chat-contenu')?.textContent).toContain('et sa suite'))

    fireEvent.click(screen.getByRole('button', { name: 'Accueil' }))
    expect(screen.getByText('SAM y travaille')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Reprendre' }))
    await screen.findByText(/Réponse en cours et sa suite/)
  })

  it('retour dans Actualités : même onglet, même sous-filtre, même position', async () => {
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(screen.getByRole('tab', { name: 'Tech' }))
    fireEvent.click(screen.getByRole('button', { name: 'IA' }))
    expect(screen.queryByText('Article sec1')).toBeNull()
    const zone = document.querySelector('.actu-zone') as HTMLElement
    zone.scrollTop = 321

    fireEvent.click(screen.getByRole('button', { name: 'Accueil' }))
    fireEvent.click(screen.getByRole('button', { name: 'Demander à SAM' }))
    await screen.findByRole('textbox', { name: 'Message' })
    await ouvrirPage()

    expect(screen.getByRole('tab', { name: 'Tech' }).getAttribute('aria-selected')).toBe('true')
    expect(screen.getByRole('button', { name: 'IA' }).getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByText('Article ia1')).toBeTruthy()
    expect(screen.queryByText('Article sec1')).toBeNull()
    expect((document.querySelector('.actu-zone') as HTMLElement).scrollTop).toBe(321)
  })

  it('autre panneau : Mémoire s’ouvre en pleine page, page quittée', async () => {
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Mémoire' }))

    const panneau = await screen.findByRole('dialog', { name: 'Mémoire' })
    // Lot 18-4 B : Mémoire en pleine page comme l'Agenda.
    expect(panneau.className).toContain('panneau-plein')
    expect(app.ListerMemoire).toHaveBeenCalled()
    expect(screen.queryByRole('heading', { level: 1, name: 'Actualités' })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Fermer le panneau' }))
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Mémoire' })).toBeNull())
    expect(screen.getByRole('heading', { level: 1, name: 'Actualités' })).toBeTruthy()
  })

  it('bouton réglages : Paramètres > Actualités, fermeture = retour à la page', async () => {
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(screen.getByRole('button', { name: 'Réglages des actualités' }))

    const dialogue = await screen.findByRole('dialog', { name: 'Paramètres' })
    // Section Actualités ouverte directement (sources listées).
    await within(dialogue).findByText('Exemple')
    expect(screen.queryByRole('heading', { level: 1, name: 'Actualités' })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Fermer le panneau' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Actualités' })).toBeTruthy()
  })

  it('Résumer : retour au chat et envoi par le chemin existant', async () => {
    await ouvrirChat()
    await ouvrirPage()
    fireEvent.click(screen.getAllByRole('button', { name: /^Résumer/ })[0] as HTMLElement)

    await screen.findByRole('textbox', { name: 'Message' })
    expect(app.EnvoyerMessage).toHaveBeenCalledWith(
      'Résume cet article en 5 points : Article ia1 https://exemple.fr/ia1',
    )
    expect(screen.queryByRole('heading', { level: 1, name: 'Actualités' })).toBeNull()
  })
})

describe('lot 17-bis v2 : retour sur Actualités sans perdre la position', () => {
  it('le focus du titre passe preventScroll', async () => {
    const focus = vi.spyOn(HTMLElement.prototype, 'focus')
    try {
      await ouvrirChat()
      await ouvrirPage()
      const titre = screen.getByRole('heading', { level: 1, name: 'Actualités' })
      const appels = focus.mock.instances
        .map((instance, i) => ({ instance, options: focus.mock.calls[i]?.[0] }))
        .filter(({ instance }) => instance === titre)
      expect(appels.length).toBeGreaterThan(0)
      expect(appels.every(({ options }) =>
        (options as FocusOptions | undefined)?.preventScroll === true)).toBe(true)
    } finally {
      focus.mockRestore()
    }
  })
})

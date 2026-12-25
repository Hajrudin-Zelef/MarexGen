// Lot 17 : actualités — logique d'écran et panneau (pastille, « N
// nouvelles » sans saut, Annuler, Résumer, ajout de flux, états, logo).
import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'

vi.mock('./wails', () => ({
  app: {
    ActualitesImage: vi.fn(async () => ({})),
    ActualitesOuvrir: vi.fn(async () => undefined),
    ActualitesMasquer: vi.fn(async () => undefined),
    ActualitesEtat: vi.fn(async () => null),
    ActualitesDefinirActif: vi.fn(async () => null),
    ActualitesSourceActif: vi.fn(async () => null),
    ActualitesAjouterSource: vi.fn(async () => ({ etat: null, erreur: 'flux injoignable' })),
    ActualitesRetirerSource: vi.fn(async () => ({ etat: null })),
    ActualitesReinitialiserSources: vi.fn(async () => null),
  },
  souscrire: vi.fn(() => () => undefined),
}))

import { app } from './wails'
import {
  compterNouvelles,
  fusionnerEtatActu,
  etatSource,
  filtrerArticles,
  ilYA,
  ordonnerTout,
  textePastille,
  texteResume,
} from './actualites'
import type { ArticleActu, EtatActu, SourceActu } from './actualites'
import Actualites, { LogoSource } from './components/panneaux/Actualites'
import ParametresActualites from './components/panneaux/ParametresActualites'

function article(id: string, sujet: string, extra: Partial<ArticleActu> = {}): ArticleActu {
  return {
    id,
    titre: `Article ${id}`,
    url: `https://exemple.fr/${id}`,
    sourceId: 's1',
    source: 'Exemple',
    sujet,
    date: new Date(Date.now() - 12 * 60000).toISOString(),
    ...extra,
  }
}

const source: SourceActu = {
  id: 's1',
  nom: 'Exemple',
  url: 'https://exemple.fr/feed',
  sujet: 'tech',
  actif: true,
}

function etatAvec(articles: ArticleActu[]): EtatActu {
  return {
    actif: true,
    articles,
    sources: [source],
    nouveautes: 0,
    dernierReleve: new Date().toISOString(),
    enCours: false,
  }
}

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('lot 17 : logique actualités', () => {
  it('pastille 99+ au plus', () => {
    expect(textePastille(0)).toBe('')
    expect(textePastille(8)).toBe('8')
    expect(textePastille(150)).toBe('99+')
  })

  it('« Tout » : pas plus de 3 de suite du même sujet', () => {
    const articles = [
      article('t1', 'tech'), article('t2', 'tech'), article('t3', 'tech'),
      article('t4', 'tech'), article('t5', 'tech'), article('s1', 'sport'),
      article('t6', 'tech'),
    ]
    const ordre = ordonnerTout(articles).map((a) => a.id)
    expect(ordre.slice(0, 4)).toEqual(['t1', 't2', 't3', 's1'])
    expect(ordre).toHaveLength(7)
  })

  it('filtres onglet et sous-sujet', () => {
    const articles = [
      article('a', 'tech', { sousSujet: 'ia' }),
      article('b', 'tech', { sousSujet: 'securite' }),
      article('c', 'sport', { sousSujet: 'foot' }),
    ]
    expect(filtrerArticles(articles, 'tech', 'ia').map((a) => a.id)).toEqual(['a'])
    expect(filtrerArticles(articles, 'tout', null)).toHaveLength(3)
  })

  it('temps relatif et texte Résumer', () => {
    const maintenant = Date.parse('2026-12-25T18:00:00Z')
    expect(ilYA('2026-12-25T17:48:00Z', maintenant)).toBe('il y a 12 min')
    expect(ilYA('2026-12-25T15:00:00Z', maintenant)).toBe('il y a 3 h')
    expect(texteResume(article('x', 'tech'))).toBe(
      'Résume cet article en 5 points : Article x https://exemple.fr/x',
    )
  })

  it('compte les nouvelles sans toucher à la liste affichée', () => {
    const actuels = [article('a', 'tech'), article('b', 'tech')]
    const nouveaux = [article('c', 'tech'), article('a', 'tech'), article('b', 'tech')]
    expect(compterNouvelles(actuels, nouveaux)).toBe(1)
  })

  it('correction 8 : liste vide, articles affichés directement', () => {
    const vide = etatAvec([])
    const recu = etatAvec([article('a', 'tech'), article('b', 'sport')])
    const fusion = fusionnerEtatActu(vide, recu, true)
    expect(fusion.affiche.articles).toHaveLength(2)
    expect(fusion.enAttente).toBeNull()
  })

  it('correction 9 : seule la liste attend, le reste suit tout de suite', () => {
    const affiche = etatAvec([article('a', 'tech')])
    affiche.enCours = true
    const recu = etatAvec([article('b', 'sport'), article('a', 'tech')])
    recu.enCours = false
    recu.dernierReleve = '2026-12-25T18:05:00Z'
    recu.sources = [{ ...source, enPanne: true }]
    const fusion = fusionnerEtatActu(affiche, recu, true)
    expect(fusion.affiche.articles.map((a) => a.id)).toEqual(['a']) // liste inchangée
    expect(fusion.affiche.enCours).toBe(false)
    expect(fusion.affiche.dernierReleve).toBe('2026-12-25T18:05:00Z')
    expect(fusion.affiche.sources[0]?.enPanne).toBe(true)
    expect(fusion.enAttente).toBe(recu)
  })

  it('états de source', () => {
    const maintenant = Date.now()
    expect(etatSource({ ...source, enPanne: true }, maintenant)).toBe('ne répond pas')
    expect(etatSource(source, maintenant)).toBe('pas encore relevé')
    expect(
      etatSource(
        { ...source, dernierArticle: new Date(maintenant - 3600000).toISOString() },
        maintenant,
      ),
    ).toBe('OK · dernier article il y a 1 h')
  })
})

describe('lot 17 : panneau Actualités', () => {
  function rendre(extra: Partial<Parameters<typeof Actualites>[0]> = {}) {
    const props = {
      etat: etatAvec([article('a', 'tech'), article('b', 'sport')]),
      nouvelles: 0,
      resumeBloque: false,
      surAfficherNouvelles: vi.fn(),
      surResumer: vi.fn(),
      surActualiser: vi.fn(),
      surOuvrirParametres: vi.fn(),
      ...extra,
    }
    render(<Actualites {...props} />)
    return props
  }

  it('affiche les cartes, le logo lettre et « il y a »', () => {
    rendre()
    expect(screen.getByText('Article a')).toBeTruthy()
    expect(screen.getAllByText('il y a 12 min').length).toBeGreaterThan(0)
    expect(screen.getAllByText('E').length).toBeGreaterThan(0) // pastille lettre
    expect(screen.getByRole('tab', { name: 'Tout' })).toBeTruthy()
  })

  it('logo image quand il existe', () => {
    const { container } = render(
      <LogoSource source={{ ...source, logo: 'http://127.0.0.1:1234/actualites/jeton' }} taille={16} />,
    )
    const img = container.querySelector('img.actu-logo')
    expect(img?.getAttribute('src')).toContain('/actualites/')
    expect(img?.getAttribute('width')).toBe('16')
  })

  it('« 8 nouvelles » : bouton, liste inchangée avant clic', () => {
    const props = rendre({ nouvelles: 8 })
    expect(screen.getByText('Article a')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '8 nouvelles' }))
    expect(props.surAfficherNouvelles).toHaveBeenCalledTimes(1)
  })

  it('Pas intéressé puis Annuler', async () => {
    rendre()
    const boutons = screen.getAllByRole('button', { name: 'Pas intéressé' })
    fireEvent.click(boutons[0] as HTMLElement)
    expect(screen.queryByText('Article a')).toBeNull()
    expect(app.ActualitesMasquer).toHaveBeenCalledWith('a', true)
    fireEvent.click(screen.getByRole('button', { name: 'Annuler' }))
    expect(screen.getByText('Article a')).toBeTruthy()
    expect(app.ActualitesMasquer).toHaveBeenCalledWith('a', false)
  })

  it('Résumer envoie l’article, désactivé pendant un tour', () => {
    const props = rendre()
    fireEvent.click(screen.getAllByRole('button', { name: 'Résumer' })[0] as HTMLElement)
    expect(props.surResumer).toHaveBeenCalledWith(expect.objectContaining({ id: 'a' }))
    cleanup()
    rendre({ resumeBloque: true })
    const bouton = screen.getAllByRole('button', { name: 'Résumer' })[0] as HTMLButtonElement
    expect(bouton.disabled).toBe(true)
  })

  it('clic carte : ouverture par le binding, titre grisé', () => {
    rendre()
    fireEvent.click(screen.getByRole('button', { name: /Article a/ }))
    expect(app.ActualitesOuvrir).toHaveBeenCalledWith('a')
    expect(screen.getByText('Article a').className).toContain('actu-ouvert')
  })

  it('correction 13 : Résumer grisé quand un choix est bloqué', () => {
    rendre({ resumeBloque: true })
    for (const bouton of screen.getAllByRole('button', { name: 'Résumer' })) {
      expect((bouton as HTMLButtonElement).disabled).toBe(true)
    }
  })

  it('correction 10 : défilement repris après retour sur « Tout »', () => {
    const observateurs: Array<(entrees: Array<{ isIntersecting: boolean }>) => void> = []
    class FauxObservateur {
      constructor(cb: (entrees: Array<{ isIntersecting: boolean }>) => void) {
        observateurs.push(cb)
      }
      observe() {}
      disconnect() {}
    }
    vi.stubGlobal('IntersectionObserver', FauxObservateur)
    try {
      const articles = Array.from({ length: 100 }, (_, i) => article(`a${i}`, 'tech'))
      rendre({ etat: etatAvec(articles) })
      const declencher = () => {
        act(() => {
          for (const cb of [...observateurs]) cb([{ isIntersecting: true }])
        })
      }
      declencher()
      expect(screen.getByText('Article a79')).toBeTruthy() // 80 rendus
      // Retour sur « Tout » : fenêtre remise à 40, sentinelle remontée,
      // l'observateur doit être recréé (dépendance sentinelle).
      fireEvent.click(screen.getByRole('tab', { name: 'Tout' }))
      expect(screen.queryByText('Article a79')).toBeNull()
      declencher()
      expect(screen.getByText('Article a79')).toBeTruthy()
    } finally {
      vi.unstubAllGlobals()
    }
  })

  it('onglet et sous-filtre', () => {
    rendre({
      etat: etatAvec([
        article('ia1', 'tech', { sousSujet: 'ia' }),
        article('sec1', 'tech', { sousSujet: 'securite' }),
      ]),
    })
    fireEvent.click(screen.getByRole('tab', { name: 'Tech' }))
    fireEvent.click(screen.getByRole('button', { name: 'Sécurité' }))
    expect(screen.queryByText('Article ia1')).toBeNull()
    expect(screen.getByText('Article sec1')).toBeTruthy()
  })
})

describe('lot 17 : Paramètres > Actualités', () => {
  it('interrupteur, sources avec état, ajout testé', async () => {
    const etat = etatAvec([])
    etat.sources = [
      { ...source, dernierArticle: new Date(Date.now() - 600000).toISOString() },
      { ...source, id: 's2', nom: 'Panne', url: 'https://panne.fr/feed', enPanne: true, manuel: true },
    ]
    vi.mocked(app.ActualitesEtat).mockResolvedValue(etat)
    vi.mocked(app.ActualitesAjouterSource).mockResolvedValue({
      etat,
      erreur: 'flux injoignable ou illisible : le site répond 404',
    })
    render(<ParametresActualites />)
    await waitFor(() => expect(screen.getByText('Exemple')).toBeTruthy())
    expect(screen.getByText(/OK · dernier article/)).toBeTruthy()
    expect(screen.getByText('ne répond pas')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Retirer Panne' })).toBeTruthy()
    // Ajout : testé avant d'être gardé, erreur affichée.
    fireEvent.change(screen.getByLabelText('Adresse du flux RSS ou Atom'), {
      target: { value: 'https://exemple.fr/nouveau' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Tester et ajouter' }))
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('404'))
    expect(app.ActualitesAjouterSource).toHaveBeenCalledWith('https://exemple.fr/nouveau', 'tech')
  })
})

// Lot 17 : actualités — logique d'écran et panneau (pastille, « N
// nouvelles » sans saut, Annuler, Résumer, ajout de flux, états, logo).
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'

vi.mock('./wails', () => ({
  app: {
    ActualitesImage: vi.fn(async () => ({})),
    ActualitesOuvrir: vi.fn(async () => undefined),
    ActualitesMasquer: vi.fn(async () => undefined),
    ActualitesEtat: vi.fn(async () => null),
    ActualitesDefinirActif: vi.fn(async () => null),
    ActualitesSourceActif: vi.fn(async () => null),
    ActualitesAjouterSource: vi.fn(async () => ({ etat: null, erreur: 'flux injoignable' })),
    ActualitesImporterBlogs: vi.fn(async () => ({ etat: null, ajoutes: 3, presents: 2 })),
    ActualitesRetirerSource: vi.fn(async () => ({ etat: null })),
    ActualitesReinitialiserSources: vi.fn(async () => null),
    ActualitesLire: vi.fn(async (id: string) => ({
      id, titre: `Article ${id}`, source: 'Exemple', date: new Date().toISOString(),
      url: `https://exemple.fr/${id}`, statut: 'complet', tempsMinutes: 2,
      blocs: [{ type: 'paragraphe', texte: 'Texte inventé de lecture.' }],
      ouvertLe: new Date().toISOString(),
    })),
    ActualitesOuvrirNavigateur: vi.fn(async () => undefined),
    ActualitesImageLecture: vi.fn(async () => ({})),
    ActualitesRetirerCorpus: vi.fn(async () => ({})),
    ActualitesLiensJours: vi.fn(async () => []),
    ActualitesLiensCopie: vi.fn(async () => ({ valeur: '' })),
    ActualitesLiensMarquer: vi.fn(async () => []),
    ActualitesLiensRetirer: vi.fn(async () => []),
    ActualitesLiensDossier: vi.fn(async () => ({})),
    ActualitesDefinirReglagesLecture: vi.fn(async () => null),
    ActualitesRepondreCorpus: vi.fn(async () => null),
    ActualitesTraduire: vi.fn(async () => null),
    ActualitesTraductionArreter: vi.fn(async () => undefined),
    OuvrirLien: vi.fn(async () => undefined),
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
  localStorage.clear() // lot 18-2 G : choix d'affichage/pages par volet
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
    // Lot 17-bis : la raison courte suit « ne répond pas ».
    expect(etatSource({ ...source, enPanne: true, raisonPanne: '403' }, maintenant)).toBe(
      'ne répond pas — 403',
    )
    expect(etatSource({ ...source, enPanne: true, raisonPanne: '  ' }, maintenant)).toBe(
      'ne répond pas',
    )
    expect(etatSource(source, maintenant)).toBe('pas encore relevé')
    expect(
      etatSource(
        { ...source, dernierArticle: new Date(maintenant - 3600000).toISOString() },
        maintenant,
      ),
    ).toBe('OK · dernier article il y a 1 h')
  })
})

describe('lot 17-bis : page Actualités (fil une colonne)', () => {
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

  it('en-tête de page, articles du fil, logo lettre et « il y a »', () => {
    const props = rendre()
    expect(screen.getByRole('heading', { level: 1, name: 'Actualités' })).toBeTruthy()
    expect(screen.getByText(/^Mis à jour à \d{2}:\d{2}$/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    expect(props.surActualiser).toHaveBeenCalledTimes(1)
    // Bouton réglages : ouvre Paramètres > Actualités (mécanisme existant).
    fireEvent.click(screen.getByRole('button', { name: 'Réglages des actualités' }))
    expect(props.surOuvrirParametres).toHaveBeenCalledTimes(1)
    expect(screen.getByText('Article a')).toBeTruthy()
    expect(screen.getAllByText('il y a 12 min').length).toBeGreaterThan(0)
    const pastille = screen.getAllByText('E')[0] as HTMLElement // pastille lettre
    expect(pastille.style.width).toBe('18px')
    expect(screen.getByRole('tab', { name: 'Tout' })).toBeTruthy()
    // Trop peu d'articles pour une une : seulement des cartes.
    expect(document.querySelector('.actu-une')).toBeNull()
    expect(document.querySelectorAll('.actu-carte')).toHaveLength(2)
  })

  it('lot 19-39 : à la une, flèches, puis les autres en cartes sans doublon', () => {
    const noms = 'abcdefghij'.split('')
    rendre({ etat: etatAvec(noms.map((n) => article(n, 'tech',
      n === 'c' ? { image: 'http://127.0.0.1:1/actualites/c' } : {}))) })
    const une = screen.getByRole('region', { name: 'À la une' })
    const titre = () => une.querySelector('.actu-une-titre')?.textContent
    expect(titre()).toBe('Article c') // déjà sa photo : en premier
    expect(une.textContent).toContain('1 sur 5')
    expect(document.querySelectorAll('.actu-carte')).toHaveLength(5)
    fireEvent.click(screen.getByRole('button', { name: 'Article suivant' }))
    expect(titre()).toBe('Article a')
    fireEvent.click(screen.getByRole('button', { name: 'Article précédent' }))
    expect(titre()).toBe('Article c')
    fireEvent.click(screen.getByRole('button', { name: 'Article c' }))
    expect(app.ActualitesLire).toHaveBeenCalledWith('c')
  })

  it('lot 19-39 : recherche dans tous les sujets, sans accents ; Échap efface', () => {
    rendre({ etat: etatAvec([
      article('a', 'tech', { titre: 'Une batterie à énergie solaire' }),
      article('b', 'sport', { titre: 'Le match', description: 'Énergie du solaire' }),
      article('c', 'tech', { titre: 'Autre chose' }),
    ]) })
    fireEvent.click(screen.getByRole('tab', { name: 'Tech' }))
    const champ = screen.getByRole('searchbox', { name: 'Chercher dans les actualités' })
    fireEvent.change(champ, { target: { value: 'ENERGIE solaire' } })
    expect(screen.getByText(/2 articles pour/)).toBeTruthy()
    expect(screen.getByText('Le match')).toBeTruthy()
    expect(screen.queryByText('Autre chose')).toBeNull()
    fireEvent.change(champ, { target: { value: 'zzz' } })
    expect(screen.getByText(/Aucun article pour/)).toBeTruthy()
    fireEvent.keyDown(champ, { key: 'Escape' })
    expect(screen.getByText('Autre chose')).toBeTruthy()
    expect(screen.queryByText('Le match')).toBeNull() // retour à l'onglet Tech
  })

  it('article sans image : rien, pas de fond coloré ni icône sujet', () => {
    const { container } = render(
      <Actualites
        etat={etatAvec([article('a', 'tech', { description: 'Texte court de a' })])}
        nouvelles={0}
        resumeBloque={false}
        surAfficherNouvelles={vi.fn()}
        surResumer={vi.fn()}
        surActualiser={vi.fn()}
        surOuvrirParametres={vi.fn()}
      />,
    )
    expect(container.querySelector('.actu-image')).toBeNull()
    expect(container.querySelector('.actu-vignette')).toBeNull()
    expect(screen.getByText('Texte court de a')).toBeTruthy()
  })

  it('clic texte et image : lecture dans l’appli, titre grisé', () => {
    render(
      <Actualites
        etat={etatAvec([
          article('a', 'tech', {
            description: 'Texte court de a',
            image: 'http://127.0.0.1:1234/actualites/jeton-a',
          }),
        ])}
        nouvelles={0}
        resumeBloque={false}
        surAfficherNouvelles={vi.fn()}
        surResumer={vi.fn()}
        surActualiser={vi.fn()}
        surOuvrirParametres={vi.fn()}
      />,
    )
    const image = document.querySelector('img.actu-image') as HTMLImageElement
    expect(image.getAttribute('src')).toContain('/actualites/')
    fireEvent.click(screen.getByText('Texte court de a'))
    expect(app.ActualitesLire).toHaveBeenCalledWith('a')
    expect(app.ActualitesOuvrir).not.toHaveBeenCalled()
    expect(screen.getAllByText('Article a').some((e) => e.className.includes('actu-ouvert'))).toBe(true)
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

  it('menu « ... » : Pas intéressé puis Annuler 5 s', async () => {
    rendre()
    // « Pas intéressé » vit dans le menu « ... », pas sur l'article.
    expect(screen.queryByRole('menuitem', { name: 'Pas intéressé' })).toBeNull()
    const points = screen.getAllByRole('button', { name: /Plus d'actions/ })
    fireEvent.click(points[0] as HTMLElement)
    expect((points[0] as HTMLElement).getAttribute('aria-expanded')).toBe('true')
    fireEvent.click(screen.getByRole('menuitem', { name: 'Pas intéressé' }))
    expect(screen.queryByText('Article a')).toBeNull()
    expect(app.ActualitesMasquer).toHaveBeenCalledWith('a', true)
    fireEvent.click(screen.getByRole('button', { name: 'Annuler' }))
    expect(screen.getByText('Article a')).toBeTruthy()
    expect(app.ActualitesMasquer).toHaveBeenCalledWith('a', false)
  })

  it('Résumer envoie l’article, désactivé pendant un tour', () => {
    const props = rendre()
    fireEvent.click(screen.getAllByRole('button', { name: /^Résumer/ })[0] as HTMLElement)
    expect(props.surResumer).toHaveBeenCalledWith(expect.objectContaining({ id: 'a' }))
    cleanup()
    rendre({ resumeBloque: true })
    const bouton = screen.getAllByRole('button', { name: /^Résumer/ })[0] as HTMLButtonElement
    expect(bouton.disabled).toBe(true)
  })

  it('menu « ... » au clavier : Échap referme et rend le focus', () => {
    rendre()
    const points = screen.getAllByRole('button', { name: /Plus d'actions/ })[0] as HTMLElement
    fireEvent.click(points)
    const item = screen.getByRole('menuitem', { name: 'Pas intéressé' })
    expect(document.activeElement).toBe(item)
    fireEvent.keyDown(item, { key: 'Escape' })
    expect(screen.queryByRole('menuitem', { name: 'Pas intéressé' })).toBeNull()
    expect(document.activeElement).toBe(points)
  })

  it('clic titre : lecture dans l’appli, Retour retrouve la liste', async () => {
    rendre()
    fireEvent.click(screen.getByRole('button', { name: /^Article a —/ }))
    expect(app.ActualitesLire).toHaveBeenCalledWith('a')
    expect(app.ActualitesOuvrir).not.toHaveBeenCalled()
    expect(await screen.findByText('Texte inventé de lecture.')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /Retour/ }))
    expect(screen.getByText('Article a').className).toContain('actu-ouvert')
  })

  it('correction 13 : Résumer grisé quand un choix est bloqué', () => {
    rendre({ resumeBloque: true })
    for (const bouton of screen.getAllByRole('button', { name: /^Résumer/ })) {
      expect((bouton as HTMLButtonElement).disabled).toBe(true)
    }
  })

  it('lot 18-2 G : pages 50 au départ, retour page 1 sur « Tout »', () => {
    const articles = Array.from({ length: 100 }, (_, i) => article(`a${i}`, 'tech'))
    rendre({ etat: etatAvec(articles) })
    expect(within(screen.getByRole('navigation', { name: 'Pages des actualités' })).getByRole('status').textContent).toBe('1 à 50 sur 100')
    expect(screen.queryByText('Article a79')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Page suivante' }))
    expect(within(screen.getByRole('navigation', { name: 'Pages des actualités' })).getByRole('status').textContent).toBe('51 à 100 sur 100')
    expect(screen.getByText('Article a79')).toBeTruthy()
    // Changement d'onglet puis retour sur « Tout » : page 1.
    fireEvent.click(screen.getByRole('tab', { name: 'Tech' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Tout' }))
    expect(within(screen.getByRole('navigation', { name: 'Pages des actualités' })).getByRole('status').textContent).toBe('1 à 50 sur 100')
    expect(screen.queryByText('Article a79')).toBeNull()
    // Affichage Détail : colonnes titre / source / date.
    const groupe = screen.getByRole('group', { name: 'Affichage des actualités' })
    fireEvent.click(within(groupe).getByRole('button', { name: 'Détail' }))
    expect(screen.getByRole('columnheader', { name: 'Titre' })).toBeTruthy()
    expect(screen.getByRole('columnheader', { name: 'Source' })).toBeTruthy()
  })

  it('onglets au clavier : flèche droite active l’onglet suivant', () => {
    rendre({
      etat: etatAvec([
        article('ia1', 'tech', { sousSujet: 'ia' }),
        article('sport1', 'sport'),
      ]),
    })
    const tout = screen.getByRole('tab', { name: 'Tout' })
    tout.focus()
    fireEvent.keyDown(tout, { key: 'ArrowRight' })
    fireEvent.keyDown(screen.getByRole('tab', { name: 'Blogs' }), { key: 'ArrowRight' })
    const tech = screen.getByRole('tab', { name: 'Tech' })
    expect(tech.getAttribute('aria-selected')).toBe('true')
    expect(document.activeElement).toBe(tech)
    expect(screen.queryByText('Article sport1')).toBeNull()
    expect(screen.getByRole('tabpanel', { name: 'Tech' })).toBeTruthy()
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
      {
        ...source, id: 's3', nom: 'Refus', url: 'https://refus.fr/feed',
        enPanne: true, raisonPanne: '403',
      },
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
    // Lot 17-bis : raison de panne affichée à côté de « ne répond pas ».
    expect(screen.getByText('ne répond pas — 403')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Retirer Panne' })).toBeTruthy()
    // Ajout : testé avant d'être gardé, erreur affichée.
    fireEvent.change(screen.getByLabelText('Adresse du flux RSS ou Atom'), {
      target: { value: 'https://exemple.fr/nouveau' },
    })
    fireEvent.click(screen.getByRole('tab', { name: 'Ajouter un site' }))
    fireEvent.click(screen.getByRole('button', { name: 'Tester et ajouter' }))
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('404'))
    expect(app.ActualitesAjouterSource).toHaveBeenCalledWith('https://exemple.fr/nouveau', 'tech')
  })
})

describe('volet Blogs', () => {
  const source = (id: string, nom: string, extra: Partial<SourceActu> = {}): SourceActu =>
    ({ id, nom, url: `https://exemple.fr/${id}/feed`, sujet: 'blogs', actif: true, blog: true, ...extra }) as SourceActu

  it('liste à part, choix des blogs et import', async () => {
    const etat = {
      actif: true, nouveautes: 0, enCours: false,
      articles: [
        article('billet', 'blogs', { sousSujet: 'tech', sourceId: 'b1' }),
        article('partage', 'tech', { sourceId: 'b2' }),
        article('nouvelle', 'tech', { sourceId: 's9' }),
      ],
      sources: [
        source('b1', 'Blog Un', { sousSujet: 'tech' }),
        source('b2', 'Blog Deux', { sujet: 'tech' }),
        source('b3', 'Blog Trois', { sousSujet: 'sport', actif: false }),
        source('s9', 'Site', { sujet: 'tech', blog: false }),
      ],
    } as EtatActu
    render(
      <Actualites etat={etat} nouvelles={0} resumeBloque={false} visible surAfficherNouvelles={vi.fn()}
        surResumer={vi.fn()} surActualiser={vi.fn()} surOuvrirParametres={vi.fn()} />,
    )
    expect(screen.queryByText('Article billet')).toBeNull()
    fireEvent.click(screen.getByRole('tab', { name: 'Blogs' }))
    expect(screen.getByText('Article billet')).toBeTruthy()
    expect(screen.getByText('Article partage')).toBeTruthy()
    expect(screen.queryByText('Article nouvelle')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Choisir mes blogs' }))
    fireEvent.click(screen.getByRole('checkbox', { name: /Blog Trois/ }))
    expect(app.ActualitesSourceActif).toHaveBeenCalledWith('b3', true)
    const fichier = new File(['<opml/>'], 'liste.opml')
    Object.defineProperty(fichier, 'text', { value: async () => '<opml/>' })
    fireEvent.change(screen.getByLabelText('Fichier de la liste de sites'), { target: { files: [fichier] } })
    expect(await screen.findByText(/3 site\(s\) ajouté/)).toBeTruthy()
    expect(app.ActualitesImporterBlogs).toHaveBeenCalledWith('<opml/>')
    fireEvent.click(screen.getByRole('button', { name: '← Retour' }))
    expect(screen.getByRole('tab', { name: 'Blogs' }).getAttribute('aria-selected')).toBe('true')
  })
})

it('lecture : texte structuré, lien ouvert dans le navigateur', async () => {
  vi.mocked(app.ActualitesLire).mockResolvedValueOnce({
    id: 'lu', titre: 'Article lu', source: 'Exemple', date: new Date().toISOString(),
    url: 'https://exemple.fr/lu', statut: 'complet',
    blocs: [
      { type: 'paragraphe', texte: 'Un mot fort, un lien.', segments: [
        { texte: 'Un ' }, { texte: 'mot fort', fort: true }, { texte: ', ' },
        { texte: 'un lien', lien: 'https://exemple.fr/x' }, { texte: '.' }] },
      { type: 'liste', numerotee: true, elements: [[{ texte: 'Premier' }]] },
    ],
  })
  render(
    <Actualites etat={{ actif: true, nouveautes: 0, enCours: false, sources: [], articles: [article('lu', 'tech')] } as EtatActu}
      nouvelles={0} resumeBloque={false} visible surAfficherNouvelles={vi.fn()}
      surResumer={vi.fn()} surActualiser={vi.fn()} surOuvrirParametres={vi.fn()} />,
  )
  fireEvent.click(screen.getByText('Article lu'))
  const lien = await screen.findByRole('link', { name: 'un lien' })
  expect(lien.closest('p')?.textContent).toBe('Un mot fort, un lien.')
  expect(screen.getByText('mot fort').tagName).toBe('STRONG')
  expect(screen.getByText('Premier').closest('ol')).toBeTruthy()
  fireEvent.click(lien)
  expect(app.OuvrirLien).toHaveBeenCalledWith('https://exemple.fr/x')
})

// Lot 19-57 « des cartes vivantes », partie écran : fiche avec photo ou
// icône du type, logo du vendeur, meilleur choix unique, état de preuve
// en pied, logos des sources, icônes des statuts, sortie copie /
// partage / voix. Aucun réseau : PrixOutil et OuvrirLien sont simulés,
// les images ne se chargent pas (échec simulé par fireEvent.error).
import { readFileSync } from 'node:fs'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'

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

import { app } from './wails'
import { Carte, ContexteCartes, type ContexteCartesValeur } from './components/Cartes'
import { typeProduit } from './components/cartes-icones'
import Conversation, { cleReactionDemande } from './components/Conversation'
import type { Bloc, EtatScrollback, MetaCarte } from './scrollback/reducteur'
import { markdownPartage } from './partage'
import { texteALire } from './voix'

const LOGO = 'data:image/png;base64,AAAA'
// LogoSite garde les hôtes déjà demandés pour toute la session : un
// hôte neuf par test, sinon la demande ne repart pas.
let compteurHote = 0
const hoteNeuf = () => `vendeur${++compteurHote}.example`

function logosSimules() {
  return vi.mocked(app.PrixOutil).mockImplementation(async (_commande, donnees) => ({
    logos: Object.fromEntries(
      (donnees.adresses as string[]).map((a) => [
        new URL(a).hostname.replace(/^www\./, ''),
        LOGO,
      ]),
    ),
    manquants: [],
  }))
}

function rendreCarte(source: string, contexte: ContexteCartesValeur = { fini: true }) {
  return render(
    <ContexteCartes.Provider value={contexte}>
      <Carte source={source} />
    </ContexteCartes.Provider>,
  )
}

function ficheJson(champs: Record<string, unknown>): string {
  return JSON.stringify({ type: 'fiche', titre: 'Onduleur 2000 VA', valeur: '450 000 FCFA', ...champs })
}

beforeEach(() => {
  vi.mocked(app.OuvrirLien).mockReset().mockResolvedValue(undefined)
  vi.mocked(app.PrixOutil).mockReset()
  logosSimules()
})
afterEach(() => cleanup())

describe('lot 19-57 : icône du type de produit', () => {
  it('chaque type, accessoires, accents, pluriels, inconnu', () => {
    const cas: Array<[string, string]> = [
      ['Onduleur 2000 VA', 'onduleur'],
      ['Batterie 12 V 100 Ah', 'batterie'],
      ['Panneau solaire 550 W', 'solaire'],
      ['Groupe électrogène 10 kVA', 'groupe'],
      ['Ordinateur portable 14 pouces', 'ordinateur'],
      ['Écran 24 pouces', 'ecran'],
      ['Imprimante multifonction A3', 'imprimante'],
      ['Toner noir', 'toner'],
      ['Scanner de documents', 'scanner'],
      ['Routeur Wi-Fi', 'reseau'],
      ['Caméra de vidéosurveillance', 'camera'],
      ['Téléphone 128 Go', 'telephone'],
      ['Serveur tour', 'serveur'],
      ['Disque dur 2 To', 'stockage'],
      ['Câble réseau 5 m', 'cable'],
      ['Climatiseur split 12000 BTU', 'climatiseur'],
      // Accessoires : le premier mot désigne le produit.
      ['Toner pour imprimante', 'toner'],
      ['Batterie pour onduleur', 'batterie'],
      ['Onduleur avec batterie intégrée', 'onduleur'],
      ['Cartouche d’encre couleur', 'toner'],
      // Sans accent, au pluriel.
      ['ONDULEURS', 'onduleur'],
      ['ecrans', 'ecran'],
      ['Cables HDMI', 'cable'],
      // Dans le doute, le carton.
      ['Produit mystère', 'carton'],
      ['', 'carton'],
    ]
    for (const [titre, type] of cas) expect(typeProduit(titre), titre).toBe(type)
  })
})

describe('lot 19-57 : fiche', () => {
  it('photo de la page prioritaire, preuve vue, logo et clic vendeur', async () => {
    const hote = hoteNeuf()
    const url = `https://www.${hote}/produit`
    const meta: MetaCarte[] = [{
      url, valeur: '450 000 FCFA',
      image: 'https://images.example/photo.jpg', prix: 'vu',
    }]
    const { container } = rendreCarte(
      ficheJson({
        url, choix: true, image: 'https://images.example/ancienne.jpg',
        badge: { texte: 'En stock', ton: 'vert' }, details: ['2000 VA'],
      }),
      { fini: true, meta },
    )
    const photo = container.querySelector('img.carte-image') as HTMLImageElement
    expect(photo.getAttribute('src')).toBe('https://images.example/photo.jpg')
    expect(photo.getAttribute('loading')).toBe('lazy')
    expect(photo.getAttribute('referrerpolicy')).toBe('no-referrer')
    expect(screen.getByText('Meilleur choix')).toBeTruthy()
    expect(container.querySelector('.carte-fiche.choix')).toBeTruthy()
    expect(screen.getByText('En stock')).toBeTruthy()
    expect(screen.getByText('Prix vu sur la page')).toBeTruthy()
    const vendeur = screen.getByRole('button', { name: new RegExp(hote) })
    await waitFor(() =>
      expect(vendeur.querySelector('.logo-site img')?.getAttribute('src')).toBe(LOGO))
    fireEvent.click(vendeur)
    expect(app.OuvrirLien).toHaveBeenCalledWith(url)
  })

  it('sans photo : icône du type à la même place, preuve à vérifier', () => {
    const hote = hoteNeuf()
    const url = `https://${hote}/p`
    const meta: MetaCarte[] = [{ url, valeur: '450 000 FCFA', image: '', prix: 'a_verifier' }]
    const { container } = rendreCarte(ficheJson({ url }), { fini: true, meta })
    expect(container.querySelector('img.carte-image')).toBeNull()
    expect(container.querySelector('[data-type-produit="onduleur"]')).toBeTruthy()
    expect(screen.getByText('À vérifier')).toBeTruthy()
    expect(screen.queryByText('Prix vu sur la page')).toBeNull()
  })

  it('prix vu sur la liste du site seulement', () => {
    const url = `https://${hoteNeuf()}/p`
    const meta: MetaCarte[] = [{ url, valeur: '450 000 FCFA', image: '', prix: 'vu_liste' }]
    rendreCarte(ficheJson({ url }), { fini: true, meta })
    expect(screen.getByText('Prix vu sur la liste du site')).toBeTruthy()
    expect(screen.queryByText('À vérifier')).toBeNull()
  })

  it('photo en échec : ancienne image en repli, puis icône', () => {
    const hote = hoteNeuf()
    const url = `https://${hote}/p`
    const meta: MetaCarte[] = [{
      url, valeur: '450 000 FCFA',
      image: 'https://images.example/meta.jpg', prix: '',
    }]
    const { container } = rendreCarte(
      ficheJson({ url, image: 'https://images.example/ancienne.jpg' }),
      { fini: true, meta },
    )
    let photo = container.querySelector('img.carte-image') as HTMLImageElement
    fireEvent.error(photo)
    photo = container.querySelector('img.carte-image') as HTMLImageElement
    expect(photo.getAttribute('src')).toBe('https://images.example/ancienne.jpg')
    fireEvent.error(photo)
    expect(container.querySelector('img.carte-image')).toBeNull()
    expect(container.querySelector('[data-type-produit="onduleur"]')).toBeTruthy()
    // prix vide dans la meta : aucun état de preuve.
    expect(screen.queryByText(/Prix vu|À vérifier/)).toBeNull()
  })

  it('ancienne carte sans url ni choix : image ancienne, ni pied ni preuve ni logo demandé', () => {
    const { container } = rendreCarte(
      ficheJson({ image: 'https://images.example/ancienne.jpg' }),
    )
    expect(container.querySelector('img.carte-image')).toBeTruthy()
    expect(container.querySelector('.carte-fiche-pied')).toBeNull()
    expect(screen.queryByText(/Meilleur choix|Prix vu|À vérifier/)).toBeNull()
    expect(app.PrixOutil).not.toHaveBeenCalled()
  })

  it('deux choix dans un tableau : seule la première compte', () => {
    const { container } = rendreCarte(JSON.stringify([
      { type: 'fiche', titre: 'Onduleur A', valeur: '100', choix: true },
      { type: 'fiche', titre: 'Onduleur B', valeur: '200', choix: true },
    ]))
    expect(screen.getAllByText('Meilleur choix')).toHaveLength(1)
    expect(container.querySelectorAll('.carte-fiche.choix')).toHaveLength(1)
    expect(container.querySelector('.carte-fiche.choix')?.textContent).toContain('Onduleur A')
  })

  it('url fausse ou non https : ignorée, ni logo ni preuve ni lien', () => {
    for (const url of ['http://vendeur.example/p', 'javascript:alert(1)', 'pas une adresse']) {
      const meta: MetaCarte[] = [{ url, valeur: '450 000 FCFA', image: '', prix: 'vu' }]
      const { container, unmount } = rendreCarte(ficheJson({ url }), { fini: true, meta })
      expect(container.querySelector('.carte-fiche-pied'), url).toBeNull()
      expect(screen.queryByText('Prix vu sur la page')).toBeNull()
      unmount()
    }
    expect(app.PrixOutil).not.toHaveBeenCalled()
  })
})

describe('lot 19-57 : fin de réponse, discussion rouverte, ancienne discussion', () => {
  const blocUser: Bloc = {
    id: 'message-1', genre: 'message', contenu: 'Compare les onduleurs',
    fige: true, role: 'user',
  }
  const rendreConversation = (blocs: Bloc[], enTour = false, metas?: Record<string, never>) => {
    const etat: EtatScrollback = { blocs, suiviAuto: true, nonVus: 0 }
    return render(
      <Conversation etat={etat} envoyer={() => {}} enTour={enTour} metas={metas} />,
    )
  }

  it('pendant l’écriture icône seule ; à la fin photo, logo et preuve d’un coup', async () => {
    const hote = hoteNeuf()
    const url = `https://${hote}/p`
    const contenu = `Voici.\n:::carte ${ficheJson({
      url, image: 'https://images.example/ancienne.jpg',
    })} :::`
    const vivant: Bloc = {
      id: 'message-2', genre: 'message', contenu, fige: false, role: 'assistant',
    }
    const vue = rendreConversation([blocUser, vivant], true)
    // Pendant l'écriture : icône, pas de photo, pas de preuve, aucun
    // logo demandé ; le pied garde la place du logo.
    expect(vue.container.querySelector('[data-type-produit="onduleur"]')).toBeTruthy()
    expect(vue.container.querySelector('img.carte-image')).toBeNull()
    expect(vue.container.querySelector('.carte-preuve:not(.attente)')).toBeNull()
    expect(app.PrixOutil).not.toHaveBeenCalled()
    expect(vue.container.querySelector('.carte-vendeur-logo-vide')).toBeTruthy()

    const fige: Bloc = { ...vivant, fige: true }
    const meta: Bloc = {
      id: 'meta-1', genre: 'meta', contenu: '↳ 1.0s', fige: true,
      cartes: [{
        url, valeur: '450 000 FCFA',
        image: 'https://images.example/photo.jpg', prix: 'vu',
      }],
    }
    const etat: EtatScrollback = { blocs: [blocUser, fige, meta], suiviAuto: true, nonVus: 0 }
    vue.rerender(<Conversation etat={etat} envoyer={() => {}} enTour={false} />)
    expect(vue.container.querySelector('img.carte-image')).toBeTruthy()
    expect(screen.getByText('Prix vu sur la page')).toBeTruthy()
    await waitFor(() => expect(app.PrixOutil).toHaveBeenCalled())
    await waitFor(() =>
      expect(vue.container.querySelector('.carte-vendeur .logo-site img')).toBeTruthy())
  })

  it('deux fiches à la suite avec deux choix : un seul meilleur choix, une grille', () => {
    const contenu = [
      `:::carte ${ficheJson({ titre: 'Onduleur A', choix: true })} :::`,
      `:::carte ${ficheJson({ titre: 'Onduleur B', choix: true })} :::`,
    ].join('\n')
    const bloc: Bloc = {
      id: 'message-2', genre: 'message', contenu, fige: true, role: 'assistant',
    }
    const { container } = rendreConversation([blocUser, bloc])
    expect(screen.getAllByText('Meilleur choix')).toHaveLength(1)
    expect(container.querySelectorAll('.carte-liste')).toHaveLength(1)
    expect(container.querySelectorAll('.carte-liste .carte-fiche')).toHaveLength(2)
  })

  it('discussion rouverte : meta gardée retrouvée, même affichage', async () => {
    const hote = hoteNeuf()
    const url = `https://${hote}/p`
    const contenu = `:::carte ${ficheJson({ url })} :::`
    const bloc: Bloc = {
      id: 'message-2', genre: 'message', contenu, fige: true, role: 'assistant',
    }
    const cle = cleReactionDemande(['Compare les onduleurs'], 0)
    const metas = {
      [cle]: {
        repondu: true, code_execute: false, temps: 1,
        cartes: [{
          url, valeur: '450 000 FCFA',
          image: 'https://images.example/photo.jpg', prix: 'a_verifier' as const,
        }],
      },
    }
    const { container } = rendreConversation([blocUser, bloc], false, metas as never)
    expect(container.querySelector('img.carte-image')).toBeTruthy()
    expect(screen.getByText('À vérifier')).toBeTruthy()
    await waitFor(() =>
      expect(container.querySelector('.carte-vendeur .logo-site img')).toBeTruthy())
  })

  it('ancienne discussion sans liste : pas de preuve, pas d’erreur, logo quand même', async () => {
    const hote = hoteNeuf()
    const url = `https://${hote}/p`
    const contenu = `:::carte ${ficheJson({ url })} :::`
    const bloc: Bloc = {
      id: 'message-2', genre: 'message', contenu, fige: true, role: 'assistant',
    }
    const { container } = rendreConversation([blocUser, bloc])
    expect(screen.getByText('Onduleur 2000 VA')).toBeTruthy()
    expect(screen.queryByText(/Prix vu|À vérifier/)).toBeNull()
    expect(container.querySelector('[data-type-produit="onduleur"]')).toBeTruthy()
    await waitFor(() =>
      expect(container.querySelector('.carte-vendeur .logo-site img')).toBeTruthy())
  })
})

describe('lot 19-57 : autres cartes', () => {
  it('sources : logo devant chaque site, rien pendant l’écriture', async () => {
    const hote = hoteNeuf()
    const source = JSON.stringify({
      type: 'sources',
      liens: [{ titre: 'Produit', url: `https://${hote}/p` }],
    })
    const pendant = rendreCarte(source, { fini: false })
    expect(pendant.container.querySelector('.logo-site')).toBeNull()
    expect(app.PrixOutil).not.toHaveBeenCalled()
    pendant.unmount()

    const { container } = rendreCarte(source, { fini: true })
    const bouton = screen.getByRole('button', { name: new RegExp(hote) })
    await waitFor(() =>
      expect(bouton.querySelector('.logo-site img')?.getAttribute('src')).toBe(LOGO))
    expect(container.querySelector('.carte-source .logo-site')).toBeTruthy()
    fireEvent.click(bouton)
    expect(app.OuvrirLien).toHaveBeenCalledWith(`https://${hote}/p`)
  })

  it('statuts : icône selon le ton, texte du badge toujours là', () => {
    const { container } = rendreCarte(JSON.stringify({
      type: 'statuts',
      lignes: [
        { titre: 'Stock', badge: { texte: 'OK', ton: 'vert' } },
        { titre: 'Délai', badge: { texte: 'Long', ton: 'orange' } },
        { titre: 'Panne', badge: { texte: 'Coupé', ton: 'rouge' } },
        { titre: 'Note', badge: { texte: 'Info', ton: 'bleu' } },
        { titre: 'Divers', badge: { texte: 'Neutre', ton: 'neutre' } },
      ],
    }))
    for (const texte of ['OK', 'Long', 'Coupé', 'Info', 'Neutre']) {
      expect(screen.getByText(texte)).toBeTruthy()
    }
    // Quatre tons colorés ont une icône, le neutre n'en a pas.
    expect(container.querySelectorAll('.carte-badge-icone')).toHaveLength(4)
  })

  it('styles : container, deux colonnes à 300 px, chiffres alignés, logo partagé', () => {
    const cartes = readFileSync('src/components/cartes.css', 'utf8')
    expect(cartes).toContain('@container')
    expect(cartes).toContain('flex: 1 1 max(300px, calc(50% - 5px))')
    expect(cartes).toContain('tabular-nums')
    expect(cartes).not.toContain('@media')
    const chat = readFileSync('src/chat.css', 'utf8')
    expect(chat).not.toContain('.carte-fiche {')
    expect(chat).toContain('.carte-raccourci')
    expect(chat).toContain('.carte-document')
    // Le style du logo vit dans un seul fichier, importé des deux côtés.
    const logo = readFileSync('src/components/panneaux/logo-site.css', 'utf8')
    expect(logo).toContain('.logo-site {')
    expect(readFileSync('src/components/panneaux/documents.css', 'utf8'))
      .not.toContain('.logo-site {')
    expect(readFileSync('src/components/Cartes.tsx', 'utf8'))
      .toContain("import './panneaux/logo-site.css'")
    expect(readFileSync('src/components/panneaux/Documents.tsx', 'utf8'))
      .toContain("import './logo-site.css'")
  })
})

describe('lot 19-57 : sortie copie, partage, voix', () => {
  const reponse = [
    'Voici le meilleur.',
    `:::carte ${ficheJson({ url: 'https://vendeur.example/produit-secret', choix: true })} :::`,
    ':::carte {"type":"sources","liens":[{"titre":"Produit","url":"https://vendeur.example/produit-secret"}]} :::',
  ].join('\n')

  it('voix : le titre est lu, jamais l’url', () => {
    const lu = texteALire(reponse)
    expect(lu).toContain('Onduleur 2000 VA')
    expect(lu).not.toContain('vendeur.example')
    expect(lu).not.toContain('http')
    // Même si une adresse traîne dans le titre.
    const lu2 = texteALire(
      ':::carte {"type":"fiche","titre":"Onduleur https://vendeur.example/x","valeur":"1"} :::',
    )
    expect(lu2).toBe('Onduleur')
  })

  it('partage : rien ne casse, la fiche ne fuit pas en JSON', () => {
    const partage = markdownPartage('Compare', reponse)
    expect(partage).toContain('Voici le meilleur.')
    expect(partage).not.toContain(':::carte')
    expect(partage).not.toContain('"type":"fiche"')
    // La source reste un lien partagé, comme avant.
    expect(partage).toContain('[Produit](https://vendeur.example/produit-secret)')
  })

  it('copie de la réponse : rien ne casse', async () => {
    const copie = vi.fn(async (_texte: string) => undefined)
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: copie },
      configurable: true,
    })
    const blocs: Bloc[] = [
      {
        id: 'message-1', genre: 'message', contenu: 'Compare',
        fige: true, role: 'user',
      },
      {
        id: 'message-2', genre: 'message', contenu: reponse,
        fige: true, role: 'assistant',
      },
    ]
    const etat: EtatScrollback = { blocs, suiviAuto: true, nonVus: 0 }
    render(<Conversation etat={etat} envoyer={() => {}} enTour={false} />)
    fireEvent.click(screen.getByRole('button', { name: 'Copier la réponse' }))
    await waitFor(() => expect(copie).toHaveBeenCalled())
    expect(String(copie.mock.calls[0]?.[0] ?? '')).toContain('Onduleur 2000 VA')
  })
})

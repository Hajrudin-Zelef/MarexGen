// Lot 18-2 E : limites de page (même découpage écran/aperçu/PDF),
// échelle, sauts, numéros, images/formes, icône SAM, connexion.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Tableur from './components/panneaux/Tableur'
import Login from './Login'
import { app } from './wails'
import { calculer, echangerAxe, type Classeur, type Feuille } from './tableur'
import {
  analyserImage, bordsPage, decouperPages, insererRetirer, normaliserPage,
  pageImpression,
} from './tableurOutils'
import { ICONES_SAM } from './components/panneaux/TableurPanneaux'

vi.mock('./wails', () => ({
  app: {
    TableurOutil: vi.fn(), TableurOuvrirPC: vi.fn(), IconeFichier: vi.fn(),
    DocumentsOutil: vi.fn(),
    Authentifier: vi.fn(),
  },
}))
const cl = (cellules: Feuille['cellules'], plus: Partial<Feuille> = {}): Classeur =>
  ({ feuilles: [{ nom: 'F', cellules, ...plus }], feuilleActive: 0 })
const grille = (colonnes: number, lignes: number) => Object.fromEntries(
  Array.from({ length: colonnes * lignes }, (_, i) =>
    [`${String.fromCharCode(65 + (i % colonnes))}${Math.floor(i / colonnes) + 1}`,
     { v: i }]))

describe('découpage pur (point central)', () => {
  it('anciens réglages repris : largeur, page, aucun', () => {
    expect(normaliserPage({ ajuster: 'largeur' })).toMatchObject(
      { largeurPages: 1, hauteurPages: 0 })
    expect(normaliserPage({ ajuster: 'page' })).toMatchObject(
      { largeurPages: 1, hauteurPages: 1 })
    expect(normaliserPage({ ajuster: 'aucun' })).toMatchObject(
      { largeurPages: 0, hauteurPages: 0, echelle: 100, numero: 'aucun' })
    expect(normaliserPage({})).toMatchObject({ largeurPages: 1 })
  })
  it('tableau large et long : aucune colonne ni ligne perdue ou en double', () => {
    const f = cl(grille(14, 90)).feuilles[0]!
    const d = decouperPages(f, new Map(), { ajuster: 'aucun' },
      { largeurDefaut: 112 })
    expect(d.colonnesPages.flat()).toEqual(
      Array.from({ length: 14 }, (_, i) => i + 1))
    expect(d.lignesPages.flat()).toEqual(
      Array.from({ length: 90 }, (_, i) => i + 1))
    expect(d.pages).toHaveLength(
      d.colonnesPages.length * d.lignesPages.length)
    expect(d.depasseLargeur).toBe(true)
    // L'aperçu/PDF utilise exactement les mêmes pages.
    const impression = pageImpression(f, calculer(cl(f.cellules)),
      { ajuster: 'aucun' }, 112)
    expect(impression.decoupage.pages.map((p) => [p.colonnes, p.lignes]))
      .toEqual(d.pages.map((p) => [p.colonnes, p.lignes]))
    expect(impression.html.match(/<section class="page"/g))
      .toHaveLength(d.pages.length)
  })
  it('échelle : réduit pour tenir, jamais agrandit, Auto = pourcentage', () => {
    const f = cl(grille(14, 5)).feuilles[0]!
    const une = decouperPages(f, new Map(), { largeurPages: 1, hauteurPages: 0 },
      { largeurDefaut: 112 })
    expect(une.echelle).toBeLessThan(1)
    expect(une.colonnesPages).toHaveLength(1)
    const petit = cl({ A1: { v: 1 } }).feuilles[0]!
    expect(decouperPages(petit, new Map(),
      { largeurPages: 1, hauteurPages: 1 }).echelle).toBe(1)
    expect(decouperPages(petit, new Map(),
      { largeurPages: 0, hauteurPages: 0, echelle: 50 }).echelle).toBe(0.5)
  })
  it('sauts manuels, zone, filtre, A3 paysage', () => {
    const f = cl(grille(4, 30)).feuilles[0]!
    const sauts = decouperPages(f, new Map(),
      { ajuster: 'aucun', sautsLignes: [10], sautsColonnes: [3] },
      { largeurDefaut: 112 })
    expect(sauts.lignesPages[0]).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9])
    expect(sauts.colonnesPages[0]).toEqual([1, 2])
    const zone = decouperPages(f, new Map(),
      { ajuster: 'aucun', zone: 'B2:C5' }, { largeurDefaut: 112 })
    expect(zone.colonnesPages.flat()).toEqual([2, 3])
    expect(zone.lignesPages.flat()).toEqual([2, 3, 4, 5])
    const filtre = decouperPages(f, new Map(), { ajuster: 'aucun' },
      { largeurDefaut: 112, visibles: new Set([1, 3, 5]) })
    expect(filtre.lignesPages.flat()).toEqual([1, 3, 5])
    const a3 = decouperPages(f, new Map(),
      { ajuster: 'aucun', format: 'A3', orientation: 'paysage' },
      { largeurDefaut: 112 })
    expect(a3.largeurMm).toBe(420)
    expect(a3.pages.length).toBeLessThanOrEqual(sauts.pages.length)
  })
  it('fusion à cheval qui tient sur une page : pas coupée ; ligne immense : pas de boucle', () => {
    const f = cl({ A1: { v: 't' }, A2: { v: 1 }, H2: { v: 2 } },
      { fusions: ['E1:H1'] }).feuilles[0]!
    const d = decouperPages(f, new Map(), { ajuster: 'aucun' },
      { largeurDefaut: 112 })
    const pageFusion = d.colonnesPages.find((cols) => cols.includes(5))!
    expect(pageFusion).toEqual(expect.arrayContaining([5, 6, 7, 8]))
    const haute = cl({ A1: { v: 't' }, A2: { v: 1 }, A3: { v: 2 } },
      { hauteurs: { 2: 5000 } }).feuilles[0]!
    const d2 = decouperPages(haute, new Map(), { ajuster: 'aucun' })
    expect(d2.lignesPages.flat()).toEqual([1, 2, 3])
  })
  it('nombre de pages demandé jamais dépassé, malgré colonnes et lignes inégales', () => {
    const f = cl(grille(3, 40), { largeurs: { 1: 600, 2: 600, 3: 600 }, hauteurs: Object.fromEntries(Array.from({ length: 40 }, (_, i) => [i + 1, 90])) }).feuilles[0]!
    for (const largeurPages of [1, 2]) for (const hauteurPages of [1, 2, 3]) {
      const d = decouperPages(f, new Map(), { largeurPages, hauteurPages })
      expect(d.colonnesPages.length).toBeLessThanOrEqual(largeurPages)
      expect(d.lignesPages.length).toBeLessThanOrEqual(hauteurPages)
    }
  })
  it('texte long : la ligne imprimée grandit, donc rien n’est coupé en bas', () => {
    const long = 'Remplacement du tambour et nettoyage complet de la machine '.repeat(4)
    const f = cl(Object.fromEntries(Array.from({ length: 30 }, (_, i) => [`A${i + 1}`, { v: long }]))).feuilles[0]!
    const court = decouperPages(cl(Object.fromEntries(Array.from({ length: 30 }, (_, i) => [`A${i + 1}`, { v: 'ok' }]))).feuilles[0]!, new Map(), {})
    const d = decouperPages(f, new Map(), {})
    expect(d.hauteurDe(5)).toBeGreaterThan(200)
    expect(d.pages.length).toBeGreaterThan(court.pages.length)
    expect(pageImpression(f, new Map(), {}, 112).html).not.toContain('overflow:hidden')
  })
  it('bord de page A4 connu même si le tableau tient, ou si la feuille est vide', () => {
    const visibles = Array.from({ length: 200 }, (_, i) => i + 1)
    for (const cellules of [{}, { A1: { v: 1 } }] as Feuille['cellules'][]) {
      const f = cl(cellules).feuilles[0]!
      expect(bordsPage(f, decouperPages(f, new Map(), {}), 26, visibles)).toEqual({ colonne: 7, ligne: 42 })
    }
  })
  it('numéros de page dans l’aperçu, aucun par défaut', () => {
    const f = cl(grille(14, 3)).feuilles[0]!
    const sans = pageImpression(f, new Map(), { ajuster: 'aucun' }, 112)
    expect(sans.html).not.toContain('numero-page')
    const avec = pageImpression(f, new Map(),
      { ajuster: 'aucun', numero: 'complet', numeroPosition: 'droite' }, 112)
    expect(avec.html).toContain('Page 1 / ')
    expect(avec.html).toContain('text-align:right')
  })
  it('image et forme dans l’aperçu, à leur place', () => {
    const png = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII='
    const f = cl({ A1: { v: 1 } }, { dessins: [
      { id: 'a', type: 'image', image: png, colonne: 1, ligne: 1,
        dx: 0, dy: 0, largeur: 120, hauteur: 80, plan: 0 },
      { id: 'b', type: 'forme', forme: 'rectangle', colonne: 2, ligne: 2,
        dx: 0, dy: 0, largeur: 170, hauteur: 100, fond: '#dbe2ec',
        trait: '#46648c', texte: 'Bonjour', plan: 1 },
    ] }).feuilles[0]!
    const { html } = pageImpression(f, new Map(), { ajuster: 'aucun' }, 112)
    expect(html).toContain('src="data:image/png')
    expect(html).toContain('Bonjour')
    expect(html).toContain('#dbe2ec')
  })
  it('analyserImage : vrai PNG/JPEG, SVG et faux refusés', () => {
    const png = Uint8Array.from(atob(
      'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII='),
      (c) => c.charCodeAt(0))
    expect(analyserImage(png)).toEqual(
      { format: 'png', largeur: 1, hauteur: 1 })
    expect(analyserImage(new TextEncoder().encode('<svg></svg>'))).toBeNull()
    expect(analyserImage(new Uint8Array([1, 2, 3]))).toBeNull()
  })
  it('sauts et dessins suivent ajouter/retirer/déplacer', () => {
    const base = cl({ A1: { v: 1 } }, {
      page: { sautsLignes: [5], sautsColonnes: [3] },
      dessins: [{ id: 'a', type: 'forme', forme: 'ellipse', colonne: 3,
        ligne: 5, dx: 0, dy: 0, largeur: 80, hauteur: 50 }],
    })
    const ajoute = insererRetirer(base, 'ligne', 2, 1).feuilles[0]!
    expect(ajoute.page!.sautsLignes).toEqual([6])
    expect(ajoute.dessins![0]!.ligne).toBe(6)
    const retire = insererRetirer(base, 'colonne', 3, -1).feuilles[0]!
    expect(retire.dessins).toEqual([])
    const deplace = echangerAxe(base, 'ligne', 5, 8).feuilles[0]!
    expect(deplace.page!.sautsLignes).toEqual([8])
    expect(deplace.dessins![0]!.ligne).toBe(8)
  })
  it('icône SAM : bulle + case de tableau, trois propositions', () => {
    expect(ICONES_SAM).toHaveLength(3)
    for (const trace of ICONES_SAM) expect(trace).toContain('M')
  })
})

describe('à l’écran', () => {
  const rendre = (plus = {}) => render(
    <Tableur visible surDemanderSam={() => true} propositionSam={null}
      surPropositionSamTraitee={vi.fn()} surCreerDevis={vi.fn()} {...plus} />)
  const onglet = (name: string) =>
    fireEvent.click(screen.getByRole('tab', { name }))
  const bouton = (name: string | RegExp) =>
    fireEvent.click(screen.getByRole('button', { name }))
  const case_ = (ref: string) =>
    document.querySelector(`[data-ref="${ref}"]`) as HTMLElement
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.clear()
    vi.mocked(app.TableurOutil).mockResolvedValue({})
    vi.mocked(app.IconeFichier).mockResolvedValue('')
  })
  afterEach(cleanup)

  it('limites de page affichées par défaut, case pour les cacher', () => {
    rendre()
    onglet('Affichage')
    const caseLimites = screen.getByLabelText(/Limites de page/) as
      HTMLInputElement
    expect(caseLimites.checked).toBe(true)
    fireEvent.click(caseLimites)
    expect(caseLimites.checked).toBe(false)
    expect(localStorage.getItem('marexgen:tableur-limites')).toBe('0')
  })
  it('repère A4 visible sur une feuille vide ; saut de colonne vraiment appliqué', () => {
    rendre()
    expect(document.querySelector('[data-bord="droite"]')).toBeTruthy()
    fireEvent.mouseDown(case_('C1')); fireEvent.mouseUp(case_('C1'))
    onglet('Mise en page')
    if (!screen.queryByRole('button', { name: 'Sauts de page' })) bouton(/Autres/)
    bouton('Sauts de page')
    fireEvent.click(screen.getByRole('menuitem', { name: /avant la colonne/ }))
    expect(document.querySelector('.tableur-saut-page.verticale')).toBeTruthy()
    expect(screen.getByText(/passe en Automatique/)).toBeTruthy()
  })
  it('forme insérée, sélectionnée, supprimée au clavier, annulable', () => {
    rendre()
    onglet('Insertion')
    bouton('Formes')
    fireEvent.click(screen.getByRole('menuitem', { name: 'Rectangle' }))
    const dessin = document.querySelector('.tableur-dessin') as HTMLElement
    expect(dessin).toBeTruthy()
    expect(dessin.className).toContain('choisi')
    fireEvent.keyDown(document.querySelector('.tableur-grille')!,
      { key: 'Delete' })
    expect(document.querySelector('.tableur-dessin')).toBeNull()
    fireEvent.keyDown(document.querySelector('.tableur-grille')!,
      { key: 'z', ctrlKey: true })
    expect(document.querySelector('.tableur-dessin')).toBeTruthy()
  })
  it('clic sur une forme pendant une formule : saisie intacte', () => {
    rendre()
    onglet('Insertion')
    bouton('Formes')
    fireEvent.click(screen.getByRole('menuitem', { name: 'Ellipse' }))
    // Formule en cours dans la barre de formule.
    fireEvent.mouseDown(case_('A1')); fireEvent.mouseUp(case_('A1'))
    const barre = screen.getByLabelText('Barre de formule')
    fireEvent.change(barre, { target: { value: '=SOMME(B1:B3' } })
    fireEvent.focus(barre)
    const dessin = document.querySelector('.tableur-dessin') as HTMLElement
    fireEvent.mouseDown(dessin)
    expect((screen.getByLabelText('Barre de formule') as HTMLInputElement)
      .value).toBe('=SOMME(B1:B3')
    expect(case_('A1').textContent).not.toContain('SOMME')
  })
  it('Insertion Signature et Cachet posés comme images (lot 18-2 F)', async () => {
    const info = {
      present: true, abime: false, largeur_mm: 45,
      largeur_px: 400, hauteur_px: 120,
      image: 'data:image/png;base64,iVBORw0KGgo=',
    }
    vi.mocked(app.DocumentsOutil).mockResolvedValue(
      { signature: info, cachet: info })
    rendre()
    onglet('Insertion')
    bouton('Signature')
    await waitFor(() =>
      expect(document.querySelector('.tableur-dessin img')).toBeTruthy())
    expect(screen.getByText(/Signature posée/)).toBeTruthy()
    bouton('Cachet')
    await waitFor(() =>
      expect(document.querySelectorAll('.tableur-dessin img')).toHaveLength(2))
    expect(screen.getByText(/Cachet posé/)).toBeTruthy()
  })
  it('Insertion Signature sans signature enregistrée : message clair', async () => {
    const absent = {
      present: false, abime: false, largeur_mm: 45,
      largeur_px: 0, hauteur_px: 0, image: '',
    }
    vi.mocked(app.DocumentsOutil).mockResolvedValue(
      { signature: absent, cachet: absent })
    rendre()
    onglet('Insertion')
    bouton('Signature')
    expect(await screen.findByText(/Aucune signature enregistrée/)).toBeTruthy()
    expect(document.querySelector('.tableur-dessin')).toBeNull()
  })
  it('Insertion Signature pendant une formule : saisie intacte', async () => {
    rendre()
    fireEvent.mouseDown(case_('A1')); fireEvent.mouseUp(case_('A1'))
    const barre = screen.getByLabelText('Barre de formule')
    fireEvent.change(barre, { target: { value: '=SOMME(B1:B3' } })
    fireEvent.focus(barre)
    onglet('Insertion')
    bouton('Signature')
    expect(await screen.findByText(/Termine d’abord la saisie/)).toBeTruthy()
    expect((screen.getByLabelText('Barre de formule') as HTMLInputElement)
      .value).toBe('=SOMME(B1:B3')
    expect(document.querySelector('.tableur-dessin')).toBeNull()
  })
  it('mise à l’échelle et numéros dans Mise en page', () => {
    rendre()
    onglet('Mise en page')
    // Petite fenêtre : les groupes en trop passent dans « Autres boutons ».
    if (!screen.queryByLabelText('Largeur')) {
      const autres = screen.queryByRole('button', { name: /Autres/ })
      if (autres) fireEvent.click(autres)
    }
    expect(screen.getByLabelText('Largeur')).toBeTruthy()
    expect(screen.getByLabelText('Hauteur')).toBeTruthy()
    expect(screen.getByLabelText('Échelle en pourcentage')).toBeTruthy()
    bouton('Numéro de page')
    fireEvent.click(screen.getByRole('menuitem',
      { name: /Page 1 \/ 3/ }))
    bouton('Sauts de page')
    expect(screen.getByText(/ignorés/)).toBeTruthy()
  })
})

describe('connexion clair/sombre (lot 18-2 E)', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.clear()
  })
  afterEach(cleanup)

  it('suit le dernier thème, rond pendant l’attente, champ bloqué', async () => {
    localStorage.setItem('marexgen:theme', 'sombre')
    let resoudre: (v: { nom: string }) => void = () => {}
    vi.mocked(app.Authentifier).mockImplementation(
      () => new Promise((r) => { resoudre = r }))
    const onReussite = vi.fn()
    const { container } = render(<Login onReussite={onReussite} />)
    expect(container.querySelector('.ecran-login')!
      .getAttribute('data-theme')).toBe('sombre')
    fireEvent.change(screen.getByLabelText('Mot de passe'),
      { target: { value: 'secret' } })
    fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    expect(await screen.findByRole('status')).toBeTruthy()
    expect(screen.getByText('Veuillez patienter…')).toBeTruthy()
    expect((screen.getByLabelText('Mot de passe') as HTMLInputElement)
      .disabled).toBe(true)
    resoudre({ nom: 'auth_ok' })
    await waitFor(() => expect(onReussite).toHaveBeenCalledOnce())
  })
  it('faux mot de passe : rond parti, message, champ réutilisable', async () => {
    vi.mocked(app.Authentifier).mockResolvedValue(
      { nom: 'auth_erreur', message: 'Mot de passe refusé.' })
    const { container } = render(<Login onReussite={() => {}} />)
    expect(container.querySelector('.ecran-login')!
      .getAttribute('data-theme')).toBe('clair')
    fireEvent.change(screen.getByLabelText('Mot de passe'),
      { target: { value: 'faux' } })
    fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.queryByRole('status')).toBeNull()
    expect((screen.getByLabelText('Mot de passe') as HTMLInputElement)
      .disabled).toBe(false)
  })
  it('erreur du pont : même comportement', async () => {
    vi.mocked(app.Authentifier).mockRejectedValue(new Error('pont absent'))
    render(<Login onReussite={() => {}} />)
    fireEvent.change(screen.getByLabelText('Mot de passe'),
      { target: { value: 'x' } })
    fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.queryByRole('status')).toBeNull()
  })
})

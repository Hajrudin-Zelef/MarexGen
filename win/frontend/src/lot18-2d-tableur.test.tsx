// Lot 18-2 D : bordures, palette, fonctions guidées, données, révision,
// mise en page, impression, protection et colonne SAM du Tableur.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Tableur from './components/panneaux/Tableur'
import { app } from './wails'
import { calculer, type Classeur, type Feuille } from './tableur'
import {
  appliquerBordure, calculRapide, calculSurMontant, casesDependantes, fermerParentheses, casesUtilisees, formuleAssistee, insererRetirer, lignesEnDouble,
  lignesFiltrees, pageImpression, PALETTE, separerColonne, textePlage, TOUTES_FONCTIONS, verifier,
} from './tableurOutils'

vi.mock('./wails', () => ({
  app: { TableurOutil: vi.fn(), TableurOuvrirPC: vi.fn(), IconeFichier: vi.fn() },
}))
const cl = (cellules: Feuille['cellules'], plus: Partial<Feuille> = {}): Classeur =>
  ({ feuilles: [{ nom: 'F', cellules, ...plus }], feuilleActive: 0 })
const p = (c1: number, l1: number, c2 = c1, l2 = l1) => ({ c1, l1, c2, l2 })

describe('outils purs', () => {
  it('toutes les fonctions proposées sont calculées par le moteur', () => {
    const c = cl(Object.fromEntries(TOUTES_FONCTIONS.map((f, i) => [`Z${i + 1}`, { f: f.exemple }])))
    const inconnues = TOUTES_FONCTIONS.filter((_, i) => calculer(c).get(`F!Z${i + 1}`)?.erreur === '#NOM?')
    expect(inconnues.map((f) => f.nom)).toEqual([])
  })
  it('l’assistant met les guillemets des textes et des conditions', () => {
    expect(formuleAssistee('SOMME.SI', ['B2:B9', 'Payé', 'D2:D9'])).toBe('SOMME.SI(B2:B9;"Payé";D2:D9)')
    expect(formuleAssistee('NB.SI', ['D2:D9', '>1000'])).toBe('NB.SI(D2:D9;">1000")')
    expect(formuleAssistee('SI', ['D2>10', '"Oui"', 'VRAI', ''])).toBe('SI(D2>10;"Oui";VRAI)')
  })
  it('bordures : contour, total, puis aucune', () => {
    const f = appliquerBordure(cl({}).feuilles[0]!, p(1, 1, 2, 2), 'contour-epais', '#c00000')
    expect(f.cellules.A1!.style!.bordures).toEqual({ h: { s: 'epais', c: '#c00000' }, g: { s: 'epais', c: '#c00000' } })
    const t = appliquerBordure({ nom: 'F', cellules: { A1: { v: 1, style: { bordure: true } } } }, p(1, 1), 'haut-bas-double')
    expect(t.cellules.A1!.style).toEqual({ bordures: { g: { s: 'fin' }, d: { s: 'fin' }, h: { s: 'fin' }, b: { s: 'double' } } })
    expect(appliquerBordure(t, p(1, 1), 'aucune').cellules.A1!.style).toEqual({})
  })
  it('palette : couleurs valides, dix colonnes', () => {
    const toutes = [...PALETTE.theme, ...PALETTE.nuances, ...PALETTE.standard]
    expect(toutes).toHaveLength(70)
    expect(toutes.every((c) => /^#[0-9a-f]{6}$/.test(c))).toBe(true)
  })
  it('ligne retirée : formules, liste, zone, filtre et fusion suivent', () => {
    const c = insererRetirer(cl({ A1: { v: 1 }, A3: { v: 3 }, A5: { f: 'A3*2' } }, {
      listes: [{ plage: 'B3:B4', valeurs: ['x'] }], page: { zone: 'A1:C5' }, fusions: ['C4:D4'], hauteurs: { 5: 30 },
    }), 'ligne', 2, -1)
    const f = c.feuilles[0]!
    expect([f.cellules.A4!.f, f.listes![0]!.plage, f.page!.zone, f.fusions, f.hauteurs]).toEqual(['A2*2', 'B2:B3', 'A1:C4', ['C3:D3'], { 4: 30 }])
  })
  it('calcul en un clic : jamais la case elle-même', () => {
    const essai = (cellules: Feuille['cellules'], ...q: [number, number, number?, number?]) => {
      const c = cl(cellules), x = calculRapide(c.feuilles[0]!, calculer(c), p(...q), 'SOMME')
      return x && ('erreur' in x ? 'refus' : x.formules.map((y) => `${String.fromCharCode(64 + y.c)}${y.l}=${y.f}`).join(' '))
    }
    const col = { A1: { v: 5000 }, A2: { v: 11000 }, A3: { v: 5000 } }
    expect(essai(col, 1, 4)).toBe('A4=SOMME(A1:A3)')
    expect(essai(col, 1, 2)).toBe('A4=SOMME(A1:A3)')
    expect(essai(col, 1, 1, 1, 3)).toBe('A4=SOMME(A1:A3)')
    expect(essai(col, 1, 1, 1, 4)).toBe('A4=SOMME(A1:A3)')
    expect(essai({ ...col, B2: { f: 'SOMME(B2)' } }, 2, 2)).toBe('B2=SOMME(A2)')
    expect(essai(col, 3, 1)).toBeNull()
    expect(essai({ ...col, A4: { v: 'Note' } }, 1, 1, 1, 3)).toBe('refus')
    expect(essai({ A1: { v: 1 }, B1: { v: 2 } }, 1, 1, 2, 1)).toBe('C1=SOMME(A1:B1)')
    expect(essai({ A1: { v: 1 }, B1: { v: 2 }, A2: { v: 3 }, B2: { v: 4 } }, 1, 1, 2, 2)).toBe('A3=SOMME(A1:A2) B3=SOMME(B1:B2)')
  })
  it('TVA et remise : montant choisi, au-dessus ou à gauche', () => {
    const c = cl({ A1: { v: 5000 }, C5: { v: 'x' } }), f = c.feuilles[0]!, res = calculer(c)
    const tva = (col: number, l: number) => calculSurMontant(f, res, col, l, (r) => `${r}*18%`)
    expect(tva(1, 1)).toEqual({ formules: [{ c: 1, l: 2, f: 'A1*18%' }] })
    expect(tva(1, 2)).toEqual({ formules: [{ c: 1, l: 2, f: 'A1*18%' }] })
    expect(tva(2, 1)).toEqual({ formules: [{ c: 2, l: 1, f: 'A1*18%' }] })
    expect(tva(4, 1)).toHaveProperty('erreur')
    expect(tva(3, 5)).toHaveProperty('erreur')
  })
  it('parenthèses refermées', () => {
    expect(fermerParentheses('=SOMME(A1:A3')).toBe('=SOMME(A1:A3)')
    expect(fermerParentheses('=SI(A1="(";1;2)')).toBe('=SI(A1="(";1;2)')
    expect(fermerParentheses('note (a')).toBe('note (a')
  })
  it('repères, doublons, filtre et séparation', () => {
    const c = cl({ A1: { v: 'Nom' }, A2: { v: 'Ali' }, A3: { v: 'ali ' }, A4: { v: 'Eva' }, B1: { f: 'SOMME(C1:C3)' }, D1: { v: 'Yao;0748' } }, { filtre: true, filtres: { 1: ['Eva'] } })
    const f = c.feuilles[0]!, res = calculer(c)
    expect(casesUtilisees(f, 'B1').map(textePlage)).toEqual(['C1:C3'])
    expect(casesDependantes(f, 'C2').map(textePlage)).toEqual(['B1'])
    expect(lignesEnDouble(f, res, p(1, 2, 1, 4))).toEqual([3])
    expect(lignesFiltrees(f, res, 6)).toEqual([1, 4, 5, 6])
    const s = separerColonne(f, p(4, 1), ';').feuille.cellules
    expect([s.D1!.v, s.E1!.v]).toEqual(['Yao', '0748'])
  })
  it('vérification : erreur, nombre en texte, somme incomplète, téléphone ignoré', () => {
    const c = cl({ A1: { f: '1/0' }, B1: { v: 10 }, B2: { v: 20 }, B3: { v: 30 }, B4: { f: 'SOMME(B1:B2)' }, C1: { v: '1 500' }, C2: { v: '0748023566' } })
    const t = verifier(c, calculer(c))
    expect(t.map((x) => x.ref).sort()).toEqual(['A1', 'B4', 'C1'])
    expect(t.find((x) => x.ref === 'B4')!.texte).toContain('oublie B3')
  })
  it('impression : rien de coupé, texte protégé, largeur ajustée ou découpée', () => {
    const cellules = Object.fromEntries(Array.from({ length: 20 }, (_, i) => [`${String.fromCharCode(65 + i)}1`, { v: `c${i}` }]))
    const c = cl({ ...cellules, A2: { v: '<script>x</script>', style: { police: "x';}" } } })
    const f = c.feuilles[0]!, res = calculer(c)
    const ajuste = pageImpression(f, res, { ajuster: 'largeur' }, 112)
    expect(ajuste.echelle).toBeLessThan(0.35)
    expect(ajuste.html).not.toContain('<script>')
    expect(ajuste.html).not.toContain("x';}")
    expect(ajuste.html).toContain('<thead>')
    const reel = pageImpression(f, res, { ajuster: 'aucun' }, 112)
    expect(reel.html.match(/<table /g)!.length).toBe(4)
    for (let i = 0; i < 20; i++) expect(reel.html).toContain(`>c${i}<`)
    expect(pageImpression(cl({}).feuilles[0]!, new Map(), {}, 112).vide).toBe(true)
  })
  it('impression : une fusion à cheval sur deux pages garde ses colonnes', () => {
    const c = cl({ A1: { v: 'Titre' }, L2: { v: 'fin' } }, { fusions: ['A1:L1'] })
    const { html } = pageImpression(c.feuilles[0]!, calculer(c), { ajuster: 'aucun' }, 112)
    const largeurs = [...html.matchAll(/colspan="(\d+)"/g)].map((m) => Number(m[1]))
    expect(largeurs.reduce((a, b) => a + b, 0)).toBe(12)
  })
})

describe('à l’écran', () => {
  const surDemander = vi.fn((_t: string): boolean => true)
  const rendre = (plus = {}) => {
    const vue = render(<Tableur visible surDemanderSam={surDemander} propositionSam={null}
    surPropositionSamTraitee={vi.fn()} surCreerDevis={vi.fn()} {...plus} />)
    fireEvent.click(screen.getByRole('button', { name: /Afficher les boutons/ }))
    return vue
  }
  const onglet = (name: string) => fireEvent.click(screen.getByRole('tab', { name }))
  const bouton = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
  const case_ = (ref: string) => document.querySelector(`[data-ref="${ref}"]`) as HTMLElement
  const ecrire = (ref: string, texte: string) => {
    fireEvent.mouseDown(case_(ref)); fireEvent.mouseUp(case_(ref))
    const barre = screen.getByLabelText('Barre de formule')
    fireEvent.change(barre, { target: { value: texte } })
    fireEvent.keyDown(barre, { key: 'Enter' })
  }
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.clear()
    surDemander.mockReturnValue(true)
    vi.mocked(app.TableurOutil).mockResolvedValue({})
    vi.mocked(app.IconeFichier).mockResolvedValue('')
  })
  afterEach(cleanup)

  it('le modèle choisi reste affiché', async () => {
    rendre()
    onglet('Fichier')
    const choix = screen.getByLabelText('Nouveau classeur') as HTMLSelectElement
    const id = choix.options[2]!.value
    fireEvent.change(choix, { target: { value: id } })
    await waitFor(() => expect(choix.value).toBe(id))
    bouton('Nouveau classeur vide')
    await waitFor(() => expect(choix.value).toBe(''))
  })
  it('police, taille et bordure appliquées à la case', () => {
    rendre()
    ecrire('A1', 'Bonjour')
    fireEvent.mouseDown(case_('A1'))
    fireEvent.change(screen.getByLabelText('Police'), { target: { value: 'Georgia' } })
    fireEvent.change(screen.getByLabelText('Taille du texte'), { target: { value: '24' } })
    bouton('Bordures')
    fireEvent.click(screen.getByRole('menuitem', { name: 'Bordure épaisse en bas' }))
    expect(case_('A1').style.fontFamily).toContain('Georgia')
    expect(case_('A1').style.fontSize).toBe('32px')
    expect(case_('A1').style.borderBottom).toContain('2.5px')
    expect(parseFloat(case_('A2').style.top)).toBeGreaterThan(48)
  })
  it('assistant : les cases choisies remplissent la formule, résultat en direct', () => {
    rendre()
    ecrire('A1', '10'); ecrire('A2', '32')
    fireEvent.mouseDown(case_('A3')); fireEvent.mouseUp(case_('A3'))
    onglet('Formules')
    bouton('Insérer une fonction')
    fireEvent.change(screen.getByLabelText('Chercher une fonction'), { target: { value: 'additionne' } })
    bouton('Choisir SOMME')
    fireEvent.mouseDown(case_('A1')); fireEvent.mouseEnter(case_('A2')); fireEvent.mouseUp(case_('A2'))
    expect(screen.getByLabelText('Résultat de la formule').textContent).toBe('42')
    bouton('Mettre dans A3')
    expect(case_('A3').textContent).toBe('42')
  })
  it('formule écrite en cliquant et en glissant sur les cases', () => {
    rendre()
    ecrire('A1', '5000'); ecrire('A2', '11000')
    fireEvent.mouseDown(case_('C1')); fireEvent.mouseUp(case_('C1'))
    const barre = screen.getByLabelText('Barre de formule') as HTMLInputElement
    barre.focus()
    fireEvent.change(barre, { target: { value: '=' } })
    fireEvent.mouseDown(case_('A1')); fireEvent.mouseUp(case_('A1'))
    expect(barre.value).toBe('=A1')
    fireEvent.change(barre, { target: { value: '=A1+SOMME(' } })
    fireEvent.mouseDown(case_('A1')); fireEvent.mouseEnter(case_('A2'), { buttons: 1 }); fireEvent.mouseUp(case_('A2'))
    expect(barre.value).toBe('=A1+SOMME(A1:A2')
    fireEvent.keyDown(barre, { key: 'Enter' })
    expect(case_('C1').textContent).toBe('21000')
  })
  it('Somme automatique : le résultat s’écrit tout de suite', () => {
    rendre()
    ecrire('A1', '5000'); ecrire('A2', '11000'); ecrire('A3', '5000')
    fireEvent.mouseDown(case_('A4')); fireEvent.mouseUp(case_('A4'))
    bouton('Somme automatique')
    expect(case_('A4').textContent).toBe('21000')
    bouton('TVA')
    expect(case_('A5').textContent).toBe('3780')
  })
  it('feuille protégée : rien ne change, et on dit pourquoi', () => {
    rendre()
    ecrire('A1', 'fixe')
    onglet('Révision'); bouton('Protéger la feuille')
    ecrire('A1', 'autre')
    expect(case_('A1').textContent).toBe('fixe')
    onglet('Insertion'); fireEvent.mouseDown(case_('A1')); bouton('Ajouter une ligne')
    expect(case_('A1').textContent).toBe('fixe')
    expect(screen.getByText(/feuille est protégée/)).toBeTruthy()
  })
  it('liste de choix : proposition acceptée, autre saisie refusée', () => {
    rendre()
    onglet('Données'); bouton('Liste de choix')
    fireEvent.change(screen.getByLabelText(/^Choix séparés/), { target: { value: 'Payé ; Dû' } })
    bouton('Appliquer')
    ecrire('A1', 'Peut-être')
    expect(case_('A1').textContent).toBe('')
    fireEvent.mouseDown(case_('A1')); bouton('Choisir pour A1')
    fireEvent.click(screen.getByRole('menuitem', { name: 'Payé' }))
    expect(case_('A1').textContent).toBe('Payé')
  })
  it('imprimer : fenêtre simple, réglages gardés, même page en PDF', async () => {
    rendre()
    ecrire('A1', 'Total')
    onglet('Fichier'); bouton('Imprimer')
    const f = screen.getByRole('dialog', { name: 'Imprimer' })
    fireEvent.change(within(f).getByLabelText('Orientation'), { target: { value: 'paysage' } })
    expect((within(f).getByTitle(/Aperçu/) as HTMLIFrameElement).getAttribute('srcdoc')).toContain('A4 landscape')
    fireEvent.click(within(f).getByRole('button', { name: 'Enregistrer en PDF' }))
    await waitFor(() => expect(app.TableurOutil).toHaveBeenCalledWith('exporter-pdf',
      expect.objectContaining({ marge: 15, html: expect.stringContaining('A4 landscape') })))
  })
  it('colonne SAM : contexte, demande envoyée, occupé signalé, réponse nettoyée', () => {
    const { rerender } = rendre()
    ecrire('B2', '=1/0')
    fireEvent.mouseDown(case_('B2'))
    bouton('Demander à SAM')
    bouton(/corrige l’erreur #DIV\/0!/)
    expect(surDemander.mock.calls[0]![0]).toContain('B2==1/0 (#DIV/0!)')
    surDemander.mockReturnValue(false)
    bouton(/Relis le tableau/)
    expect(screen.getByText(/déjà occupé/)).toBeTruthy()
    rerender(<Tableur visible surDemanderSam={surDemander} propositionSam={null} surPropositionSamTraitee={vi.fn()} surCreerDevis={vi.fn()}
      etatSam={{ occupe: false, accord: false, surVoir: vi.fn(), reponse: 'Divise par B3.\n:::proposition-document\n{"cellules":{}}\n:::' }} />)
    expect(document.querySelector('.sam-reponse')!.textContent).toBe('Divise par B3.')
  })
  it('actions rapides : on ajoute, on retire, et c’est retenu', () => {
    rendre()
    bouton('Personnaliser les actions rapides')
    fireEvent.click(screen.getByRole('menuitem', { name: 'Tri croissant' }))
    expect(screen.getByRole('button', { name: 'Tri croissant' })).toBeTruthy()
    cleanup(); rendre()
    expect(screen.getByRole('button', { name: 'Tri croissant' })).toBeTruthy()
  })
})

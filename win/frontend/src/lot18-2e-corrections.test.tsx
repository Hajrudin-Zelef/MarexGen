// Corrections après essai du lot 18-2 E : sélection, recopie, formes, pages.
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Tableur from './components/panneaux/Tableur'
import { app } from './wails'
import type { Cellule, Feuille } from './tableur'
import { plageRecopie, recopier, redimensionner, svgForme, type ModeRecopie } from './tableurOutils'
import { GALERIE } from './tableurFormes'

vi.mock('./wails', () => ({ app: { TableurOutil: vi.fn(), TableurOuvrirPC: vi.fn(), IconeFichier: vi.fn() } }))
const p = (c1: number, l1: number, c2 = c1, l2 = l1) => ({ c1, l1, c2, l2 })

describe('recopie', () => {
  const tirer = (valeurs: Array<Cellule['v'] | Cellule>, fin: number, mode?: ModeRecopie) => {
    const cellules = Object.fromEntries(valeurs.map((v, i) => [`A${i + 1}`, v !== null && typeof v === 'object' ? v : { v }]))
    const f = recopier({ nom: 'F', cellules } as Feuille, p(1, 1, 1, valeurs.length), p(1, 1, 1, fin), mode)
    return Array.from({ length: fin - valeurs.length }, (_, i) => { const x = f.cellules[`A${valeurs.length + i + 1}`]; return x?.f ? `=${x.f}` : x?.v })
  }
  it('copie, série, dates, jours, textes numérotés, formules', () => {
    expect(tirer([5000], 4)).toEqual([5000, 5000, 5000])
    expect(tirer([5000], 3, 'serie')).toEqual([5001, 5002])
    expect(tirer([10, 20], 4)).toEqual([30, 40])
    expect(tirer([10, 20], 4, 'copier')).toEqual([10, 20])
    expect(tirer([0.1, 0.2], 3)).toEqual([0.3])
    expect(tirer([{ v: 46000, style: { format: 'date' } }], 3)).toEqual([46001, 46002])
    expect(tirer(['Samedi'], 3)).toEqual(['Dimanche', 'Lundi'])
    expect(tirer(['Lot 08'], 3)).toEqual(['Lot 09', 'Lot 10'])
    expect(tirer(['0748023566'], 2)).toEqual(['0748023566'])
    expect(tirer([{ f: 'B1*$C$1' }], 3)).toEqual(['=B2*$C$1', '=B3*$C$1'])
  })
  it('vers le haut et la gauche ; format seul ; valeurs seules', () => {
    expect(plageRecopie(p(2, 5, 2, 6), 3, 2)).toEqual(p(2, 2, 2, 6))
    expect(plageRecopie(p(2, 5), 2, 5)).toBeNull()
    const f = { nom: 'F', cellules: { B5: { v: 10, style: { gras: true } }, B6: { v: 20 }, B4: { v: 'garde' } } } as Feuille
    expect(recopier(f, p(2, 5, 2, 6), p(2, 3, 2, 6), 'valeurs').cellules.B3).toEqual({ v: -10 })
    expect(recopier(f, p(2, 5), p(2, 4, 2, 5), 'format').cellules.B4).toEqual({ v: 'garde', style: { gras: true } })
  })
})

describe('formes', () => {
  it('toute la galerie se dessine, sans identifiant en double', () => {
    const formes = GALERIE.flatMap((g) => g.formes)
    expect(formes.length).toBeGreaterThan(140)
    expect(new Set(formes.map((f) => f.id)).size).toBe(formes.length)
    for (const f of formes) {
      const svg = svgForme({ id: 'x', type: 'forme', forme: f.id, colonne: 1, ligne: 1, dx: 0, dy: 0, largeur: 120, hauteur: 80 })
      expect(new DOMParser().parseFromString(svg, 'image/svg+xml').querySelector('parsererror'), f.id).toBeNull()
      expect(svg, f.id).not.toMatch(/NaN|undefined|Infinity/)
    }
  })
  it('largeur et hauteur séparées, côté opposé fixe même tourné', () => {
    const r = { x: 100, y: 50, largeur: 120, hauteur: 80, rotation: 0 }
    expect(redimensionner(r, 'e', 30, 99, false)).toEqual({ ...r, largeur: 150 })
    expect(redimensionner(r, 'n', 0, -20, false)).toEqual({ ...r, y: 30, hauteur: 100 })
    const t = redimensionner({ ...r, rotation: 90 }, 'e', 0, 30, false)
    expect([t.largeur, t.hauteur]).toEqual([150, 80])
    // Bord gauche d'une forme à 90° : le haut du cadre tourné, inchangé.
    expect(t.y + t.hauteur / 2 - t.largeur / 2).toBeCloseTo(50 + 40 - 60)
  })
})

describe('à l’écran', () => {
  const case_ = (ref: string) => document.querySelector(`[data-ref="${ref}"]`) as HTMLElement
  const bouton = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
  const ecrire = (ref: string, texte: string) => {
    fireEvent.mouseDown(case_(ref)); fireEvent.mouseUp(case_(ref))
    const barre = screen.getByLabelText('Barre de formule')
    fireEvent.change(barre, { target: { value: texte } })
    fireEvent.keyDown(barre, { key: 'Enter' })
  }
  beforeEach(() => {
    vi.clearAllMocks(); localStorage.clear()
    vi.mocked(app.TableurOutil).mockResolvedValue({}); vi.mocked(app.IconeFichier).mockResolvedValue('')
    render(<Tableur visible surDemanderSam={() => true} propositionSam={null} surPropositionSamTraitee={vi.fn()} surCreerDevis={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: /Afficher les boutons/ }))
  })
  afterEach(cleanup)

  it('glisser : contour en tirets ; relâcher hors de la grille arrête', () => {
    fireEvent.mouseDown(case_('A1')); fireEvent.mouseEnter(case_('B3'), { buttons: 1 })
    expect(document.querySelectorAll('.tableur-cadre-selection')).toHaveLength(1)
    fireEvent.mouseUp(window)
    fireEvent.mouseEnter(case_('D9'))
    expect(screen.getByLabelText('Cellule sélectionnée').textContent).toBe('B3')
  })
  it('Ctrl : cases séparées, somme de toutes, puis dans une formule', () => {
    ecrire('A1', '10'); ecrire('A3', '20'); ecrire('B2', '5')
    fireEvent.mouseDown(case_('A1')); fireEvent.mouseUp(window)
    fireEvent.mouseDown(case_('A3'), { ctrlKey: true }); fireEvent.mouseUp(window)
    fireEvent.mouseDown(case_('B2'), { ctrlKey: true }); fireEvent.mouseUp(window)
    expect(document.querySelectorAll('.tableur-cadre-selection')).toHaveLength(3)
    expect(screen.getByText(/Somme : 35/)).toBeTruthy()
    fireEvent.mouseDown(case_('C5'), { ctrlKey: true }); fireEvent.mouseUp(window)
    bouton('Somme automatique')
    expect(case_('C5').textContent).toBe('35')
    fireEvent.mouseDown(case_('D1')); fireEvent.mouseUp(window)
    const barre = screen.getByLabelText('Barre de formule') as HTMLInputElement
    fireEvent.change(barre, { target: { value: '=SOMME(' } })
    fireEvent.mouseDown(case_('A1')); fireEvent.mouseUp(window)
    fireEvent.mouseDown(case_('A3'), { ctrlKey: true }); fireEvent.mouseUp(window)
    expect(barre.value).toBe('=SOMME(A1;A3')
    expect(document.querySelectorAll('.tableur-cadre-ref')).toHaveLength(2)
    fireEvent.keyDown(barre, { key: 'Enter' })
    expect(case_('D1').textContent).toBe('30')
  })
  it('=SOMME( sans case : rien n’est écrit', () => {
    ecrire('B5', '=SOMME(')
    expect(screen.getByText(/Choisis d’abord les cases/)).toBeTruthy()
    fireEvent.keyDown(screen.getByLabelText('Barre de formule'), { key: 'Escape' })
    expect(case_('B5').textContent).toBe('')
  })
  it('tirer le petit carré : aperçu, recopie, puis changement d’avis et annulation', () => {
    ecrire('A1', '5000')
    fireEvent.mouseDown(case_('A1')); fireEvent.mouseUp(window)
    fireEvent.mouseDown(document.querySelector('.tableur-poignee')!)
    fireEvent.mouseEnter(case_('A4'), { buttons: 1 })
    expect(case_('A3').textContent).toBe('5000')
    fireEvent.mouseUp(window)
    expect(case_('A4').textContent).toBe('5000')
    bouton('Options de recopie')
    fireEvent.click(screen.getByRole('menuitem', { name: 'Continuer la série' }))
    expect(case_('A4').textContent).toBe('5003')
    fireEvent.keyDown(document.querySelector('.tableur-grille')!, { key: 'z', ctrlKey: true })
    expect(case_('A4').textContent).toBe('')
    expect(case_('A1').textContent).toBe('5000')
  })
  it('formes : galerie, huit poignées, deuxième forme décalée', () => {
    fireEvent.click(screen.getByRole('tab', { name: 'Insertion' }))
    for (let i = 0; i < 2; i++) {
      bouton('Formes')
      fireEvent.click(screen.getAllByRole('menuitem', { name: 'Étoile à 5 branches' })[0]!)
    }
    const [a, b] = [...document.querySelectorAll<HTMLElement>('.tableur-dessin')]
    expect(a!.style.left).not.toBe(b!.style.left)
    expect(document.querySelectorAll('[data-poignee]')).toHaveLength(8)
    fireEvent.mouseDown(document.querySelector('[data-poignee="e"]')!, { clientX: 0, clientY: 0 })
    fireEvent.mouseMove(window, { clientX: 40, clientY: 0, buttons: 1 }); fireEvent.mouseUp(window)
    expect([b!.style.width, b!.style.height]).toEqual(['160px', '90px'])
  })
  it('impression : trois pages, on avance avec la flèche', () => {
    ecrire('A1', 'a'); ecrire('A2', 'b'); ecrire('A3', 'c')
    for (const ref of ['A2', 'A3']) {
      fireEvent.mouseDown(case_(ref)); fireEvent.mouseUp(window)
      fireEvent.click(screen.getByRole('tab', { name: 'Mise en page' }))
      if (!screen.queryByRole('button', { name: 'Sauts de page' })) bouton(/Autres/)
      bouton('Sauts de page')
      fireEvent.click(screen.getByRole('menuitem', { name: /avant la ligne/ }))
    }
    fireEvent.click(screen.getByRole('tab', { name: 'Fichier' })); bouton('Imprimer')
    const f = screen.getByRole('dialog', { name: 'Imprimer' })
    expect(within(f).getByRole('status').textContent).toBe('Page 1 / 3')
    fireEvent.click(within(f).getByRole('button', { name: 'Page suivante' }))
    expect(within(f).getByRole('status').textContent).toBe('Page 2 / 3')
  })
  it('impression : Page 1 / 1 affiché', () => {
    ecrire('A1', 'a')
    fireEvent.click(screen.getByRole('tab', { name: 'Fichier' })); bouton('Imprimer')
    const f = screen.getByRole('dialog', { name: 'Imprimer' })
    expect(within(f).getByRole('status').textContent).toBe('Page 1 / 1')
    expect((within(f).getByRole('button', { name: 'Page suivante' }) as HTMLButtonElement).disabled).toBe(true)
  })
})

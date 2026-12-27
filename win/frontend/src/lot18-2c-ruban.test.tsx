// Lot 18-2 C : ruban du Tableur, affichage seulement, ultra facile.
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Tableur from './components/panneaux/Tableur'
import { app } from './wails'

vi.mock('./wails', () => ({
  app: { TableurOutil: vi.fn(), TableurOuvrirPC: vi.fn(), IconeFichier: vi.fn() },
}))
beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(app.TableurOutil).mockResolvedValue({})
  vi.mocked(app.IconeFichier).mockResolvedValue('')
})
afterEach(cleanup)
const rendre = () => {
  render(<Tableur visible surDemanderSam={vi.fn()} propositionSam={null}
    surPropositionSamTraitee={vi.fn()} surCreerDevis={vi.fn()} />)
  // Ruban replié au départ : ces essais portent sur ses boutons.
  fireEvent.click(screen.getByRole('button', { name: /Afficher les boutons/ }))
}

describe('ruban 18-2 C', () => {
  it('barre fine, 6 onglets, Accueil par défaut, libellés visibles', () => {
    rendre()
    for (const o of ['Fichier', 'Accueil', 'Insertion', 'Formules', 'Données', 'Affichage'])
      expect(screen.getByRole('tab', { name: o })).toBeTruthy()
    expect(screen.getByRole('tab', { name: 'Accueil' }).getAttribute('aria-selected')).toBe('true')
    expect(screen.getByLabelText('Nom du classeur')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Enregistrer' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Annuler' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Pleine fenêtre' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Somme automatique' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Créer un devis' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Demander à SAM' })).toBeTruthy()
    expect(screen.getByText('Police')).toBeTruthy()
    expect(screen.getByText('Calcul')).toBeTruthy()
  })
  it('chaque onglet montre ses groupes en français simple', () => {
    rendre()
    fireEvent.click(screen.getByRole('tab', { name: 'Fichier' }))
    expect(screen.getByRole('button', { name: 'Nouveau classeur vide' })).toBeTruthy()
    expect(screen.getByRole('button', { name: /Ouvrir depuis le PC/ })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Exporter en PDF' })).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Insertion' }))
    expect(screen.getByRole('button', { name: 'Ajouter une ligne' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Ajouter une colonne' })).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Formules' }))
    fireEvent.click(screen.getByRole('button', { name: 'Fonctions Maths' }))
    expect(screen.getByRole('menuitem', { name: 'SOMME' })).toBeTruthy()
    expect(screen.getByText('Additionne les nombres d’une plage')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Données' }))
    expect(screen.getByRole('button', { name: 'Trier A→Z' })).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Affichage' }))
    expect(screen.getByRole('button', { name: 'Figer la 1re ligne' })).toBeTruthy()
  })
  it('palette couleur avec Aucun fond, état actif, repli du ruban', () => {
    rendre()
    fireEvent.click(screen.getByRole('button', { name: 'Couleur de fond' }))
    expect(screen.getByRole('menuitem', { name: 'Aucun fond' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Gras' }))
    expect(screen.getByRole('button', { name: 'Gras' }).getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: /Cacher les boutons/ }))
    expect(screen.queryByRole('button', { name: 'Somme automatique' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /Afficher les boutons/ }))
    expect(screen.getByRole('button', { name: 'Somme automatique' })).toBeTruthy()
  })
  it('fonction choisie dans un menu : assistant ouvert dessus', () => {
    rendre()
    fireEvent.click(screen.getByRole('tab', { name: 'Formules' }))
    fireEvent.click(screen.getByRole('button', { name: 'Fonctions Maths' }))
    fireEvent.click(screen.getByRole('menuitem', { name: 'MOYENNE' }))
    expect(screen.getByRole('dialog', { name: 'Insérer une fonction' }).textContent).toContain('MOYENNE')
  })
})

// Corrections d'affichage demandées après la première livraison du ruban.
describe('corrections affichage 18-2 C', () => {
  const classeurBrouillon = (cellules: Record<string, unknown>) => ({
    feuilles: [{ nom: 'Feuille 1', cellules }],
    feuilleActive: 0,
  })
  const brouillon = (cellules: Record<string, unknown>) =>
    vi.mocked(app.TableurOutil).mockImplementation(async (commande: string) =>
      commande === 'brouillon-lire'
        ? { classeur: classeurBrouillon(cellules), nom: 'Exemple' }
        : {},
    )

  it('1 : fond sans couleur choisie → texte noir ou blanc selon le fond', async () => {
    brouillon({
      A1: { v: 'Article', style: { gras: true, fond: '#eef3ee' } },
      B1: { v: 'Quantité', style: { gras: true, fond: '#1a2b1a' } },
      C1: { v: 'Prix', style: { fond: '#eef3ee', couleur: '#ff0000' } },
      D1: { v: 'Total', style: { fond: 'E8F0E8' } },
    })
    rendre()
    await waitFor(() =>
      expect(document.querySelector('[data-ref="A1"]')?.textContent).toBe('Article'),
    )
    const couleur = (ref: string) =>
      (document.querySelector(`[data-ref="${ref}"]`) as HTMLElement).style.color
    expect(couleur('A1')).toBe('rgb(0, 0, 0)')
    expect(couleur('B1')).toBe('rgb(255, 255, 255)')
    expect(couleur('C1')).toBe('rgb(255, 0, 0)') // couleur choisie gardée
    expect(couleur('D1')).toBe('rgb(0, 0, 0)') // fond Excel sans #
  })

  it('3-5 : icônes seules, A/pot, % vrai signe, TVA en lettres, Nombre seul', () => {
    rendre()
    for (const nom of ['Gras', 'Italique', 'Bordures', 'Aligner à gauche', 'Centrer', 'Aligner à droite']) {
      const b = screen.getByRole('button', { name: nom })
      expect(b.textContent).toBe('')
      expect(b.getAttribute('title')).toContain(nom)
      expect(b.querySelector('svg')).toBeTruthy()
    }
    const texte = screen.getByRole('button', { name: 'Couleur du texte' })
    expect(texte.textContent).toContain('A')
    expect(texte.querySelector('.ruban-pot')).toBeNull()
    const fond = screen.getByRole('button', { name: 'Couleur de fond' })
    expect(fond.querySelector('.ruban-pot')).toBeTruthy()
    expect(fond.textContent).not.toContain('A')
    const pct = screen.getByRole('button', { name: 'Pourcentage' })
    expect(pct.textContent).toBe('%')
    expect(pct.querySelector('svg')).toBeNull()
    const tva = screen.getByRole('button', { name: 'TVA' })
    expect(tva.textContent).toBe('TVA')
    expect(tva.querySelector('svg')).toBeNull()
    expect(screen.queryByText('Format des nombres')).toBeNull()
    expect(screen.getByText('Nombre', { selector: '.ruban-groupe-nom' })).toBeTruthy()
    expect(screen.getByLabelText('Format de cellule')).toBeTruthy()
  })

  it('3 : à 1200 px Devis et SAM visibles sans Autres boutons ; à 900 px toujours visibles', async () => {
    const rendreLargeur = async (px: number) => {
      const vraiRO = globalThis.ResizeObserver
      class RO {
        cb: () => void
        constructor(cb: () => void) { this.cb = cb }
        observe() { this.cb() }
        disconnect() {}
        unobserve() {}
      }
      globalThis.ResizeObserver = RO as unknown as typeof ResizeObserver
      const desc = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'clientWidth')
      Object.defineProperty(HTMLElement.prototype, 'clientWidth', {
        configurable: true,
        get(this: HTMLElement) {
          return this.classList?.contains('ruban-zone') ? px : 900
        },
      })
      try {
        rendre()
        await act(async () => {})
      } finally {
        globalThis.ResizeObserver = vraiRO
        if (desc) Object.defineProperty(HTMLElement.prototype, 'clientWidth', desc)
        else delete (HTMLElement.prototype as unknown as Record<string, unknown>).clientWidth
      }
    }
    await rendreLargeur(1200)
    expect(screen.getByRole('button', { name: 'Créer un devis' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Demander à SAM' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: /Autres boutons/ })).toBeNull()
    cleanup()
    await rendreLargeur(900)
    expect(screen.getByRole('button', { name: 'Créer un devis' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Demander à SAM' })).toBeTruthy()
    expect(screen.getByRole('button', { name: /Autres boutons/ })).toBeTruthy()
  })

  it('6 : Brouillon repris se ferme par la croix, en surimpression', async () => {
    brouillon({ A1: { v: 'Article' } })
    rendre()
    const msg = await screen.findByText(/Brouillon repris/)
    expect(msg.closest('.tableur-message-brouillon')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Fermer le message' }))
    expect(screen.queryByText(/Brouillon repris/)).toBeNull()
  })

  it('6 : Brouillon repris disparaît tout seul après 5 secondes', async () => {
    vi.useFakeTimers()
    try {
      brouillon({ A1: { v: 'Article' } })
      rendre()
      await act(async () => {})
      expect(screen.getByText(/Brouillon repris/)).toBeTruthy()
      await act(async () => { vi.advanceTimersByTime(4999) })
      expect(screen.getByText(/Brouillon repris/)).toBeTruthy()
      await act(async () => { vi.advanceTimersByTime(1) })
      expect(screen.queryByText(/Brouillon repris/)).toBeNull()
    } finally {
      vi.useRealTimers()
    }
  })

  it('7 : somme, moyenne, nombre en bas à droite pour plusieurs cases', async () => {
    brouillon({ A1: { v: 10 }, B1: { v: 20 }, A2: { v: 30 }, B2: { v: 40 } })
    rendre()
    await waitFor(() =>
      expect(document.querySelector('[data-ref="B2"]')?.textContent).toBe('40'),
    )
    fireEvent.mouseDown(document.querySelector('[data-ref="B2"]')!, { shiftKey: true })
    const stats = await screen.findByLabelText('Résumé de la sélection')
    expect(stats.textContent).toContain('Somme : 100')
    expect(stats.textContent).toContain('Moyenne : 25')
    expect(stats.textContent).toContain('Nombre : 4')
    expect(stats.closest('.tableur-bas-droite')).toBeTruthy()
  })

  it('8 : croix feuille au survol/actif, confirmation si données, Annuler la fait revenir', async () => {
    vi.mocked(app.TableurOutil).mockImplementation(async (commande: string) =>
      commande === 'brouillon-lire'
        ? {
            classeur: {
              feuilles: [
                { nom: 'Feuille 1', cellules: { A1: { v: 'Article' } } },
                { nom: 'Notes', cellules: { A1: { v: 'Texte' } } },
                { nom: 'Vide', cellules: {} },
              ],
              feuilleActive: 0,
            },
            nom: 'Exemple',
          }
        : {},
    )
    const confirmer = vi.spyOn(window, 'confirm').mockReturnValue(true)
    try {
      rendre()
      await screen.findByRole('tab', { name: 'Notes' })
      // Croix présente mais masquée hors survol/actif (CSS), active visible.
      const croixNotes = screen.getByRole('button', { name: 'Supprimer la feuille Notes' })
      expect(croixNotes.classList.contains('tableur-feuille-fermer')).toBe(true)
      expect(croixNotes.closest('.tableur-feuille-onglet')?.classList.contains('actif')).toBe(false)
      const croixActive = screen.getByRole('button', { name: 'Supprimer la feuille Feuille 1' })
      expect(croixActive.closest('.tableur-feuille-onglet')?.classList.contains('actif')).toBe(true)
      // Feuille avec données : confirmation demandée, puis Annuler la ramène.
      fireEvent.click(croixNotes)
      expect(confirmer).toHaveBeenCalledWith(expect.stringContaining('contient des données'))
      expect(screen.queryByRole('tab', { name: 'Notes' })).toBeNull()
      expect(screen.getByText(/Annuler la fait revenir/)).toBeTruthy()
      fireEvent.click(screen.getByRole('button', { name: 'Annuler' }))
      expect(screen.getByRole('tab', { name: 'Notes' })).toBeTruthy()
      // Feuille vide : pas de confirmation.
      confirmer.mockClear()
      fireEvent.click(screen.getByRole('button', { name: 'Supprimer la feuille Vide' }))
      expect(confirmer).not.toHaveBeenCalled()
      expect(screen.queryByRole('tab', { name: 'Vide' })).toBeNull()
      // Refus de confirmation : la feuille reste.
      confirmer.mockReturnValue(false)
      fireEvent.click(screen.getByRole('button', { name: 'Supprimer la feuille Notes' }))
      expect(screen.getByRole('tab', { name: 'Notes' })).toBeTruthy()
    } finally {
      confirmer.mockRestore()
    }
  })

  it('9 : titres des modèles en entier, double-clic bord = largeur au contenu', async () => {
    // Fenêtre large simulée : toutes les colonnes sont rendues.
    const vraiRO = globalThis.ResizeObserver
    class RO {
      cb: () => void
      constructor(cb: () => void) { this.cb = cb }
      observe() { this.cb() }
      disconnect() {}
      unobserve() {}
    }
    globalThis.ResizeObserver = RO as unknown as typeof ResizeObserver
    const desc = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'clientWidth')
    Object.defineProperty(HTMLElement.prototype, 'clientWidth', {
      configurable: true,
      get() { return 2000 },
    })
    const descH = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'clientHeight')
    Object.defineProperty(HTMLElement.prototype, 'clientHeight', {
      configurable: true,
      get() { return 800 },
    })
    try {
    rendre()
    await act(async () => {})
    fireEvent.click(screen.getByRole('tab', { name: 'Fichier' }))
    fireEvent.change(screen.getByLabelText('Nouveau classeur'), {
      target: { value: 'suivi-stock' },
    })
    await act(async () => {})
    // Chaque titre tient dans la largeur de sa colonne (estimation
    // prudente : 8,4 px par caractère en gras 13 px + marges).
    const titres: Record<string, string> = {
      A1: 'Article', B1: 'Stock initial', C1: 'Entrées', D1: 'Sorties',
      E1: 'Stock actuel', F1: 'Seuil', G1: 'État', H1: 'Prix unitaire',
      I1: 'Valeur du stock',
    }
    for (const [ref, titre] of Object.entries(titres)) {
      const cellule = document.querySelector(`[data-ref="${ref}"]`) as HTMLElement
      expect(cellule.textContent).toBe(titre)
      expect(parseFloat(cellule.style.width)).toBeGreaterThanOrEqual(titre.length * 8.4 + 12)
    }
    // Double-clic sur le bord de la colonne A après saisie d'un long texte.
    const barre = screen.getByLabelText('Barre de formule')
    fireEvent.change(barre, { target: { value: 'Un article au nom vraiment très long' } })
    fireEvent.keyDown(barre, { key: 'Enter' })
    const bord = document.querySelector('.tableur-redimensionner')!
    const avant = parseFloat(
      (document.querySelector('[data-ref="A1"]') as HTMLElement).style.width,
    )
    fireEvent.doubleClick(bord)
    const apres = parseFloat(
      (document.querySelector('[data-ref="A1"]') as HTMLElement).style.width,
    )
    expect(apres).toBeGreaterThan(avant)
    expect(apres).toBeGreaterThanOrEqual('Un article au nom vraiment très long'.length * 7.9)
    } finally {
      globalThis.ResizeObserver = vraiRO
      if (desc) Object.defineProperty(HTMLElement.prototype, 'clientWidth', desc)
      else delete (HTMLElement.prototype as unknown as Record<string, unknown>).clientWidth
      if (descH) Object.defineProperty(HTMLElement.prototype, 'clientHeight', descH)
      else delete (HTMLElement.prototype as unknown as Record<string, unknown>).clientHeight
    }
  })

  it('10 : à 600 px icônes seules, Somme et Devis avant Autres boutons', async () => {
    const vraiRO = globalThis.ResizeObserver
    class RO {
      cb: () => void
      constructor(cb: () => void) { this.cb = cb }
      observe() { this.cb() }
      disconnect() {}
      unobserve() {}
    }
    globalThis.ResizeObserver = RO as unknown as typeof ResizeObserver
    const desc = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'clientWidth')
    Object.defineProperty(HTMLElement.prototype, 'clientWidth', {
      configurable: true,
      get(this: HTMLElement) {
        return this.classList?.contains('ruban-zone') ? 600 : 600
      },
    })
    try {
      rendre()
      await act(async () => {})
      expect(document.querySelector('.ruban-compact')).toBeTruthy()
      expect(screen.getByRole('button', { name: 'Somme automatique' })).toBeTruthy()
      expect(screen.getByRole('button', { name: 'Créer un devis' })).toBeTruthy()
      expect(screen.getByRole('button', { name: 'Demander à SAM' })).toBeTruthy()
      const autres = screen.getByRole('button', { name: /Autres boutons/ })
      // Somme et Devis sont avant Autres boutons dans le ruban.
      const somme = screen.getByRole('button', { name: 'Somme automatique' })
      const devis = screen.getByRole('button', { name: 'Créer un devis' })
      expect(somme.compareDocumentPosition(autres) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
      expect(devis.compareDocumentPosition(autres) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
      // Rien n'est perdu : les groupes rangés sont dans Autres boutons.
      expect(screen.queryByRole('button', { name: 'Retour à la ligne' })).toBeNull()
      fireEvent.click(autres)
      expect(screen.getByRole('button', { name: 'Retour à la ligne' })).toBeTruthy()
      expect(screen.getByLabelText('Format de cellule')).toBeTruthy()
    } finally {
      globalThis.ResizeObserver = vraiRO
      if (desc) Object.defineProperty(HTMLElement.prototype, 'clientWidth', desc)
      else delete (HTMLElement.prototype as unknown as Record<string, unknown>).clientWidth
    }
  })
})

// Lot 18-1 B §4 : menu « Afficher : 10, 50, 100, 200 » en haut de
// chaque liste, à côté de Détail / Liste / Miniatures, toujours
// visible même pour une liste courte ; en bas, « 1 à 50 sur 132 » et
// les flèches seulement, au-delà de 10 lignes. Fausses données.
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Memoire from './components/panneaux/Memoire'
import Taches from './components/panneaux/Taches'
import Rappels from './components/panneaux/Rappels'

beforeEach(() => localStorage.clear())
afterEach(() => cleanup())

function rendreMemoire(nombre: number) {
  const items = Array.from({ length: nombre }, (_, i) => `Souvenir ${i}`)
  const rendu = render(
    <Memoire items={items} surMemoriser={vi.fn()} surOublier={vi.fn()} />,
  )
  // Lot 19-20 : le Classeur est l'onglet par défaut ; l'ancien écran est
  // dans « Cette discussion ».
  fireEvent.click(screen.getByRole('tab', { name: 'Cette discussion' }))
  return rendu
}

describe('menu Afficher en haut des listes (lot 18-1 B §4)', () => {
  it('visible avec 3 lignes : Mémoire, Tâches, Rappels, barre du haut comprise', () => {
    rendreMemoire(3)
    const menu = screen.getByLabelText('Éléments par page — de la mémoire')
    expect(screen.getByText('Afficher :')).toBeTruthy()
    expect(
      Array.from(menu.querySelectorAll('option')).map((o) => o.value),
    ).toEqual(['10', '50', '100', '200'])
    // Barre du haut visible aussi ≤ 10 : recherche + Détail/Liste.
    expect(screen.getByLabelText('Rechercher dans la mémoire')).toBeTruthy()
    expect(
      screen.getByRole('group', { name: 'Affichage de la mémoire' }),
    ).toBeTruthy()
    // Pas de barre du bas pour 3 lignes.
    expect(screen.queryByRole('button', { name: 'Page suivante' })).toBeNull()
    cleanup()

    const taches = Array.from({ length: 3 }, (_, i) => ({
      id: `t${i}`,
      texte: `Tâche ${i}`,
      fait: false,
    }))
    render(
      <Taches
        taches={taches as any}
        resumeMatin={false}
        surAjouter={vi.fn()}
        surBasculer={vi.fn()}
        surSupprimer={vi.fn()}
        surResumeMatin={vi.fn()}
        surLancerResume={vi.fn()}
      />,
    )
    expect(screen.getByLabelText('Éléments par page — des tâches')).toBeTruthy()
    expect(screen.getByLabelText('Rechercher une tâche')).toBeTruthy()
    cleanup()

    const rappels = Array.from({ length: 3 }, (_, i) => ({
      id: `r${i}`,
      quand: '2027-01-05T15:00:00+00:00',
      texte: `Rappel ${i}`,
      fait: false,
      manque: false,
    }))
    render(
      <Rappels
        rappels={rappels}
        raccourci=""
        erreurRaccourci=""
        surAjouter={vi.fn()}
        surSupprimer={vi.fn()}
        surRaccourci={vi.fn()}
      />,
    )
    expect(screen.getByLabelText('Éléments par page — des rappels')).toBeTruthy()
    expect(screen.getByLabelText('Rechercher un rappel')).toBeTruthy()
  })

  it('10 choisi sur 25 lignes en affiche 10, changer ramène à la page 1', () => {
    rendreMemoire(25)
    // 50 au départ : les 25 lignes, barre du bas présente (> 10).
    expect(screen.getByText('Souvenir 24')).toBeTruthy()
    expect(screen.getByText('1 à 25 sur 25')).toBeTruthy()
    const menu = screen.getByLabelText('Éléments par page — de la mémoire')
    fireEvent.change(menu, { target: { value: '10' } })
    expect(screen.getByText('1 à 10 sur 25')).toBeTruthy()
    expect(screen.getByText('Souvenir 9')).toBeTruthy()
    expect(screen.queryByText('Souvenir 10')).toBeNull()
    // Page 2, puis changement du nombre : retour à la page 1.
    fireEvent.click(screen.getByRole('button', { name: 'Page suivante' }))
    expect(screen.getByText('11 à 20 sur 25')).toBeTruthy()
    fireEvent.change(menu, { target: { value: '50' } })
    expect(screen.getByText('1 à 25 sur 25')).toBeTruthy()
    expect(screen.getByText('Souvenir 0')).toBeTruthy()
  })

  it('choix gardé après réouverture, par volet', () => {
    rendreMemoire(25)
    fireEvent.change(
      screen.getByLabelText('Éléments par page — de la mémoire'),
      { target: { value: '10' } },
    )
    expect(screen.getByText('1 à 10 sur 25')).toBeTruthy()
    cleanup()
    // Réouverture du volet : 10 toujours choisi, 10 lignes affichées.
    rendreMemoire(25)
    const menu = screen.getByLabelText(
      'Éléments par page — de la mémoire',
    ) as HTMLSelectElement
    expect(menu.value).toBe('10')
    expect(screen.getByText('1 à 10 sur 25')).toBeTruthy()
    expect(screen.queryByText('Souvenir 10')).toBeNull()
    cleanup()
    // Autre volet : son propre choix, toujours 50 au départ.
    const taches = Array.from({ length: 25 }, (_, i) => ({
      id: `t${i}`,
      texte: `Tâche ${i}`,
      fait: false,
    }))
    render(
      <Taches
        taches={taches as any}
        resumeMatin={false}
        surAjouter={vi.fn()}
        surBasculer={vi.fn()}
        surSupprimer={vi.fn()}
        surResumeMatin={vi.fn()}
        surLancerResume={vi.fn()}
      />,
    )
    const menuTaches = screen.getByLabelText(
      'Éléments par page — des tâches',
    ) as HTMLSelectElement
    expect(menuTaches.value).toBe('50')
    expect(screen.getByText('1 à 25 sur 25')).toBeTruthy()
  })

  it('en bas : « 1 à 50 sur 132 » et les flèches, sans menu répété', () => {
    const { container } = rendreMemoire(132)
    expect(screen.getByText('1 à 50 sur 132')).toBeTruthy()
    for (const nom of [
      'Première page',
      'Page précédente',
      'Page suivante',
      'Dernière page',
    ]) {
      expect(screen.getByRole('button', { name: nom })).toBeTruthy()
    }
    // Un seul menu « Afficher » dans tout le volet : celui du haut.
    expect(container.querySelectorAll('select')).toHaveLength(1)
    expect(screen.queryByText('Par page')).toBeNull()
  })
})

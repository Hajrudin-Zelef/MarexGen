import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, render } from '@testing-library/react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { rehypeCodeCouleur } from './code-couleur'
import {
  DUREE_FONDU, INTERVALLE_RENDU, Journal, Span, fonduPossible, noterVivant,
  rehypeApparition, reprendreVivant,
} from './apparition'

vi.mock('./wails', () => ({ app: {}, souscrire: vi.fn(), surDepotFichiers: vi.fn() }))
import Conversation from './components/Conversation'
import type { Bloc } from './scrollback/reducteur'

const T0 = 1_000_000

beforeEach(() => { vi.useFakeTimers(); vi.setSystemTime(T0) })
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals() })

function Rendu({ texte, journal }: { texte: string; journal: Journal }) {
  journal.avancer(texte.length, Date.now())
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      rehypePlugins={[rehypeCodeCouleur, rehypeApparition(journal, 0, Date.now())]}
      components={{ span: Span }}
    >{texte}</ReactMarkdown>
  )
}
const mots = (c: HTMLElement) => [...c.querySelectorAll<HTMLElement>('.mot-naissant')]
const delai = (e: HTMLElement) => parseInt(e.style.animationDelay, 10)

describe('lot 19-26 : apparition en fondu', () => {
  it('mots étalés dans l’ordre, texte intact', () => {
    const { container } = render(<Rendu texte="Un deux **trois** `quatre` cinq" journal={new Journal()} />)
    expect(container.textContent).toBe('Un deux trois quatre cinq')
    expect(mots(container).map((m) => m.textContent?.trim())).toEqual(['Un', 'deux', 'trois', 'quatre', 'cinq'])
    const delais = mots(container).map(delai)
    expect(delais).toEqual([...delais].sort((a, b) => a - b))
    expect(delais.at(-1)).toBeLessThanOrEqual(INTERVALLE_RENDU)
  })

  it('un mot déjà parti ne recommence pas ; les anciens redeviennent du texte', () => {
    const journal = new Journal()
    const { container, rerender } = render(<Rendu texte="Bonjour" journal={journal} />)
    const premier = mots(container)[0]
    vi.setSystemTime(T0 + 200)
    rerender(<Rendu texte="Bonjour à tous" journal={journal} />)
    expect(mots(container)[0]).toBe(premier)
    expect(delai(premier!)).toBe(0)
    vi.setSystemTime(T0 + 200 + INTERVALLE_RENDU + DUREE_FONDU)
    rerender(<Rendu texte="Bonjour à tous les clients" journal={journal} />)
    expect(mots(container).map((m) => m.textContent?.trim())).toEqual(['les', 'clients'])
    expect(container.textContent).toBe('Bonjour à tous les clients')
  })

  it('un mot recréé par la mise en forme reprend son fondu en cours', () => {
    const journal = new Journal()
    const { container, rerender } = render(<Rendu texte="**import" journal={journal} />)
    vi.setSystemTime(T0 + 300)
    rerender(<Rendu texte="**important**" journal={journal} />)
    expect(container.querySelector('strong')?.textContent).toBe('important')
    expect(delai(mots(container)[0]!)).toBeLessThan(0)
  })

  it('bloc de code et tableau gardés entiers', () => {
    const { container } = render(<Rendu
      texte={'```json\n{"a": 1}\n```\n\n| A | B |\n|---|---|\n| 1 | 2 |'} journal={new Journal()} />)
    expect(container.querySelector('pre .mot-naissant')).toBeNull()
    expect(container.querySelector('pre')?.textContent).toContain('{"a": 1}')
    expect(container.querySelectorAll('td')).toHaveLength(2)
  })

  it('longue réponse : seuls les derniers mots sont enveloppés', () => {
    const journal = new Journal()
    const long = 'mot '.repeat(3000)
    const { container, rerender } = render(<Rendu texte={long} journal={journal} />)
    act(() => { vi.setSystemTime(T0 + 5000) })
    rerender(<Rendu texte={`${long}fin`} journal={journal} />)
    expect(mots(container)).toHaveLength(1)
  })

  it('le bloc final reprend le fondu, une réponse ancienne jamais', () => {
    const journal = new Journal()
    journal.avancer(7, Date.now())
    noterVivant('Bonjour', journal)
    vi.setSystemTime(T0 + 100)
    expect(reprendreVivant('Bonjour à tous')).toBe(journal)
    expect(journal.naissance(10)).not.toBeNull()
    expect(reprendreVivant('Autre réponse')).toBeNull()
    vi.setSystemTime(T0 + 5000)
    expect(reprendreVivant('Bonjour à tous')).toBeNull()
  })

  it('animations réduites dans Windows : pas de fondu', () => {
    vi.stubGlobal('matchMedia', () => ({ matches: false }))
    expect(fonduPossible()).toBe(false)
    vi.stubGlobal('matchMedia', () => ({ matches: true }))
    expect(fonduPossible()).toBe(true)
  })

  it('conversation : le bloc final termine le fondu puis redevient du texte', () => {
    vi.stubGlobal('matchMedia', () => ({ matches: true, addEventListener() {}, removeEventListener() {} }))
    const vue = (contenu: string, fige: boolean) => (
      <Conversation
        etat={{
          blocs: [
            { id: 'u1', genre: 'message', role: 'user', contenu: 'q', fige: true },
            { id: 'm1', genre: 'message', role: 'assistant', contenu, fige },
          ] as Bloc[],
          suiviAuto: true, nonVus: 0,
        }}
        envoyer={vi.fn()}
        enTour={!fige}
      />
    )
    const { container, rerender } = render(vue('Bonjour **Paul**', false))
    expect(container.querySelectorAll('.bloc-vivant .mot-naissant')).toHaveLength(2)
    act(() => { vi.advanceTimersByTime(250) })
    rerender(vue('Bonjour **Paul**, comment vas-tu ?', true))
    expect(container.querySelector('.bloc-vivant')).toBeNull()
    expect(mots(container).length).toBeGreaterThan(1)
    act(() => { vi.advanceTimersByTime(900) })
    expect(mots(container)).toHaveLength(0)
    expect(container.textContent).toContain('Bonjour Paul, comment vas-tu ?')
  })
})

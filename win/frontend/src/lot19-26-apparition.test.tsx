import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, render } from '@testing-library/react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { rehypeCodeCouleur } from './code-couleur'
import {
  DUREE_FONDU, INTERVALLE_RENDU, Journal, Span, Suivi, fermerGras, fonduPossible,
  rehypeApparition,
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

  it('animations réduites dans Windows : pas de fondu', () => {
    vi.stubGlobal('matchMedia', () => ({ matches: false }))
    expect(fonduPossible()).toBe(false)
    vi.stubGlobal('matchMedia', () => ({ matches: true }))
    expect(fonduPossible()).toBe(true)
  })

  it('rythme : tout reçu d’un coup se dévoile en 1 à 4 secondes', () => {
    for (const [taille, max] of [[200, 1], [1700, 3], [8000, 4.5]] as const) {
      const texte = 'mot '.repeat(taille / 4)
      let t = T0
      const suivi = new Suivi(t)
      suivi.avancer(texte, t)
      expect(suivi.vu).toBeLessThan(texte.length)
      while (suivi.vu < texte.length) suivi.avancer(texte, (t += Suivi.pas(texte)))
      expect((t - T0) / 1000).toBeLessThan(max)
    }
  })

  it('jamais au milieu d’un mot, d’une carte, d’un code ou d’une ligne de tableau', () => {
    const texte = 'Voici un exemple\n\n```json\n{"a": 1,\n "b": 2}\n```\n\n| A | B |\n|---|---|\n| un deux | trois |\n\n'
      + ':::carte {"type":"chiffres",\n"tuiles":[]} :::\n\nFin de la réponse.'
    const suivi = new Suivi(T0)
    for (let t = T0; suivi.vu < texte.length; t += 20) {
      suivi.avancer(texte, t)
      const montre = texte.slice(0, suivi.vu)
      expect(/\s|^$/.test(texte[suivi.vu] ?? ' ')).toBe(true)
      expect((montre.match(/```/g) ?? []).length % 2).toBe(0)
      expect((montre.match(/:::/g) ?? []).length % 2).toBe(0)
      const ligne = montre.slice(montre.lastIndexOf('\n') + 1)
      if (ligne.startsWith('|')) expect(ligne.endsWith('|')).toBe(true)
    }
  })

  it('gras en cours : jamais d’étoiles à l’écran', () => {
    expect(fermerGras('Le **RAID')).toBe('Le **RAID**')
    expect(fermerGras('Le **')).toBe('Le ')
    expect(fermerGras('Le **RAID** 5')).toBe('Le **RAID** 5')
    expect(fermerGras('```\na ** b')).toBe('```\na ** b')
  })

  const vue = (contenu: string, fige: boolean, enTour = !fige) => (
    <Conversation
      etat={{
        blocs: [
          { id: 'u1', genre: 'message', role: 'user', contenu: 'q', fige: true },
          { id: 'm1', genre: 'message', role: 'assistant', contenu, fige },
        ] as Bloc[],
        suiviAuto: true, nonVus: 0,
      }}
      envoyer={vi.fn()}
      enTour={enTour}
    />
  )
  const animer = () => vi.stubGlobal('matchMedia', () => ({
    matches: true, addEventListener() {}, removeEventListener() {} }))
  const LONG = `Bonjour **Paul**, ${'voici un mot '.repeat(80)}et la fin.`

  it('conversation : le bloc final continue sans reculer ni recommencer', () => {
    animer()
    const { container, rerender } = render(vue(LONG, false))
    act(() => { vi.advanceTimersByTime(300) })
    const avant = container.querySelector('.bloc-assistant')!.textContent!.length
    expect(avant).toBeGreaterThan(10)
    expect(avant).toBeLessThan(LONG.length - 100)
    rerender(vue(LONG, true))
    expect(container.querySelector('.bloc-vivant')).toBeNull()
    expect(container.querySelector('.bloc-assistant')!.textContent!.length).toBeGreaterThanOrEqual(avant)
    expect(container.querySelector('.en-revelation')).toBeTruthy()
    for (let i = 0; i < 60; i++) act(() => { vi.advanceTimersByTime(100) })
    expect(container.querySelector('.en-revelation')).toBeNull()
    expect(mots(container)).toHaveLength(0)
    expect(container.textContent).toContain('et la fin.')
  })

  it('réponse arrivée en un seul paquet : dévoilée quand même', () => {
    animer()
    const { container, rerender } = render(vue('', false))
    const autre = `Autre réponse, ${'encore un mot '.repeat(60)}terminée.`
    rerender(vue(autre, true, false))
    expect(container.querySelector('.en-revelation')).toBeTruthy()
    expect(container.textContent).not.toContain('terminée.')
    for (let i = 0; i < 60; i++) act(() => { vi.advanceTimersByTime(100) })
    expect(container.textContent).toContain('terminée.')
  })

  it('discussion rouverte : texte entier tout de suite', () => {
    animer()
    const { container } = render(vue(`Ancienne ${'réponse '.repeat(100)}complète.`, true))
    expect(container.textContent).toContain('complète.')
    expect(container.querySelector('.en-revelation')).toBeNull()
  })
})

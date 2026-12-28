import { act, cleanup, render } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { melanger, RobotAccueil } from './components/Robot'
import { PHRASES } from './phrases-robot'

afterEach(() => { cleanup(); vi.useRealTimers() })

describe('robot de l’accueil', () => {
  it('50 phrases différentes, au hasard, toutes vues avant de recommencer', () => {
    expect(new Set(PHRASES).size).toBe(50)
    expect([...melanger(50)].sort((a, b) => a - b)).toEqual(Array.from({ length: 50 }, (_, i) => i))
    for (let i = 0; i < 50; i++) expect(melanger(3, 1)[0]).not.toBe(1)
  })
  it('la phrase change toute seule, et attend quand la page est cachée', () => {
    vi.useFakeTimers()
    const { container } = render(<div><RobotAccueil /></div>)
    const lire = () => container.querySelector('.robot-bulle')!.textContent
    const premiere = lire()
    act(() => { vi.advanceTimersByTime(6600) })
    const deuxieme = lire()
    expect(deuxieme).not.toBe(premiere)
    container.firstElementChild!.setAttribute('inert', '')
    act(() => { vi.advanceTimersByTime(20_000) })
    expect(lire()).toBe(deuxieme)
    container.firstElementChild!.removeAttribute('inert')
    act(() => { vi.advanceTimersByTime(6600) })
    expect(lire()).not.toBe(deuxieme)
  })
})

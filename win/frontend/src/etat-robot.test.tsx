import { act, cleanup, render, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  DELAI_SOMMEIL, TEXTES_ROBOT, activiteDe, humeurDe, sortieEnEchec, useEclair, useSommeil,
  type HumeurRobot,
} from './etat-robot'
import Robot from './components/Robot'

afterEach(() => { cleanup(); vi.useRealTimers() })
const CALME = { attente: false, ecoute: false, enTour: false, activite: 'reflechit', eclair: null, dort: false } as const

describe('lot 19-30 : humeurs du robot', () => {
  it('la carte d’accord passe avant tout ; le sommeil en dernier', () => {
    expect(humeurDe({ ...CALME, attente: true, enTour: true, ecoute: true })).toBe('accord')
    expect(humeurDe({ ...CALME, enTour: true, activite: 'cherche', eclair: 'reussi' })).toBe('cherche')
    expect(humeurDe({ ...CALME, eclair: 'note', dort: true })).toBe('note')
    expect(humeurDe({ ...CALME, dort: true })).toBe('dort')
    expect(humeurDe(CALME)).toBe('repos')
  })
  it('activité lue dans le texte du tour', () => {
    expect(activiteDe('Je regarde.')).toBe('reflechit')
    expect(activiteDe('Oui.\n```python\nrun(["web.py"])')).toBe('cherche')
    expect(activiteDe('```python\nrun(["web.py"])\n```\n')).toBe('cherche')
    expect(activiteDe('```python\nprint(1)\n```')).toBe('travaille')
    expect(activiteDe('```python\nprint(1)\n```\nVoilà.')).toBe('reflechit')
  })
  it('échec reconnu, mot « Error » dans un résultat ignoré', () => {
    expect(sortieEnEchec('Traceback (most recent call last)\n x')).toBe(true)
    expect(sortieEnEchec('  Cell In[2]\nSyntaxError: mauvais')).toBe(true)
    expect(sortieEnEchec('[1] Error-free UPS — a.com\n 500 VA')).toBe(false)
  })
  it('« C’est fait » passe ; sommeil après 5 minutes, réveil au premier geste', () => {
    vi.useFakeTimers()
    const eclair = renderHook(() => useEclair('bonjour'))
    expect(eclair.result.current[0]).toBe('bonjour')
    act(() => { vi.advanceTimersByTime(6100) })
    expect(eclair.result.current[0]).toBeNull()
    act(() => eclair.result.current[1]('reussi'))
    expect(eclair.result.current[0]).toBe('reussi')
    act(() => { vi.advanceTimersByTime(5100) })
    expect(eclair.result.current[0]).toBeNull()
    const sommeil = renderHook(() => useSommeil(false))
    act(() => { vi.advanceTimersByTime(DELAI_SOMMEIL + 31_000) })
    expect(sommeil.result.current).toBe(true)
    act(() => { window.dispatchEvent(new Event('keydown')) })
    expect(sommeil.result.current).toBe(false)
  })
  it('chaque humeur se dessine, avec un libellé', () => {
    for (const humeur of Object.keys(TEXTES_ROBOT) as HumeurRobot[]) {
      const { container, unmount } = render(<Robot humeur={humeur} />)
      expect(container.querySelector(`.robot-${humeur} .robot-regard`)?.children.length).toBeGreaterThan(0)
      expect(TEXTES_ROBOT[humeur].etat).not.toBe('')
      unmount()
    }
  })
})

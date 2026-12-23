import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DELAI_CHEMIN_MS, suivreGlisser } from './depot'

function evenement(nom: string, types: string[]): Event {
  const e = new Event(nom, { bubbles: true, cancelable: true })
  Object.defineProperty(e, 'dataTransfer', { value: { types } })
  return e
}

describe('glisser-déposer : retour visible', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('voile pendant le survol de fichiers, retiré au dépôt ou quand le survol cesse', () => {
    const survols: boolean[] = []
    const suivi = suivreGlisser(window, (a) => survols.push(a), () => undefined)
    window.dispatchEvent(evenement('dragover', ['Files']))
    expect(survols.at(-1)).toBe(true)
    vi.advanceTimersByTime(300)
    expect(survols.at(-1)).toBe(false)
    window.dispatchEvent(evenement('dragenter', ['Files']))
    window.dispatchEvent(evenement('drop', ['Files']))
    expect(survols.at(-1)).toBe(false)
    suivi.arreter()
  })

  it('glisser du texte (pas un fichier) : ignoré', () => {
    const survol = vi.fn()
    const sansChemin = vi.fn()
    const suivi = suivreGlisser(window, survol, sansChemin)
    window.dispatchEvent(evenement('dragover', ['text/plain']))
    window.dispatchEvent(evenement('drop', ['text/plain']))
    vi.advanceTimersByTime(DELAI_CHEMIN_MS * 2)
    expect(survol).not.toHaveBeenCalled()
    expect(sansChemin).not.toHaveBeenCalled()
    suivi.arreter()
  })

  it('fichier lâché sans chemin rendu par Wails → avis ; chemin reçu → pas d’avis', () => {
    const sansChemin = vi.fn()
    const suivi = suivreGlisser(window, () => undefined, sansChemin)
    window.dispatchEvent(evenement('drop', ['Files']))
    vi.advanceTimersByTime(DELAI_CHEMIN_MS)
    expect(sansChemin).toHaveBeenCalledTimes(1)
    window.dispatchEvent(evenement('drop', ['Files']))
    vi.advanceTimersByTime(100)
    suivi.recu()
    vi.advanceTimersByTime(DELAI_CHEMIN_MS)
    expect(sansChemin).toHaveBeenCalledTimes(1)
    suivi.arreter()
    window.dispatchEvent(evenement('drop', ['Files']))
    vi.advanceTimersByTime(DELAI_CHEMIN_MS)
    expect(sansChemin).toHaveBeenCalledTimes(1)
  })
})

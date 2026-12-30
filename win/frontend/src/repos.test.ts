import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { installerRepos } from './repos'

const auRepos = () => document.documentElement.classList.contains('au-repos')
let retirer = () => {}
beforeEach(() => { vi.useFakeTimers(); retirer = installerRepos() })
afterEach(() => { retirer(); vi.useRealTimers() })

it('se repose sans geste, repart au premier geste', () => {
  expect(auRepos()).toBe(false)
  vi.advanceTimersByTime(10_000)
  expect(auRepos()).toBe(true)
  window.dispatchEvent(new Event('pointermove'))
  expect(auRepos()).toBe(false)
  vi.advanceTimersByTime(9_000)
  window.dispatchEvent(new Event('keydown'))
  vi.advanceTimersByTime(9_000)
  expect(auRepos()).toBe(false)
})

it('se repose dès que la fenêtre perd le focus', () => {
  window.dispatchEvent(new Event('blur'))
  expect(auRepos()).toBe(true)
  window.dispatchEvent(new Event('focus'))
  expect(auRepos()).toBe(false)
})

import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { installerRepos } from './repos'

const auRepos = () => document.documentElement.classList.contains('au-repos')
let retirer = () => {}
beforeEach(() => { vi.useFakeTimers(); retirer = installerRepos() })
afterEach(() => { retirer(); vi.useRealTimers() })

it('se repose sans geste, repart au premier geste', () => {
  expect(auRepos()).toBe(false)
  vi.advanceTimersByTime(4_000)
  expect(auRepos()).toBe(true)
  window.dispatchEvent(new Event('pointermove'))
  expect(auRepos()).toBe(true)
  window.dispatchEvent(new Event('pointerdown'))
  expect(auRepos()).toBe(false)
  vi.advanceTimersByTime(3_000)
  window.dispatchEvent(new Event('keydown'))
  vi.advanceTimersByTime(3_000)
  expect(auRepos()).toBe(false)
})

it('défiler fige les décors tout de suite', () => {
  window.dispatchEvent(new Event('wheel'))
  expect(auRepos()).toBe(true)
})

it('se repose dès que la fenêtre perd le focus', () => {
  window.dispatchEvent(new Event('blur'))
  expect(auRepos()).toBe(true)
  window.dispatchEvent(new Event('focus'))
  expect(auRepos()).toBe(false)
})

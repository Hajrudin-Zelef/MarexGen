import { describe, expect, it } from 'vitest'
import { DetecteurSilence, estCommandeSlash, estStopOuMerci } from './parler'

describe('lot 14n : helpers parler', () => {
  it('stop/merci seuls, commandes slash', () => {
    expect(estStopOuMerci('Stop.')).toBe(true)
    expect(estStopOuMerci(' merci ')).toBe(true)
    expect(estStopOuMerci('merci beaucoup')).toBe(false)
    expect(estCommandeSlash('/hajrudin')).toBe(true)
    expect(estCommandeSlash('bonjour')).toBe(false)
  })

  it('fin de phrase : 1,5 s de silence après avoir parlé, seuil ambiant', () => {
    const d = new DetecteurSilence()
    expect(d.mesurer(0.001, 100)).toBe(false) // ambiant
    expect(d.mesurer(0.001, 400)).toBe(false)
    expect(d.mesurer(0.2, 600)).toBe(false) // parle
    expect(d.aParle).toBe(true)
    expect(d.mesurer(0.001, 1500)).toBe(false)
    expect(d.mesurer(0.001, 2100)).toBe(true)
  })

  it('1. parler tout de suite : détecté malgré la calibration', () => {
    const d = new DetecteurSilence()
    expect(d.mesurer(0.25, 0)).toBe(false)
    expect(d.aParle).toBe(true)
    expect(d.seuil()).toBeLessThanOrEqual(0.06)
    expect(d.mesurer(0.25, 500)).toBe(false)
    expect(d.mesurer(0.001, 2100)).toBe(true)
  })
})

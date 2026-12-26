import { act, cleanup, render, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import CarteYoutube from './components/CarteYoutube'
import { commandeMedia } from './commandeMedia'
import { piloterMedia } from './media'
import { app } from './wails'

describe('commandeMedia', () => {
  it.each([
    ['met la video en pause', 'pause'], ['Arrête la lecture', 'pause'], ['met le navigateur en pause', 'pause'],
    ['Mets la vidéo en pause, stp', 'pause'], ['pause', 'pause'], ['stop', 'pause'], ['coupe la vidéo', 'pause'],
    ['mets pause', 'pause'], ['arrête la musique', 'pause'], ['peux-tu mettre la vidéo en pause ?', 'pause'],
    ['reprends la vidéo', 'lecture'], ['relance la lecture', 'lecture'], ['reprends', 'lecture'],
    ['coupe le son', 'muet'], ['remets le son', 'son'], ['ferme la vidéo', 'fermer'],
  ])('« %s » → %s', (texte, action) => expect(commandeMedia(texte)).toBe(action))
  it.each([
    'continue', 'ferme le navigateur', 'mets la vidéo en pause et cherche un devis', 'lis la page Wikipédia',
    'lis la vidéo de Dora', 'pourquoi la vidéo est en pause ?', 'arrête le serveur', 'coupe le navigateur',
  ])('« %s » part à SAM', (texte) => expect(commandeMedia(texte)).toBeNull())
})

describe('lecteur YouTube du chat', () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })
  const ouvrir = async () => {
    vi.spyOn(app, 'YoutubeUrl').mockResolvedValue({ valeur: 'http://localhost:4321/youtube/dQw4w9WgXcQ' } as never)
    vi.stubGlobal('IntersectionObserver', undefined)
    render(<CarteYoutube info={{ id: 'dQw4w9WgXcQ', titre: 'Dora', lire: true } as never} autoLire />)
    await waitFor(() => expect(document.querySelector('iframe')).toBeTruthy())
    return document.querySelector('iframe') as HTMLIFrameElement
  }
  const annoncer = (cadre: HTMLIFrameElement, etat: number) =>
    act(() => void window.dispatchEvent(new MessageEvent('message', {
      data: { marexgenYoutube: etat }, origin: 'http://localhost:4321', source: cadre.contentWindow,
    })))
  it('aucun lecteur : la phrase part à SAM', () => expect(piloterMedia('pause')).toBeNull())
  it('pause confirmée : la carte reste, la reprise marche', async () => {
    const cadre = await ouvrir()
    const poster = vi.spyOn(cadre.contentWindow!, 'postMessage').mockImplementation(() => undefined)
    annoncer(cadre, 1)
    expect(piloterMedia('pause')).toBe('Lecture en pause.')
    expect(poster).toHaveBeenCalledWith({ marexgenCommande: 'pause' }, 'http://localhost:4321')
    annoncer(cadre, 2)
    await act(async () => { await new Promise((r) => setTimeout(r, 1400)) })
    expect(document.querySelector('iframe')).toBeTruthy()
    expect(piloterMedia('lecture')).toBe('Lecture reprise.')
  })
  it('YouTube muet : la vidéo est coupée quand même', async () => {
    const cadre = await ouvrir()
    vi.spyOn(cadre.contentWindow!, 'postMessage').mockImplementation(() => undefined)
    act(() => void piloterMedia('pause'))
    await waitFor(() => expect(document.querySelector('iframe')).toBeNull(), { timeout: 2500 })
  })
})

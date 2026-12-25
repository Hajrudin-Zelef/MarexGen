import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import Apercu from './components/Apercu'
import CarteYoutube from './components/CarteYoutube'
import LecteurMedia from './components/LecteurMedia'
import { carteFichierDe, carteYoutubeDe } from './pieces'
import { app } from './wails'

vi.mock('./wails', () => ({
  app: {
    ApercuFichier: vi.fn(),
    TelechargerFichier: vi.fn(),
    LireDansVlc: vi.fn(),
    MediaUrl: vi.fn(),
    YoutubeUrl: vi.fn(),
    OuvrirLien: vi.fn(),
  },
  souscrire: vi.fn(),
}))

const URL_MEDIA = 'http://127.0.0.1:4321/media/jeton123'
const URL_YT = 'http://localhost:4321/youtube/dQw4w9WgXcQ'
let playMock: ReturnType<typeof vi.spyOn>
let pauseMock: ReturnType<typeof vi.spyOn>

beforeEach(() => {
  vi.mocked(app.MediaUrl).mockReset().mockResolvedValue({ valeur: URL_MEDIA })
  vi.mocked(app.YoutubeUrl).mockReset().mockResolvedValue({ valeur: URL_YT })
  vi.mocked(app.LireDansVlc).mockReset().mockResolvedValue({ valeur: 'C:\\film.mkv' })
  vi.mocked(app.TelechargerFichier).mockReset().mockResolvedValue({ valeur: 'C:\\copie.mkv' })
  vi.mocked(app.OuvrirLien).mockReset().mockResolvedValue(undefined)
  vi.mocked(app.ApercuFichier).mockReset()
  playMock = vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(() => Promise.resolve())
  pauseMock = vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined)
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('lot 14k : lecteur média dans le chat', () => {
  it('vidéo : contrôles natifs, preload metadata, boutons VLC / Ouvrir avec / Télécharger', async () => {
    const fichier = { id: 'f1', nom: 'film.mkv', taille: 1234, chemin: 'C:\\film.mkv' }
    render(<LecteurMedia fichier={fichier} vlcDispo surOuvrirAvec={vi.fn()} surAfficherDossier={vi.fn()} />)
    const video = await waitFor(() => {
      const v = document.querySelector('video.lecteur-video-element') as HTMLVideoElement | null
      expect(v).toBeTruthy()
      return v as HTMLVideoElement
    })
    expect(video.getAttribute('src')).toBe(URL_MEDIA)
    expect(video.getAttribute('preload')).toBe('metadata')
    expect(video.controls).toBe(true)
    fireEvent.click(await screen.findByRole('button', { name: 'Lire dans VLC' }))
    await waitFor(() => expect(app.LireDansVlc).toHaveBeenCalledWith('f1'))
    fireEvent.click(screen.getByRole('button', { name: 'Télécharger' }))
    await waitFor(() => expect(app.TelechargerFichier).toHaveBeenCalledWith('f1'))
  })

  it('audio : carte basse (nom, lecture/pause, position, durée, volume) et un seul média à la fois', async () => {
    const f1 = { id: 'a1', nom: 'musique.mp3', taille: 100, chemin: 'C:\\musique.mp3' }
    const f2 = { id: 'a2', nom: 'autre.mp3', taille: 100, chemin: 'C:\\autre.mp3' }
    render(
      <>
        <LecteurMedia fichier={f1} vlcDispo />
        <LecteurMedia fichier={f2} vlcDispo />
      </>,
    )
    expect(await screen.findAllByText('musique.mp3')).toBeTruthy()
    const boutons = await screen.findAllByRole('button', { name: 'Lecture' })
    expect(boutons.length).toBe(2)
    expect(screen.getAllByLabelText('Position').length).toBe(2)
    expect(screen.getAllByLabelText('Volume').length).toBe(2)
    // Lancer le second met le premier en pause.
    const audios = document.querySelectorAll('audio')
    expect(audios.length).toBe(2)
    fireEvent.play(audios[0]!)
    fireEvent.play(audios[1]!)
    expect(pauseMock).toHaveBeenCalled()
    expect(pauseMock.mock.contexts).toContain(audios[0])
  })

  it('erreur de format → « Ce format ne se lit pas ici » et Lire dans VLC', async () => {
    const fichier = { id: 'f1', nom: 'film.mov', taille: 10, chemin: 'C:\\film.mov' }
    render(<LecteurMedia fichier={fichier} vlcDispo />)
    const video = await waitFor(() => {
      const v = document.querySelector('video')
      expect(v).toBeTruthy()
      return v as HTMLVideoElement
    })
    fireEvent.error(video)
    expect(await screen.findByText('Ce format ne se lit pas ici')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Lire dans VLC' }))
    await waitFor(() => expect(app.LireDansVlc).toHaveBeenCalledWith('f1'))
  })

  it('image de 0 pixel sur une vidéo → même repli', async () => {
    const fichier = { id: 'f1', nom: 'film.mkv', taille: 10, chemin: 'C:\\film.mkv' }
    render(<LecteurMedia fichier={fichier} vlcDispo />)
    const video = await waitFor(() => {
      const v = document.querySelector('video')
      expect(v).toBeTruthy()
      return v as HTMLVideoElement
    })
    Object.defineProperty(video, 'videoWidth', { value: 0, configurable: true })
    fireEvent.loadedMetadata(video)
    expect(await screen.findByText('Ce format ne se lit pas ici')).toBeTruthy()
  })

  it('avi/wmv/wma : directement la carte « Lire dans VLC », sans balise média', async () => {
    const fichier = { id: 'f1', nom: 'film.avi', taille: 10, chemin: 'C:\\film.avi' }
    render(<LecteurMedia fichier={fichier} vlcDispo />)
    expect(screen.getByRole('button', { name: 'Lire dans VLC' })).toBeTruthy()
    expect(document.querySelector('video')).toBeNull()
    expect(app.MediaUrl).not.toHaveBeenCalled()
  })

  it('bouton Lire dans VLC absent si VLC manque', async () => {
    const fichier = { id: 'f1', nom: 'film.mp4', taille: 10, chemin: 'C:\\film.mp4' }
    render(<LecteurMedia fichier={fichier} vlcDispo={false} />)
    await waitFor(() => expect(document.querySelector('video')).toBeTruthy())
    expect(screen.queryByRole('button', { name: 'Lire dans VLC' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Ouvrir avec' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Télécharger' })).toBeTruthy()
  })

  it('lecture automatique seulement avec lire:true et tour fini', async () => {
    const f = { id: 'f1', nom: 'film.mp4', taille: 10, chemin: 'C:\\film.mp4' }
    const { unmount } = render(<LecteurMedia fichier={f} lire autoLire={false} />)
    await waitFor(() => expect(document.querySelector('video')?.getAttribute('src')).toBe(URL_MEDIA))
    expect(playMock).not.toHaveBeenCalled()
    unmount()
    playMock.mockClear()
    render(<LecteurMedia fichier={f} lire autoLire />)
    await waitFor(() => expect(playMock).toHaveBeenCalled())
  })
})

describe('lot 14k : carte YouTube', () => {
  it('id invalide ignoré, jamais d’adresse libre', () => {
    for (const mauvais of [
      '{"type":"youtube","id":"court","titre":"x"}',
      '{"type":"youtube","id":"abcdefghijk!","titre":"x"}',
      '{"type":"youtube","id":"https://youtu.be/dQw4w9WgXcQ"}',
      '{"type":"youtube","titre":"sans id"}',
    ]) {
      expect(carteYoutubeDe(mauvais)).toBeNull()
    }
    expect(carteYoutubeDe('{"type":"youtube","id":"dQw4w9WgXcQ","titre":"Vidéo","lire":true}'))
      .toEqual({ id: 'dQw4w9WgXcQ', titre: 'Vidéo', lire: true })
  })

  it('session rouverte : image grise + Lire, iframe créée au clic seulement', async () => {
    const info = { id: 'dQw4w9WgXcQ', titre: 'Ma vidéo', lire: true }
    render(<CarteYoutube info={info} autoLire={false} />)
    expect(await screen.findByRole('button', { name: 'Lire' })).toBeTruthy()
    expect(document.querySelector('iframe')).toBeNull()
    expect(app.YoutubeUrl).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Ouvrir sur YouTube' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Lire' }))
    await waitFor(() => expect(app.YoutubeUrl).toHaveBeenCalledWith('dQw4w9WgXcQ', expect.any(String)))
    const iframe = await waitFor(() => {
      const f = document.querySelector('iframe.youtube-iframe') as HTMLIFrameElement | null
      expect(f).toBeTruthy()
      return f as HTMLIFrameElement
    })
    expect(iframe.getAttribute('src')).toBe(URL_YT)
    expect(iframe.getAttribute('allow')).toContain('autoplay')
    expect(iframe.getAttribute('allow')).toContain('fullscreen')
    expect(iframe.getAttribute('allow')).toContain('encrypted-media')
    expect(iframe.getAttribute('allow')).toContain('picture-in-picture')
    expect(iframe.getAttribute('referrerpolicy')).toBe('strict-origin-when-cross-origin')
    fireEvent.click(screen.getByRole('button', { name: 'Ouvrir sur YouTube' }))
    expect(app.OuvrirLien).toHaveBeenCalledWith('https://www.youtube.com/watch?v=dQw4w9WgXcQ')
  })

  it('lecture auto après tour seulement si lire:true', async () => {
    const { unmount } = render(
      <CarteYoutube info={{ id: 'dQw4w9WgXcQ', titre: 'x', lire: false }} autoLire />,
    )
    await waitFor(() => expect(app.YoutubeUrl).not.toHaveBeenCalled())
    unmount()
    render(<CarteYoutube info={{ id: 'dQw4w9WgXcQ', titre: 'x', lire: true }} autoLire />)
    await waitFor(() => expect(app.YoutubeUrl).toHaveBeenCalledWith('dQw4w9WgXcQ', expect.any(String)))
    await waitFor(() => expect(document.querySelector('iframe.youtube-iframe')).toBeTruthy())
  })
})

describe('lot 14k : divers', () => {
  it('carte fichier lit le champ lire', () => {
    expect(carteFichierDe('{"type":"fichier","chemin":"C:\\\\film.mp4","lire":true}')).toEqual({
      chemin: 'C:\\film.mp4', nom: 'film.mp4', lire: true,
    })
    expect(carteFichierDe('{"type":"fichier","chemin":"C:\\\\rapport.pdf"}')?.lire).toBe(false)
  })


  it('aperçu média : même lecteur, même au-delà de 6 Mo (pas de « Trop grand »)', async () => {
    vi.mocked(app.ApercuFichier).mockResolvedValue({ id: 'v1', nom: 'film.mkv', taille: 7_000_000, type: 'autre', tropGrand: true })
    render(
      <Apercu
        fichier={{ id: 'v1', nom: 'film.mkv', taille: 7_000_000 }}
        surFermer={vi.fn()}
        surOuvrirAvec={vi.fn()}
        surAfficherDossier={vi.fn()}
        vlcDispo
      />,
    )
    const video = await waitFor(() => {
      const v = document.querySelector('video.lecteur-video-element')
      expect(v).toBeTruthy()
      return v as HTMLVideoElement
    })
    expect(video.getAttribute('src')).toBe(URL_MEDIA)
    expect(document.body.textContent).not.toContain('Trop grand')
    expect(screen.getByRole('button', { name: 'Lire dans VLC' })).toBeTruthy()
  })

  it('aperçu PDF : plus de « Lecteur PDF indisponible ? », garde Ouvrir avec', async () => {
    vi.mocked(app.ApercuFichier).mockResolvedValue({ id: 'p1', nom: 'doc.pdf', taille: 10, type: 'pdf' })
    render(
      <Apercu
        fichier={{ id: 'p1', nom: 'doc.pdf', taille: 10 }}
        surFermer={vi.fn()}
        surOuvrirAvec={vi.fn()}
        surAfficherDossier={vi.fn()}
        vlcDispo
      />,
    )
    expect(await screen.findByRole('button', { name: 'Ouvrir avec' })).toBeTruthy()
    expect(document.body.textContent).not.toContain('Lecteur PDF indisponible')
    expect(document.querySelector('iframe.apercu-pdf')).toBeTruthy()
  })
})

describe('lot 14k-bis : fermer le lecteur, contenu interdit', () => {
  it('Fermer retire la vidéo, Afficher la remet sans la relancer', async () => {
    const fichier = { id: 'f1', nom: 'film.mp4', taille: 10, chemin: 'C:\\film.mp4' }
    render(<LecteurMedia fichier={fichier} lire autoLire vlcDispo />)
    await waitFor(() => expect(document.querySelector('video')).toBeTruthy())
    expect(playMock).toHaveBeenCalledTimes(1)
    pauseMock.mockClear()
    fireEvent.click(screen.getByRole('button', { name: 'Fermer' }))
    expect(document.querySelector('video')).toBeNull()
    expect(pauseMock).toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Afficher' }))
    expect(document.querySelector('video')).toBeTruthy()
    expect(playMock).toHaveBeenCalledTimes(1)
  })

  it('YouTube : Fermer retire le cadre', async () => {
    render(<CarteYoutube info={{ id: 'dQw4w9WgXcQ', titre: 'Clip', lire: false }} />)
    fireEvent.click(screen.getByRole('button', { name: 'Lire' }))
    await waitFor(() => expect(document.querySelector('iframe')).toBeTruthy())
    fireEvent.click(screen.getByRole('button', { name: 'Fermer' }))
    expect(document.querySelector('iframe')).toBeNull()
    expect(screen.getByRole('button', { name: 'Afficher' })).toBeTruthy()
  })

  it('contenu interdit : message seul, aucun bouton ni balise vidéo', async () => {
    vi.mocked(app.MediaUrl).mockResolvedValue({ erreur: 'Contenu interdit : lecture refusée' })
    const fichier = { id: 'f1', nom: 'a.mp4', taille: 10, chemin: 'C:\\a.mp4' }
    render(<LecteurMedia fichier={fichier} vlcDispo />)
    expect(await screen.findByText('Contenu interdit : lecture refusée')).toBeTruthy()
    expect(document.querySelector('video')).toBeNull()
    expect(screen.queryAllByRole('button')).toHaveLength(0)
  })
})

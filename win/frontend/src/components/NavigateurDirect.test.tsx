// Lot 14d : écran direct page.py — flux WebSocket binaire, accusé immédiat,
// une seule image en attente (la plus récente), repli sans service.
import { Profiler } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import NavigateurDirect, { type DirectEtat } from './NavigateurDirect'

class FauxWebSocket {
  static instances: FauxWebSocket[] = []
  static OPEN = 1
  readyState = 1
  binaryType = ''
  onopen: (() => void) | null = null
  onmessage: ((e: { data: unknown }) => void) | null = null
  onclose: (() => void) | null = null
  onerror: (() => void) | null = null
  send = vi.fn()
  close = vi.fn(() => { this.readyState = 3 })
  url: string
  constructor(url: string) {
    this.url = url
    FauxWebSocket.instances.push(this)
  }
  recevoir(frame: ArrayBuffer) {
    this.onmessage?.({ data: frame })
  }
  recevoirTexte(data: unknown) {
    this.onmessage?.({ data: typeof data === 'string' ? data : JSON.stringify(data) })
  }
}

const frame = (taille: number) => new Uint8Array(taille).fill(0xff).buffer
const directActif: DirectEtat = { etat: 'actif', titre: 'Page', domaine: 'sam.test', image: '' }
const infosService = async () => ({ url: 'ws://127.0.0.1:51234/ecran', jeton: 'jeton/secret' })

let dessiner: ReturnType<typeof vi.fn>
let decoder: ReturnType<typeof vi.fn>

beforeEach(() => {
  FauxWebSocket.instances = []
  vi.stubGlobal('WebSocket', FauxWebSocket)
  vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => {
    cb(0)
    return 1
  })
  vi.stubGlobal('cancelAnimationFrame', vi.fn())
  dessiner = vi.fn()
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
    drawImage: dessiner,
  } as unknown as CanvasRenderingContext2D)
  decoder = vi.fn(async (blob: Blob) => ({ width: 800, height: 600, close: vi.fn(), taille: blob.size }))
  vi.stubGlobal('createImageBitmap', decoder)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.useRealTimers()
})

describe('NavigateurDirect — flux page.py (lot 14d)', () => {
  it('démarre le flux dès le bloc visible, sans attendre une image (tour court)', async () => {
    const { container } = render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!
    expect(ws.url).toBe('ws://127.0.0.1:51234/ecran?jeton=jeton%2Fsecret')
    expect(ws.binaryType).toBe('arraybuffer')

    act(() => ws.recevoir(frame(120)))
    await waitFor(() => expect(dessiner).toHaveBeenCalled())
    const canvas = container.querySelector('canvas.direct-canvas') as HTMLCanvasElement
    expect(canvas.style.display).not.toBe('none')
    expect(canvas.width).toBe(800)
    // Aucun base64 dans le chemin flux : pas d'<img>, pas de data URL.
    expect(container.querySelector('img')).toBeNull()
    expect(container.innerHTML).not.toContain('data:')
  })

  it('accuse réception (1 octet) dès l’arrivée, avant le décodage', async () => {
    let resoudre: ((b: unknown) => void) | null = null
    decoder.mockImplementation(() => new Promise((r) => (resoudre = r)))
    render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!

    act(() => ws.recevoir(frame(50)))
    // Décodage encore en cours, mais l'accusé est déjà parti.
    expect(ws.send).toHaveBeenCalledTimes(1)
    const accuse = ws.send.mock.calls[0]![0] as Uint8Array
    expect(accuse).toBeInstanceOf(Uint8Array)
    expect(accuse).toHaveLength(1)
    expect(dessiner).not.toHaveBeenCalled()

    await act(async () => resoudre?.({ width: 10, height: 10, close: vi.fn() }))
    await waitFor(() => expect(dessiner).toHaveBeenCalled())
  })

  it('une seule image en attente : la plus récente écrase les autres', async () => {
    const resolvers: Array<(b: unknown) => void> = []
    const tailles: number[] = []
    decoder.mockImplementation((blob: Blob) => {
      tailles.push(blob.size)
      return new Promise((r) => resolvers.push(r))
    })
    render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!

    act(() => {
      ws.recevoir(frame(10)) // décodage démarre
      ws.recevoir(frame(20)) // en attente…
      ws.recevoir(frame(30)) // …écrasée par celle-ci
    })
    expect(ws.send).toHaveBeenCalledTimes(3) // un accusé par frame
    expect(tailles).toEqual([10])

    await act(async () => resolvers[0]!({ width: 10, height: 10, close: vi.fn() }))
    // La frame de 20 n'est jamais décodée : seule la plus récente (30) suit.
    await waitFor(() => expect(tailles).toEqual([10, 30]))
    await act(async () => resolvers[1]!({ width: 10, height: 10, close: vi.fn() }))
  })

  it('repli sans service : comportement actuel inchangé (image data URL)', async () => {
    const direct = { ...directActif, image: 'data:image/jpeg;base64,AAAA' }
    const { container } = render(
      <NavigateurDirect direct={direct} infosEcranPage={async () => ({ url: '', jeton: '' })} />,
    )
    await act(async () => undefined)
    expect(FauxWebSocket.instances).toHaveLength(0)
    const img = container.querySelector('img.direct-image') as HTMLImageElement
    expect(img).not.toBeNull()
    expect(img.src).toContain('data:image/jpeg;base64,AAAA')
  })

  it('source browse : aucun flux page, image browse affichée (SAM a basculé)', async () => {
    const direct = {
      ...directActif,
      image: 'data:image/jpeg;base64,BBBB',
      source: 'browse' as const,
    }
    const { container } = render(
      <NavigateurDirect direct={direct} infosEcranPage={infosService} />,
    )
    await act(async () => undefined)
    expect(FauxWebSocket.instances).toHaveLength(0)
    const img = container.querySelector('img.direct-image') as HTMLImageElement
    expect(img).not.toBeNull()
    expect(img.src).toContain('data:image/jpeg;base64,BBBB')
  })

  it('compact fermé et pause : aucun flux ; agrandi : le flux démarre', async () => {
    const { rerender } = render(
      <NavigateurDirect direct={directActif} compact infosEcranPage={infosService} />,
    )
    await act(async () => undefined)
    expect(FauxWebSocket.instances).toHaveLength(0)

    fireEvent.click(screen.getByRole('button', { name: /En direct/ }))
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))

    rerender(
      <NavigateurDirect
        direct={{ etat: 'pause', titre: '', domaine: '', image: '' }}
        infosEcranPage={infosService}
      />,
    )
    expect(FauxWebSocket.instances[0]!.close).toHaveBeenCalled()
  })

  it('reconnexion bornée après coupure du flux', async () => {
    vi.useFakeTimers()
    render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await act(async () => undefined)
    expect(FauxWebSocket.instances).toHaveLength(1)

    for (let i = 0; i < 8; i++) {
      const ws = FauxWebSocket.instances[FauxWebSocket.instances.length - 1]!
      act(() => ws.onclose?.())
      await act(async () => {
        vi.advanceTimersByTime(5000)
      })
      await act(async () => undefined)
    }
    // 1 connexion initiale + 5 reconnexions maximum, puis on arrête.
    expect(FauxWebSocket.instances.length).toBeLessThanOrEqual(6)
  })

  it('cercle dessiné par l’appli au clic sur l’écran', async () => {
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({
      left: 0, top: 0, width: 200, height: 100, right: 200, bottom: 100, x: 0, y: 0,
      toJSON: () => ({}),
    } as DOMRect)
    const { container } = render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const cadre = container.querySelector('.direct-image-cadre') as HTMLElement
    fireEvent.click(cadre, { clientX: 50, clientY: 25 })
    const cercle = container.querySelector('.direct-cercle-clic') as HTMLElement
    expect(cercle).not.toBeNull()
    expect(cercle.style.left).toBe('25%')
    expect(cercle.style.top).toBe('25%')
  })
})

describe('NavigateurDirect — qualité automatique et robustesse (lot 14d v2)', () => {
  it('changement de palier : le canvas suit la taille des frames', async () => {
    const tailles = [
      { width: 854, height: 480 },
      { width: 1280, height: 720 },
      { width: 640, height: 360 },
    ]
    let i = 0
    decoder.mockImplementation(async () => ({ ...tailles[i++], close: vi.fn() }))
    const { container } = render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!
    const canvas = container.querySelector('canvas.direct-canvas') as HTMLCanvasElement
    for (const t of tailles) {
      act(() => ws.recevoir(frame(100)))
      await waitFor(() => expect(canvas.width).toBe(t.width))
      expect(canvas.height).toBe(t.height)
    }
    expect(dessiner).toHaveBeenCalledTimes(3)
  })

  it('image en retard jetée : jamais affichée périmée', async () => {
    let maintenant = 1000
    vi.spyOn(performance, 'now').mockImplementation(() => maintenant)
    const resolvers: Array<(b: unknown) => void> = []
    const decodees: number[] = []
    decoder.mockImplementation((blob: Blob) => {
      decodees.push(blob.size)
      return new Promise((r) => resolvers.push(r))
    })
    render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!
    act(() => {
      ws.recevoir(frame(10)) // décodage en cours
      ws.recevoir(frame(20)) // en attente à t=1000
    })
    maintenant = 2000 // 1 s plus tard : la frame en attente est périmée
    await act(async () => resolvers[0]!({ width: 10, height: 10, close: vi.fn() }))
    expect(decodees).toEqual([10]) // la 20 n'est jamais décodée
    act(() => ws.recevoir(frame(30)))
    await waitFor(() => expect(decodees).toEqual([10, 30]))
    await act(async () => resolvers[1]!({ width: 10, height: 10, close: vi.fn() }))
  })

  it('signale fps/retard/jetées au service par contrôle texte borné', async () => {
    vi.useFakeTimers()
    render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await act(async () => undefined)
    const ws = FauxWebSocket.instances[0]!
    act(() => ws.onopen?.())
    for (let i = 0; i < 10; i++) act(() => ws.recevoir(frame(50)))
    await act(async () => undefined)
    const textes = () =>
      ws.send.mock.calls.map((c) => c[0]).filter((d): d is string => typeof d === 'string')
    expect(textes()).toHaveLength(0) // rien avant la fenêtre de mesure
    await act(async () => {
      vi.advanceTimersByTime(2000)
    })
    expect(textes()).toHaveLength(1)
    const stats = JSON.parse(textes()[0]!)
    expect(stats.type).toBe('stats')
    expect(stats.fps).toBeGreaterThan(0)
    expect(typeof stats.retard_ms).toBe('number')
    expect(typeof stats.jetees).toBe('number')
    expect(stats.palier_max).toBeNull()
  })

  it('flux lent : « Chargement… » sur la dernière image, pas de noir', async () => {
    vi.useFakeTimers()
    let maintenant = 0
    vi.spyOn(performance, 'now').mockImplementation(() => maintenant)
    const { container } = render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await act(async () => undefined)
    const ws = FauxWebSocket.instances[0]!
    act(() => ws.recevoir(frame(50)))
    await vi.waitFor(() => expect(dessiner).toHaveBeenCalled())
    expect(container.querySelector('.direct-lent')).toBeNull()
    // Page immobile, déjà chargée : aucune fausse mention « Chargement… ».
    maintenant = 3000
    await act(async () => {
      vi.advanceTimersByTime(3000)
    })
    expect(container.querySelector('.direct-lent')).toBeNull()
    act(() => ws.recevoirTexte({ type: 'etat', chargement: true }))
    maintenant = 6000 // chargement annoncé, silence du flux
    await act(async () => {
      vi.advanceTimersByTime(3000)
    })
    const lent = container.querySelector('.direct-lent')
    expect(lent?.textContent).toContain('Chargement')
    const canvas = container.querySelector('canvas.direct-canvas') as HTMLCanvasElement
    expect(canvas.style.display).not.toBe('none') // dernière image toujours là
    act(() => ws.recevoirTexte({ type: 'etat', chargement: false }))
    expect(container.querySelector('.direct-lent')).toBeNull()
  })

  it('bloc hors écran : flux arrêté, repris au retour', async () => {
    let rappel: ((e: Array<{ isIntersecting: boolean }>) => void) | null = null
    class FauxObservateur {
      constructor(cb: typeof rappel) { rappel = cb }
      observe() {}
      disconnect() {}
    }
    vi.stubGlobal('IntersectionObserver', FauxObservateur)
    render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    act(() => rappel?.([{ isIntersecting: false }]))
    expect(FauxWebSocket.instances[0]!.close).toHaveBeenCalled()
    act(() => rappel?.([{ isIntersecting: true }]))
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(2))
  })

  it('fenêtre cachée : flux arrêté', async () => {
    render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    Object.defineProperty(document, 'hidden', { value: true, configurable: true })
    act(() => document.dispatchEvent(new Event('visibilitychange')))
    expect(FauxWebSocket.instances[0]!.close).toHaveBeenCalled()
    Object.defineProperty(document, 'hidden', { value: false, configurable: true })
    act(() => document.dispatchEvent(new Event('visibilitychange')))
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(2))
  })

  it('sur batterie : palier_max réduit signalé au service', async () => {
    Object.defineProperty(navigator, 'getBattery', {
      value: async () => ({ charging: false, level: 0.5, addEventListener: vi.fn(), removeEventListener: vi.fn() }),
      configurable: true,
    })
    render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!
    act(() => ws.onopen?.())
    const controles = ws.send.mock.calls
      .map((c) => c[0])
      .filter((d): d is string => typeof d === 'string')
      .map((d) => JSON.parse(d))
    expect(controles).toContainEqual({ type: 'controle', palier_max: '854x480' })
    // @ts-expect-error nettoyage du double
    delete navigator.getBattery
  })

  it('cercle bien placé quelle que soit la taille affichée de l’image', async () => {
    // Conteneur 200x100, image 100x50 centrée (décalée de 50,25).
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
      const image = this.tagName === 'CANVAS' || this.tagName === 'IMG'
      const r = image
        ? { left: 50, top: 25, width: 100, height: 50 }
        : { left: 0, top: 0, width: 200, height: 100 }
      return { ...r, right: r.left + r.width, bottom: r.top + r.height, x: r.left, y: r.top, toJSON: () => ({}) } as DOMRect
    })
    const { container } = render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const cadre = container.querySelector('.direct-image-cadre') as HTMLElement
    // Coin haut-gauche de l'image affichée → 25 % / 25 % du conteneur.
    fireEvent.click(cadre, { clientX: 50, clientY: 25 })
    let cercle = container.querySelector('.direct-cercle-clic') as HTMLElement
    expect(cercle.style.left).toBe('25%')
    expect(cercle.style.top).toBe('25%')
    // Centre de l'image → centre du conteneur.
    fireEvent.click(cadre, { clientX: 100, clientY: 50 })
    cercle = container.querySelector('.direct-cercle-clic') as HTMLElement
    expect(cercle.style.left).toBe('50%')
    expect(cercle.style.top).toBe('50%')
  })
})

describe('NavigateurDirect — voir SAM naviguer (lot 14d-bis)', () => {
  // Horloge et requestAnimationFrame contrôlés : on avance image par image.
  let maintenant = 1000
  let fileRaf = new Map<number, FrameRequestCallback>()
  let prochainRaf = 0

  const installerHorloge = () => {
    maintenant = 1000
    fileRaf = new Map()
    prochainRaf = 0
    vi.spyOn(performance, 'now').mockImplementation(() => maintenant)
    vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => {
      prochainRaf += 1
      fileRaf.set(prochainRaf, cb)
      return prochainRaf
    })
    vi.stubGlobal('cancelAnimationFrame', (id: number) => fileRaf.delete(id))
  }
  const avancerA = (t: number) => {
    maintenant = t
    act(() => {
      const rappels = [...fileRaf.values()]
      fileRaf.clear()
      for (const cb of rappels) cb(t)
    })
  }
  // Cadre 400x300, image réelle 300x200 décalée de (50,25) : bandes autour.
  const installerGeometrie = () => {
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (
      this: HTMLElement,
    ) {
      const cadre =
        this.classList.contains('direct-image-cadre') || this.classList.contains('direct-plein-zone')
      const image = this.tagName === 'CANVAS' || this.tagName === 'IMG'
      const r = cadre
        ? { left: 0, top: 0, width: 400, height: 300 }
        : image
          ? { left: 50, top: 25, width: 300, height: 200 }
          : { left: 0, top: 0, width: 0, height: 0 }
      return {
        ...r,
        right: r.left + r.width,
        bottom: r.top + r.height,
        x: r.left,
        y: r.top,
        toJSON: () => ({}),
      } as DOMRect
    })
  }
  const demarrerFlux = async (ws: FauxWebSocket) => {
    act(() => ws.recevoir(frame(80)))
    await act(async () => undefined) // décodage, puis dessin sous rAF
    avancerA(maintenant)
    await act(async () => undefined)
    expect(dessiner).toHaveBeenCalled()
  }
  const positionCurseur = (container: HTMLElement) => {
    const curseur = container.querySelector('.direct-curseur') as HTMLElement
    const m = /translate\(([-\d.]+)px, ([-\d.]+)px\)/.exec(curseur.style.transform)
    return { curseur, x: Number(m?.[1]), y: Number(m?.[2]) }
  }

  it('adresse écrite lettre par lettre en ~400 ms, texte pur, sans paramètres', async () => {
    installerHorloge()
    installerGeometrie()
    const { container } = render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!
    await demarrerFlux(ws)
    const barre = container.querySelector('.direct-adresse') as HTMLElement
    expect(barre.textContent).toContain('sam.test') // domaine connu avant le message
    const accusés = ws.send.mock.calls.length

    act(() =>
      ws.recevoirTexte({ type: 'adresse', url: 'exemple.test/<b>gras</b>?token=secret#frag' }),
    )
    // Message texte : aucun accusé d'1 octet (réservé aux frames).
    expect(ws.send.mock.calls.length).toBe(accusés)
    avancerA(1000)
    expect(barre.textContent).not.toContain('exemple')
    avancerA(1200) // moitié du temps : moitié des lettres
    expect(barre.textContent).toContain('exemple.test')
    expect(barre.textContent).not.toContain('gras')
    avancerA(1400)
    expect(barre.textContent).toContain('exemple.test/<b>gras</b>')
    // Texte pur : ni HTML interprété, ni lien, ni secret des paramètres.
    expect(barre.querySelector('b')).toBeNull()
    expect(barre.querySelector('a')).toBeNull()
    expect(barre.textContent).not.toContain('secret')
    expect(barre.textContent).not.toContain('token')

    // Format agrandi : la barre y est aussi, adresse complète affichée.
    fireEvent.click(screen.getByRole('button', { name: 'Agrandir' }))
    const barres = container.querySelectorAll('.direct-adresse')
    expect(barres).toHaveLength(2)
    expect(barres[1]!.textContent).toContain('exemple.test/<b>gras</b>')
  })

  it('format compact : barre présente, adresse suivie après ouverture', async () => {
    installerHorloge()
    installerGeometrie()
    const { container } = render(
      <NavigateurDirect direct={directActif} compact infosEcranPage={infosService} />,
    )
    await act(async () => undefined)
    const barreCompacte = container.querySelector('.direct-adresse-compacte') as HTMLElement
    expect(barreCompacte).not.toBeNull()
    expect(barreCompacte.textContent).toContain('sam.test')
    expect(FauxWebSocket.instances).toHaveLength(0)

    fireEvent.click(screen.getByRole('button', { name: /En direct/ }))
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!
    await demarrerFlux(ws)
    act(() => ws.recevoirTexte({ type: 'adresse', url: 'compact.test/page' }))
    avancerA(1400)
    const barrePleine = container.querySelector('.direct-adresse-pleine') as HTMLElement
    expect(barrePleine.textContent).toContain('compact.test/page')

    fireEvent.click(screen.getByRole('button', { name: 'Fermer' }))
    expect(
      (container.querySelector('.direct-adresse-compacte') as HTMLElement).textContent,
    ).toContain('compact.test/page')
  })

  it('curseur : easing, arc doux, calé sur l’image réelle, repart de la position actuelle', async () => {
    installerHorloge()
    installerGeometrie()
    const { container } = render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!
    await demarrerFlux(ws)
    expect(positionCurseur(container).curseur.style.visibility).toBe('hidden')

    // Du centre (200,125 px sur l'image) vers le bord droit de l'image.
    act(() => ws.recevoirTexte({ type: 'curseur', x: 1, y: 0.5, ms: 400 }))
    expect(positionCurseur(container).curseur.style.visibility).toBe('visible')
    avancerA(1000)
    expect(positionCurseur(container).x).toBeCloseTo(200, 1)
    expect(positionCurseur(container).y).toBeCloseTo(125, 1)
    avancerA(1100) // quart du temps : départ ralenti, loin du quart du trajet
    const quart = positionCurseur(container)
    expect(quart.x).toBeCloseTo(209.4, 0)
    expect(quart.x).toBeLessThan(237.5) // position linéaire au quart
    expect(quart.y).toBeLessThan(125) // arc doux au-dessus de la droite
    avancerA(1300) // trois quarts : arrivée ralentie, symétrique
    const troisQuarts = positionCurseur(container)
    expect(troisQuarts.x).toBeCloseTo(340.6, 0)

    // Nouveau point pendant le trajet : repart d'où il est, sans saut.
    act(() => ws.recevoirTexte({ type: 'curseur', x: 0, y: 0.5, ms: 400 }))
    avancerA(1300)
    expect(positionCurseur(container).x).toBeCloseTo(troisQuarts.x, 0)
    expect(positionCurseur(container).y).toBeCloseTo(troisQuarts.y, 0)
    avancerA(1500) // moitié du nouveau trajet
    expect(positionCurseur(container).x).toBeCloseTo(195.3, 0)
    avancerA(1700) // arrivée exacte au bord gauche de l'image (bande exclue)
    expect(positionCurseur(container).x).toBeCloseTo(50, 1)
    expect(positionCurseur(container).y).toBeCloseTo(125, 1)
    expect(fileRaf.size).toBe(0) // boucle arrêtée, rien ne tourne à vide
  })

  it('flux page : cercle au point reçu, plus de repli au centre', async () => {
    installerHorloge()
    installerGeometrie()
    const direct = { ...directActif, source: 'page' as const }
    const { container, rerender } = render(
      <NavigateurDirect direct={direct} infosEcranPage={infosService} />,
    )
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!
    await demarrerFlux(ws)

    // Changement de titre/domaine pendant le flux page : aucun cercle centre.
    rerender(
      <NavigateurDirect
        direct={{ ...direct, titre: 'Autre page', domaine: 'autre.test' }}
        infosEcranPage={infosService}
      />,
    )
    expect(container.querySelector('.direct-cercle-clic')).toBeNull()

    act(() => ws.recevoirTexte({ type: 'clic', x: 0.25, y: 0.75 }))
    const cercle = container.querySelector('.direct-cercle-clic') as HTMLElement
    expect(cercle).not.toBeNull()
    // Point image (0.25, 0.75) → cadre : (50+75)/400, (25+150)/300.
    expect(parseFloat(cercle.style.left)).toBeCloseTo(31.25, 1)
    expect(parseFloat(cercle.style.top)).toBeCloseTo(58.33, 1)
    const pos = positionCurseur(container)
    expect(pos.curseur.style.visibility).toBe('visible')
    expect(pos.x).toBeCloseTo(125, 1)
    expect(pos.y).toBeCloseTo(175, 1)
  })

  it('browse inchangé : aucun cercle automatique sur changement de page', async () => {
    installerGeometrie()
    const direct = {
      ...directActif,
      image: 'data:image/jpeg;base64,BBBB',
      source: 'browse' as const,
    }
    const { container, rerender } = render(
      <NavigateurDirect direct={direct} infosEcranPage={infosService} />,
    )
    await act(async () => undefined)
    expect(FauxWebSocket.instances).toHaveLength(0)
    rerender(
      <NavigateurDirect
        direct={{ ...direct, titre: 'Nouvelle page', domaine: 'nouveau.test' }}
        infosEcranPage={infosService}
      />,
    )
    expect(container.querySelector('.direct-cercle-clic')).toBeNull()
  })

  it('messages inconnus ou mal formés : ignorés sans erreur', async () => {
    installerHorloge()
    installerGeometrie()
    const { container } = render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!
    await demarrerFlux(ws)
    const accusés = ws.send.mock.calls.length

    const malFormes: unknown[] = [
      'pas du json',
      'null',
      '[]',
      '42',
      { type: 'inconnu', x: 0.5, y: 0.5 },
      { type: 'curseur', x: '0.5', y: 0.5, ms: 400 },
      { type: 'curseur', x: 1.5, y: 0.5, ms: 400 },
      { type: 'curseur', x: 0.5, y: -0.1, ms: 400 },
      { type: 'curseur', x: 0.5, y: 0.5, ms: '400' },
      { type: 'curseur', x: 0.5, y: 0.5 },
      { type: 'clic', x: 0.5 },
      { type: 'clic', x: null, y: 0.5 },
      { type: 'adresse', url: 42 },
      { type: 'adresse', url: '' },
      { type: 'adresse', url: '?token=secret' },
      {},
    ]
    for (const message of malFormes) {
      expect(() => act(() => ws.recevoirTexte(message))).not.toThrow()
    }
    avancerA(2000)
    expect(positionCurseur(container).curseur.style.visibility).toBe('hidden')
    expect(container.querySelector('.direct-cercle-clic')).toBeNull()
    expect(container.querySelector('.direct-adresse')!.textContent).toContain('sam.test')
    expect(container.textContent).not.toContain('secret')
    expect(ws.send.mock.calls.length).toBe(accusés)

    // Le flux continue : un message valide juste après fonctionne.
    act(() => ws.recevoirTexte({ type: 'curseur', x: 0.5, y: 0.5, ms: 0 }))
    expect(positionCurseur(container).curseur.style.visibility).toBe('visible')
  })

  it('prefers-reduced-motion : curseur et adresse posés directement', async () => {
    installerHorloge()
    installerGeometrie()
    vi.stubGlobal(
      'matchMedia',
      vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
    )
    const { container } = render(<NavigateurDirect direct={directActif} infosEcranPage={infosService} />)
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!
    await demarrerFlux(ws)

    act(() => {
      ws.recevoirTexte({ type: 'adresse', url: 'direct.test/page' })
      ws.recevoirTexte({ type: 'curseur', x: 0.25, y: 0.75, ms: 400 })
    })
    // Sans avancer l'horloge ni aucune image d'animation.
    expect(container.querySelector('.direct-adresse')!.textContent).toContain('direct.test/page')
    const pos = positionCurseur(container)
    expect(pos.curseur.style.visibility).toBe('visible')
    expect(pos.x).toBeCloseTo(125, 1)
    expect(pos.y).toBeCloseTo(175, 1)
    expect(fileRaf.size).toBe(0)
  })

  it('curseur caché quand le flux s’arrête (coupure, bascule browse)', async () => {
    installerHorloge()
    installerGeometrie()
    const { container, rerender } = render(
      <NavigateurDirect direct={directActif} infosEcranPage={infosService} />,
    )
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!
    await demarrerFlux(ws)
    act(() => ws.recevoirTexte({ type: 'curseur', x: 0.5, y: 0.5, ms: 400 }))
    avancerA(1400)
    expect(positionCurseur(container).curseur.style.visibility).toBe('visible')

    act(() => ws.onclose?.())
    expect(positionCurseur(container).curseur.style.visibility).toBe('hidden')

    act(() => ws.recevoirTexte({ type: 'curseur', x: 0.5, y: 0.5, ms: 0 }))
    expect(positionCurseur(container).curseur.style.visibility).toBe('visible')
    rerender(
      <NavigateurDirect
        direct={{ ...directActif, image: 'data:image/jpeg;base64,BBBB', source: 'browse' }}
        infosEcranPage={infosService}
      />,
    )
    expect(positionCurseur(container).curseur.style.visibility).toBe('hidden')
  })

  it('aucun rendu React par image pendant curseur + adresse', async () => {
    installerHorloge()
    installerGeometrie()
    let rendus = 0
    const { container } = render(
      <Profiler id="direct" onRender={() => (rendus += 1)}>
        <NavigateurDirect direct={directActif} infosEcranPage={infosService} />
      </Profiler>,
    )
    await waitFor(() => expect(FauxWebSocket.instances).toHaveLength(1))
    const ws = FauxWebSocket.instances[0]!
    await demarrerFlux(ws)
    rendus = 0

    act(() => {
      ws.recevoirTexte({ type: 'adresse', url: 'fluide.test/tres/long/chemin' })
      ws.recevoirTexte({ type: 'curseur', x: 0.9, y: 0.1, ms: 400 })
    })
    for (let t = 1040; t <= 1400; t += 40) avancerA(t) // 10 images
    expect(rendus).toBe(0)
    expect(container.querySelector('.direct-adresse')!.textContent).toContain(
      'fluide.test/tres/long/chemin',
    )
    const pos = positionCurseur(container)
    expect(pos.x).toBeCloseTo(50 + 0.9 * 300, 1)
    expect(pos.y).toBeCloseTo(25 + 0.1 * 200, 1)
  })
})

import { useEffetsMonPC, useEntree } from '../components/panneaux/monpc-effets'
import { useEffect, useRef, useLayoutEffect } from 'react'
import { CLE_ZOOM_TEXTE, bornerZoom, type ModeFenetre } from './outils'
import type { useTour } from './useTour'
import type { usePages } from './usePages'
import type { useEtats } from './useEtats'
import type { useActions } from './useActions'

export function useAffichage(p: ReturnType<typeof useTour> & ReturnType<typeof usePages> & ReturnType<typeof useEtats> & ReturnType<typeof useActions> & { modeFenetre: ModeFenetre }) {
  const { changerZoom, compact, enTour, enVitrine, etat, modeFenetre, pagePleine, panneau, pile, reculer,
  sectionParametres, setZoomMontre, setZoomTexte, zoneChatRef, zoom, zoomTexte } = p
  const retourVisible = !compact && pile.length > 0 && !enVitrine && (pagePleine || panneau === null)
  useEffect(() => {
    if (!retourVisible) return
    const touche = (e: KeyboardEvent) => {
      if (!e.altKey || e.key !== 'ArrowLeft' || e.defaultPrevented) return
      e.preventDefault()
      reculer()
    }
    const souris = (e: MouseEvent) => {
      if (e.button !== 3) return
      e.preventDefault()
      reculer()
    }
    window.addEventListener('keydown', touche)
    window.addEventListener('mouseup', souris)
    return () => {
      window.removeEventListener('keydown', touche)
      window.removeEventListener('mouseup', souris)
    }
  }, [retourVisible, reculer])
  const contenuChatRef = useRef<HTMLDivElement | null>(null)
  useEffetsMonPC(contenuChatRef, !pagePleine, enTour)

  // Barre mini : décidée par l'app Go (inactivite.go, faits Windows :
  // curseur sur la fenêtre, premier plan + saisie récente, tour en cours).
  // Les événements focus/blur/mouseleave de WebView2 ne suffisaient pas.

  // Zoom clavier/molette en compact : Ctrl + molette, Ctrl+0 = 100 %.
  useEffect(() => {
    if (modeFenetre !== 'compact') return
    const molette = (e: WheelEvent) => {
      if (!e.ctrlKey) return
      e.preventDefault()
      changerZoom(zoom + (e.deltaY < 0 ? 10 : -10))
    }
    const touche = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.key === '0') {
        e.preventDefault()
        changerZoom(100)
      }
    }
    window.addEventListener('wheel', molette, { passive: false })
    window.addEventListener('keydown', touche)
    return () => {
      window.removeEventListener('wheel', molette)
      window.removeEventListener('keydown', touche)
    }
  }, [modeFenetre, zoom, changerZoom])

  // Lot 19-39 : même geste dans le chat en grande fenêtre ; seul le texte de
  // la discussion change. Les autres pages gardent leur molette.
  useEffect(() => {
    if (modeFenetre !== 'complet' || panneau !== null) return
    const regler = (n: number) => {
      const z = bornerZoom(n)
      setZoomTexte(z)
      setZoomMontre((avant) => avant + 1)
      try {
        localStorage.setItem(CLE_ZOOM_TEXTE, String(z))
      } catch {
        /* stockage indisponible */
      }
    }
    const molette = (e: WheelEvent) => {
      if (!e.ctrlKey || e.deltaY === 0) return
      if (!(e.target instanceof Element) || !e.target.closest('.conversation')) return
      e.preventDefault()
      regler(zoomTexte + (e.deltaY < 0 ? 10 : -10))
    }
    const touche = (e: KeyboardEvent) => {
      if (!e.ctrlKey || e.key !== '0') return
      e.preventDefault()
      regler(100)
    }
    window.addEventListener('wheel', molette, { passive: false })
    window.addEventListener('keydown', touche)
    return () => {
      window.removeEventListener('wheel', molette)
      window.removeEventListener('keydown', touche)
    }
  }, [modeFenetre, panneau, zoomTexte])

  const vide = etat.blocs.length === 0
  // Lot 14f : barre centrée sur l'accueil puis en bas au premier message —
  // transition 200 ms (FLIP), coupée si l'utilisateur a demandé moins d'animations.
  // Changer de page, d'onglet ou de section : même entrée que Mon PC.
  useEntree(zoneChatRef, `${panneau ?? 'accueil'}|${panneau === 'parametres' ? sectionParametres : ''}`)
  const etaitVide = useRef(true)
  const rectBarre = useRef<DOMRect | null>(null)
  useLayoutEffect(() => {
    const zone = zoneChatRef.current?.querySelector('.barre-zone') as HTMLElement | null
    if (!zone) return
    if (etaitVide.current === vide) {
      if (vide) rectBarre.current = zone.getBoundingClientRect()
      return
    }
    const avant = rectBarre.current
    etaitVide.current = vide
    rectBarre.current = null
    if (!avant || typeof window.matchMedia !== 'function' ||
        window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const delta = avant.top - zone.getBoundingClientRect().top
    if (!delta || typeof zone.animate !== 'function') return
    zone.animate(
      [{ transform: `translateY(${delta}px)` }, { transform: 'translateY(0)' }],
      { duration: 200, easing: 'ease-out' },
    )
  }) // à chaque rendu : la position de départ suit la taille de la fenêtre

  return { contenuChatRef, etaitVide, rectBarre, retourVisible, vide }
}

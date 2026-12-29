// Effets de la page « Mon PC » qui ont besoin de JavaScript ; le reste est
// dans monpc-effets.css. Aucune dépendance. Un effet montre un travail réel
// ou un résultat réel, jamais un pourcentage inventé.
// Tout couper : document.documentElement.dataset.effets = 'non'.
import { useEffect, useLayoutEffect, useRef } from 'react'
import type { RefObject } from 'react'

const DOUX = 'cubic-bezier(.2,.8,.2,1)'
const REPOS_MS = 45_000

// Hors navigateur complet (tests), pas de matchMedia : aucun mouvement.
export function effetsCoupes(): boolean {
  return document.documentElement.dataset.effets === 'non' ||
    typeof window.matchMedia !== 'function' ||
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

function animer(element: Element, images: Keyframe[], duree: number): Animation | null {
  if (effetsCoupes() || typeof element.animate !== 'function') return null
  return element.animate(images, { duration: duree, easing: DOUX })
}

const CASCADE = [
  '.monpc-bandeau', '.monpc-pile > .monpc-carte', '.monpc-score', '.monpc-titre-ligne',
  '.monpc-sous-titre', '.monpc-outil', '.monpc-accordeon > details', '.monpc-conseil > .monpc-teinte',
  '.monpc-moities > *', '.monpc-suite', '.monpc-offre', 'tbody tr', '.monpc-semaine .monpc-teinte',
  '.monpc-mot', '.monpc-duo > *', '.monpc-accroche', '.monpc-reglages .monpc-carte', '.monpc-dalle',
  '.monpc-centre-sam > *',
].join(',')

// Rang de chaque bloc dans la cascade d'entrée, posé avant l'affichage.
export function useCascade(racine: RefObject<HTMLElement | null>, ecran: string) {
  useLayoutEffect(() => {
    racine.current?.querySelectorAll<HTMLElement>(CASCADE).forEach((bloc, i) => {
      bloc.style.setProperty('--mp-i', String(Math.min(i, 14)))
    })
  }, [racine, ecran])
}

// Même entrée en cascade que Mon PC pour toutes les autres pages, rejouée à
// chaque changement d'écran (`cle`) : les blocs montent, les titres glissent.
// Rien n'est remonté ni changé dans la page : saisies et position restent.
const ENTREE = [
  '.documents-liste > *', '.documents-cartes > li', '.doc-recents > li', '.doc-creer > div',
  '.documents-formulaire > *', '.documents-apercu', '.em-racine > *', '.signature-page > *', '.suivi > *',
  '.contenu-panneau > *', '.contenu-panneau > ul > li', '.agenda-corps > *', '.cal-filtres', '.cal-dispo > *',
  '.cal-cote > section', '.actu-entete', '.actu-collant', '.actu-article', '.actu-lecture-colonne > *',
  '.actu-blogs-groupe', '.parametres-contenu > *', '.parametres-contenu > section > *',
  '.robot-accueil', '.accueil-salutation', '.carte-raccourci', '.conversation', '.barre-zone', '.panneau-entete h2',
].join(',')

export function useEntree(racine: RefObject<HTMLElement | null>, cle: string, visible = true) {
  useLayoutEffect(() => {
    const page = racine.current
    if (!page || !visible || effetsCoupes()) return
    const haut = window.innerHeight
    const blocs = [...page.querySelectorAll<HTMLElement>(ENTREE)].filter((bloc) => {
      if (bloc.closest('.monpc-page, .tableur, [inert]') || bloc.querySelector(ENTREE)) return false
      const r = bloc.getBoundingClientRect()
      return r.height > 0 && r.top < haut && r.bottom > 0 // seulement ce qui se voit
    })
    blocs.forEach((bloc, i) => {
      const titre = /^H[1-3]$/.test(bloc.tagName)
      bloc.animate?.(
        [{ opacity: 0, transform: titre ? 'translateX(-10px)' : 'translateY(12px)' }, { opacity: 1, transform: 'none' }],
        { duration: 480, delay: Math.min(i, 14) * 38, easing: DOUX, fill: 'backwards' },
      )
    })
    // Le Tableur mesure sa grille : un fondu seulement, sans le bouger.
    const tableur = page.querySelector<HTMLElement>('.doc-tableur:not([hidden])')
    if (tableur && !tableur.closest('[inert]')) tableur.animate?.([{ opacity: 0 }, { opacity: 1 }], 320)
  }, [racine, cle, visible])
}

// La vraie valeur est déjà dans la page : si l'animation ne tourne pas,
// rien n'est faux.
export function useCompteur(valeur: number): RefObject<HTMLSpanElement | null> {
  const ref = useRef<HTMLSpanElement | null>(null)
  const avant = useRef(0)
  useLayoutEffect(() => {
    const element = ref.current
    const de = avant.current
    avant.current = valeur
    if (!element) return
    if (de === valeur || effetsCoupes()) {
      element.textContent = String(valeur)
      return
    }
    const debut = performance.now()
    let image = 0
    const pas = (t: number) => {
      const p = Math.min(1, Math.max(0, t - debut) / 700)
      element.textContent = String(Math.round(de + (valeur - de) * (1 - (1 - p) ** 3)))
      if (p < 1) image = requestAnimationFrame(pas)
    }
    element.textContent = String(de)
    image = requestAnimationFrame(pas)
    return () => cancelAnimationFrame(image)
  }, [valeur])
  return ref
}

// L'arc part de sa valeur précédente (de zéro à l'arrivée sur l'écran).
export function useArc(pourcent: number): RefObject<SVGPathElement | null> {
  const ref = useRef<SVGPathElement | null>(null)
  const avant = useRef(0)
  useLayoutEffect(() => {
    const de = avant.current
    avant.current = pourcent
    if (!ref.current || de === pourcent) return
    animer(ref.current, [
      { strokeDasharray: `${de} 200` }, { strokeDasharray: `${pourcent} 200` },
    ], 900)
  }, [pourcent])
  return ref
}

// Le rond gris de la barre glisse de l'ancienne entrée à la nouvelle.
export function useGlissement(
  barre: RefObject<HTMLElement | null>, actif: string, fond = '.monpc-rail-rond',
) {
  const avant = useRef<number | null>(null)
  useLayoutEffect(() => {
    const rond = barre.current?.querySelector<HTMLElement>(fond)
    const haut = (rond?.parentElement as HTMLElement | null)?.offsetTop ?? null
    if (rond && haut !== null && avant.current !== null && avant.current !== haut) {
      animer(rond, [{ transform: `translateY(${avant.current - haut}px)` }, { transform: 'none' }], 320)
    }
    avant.current = haut
  }, [barre, actif, fond])
}

// Réparation vérifiée : quelques éclats autour du résultat, puis retirés.
export function eclats(racine: HTMLElement | null) {
  const cible = racine?.querySelector('.monpc-reussi .monpc-ico')
  const couche = racine?.querySelector('.monpc-ondes')
  if (!cible || !couche || effetsCoupes()) return
  const r = cible.getBoundingClientRect()
  const c = couche.getBoundingClientRect()
  for (let i = 0; i < 12; i++) {
    const b = document.createElement('b')
    const angle = (i * Math.PI) / 6
    const d = 34 + (i % 3) * 14
    b.style.left = `${r.left - c.left + r.width / 2}px`
    b.style.top = `${r.top - c.top + r.height / 2}px`
    couche.append(b)
    const animation = animer(b, [
      { opacity: 1, transform: 'scale(1)' },
      { opacity: 0, transform: `translate(${Math.cos(angle) * d}px,${Math.sin(angle) * d}px) rotate(160deg) scale(.4)` },
    ], 750)
    if (animation) animation.onfinish = () => b.remove()
    else b.remove()
  }
}

// Lumière du pointeur, onde au clic, et arrêt de tout mouvement quand la
// page est masquée, la fenêtre cachée ou l'utilisateur absent.
export function useEffetsMonPC(
  racine: RefObject<HTMLElement | null>, visible: boolean, occupe: boolean,
) {
  const occupeRef = useRef(occupe)
  useEffect(() => {
    occupeRef.current = occupe
    // Un travail qui commence se voit, même après un long moment sans geste.
    if (occupe && visible && !document.hidden) racine.current?.classList.remove('monpc-pause')
  }, [racine, occupe, visible])

  useEffect(() => {
    const page = racine.current
    if (!page) return
    let image = 0
    let repos: number | undefined
    let dernier: PointerEvent | null = null
    const pause = (oui: boolean) => page.classList.toggle('monpc-pause', oui)
    const veiller = () => {
      window.clearTimeout(repos)
      pause(!visible || document.hidden)
      if (!visible) return
      repos = window.setTimeout(() => { if (!occupeRef.current) pause(true) }, REPOS_MS)
    }
    const bouger = (ev: PointerEvent) => {
      veiller()
      dernier = ev
      image ||= requestAnimationFrame(() => {
        image = 0
        const carte = (dernier?.target as Element | null)?.closest?.<HTMLElement>('.monpc-lueur')
        if (!carte || !dernier || effetsCoupes()) return
        const r = carte.getBoundingClientRect()
        const x = (dernier.clientX - r.left) / r.width
        const y = (dernier.clientY - r.top) / r.height
        carte.style.setProperty('--mp-x', `${x * 100}%`)
        carte.style.setProperty('--mp-y', `${y * 100}%`)
        carte.style.setProperty('--mp-px', String((x - 0.5) * 2))
        carte.style.setProperty('--mp-py', String((y - 0.5) * 2))
      })
    }
    const appuyer = (ev: PointerEvent) => {
      veiller()
      const couche = page.querySelector('.monpc-ondes')
      const cible = (ev.target as Element | null)?.closest?.('button:not(:disabled), summary, .monpc-inter')
      if (!couche || !cible || effetsCoupes()) return
      const c = couche.getBoundingClientRect()
      const onde = document.createElement('i')
      onde.style.left = `${ev.clientX - c.left}px`
      onde.style.top = `${ev.clientY - c.top}px`
      onde.addEventListener('animationend', () => onde.remove())
      couche.append(onde)
    }
    page.addEventListener('pointermove', bouger, { passive: true })
    page.addEventListener('pointerdown', appuyer)
    page.addEventListener('keydown', veiller)
    page.addEventListener('wheel', veiller, { passive: true })
    document.addEventListener('visibilitychange', veiller)
    veiller()
    return () => {
      cancelAnimationFrame(image)
      window.clearTimeout(repos)
      page.removeEventListener('pointermove', bouger)
      page.removeEventListener('pointerdown', appuyer)
      page.removeEventListener('keydown', veiller)
      page.removeEventListener('wheel', veiller)
      document.removeEventListener('visibilitychange', veiller)
    }
  }, [racine, visible])
}

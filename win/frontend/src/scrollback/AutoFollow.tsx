// Câblage DOM du scrollback (spec §5, Task 9) : conteneur scrollé, détection du
// scroll manuel, bouton « Nouveau contenu ↓ (n) », touche Fin (et Ctrl+Fin),
// molette. Toute la logique vit dans `reducteur.ts` (réducteur pur) ; ce
// composant ne fait que traduire les gestes DOM en événements et coller la vue
// au bas tant que `suiviAuto` est vrai.
import { useEffect, useRef, type KeyboardEvent, type MutableRefObject, type ReactNode, type RefObject, type WheelEvent } from 'react'
import type { EtatScrollback, EvenementScrollback } from './reducteur'

// marge sous le bas au-delà de laquelle l'utilisateur est considéré « remonté »
const TOLERANCE_PX = 4

export interface ApiDefilement {
  defilerVers: (y: number) => void
  estAuBas: () => boolean
}

interface AutoFollowProps {
  etat: EtatScrollback
  envoyer: (evenement: EvenementScrollback) => void
  children?: ReactNode
  zoneRef?: RefObject<HTMLDivElement | null>
  apiRef?: MutableRefObject<ApiDefilement | null>
}

export default function AutoFollow({ etat, envoyer, children, zoneRef, apiRef }: AutoFollowProps) {
  const interne = useRef<HTMLDivElement>(null)
  const ref = zoneRef ?? interne
  // Garde anti scroll-anchoring (§5.2) : un événement `scroll` qui suit
  // immédiatement un scroll programmatique (effet de suivi, bouton, touche Fin)
  // n'est pas un geste utilisateur — il est ignoré UNE fois au lieu d'émettre
  // un utilisateurRemonte/retourAuBas parasite pendant le suivi auto.
  const scrollProgramme = useRef(false)

  const auBas = (el: HTMLElement): boolean =>
    el.scrollTop + el.clientHeight >= el.scrollHeight - TOLERANCE_PX

  const descendre = (): void => {
    const el = ref.current
    if (!el) return
    if (!auBas(el)) {
      // le scroll va réellement bouger : l'événement `scroll` qui suivra est le
      // nôtre. Posé ici, donc aussi bien dans l'effet de suivi (qui passe par
      // descendre) que pour le bouton et la touche Fin.
      scrollProgramme.current = true
    }
    el.scrollTop = el.scrollHeight
  }

  // Lot 14m : accès impératif pour « Mes demandes » (déplacement immédiat,
  // sans animation : un seul événement scroll consommé par la garde).
  useEffect(() => {
    if (!apiRef) return
    apiRef.current = {
      defilerVers: (y: number) => {
        const el = ref.current
        if (!el) return
        const cible = Math.max(0, Math.min(y, el.scrollHeight - el.clientHeight))
        if (Math.abs(el.scrollTop - cible) < 0.5) return
        scrollProgramme.current = true
        el.scrollTop = cible
      },
      estAuBas: () => {
        const el = ref.current
        return el ? auBas(el) : true
      },
    }
    return () => {
      apiRef.current = null
    }
  }, [apiRef])

  // Suivi auto (§5.2) : à chaque arrivée de contenu, tant que l'utilisateur
  // n'a pas remonté, la vue reste collée au bas.
  useEffect(() => {
    if (etat.suiviAuto) descendre()
  }, [etat.blocs, etat.suiviAuto])

  // Lot 19-27 : la réponse se dévoile encore après l'arrivée du dernier bloc.
  // Seulement dans ce cas : déplier une étape ne doit pas faire descendre.
  useEffect(() => {
    const zone = ref.current
    const contenu = zone?.firstElementChild
    if (!etat.suiviAuto || !contenu || typeof ResizeObserver === 'undefined') return
    const observateur = new ResizeObserver(() => {
      if (contenu.querySelector('.en-revelation')) descendre()
    })
    observateur.observe(contenu)
    return () => observateur.disconnect()
  }, [etat.suiviAuto])

  // Tout tient à l'écran (texte court, fenêtre agrandie) : aucun défilement
  // ne viendra rendre la main, le bouton « ↓ » resterait pour rien.
  useEffect(() => {
    const zone = ref.current
    if (etat.suiviAuto || !zone) return
    const verifier = () => {
      if (zone.clientHeight > 0 && zone.scrollHeight <= zone.clientHeight + TOLERANCE_PX) {
        envoyer({ type: 'retourAuBas' })
      }
    }
    verifier()
    if (typeof ResizeObserver === 'undefined') return
    const observateur = new ResizeObserver(verifier)
    observateur.observe(zone)
    if (zone.firstElementChild) observateur.observe(zone.firstElementChild)
    return () => observateur.disconnect()
  }, [etat.blocs, etat.suiviAuto, envoyer])

  const auScroll = (): void => {
    // le premier scroll qui suit un scroll programmatique est le nôtre : on le
    // consomme sans rien émettre ; le geste utilisateur suivant passe normalement.
    if (scrollProgramme.current) {
      scrollProgramme.current = false
      return
    }
    const el = ref.current
    if (!el) return
    if (!auBas(el)) {
      if (etat.suiviAuto) envoyer({ type: 'utilisateurRemonte' })
    } else if (!etat.suiviAuto) {
      // §5.3 : redescendre au bas réactive le suivi auto.
      envoyer({ type: 'retourAuBas' })
    }
  }

  const aLaMolette = (e: WheelEvent<HTMLDivElement>): void => {
    // molette vers le haut depuis le bas : gel immédiat (sinon le scroll
    // event d'un pixel suffit, mais ceci rend le départ instantané).
    const el = ref.current
    // Rien au-dessus : la vue ne bouge pas, le suivi non plus.
    if (e.deltaY < 0 && etat.suiviAuto && el && el.scrollTop > 0 && auBas(el)) {
      envoyer({ type: 'utilisateurRemonte' })
    }
  }

  const auClavier = (e: KeyboardEvent<HTMLDivElement>): void => {
    if (e.key !== 'End') return // Fin et Ctrl+Fin : même traitement
    e.preventDefault()
    descendre()
    envoyer({ type: 'retourAuBas' })
  }

  return (
    <div style={{ position: 'relative', height: '100%', minHeight: 0, display: 'flex', flexDirection: 'column' }}>
      <div
        ref={ref}
        role="log"
        aria-label="Déroulé de la conversation"
        tabIndex={0}
        onScroll={auScroll}
        onWheel={aLaMolette}
        onKeyDown={auClavier}
        style={{ flex: 1, minHeight: 0, overflowY: 'auto', outline: 'none' }}
      >
        {children}
      </div>
      {!etat.suiviAuto && (
        <div className="zone-bouton-bas">
          <button
            type="button"
            onClick={() => {
              descendre()
              envoyer({ type: 'retourAuBas' })
            }}
            className="bouton-bas"
            aria-label={etat.nonVus > 0 ? `Nouveau contenu ↓ (${etat.nonVus})` : 'Aller en bas ↓'}
          >
            <span aria-hidden="true">↓</span>
            {etat.nonVus > 0 && <span className="bouton-bas-compteur">{etat.nonVus}</span>}
          </button>
        </div>
      )}
    </div>
  )
}

// Lot 14m : volet « Mes demandes » à droite de la conversation.
// Colonne discrète de tirets (un par demande utilisateur), liste flottante au
// survol/clic/focus, navigation immédiate vers la demande (surbrillance 1 s),
// clavier (flèches, Entrée, Échap), un seul calcul par image au défilement.
import { memo, useCallback, useEffect, useRef, useState } from 'react'
import type { KeyboardEvent, RefObject } from 'react'
import { extraireBlocFichiers } from '../pieces'
import { libelleMessageUtilisateur } from '../taches'

export interface DemandeVolet {
  id: string
  texte: string
}

interface MesDemandesProps {
  demandes: DemandeVolet[]
  compact?: boolean
  zoneRef: RefObject<HTMLDivElement | null>
  surAller: (id: string, index: number, dernier: boolean) => void
}

function libelleDemande(contenu: string): string {
  const extrait = extraireBlocFichiers(contenu)
  let base = extrait ? extrait.texte : contenu
  if (extrait && !base.trim() && extrait.fichiers.length > 0) {
    base = extrait.fichiers[0]?.nom ?? ''
  }
  base = libelleMessageUtilisateur(base)
  return base.replace(/\s+/g, ' ').trim()
}

export function libellesDemandes(messages: Array<{ id: string; role?: string; contenu: string }>): DemandeVolet[] {
  return messages
    .filter((m) => m.role === 'user')
    .map((m) => ({ id: m.id, texte: libelleDemande(m.contenu) }))
    .filter((d) => d.texte.length > 0)
}

function MesDemandes({ demandes, compact = false, zoneRef, surAller }: MesDemandesProps) {
  const [ouvert, setOuvert] = useState(false)
  const [actif, setActif] = useState(0)
  const [visible, setVisible] = useState(0)
  const [largeur, setLargeur] = useState(() => (typeof window === 'undefined' ? 1024 : window.innerWidth))
  const zone = useRef<HTMLDivElement>(null)
  const declencheur = useRef<HTMLButtonElement>(null)
  const focusSilencieux = useRef(false)
  const offsets = useRef<Array<{ id: string; top: number }>>([])
  const raf = useRef<number | null>(null)

  useEffect(() => {
    const surRedim = () => setLargeur(window.innerWidth)
    window.addEventListener('resize', surRedim)
    return () => window.removeEventListener('resize', surRedim)
  }, [])

  // Échap ferme le volet avant la voix ou le tour (capture, tous focus).
  useEffect(() => {
    if (!ouvert) return
    const surEchap = (e: globalThis.KeyboardEvent) => {
      if (e.key !== 'Escape') return
      e.preventDefault()
      e.stopPropagation()
      setOuvert(false)
      focusSilencieux.current = true
      declencheur.current?.focus()
    }
    document.addEventListener('keydown', surEchap, true)
    return () => document.removeEventListener('keydown', surEchap, true)
  }, [ouvert])

  const demandesRef = useRef(demandes)
  demandesRef.current = demandes

  const majOffsets = useCallback(() => {
    const el = zoneRef.current
    if (!el) return
    const rectZone = el.getBoundingClientRect().top
    const noeuds = el.querySelectorAll<HTMLElement>('[data-demande-id]')
    offsets.current = Array.from(noeuds).map((n) => ({
      id: n.dataset.demandeId ?? '',
      top: n.getBoundingClientRect().top - rectZone + el.scrollTop,
    }))
  }, [zoneRef])

  const majVisible = useCallback(() => {
    const el = zoneRef.current
    if (!el) return
    if (el.querySelectorAll('[data-demande-id]').length !== offsets.current.length) majOffsets()
    const seuil = el.scrollTop + 70
    const liste = offsets.current
    let idx = 0
    if (liste.length > 0) {
      let bas = 0
      let haut = liste.length - 1
      while (bas <= haut) {
        const milieu = (bas + haut) >> 1
        if ((liste[milieu]?.top ?? 0) <= seuil) {
          idx = milieu
          bas = milieu + 1
        } else {
          haut = milieu - 1
        }
      }
    }
    // Les plus anciennes peuvent ne pas être affichées : rang par identifiant.
    const rang = demandesRef.current.findIndex((d) => d.id === liste[idx]?.id)
    const vu = rang < 0 ? idx : rang
    setVisible((avant) => (avant === vu ? avant : vu))
  }, [zoneRef, majOffsets])

  useEffect(() => {
    const el = zoneRef.current
    if (!el) return
    const planifier = () => {
      if (raf.current !== null) return
      raf.current = window.requestAnimationFrame(() => {
        raf.current = null
        majVisible()
      })
    }
    el.addEventListener('scroll', planifier, { passive: true })
    const planifierOffsets = () => window.requestAnimationFrame(majOffsets)
    planifierOffsets()
    let obs: ResizeObserver | null = null
    if (typeof ResizeObserver !== 'undefined') {
      obs = new ResizeObserver(planifierOffsets)
      obs.observe(el)
    }
    return () => {
      el.removeEventListener('scroll', planifier)
      if (raf.current !== null) window.cancelAnimationFrame(raf.current)
      obs?.disconnect()
    }
  }, [zoneRef, majVisible, majOffsets])

  useEffect(() => {
    const id = window.requestAnimationFrame(() => {
      majOffsets()
      majVisible()
    })
    return () => window.cancelAnimationFrame(id)
  }, [demandes, majOffsets, majVisible])

  if (compact || largeur < 640 || demandes.length < 2) return null

  const choisir = (index: number) => {
    const d = demandes[index]
    if (!d) return
    setActif(index)
    setOuvert(false)
    focusSilencieux.current = true
    declencheur.current?.focus()
    surAller(d.id, index, index === demandes.length - 1)
  }
  const auClavier = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Escape') {
      if (!ouvert) return
      e.preventDefault()
      e.stopPropagation()
      setOuvert(false)
      focusSilencieux.current = true
      declencheur.current?.focus()
      return
    }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      if (!ouvert) {
        setOuvert(true)
        setActif(Math.max(0, Math.min(visible, demandes.length - 1)))
        return
      }
      setActif((i) => {
        const suivant = e.key === 'ArrowDown' ? i + 1 : i - 1
        return Math.max(0, Math.min(demandes.length - 1, suivant))
      })
      return
    }
    if (e.key === 'Enter') {
      e.preventDefault()
      if (!ouvert) {
        setOuvert(true)
        setActif(Math.max(0, Math.min(visible, demandes.length - 1)))
      } else {
        choisir(actif)
      }
    }
  }

  return (
    <div
      ref={zone}
      className={`mes-demandes${ouvert ? ' ouvert' : ''}${demandes.length > 40 ? ' dense' : ''}`}
      onMouseEnter={() => setOuvert(true)}
      onMouseLeave={() => {
        if (!zone.current?.contains(document.activeElement)) setOuvert(false)
      }}
      onBlur={(e) => {
        if (!zone.current?.contains(e.relatedTarget as Node | null)) setOuvert(false)
      }}
      onKeyDown={auClavier}
    >
      <button
        ref={declencheur}
        type="button"
        className="mes-demandes-tirets"
        aria-label="Mes demandes"
        aria-haspopup="listbox"
        aria-expanded={ouvert}
        onFocus={() => {
          if (focusSilencieux.current) {
            focusSilencieux.current = false
            return
          }
          setOuvert(true)
          setActif(Math.max(0, Math.min(visible, demandes.length - 1)))
        }}
        onClick={() => {
          setOuvert(true)
          setActif(Math.max(0, Math.min(visible, demandes.length - 1)))
        }}
      >
        {demandes.map((d, i) => (
          <span
            key={d.id}
            className={`mes-demande-tiret${i === visible ? ' visible' : ''}`}
            aria-hidden="true"
          />
        ))}
      </button>
      {ouvert && (
        <div className="mes-demandes-liste" role="listbox" aria-label="Mes demandes">
          {demandes.map((d, i) => (
            <button
              key={d.id}
              type="button"
              role="option"
              aria-selected={i === actif}
              className={`mes-demande-ligne${i === visible ? ' visible' : ''}${i === actif ? ' actif' : ''}`}
              title={d.texte}
              onMouseEnter={() => setActif(i)}
              onFocus={() => setActif(i)}
              onClick={() => choisir(i)}
            >
              {d.texte}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export default memo(MesDemandes, (avant, apres) => {
  if (avant.compact !== apres.compact || avant.zoneRef !== apres.zoneRef ||
      avant.surAller !== apres.surAller) return false
  if (avant.demandes.length !== apres.demandes.length) return false
  for (let i = 0; i < avant.demandes.length; i++) {
    const a = avant.demandes[i]
    const b = apres.demandes[i]
    if (!a || !b || a.id !== b.id || a.texte !== b.texte) return false
  }
  return true
})

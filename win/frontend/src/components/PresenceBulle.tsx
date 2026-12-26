// Bulle « Présence de SAM » (lot 16C) : un message discret en bas à
// droite, au-dessus de la barre de saisie, quand Go émet
// « presence:message » (astuce, bien-être, proverbe ou info).
//
// Règles de discrétion, non négociables :
// - elle ne prend JAMAIS le focus (aucun autoFocus, aucun .focus()
//   à l'arrivée) : role=status + aria-live=polite, le lecteur
//   d'écran annonce sans déplacer le curseur ;
// - elle part seule après 20 s, minuteur gelé au survol, quand le
//   focus clavier est dedans et pendant que le menu Pause est
//   ouvert (le temps restant est conservé, pas relancé à zéro) ;
// - une seule à la fois : un nouveau message remplace l'ancien ;
// - z-index sous les modales et les volets d'autorisation (voir
//   presence.css) : elle ne cache ni la saisie ni un accord demandé.
// Le départ automatique ne prévient pas Go : seul un geste explicite
// (Fermer, Pas intéressé, Pause, ouvrir l'info) appelle un binding.
import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { app, souscrire } from '../wails'
import { LIBELLES_SORTE, iconeSujet, normaliserMessagePresence } from '../presence'
import type { MessagePresence, SortePresence } from '../presence'
import './presence.css'

// DUREE_BULLE_MS : temps d'affichage avant départ automatique.
export const DUREE_BULLE_MS = 20_000

// Pastille des sortes sans image : info = icône du sujet, les autres
// une icône fixe par sorte.
const ICONES_SORTE: Record<SortePresence, string> = {
  astuce: '💡',
  'bien-etre': '🌿',
  proverbe: '❝',
  info: '📰',
}

interface Affichage {
  message: MessagePresence
  seq: number // distingue deux messages, même de même id
}

export default function PresenceBulle() {
  const [affichage, setAffichage] = useState<Affichage | null>(null)
  const [menuPause, setMenuPause] = useState(false)
  const [survole, setSurvole] = useState(false)
  const [focusDedans, setFocusDedans] = useState(false)
  const [imageCasseePour, setImageCasseePour] = useState('')
  const seqRef = useRef(0)
  const restantRef = useRef(DUREE_BULLE_MS)
  const boutonPause = useRef<HTMLButtonElement | null>(null)
  const menu = useRef<HTMLDivElement | null>(null)

  const message = affichage?.message ?? null
  const seq = affichage?.seq ?? 0
  const gele = survole || focusDedans || menuPause

  // Un seul abonnement pour toute l'app (montée une fois dans Chat) :
  // EventsOff de Wails retire tous les écouteurs d'un nom.
  useEffect(() => {
    try {
      const retour = souscrire('presence:message', (brut: unknown) => {
        const suivant = normaliserMessagePresence(brut)
        if (!suivant) return
        seqRef.current += 1
        setMenuPause(false)
        setAffichage({ message: suivant, seq: seqRef.current })
      })
      return typeof retour === 'function' ? retour : undefined
    } catch {
      return undefined // hors application de bureau : pas d'événements
    }
  }, [])

  // Nouveau message : minuteur plein.
  useEffect(() => {
    if (seq > 0) restantRef.current = DUREE_BULLE_MS
  }, [seq])

  // Départ automatique, gelé au survol / focus / menu ouvert. Le
  // nettoyage décompte le temps écoulé : reprendre ne repart pas de
  // zéro, la bulle ne reste jamais indéfiniment sous le curseur.
  useEffect(() => {
    if (!affichage || gele) return
    const debut = Date.now()
    const minuteur = window.setTimeout(() => setAffichage(null), restantRef.current)
    return () => {
      window.clearTimeout(minuteur)
      restantRef.current = Math.max(0, restantRef.current - (Date.now() - debut))
    }
  }, [affichage, gele])

  // Menu Pause ouvert : focus sur la première entrée (geste de
  // l'utilisateur, comme le menu « ... » des Actualités), clic
  // dehors referme sans rien changer.
  useEffect(() => {
    if (!menuPause) return
    menu.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus()
    const auClic = (e: MouseEvent) => {
      if (!menu.current?.contains(e.target as Node) && e.target !== boutonPause.current) {
        setMenuPause(false)
      }
    }
    document.addEventListener('mousedown', auClic)
    return () => document.removeEventListener('mousedown', auClic)
  }, [menuPause])

  function fermer() {
    if (!message) return
    void app.PresenceFermer(message.id).catch(() => undefined)
    setAffichage(null)
  }

  function pasInteresse() {
    if (!message) return
    void app.PresencePasInteresse(message.id).catch(() => undefined)
    setAffichage(null)
  }

  function mettreEnPause(mode: '1h' | 'demain') {
    void app.PresencePause(mode).catch(() => undefined)
    setMenuPause(false)
    setAffichage(null)
  }

  function ouvrirInfo() {
    if (!message?.lien) return
    void app.OuvrirLien(message.lien).catch(() => undefined)
    // L'info est lue : la bulle a fait son travail, elle se ferme
    // comme un Fermer explicite.
    void app.PresenceFermer(message.id).catch(() => undefined)
    setAffichage(null)
  }

  function auClavier(evenement: KeyboardEvent<HTMLDivElement>) {
    if (evenement.key === 'Escape') {
      evenement.preventDefault()
      evenement.stopPropagation()
      if (menuPause) {
        setMenuPause(false)
        boutonPause.current?.focus()
      } else {
        fermer()
      }
      return
    }
    if (!menuPause) return
    if (evenement.key === 'ArrowDown' || evenement.key === 'ArrowUp') {
      evenement.preventDefault()
      const items = Array.from(
        menu.current?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [],
      )
      const index = items.indexOf(document.activeElement as HTMLElement)
      const pas = evenement.key === 'ArrowDown' ? 1 : -1
      items[(index + pas + items.length) % items.length]?.focus()
    } else if (evenement.key === 'Tab') {
      setMenuPause(false)
    }
  }

  const afficheImage =
    message?.sorte === 'info' && message.image && imageCasseePour !== message.id
  const surtitre = message
    ? [LIBELLES_SORTE[message.sorte], message.sorte === 'info' ? message.source : undefined]
        .filter(Boolean)
        .join(' · ')
    : ''

  // La zone aria-live est toujours montée (vide la plupart du temps)
  // pour que le lecteur d'écran annonce l'arrivée du message ; le
  // rôle status n'apparaît qu'avec un message (pas de région vide
  // en permanence dans l'arbre d'accessibilité).
  return (
    <div
      className="presence-zone"
      role={message ? 'status' : undefined}
      aria-live="polite"
    >
      {message && (
        <div
          className={`presence-bulle sorte-${message.sorte}`}
          onMouseEnter={() => setSurvole(true)}
          onMouseLeave={() => setSurvole(false)}
          onFocus={() => setFocusDedans(true)}
          onBlur={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
              setFocusDedans(false)
            }
          }}
          onKeyDown={auClavier}
        >
          {afficheImage ? (
            <img
              className="presence-image"
              src={message.image}
              alt=""
              onError={() => setImageCasseePour(message.id)}
            />
          ) : (
            <span className="presence-pastille" aria-hidden="true">
              {message.sorte === 'info' ? iconeSujet(message.sujet) : ICONES_SORTE[message.sorte]}
            </span>
          )}
          <div className="presence-corps">
            <p className="presence-surtitre">{surtitre}</p>
            {message.titre &&
              (message.sorte === 'info' && message.lien ? (
                <button
                  type="button"
                  className="presence-titre presence-titre-lien"
                  aria-label={`Ouvrir l’info : ${message.titre}`}
                  onClick={ouvrirInfo}
                >
                  {message.titre}
                </button>
              ) : (
                <p className="presence-titre">{message.titre}</p>
              ))}
            {message.texte && <p className="presence-texte">{message.texte}</p>}
            {message.sorte === 'proverbe' && message.origine && (
              <p className="presence-origine">— {message.origine}</p>
            )}
            <div className="presence-actions">
              <button type="button" className="presence-action" onClick={pasInteresse}>
                Pas intéressé
              </button>
              <span className="presence-menu-pause">
                <button
                  ref={boutonPause}
                  type="button"
                  className="presence-action"
                  aria-haspopup="menu"
                  aria-expanded={menuPause}
                  onClick={() => setMenuPause((v) => !v)}
                >
                  Pause ▾
                </button>
                {menuPause && (
                  <div ref={menu} className="presence-menu" role="menu" aria-label="Mettre la présence en pause">
                    <button
                      type="button"
                      role="menuitem"
                      className="presence-menu-item"
                      onClick={() => mettreEnPause('1h')}
                    >
                      Pause 1 heure
                    </button>
                    <button
                      type="button"
                      role="menuitem"
                      className="presence-menu-item"
                      onClick={() => mettreEnPause('demain')}
                    >
                      Pause jusqu’à demain
                    </button>
                  </div>
                )}
              </span>
            </div>
          </div>
          <button
            type="button"
            className="presence-fermer"
            aria-label="Fermer ce message"
            onClick={fermer}
          >
            ✕
          </button>
        </div>
      )}
    </div>
  )
}

// Lot 19-42 : la page DuckDuckGo dans Actualités. Cette page ne dessine que la
// barre et réserve la place ; Windows pose la vraie page web dessus (Go,
// recherche_web_windows.go). Comme elle passe devant tout, on la rogne sous les
// menus de la barre et on la cache sous les fenêtres (Paramètres, questions).
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { app, souscrire, type CadreWeb } from '../../wails'

const MENUS = '.barre .tiroir.ouvert, .barre .profil-pied.ouvert .profil-panneau'
const MARGE_MENU = 12 // l'ombre du menu, et son glissement à l'ouverture

// Jamais deux fois le même rang, même si la page est rouverte aussitôt.
let rang = Date.now()

export function mesurer(zone: HTMLElement, visible: boolean): Omit<CadreWeb, 'rang'> {
  const r = zone.getBoundingClientRect()
  const echelle = window.devicePixelRatio || 1
  let menu = 0
  for (const m of document.querySelectorAll(MENUS)) {
    menu = Math.max(menu, m.getBoundingClientRect().right + MARGE_MENU)
  }
  const gauche = Math.min(Math.max(0, menu - r.left), r.width)
  // Les fenêtres de l'app couvrent le milieu ; une bulle dans un coin, non.
  const dessus = document.elementFromPoint?.(r.left + (gauche + r.width) / 2, r.top + r.height / 2)
  const couverte = !!dessus && !zone.contains(dessus)
  return {
    x: Math.round(r.left * echelle),
    y: Math.round(r.top * echelle),
    largeur: Math.round(r.width * echelle),
    hauteur: Math.round(r.height * echelle),
    gauche: Math.round(gauche * echelle),
    echelle,
    visible: visible && r.width > 0 && r.height > 0 && !couverte,
  }
}

function Fleche({ trait }: { trait: string }) {
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={trait} />
    </svg>
  )
}

export default function RechercheWeb({ depart, visible, surFermer }: {
  depart: string
  visible: boolean
  surFermer: () => void
}) {
  const [question, setQuestion] = useState(depart)
  const [etat, setEtat] = useState({ site: '', erreur: '' })
  const zone = useRef<HTMLDivElement | null>(null)
  const visibleRef = useRef(visible)
  const surFermerRef = useRef(surFermer)
  surFermerRef.current = surFermer
  const dernier = useRef('')

  const cadre = (): CadreWeb => {
    const mesure = mesurer(zone.current as HTMLDivElement, visibleRef.current)
    dernier.current = JSON.stringify(mesure)
    return { ...mesure, rang: ++rang }
  }
  const placer = () => {
    if (!zone.current) return
    const avant = dernier.current
    const suite = cadre()
    if (dernier.current !== avant) void app.RechercheWebPlacer(suite).catch(() => undefined)
  }

  function chercher(texte: string) {
    const propre = texte.trim()
    if (!propre || !zone.current) return
    setEtat({ site: '', erreur: '' })
    app.RechercheWebOuvrir(propre, cadre())
      .then((rep) => {
        if (rep?.erreur) setEtat({ site: '', erreur: rep.erreur })
      })
      .catch(() => setEtat({ site: '', erreur: 'La recherche web ne répond pas.' }))
  }

  useEffect(() => {
    const arreter = souscrire('recherche:web', (d: Partial<typeof etat> & { fermer?: boolean }) => {
      if (d.fermer) surFermerRef.current()
      else setEtat({ site: d.site ?? '', erreur: d.erreur ?? '' })
    })
    chercher(depart)
    return () => {
      arreter()
      void app.RechercheWebAction('fermer').catch(() => undefined)
    }
  }, [])

  useLayoutEffect(() => {
    visibleRef.current = visible
    placer()
  }, [visible, etat.erreur])

  // Suivre la fenêtre, les menus et les fenêtres de l'app : une mesure par
  // image au plus, envoyée seulement si elle change.
  useEffect(() => {
    let image = 0
    const demander = () => {
      if (image) return
      image = window.requestAnimationFrame(() => {
        image = 0
        placer()
      })
    }
    const dom = new MutationObserver(demander)
    dom.observe(document.body, { subtree: true, childList: true, attributeFilter: ['class', 'hidden', 'open'] })
    const taille = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(demander)
    if (zone.current) taille?.observe(zone.current)
    window.addEventListener('resize', demander)
    document.addEventListener('animationend', demander, true)
    return () => {
      window.cancelAnimationFrame(image)
      dom.disconnect()
      taille?.disconnect()
      window.removeEventListener('resize', demander)
      document.removeEventListener('animationend', demander, true)
    }
  }, [])

  const agir = (action: 'retour' | 'avancer' | 'actualiser') =>
    void app.RechercheWebAction(action).catch(() => undefined)

  return (
    <section className={`web-page${visible ? ' a-l-ecran' : ''}`} aria-label="Recherche sur le web">
      <header className="web-barre">
        <button type="button" className="web-fleche" title="Page d’avant" onClick={() => agir('retour')}>
          <Fleche trait="M20 12H5M11 5.5 4.5 12l6.5 6.5" />
          Retour
        </button>
        <button type="button" className="web-fleche" aria-label="Page suivante" title="Page suivante"
          onClick={() => agir('avancer')}>
          <Fleche trait="M4 12h15M13 5.5l6.5 6.5-6.5 6.5" />
        </button>
        <button type="button" className="web-fleche" aria-label="Actualiser la page" title="Actualiser la page"
          onClick={() => agir('actualiser')}>
          <Fleche trait="M20 11A8 8 0 1 0 18 17.3M20 4.5V11h-6.5" />
        </button>
        <form className="actu-recherche" role="search" onSubmit={(e) => {
          e.preventDefault()
          chercher(question)
        }}>
          <input type="search" value={question} placeholder="Chercher sur le web"
            aria-label="Chercher sur le web" onChange={(e) => setQuestion(e.target.value)} />
        </form>
        <span className="web-site" role="status">{etat.site || (etat.erreur ? '' : 'Ouverture…')}</span>
        <button type="button" onClick={surFermer}>Fermer</button>
      </header>
      <div className="web-zone" ref={zone}>
        {etat.erreur ? (
          <div className="web-erreur" role="alert">
            <p>{etat.erreur}</p>
            <button type="button" onClick={() => chercher(question)}>Réessayer</button>
          </div>
        ) : !etat.site && <span className="chargement-rond" aria-hidden="true" />}
      </div>
    </section>
  )
}

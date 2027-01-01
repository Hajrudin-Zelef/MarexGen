// Racine de l'app : routage minimal Login → Chat (Task 10) + reprise après
// actualisation : si une connexion était établie (marque locale) et que Go
// retient encore le mot de passe (processus survivant au reload), on revient
// directement au Chat — sinon Login. La marque seule ne prouve rien : seule
// la réponse Go fait foi. Portable (Task 4) : sans marque, on interroge le
// coffre — absent → écran de création, présent/injoignable → Login (son
// erreur inline couvre le pont absent).
import { useEffect, useRef, useState } from 'react'
import Login from './Login'
import PremierLancement from './PremierLancement'
import Chat from './Chat'
import type { DepotFichiers, ModeFenetre } from './Chat'
import { app, souscrire, surDepotFichiers, type VerdictLicence } from './wails'
import { EVENEMENT_LICENCE, EcranLicence } from './Licence'
import { AVIS_SANS_CHEMIN, suivreGlisser, type SuiviGlisser } from './depot'
import { paletteAmorce, themeAmorce } from './parametres'
import { RondChargement } from './Chargement'
import { avecDelai } from './delai'

const CLE_CONNECTE = 'marexgen:connecte'

function marquerConnexion() {
  localStorage.setItem(CLE_CONNECTE, '1')
}

function oublierConnexion() {
  localStorage.removeItem(CLE_CONNECTE)
  localStorage.removeItem('marexgen:session_active')
}

function marqueConnue(): boolean {
  try {
    return localStorage.getItem(CLE_CONNECTE) === '1'
  } catch {
    return false
  }
}

export default function App() {
  const [connecte, setConnecte] = useState(false)
  const [reprise, setReprise] = useState(() => marqueConnue())
  // Accueil au démarrage (post-11h) : vrai seulement si on arrive par
  // la reprise Go ; un login frais → Chat sur l'accueil, pas la dernière session.
  const [enReprise, setEnReprise] = useState(false)
  // Premier lancement : null = question posée au pont, true = coffre absent.
  const [sansCoffre, setSansCoffre] = useState<boolean | null>(null)
  // Modes de fenêtre (lots 7/7b) : état tenu par Go, signalé par
  // fenetre:mode {mode, opacite}. Chat reste monté dans les trois modes :
  // seule la mise en page change. UN seul abonnement ici (EventsOff retire
  // tous les écouteurs d'un nom).
  // Lot 19-3 : licence relue après connexion ; absente/invalide =
  // écran licence seulement, finie = Chat en lecture, valable = tout.
  const [licence, setLicence] = useState<VerdictLicence | null>(null)
  const [modeFenetre, setModeFenetre] = useState<ModeFenetre>('complet')
  const [opacite, setOpacite] = useState(100)
  // Lot 10 : glisser-déposer. UN abonnement pour toute l'app, posé dès le
  // montage (même sur l'écran de connexion, où le dépôt est ignoré) : sans
  // écouteur, la WebView ouvrirait elle-même le fichier lâché.
  const [depot, setDepot] = useState<DepotFichiers | null>(null)
  const connecteRef = useRef(false)
  useEffect(() => {
    connecteRef.current = connecte
  }, [connecte])
  // Retour visible (correctif) : voile pendant le survol, avis si le fichier
  // est lâché sans que Wails rende de chemin.
  const [survolDepot, setSurvolDepot] = useState(false)
  const [avisDepot, setAvisDepot] = useState('')
  const suiviGlisser = useRef<SuiviGlisser | null>(null)
  useEffect(() => {
    const suivi = suivreGlisser(window, setSurvolDepot, (contenus) => {
      // Image d'une page web ou d'une capture : pas de chemin, mais un contenu.
      if (contenus.length === 0) setAvisDepot(AVIS_SANS_CHEMIN)
      else if (connecteRef.current) setDepot((avant) => ({ chemins: [], contenus, n: (avant?.n ?? 0) + 1 }))
    })
    suiviGlisser.current = suivi
    return () => {
      suivi.arreter()
      suiviGlisser.current = null
    }
  }, [])
  useEffect(
    () =>
      surDepotFichiers((chemins) => {
        const contenus = suiviGlisser.current?.recu() ?? []
        if (!connecteRef.current) return
        setAvisDepot('')
        setDepot((avant) => ({ chemins, contenus, n: (avant?.n ?? 0) + 1 }))
      }),
    [],
  )

  // Lot 19-4 : fenêtre affichée — avec l'agent Python qui répond,
  // cette version se déclare saine à l'applicateur de mise à jour.
  useEffect(() => {
    if (typeof app.MiseAJourFenetrePrete === 'function') {
      void app.MiseAJourFenetrePrete()
    }
  }, [])

  useEffect(() => {
    try {
      return souscrire('fenetre:mode', (d: { mode?: string; opacite?: number }) => {
        if (d?.mode === 'complet' || d?.mode === 'compact' || d?.mode === 'mini' || d?.mode === 'guide') {
          setModeFenetre(d.mode)
        }
        if (typeof d?.opacite === 'number') setOpacite(d.opacite)
      })
    } catch {
      return undefined // hors WebView2 (tests) : pas d'événements fenêtre
    }
  }, [])

  // Lot 14n : coffre verrouillé, « Parler à SAM » dit de déverrouiller,
  // rien n'est écouté (la fenêtre s'est ouverte côté Go).
  useEffect(() => {
    try {
      return souscrire('parler:verrouille', (d: { cacheAvant?: boolean; modeAvant?: string }) => {
        if (connecteRef.current) return
        try {
          const synth = window.speechSynthesis
          if (synth) {
            const voix = synth.getVoices().find((v) => v.lang.toLowerCase().startsWith('fr'))
            const u = new SpeechSynthesisUtterance("Déverrouille-moi d'abord.")
            if (voix) u.voice = voix
            u.lang = 'fr-FR'
            synth.speak(u)
          }
        } catch { /* voix indisponible : l'écran de connexion est là */ }
        void app.ParlerTermine(false, d?.modeAvant ?? 'complet').catch(() => undefined)
      })
    } catch {
      return undefined
    }
    // Re-posé à chaque connexion/déconnexion : EventsOff de Chat retire
    // tous les écouteurs du nom au démontage.
  }, [])

  useEffect(() => {
    if (!reprise) return
    let vivant = true
    avecDelai(app.SessionRetenue())
      .then((ok) => {
        if (vivant && ok) {
          setConnecte(true)
          setEnReprise(true)
        }
      })
      .catch(() => undefined)
      .finally(() => {
        if (vivant) setReprise(false)
      })
    return () => {
      vivant = false
    }
  }, [reprise])

  useEffect(() => {
    // Pas de reprise en cours/validée : le pont dit si un coffre existe.
    // Rejet (pont injoignable) → Login, dont l'erreur inline est prévue.
    if (reprise || connecte) return
    let vivant = true
    avecDelai(app.CoffreExiste())
      .then((existe) => {
        if (vivant) setSansCoffre(!existe)
      })
      .catch(() => {
        if (vivant) setSansCoffre(false)
      })
    return () => {
      vivant = false
    }
  }, [reprise, connecte])

  useEffect(() => {
    if (!connecte) {
      setLicence(null)
      return
    }
    let vivant = true
    // Relue à chaque activation (Paramètres) et toutes les heures ; un
    // rappel déjà affiché reste jusqu'à ce qu'on le ferme.
    const lire = () => void app.LicenceEtat().then((v) => {
      if (vivant) setLicence((p) => (p && !v.avertissement && p.etat === v.etat && p.fin === v.fin ? p : v))
    })
    lire()
    const minuteur = window.setInterval(lire, 3_600_000)
    window.addEventListener(EVENEMENT_LICENCE, lire)
    return () => {
      vivant = false
      window.clearInterval(minuteur)
      window.removeEventListener(EVENEMENT_LICENCE, lire)
    }
  }, [connecte])

  if (!connecte) {
    if (sansCoffre === null) {
      return (
        <div className="ecran-login mp-theme" data-theme={themeAmorce()} data-palette={paletteAmorce()}>
          <div className="carte-login">
            <RondChargement texte="Préparation de MarexGen…" />
          </div>
        </div>
      )
    }
    if (sansCoffre) {
      return (
        <PremierLancement
          onReussite={() => {
            marquerConnexion()
            setEnReprise(false) // login frais → accueil
            setConnecte(true)
          }}
        />
      )
    }
    return (
      <Login
        onReussite={() => {
          marquerConnexion()
          setEnReprise(false) // login frais → accueil (jamais la dernière session)
          setConnecte(true)
        }}
      />
    )
  }

  if (licence === null) {
    return (
      <div className="ecran-login mp-theme" data-theme={themeAmorce()} data-palette={paletteAmorce()}>
        <div className="carte-login">
          <RondChargement texte="Préparation de MarexGen…" />
        </div>
      </div>
    )
  }
  if (licence.etat !== 'valable' && licence.etat !== 'finie') {
    return <EcranLicence verdict={licence} surVerdict={setLicence} />
  }

  const finie = licence.etat === 'finie'
  const bandeau = finie || !!licence.avertissement
  return (
    <div className={bandeau ? 'licence-cadre' : 'licence-cadre sans-bandeau'}>
      {bandeau && (
        <div
          className="licence-bandeau mp-theme"
          data-theme={themeAmorce()}
          data-palette={paletteAmorce()}
          role="status"
        >
          <span>
            {finie
              ? `${licence.message} SAM ne travaille plus. Nouvelle licence : Paramètres, « Ma licence ».`
              : licence.avertissement}
          </span>
          {!finie && (
            <button type="button" onClick={() => setLicence({ ...licence, avertissement: '' })}>
              Fermer
            </button>
          )}
        </div>
      )}
      {survolDepot && (
        <div className="voile-depot" aria-hidden="true">
          Lâche ici pour joindre
        </div>
      )}
      {avisDepot && (
        <div className="avis-depot" role="alert">
          <span>{avisDepot}</span>
          <button type="button" aria-label="Fermer l’avis" onClick={() => setAvisDepot('')}>
            ✕
          </button>
        </div>
      )}
      <Chat
        reprise={enReprise}
        depot={depot}
        modeFenetre={modeFenetre}
        opacite={opacite}
        surOpacite={setOpacite}
        surDeconnexion={() => {
          oublierConnexion()
          setDepot(null) // un dépôt ancien ne doit pas revenir à la reconnexion
          setConnecte(false)
        }}
      />
    </div>
  )
}

// Lot 19-30 : ce que montre le robot. Rien d'inventé : chaque humeur vient
// d'un état réel de l'appli (tour, micro, carte d'accord, note écrite…).
import { useCallback, useEffect, useRef, useState } from 'react'

export type HumeurRobot =
  | 'repos' | 'cache' | 'non' // calme ; login
  | 'bonjour' | 'ecoute' | 'reflechit' | 'cherche' | 'travaille'
  | 'accord' | 'reussi' | 'desole' | 'note' | 'dort'

export type ActiviteRobot = 'reflechit' | 'cherche' | 'travaille'

// Libellé sous « SAM », et phrase de l'accueil (null : ses phrases habituelles).
export const TEXTES_ROBOT: Record<HumeurRobot, { etat: string; phrase: string | null }> = {
  repos: { etat: 'Agent personnel', phrase: null },
  cache: { etat: 'Agent personnel', phrase: null },
  non: { etat: 'Agent personnel', phrase: null },
  bonjour: { etat: 'Prêt à t’aider', phrase: null },
  ecoute: { etat: 'Je t’écoute', phrase: 'Parle, je t’écoute.' },
  reflechit: { etat: 'Je réfléchis', phrase: 'Une seconde, je réfléchis.' },
  cherche: { etat: 'Je cherche', phrase: 'Je cherche ça.' },
  travaille: { etat: 'Je travaille', phrase: 'Je suis dessus.' },
  accord: { etat: 'J’attends ta réponse', phrase: 'Je ne touche à rien avant ta réponse.' },
  reussi: { etat: 'C’est fait', phrase: 'C’est fait.' },
  desole: { etat: 'Ça n’a pas marché', phrase: 'Ça n’a pas marché. Le détail est dans la discussion.' },
  note: { etat: 'C’est noté', phrase: 'C’est rangé dans ton classeur.' },
  dort: { etat: 'En veille', phrase: 'Je me repose. Un geste et je suis là.' },
}

const RECHERCHE = /(?:web|corpus|page|sites|prix)\.py|\bbrowse\b/

// Activité d'après le texte du tour : bloc de code ouvert ou tout juste fermé
// (il s'exécute) = recherche ou travail ; du texte après = il rédige.
export function activiteDe(texteTour: string): ActiviteRobot {
  const blocs = texteTour.split(/^[ \t]*```/m)
  if (blocs.length < 2) return 'reflechit'
  const ouvert = blocs.length % 2 === 0
  if (!ouvert && blocs[blocs.length - 1]?.trim()) return 'reflechit'
  const code = (ouvert ? blocs[blocs.length - 1] : blocs[blocs.length - 2]) ?? ''
  return RECHERCHE.test(code) ? 'cherche' : 'travaille'
}

// Dernière étape en échec : jamais « C'est fait ».
export function sortieEnEchec(sortie: string): boolean {
  return /^Traceback \(most recent call last\)|^\s*(?:\w+\.)*\w*(?:Error|Exception)\b\s*:/m.test(sortie)
}

export function humeurDe(e: {
  attente: boolean
  ecoute: boolean
  enTour: boolean
  activite: ActiviteRobot
  eclair: HumeurRobot | null
  dort: boolean
}): HumeurRobot {
  if (e.attente) return 'accord'
  if (e.ecoute) return 'ecoute'
  if (e.enTour) return e.activite
  if (e.eclair) return e.eclair
  return e.dort ? 'dort' : 'repos'
}

// Humeur passagère : « C'est fait » quelques secondes, puis retour au calme.
export function useEclair(debut: HumeurRobot | null) {
  const [eclair, setEclair] = useState(debut)
  const minuteur = useRef(0)
  const montrer = useCallback((humeur: HumeurRobot, duree = 5000) => {
    window.clearTimeout(minuteur.current)
    setEclair(humeur)
    minuteur.current = window.setTimeout(() => setEclair(null), duree)
  }, [])
  useEffect(() => {
    if (debut) montrer(debut, 6000)
    return () => window.clearTimeout(minuteur.current)
  }, [debut, montrer])
  return [eclair, montrer] as const
}

export const DELAI_SOMMEIL = 5 * 60_000

export function useSommeil(actif: boolean): boolean {
  const [dort, setDort] = useState(false)
  useEffect(() => {
    if (actif) {
      setDort(false)
      return
    }
    let dernier = Date.now()
    const geste = () => {
      dernier = Date.now()
      setDort(false)
    }
    const gestes = ['pointermove', 'pointerdown', 'keydown', 'wheel'] as const
    gestes.forEach((g) => window.addEventListener(g, geste, { passive: true, capture: true }))
    const id = window.setInterval(() => {
      if (Date.now() - dernier >= DELAI_SOMMEIL) setDort(true)
    }, 30_000)
    return () => {
      window.clearInterval(id)
      gestes.forEach((g) => window.removeEventListener(g, geste, { capture: true }))
    }
  }, [actif])
  return dort
}

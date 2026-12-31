// Lot 19-26 : pendant que SAM écrit, chaque mot apparaît en fondu au lieu de
// surgir par paquets. Affichage seulement : le texte, la copie et la lecture à
// voix haute ne changent pas.
// Lot 19-27 : un modèle rapide envoie tout presque d'un coup. C'est donc l'appli
// qui donne le rythme : plus il y a de retard, plus elle va vite (Suivi).
// Le modèle envoie des paquets ; le journal donne à chaque caractère une heure
// de naissance étalée sur la durée du paquet. Seuls les mots nés depuis peu sont
// enveloppés : une longue réponse ne coûte pas plus cher qu'une courte.
import { useEffect, useReducer, useState, type ComponentPropsWithoutRef, type ReactNode } from 'react'

export const DUREE_FONDU = 550
export const INTERVALLE_RENDU = 200
// Rythme : tout le retard en une seconde environ, sans traîner sur la fin.
const CARACTERES_MIN = 350
const RATTRAPAGE = 0.9

export class Journal {
  private tranches: { de: number; a: number; t: number; duree: number }[] = []
  private longueur = 0

  // Idempotent : React peut rejouer un rendu.
  avancer(longueur: number, maintenant: number, duree = INTERVALLE_RENDU): void {
    if (longueur <= this.longueur) return
    this.tranches.push({ de: this.longueur, a: longueur, t: maintenant, duree })
    this.longueur = longueur
    const vieux = maintenant - DUREE_FONDU - 2 * INTERVALLE_RENDU
    this.tranches = this.tranches.filter((x) => x.t > vieux)
  }

  // Heure d'apparition d'un caractère, ou null s'il est là depuis longtemps.
  naissance(position: number): number | null {
    const x = this.tranches.find((y) => position >= y.de && position < y.a)
    return x ? x.t + ((position - x.de) / (x.a - x.de)) * x.duree : null
  }
}

// Absent (tests) ou « réduire les animations » dans Windows : texte normal.
export function fonduPossible(): boolean {
  return window.matchMedia?.('(prefers-reduced-motion: no-preference)').matches === true
}

interface NoeudHtml {
  type: string
  tagName?: string
  value?: string
  properties?: Record<string, unknown>
  position?: { start?: { offset?: number } }
  children?: NoeudHtml[]
}

const mot = (naissance: number, cle: number, enfants: NoeudHtml[]): NoeudHtml => ({
  type: 'element',
  tagName: 'span',
  properties: { dataMot: String(cle), dataNe: String(naissance) },
  children: enfants,
})

// Plugin rehype. `decalage` : place du segment dans la réponse entière.
export function rehypeApparition(journal: Journal, decalage: number, maintenant: number) {
  const jeune = (position: number): number | null => {
    const ne = journal.naissance(decalage + position)
    return ne !== null && ne + DUREE_FONDU > maintenant ? ne : null
  }
  const visiter = (noeud: NoeudHtml): void => {
    noeud.children = noeud.children?.flatMap((enfant): NoeudHtml[] => {
      const debut = enfant.position?.start?.offset
      if (enfant.type === 'element') {
        if (enfant.tagName === 'pre') return [enfant] // fondu du bloc entier : CSS
        if (enfant.tagName === 'code') {
          const ne = debut === undefined ? null : jeune(debut)
          return ne === null ? [enfant] : [mot(ne, debut!, [enfant])]
        }
        visiter(enfant)
        return [enfant]
      }
      if (enfant.type !== 'text' || debut === undefined || !enfant.value) return [enfant]
      const sortie: NoeudHtml[] = []
      let ancien = ''
      let position = debut
      for (const morceau of enfant.value.match(/\s*\S+|\s+/g) ?? []) {
        const blancs = morceau.length - morceau.trimStart().length
        const ne = morceau.trim() ? jeune(position + blancs) : null
        if (ne === null) ancien += morceau
        else {
          if (ancien) sortie.push({ type: 'text', value: ancien })
          ancien = ''
          sortie.push(mot(ne, position, [{ type: 'text', value: morceau }]))
        }
        position += morceau.length
      }
      if (ancien) sortie.push({ type: 'text', value: ancien })
      return sortie
    })
  }
  return () => (arbre: NoeudHtml) => visiter(arbre)
}

function MotNaissant({ ne, children }: { ne: number; children?: ReactNode }) {
  // Calculé une fois : un nouveau rendu ne fait pas repartir le fondu, et un mot
  // déplacé par la mise en forme (gras terminé…) le reprend où il en était.
  const [delai] = useState(() => Math.round(ne - Date.now()))
  return <span className="mot-naissant" style={{ animationDelay: `${delai}ms` }}>{children}</span>
}

export function Span({ node: _node, ...props }: ComponentPropsWithoutRef<'span'> & { node?: unknown }) {
  const { 'data-mot': cle, 'data-ne': ne } = props as Record<string, unknown>
  if (cle === undefined) return <span {...props} />
  return <MotNaissant key={String(cle)} ne={Number(ne)}>{props.children}</MotNaissant>
}

// Blocs montrés entiers dès qu'ils sont complets : cartes, code.
const BLOCS_ENTIERS = /^:::carte[\s\S]*?:::[ \t]*$|^[ \t]*(```|~~~)[^\n]*\n[\s\S]*?^[ \t]*\1[`~]*[ \t]*$/gm

const debutDe = (texte: string) => texte.trimStart().slice(0, 40)

// Où en est l'affichage d'une réponse.
export class Suivi {
  readonly journal = new Journal()
  vu = 0
  debut = ''
  private position = 0
  private quand: number

  constructor(maintenant: number) {
    this.quand = maintenant - 100
  }

  static pas(texte: string): number {
    return texte.length > 6000 ? 200 : 100
  }

  avancer(texte: string, maintenant: number): void {
    const secondes = Math.min(Math.max(maintenant - this.quand, 0), 1000) / 1000
    this.quand = maintenant
    this.debut = debutDe(texte)     // s'allonge avec les premiers mots reçus
    const reste = texte.length - this.position
    if (reste <= 0) {
      this.vu = Math.min(this.vu, texte.length)
      return
    }
    this.position = Math.min(texte.length,
      this.position + Math.max(CARACTERES_MIN, reste / RATTRAPAGE) * secondes)
    this.vu = Math.max(this.vu, this.couper(texte, Math.floor(this.position)))
    this.position = Math.max(this.position, this.vu)
    this.journal.avancer(this.vu, maintenant, Suivi.pas(texte))
  }

  // Jamais au milieu d'un mot, d'une ligne de tableau, d'une carte ou d'un code.
  private couper(texte: string, position: number): number {
    if (position >= texte.length) return texte.length
    for (const bloc of texte.matchAll(BLOCS_ENTIERS)) {
      const fin = bloc.index + bloc[0].length
      if (position > bloc.index && position < fin) return fin
    }
    const ligne = texte.lastIndexOf('\n', position - 1) + 1
    const cible = texte.slice(ligne).trimStart().startsWith('|') ? /\n/g : /\s/g
    cible.lastIndex = position
    const fin = cible.exec(texte)
    return fin ? fin.index : texte.length
  }
}

// Un « ** » pas encore refermé s'afficherait en étoiles, puis sauterait en gras.
export function fermerGras(texte: string): string {
  const ligne = texte.slice(texte.lastIndexOf('\n') + 1)
  if ((ligne.match(/\*\*/g)?.length ?? 0) % 2 === 0) return texte
  if ((texte.match(/^[ \t]*(?:```|~~~)/gm)?.length ?? 0) % 2 === 1) return texte
  return /\*\*\s*$/.test(texte) ? texte.replace(/\*\*\s*$/, '') : `${texte.trimEnd()}**`
}

// Affiche `texte` au rythme du suivi ; null : tout de suite, comme avant.
export function useRevelation(texte: string, suivi: Suivi | null) {
  const [, rendre] = useReducer((n: number) => n + 1, 0)
  const [termine, setTermine] = useState(suivi === null)
  const enCours = suivi !== null && suivi.vu < texte.length
  useEffect(() => {
    if (!suivi || (termine && !enCours)) return
    const delai = enCours ? Suivi.pas(texte) : DUREE_FONDU + INTERVALLE_RENDU
    const minuteur = window.setTimeout(() => {
      if (enCours) {
        suivi.avancer(texte, Date.now())
        setTermine(false)
        rendre()
      } else setTermine(true)
    }, delai)
    return () => window.clearTimeout(minuteur)
  })
  return {
    visible: enCours ? fermerGras(texte.slice(0, suivi.vu)) : texte,
    enCours,
    journal: termine && !enCours ? null : suivi?.journal ?? null,
  }
}

// Le bloc définitif remplace le bloc en cours d'écriture : il continue là où
// l'affichage en était. `fraiche` : réponse arrivée si vite que le bloc en
// cours n'a jamais existé.
let dernier: Suivi | null = null

export function nouveauSuivi(texte: string): Suivi | null {
  if (!fonduPossible()) return null
  dernier = new Suivi(Date.now())
  dernier.avancer(texte, Date.now())
  return dernier
}

export function reprendreSuivi(texte: string, fraiche: boolean): Suivi | null {
  if (!fonduPossible()) return null
  if (dernier && dernier.debut && debutDe(texte).startsWith(dernier.debut)) {
    return dernier.vu < texte.length ? dernier : null
  }
  return fraiche ? nouveauSuivi(texte) : null
}

// Lot 19-26 : pendant que SAM écrit, chaque mot apparaît en fondu au lieu de
// surgir par paquets. Affichage seulement : le texte, la copie et la lecture à
// voix haute ne changent pas.
// Le modèle envoie des paquets ; le journal donne à chaque caractère une heure
// de naissance étalée sur la durée du paquet. Seuls les mots nés depuis peu sont
// enveloppés : une longue réponse ne coûte pas plus cher qu'une courte.
import { useState, type ComponentPropsWithoutRef, type ReactNode } from 'react'

export const DUREE_FONDU = 550
export const INTERVALLE_RENDU = 200

export class Journal {
  private tranches: { de: number; a: number; t: number }[] = []
  private longueur = 0

  // Idempotent : React peut rejouer un rendu.
  avancer(longueur: number, maintenant: number): void {
    if (longueur <= this.longueur) return
    this.tranches.push({ de: this.longueur, a: longueur, t: maintenant })
    this.longueur = longueur
    const vieux = maintenant - DUREE_FONDU - 2 * INTERVALLE_RENDU
    this.tranches = this.tranches.filter((x) => x.t > vieux)
  }

  // Heure d'apparition d'un caractère, ou null s'il est là depuis longtemps.
  naissance(position: number): number | null {
    const x = this.tranches.find((y) => position >= y.de && position < y.a)
    return x ? x.t + ((position - x.de) / (x.a - x.de)) * INTERVALLE_RENDU : null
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

// Fin de réponse : le bloc définitif remplace le bloc en cours d'écriture. Il
// reprend son journal, sinon la dernière phrase apparaîtrait d'un coup.
let dernier: { debut: string; journal: Journal; quand: number } | null = null

export function noterVivant(texte: string, journal: Journal): void {
  dernier = { debut: texte.slice(0, 60), journal, quand: Date.now() }
}

export function reprendreVivant(texte: string): Journal | null {
  if (!dernier || Date.now() - dernier.quand > 1000 || !dernier.debut
      || !texte.startsWith(dernier.debut)) return null
  dernier.journal.avancer(texte.length, Date.now())
  return dernier.journal
}

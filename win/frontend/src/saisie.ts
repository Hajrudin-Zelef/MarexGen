// Lot 19-32 : le texte en cours de frappe vit hors de Chat. Avant, chaque
// lettre redessinait toute l'appli (discussion, barre, pages ouvertes) ;
// maintenant, seule la barre de saisie se redessine.
import { useSyncExternalStore, type ReactNode } from 'react'

export interface Saisie {
  lire: () => string
  ecrire: (suivant: string | ((avant: string) => string)) => void
  abonner: (rappel: () => void) => () => void
}

export function creerSaisie(): Saisie {
  let texte = ''
  const abonnes = new Set<() => void>()
  return {
    lire: () => texte,
    ecrire: (suivant) => {
      const nouveau = typeof suivant === 'function' ? suivant(texte) : suivant
      if (nouveau === texte) return
      texte = nouveau
      for (const rappel of [...abonnes]) rappel()
    },
    abonner: (rappel) => {
      abonnes.add(rappel)
      return () => {
        abonnes.delete(rappel)
      }
    },
  }
}

export function SaisieVivante({ saisie, children }: { saisie: Saisie; children: (texte: string) => ReactNode }) {
  return children(useSyncExternalStore(saisie.abonner, saisie.lire))
}

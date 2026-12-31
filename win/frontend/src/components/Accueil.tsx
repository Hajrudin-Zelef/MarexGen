// Accueil (lot 14f, cartes 14h) : « Bonjour » / « Bonsoir » (selon l'heure locale,
// prénom seulement s'il est réglé) et 4 cartes de raccourcis qui remplissent la
// barre de saisie sans envoyer. Les anciennes cartes sont parties, pas leurs fonctions :
// « Nouvelle session » reste dans la colonne de gauche et /nouvelle,
// « Compacter le contexte » dans le panneau Contexte et /compact, les
// commandes / partout.
import { RobotAccueil } from './Robot'
import type { HumeurRobot } from '../etat-robot'
import { Rond } from './panneaux/monpc-dessins'

export interface RaccourciAccueil {
  icone: string
  libelle: string
  detail: string
  texte: string
  module?: string // lot 19-6 : carte absente si le module est éteint
}

// Lot 14h : 4 cartes de l'accueil (titre + une ligne d'explication) ; textes
// insérés dans la barre sans envoyer.
export const RACCOURCIS_ACCUEIL: RaccourciAccueil[] = [
  { icone: 'verif', libelle: 'Chercher dans mes documents', detail: 'Trouver une réponse dans le corpus', texte: 'Cherche dans mes documents : ' },
  { icone: 'applis', libelle: 'Comparer des produits', detail: 'Prix, caractéristiques, photos', texte: 'Compare ces produits : ' },
  { icone: 'tout', libelle: 'État de mon PC', detail: 'Disque, mémoire, services', texte: "Quel est l'état de mon PC ?", module: 'monpc' },
  { icone: 'monde', libelle: 'Naviguer vers…', detail: 'Ouvrir une page avec le navigateur', texte: 'Naviguer vers ' },
]

// « Bonjour » de 5 h à 18 h, sinon « Bonsoir » ; prénom vide = sans prénom.
export function salutation(heure: number, prenom: string): string {
  const base = heure >= 5 && heure < 18 ? 'Bonjour' : 'Bonsoir'
  const p = prenom.trim()
  return p ? `${base}, ${p}` : base
}

export default function Accueil({ prenom, surRaccourci, modulesEteints = [], humeur = 'repos' }: {
  humeur?: HumeurRobot
  prenom: string
  surRaccourci: (texte: string) => void
  modulesEteints?: string[]
}) {
  const heure = new Date().getHours()
  return (
    <div className="accueil-hero">
      <RobotAccueil
        humeur={humeur}
        titre={<h1 className="accueil-salutation">{salutation(heure, prenom)}</h1>}
      />
      <div className="grille-cartes">
        {RACCOURCIS_ACCUEIL.filter(
          (r) => !r.module || !modulesEteints.includes(r.module),
        ).map((raccourci) => (
          <button
            key={raccourci.libelle}
            type="button"
            className="carte-raccourci monpc-lueur monpc-penche"
            aria-label={raccourci.libelle}
            onClick={() => surRaccourci(raccourci.texte)}
          >
            <Rond nom={raccourci.icone} />
            <span className="carte-titre">{raccourci.libelle}</span>
            <span className="carte-detail">{raccourci.detail}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

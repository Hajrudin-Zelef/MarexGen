// Accueil (lot 14f) : « Bonjour » / « Bonsoir » (selon l'heure locale, prénom seulement
// s'il est réglé) et 3 raccourcis arrondis qui remplissent la barre de saisie sans
// envoyer. Les anciennes cartes sont parties, pas leurs fonctions :
// « Nouvelle session » reste dans la colonne de gauche et /nouvelle,
// « Compacter le contexte » dans le panneau Contexte et /compact, les
// commandes / partout.
export interface RaccourciAccueil {
  libelle: string
  texte: string
}

// Libellés des boutons (brief) ; textes insérés dans la barre (précision 6).
export const RACCOURCIS_ACCUEIL: RaccourciAccueil[] = [
  { libelle: 'Chercher dans mes documents', texte: 'Cherche dans mes documents : ' },
  { libelle: 'Comparer des produits', texte: 'Compare ces produits : ' },
  { libelle: 'État de mon PC', texte: "Quel est l'état de mon PC ?" },
]

// « Bonjour » de 5 h à 18 h, sinon « Bonsoir » ; prénom vide = sans prénom.
export function salutation(heure: number, prenom: string): string {
  const base = heure >= 5 && heure < 18 ? 'Bonjour' : 'Bonsoir'
  const p = prenom.trim()
  return p ? `${base}, ${p}` : base
}

export default function Accueil({ prenom, surRaccourci }: {
  prenom: string
  surRaccourci: (texte: string) => void
}) {
  const heure = new Date().getHours()
  return (
    <div className="accueil-hero">
      <h1 className="accueil-salutation">{salutation(heure, prenom)}</h1>
      <div className="accueil-raccourcis">
        {RACCOURCIS_ACCUEIL.map((raccourci) => (
          <button
            key={raccourci.libelle}
            type="button"
            className="raccourci-arrondi"
            onClick={() => surRaccourci(raccourci.texte)}
          >
            {raccourci.libelle}
          </button>
        ))}
      </div>
    </div>
  )
}

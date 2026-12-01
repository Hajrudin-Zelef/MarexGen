// Accueil (spec §4.2) : bandeau de bienvenue + cartes de raccourcis. Les
// cartes ne cachent rien : deux remplissent la barre de saisie, deux
// déclenchent une commande visible (Nouvelle session, panneau Contexte).
interface AccueilProps {
  surRaccourci: (texte: string) => void
  surNouvelleSession: () => void
  surContexte: () => void
}

const RACCOURCIS = [
  { titre: 'Naviguer vers…', detail: 'Ouvrir une page avec le navigateur de SAM', texte: 'Naviguer vers ' },
  { titre: 'Retiens : …', detail: 'Ajouter un souvenir à la mémoire persistante', texte: 'Retiens : ' },
] as const

export default function Accueil({ surRaccourci, surNouvelleSession, surContexte }: AccueilProps) {
  return (
    <div className="accueil">
      <h2>MarexGen</h2>
      <p className="sous-titre-accueil">Chat · Code · Build · Innovate</p>
      <div className="grille-cartes">
        {RACCOURCIS.map((raccourci) => (
          <button
            key={raccourci.titre}
            type="button"
            className="carte-raccourci"
            onClick={() => surRaccourci(raccourci.texte)}
          >
            <span className="carte-titre">{raccourci.titre}</span>
            <span className="carte-detail">{raccourci.detail}</span>
          </button>
        ))}
        <button type="button" className="carte-raccourci" onClick={surNouvelleSession}>
          <span className="carte-titre">Nouvelle session</span>
          <span className="carte-detail">Repartir d&apos;une conversation vierge</span>
        </button>
        <button type="button" className="carte-raccourci" onClick={surContexte}>
          <span className="carte-titre">Compacter le contexte</span>
          <span className="carte-detail">Voir l&apos;état et compacter l&apos;historique</span>
        </button>
      </div>
    </div>
  )
}

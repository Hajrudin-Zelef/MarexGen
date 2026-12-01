// Panneau Modèles (spec §4.2 : ports de /modeles, /providers). La liste
// reflète l'ordre d'essai des slots du pont (pont:ok {modeles}, index 0 =
// prioritaire — même sémantique que /modeles du CLI) ; les autres restent en
// secours. Présentationnel : ChoisirModele est délégué à Chat.tsx.

// Modele : miroir exact de la réponse list_models de src/bridge.py
// ({label, fournisseur, prioritaire}), consommé aussi par la barre de saisie.
export interface Modele {
  label: string
  fournisseur: string
  prioritaire: boolean
}

interface ModelesProps {
  modeles: Modele[] | null
  surChoisir: (index: number) => void
}

export default function Modeles({ modeles, surChoisir }: ModelesProps) {
  if (!modeles) {
    return (
      <div className="contenu-panneau">
        <p className="panneau-vide">Chargement des modèles…</p>
      </div>
    )
  }
  return (
    <div className="contenu-panneau">
      <ul>
        {modeles.map((modele, index) => (
          <li key={`${modele.label}-${index}`}>
            <span className="item-texte">{modele.label}</span>
            <span className="fournisseur">{modele.fournisseur}</span>
            {modele.prioritaire && <span className="prioritaire">prioritaire</span>}
            <button type="button" className="bouton-choisir-modele" onClick={() => surChoisir(index)}>
              Choisir {modele.label}
            </button>
          </li>
        ))}
      </ul>
      <p className="detail-contexte">
        Ordre d&apos;essai : le slot prioritaire répond d&apos;abord, les autres restent en secours.
      </p>
    </div>
  )
}

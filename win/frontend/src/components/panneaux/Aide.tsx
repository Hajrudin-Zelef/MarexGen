// Panneau Aide (lot 4) : liste des commandes slash depuis le registre unique.
import { COMMANDES_SLASH } from '../../slash'

export default function Aide() {
  return (
    <div className="contenu-panneau">
      <p className="detail-contexte">
        Tape / dans la barre de saisie pour l’autocomplétion. // envoie un slash littéral.
      </p>
      <ul>
        {COMMANDES_SLASH.map((commande) => (
          <li key={commande.nom}>
            <span className="item-texte">{commande.usage}</span>
            <span className="detail-contexte">{commande.description}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

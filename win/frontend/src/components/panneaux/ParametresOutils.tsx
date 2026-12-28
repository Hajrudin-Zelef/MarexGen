// Paramètres > Outils (lot 19-2) : les 9 outils externes, Prêt ou
// Manque, et le bouton qui ouvre MarexGen-Tools (l'appli séparée qui
// les installe sans internet). MarexGen ne télécharge rien : si
// MarexGen-Tools n'est pas trouvé, on le dit simplement.
import { useEffect, useState } from 'react'
import { app } from '../../wails'
import { OUTILS, type OutilEtat } from '../../outils'

export default function ParametresOutils() {
  const [etats, setEtats] = useState<OutilEtat[] | null>(null)
  const [message, setMessage] = useState('')

  const charger = () => {
    void app
      .OutilsEtat()
      .then((r) => {
        const recus = Array.isArray(r?.outils) ? r.outils : []
        // Ordre d'affichage fixe ; un outil absent de la réponse est
        // montré « Manque » plutôt que de disparaître.
        setEtats(
          OUTILS.map(
            (o) =>
              recus.find((e) => e.id === o.id) ?? {
                ...o,
                pret: false,
                etat: 'Manque',
                chemin: '',
              },
          ),
        )
      })
      .catch(() =>
        setEtats(OUTILS.map((o) => ({ ...o, pret: false, etat: 'Manque', chemin: '' }))),
      )
  }

  useEffect(charger, [])

  const ouvrir = () => {
    setMessage('')
    void app
      .OuvrirMarexGenTools()
      .then((r) => {
        if (r?.erreur) setMessage(r.erreur)
        else setMessage('MarexGen-Tools est ouvert : installe les outils, puis ferme et rouvre MarexGen.')
      })
      .catch(() =>
        setMessage(
          "Demande le fichier MarexGen-Tools à la personne qui t'a donné MarexGen.",
        ),
      )
  }

  return (
    <section>
      <h3>Outils</h3>
      <p className="parametres-note">
        Ces outils aident SAM : micro, navigateur, vidéos, conversion de
        fichiers. Ils s'installent avec MarexGen-Tools, sans internet.
        MarexGen ne télécharge rien.
      </p>
      {!etats ? (
        <p className="panneau-vide">Chargement des outils…</p>
      ) : (
        <ul>
          {etats.map((o) => (
            <li key={o.id}>
              <span className="item-texte">{o.nom}</span>
              <span className="detail-contexte">
                {o.usage} — {o.pret ? 'Prêt' : 'Manque'}
              </span>
            </li>
          ))}
        </ul>
      )}
      <div className="parametres-champ">
        <button type="button" onClick={ouvrir}>
          Ouvrir MarexGen-Tools
        </button>
        <button type="button" onClick={charger}>
          Vérifier à nouveau
        </button>
        {message && (
          <p className="parametres-note" role="status">
            {message}
          </p>
        )}
      </div>
    </section>
  )
}

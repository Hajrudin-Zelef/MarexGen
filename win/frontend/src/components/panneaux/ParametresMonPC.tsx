// Paramètres > Mon PC (lot 16A, Gardien lot 16E) : une case par
// alerte « Mon PC », une par domaine du Gardien, plus une pour tout
// couper. État tenu par Go
// (<données>/systeme/reglages-alertes-sante.json), lu/écrit par
// bindings — le moteur doit les lire pont arrêté. Ces cases ne
// règlent que les alertes : une réparation du Gardien demande
// toujours un clic sur « Appliquer », jamais une alerte.
import { useEffect, useState } from 'react'
import { app } from '../../wails'
import { ALERTES_GARDIEN, ALERTES_MONPC, REGLAGES_ALERTES_DEFAUT } from '../../monpc'
import type { ReglagesAlertesSante } from '../../monpc'
import './monpc.css'

export default function ParametresMonPC() {
  const [reglages, setReglages] = useState<ReglagesAlertesSante | null>(null)
  const [erreur, setErreur] = useState('')

  useEffect(() => {
    let vivant = true
    app
      .MonPCReglagesAlertes()
      .then((r) => {
        if (vivant) setReglages(r ?? REGLAGES_ALERTES_DEFAUT)
      })
      .catch(() => {
        if (vivant) setReglages(REGLAGES_ALERTES_DEFAUT)
      })
    return () => {
      vivant = false
    }
  }, [])

  if (!reglages) {
    return <p className="parametres-note">Chargement des alertes Mon PC…</p>
  }

  function appliquer(suivant: ReglagesAlertesSante) {
    setErreur('')
    setReglages(suivant) // optimiste : la case répond tout de suite
    app
      .MonPCDefinirReglagesAlertes(suivant)
      .then((r) => {
        if (r) setReglages(r)
      })
      .catch(() => setErreur("Réglage non enregistré : l'application ne répond pas."))
  }

  return (
    <section>
      <h3>Mon PC</h3>
      <p className="parametres-note">
        Alertes de la page « Mon PC » (barre latérale) : une par cause et par
        jour, seulement pour les faits nouveaux. Une alerte ne répare jamais
        rien : le Gardien attend ton clic sur « Appliquer ».
      </p>
      <div className="parametres-champ">
        <label className="monpc-param-case">
          <input
            type="checkbox"
            checked={reglages.toutCouper}
            onChange={(e) => appliquer({ ...reglages, toutCouper: e.target.checked })}
          />
          <span>Tout couper (aucune alerte Mon PC)</span>
        </label>
        {ALERTES_MONPC.map((alerte) => (
          <label
            key={alerte.cle}
            className={`monpc-param-case${reglages.toutCouper ? ' desactivee' : ''}`}
          >
            <input
              type="checkbox"
              checked={reglages[alerte.cle]}
              disabled={reglages.toutCouper}
              onChange={(e) => appliquer({ ...reglages, [alerte.cle]: e.target.checked })}
            />
            <span>{alerte.libelle}</span>
          </label>
        ))}
        {reglages.toutCouper && (
          <p className="parametres-note">
            Toutes les alertes Mon PC sont coupées ; les cases gardent leurs
            réglages pour quand tu les réactiveras.
          </p>
        )}
        <p className="parametres-note">
          Alertes du Gardien du PC (une case par domaine, activées par
          défaut ; « Tout couper » les coupe aussi) :
        </p>
        {ALERTES_GARDIEN.map((alerte) => (
          <label
            key={alerte.cle}
            className={`monpc-param-case${reglages.toutCouper ? ' desactivee' : ''}`}
          >
            <input
              type="checkbox"
              checked={reglages[alerte.cle] ?? true}
              disabled={reglages.toutCouper}
              onChange={(e) => appliquer({ ...reglages, [alerte.cle]: e.target.checked })}
            />
            <span>{alerte.libelle}</span>
          </label>
        ))}
        <label className="monpc-param-case monpc-param-bilan">
          <input
            type="checkbox"
            checked={reglages.bilanSemaineBulle ?? true}
            onChange={(e) => appliquer({ ...reglages, bilanSemaineBulle: e.target.checked })}
          />
          <span>Bulle du bilan de la semaine (le lundi)</span>
        </label>
        {erreur && (
          <p className="parametres-note" role="alert">{erreur}</p>
        )}
      </div>
    </section>
  )
}

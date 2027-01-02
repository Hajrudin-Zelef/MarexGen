// Paramètres > Mon PC (lot 16A, Gardien lot 16E) et écran « Alertes » de
// la page Mon PC : une case par alerte « Mon PC », une par domaine du
// Gardien, plus une pour tout couper. Mêmes cases et mêmes réglages aux
// deux endroits, seule la présentation change (`page`). État tenu par Go
// (<données>/systeme/reglages-alertes-sante.json), lu/écrit par
// bindings — le moteur doit les lire pont arrêté. Ces cases ne
// règlent que les alertes : une réparation du Gardien demande
// toujours un clic sur « Appliquer », jamais une alerte.
import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { app } from '../../wails'
import { ALERTES_GARDIEN, ALERTES_MONPC, REGLAGES_ALERTES_DEFAUT } from '../../monpc'
import type { ReglagesAlertesSante } from '../../monpc'
import './monpc.css'
import OngletsVolet from './OngletsVolet'

export default function ParametresMonPC({ page = false, visible = true }: {
  page?: boolean // écran « Alertes » de Mon PC : cartes et interrupteurs
  visible?: boolean // page revenue à l'écran : réglages relus
}) {
  const [reglages, setReglages] = useState<ReglagesAlertesSante | null>(null)
  const [erreur, setErreur] = useState('')

  useEffect(() => {
    if (!visible) return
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
  }, [visible])

  if (!reglages) {
    return <p className={page ? 'monpc-petit' : 'parametres-note'}>Chargement des alertes Mon PC…</p>
  }
  const coupe = reglages.toutCouper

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

  const uneCase = (
    cle: keyof ReglagesAlertesSante, libelle: string, grisable = true, classe = '',
  ) => (
    <label
      key={cle}
      className={`monpc-param-case${classe}${grisable && coupe ? ' desactivee' : ''}`}
    >
      <input
        type="checkbox"
        role={page ? 'switch' : undefined}
        className={page ? 'monpc-inter' : undefined}
        checked={reglages[cle] ?? true}
        disabled={grisable && coupe}
        onChange={(e) => appliquer({ ...reglages, [cle]: e.target.checked })}
      />
      <span>{libelle}</span>
    </label>
  )
  const toutCouper = uneCase('toutCouper', 'Tout couper (aucune alerte Mon PC)', false)
  const alertes = ALERTES_MONPC.map((a) => uneCase(a.cle, a.libelle))
  const alertesGardien = ALERTES_GARDIEN.map((a) => uneCase(a.cle, a.libelle))
  const bilan = uneCase(
    'bilanSemaineBulle', 'Bulle du bilan de la semaine (le lundi)', false, page ? '' : ' monpc-param-bilan',
  )
  const noteCoupe = 'Toutes les alertes Mon PC sont coupées ; les cases gardent leurs ' +
    'réglages pour quand tu les réactiveras.'

  if (page) {
    const carte = (titre: string | null, contenu: ReactNode) => (
      <section className="monpc-carte">{titre && <h3>{titre}</h3>}{contenu}</section>
    )
    return (
      <div className="monpc-reglages">
        <h2 className="monpc-titre" tabIndex={-1}>Alertes Mon PC</h2>
        <p className="monpc-petit">
          Une par cause et par jour, seulement pour les faits nouveaux. Une alerte ne
          répare jamais rien : le Gardien attend ton clic sur « Appliquer ».
        </p>
        <div className="monpc-groupes">
          {carte(null, <>{toutCouper}{coupe && <p className="monpc-petit">{noteCoupe}</p>}</>)}
          {carte('Mon PC', alertes)}
          {carte('Gardien du PC', alertesGardien)}
          {carte('Bilan de la semaine', bilan)}
        </div>
        {erreur && <p role="alert">{erreur}</p>}
      </div>
    )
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
        {toutCouper}
        {coupe && <p className="parametres-note">{noteCoupe}</p>}
        {erreur && (
          <p className="parametres-note" role="alert">{erreur}</p>
        )}
      </div>
      <OngletsVolet
        volet="monpc"
        nom="Parties de Mon PC"
        onglets={[
          {
            id: 'alertes',
            nom: 'Alertes',
            contenu: (
              <>
                <div className="parametres-champ">{alertes}</div>
              </>
            ),
          },
          {
            id: 'gardien',
            nom: 'Gardien',
            contenu: (
              <>
                <p className="parametres-note">
                  Une case par domaine surveillé, activées par défaut.
                </p>
                <div className="parametres-champ">{alertesGardien}</div>
              </>
            ),
          },
          {
            id: 'bilan',
            nom: 'Bilan de la semaine',
            contenu: (
              <>
                <p className="parametres-note">
                  Ce bilan reste allumé même quand tu coupes les alertes.
                </p>
                <div className="parametres-champ">{bilan}</div>
              </>
            ),
          },
        ]}
      />
    </section>
  )
}

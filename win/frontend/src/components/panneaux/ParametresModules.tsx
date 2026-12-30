// Paramètres > Modules (lot 19-6) : la même liste qu'à l'installation
// (binding Go ModulesEtat, modules.json liste unique), un interrupteur
// par module, effet immédiat. Éteindre n'efface rien : « Tes données
// sont gardées. » Agenda avec rappels à venir et retrait de Chromium
// demandent confirmation avant. Les applis en plus passent par le
// bouton MarexGen-Tools existant.
import { useEffect, useState } from 'react'
import { app } from '../../wails'
import { formatPlace, type EtatModules, type ModuleInfo } from '../../modules'

interface Props {
  etat: EtatModules | null
  surEtat: (etat: EtatModules) => void
}

export default function ParametresModules({ etat, surEtat }: Props) {
  const [confirmationAgenda, setConfirmationAgenda] = useState(false)
  const [confirmationChromium, setConfirmationChromium] = useState(false)
  const [messageTools, setMessageTools] = useState('')
  const [enCours, setEnCours] = useState('')

  // Barre de téléchargement Chromium : relue chaque seconde pendant
  // le téléchargement (les événements modules:maj font le reste).
  const telechargement = etat?.chromium.telechargement === true
  useEffect(() => {
    if (!telechargement) return
    const minuteur = window.setInterval(() => {
      void app.ModulesEtat().then(surEtat).catch(() => undefined)
    }, 1000)
    return () => window.clearInterval(minuteur)
  }, [telechargement, surEtat])

  if (!etat || etat.modules.length === 0) {
    return (
      <section>
        <h3>Modules</h3>
        <p className="parametres-note">
          {etat?.erreur || 'Chargement des modules…'}
        </p>
      </section>
    )
  }

  const definir = async (id: string, allume: boolean) => {
    setEnCours(id)
    try {
      surEtat(await app.ModuleDefinir(id, allume))
    } finally {
      setEnCours('')
      setConfirmationAgenda(false)
      setConfirmationChromium(false)
    }
  }

  const basculer = (module: ModuleInfo) => {
    if (module.allume && module.id === 'agenda' && etat.rappels_a_venir > 0) {
      setConfirmationAgenda(true)
      return
    }
    if (
      module.allume && module.id === 'chromium' &&
      etat.chromium.present && !etat.chromium.telechargement
    ) {
      setConfirmationChromium(true)
      return
    }
    void definir(module.id, !module.allume)
  }

  const ouvrirTools = () => {
    setMessageTools('')
    void app
      .OuvrirMarexGenTools()
      .then((r) => {
        setMessageTools(
          r?.erreur ||
            'MarexGen-Tools est ouvert : installe les applis, puis ferme et rouvre MarexGen.',
        )
      })
      .catch(() =>
        setMessageTools(
          "Demande le fichier MarexGen-Tools à la personne qui t'a donné MarexGen.",
        ),
      )
  }

  const chromium = etat.chromium
  const moduleChromium = etat.modules.find((m) => m.id === 'chromium')

  return (
    <section>
      <h3>Modules</h3>
      <p className="parametres-note">
        Choisis ce que tu utilises. Un module éteint disparaît du menu et
        ne démarre plus. Tes données sont gardées : rallume-le quand tu
        veux, tu retrouves tout.
      </p>
      {etat.dev && (
        <p className="parametres-note">
          Dossier de développement : tout est allumé, les interrupteurs
          ne touchent à aucun fichier.
        </p>
      )}
      {etat.erreur && (
        <p className="parametres-note" role="alert">{etat.erreur}</p>
      )}
      <ul className="modules-liste">
        {etat.modules.map((module) => (
          <li key={module.id} className="modules-ligne">
            <div className="modules-texte">
              <span className="modules-nom">
                {module.nom}
                {module.place > 0 && (
                  <span className="modules-place">
                    {' '}· {formatPlace(module.place)}
                  </span>
                )}
              </span>
              <span className="modules-phrase">{module.phrase}</span>
              <span className="modules-contient">{module.contient}</span>
              {module.id === 'chromium' && (
                <span className="modules-chromium">
                  {chromium.telechargement ? (
                    <>
                      <span
                        className="modules-barre"
                        role="progressbar"
                        aria-label="Téléchargement de Chromium"
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={chromium.pourcent}
                      >
                        <span style={{ width: `${chromium.pourcent}%` }} />
                      </span>
                      <span>Téléchargement : {chromium.pourcent} %</span>
                      <button
                        type="button"
                        onClick={() => void app.ChromiumAnnuler().then(surEtat)}
                      >
                        Annuler
                      </button>
                    </>
                  ) : chromium.present ? (
                    <span>Installé · {formatPlace(chromium.taille)}</span>
                  ) : module.allume ? (
                    <>
                      <span>Pas encore téléchargé.</span>
                      <button
                        type="button"
                        disabled={enCours === 'chromium'}
                        onClick={() => void definir('chromium', true)}
                      >
                        Télécharger
                      </button>
                    </>
                  ) : (
                    <span>Pas installé.</span>
                  )}
                  {chromium.erreur && (
                    <span role="alert">{chromium.erreur}</span>
                  )}
                </span>
              )}
              {module.id === 'agenda' && confirmationAgenda && (
                <span className="modules-confirmation" role="alert">
                  {etat.rappels_a_venir === 1
                    ? '1 rappel ne sonnera plus.'
                    : `${etat.rappels_a_venir} rappels ne sonneront plus.`}
                  <button
                    type="button"
                    onClick={() => void definir('agenda', false)}
                  >
                    Éteindre
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmationAgenda(false)}
                  >
                    Annuler
                  </button>
                </span>
              )}
              {module.id === 'chromium' && confirmationChromium && (
                <span className="modules-confirmation" role="alert">
                  Retirer Chromium libère {formatPlace(chromium.taille)}.
                  Tes données sont gardées.
                  <button
                    type="button"
                    onClick={() => void definir('chromium', false)}
                  >
                    Retirer
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmationChromium(false)}
                  >
                    Annuler
                  </button>
                </span>
              )}
            </div>
            <button
              type="button"
              className="parametres-bascule modules-interrupteur"
              aria-pressed={module.allume}
              aria-label={`${module.nom} ${module.allume ? 'allumé' : 'éteint'}`}
              disabled={enCours === module.id}
              onClick={() => basculer(module)}
            >
              {module.allume ? 'Allumé' : 'Éteint'}
            </button>
          </li>
        ))}
      </ul>
      <div className="parametres-champ">
        <span className="parametres-label">Applis en plus</span>
        <p className="parametres-note">
          Hex, Browse, VLC et les autres s'installent avec
          MarexGen-Tools.
        </p>
        <button type="button" onClick={ouvrirTools}>
          Ouvrir MarexGen-Tools
        </button>
        {messageTools && <p className="parametres-note">{messageTools}</p>}
      </div>
      {moduleChromium && !moduleChromium.allume && !chromium.present && (
        <p className="parametres-note">
          Sans Chromium, SAM utilise Browse, ou Edge ou Chrome s'ils sont
          sur ton PC.
        </p>
      )}
    </section>
  )
}

// Paramètres > Présence (lot 16C) : activation, fréquence, pause,
// heures de nuit et une case par sorte de message. État tenu par Go,
// lu/écrit par bindings — le moteur doit les lire pont arrêté, comme
// les alertes Mon PC. Chaque changement est appliqué tout de suite
// (optimiste) puis relu depuis la réponse de Go, qui fait foi.
import { useEffect, useState } from 'react'
import { app } from '../../wails'
import {
  FREQUENCES_PRESENCE,
  REGLAGES_PRESENCE_DEFAUT,
  SORTES_PRESENCE,
  enPause,
  champVersHeure,
  heureVersChamp,
  libellePause,
  normaliserReglagesPresence,
} from '../../presence'
import type { ReglagesPresence } from '../../presence'
import '../presence.css'
import OngletsVolet from './OngletsVolet'

export default function ParametresPresence() {
  const [reglages, setReglages] = useState<ReglagesPresence | null>(null)
  const [erreur, setErreur] = useState('')
  // Brouillons des champs heure : une saisie incomplète (« 22: »)
  // reste affichée sans partir chez Go ; seule une heure valide
  // est enregistrée, puis le brouillon s'efface (état relu).
  const [brouillonDebut, setBrouillonDebut] = useState<string | null>(null)
  const [brouillonFin, setBrouillonFin] = useState<string | null>(null)

  useEffect(() => {
    let vivant = true
    app
      .PresenceReglages()
      .then((r) => {
        if (vivant) setReglages(normaliserReglagesPresence(r))
      })
      .catch(() => {
        if (vivant) setReglages(REGLAGES_PRESENCE_DEFAUT)
      })
    return () => {
      vivant = false
    }
  }, [])

  if (!reglages) {
    return <p className="parametres-note">Chargement de la présence…</p>
  }

  function appliquer(suivant: ReglagesPresence) {
    setErreur('')
    setReglages(suivant) // optimiste : le contrôle répond tout de suite
    app
      .PresenceDefinirReglages(suivant)
      .then((r) => {
        if (r) setReglages(normaliserReglagesPresence(r))
        setBrouillonDebut(null)
        setBrouillonFin(null)
      })
      .catch(() => setErreur("Réglage non enregistré : l'application ne répond pas."))
  }

  function pause(mode: '1h' | 'demain' | 'reprendre') {
    setErreur('')
    app
      .PresencePause(mode)
      .then((r) => {
        if (r) setReglages(normaliserReglagesPresence(r))
      })
      .catch(() => setErreur("Pause non enregistrée : l'application ne répond pas."))
  }

  const pauseEnCours = enPause(reglages)
  const inactif = !reglages.active
  const frequenceConnue = FREQUENCES_PRESENCE.some(
    (f) => f.minutes === reglages.frequenceMinutes,
  )

  return (
    <section>
      <h3>Présence</h3>
      <p className="parametres-note">
        De temps en temps, SAM laisse un petit message discret en bas de
        la fenêtre : une astuce, un rappel bien-être, un proverbe ou une
        info. Jamais pendant que SAM répond, t’écoute ou te parle, jamais
        la nuit, et la bulle ne prend jamais le clavier.
      </p>
      <div className="parametres-champ">
        <label className="presence-param-case">
          <input
            type="checkbox"
            checked={reglages.active}
            onChange={(e) => appliquer({ ...reglages, active: e.target.checked })}
          />
          <span>Présence de SAM activée</span>
        </label>
        {inactif && (
          <p className="parametres-note">
            La présence est coupée : aucun message ne s’affichera. Les
            réglages ci-dessous sont conservés pour la réactivation.
          </p>
        )}
      </div>

      {erreur && (
        <p className="parametres-note" role="alert">{erreur}</p>
      )}

      <OngletsVolet
        volet="presence"
        nom="Parties de Présence"
        onglets={[
          {
            id: 'messages',
            nom: 'Messages',
            contenu: (
              <>
      <div className="parametres-champ">
        <span className="parametres-label">Fréquence</span>
        <div className="parametres-segments" role="group" aria-label="Fréquence des messages">
          {FREQUENCES_PRESENCE.map((frequence) => (
            <button
              key={frequence.minutes}
              type="button"
              aria-pressed={reglages.frequenceMinutes === frequence.minutes}
              disabled={inactif}
              onClick={() => appliquer({ ...reglages, frequenceMinutes: frequence.minutes })}
            >
              {frequence.libelle}
            </button>
          ))}
        </div>
        {!frequenceConnue && (
          <p className="parametres-note">
            Fréquence actuelle : toutes les {reglages.frequenceMinutes} minutes.
          </p>
        )}
      </div>

      <div className="parametres-champ">
        <span className="parametres-label">Types de messages</span>
        {SORTES_PRESENCE.map((sorte) => (
          <label
            key={sorte.cle}
            className={`presence-param-case${inactif ? ' desactivee' : ''}`}
          >
            <input
              type="checkbox"
              checked={reglages[sorte.cle]}
              disabled={inactif}
              onChange={(e) => appliquer({ ...reglages, [sorte.cle]: e.target.checked })}
            />
            <span>{sorte.libelle}</span>
          </label>
        ))}
      </div>
              </>
            ),
          },
          {
            id: 'nuit',
            nom: 'Pause et nuit',
            contenu: (
              <>
      <div className="parametres-champ">
        <span className="parametres-label">Pause</span>
        <p className="parametres-note" role="status">
          {pauseEnCours ? (
            <span className="presence-param-etat-pause">{libellePause(reglages)}.</span>
          ) : (
            'Pas en pause.'
          )}
        </p>
        <div className="presence-param-pause">
          <button
            type="button"
            className="parametres-bascule"
            disabled={inactif}
            onClick={() => pause('1h')}
          >
            Pause 1 heure
          </button>
          <button
            type="button"
            className="parametres-bascule"
            disabled={inactif}
            onClick={() => pause('demain')}
          >
            Pause jusqu’à demain
          </button>
          <button
            type="button"
            className="parametres-bascule"
            disabled={inactif || !pauseEnCours}
            onClick={() => pause('reprendre')}
          >
            Reprendre maintenant
          </button>
        </div>
      </div>

      <div className="parametres-champ">
        <span className="parametres-label">Heures de nuit (aucun message)</span>
        <div className="presence-param-heures">
          <label className="presence-param-heure">
            <span>De</span>
            <input
              type="time"
              aria-label="Début de la nuit"
              value={brouillonDebut ?? heureVersChamp(reglages.nuitDebut)}
              disabled={inactif}
              onChange={(e) => {
                setBrouillonDebut(e.target.value)
                const heure = champVersHeure(e.target.value)
                if (heure !== null) {
                  appliquer({ ...reglages, nuitDebut: heure })
                }
              }}
              onBlur={() => setBrouillonDebut(null)}
            />
          </label>
          <label className="presence-param-heure">
            <span>à</span>
            <input
              type="time"
              aria-label="Fin de la nuit"
              value={brouillonFin ?? heureVersChamp(reglages.nuitFin)}
              disabled={inactif}
              onChange={(e) => {
                setBrouillonFin(e.target.value)
                const heure = champVersHeure(e.target.value)
                if (heure !== null) {
                  appliquer({ ...reglages, nuitFin: heure })
                }
              }}
              onBlur={() => setBrouillonFin(null)}
            />
          </label>
        </div>
      </div>
              </>
            ),
          },
        ]}
      />
    </section>
  )
}

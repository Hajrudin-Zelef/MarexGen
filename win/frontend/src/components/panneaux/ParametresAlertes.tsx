// Lot 18-4 A : Réglages > Alertes — rappels par défaut, échéances
// automatiques, alertes sur le téléphone avec ntfy (facultatif, coupé
// par défaut). État tenu par Go ; le jeton n'est jamais relu à l'écran.
import { useEffect, useRef, useState } from 'react'
import { app } from '../../wails'
import type { ReglagesAlertes } from '../../wails'
import OngletsVolet from './OngletsVolet'
import './agenda.css'

const TYPES: Array<[string, string]> = [
  ['rendez_vous', 'Rendez-vous et rappels'],
  ['echeances', 'Échéances et retards'],
  ['travail_termine', 'Travail de SAM terminé'],
  ['accord', 'SAM attend un accord'],
]

export default function ParametresAlertes() {
  const [reglages, setReglages] = useState<ReglagesAlertes | null>(null)
  const [jeton, setJeton] = useState('')
  const [message, setMessage] = useState('')
  const [erreur, setErreur] = useState('')
  // Saisie en cours, enregistrée en quittant le champ.
  const [minutesSaisies, setMinutesSaisies] = useState<string | null>(null)
  // Un enregistrement à la fois : Tester attend le jeton qu'on vient de
  // taper.
  const file = useRef<Promise<void>>(Promise.resolve())

  useEffect(() => {
    let vivant = true
    app.AlertesReglages()
      .then((r) => { if (vivant) setReglages(r) })
      .catch(() => setErreur("Alertes indisponibles hors de l'application de bureau."))
    return () => { vivant = false }
  }, [])

  if (!reglages) {
    return <p className="parametres-note">Chargement des alertes…</p>
  }

  function appliquer(suivant: ReglagesAlertes, jetonSaisi = '') {
    setErreur('')
    setReglages(suivant)
    file.current = file.current.then(() => enregistrer(suivant, jetonSaisi))
    return file.current
  }

  async function enregistrer(suivant: ReglagesAlertes, jetonSaisi: string) {
    const rep = await app.AlertesDefinirReglages({ ...suivant, jeton: jetonSaisi })
    if (rep.erreur) {
      setErreur(String(rep.erreur))
      return
    }
    if (rep.reglages) setReglages(rep.reglages as ReglagesAlertes)
    if (jetonSaisi) setJeton('')
  }

  const veille = reglages.rappels_defaut.find((r) => r.genre === 'veille')
  const minutes = reglages.rappels_defaut.find((r) => r.minutes !== undefined)

  function rappelsDefaut(veilleHeure: string | null, minutesAvant: string) {
    const specs: ReglagesAlertes['rappels_defaut'] = []
    if (veilleHeure) specs.push({ genre: 'veille', heure: veilleHeure })
    if (minutesAvant !== '') specs.push({ minutes: Number(minutesAvant) })
    void appliquer({ ...reglages!, rappels_defaut: specs })
  }

  return (
    <section className="parametres-alertes">
      <h3>Alertes</h3>
      <p className="parametres-note">
        Les alertes de l'agenda partent même si l'IA est coupée, hors ligne
        ou si le coffre est verrouillé. Mêmes heures de silence que
        Présence, sauf un rendez-vous marqué important.
      </p>
      {erreur && <p className="rappel-erreur" role="alert">{erreur}</p>}
      {message && <p role="status">{message}</p>}

      <OngletsVolet
        volet="alertes"
        nom="Parties des alertes"
        onglets={[
          {
            id: 'rappels',
            nom: 'Rappels',
            contenu: (
              <>
      <h4>Rappels par défaut</h4>
      <label className="agenda-case">
        <input
          type="checkbox"
          checked={Boolean(veille)}
          onChange={(e) => rappelsDefaut(
            e.target.checked ? (veille?.heure ?? '18:00') : null,
            minutes ? String(minutes.minutes) : '')}
        />
        La veille à
        <input
          type="time"
          aria-label="Heure du rappel de la veille"
          value={veille?.heure ?? '18:00'}
          disabled={!veille}
          onChange={(e) => rappelsDefaut(e.target.value,
            minutes ? String(minutes.minutes) : '')}
        />
      </label>
      <label className="parametres-champ">
        Minutes avant (vide = aucun)
        <input
          type="number"
          min={0}
          value={minutesSaisies ?? (minutes ? String(minutes.minutes) : '')}
          onChange={(e) => setMinutesSaisies(e.target.value)}
          onBlur={() => {
            if (minutesSaisies === null) return
            rappelsDefaut(veille?.heure ?? null, minutesSaisies)
            setMinutesSaisies(null)
          }}
        />
      </label>
              </>
            ),
          },
          {
            id: 'echeances',
            nom: 'Échéances et contrats',
            contenu: (
              <>
      <h4>Échéances automatiques</h4>
      {([
        ['auto_devis', "Fin de validité d'un devis"],
        ['auto_travail', 'Travail bloqué ou en cours depuis 7 jours'],
        ['auto_certification', 'Certification qui expire (60 et 15 jours avant)'],
        ['auto_rapport', 'Rapport de la semaine à faire'],
        ['auto_contrats', 'Contrats : visites, préavis, échéances, relevés'],
      ] as const).map(([cle, nom]) => (
        <label key={cle} className="agenda-case">
          <input
            type="checkbox"
            checked={reglages[cle] !== false}
            onChange={(e) => void appliquer({ ...reglages, [cle]: e.target.checked })}
          />
          {nom}
        </label>
      ))}

      <h4>Contrats : jours avant</h4>
      {([
        ['contrats_visite_jours', 'Visite (puis la veille)', 7],
        ['contrats_preavis_jours', 'Limite de préavis', 30],
        ['contrats_echeance_jours', 'Échéance de paiement', 30],
        ['contrats_releve_jours', 'Relevé de compteur (0 = le jour même)', 0],
      ] as const).map(([cle, nom, defaut]) => (
        <label key={cle} className="parametres-champ">
          {nom}
          <input
            type="number"
            min={0}
            max={365}
            value={reglages[cle] ?? defaut}
            onChange={(e) => setReglages({
              ...reglages,
              [cle]: Math.max(0, Math.min(365, Number(e.target.value) || 0)),
            })}
            onBlur={() => void appliquer(reglages)}
          />
        </label>
      ))}
              </>
            ),
          },
          {
            id: 'telephone',
            nom: 'Téléphone',
            contenu: (
              <>
      <h4>Alertes sur le téléphone (ntfy)</h4>
      <p className="parametres-note">
        Facultatif, coupé par défaut. Mets l'adresse de ton serveur ntfy,
        le canal et le jeton, puis clique sur Tester. Les messages sont
        courts et sans détail : jamais de client, montant ni contenu de
        document. Aucun accord ne se donne depuis le téléphone.
      </p>
      <label className="agenda-case">
        <input
          type="checkbox"
          checked={reglages.ntfy_actif}
          onChange={(e) => void appliquer({ ...reglages, ntfy_actif: e.target.checked })}
        />
        Envoyer les alertes sur mon téléphone
      </label>
      <label className="parametres-champ">
        Adresse du serveur
        <input
          value={reglages.ntfy_serveur}
          placeholder="https://ntfy.exemple.fr"
          onChange={(e) => setReglages({ ...reglages, ntfy_serveur: e.target.value })}
          onBlur={() => void appliquer(reglages)}
        />
      </label>
      <label className="parametres-champ">
        Canal
        <input
          value={reglages.ntfy_canal}
          placeholder="un canal long et imprévisible"
          onChange={(e) => setReglages({ ...reglages, ntfy_canal: e.target.value })}
          onBlur={() => void appliquer(reglages)}
        />
      </label>
      <label className="parametres-champ">
        Jeton {reglages.jeton_present ? '(déjà enregistré, chiffré)' : '(si ton serveur en demande un)'}
        <input
          type="password"
          value={jeton}
          autoComplete="off"
          onChange={(e) => setJeton(e.target.value)}
          onBlur={() => { if (jeton) void appliquer(reglages, jeton) }}
        />
      </label>
      {reglages.jeton_present && (
        <button type="button" onClick={() => void appliquer(reglages, '__effacer__')}>
          Retirer le jeton
        </button>
      )}
      {reglages.avertissement && (
        <p className="rappel-erreur" role="alert">{reglages.avertissement}</p>
      )}
      {TYPES.map(([cle, nom]) => (
        <label key={cle} className="agenda-case">
          <input
            type="checkbox"
            checked={reglages.types[cle] !== false}
            onChange={(e) => void appliquer({
              ...reglages,
              types: { ...reglages.types, [cle]: e.target.checked },
            })}
          />
          {nom}
        </label>
      ))}
      <label className="agenda-case">
        <input
          type="checkbox"
          checked={reglages.ntfy_avec_titre}
          onChange={(e) => void appliquer({ ...reglages, ntfy_avec_titre: e.target.checked })}
        />
        Ajouter le titre dans le message (décoché = message sans détail)
      </label>
      <div className="volet-boutons">
        <button
          type="button"
          className="bouton-panneau"
          onClick={() => {
            setMessage('')
            setErreur('')
            void file.current.then(() => app.AlertesTester()).then((rep) => {
              if (rep.erreur) setErreur(String(rep.erreur))
              else setMessage(String(rep.message ?? 'Test envoyé.'))
              if (rep.reglages) setReglages(rep.reglages as ReglagesAlertes)
            })
          }}
        >
          Tester
        </button>
      </div>
      {reglages.programmation_verifiee && !reglages.programmation_ok && (
        <p className="parametres-note">
          Ce serveur ne sait pas annuler une alerte programmée : rien
          n'est programmé d'avance, les alertes partent seulement quand
          le PC est allumé.
        </p>
      )}
      <p className="parametres-note">
        Si tu changes un rendez-vous sans internet, l'ancienne alerte
        peut quand même arriver.
      </p>
              </>
            ),
          },
        ]}
      />
    </section>
  )
}

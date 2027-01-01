import { formaterTailleMAJ } from '../mise-a-jour'
import { heureRappel } from '../rappels'
import { app } from '../wails'
import type { useTour } from './useTour'
import type { usePages } from './usePages'
import type { useEtats } from './useEtats'
import type { useActions } from './useActions'

export function creerAvis(p: ReturnType<typeof useTour> & ReturnType<typeof usePages> & ReturnType<typeof useEtats> & ReturnType<typeof useActions>) {
  const { alertesAgenda, carteApplis, changerParametre, envoyerMessage, etatMaj, migrationFermee,
  modulesEteints, ouvrirSectionParametres, ouvrirVolet, parametres, pontEpuise, rappelsDus,
  recherchesSpontanees, relance, setAlertesAgenda, setCarteApplis, setEtatMaj, setMigrationFermee,
  setOuvrirLiensSignal, setPontEpuise, setRappelsDus, setRecherchesSpontanees, setRelance } = p
  // Montrée dans le chat, ou au-dessus d'une page pleine (« Reporter »
  // depuis la bulle Windows ouvre l'Agenda).
  const banniereAlertes = alertesAgenda.length > 0 && !modulesEteints.includes('agenda') && (
          <div className="proposition-tache" role="status">
            {alertesAgenda.slice(0, 3).map((a) => (
              <div key={a.id}>
                <span>
                  Alerte : <strong>{a.titre}</strong>
                  {a.en_retard ? ' (en retard)' : a.manque ? ' (manquée)' : ''}
                </span>
                <div className="volet-boutons">
                  {a.source === 'liens' ? (
                    <>
                      <button type="button"
                        onClick={() => {
                          setAlertesAgenda((avant) => avant.filter((x) => x.id !== a.id))
                          setOuvrirLiensSignal((n) => n + 1)
                          ouvrirVolet('actualites')
                        }}>
                        Ouvrir les liens
                      </button>
                      <button type="button"
                        aria-label={`Plus tard : ${a.titre}`}
                        onClick={() => {
                          void app.AgendaAlerteAction(a.id, 'reporter-60')
                          setAlertesAgenda((avant) => avant.filter((x) => x.id !== a.id))
                        }}>
                        Plus tard
                      </button>
                    </>
                  ) : ([
                    ['fait', 'Fait'],
                    ['reporter-10', 'Reporter 10 min'],
                    ['reporter-60', 'Reporter 1 h'],
                    ['reporter-demain', 'Demain matin'],
                  ] as const).map(([action, nom]) => (
                    <button key={action} type="button"
                      aria-label={`${nom} : ${a.titre}`}
                      onClick={() => {
                        void app.AgendaAlerteAction(a.id, action)
                        setAlertesAgenda((avant) => avant.filter((x) => x.id !== a.id))
                      }}>
                      {nom}
                    </button>
                  ))}
                </div>
              </div>
            ))}
            {alertesAgenda.length > 3 && (
              <span>… et {alertesAgenda.length - 3} de plus dans l'agenda.</span>
            )}
            <div className="volet-boutons">
              <button type="button" className="bouton-continuer"
                onClick={() => ouvrirVolet('agenda')}>
                Ouvrir
              </button>
              <button type="button" onClick={() => setAlertesAgenda([])}>
                Fermer
              </button>
            </div>
          </div>
        )

  // Lot 19-37 : ces avis se montrent sur l'Accueil quand il est affiché, sinon
  // dans le chat ; jamais aux deux endroits.
  const avisHaut = (
      <>
        {etatMaj.message_a_jour && (
          <div className="bandeau-maj" role="status">
            <span className="bandeau-maj-texte">
              {etatMaj.message_a_jour}
              {(etatMaj.nouveautes_montrees ?? []).length > 0 &&
                ` Nouveautés : ${(etatMaj.nouveautes_montrees ?? []).join(' ')}`}
            </span>
            <button
              type="button"
              onClick={() => {
                if (typeof app.MiseAJourNouveautesVues === 'function') {
                  void app.MiseAJourNouveautesVues().then(setEtatMaj)
                }
              }}
            >
              Fermer
            </button>
          </div>
        )}
        {etatMaj.bandeau && (
          <div className="bandeau-maj" role="status">
            <span className="bandeau-maj-texte">
              Une mise à jour est prête
              {etatMaj.taille > 0 ? ` (${formaterTailleMAJ(etatMaj.taille)})` : ''}
              {etatMaj.telechargement
                ? ` — téléchargement ${formaterTailleMAJ(etatMaj.recu)}…`
                : ''}
              {etatMaj.erreur ? ` ${etatMaj.erreur}` : ''}
            </span>
            <button type="button" onClick={() => ouvrirSectionParametres('mises-a-jour')}>
              Voir
            </button>
            {etatMaj.telechargement ? (
              <button
                type="button"
                onClick={() => {
                  if (typeof app.MiseAJourAnnuler === 'function') {
                    void app.MiseAJourAnnuler().then(setEtatMaj)
                  }
                }}
              >
                Annuler
              </button>
            ) : etatMaj.sam_en_cours && !etatMaj.attente_sam ? (
              <button
                type="button"
                onClick={() => {
                  if (typeof app.MiseAJourAppliquer === 'function') {
                    void app.MiseAJourAppliquer(true).then(setEtatMaj)
                  }
                }}
              >
                Attendre la fin, puis mettre à jour
              </button>
            ) : (
              <button
                type="button"
                disabled={etatMaj.attente_sam}
                onClick={() => {
                  if (typeof app.MiseAJourAppliquer === 'function') {
                    void app.MiseAJourAppliquer(false).then(setEtatMaj)
                  }
                }}
              >
                {etatMaj.attente_sam ? 'Après le travail de SAM…' : 'Mettre à jour'}
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                if (typeof app.MiseAJourPlusTard === 'function') {
                  void app.MiseAJourPlusTard().then(setEtatMaj)
                }
              }}
            >
              Plus tard
            </button>
          </div>
        )}
        {relance !== null && (
          <div className="bandeau-crash" role="alert">
            {pontEpuise ? (
              <>
                <span>L’agent s’est arrêté après {relance} tentatives — la session est sauvegardée.</span>
                <button
                  type="button"
                  onClick={() => {
                    void app.RelancerPont()
                    setPontEpuise(false)
                    setRelance(null)
                  }}
                >
                  Relancer l’agent
                </button>
              </>
            ) : (
              <span>SAM a redémarré (essai {relance}). Ta conversation a été rechargée.</span>
            )}
            <button type="button" onClick={() => setRelance(null)}>
              Fermer
            </button>
          </div>
        )}
      </>
  )
  const avisMilieu = (
      <>
        {parametres.permission_migration === true && !migrationFermee && (
          <div className="bandeau-migration" role="status">
            <span>{'SAM travaille maintenant tout seul. Il te demande seulement avant de supprimer, modifier un de tes fichiers, envoyer ou payer.'}</span>
            <button
              type="button"
              onClick={() => {
                changerParametre('permission', 'lecture')
                setMigrationFermee(true)
              }}
            >
              Revenir à Plan
            </button>
            <button
              type="button"
              aria-label="Fermer"
              onClick={() => setMigrationFermee(true)}
            >
              ✕
            </button>
          </div>
        )}
        {carteApplis?.visible && (
          <div className="carte-spontanee carte-applis" role="status">
            <p className="carte-spontanee-texte">
              <strong>{carteApplis.titre}</strong>
            </p>
            <p className="carte-spontanee-texte">{carteApplis.message}</p>
            {carteApplis.peut_reprendre && (
              <div className="volet-boutons">
                <button
                  type="button"
                  className="bouton-continuer"
                  onClick={() => {
                    void app.LancerApplisChoisies(true)
                      .then(setCarteApplis).catch(() => undefined)
                  }}
                >
                  Installer maintenant
                </button>
              </div>
            )}
          </div>
        )}
      </>
  )
  const avisRecherches = (
      <>
        {recherchesSpontanees.map((r) => (
          <div key={r.id} className="carte-spontanee">
            <p className="carte-spontanee-texte">
              {r.sujet ? `Tu parlais de ${r.sujet}, j’ai trouvé ceci : ` : ''}
              {r.texte}
            </p>
            {r.sources.length > 0 && (
              <ul className="carte-spontanee-sources">
                {r.sources.map((src) => (
                  <li key={src.url}>
                    <a
                      href={src.url}
                      onClick={(e) => {
                        e.preventDefault()
                        void app.OuvrirLien(src.url)
                      }}
                    >
                      {src.titre}
                    </a>
                  </li>
                ))}
              </ul>
            )}
            <div className="volet-boutons">
              <button
                type="button"
                className="bouton-continuer"
                onClick={() => {
                  setRecherchesSpontanees((avant) => avant.filter((x) => x.id !== r.id))
                  ouvrirVolet(null)
                  const liens = r.sources.map((src) => src.url).join(' ')
                  envoyerMessage(
                    `Parlons de ${r.sujet || 'ta recherche'} : ${r.texte}${liens ? ` Sources : ${liens}` : ''}`,
                  )
                }}
              >
                En parler
              </button>
              <button
                type="button"
                onClick={() => {
                  setRecherchesSpontanees((avant) => avant.filter((x) => x.id !== r.id))
                  void app.RechercheSpontaneeRefuser(r.id)
                }}
              >
                Pas intéressé
              </button>
            </div>
          </div>
        ))}
      </>
  )
  const avisRappels = (
      <>
        {rappelsDus.length > 0 && (
          <div className="proposition-tache" role="status">
            <span>
              {rappelsDus.length === 1 ? 'Rappel' : `${rappelsDus.length} rappels`} :{' '}
              {rappelsDus.map((r, i) => (
                <span key={r.id}>
                  {i > 0 && ' · '}
                  <strong>{r.texte}</strong> ({heureRappel(r.quand)}
                  {r.manque ? ', manqué' : ''})
                </span>
              ))}
            </span>
            <div className="volet-boutons">
              <button
                type="button"
                className="bouton-continuer"
                onClick={() => ouvrirVolet('rappels')}
              >
                Voir dans Agenda &gt; Rappels
              </button>
              <button type="button" onClick={() => setRappelsDus([])}>
                Fermer
              </button>
            </div>
          </div>
        )}
      </>
  )

  // La discussion à reprendre : celle qui est ouverte, sinon la plus récente.
  return { avisHaut, avisMilieu, avisRappels, avisRecherches, banniereAlertes }
}

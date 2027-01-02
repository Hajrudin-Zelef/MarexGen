// Paramètres > Actualités (lot 17) : interrupteur général, une case par
// source rangée par sujet avec son état et son logo (20 px), ajout d'un
// flux testé avant d'être gardé, retrait des seuls flux manuels,
// « Remettre la liste d'origine ». État tenu par Go
// (<données>/actualites/), lu/écrit par bindings.
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { app } from '../../wails'
import {
  CATEGORIES_AJOUT,
  ETAT_ACTU_VIDE,
  LIBELLES_SUJET,
  ONGLETS,
  etatSource,
} from '../../actualites'
import type { EtatActu } from '../../actualites'
import { LogoSource } from './Actualites'
import OngletsVolet from './OngletsVolet'
import './actualites.css'

export default function ParametresActualites() {
  const [etat, setEtat] = useState<EtatActu | null>(null)
  const [adresse, setAdresse] = useState('')
  const [categorie, setCategorie] = useState('tech')
  const [erreur, setErreur] = useState('')
  const [ajoutEnCours, setAjoutEnCours] = useState(false)
  const [confirmationReset, setConfirmationReset] = useState(false)
  const [maintenant] = useState(() => Date.now())

  useEffect(() => {
    let vivant = true
    app
      .ActualitesEtat()
      .then((e) => {
        if (vivant) setEtat(e ?? ETAT_ACTU_VIDE)
      })
      .catch(() => {
        if (vivant) setEtat(ETAT_ACTU_VIDE)
      })
    return () => {
      vivant = false
    }
  }, [])

  if (!etat) {
    return <p className="parametres-note">Chargement des actualités…</p>
  }

  function appliquer(promesse: Promise<EtatActu>) {
    promesse.then((e) => setEtat(e)).catch(() => undefined)
  }

  function ajouter(evenement: FormEvent) {
    evenement.preventDefault()
    if (!adresse.trim() || ajoutEnCours) return
    setErreur('')
    setAjoutEnCours(true)
    app
      .ActualitesAjouterSource(adresse.trim(), categorie)
      .then((r) => {
        setEtat(r.etat)
        if (r.erreur) {
          setErreur(r.erreur)
        } else {
          setAdresse('')
        }
      })
      .catch(() => setErreur("Ajout impossible : l'application ne répond pas."))
      .finally(() => setAjoutEnCours(false))
  }

  const sujets = ONGLETS.filter((o) => o.id !== 'tout' && o.id !== 'blogs')

  return (
    <section>
      <h3>Actualités</h3>
      <p className="parametres-note">
        Les nouvelles arrivent toutes seules dans « Actualités » (barre
        latérale), relevées toutes les 10 minutes. Aucun modèle n'est
        appelé pour les afficher.
      </p>
      <div className="parametres-champ">
        <button
          type="button"
          className="parametres-bascule"
          aria-pressed={etat.actif}
          onClick={() => appliquer(app.ActualitesDefinirActif(!etat.actif))}
        >
          Actualités
        </button>
        <p className="parametres-note">
          {etat.actif
            ? 'Relevé actif. Éteint : plus aucun relevé.'
            : 'Éteint : aucun relevé, les articles en cache restent.'}
        </p>
      </div>

      {erreur && <p className="parametres-note" role="alert">{erreur}</p>}
      <OngletsVolet
        volet="actualites"
        nom="Parties des actualités"
        onglets={[
          {
            id: 'sources',
            nom: 'Sources',
            contenu: (
              <>
      {sujets.map((sujet) => {
        const sources = etat.sources.filter((s) => s.sujet === sujet.id)
        if (sources.length === 0) return null
        const sousSujets = [...new Set(sources.map((s) => s.sousSujet ?? ''))]
        return (
          <div key={sujet.id}>
            <h4>{sujet.nom}</h4>
            {sousSujets.map((sous) => (
              <div key={sous}>
                {sous && <p className="parametres-note">{LIBELLES_SUJET[sous] ?? sous}</p>}
                <div className="sources-grille">
                  {sources.filter((s) => (s.sousSujet ?? '') === sous).map((source) => (
                    <div key={source.id} className={`source-carte${source.actif ? ' allumee' : ''}`}>
                      <label>
                        <input
                          type="checkbox"
                          checked={source.actif}
                          onChange={(e) =>
                            appliquer(app.ActualitesSourceActif(source.id, e.target.checked))
                          }
                        />
                        <LogoSource source={source} taille={30} />
                        <span className="volet-ligne-texte">
                          <span>
                            <span className="actu-param-nom">{source.nom}</span>
                            {source.en && <span className="actu-en">EN</span>}
                          </span>
                          <small>{etatSource(source, maintenant)}</small>
                        </span>
                      </label>
                      {source.manuel && (
                        <button
                          type="button"
                          className="actu-param-retirer"
                          aria-label={`Retirer ${source.nom}`}
                          onClick={() => {
                            app
                              .ActualitesRetirerSource(source.id)
                              .then((r) => {
                                setEtat(r.etat)
                                if (r.erreur) setErreur(r.erreur)
                              })
                              .catch(() => undefined)
                          }}
                        >
                          Retirer
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )
      })}

      <p className="parametres-note">
        Les blogs se choisissent dans Actualités &gt; Blogs &gt; Choisir mes blogs.
      </p>

      <div className="parametres-champ">
        <button
          type="button"
          onClick={() => {
            if (!confirmationReset) {
              setConfirmationReset(true)
              return
            }
            setConfirmationReset(false)
            appliquer(app.ActualitesReinitialiserSources())
          }}
          onBlur={() => setConfirmationReset(false)}
        >
          {confirmationReset
            ? 'Confirmer : flux ajoutés retirés, cases recochées'
            : "Remettre la liste d'origine"}
        </button>
      </div>
              </>
            ),
          },
          {
            id: 'ajouter',
            nom: 'Ajouter un site',
            contenu: (
              <>
      <div className="parametres-champ">
        <span className="parametres-label">Ajouter un flux</span>
        <form className="actu-param-ajout" onSubmit={ajouter}>
          <input
            type="url"
            aria-label="Adresse du flux RSS ou Atom"
            placeholder="https://exemple.fr/feed"
            value={adresse}
            onChange={(e) => setAdresse(e.target.value)}
          />
          <select
            aria-label="Sujet du flux"
            value={categorie}
            onChange={(e) => setCategorie(e.target.value)}
          >
            {CATEGORIES_AJOUT.map((c) => (
              <option key={c.id} value={c.id}>
                {c.nom}
              </option>
            ))}
          </select>
          <button type="submit" className="bouton-panneau" disabled={!adresse.trim() || ajoutEnCours}>
            {ajoutEnCours ? 'Test du flux…' : 'Tester et ajouter'}
          </button>
        </form>
      </div>
              </>
            ),
          },
          {
            id: 'lecture',
            nom: 'Lecture et rappel',
            contenu: (
              <>
      <div className="parametres-champ">
        <button
          type="button"
          className="parametres-bascule"
          aria-pressed={etat.reglagesLecture?.garderCorpus ?? true}
          onClick={() =>
            appliquer(
              app.ActualitesDefinirReglagesLecture(
                !(etat.reglagesLecture?.garderCorpus ?? true),
                etat.reglagesLecture?.rappelSoir ?? true,
                etat.reglagesLecture?.rappelHeure ?? '18:00',
              ),
            )
          }
        >
          Garder les articles lus dans le corpus
        </button>
        <p className="parametres-note">
          {(etat.reglagesLecture?.corpusNombre ?? 0)} article(s) gardé(s)
          {etat.reglagesLecture?.corpusTaille
            ? ` · ${Math.max(1, Math.round(etat.reglagesLecture.corpusTaille / 1024))} Ko`
            : ''}
          . SAM peut les retrouver dans Mémoire &gt; Corpus.
        </p>
        {etat.reglagesLecture?.demandeCorpus && (
          <p className="parametres-note" role="status">
            Créer un sous-dossier « actualites » dans ton dossier de corpus ?{' '}
            <button type="button" onClick={() => appliquer(app.ActualitesRepondreCorpus(true))}>
              Oui
            </button>{' '}
            <button type="button" onClick={() => appliquer(app.ActualitesRepondreCorpus(false))}>
              Non
            </button>
          </p>
        )}
      </div>
      <div className="parametres-champ">
        <button
          type="button"
          className="parametres-bascule"
          aria-pressed={etat.reglagesLecture?.rappelSoir ?? true}
          onClick={() =>
            appliquer(
              app.ActualitesDefinirReglagesLecture(
                etat.reglagesLecture?.garderCorpus ?? true,
                !(etat.reglagesLecture?.rappelSoir ?? true),
                etat.reglagesLecture?.rappelHeure ?? '18:00',
              ),
            )
          }
        >
          Rappel du soir pour les liens à envoyer
        </button>
        <p className="parametres-note">
          Un seul rappel par jour, seulement s’il reste des liens.{' '}
          <label>
            Heure{' '}
            <input
              type="time"
              aria-label="Heure du rappel du soir"
              value={etat.reglagesLecture?.rappelHeure ?? '18:00'}
              onChange={(e) =>
                appliquer(
                  app.ActualitesDefinirReglagesLecture(
                    etat.reglagesLecture?.garderCorpus ?? true,
                    etat.reglagesLecture?.rappelSoir ?? true,
                    e.target.value || '18:00',
                  ),
                )
              }
            />
          </label>
        </p>
      </div>
              </>
            ),
          },
        ]}
      />
    </section>
  )
}

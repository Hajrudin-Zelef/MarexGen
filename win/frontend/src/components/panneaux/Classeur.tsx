// Lot 19-20 : volet Mémoire > Classeur — fiches communes à toutes les
// discussions. La personne lit, corrige, efface, renomme, rend privée ou
// récupère chaque fiche (corbeille 30 jours). Aucun mot technique à l'écran.
import { useCallback, useEffect, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { app } from '../../wails'
import { BarrePages, ChoixAffichage, useListe } from '../Listes'
import { formaterDateListe } from '../../listes'
import {
  CLASSEUR_VIDE,
  TEXTE_CLASSEUR_VIDE,
  nomRayon,
  normaliserEtatClasseur,
  normaliserFiche,
  type EtatClasseur,
  type FicheClasseur,
} from '../../classeur'
import './classeur.css'

interface ClasseurProps {
  ficheDemandee?: string | null
  surFicheDemandeeConsommee?: () => void
  messageLimite?: string
  surFermerLimite?: () => void
  version?: number
}

type ReponseClasseur = Record<string, unknown> & { erreur?: string }

async function appelClasseur(nom: string, ...args: unknown[]): Promise<ReponseClasseur> {
  const appDyn = app as unknown as Record<string, unknown>
  const methode = appDyn[nom]
  if (typeof methode !== 'function') {
    return { erreur: 'Le classeur ne répond pas pour le moment.' }
  }
  try {
    const rep = await Promise.resolve(
      (methode as (...a: unknown[]) => unknown).apply(app, args),
    )
    return rep && typeof rep === 'object' ? (rep as ReponseClasseur) : { erreur: 'Réponse vide du classeur.' }
  } catch {
    return { erreur: 'Le classeur ne répond pas pour le moment.' }
  }
}

function dateAujourdhui(): string {
  return new Date().toISOString().slice(0, 10)
}

export default function Classeur({
  ficheDemandee = null,
  surFicheDemandeeConsommee,
  messageLimite = '',
  surFermerLimite,
  version = 0,
}: ClasseurProps) {
  const [etat, setEtat] = useState<EtatClasseur>(() => ({ ...CLASSEUR_VIDE, fiches: [], rayons: [], corbeille: [] }))
  const [recherche, setRecherche] = useState('')
  const [rayon, setRayon] = useState('')
  const [fiche, setFiche] = useState<FicheClasseur | null>(null)
  const [erreur, setErreur] = useState('')
  const [edition, setEdition] = useState<{ index: number; texte: string; origine: string; date: string } | null>(null)
  const [renommage, setRenommage] = useState('')
  const [confirmationFiche, setConfirmationFiche] = useState<string | null>(null)
  const [enCours, setEnCours] = useState(false)

  const chargerListe = useCallback(async () => {
    const rep = await appelClasseur('ClasseurLister', recherche, rayon)
    if (rep.erreur) {
      setErreur(String(rep.erreur))
      return
    }
    setErreur('')
    setEtat(normaliserEtatClasseur(rep))
  }, [recherche, rayon])

  useEffect(() => {
    void chargerListe()
  }, [chargerListe, version])

  const ouvrirFiche = useCallback(async (cle: string) => {
    const rep = await appelClasseur('ClasseurLire', cle)
    if (rep.erreur) {
      setErreur(String(rep.erreur))
      return
    }
    const lue = normaliserFiche(rep.fiche)
    if (!lue) {
      setErreur('Fiche illisible.')
      return
    }
    setErreur('')
    setFiche(lue)
    setRenommage(lue.titre)
    setEdition(null)
    setConfirmationFiche(null)
  }, [])

  useEffect(() => {
    if (!ficheDemandee) return
    void ouvrirFiche(ficheDemandee)
    surFicheDemandeeConsommee?.()
  }, [ficheDemandee, ouvrirFiche, surFicheDemandeeConsommee])

  function appliquerFiche(rep: ReponseClasseur): boolean {
    if (rep.erreur) {
      setErreur(String(rep.erreur))
      return false
    }
    const maj = normaliserFiche(rep.fiche)
    if (!maj) {
      setErreur('Réponse du classeur illisible.')
      return false
    }
    setErreur('')
    setFiche(maj)
    setRenommage(maj.titre)
    return true
  }

  async function corrigerFait(evenement: FormEvent<HTMLFormElement>) {
    evenement.preventDefault()
    if (!fiche || !edition || enCours) return
    const texte = edition.texte.trim()
    if (!texte) {
      setErreur('Écris le fait à corriger.')
      return
    }
    setEnCours(true)
    const rep = await appelClasseur(
      'ClasseurCorriger', fiche.cle, edition.index, texte,
      edition.origine, edition.date || dateAujourdhui(),
    )
    setEnCours(false)
    if (appliquerFiche(rep)) {
      setEdition(null)
      void chargerListe()
    }
  }

  async function supprimerFait(index: number) {
    if (!fiche || enCours) return
    setEnCours(true)
    const rep = await appelClasseur('ClasseurFaitSupprimer', fiche.cle, index)
    setEnCours(false)
    if (appliquerFiche(rep)) {
      setEdition(null)
      void chargerListe()
    }
  }

  async function renommerFiche() {
    if (!fiche || enCours) return
    const titre = renommage.trim()
    if (!titre) {
      setErreur('Écris un titre pour la fiche.')
      return
    }
    setEnCours(true)
    const rep = await appelClasseur('ClasseurRenommer', fiche.cle, titre)
    setEnCours(false)
    if (appliquerFiche(rep)) void chargerListe()
  }

  async function basculerPrivee() {
    if (!fiche || enCours) return
    setEnCours(true)
    const rep = await appelClasseur('ClasseurPrivee', fiche.cle, !fiche.privee)
    setEnCours(false)
    if (appliquerFiche(rep)) void chargerListe()
  }

  function auClicSupprimerFiche() {
    if (!fiche) return
    if (confirmationFiche === fiche.cle) {
      setConfirmationFiche(null)
      void supprimerFiche()
    } else {
      setConfirmationFiche(fiche.cle)
    }
  }

  async function supprimerFiche() {
    if (!fiche || enCours) return
    setEnCours(true)
    const rep = await appelClasseur('ClasseurSupprimer', fiche.cle)
    setEnCours(false)
    if (rep.erreur) {
      setErreur(String(rep.erreur))
      return
    }
    setErreur('')
    setFiche(null)
    setEdition(null)
    void chargerListe()
  }

  async function restaurer(corbeille: string) {
    if (enCours) return
    setEnCours(true)
    const rep = await appelClasseur('ClasseurRestaurer', corbeille)
    setEnCours(false)
    if (rep.erreur) {
      setErreur(String(rep.erreur))
      return
    }
    setErreur('')
    void chargerListe()
  }

  function auClavierConfirmation(evenement: KeyboardEvent<HTMLButtonElement>) {
    if (evenement.key === 'Escape') setConfirmationFiche(null)
  }

  const etatListe = useListe('classeur', etat.fiches, {
    cleFiltre: `${recherche}|${rayon}`,
  })

  const classeurVide = etat.rayons.length === 0 && etat.fiches.length === 0 &&
    !recherche.trim() && !rayon

  return (
    <div className="classeur">
      {messageLimite && (
        <div className="classeur-limite" role="status">
          <span>{messageLimite}</span>
          {surFermerLimite && (
            <button type="button" aria-label="Fermer le message" onClick={surFermerLimite}>×</button>
          )}
        </div>
      )}
      {erreur && <p className="classeur-erreur" role="alert">{erreur}</p>}

      {!fiche ? (
        <>
          <div className="documents-filtres classeur-filtres">
            <input
              type="search"
              aria-label="Rechercher dans le classeur"
              placeholder="Rechercher…"
              value={recherche}
              onChange={(e) => setRecherche(e.target.value)}
            />
            <ChoixAffichage
              affichage={etatListe.affichage}
              surChoix={etatListe.setAffichage}
              etat={etatListe}
              libelle="Affichage du classeur"
            />
          </div>

          {!classeurVide && (
            <div className="classeur-rayons" role="group" aria-label="Rayons du classeur">
              <button
                type="button"
                aria-pressed={rayon === ''}
                onClick={() => setRayon('')}
              >
                Tous
              </button>
              {etat.rayons.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  aria-pressed={rayon === r.id}
                  onClick={() => setRayon(rayon === r.id ? '' : r.id)}
                >
                  {r.nom} ({r.nombre})
                </button>
              ))}
            </div>
          )}

          {classeurVide && <p className="panneau-vide">{TEXTE_CLASSEUR_VIDE}</p>}
          {!classeurVide && etatListe.total === 0 && (
            <p className="panneau-vide">Aucune fiche pour cette recherche.</p>
          )}

          {!classeurVide && etatListe.total > 0 && (
            etatListe.affichage === 'detail' ? (
              <div className="liste-detail-zone">
                <table className="liste-detail">
                  <thead>
                    <tr>
                      <th>Titre</th>
                      <th>Rayon</th>
                      <th>Date</th>
                      <th>Faits</th>
                    </tr>
                  </thead>
                  <tbody>
                    {etatListe.affiches.map((f) => (
                      <tr key={f.cle}>
                        <td>
                          <button
                            type="button"
                            className="classeur-fiche-lien"
                            onClick={() => void ouvrirFiche(f.cle)}
                          >
                            {f.titre}
                          </button>
                          {f.privee && <span className="classeur-privee-badge">Privée</span>}
                        </td>
                        <td>{nomRayon(f.rayon)}</td>
                        <td>{formaterDateListe(f.maj)}</td>
                        <td>{f.nb_faits}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <ul className="classeur-liste">
                {etatListe.affiches.map((f) => (
                  <li key={f.cle}>
                    <button
                      type="button"
                      className="classeur-fiche-lien"
                      onClick={() => void ouvrirFiche(f.cle)}
                    >
                      {f.titre}
                    </button>
                    {f.privee && <span className="classeur-privee-badge">Privée</span>}
                    <span className="classeur-fiche-meta">
                      {nomRayon(f.rayon)} · {formaterDateListe(f.maj)}
                    </span>
                  </li>
                ))}
              </ul>
            )
          )}

          <BarrePages etat={etatListe} libelle="Pages du classeur" />

          {etat.corbeille.length > 0 && (
            <section className="classeur-corbeille" aria-label="Corbeille du classeur">
              <h3>Corbeille (30 jours)</h3>
              <ul>
                {etat.corbeille.map((c) => (
                  <li key={c.id}>
                    <span>{c.titre}</span>
                    <span className="classeur-fiche-meta">
                      {c.jours_restants > 0 ? `encore ${c.jours_restants} jour${c.jours_restants > 1 ? 's' : ''}` : 'dernier jour'}
                    </span>
                    <button
                      type="button"
                      aria-label={`Récupérer ${c.titre}`}
                      disabled={enCours}
                      onClick={() => void restaurer(c.id)}
                    >
                      Récupérer
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      ) : (
        <div className="classeur-fiche">
          <div className="classeur-fiche-entete">
            <button
              type="button"
              onClick={() => {
                setFiche(null)
                setEdition(null)
                setConfirmationFiche(null)
                void chargerListe()
              }}
            >
              ← Retour au classeur
            </button>
            <span className="classeur-rayon-badge">{nomRayon(fiche.rayon)}</span>
          </div>
          <h3>{fiche.titre}</h3>

          <div className="classeur-fiche-actions">
            <button
              type="button"
              aria-pressed={fiche.privee}
              className={fiche.privee ? 'actif' : undefined}
              onClick={() => void basculerPrivee()}
            >
              Privée : jamais envoyée à l'IA
            </button>
            <button
              type="button"
              className={confirmationFiche === fiche.cle ? 'classeur-danger' : undefined}
              onClick={auClicSupprimerFiche}
              onKeyDown={auClavierConfirmation}
              onBlur={() => {
                if (confirmationFiche === fiche.cle) setConfirmationFiche(null)
              }}
            >
              {confirmationFiche === fiche.cle ? 'Confirmer ?' : 'Effacer la fiche'}
            </button>
          </div>

          <div className="classeur-renommage">
            <label htmlFor="classeur-nouveau-titre">Renommer la fiche</label>
            <input
              id="classeur-nouveau-titre"
              aria-label="Nouveau titre de la fiche"
              value={renommage}
              maxLength={200}
              onChange={(e) => setRenommage(e.target.value)}
            />
            <button
              type="button"
              disabled={enCours || !renommage.trim() || renommage.trim() === fiche.titre}
              onClick={() => void renommerFiche()}
            >
              Renommer
            </button>
          </div>

          {fiche.faits.length === 0 && (
            <p className="panneau-vide">Aucun fait dans cette fiche.</p>
          )}
          <ul className="classeur-faits">
            {fiche.faits.map((fait) => (
              <li key={fait.index}>
                {edition && edition.index === fait.index ? (
                  <form className="classeur-edition" onSubmit={corrigerFait}>
                    <textarea
                      aria-label="Texte du fait"
                      value={edition.texte}
                      maxLength={300}
                      rows={3}
                      onChange={(e) => setEdition({ ...edition, texte: e.target.value })}
                    />
                    <div className="classeur-edition-reglages">
                      <label>
                        Origine
                        <select
                          aria-label="Origine du fait"
                          value={edition.origine}
                          onChange={(e) => setEdition({ ...edition, origine: e.target.value })}
                        >
                          <option value="dit">dit</option>
                          <option value="constaté">constaté</option>
                        </select>
                      </label>
                      <label>
                        Date
                        <input
                          type="date"
                          aria-label="Date du fait"
                          value={edition.date}
                          onChange={(e) => setEdition({ ...edition, date: e.target.value })}
                        />
                      </label>
                    </div>
                    <div className="classeur-edition-boutons">
                      <button type="submit" className="bouton-panneau" disabled={enCours}>
                        Enregistrer
                      </button>
                      <button type="button" onClick={() => setEdition(null)}>
                        Annuler
                      </button>
                    </div>
                  </form>
                ) : (
                  <>
                    <div className="classeur-fait-entete">
                      <span className="classeur-fait-date">
                        {formaterDateListe(fait.date)} · {fait.origine}
                      </span>
                      <span className="classeur-fait-actions">
                        <button
                          type="button"
                          aria-label={`Corriger le fait ${fait.index + 1}`}
                          onClick={() => {
                            setEdition({
                              index: fait.index,
                              texte: fait.texte,
                              origine: fait.origine,
                              date: fait.date || dateAujourdhui(),
                            })
                            setErreur('')
                          }}
                        >
                          Corriger
                        </button>
                        <button
                          type="button"
                          aria-label={`Effacer le fait ${fait.index + 1}`}
                          disabled={enCours}
                          onClick={() => void supprimerFait(fait.index)}
                        >
                          Effacer
                        </button>
                      </span>
                    </div>
                    <p className="classeur-fait-texte">{fait.texte}</p>
                  </>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

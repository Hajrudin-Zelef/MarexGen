// Lot 19-20 : volet Mémoire > Classeur — fiches communes à toutes les
// discussions. La personne lit, corrige, efface, renomme, rend privée ou
// récupère chaque fiche (corbeille 30 jours). Aucun mot technique à l'écran.
import { useCallback, useEffect, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { app } from '../../wails'
import { BarrePages, useListe } from '../Listes'
import { Icone } from './monpc-dessins'
import {
  CLASSEUR_VIDE,
  TEXTE_CLASSEUR_VIDE,
  compterNotes,
  iconeRayon,
  jourClasseur,
  nomRayon,
  normaliserEtatClasseur,
  normaliserFiche,
  phraseOrigine,
  type EtatClasseur,
  type FicheClasseur,
  type ResumeFicheClasseur,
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
  // null : le titre se lit ; une chaîne : il est en cours de changement.
  const [renommage, setRenommage] = useState<string | null>(null)
  const [confirmationFiche, setConfirmationFiche] = useState<string | null>(null)
  const [confirmationNote, setConfirmationNote] = useState<number | null>(null)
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
    setRenommage(null)
    setEdition(null)
    setConfirmationFiche(null)
    setConfirmationNote(null)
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
    setConfirmationNote(null)
    setRenommage(null)
    return true
  }

  async function corrigerFait(evenement: FormEvent<HTMLFormElement>) {
    evenement.preventDefault()
    if (!fiche || !edition || enCours) return
    const texte = edition.texte.trim()
    if (!texte) {
      setErreur('Écris la note à corriger.')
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

  async function renommerFiche(evenement: FormEvent<HTMLFormElement>) {
    evenement.preventDefault()
    if (!fiche || enCours || renommage === null) return
    const titre = renommage.trim()
    if (!titre) {
      setErreur('Écris un titre pour la fiche.')
      return
    }
    if (titre === fiche.titre) {
      setRenommage(null)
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
    if (evenement.key !== 'Escape') return
    setConfirmationFiche(null)
    setConfirmationNote(null)
  }

  function auClicEffacerNote(index: number) {
    if (confirmationNote === index) {
      setConfirmationNote(null)
      void supprimerFait(index)
    } else {
      setConfirmationNote(index)
    }
  }

  function retourListe() {
    setFiche(null)
    setEdition(null)
    setRenommage(null)
    setConfirmationFiche(null)
    setConfirmationNote(null)
    setErreur('')
    void chargerListe()
  }

  const etatListe = useListe('classeur', etat.fiches, {
    cleFiltre: `${recherche}|${rayon}`,
  })

  const classeurVide = etat.rayons.length === 0 && etat.fiches.length === 0 &&
    !recherche.trim() && !rayon

  const totalFiches = etat.rayons.reduce((n, r) => n + r.nombre, 0)
  // Rangées par rayon, comme de vrais intercalaires ; un seul rayon choisi
  // ou une recherche en cours : une liste simple suffit.
  const groupes = etat.rayons
    .map((r) => ({ ...r, fiches: etatListe.affiches.filter((f) => f.rayon === r.id) }))
    .filter((g) => g.fiches.length > 0)

  const ligne = (f: ResumeFicheClasseur) => (
    <li key={f.cle}>
      <button
        type="button"
        className="classeur-ligne"
        aria-label={f.titre}
        onClick={() => void ouvrirFiche(f.cle)}
      >
        <span className="classeur-ligne-texte">
          <span className="classeur-ligne-titre">
            {f.titre}
            {f.privee && (
              <span className="classeur-badge-privee"><Icone nom="securite" taille={12} /> Privée</span>
            )}
          </span>
          {f.apercu && <span className="classeur-ligne-apercu">{f.apercu}</span>}
        </span>
        <span className="classeur-ligne-meta">
          <span>{jourClasseur(f.maj)}</span>
          <span>{compterNotes(f.nb_faits)}</span>
        </span>
        <span className="classeur-chevron" aria-hidden="true">›</span>
      </button>
    </li>
  )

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
          {classeurVide ? (
            <div className="classeur-vide">
              <span className="classeur-tuile grande" data-rayon="divers"><Icone nom="notes" taille={26} /></span>
              <h3>Ton classeur est vide</h3>
              <p>{TEXTE_CLASSEUR_VIDE}</p>
              <p className="classeur-exemple">
                Essaie dans une discussion : « Retiens que ce fournisseur livre en 3 semaines. »
              </p>
            </div>
          ) : (
            <>
              <p className="classeur-intro">
                Ce que SAM a appris avec toi. Il relit la bonne fiche tout seul quand tu en as besoin.
              </p>
              <label className="classeur-recherche">
                <Icone nom="verif" taille={18} />
                <input
                  type="search"
                  aria-label="Rechercher dans le classeur"
                  placeholder="Chercher un matériel, une panne, un client…"
                  value={recherche}
                  onChange={(e) => setRecherche(e.target.value)}
                />
              </label>
              <div className="classeur-rayons" role="group" aria-label="Rayons du classeur">
                <button
                  type="button"
                  aria-label={`Tout (${totalFiches})`}
                  aria-pressed={rayon === ''}
                  onClick={() => setRayon('')}
                >
                  Tout <span className="classeur-compte">{totalFiches}</span>
                </button>
                {etat.rayons.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    aria-label={`${r.nom} (${r.nombre})`}
                    aria-pressed={rayon === r.id}
                    onClick={() => setRayon(rayon === r.id ? '' : r.id)}
                  >
                    <Icone nom={iconeRayon(r.id)} taille={15} />
                    {r.nom} <span className="classeur-compte">{r.nombre}</span>
                  </button>
                ))}
              </div>
              {etatListe.total === 0 && (
                <p className="panneau-vide">Aucune fiche trouvée. Essaie un autre mot.</p>
              )}
            </>
          )}

          {etatListe.total > 0 && (
            <div className="classeur-groupes">
              {groupes.map((g) => (
                <section key={g.id} className="classeur-groupe" aria-label={g.nom}>
                  <h3>
                    <span className="classeur-tuile" data-rayon={g.id}>
                      <Icone nom={iconeRayon(g.id)} taille={17} />
                    </span>
                    {g.nom}
                  </h3>
                  <ul>{g.fiches.map(ligne)}</ul>
                </section>
              ))}
            </div>
          )}

          <BarrePages etat={etatListe} libelle="Pages du classeur" />

          {etat.corbeille.length > 0 && (
            <details className="classeur-corbeille">
              <summary>
                <Icone nom="bas" taille={15} />
                Corbeille <span className="classeur-compte">{etat.corbeille.length}</span>
              </summary>
              <p>Une fiche effacée reste ici 30 jours, puis disparaît.</p>
              <ul>
                {etat.corbeille.map((c) => (
                  <li key={c.id}>
                    <span className="classeur-corbeille-titre">{c.titre}</span>
                    <span className="classeur-discret">
                      {c.jours_restants > 0 ? `encore ${c.jours_restants} jour${c.jours_restants > 1 ? 's' : ''}` : 'dernier jour'}
                    </span>
                    <button
                      type="button"
                      className="classeur-bouton"
                      aria-label={`Récupérer ${c.titre}`}
                      disabled={enCours}
                      onClick={() => void restaurer(c.id)}
                    >
                      Récupérer
                    </button>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </>
      ) : (
        <article className="classeur-fiche">
          <button type="button" className="classeur-retour" onClick={retourListe}>
            <span aria-hidden="true">‹</span> Toutes les fiches
          </button>

          <header className="classeur-fiche-tete">
            <span className="classeur-tuile grande" data-rayon={fiche.rayon}>
              <Icone nom={iconeRayon(fiche.rayon)} taille={24} />
            </span>
            <div className="classeur-fiche-nom">
              {renommage === null ? (
                <h3>{fiche.titre}</h3>
              ) : (
                <form className="classeur-renommage" onSubmit={renommerFiche}>
                  <input
                    aria-label="Nouveau titre de la fiche"
                    value={renommage}
                    maxLength={200}
                    autoFocus
                    onChange={(e) => setRenommage(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Escape') setRenommage(null)
                    }}
                  />
                  <button type="submit" className="classeur-bouton principal" disabled={enCours || !renommage.trim()}>
                    Enregistrer le titre
                  </button>
                  <button type="button" className="classeur-bouton" onClick={() => setRenommage(null)}>
                    Annuler
                  </button>
                </form>
              )}
              <p className="classeur-discret">
                {nomRayon(fiche.rayon)}, {compterNotes(fiche.faits.length)}, modifiée {/^\d/.test(jourClasseur(fiche.maj)) ? 'le ' : ''}{jourClasseur(fiche.maj)}
              </p>
            </div>
            {renommage === null && (
              <button type="button" className="classeur-bouton" onClick={() => setRenommage(fiche.titre)}>
                Renommer
              </button>
            )}
          </header>

          <section className="classeur-notes" aria-label="Ce que SAM a noté">
            <h4>Ce que SAM a noté</h4>
            {fiche.faits.length === 0 && (
              <p className="panneau-vide">Il n'y a plus de note dans cette fiche. Tu peux l'effacer.</p>
            )}
            <ul>
              {fiche.faits.map((fait) => (
                <li key={fait.index}>
                  {edition && edition.index === fait.index ? (
                    <form className="classeur-edition" onSubmit={corrigerFait}>
                      <textarea
                        aria-label="Texte de la note"
                        value={edition.texte}
                        maxLength={300}
                        rows={3}
                        autoFocus
                        onChange={(e) => setEdition({ ...edition, texte: e.target.value })}
                      />
                      <div className="classeur-edition-reglages">
                        <label>
                          D'où ça vient
                          <select
                            aria-label="Origine de la note"
                            value={edition.origine}
                            onChange={(e) => setEdition({ ...edition, origine: e.target.value })}
                          >
                            <option value="dit">Je l'ai dit</option>
                            <option value="constaté">SAM l'a constaté</option>
                          </select>
                        </label>
                        <label>
                          Date
                          <input
                            type="date"
                            aria-label="Date de la note"
                            value={edition.date}
                            onChange={(e) => setEdition({ ...edition, date: e.target.value })}
                          />
                        </label>
                      </div>
                      <div className="classeur-boutons">
                        <button type="submit" className="classeur-bouton principal" disabled={enCours}>
                          Enregistrer
                        </button>
                        <button type="button" className="classeur-bouton" onClick={() => setEdition(null)}>
                          Annuler
                        </button>
                      </div>
                    </form>
                  ) : (
                    <>
                      <p className="classeur-note-texte">{fait.texte}</p>
                      <div className="classeur-note-pied">
                        <span className="classeur-discret">
                          {phraseOrigine(fait.origine)} {/^\d/.test(jourClasseur(fait.date)) ? 'le ' : ''}{jourClasseur(fait.date)}
                        </span>
                        <span className="classeur-boutons">
                          <button
                            type="button"
                            className="classeur-bouton leger"
                            aria-label={`Corriger la note ${fait.index + 1}`}
                            onClick={() => {
                              setEdition({
                                index: fait.index,
                                texte: fait.texte,
                                origine: fait.origine,
                                date: fait.date || dateAujourdhui(),
                              })
                              setConfirmationNote(null)
                              setErreur('')
                            }}
                          >
                            Corriger
                          </button>
                          <button
                            type="button"
                            className={`classeur-bouton leger${confirmationNote === fait.index ? ' danger' : ''}`}
                            aria-label={confirmationNote === fait.index
                              ? `Confirmer l'effacement de la note ${fait.index + 1}`
                              : `Effacer la note ${fait.index + 1}`}
                            disabled={enCours}
                            onClick={() => auClicEffacerNote(fait.index)}
                            onKeyDown={auClavierConfirmation}
                            onBlur={() => setConfirmationNote(null)}
                          >
                            {confirmationNote === fait.index ? 'Oui, effacer' : 'Effacer'}
                          </button>
                        </span>
                      </div>
                    </>
                  )}
                </li>
              ))}
            </ul>
          </section>

          <section className="classeur-reglages" aria-label="Réglages de la fiche">
            <div>
              <div>
                <strong id="classeur-privee">Fiche privée</strong>
                <p className="classeur-discret">
                  {fiche.privee
                    ? "Activé : SAM n'envoie jamais cette fiche à l'IA. Il ne peut donc pas s'en servir."
                    : "Désactivé : SAM envoie cette fiche à l'IA quand elle est utile pour te répondre."}
                </p>
              </div>
              <button
                type="button"
                role="switch"
                className="classeur-interrupteur"
                aria-labelledby="classeur-privee"
                aria-checked={fiche.privee}
                disabled={enCours}
                onClick={() => void basculerPrivee()}
              />
            </div>
            <div>
              <div>
                <strong>Effacer la fiche</strong>
                <p className="classeur-discret">Tu pourras la récupérer pendant 30 jours.</p>
              </div>
              <button
                type="button"
                className={`classeur-bouton${confirmationFiche === fiche.cle ? ' danger' : ''}`}
                aria-label={confirmationFiche === fiche.cle ? "Confirmer l'effacement de la fiche" : 'Effacer la fiche'}
                disabled={enCours}
                onClick={auClicSupprimerFiche}
                onKeyDown={auClavierConfirmation}
                onBlur={() => setConfirmationFiche(null)}
              >
                {confirmationFiche === fiche.cle ? 'Oui, effacer' : 'Effacer'}
              </button>
            </div>
          </section>
        </article>
      )}
    </div>
  )
}

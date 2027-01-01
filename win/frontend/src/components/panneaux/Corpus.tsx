// Panneau Corpus (lots 11 et 11b) : dossier actif (par défaut <données>/rag/
// avec ses tiroirs, ou dossier choisi), état de l'index, comptages par
// sous-dossier, erreurs et PDF scannés, Réindexer, Ouvrir le dossier, et une
// zone pour tester une recherche (choix du sous-dossier, Tous par défaut).
// Présentationnel : l'état vient du pont (pont:ok {corpus},
// pont:corpus_indexe), les actions délèguent à Chat.tsx.
import { useState } from 'react'
import type { FormEvent } from 'react'
import { dateLisible } from '../../corpus'
import type { EtatCollectes, EtatCorpus, ResultatCorpus } from '../../corpus'

const milliers = (n: number) => n.toLocaleString('fr-FR')

function MesCollectes({ etat, actives, surActiver }: {
  etat: EtatCollectes; actives: boolean; surActiver: (actives: boolean) => void
}) {
  return (
    <section className="corpus-collectes" aria-label="Mes collectes">
      <div>
        <strong>Mes collectes</strong>
        <p>
          {!actives
            ? 'SAM ne s’en sert pas.'
            : etat.enCours && !etat.prete
              ? `Première préparation… ${etat.total > 0 ? `${milliers(etat.total - etat.reste)} fiches sur ${milliers(etat.total)}` : ''}`
              : etat.prete
                ? `${milliers(etat.fiches)} fiches${etat.derniere ? `, mises à jour le ${dateLisible(etat.derniere)}` : ''}${etat.enCours ? ' (mise à jour en cours)' : ''}`
                : 'Préparation dans une minute.'}
        </p>
        {actives && etat.erreur && !etat.enCours && (
          <p className="corpus-erreur">{etat.erreur}. SAM garde la copie actuelle.</p>
        )}
      </div>
      <button type="button" className="parametres-bascule" aria-pressed={actives} onClick={() => surActiver(!actives)}>
        SAM s’en sert
      </button>
    </section>
  )
}

interface CorpusProps {
  collectesActives: boolean
  surCollectes: (actives: boolean) => void
  dossier: string // réglage corpus_dossier ('' = dossier par défaut)
  etat: EtatCorpus | null
  resultats: ResultatCorpus[] | null
  surChoisirDossier: () => void
  surRevenirDefaut: () => void
  surOuvrirDossier: () => void
  surReindexer: () => void
  surChercher: (question: string, dossier: string) => void
  surEffacer: () => void
}

export default function Corpus({ collectesActives, surCollectes, dossier, etat, resultats, surChoisirDossier, surRevenirDefaut, surOuvrirDossier, surReindexer, surChercher, surEffacer }: CorpusProps) {
  const [question, setQuestion] = useState('')
  const [sousDossier, setSousDossier] = useState('')
  const [deplie, setDeplie] = useState<number | null>(null)

  function chercher(evenement: FormEvent) {
    evenement.preventDefault()
    if (question.trim()) surChercher(question.trim(), sousDossier)
  }

  const actif = etat?.dossier || dossier
  const parDefaut = !dossier

  return (
    <div className="contenu-panneau panneau-corpus">
      <div className="corpus-haut">
      {etat?.collectes && (
        <MesCollectes etat={etat.collectes} actives={collectesActives} surActiver={surCollectes} />
      )}
      <p className="corpus-aide">
        Range tes documents dans les tiroirs du dossier (technique, procedures, clients,
        rag-interne, corpus) : MarexGen lit tes PDF, Word (.docx), Markdown et textes
        (sous-dossiers compris) et l’agent y cherche avant de répondre. Tout reste sur ton PC.
      </p>
      <p className="corpus-dossier">
        {actif ? (
          <>
            Dossier {parDefaut ? 'par défaut' : 'choisi'} : <strong title={actif}>{actif}</strong>
          </>
        ) : (
          'Dossier par défaut (en attente du pont).'
        )}
      </p>
      <div className="volet-boutons">
        <button type="button" className="bouton-continuer" onClick={surOuvrirDossier} disabled={!actif}>
          Ouvrir le dossier
        </button>
        <button type="button" onClick={surChoisirDossier}>
          Choisir un dossier…
        </button>
        <button type="button" onClick={surReindexer} disabled={etat?.enCours}>
          Réindexer
        </button>
        {!parDefaut && (
          <button type="button" onClick={surRevenirDefaut}>
            Revenir au dossier par défaut
          </button>
        )}
      </div>
      {etat?.erreur && (
        <p className="corpus-erreur" role="alert">
          {etat.erreur}
        </p>
      )}
      {etat && (
        <div className="corpus-etat" role="status">
          {etat.enCours ? (
            <p>Indexation en cours…</p>
          ) : etat.aJour ? (
            <p>
              {etat.fichiers} {etat.fichiers > 1 ? 'documents' : 'document'}, {etat.morceaux} {etat.morceaux > 1 ? 'morceaux' : 'morceau'}
              {etat.derniere ? ` — mis à jour le ${dateLisible(etat.derniere)}` : ''}
            </p>
          ) : (
            !etat.erreur && <p>En attente de la première indexation.</p>
          )}
          {etat.aJour && etat.sousDossiers.length > 0 && (
            <ul className="corpus-sous-dossiers">
              {etat.sousDossiers.map((s) => (
                <li key={s.nom}>
                  {s.nom} : {s.fichiers} {s.fichiers > 1 ? 'documents' : 'document'}, {s.morceaux} {s.morceaux > 1 ? 'morceaux' : 'morceau'}
                </li>
              ))}
            </ul>
          )}
          {etat.aJour && etat.erreurs > 0 && (
            <details>
              <summary>{etat.erreurs} fichier(s) non lu(s)</summary>
              <ul>
                {etat.listeErreurs.map((e) => (
                  <li key={e.fichier}>
                    <span className="item-texte">
                      {e.fichier} : {e.erreur}
                    </span>
                  </li>
                ))}
              </ul>
            </details>
          )}
          {etat.aJour && etat.pagesScannees > 0 && (
            <details>
              <summary>
                {etat.pagesScannees} page(s) scannée(s) sans texte, non lue(s)
              </summary>
              <ul>
                {etat.fichiersScannes.map((f) => (
                  <li key={f.fichier}>
                    <span className="item-texte">
                      {f.fichier} : {f.pages} page(s)
                    </span>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
      <form onSubmit={chercher}>
        <label htmlFor="test-corpus">Tester une recherche</label>
        <input
          id="test-corpus"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ex. : bourrage copieur Canon"
        />
        <label htmlFor="test-corpus-dossier">Sous-dossier</label>
        <select
          id="test-corpus-dossier"
          value={sousDossier}
          onChange={(e) => setSousDossier(e.target.value)}
        >
          <option value="">Tous</option>
          {(etat?.sousDossiers ?? [])
            .filter((s) => s.nom !== '(racine)')
            .map((s) => (
              <option key={s.nom} value={s.nom}>
                {s.nom}
              </option>
            ))}
        </select>
        <button type="submit" className="bouton-panneau" disabled={!question.trim()}>
          Chercher
        </button>
        <button
          type="button"
          className="bouton-panneau"
          onClick={() => {
            setQuestion('')
            setDeplie(null)
            surEffacer()
          }}
        >
          Effacer
        </button>
      </form>
      </div>
      <div className="corpus-resultats-zone">
      {resultats !== null &&
        (resultats.length === 0 ? (
          <p className="panneau-vide">Rien trouvé.</p>
        ) : (
          <div className="corpus-cartes">
            {resultats.map((r, i) => {
              const nom = r.fichier.replace(/\\/g, '/').split('/').pop() ?? r.fichier
              const ouvert = deplie === i
              return (
                <article key={`${r.fichier}-${i}`} className="corpus-carte">
                  <button
                    type="button"
                    className="corpus-carte-tete"
                    title={r.fichier}
                    aria-expanded={ouvert}
                    onClick={() => setDeplie(ouvert ? null : i)}
                  >
                    <strong>{nom}</strong>
                    <span className="corpus-etiquette">{r.dossier}</span>
                    {r.page ? (
                      <span className="corpus-etiquette">page {r.page}</span>
                    ) : r.section ? (
                      <span className="corpus-etiquette">{r.section}</span>
                    ) : null}
                  </button>
                  <p className={ouvert ? 'corpus-extrait complet' : 'corpus-extrait'}>{r.extrait}</p>
                </article>
              )
            })}
          </div>
        ))}
      </div>
    </div>
  )
}

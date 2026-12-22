// Panneau Corpus (lot 11) : dossier des documents, état de l'index, erreurs
// et PDF scannés, Réindexer, et une zone pour tester une recherche.
// Présentationnel : l'état vient du pont (pont:ok {corpus},
// pont:corpus_indexe), les actions délèguent à Chat.tsx.
import { useState } from 'react'
import type { FormEvent } from 'react'
import { dateLisible } from '../../corpus'
import type { EtatCorpus, ResultatCorpus } from '../../corpus'

interface CorpusProps {
  dossier: string // réglage corpus_dossier ('' = aucun)
  etat: EtatCorpus | null
  resultats: ResultatCorpus[] | null
  surChoisirDossier: () => void
  surRetirerDossier: () => void
  surReindexer: () => void
  surChercher: (question: string) => void
}

export default function Corpus({ dossier, etat, resultats, surChoisirDossier, surRetirerDossier, surReindexer, surChercher }: CorpusProps) {
  const [question, setQuestion] = useState('')
  const [confirmeRetrait, setConfirmeRetrait] = useState(false)

  function chercher(evenement: FormEvent) {
    evenement.preventDefault()
    if (question.trim()) surChercher(question.trim())
  }

  return (
    <div className="contenu-panneau panneau-corpus">
      <p className="corpus-aide">
        Choisis un dossier : MarexGen lit tes PDF, Word (.docx), Markdown et textes (sous-dossiers
        compris) et l’agent y cherche avant de répondre. Tout reste sur ton PC.
      </p>
      <p className="corpus-dossier">
        {dossier ? (
          <>
            Dossier : <strong title={dossier}>{dossier}</strong>
          </>
        ) : (
          'Aucun dossier choisi.'
        )}
      </p>
      <div className="volet-boutons">
        <button type="button" className="bouton-continuer" onClick={surChoisirDossier}>
          {dossier ? 'Changer de dossier…' : 'Choisir un dossier…'}
        </button>
        {dossier && (
          <>
            <button type="button" onClick={surReindexer} disabled={etat?.enCours}>
              Réindexer
            </button>
            <button
              type="button"
              onClick={() => {
                if (confirmeRetrait) {
                  setConfirmeRetrait(false)
                  surRetirerDossier()
                } else {
                  setConfirmeRetrait(true)
                }
              }}
              onBlur={() => setConfirmeRetrait(false)}
            >
              {confirmeRetrait ? 'Confirmer ?' : 'Retirer'}
            </button>
          </>
        )}
      </div>
      {etat?.erreur && (
        <p className="corpus-erreur" role="alert">
          {etat.erreur}
        </p>
      )}
      {etat && dossier && (
        <div className="corpus-etat" role="status">
          {etat.enCours ? (
            <p>Indexation en cours…</p>
          ) : etat.aJour ? (
            <p>
              {etat.fichiers} document(s), {etat.morceaux} morceaux
              {etat.derniere ? ` — mis à jour le ${dateLisible(etat.derniere)}` : ''}
            </p>
          ) : (
            !etat.erreur && <p>En attente de la première indexation.</p>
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
      {dossier && (
        <form onSubmit={chercher}>
          <label htmlFor="test-corpus">Tester une recherche</label>
          <input
            id="test-corpus"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ex. : bourrage copieur Canon"
          />
          <button type="submit" className="bouton-panneau" disabled={!question.trim()}>
            Chercher
          </button>
        </form>
      )}
      {resultats !== null &&
        (resultats.length === 0 ? (
          <p className="panneau-vide">Rien trouvé.</p>
        ) : (
          <ol className="corpus-resultats">
            {resultats.map((r, i) => (
              <li key={`${r.fichier}-${i}`}>
                <strong>
                  {r.fichier}
                  {r.page ? ` — page ${r.page}` : r.section ? ` — ${r.section}` : ''}
                </strong>
                <span className="corpus-extrait">{r.extrait.length > 400 ? `${r.extrait.slice(0, 400)}…` : r.extrait}</span>
              </li>
            ))}
          </ol>
        ))}
    </div>
  )
}

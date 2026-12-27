// Panneau Tâches (lot 9) : la liste de l'utilisateur (cocher, ajouter, supprimer en
// deux temps comme la Mémoire), le réglage du résumé du matin et le bouton
// « Faire le résumé maintenant ». Présentationnel : la liste vient du pont
// (pont:ok {taches}) et les actions délèguent à Chat.tsx.
import { useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import type { Tache } from '../../taches'
import { BarrePages, ChoixAffichage, useListe } from '../Listes'
import { correspondRecherche } from '../../listes'

interface TachesProps {
  taches: Tache[]
  resumeMatin: boolean
  surAjouter: (texte: string, date?: string) => void
  surDate?: (id: string, date: string) => void
  surBasculer: (id: string) => void
  surSupprimer: (id: string) => void
  surResumeMatin: (actif: boolean) => void
  surLancerResume: () => void
}

export default function Taches({
  taches,
  resumeMatin,
  surAjouter,
  surDate,
  surBasculer,
  surSupprimer,
  surResumeMatin,
  surLancerResume,
}: TachesProps) {
  const [texte, setTexte] = useState('')
  const [dateNouvelle, setDateNouvelle] = useState('')
  const [confirmation, setConfirmation] = useState<string | null>(null)
  // Lot 18-2 G : recherche, affichage et pages de l'Agenda.
  const [recherche, setRecherche] = useState('')
  const filtrees = useMemo(
    () => taches.filter((t) => correspondRecherche(t.texte, recherche)),
    [taches, recherche],
  )
  const etatListe = useListe('agenda-taches', filtrees, {
    cleFiltre: recherche,
  })

  function ajouter(evenement: FormEvent) {
    evenement.preventDefault()
    if (!texte.trim()) return
    surAjouter(texte.trim(), dateNouvelle || undefined)
    setTexte('')
    setDateNouvelle('')
  }

  const aFaire = taches.filter((t) => !t.fait).length

  return (
    <div className="contenu-panneau panneau-taches">
      {taches.length === 0 ? (
        <p className="panneau-vide">Aucune tâche pour l’instant.</p>
      ) : (
        <p className="taches-compte">{aFaire === 0 ? 'Tout est fait.' : `${aFaire} à faire`}</p>
      )}
      {/* Barre du haut toujours visible, même liste courte (lot 18-1 B §4). */}
      <div className="documents-filtres">
        <input
          type="search"
          aria-label="Rechercher une tâche"
          placeholder="Rechercher…"
          value={recherche}
          onChange={(e) => setRecherche(e.target.value)}
        />
        <ChoixAffichage
          affichage={etatListe.affichage}
          surChoix={etatListe.setAffichage}
          etat={etatListe}
          libelle="Affichage des tâches"
        />
      </div>
      {taches.length > 0 && etatListe.total === 0 && (
        <p className="panneau-vide">Aucune tâche pour cette recherche.</p>
      )}
      {etatListe.affichage === 'detail' ? (
        <div className="liste-detail-zone">
          <table className="liste-detail">
            <thead>
              <tr>
                <th>État</th>
                <th>Tâche</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {etatListe.affiches.map((t) => {
                const confirme = confirmation === t.id
                return (
                  <tr key={t.id} className={t.fait ? 'tache-faite' : undefined}>
                    <td>
                      <input
                        type="checkbox"
                        checked={t.fait}
                        aria-label={t.fait ? `Remettre à faire : ${t.texte}` : `Marquer comme fait : ${t.texte}`}
                        onChange={() => surBasculer(t.id)}
                      />{' '}
                      {t.fait ? 'Fait' : 'À faire'}
                    </td>
                    <td>{t.texte}</td>
                    <td className="liste-detail-actions">
                      <button
                        type="button"
                        className="bouton-oublier"
                        aria-label={confirme ? `Confirmer la suppression : ${t.texte}` : `Supprimer : ${t.texte}`}
                        onClick={() => {
                          if (confirme) {
                            setConfirmation(null)
                            surSupprimer(t.id)
                          } else {
                            setConfirmation(t.id)
                          }
                        }}
                        onBlur={() => {
                          if (confirmation === t.id) setConfirmation(null)
                        }}
                      >
                        {confirme ? 'Confirmer ?' : '✕'}
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <ul>
          {etatListe.affiches.map((t) => {
            const confirme = confirmation === t.id
            return (
              <li key={t.id} className={t.fait ? 'tache-faite' : undefined}>
                <input
                  type="checkbox"
                  checked={t.fait}
                  aria-label={t.fait ? `Remettre à faire : ${t.texte}` : `Marquer comme fait : ${t.texte}`}
                  onChange={() => surBasculer(t.id)}
                />
                <span className="item-texte">
                  {t.texte}
                  {t.date && (
                    <span className="agenda-client">
                      {' '}({t.date.slice(0, 10)}
                      {!t.fait && t.date.slice(0, 10) < new Date().toISOString().slice(0, 10)
                        ? ', en retard' : ''})
                    </span>
                  )}
                </span>
                {surDate && (
                  <input
                    type="date"
                    aria-label={`Date de la tâche : ${t.texte}`}
                    value={t.date ? t.date.slice(0, 10) : ''}
                    onChange={(e) => surDate(t.id, e.target.value)}
                  />
                )}
                <button
                  type="button"
                  className="bouton-oublier"
                  aria-label={confirme ? `Confirmer la suppression : ${t.texte}` : `Supprimer : ${t.texte}`}
                  onClick={() => {
                    if (confirme) {
                      setConfirmation(null)
                      surSupprimer(t.id)
                    } else {
                      setConfirmation(t.id)
                    }
                  }}
                  onBlur={() => {
                    if (confirmation === t.id) setConfirmation(null)
                  }}
                >
                  {confirme ? 'Confirmer ?' : '✕'}
                </button>
              </li>
            )
          })}
        </ul>
      )}
      <BarrePages etat={etatListe} libelle="Pages des tâches" />
      <form onSubmit={ajouter}>
        <label htmlFor="nouvelle-tache">Nouvelle tâche</label>
        <input
          id="nouvelle-tache"
          value={texte}
          maxLength={300}
          onChange={(e) => setTexte(e.target.value)}
          placeholder="Ex. : envoyer la fiche d’intervention"
        />
        <label htmlFor="nouvelle-tache-date">Date (facultative)</label>
        <input
          id="nouvelle-tache-date"
          type="date"
          value={dateNouvelle}
          onChange={(e) => setDateNouvelle(e.target.value)}
        />
        <button type="submit" className="bouton-panneau" disabled={!texte.trim()}>
          Ajouter
        </button>
      </form>
      <hr className="menu-separateur" />
      <label className="case-resume">
        <input
          type="checkbox"
          checked={resumeMatin}
          onChange={(e) => surResumeMatin(e.target.checked)}
        />
        Résumé du matin chaque jour (après 6 h)
      </label>
      <button type="button" className="bouton-panneau" onClick={surLancerResume}>
        Faire le résumé maintenant
      </button>
    </div>
  )
}

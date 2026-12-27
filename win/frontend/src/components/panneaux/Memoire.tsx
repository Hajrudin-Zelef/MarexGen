// Panneau Mémoire (spec §4.2 : ports de /memoire, /memoriser, /oublier).
// Présentationnel : la liste vient du pont (pont:ok {items}) et les actions
// délèguent à Chat.tsx qui tient les bindings.
// Garde-fou (plan mémoire-sessions) : Oublier demande confirmation en deux
// temps (Échap/blur = annuler), jamais d'envoi au premier clic.
import { useMemo, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { BarrePages, ChoixAffichage, useListe } from '../Listes'
import { correspondRecherche } from '../../listes'

interface MemoireProps {
  items: string[]
  surMemoriser: (texte: string) => void
  surOublier: (n: number) => void
}

export default function Memoire({ items, surMemoriser, surOublier }: MemoireProps) {
  const [texte, setTexte] = useState('')
  const [confirmation, setConfirmation] = useState<number | null>(null)
  // Lot 18-2 G : recherche, affichage et pages. Le numéro reste celui
  // de la liste complète (Oublier vise le bon mémo, page ou filtre).
  const [recherche, setRecherche] = useState('')
  const indexes = useMemo(
    () =>
      items
        .map((item, index) => ({ item, numero: index + 1 }))
        .filter(({ item }) => correspondRecherche(item, recherche)),
    [items, recherche],
  )
  const etatListe = useListe('memoire', indexes, { cleFiltre: recherche })

  function memoriser(evenement: FormEvent) {
    evenement.preventDefault()
    if (!texte.trim()) return
    surMemoriser(texte)
    setTexte('')
  }

  function auClicOublier(numero: number) {
    if (confirmation === numero) {
      setConfirmation(null)
      surOublier(numero)
    } else {
      setConfirmation(numero)
    }
  }

  function auClavierOublier(evenement: KeyboardEvent<HTMLButtonElement>) {
    if (evenement.key === 'Escape') setConfirmation(null)
  }

  return (
    <div className="contenu-panneau">
      {/* Peu d'éléments : pas de barre inutile. */}
      {(items.length > 10 || etatListe.affichage !== 'liste') && (
      <div className="documents-filtres">
        <input
          type="search"
          aria-label="Rechercher dans la mémoire"
          placeholder="Rechercher…"
          value={recherche}
          onChange={(e) => setRecherche(e.target.value)}
        />
        <ChoixAffichage
          affichage={etatListe.affichage}
          surChoix={etatListe.setAffichage}
          libelle="Affichage de la mémoire"
        />
      </div>
      )}
      {items.length === 0 && <p className="panneau-vide">Aucun souvenir enregistré.</p>}
      {items.length > 0 && etatListe.total === 0 && (
        <p className="panneau-vide">Aucun souvenir pour cette recherche.</p>
      )}
      {etatListe.affichage === 'detail' ? (
        <div className="liste-detail-zone">
          <table className="liste-detail">
            <thead>
              <tr>
                <th>N°</th>
                <th>Souvenir</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {etatListe.affiches.map(({ item, numero }) => {
                const confirme = confirmation === numero
                return (
                  <tr key={numero}>
                    <td>{numero}.</td>
                    <td>{item}</td>
                    <td className="liste-detail-actions">
                      <button
                        type="button"
                        className="bouton-oublier"
                        aria-label={confirme ? `Confirmer la suppression du mémo ${numero}` : `Oublier ${numero}`}
                        onClick={() => auClicOublier(numero)}
                        onKeyDown={auClavierOublier}
                        onBlur={() => {
                          if (confirmation === numero) setConfirmation(null)
                        }}
                      >
                        {confirme ? 'Confirmer ?' : `Oublier ${numero}`}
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
          {etatListe.affiches.map(({ item, numero }) => {
            const confirme = confirmation === numero
            return (
              <li key={numero}>
                <span className="numero">{numero}.</span>
                <span className="item-texte">{item}</span>
                <button
                  type="button"
                  className="bouton-oublier"
                  aria-label={confirme ? `Confirmer la suppression du mémo ${numero}` : `Oublier ${numero}`}
                  onClick={() => auClicOublier(numero)}
                  onKeyDown={auClavierOublier}
                  onBlur={() => {
                    if (confirmation === numero) setConfirmation(null)
                  }}
                >
                  {confirme ? 'Confirmer ?' : `Oublier ${numero}`}
                </button>
              </li>
            )
          })}
        </ul>
      )}
      <BarrePages etat={etatListe} libelle="Pages de la mémoire" />
      <form onSubmit={memoriser}>
        <label htmlFor="nouveau-souvenir">Nouveau souvenir</label>
        <input
          id="nouveau-souvenir"
          value={texte}
          onChange={(e) => setTexte(e.target.value)}
          placeholder="Texte à retenir durablement"
        />
        <button type="submit" className="bouton-panneau">
          Mémoriser
        </button>
      </form>
    </div>
  )
}

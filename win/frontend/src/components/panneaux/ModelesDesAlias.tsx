// Lot 19-33 : Paramètres > API et Modèles > Mes modèles. Le principal et les
// secours de Samagent nano et pro, pour le Chat et pour l'Agent.
import type { Modele } from './Modeles'
import type { Parametres } from '../../parametres'
import {
  ALIAS, choixModeles, lireSamagent, majAlias, nomFournisseur, nomModele, type ModeSam,
} from '../../samagent'
import '../reglages-sam.css'

const MODES: readonly { id: ModeSam; nom: string }[] = [
  { id: 'chat', nom: 'Mode Chat' }, { id: 'agent', nom: 'Mode Agent' },
]
const PLACES = ['Principal', 'Secours 1', 'Secours 2']

export default function ModelesDesAlias({ parametres, modeles, surParametre }: {
  parametres: Parametres
  modeles: Modele[] | null
  surParametre: (cle: string, valeur: unknown) => void
}) {
  const samagent = lireSamagent(parametres)
  const choix = choixModeles(parametres, modeles)
  const fournisseurs = [...new Set(choix.map((c) => c.fournisseur))]

  return (
    <>
      <p className="parametres-note">
        SAM essaie le principal, puis ses secours s'il ne répond pas. Un modèle sans clé est grisé :
        ajoute sa clé dans l'onglet « Clés API ».
      </p>
      {MODES.map((mode) => (
        <section key={mode.id} aria-label={mode.nom}>
          <h4>{mode.nom}</h4>
          <div className="alias-grille">
            {ALIAS.map((alias) => {
              const refs = samagent[mode.id][alias.id].modeles
              return (
                <div key={alias.id} className="alias-carte">
                  <h5>{alias.nom}</h5>
                  {PLACES.map((place, i) => {
                    // Pas de trou : un secours ne se choisit qu'après le précédent.
                    if (i > refs.length) return null
                    const ref = refs[i] ?? ''
                    return (
                      <label key={place}>
                        {place}
                        <select
                          aria-label={`${place} de ${alias.nom}, ${mode.nom}`}
                          value={ref}
                          onChange={(e) => {
                            const suite = refs.filter((r, n) => n === i || r !== e.target.value)
                            const place2 = suite.indexOf(ref)
                            if (ref) suite[place2] = e.target.value
                            else suite.push(e.target.value)
                            surParametre('samagent', majAlias(samagent, mode.id, alias.id, {
                              modeles: suite.filter(Boolean),
                            }))
                          }}
                        >
                          {(i > 0 || !ref) && <option value="">Aucun</option>}
                          {ref && !choix.some((c) => c.ref === ref) && (
                            <option value={ref}>{nomModele(ref)} (indisponible)</option>
                          )}
                          {fournisseurs.map((f) => (
                            <optgroup key={f} label={nomFournisseur(f)}>
                              {choix.filter((c) => c.fournisseur === f).map((c) => (
                                <option key={c.ref} value={c.ref} disabled={!c.pret && c.ref !== ref}>
                                  {c.nom}{c.pret ? '' : ' (clé absente)'}
                                </option>
                              ))}
                            </optgroup>
                          ))}
                        </select>
                      </label>
                    )
                  })}
                </div>
              )
            })}
          </div>
        </section>
      ))}
    </>
  )
}

// Lot 19-53 : les onglets d'un volet des Paramètres, les mêmes partout.
// Chaque onglet reste monté (caché) : une saisie en cours ou un code
// affiché une seule fois ne disparaît pas quand on change d'onglet.
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'

export interface OngletVolet {
  id: string
  nom: string
  contenu: ReactNode
}

// Onglet demandé par un bouton d'un autre volet, servi une seule fois.
const demandes = new Map<string, string>()
export function demanderOnglet(volet: string, onglet: string) {
  demandes.set(volet, onglet)
}

export default function OngletsVolet({ volet, nom, onglets, actif, depart, surChange }: {
  volet: string
  nom: string
  onglets: OngletVolet[]
  actif?: string
  depart?: string // onglet ouvert à l'arrivée, le premier sinon
  surChange?: (id: string) => void
}) {
  const base = useId()
  const barre = useRef<HTMLDivElement | null>(null)
  const [interne, setInterne] = useState(() => demandes.get(volet) ?? depart ?? onglets[0]?.id ?? '')
  const courant = actif ?? interne
  const choisir = (id: string) => {
    setInterne(id)
    surChange?.(id)
  }
  useEffect(() => {
    const demande = demandes.get(volet)
    demandes.delete(volet)
    if (demande) surChange?.(demande)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const auClavier = (e: KeyboardEvent) => {
    const place = onglets.findIndex((o) => o.id === courant)
    const cible = {
      ArrowRight: (place + 1) % onglets.length,
      ArrowLeft: (place - 1 + onglets.length) % onglets.length,
      Home: 0,
      End: onglets.length - 1,
    }[e.key]
    const suivant = cible === undefined ? undefined : onglets[cible]
    if (cible === undefined || !suivant) return
    e.preventDefault()
    choisir(suivant.id)
    barre.current?.querySelectorAll<HTMLButtonElement>('[role="tab"]')[cible]?.focus()
  }

  return (
    <>
      <div ref={barre} className="volet-onglets" role="tablist" aria-label={nom} onKeyDown={auClavier}>
        {onglets.map((o) => (
          <button
            key={o.id}
            type="button"
            role="tab"
            id={`${base}-${o.id}`}
            aria-selected={courant === o.id}
            aria-controls={`${base}-${o.id}-page`}
            tabIndex={courant === o.id ? 0 : -1}
            onClick={() => choisir(o.id)}
          >
            {o.nom}
          </button>
        ))}
      </div>
      {onglets.map((o) => (
        <div
          key={o.id}
          role="tabpanel"
          id={`${base}-${o.id}-page`}
          className="volet-page"
          aria-labelledby={`${base}-${o.id}`}
          hidden={courant !== o.id}
        >
          {o.contenu}
        </div>
      ))}
    </>
  )
}

// Ligne du haut d'un onglet à enregistrer : le bouton reste visible
// pendant qu'on descend, et dit s'il reste quelque chose à garder.
export function BarreEnregistrer({ nom, modifie, occupe, surEnregistrer, children }: {
  nom: string
  modifie: boolean
  occupe: boolean
  surEnregistrer: () => void
  children?: ReactNode
}) {
  return (
    <div className="volet-barre">
      <span className="volet-barre-etat" data-modifie={modifie || undefined}>
        {modifie ? 'Changements pas encore enregistrés' : 'Tout est enregistré'}
      </span>
      {children}
      <button
        type="button"
        className="volet-enregistrer"
        aria-label={nom}
        disabled={occupe}
        onClick={surEnregistrer}
      >
        Enregistrer
      </button>
    </div>
  )
}

// Lot 18-2 C point 12 : page regroupée en onglets en haut de page,
// même style que la page Documents (Documents / Agenda / Mémoire).
// La page reste montée une fois ouverte puis cachée : texte, filtres
// et brouillons de chaque onglet sont conservés au changement d'onglet.
import type { CSSProperties, ReactNode } from 'react'

export interface OngletPage {
  cle: string
  nom: string
  contenu: ReactNode
}

export default function PanneauOnglets({
  titre,
  visible,
  onglets,
  actif,
  surOnglet,
  surFermer,
  style,
  avantEntete,
  pleine = false,
}: {
  titre: string
  visible: boolean
  onglets: OngletPage[]
  actif: string
  surOnglet: (cle: string) => void
  surFermer: () => void
  style?: CSSProperties
  avantEntete?: ReactNode
  pleine?: boolean // toute la place du chat (Agenda)
}) {
  return (
    <aside
      className={`panneau panneau-onglets-page${pleine ? ' panneau-plein' : ''}`}
      role="dialog"
      aria-label={titre}
      hidden={!visible}
      aria-hidden={!visible || undefined}
      inert={!visible}
      style={style}
    >
      {avantEntete}
      <div className="panneau-entete">
        <h2>{titre}</h2>
        <button type="button" onClick={surFermer} aria-label="Fermer le panneau">
          Fermer
        </button>
      </div>
      <nav className="onglets-page" role="tablist" aria-label={`Onglets ${titre}`}>
        {onglets.map((onglet) => (
          <button
            key={onglet.cle}
            type="button"
            role="tab"
            aria-selected={actif === onglet.cle}
            className={actif === onglet.cle ? 'actif' : ''}
            onClick={() => surOnglet(onglet.cle)}
          >
            {onglet.nom}
          </button>
        ))}
      </nav>
      {onglets.map((onglet) => (
        <div
          key={onglet.cle}
          className="panneau-onglet-contenu"
          role="tabpanel"
          aria-label={onglet.nom}
          hidden={actif !== onglet.cle}
        >
          {onglet.contenu}
        </div>
      ))}
    </aside>
  )
}

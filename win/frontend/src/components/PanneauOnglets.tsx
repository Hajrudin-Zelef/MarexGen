// Lot 18-2 C point 12 : page regroupée (Agenda, Mémoire). En page pleine,
// même petite barre à gauche que Documents et Mon PC ; en volet (fenêtre
// compacte), des onglets en haut.
// La page reste montée une fois ouverte puis cachée : texte, filtres
// et brouillons de chaque onglet sont conservés au changement d'onglet.
import { useRef } from 'react'
import type { CSSProperties, ReactNode } from 'react'
import { Fond, Icone, Ondes } from './panneaux/monpc-dessins'
import { useEffetsMonPC, useGlissement } from './panneaux/monpc-effets'

export interface OngletPage {
  cle: string
  nom: string
  icone?: string
  badge?: number
  retard?: boolean // badge rouge : quelque chose est en retard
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
  nouveau,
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
  nouveau?: { nom: string; surClic: () => void }
}) {
  const page = useRef<HTMLElement | null>(null)
  const menu = useRef<HTMLElement | null>(null)
  useEffetsMonPC(page, visible, false)
  useGlissement(menu, actif)
  return (
    <aside
      ref={page}
      className={`panneau panneau-onglets-page${pleine ? ' panneau-plein' : ''}`}
      role="dialog"
      aria-label={titre}
      hidden={!visible}
      aria-hidden={!visible || undefined}
      inert={!visible}
      style={style}
    >
      {avantEntete}
      {pleine && <Fond />}
      {pleine && (
        <nav ref={menu} className="doc-rail monpc-rail" aria-label={`Menu ${titre}`}>
          {nouveau && (
            <button type="button" className="doc-rail-nouveau" title={nouveau.nom} onClick={nouveau.surClic}>
              <i><Icone nom="nouveau" taille={23} gras={2} /></i>
              {nouveau.nom}
            </button>
          )}
          <div role="tablist" aria-orientation="vertical" aria-label={`Onglets ${titre}`}>
            {onglets.map((onglet) => (
              <button
                key={onglet.cle}
                type="button"
                role="tab"
                aria-selected={actif === onglet.cle}
                aria-current={actif === onglet.cle ? 'page' : undefined}
                title={onglet.nom}
                onClick={() => surOnglet(onglet.cle)}
              >
                <i>
                  {actif === onglet.cle && <span className="monpc-rail-rond" />}
                  <Icone nom={onglet.icone ?? 'documents'} taille={23} gras={1.8} />
                  {!!onglet.badge && (
                    <b className={onglet.retard ? 'monpc-retard' : undefined} aria-hidden="true">{onglet.badge}</b>
                  )}
                </i>
                {onglet.nom}
              </button>
            ))}
          </div>
        </nav>
      )}
      <div className="panneau-corps">
        <div className="panneau-entete">
          <h2>{pleine ? onglets.find((o) => o.cle === actif)?.nom ?? titre : titre}</h2>
          <button type="button" onClick={surFermer} aria-label="Fermer le panneau">
            Fermer
          </button>
        </div>
        {!pleine && (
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
        )}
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
      </div>
      {pleine && <Ondes />}
    </aside>
  )
}

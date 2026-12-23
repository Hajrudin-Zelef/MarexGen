// Cartes riches (lot 11c) : bloc ```carte en JSON dessiné par le rendu de
// code. JSON invalide ou type inconnu → null (l'appelant rend le bloc de
// code normal, jamais d'erreur). Images https seulement, paresseuses,
// masquées si échec. Sources : clic → navigateur par défaut (OuvrirLien).
import { useState } from 'react'
import { app } from '../wails'

type Ton = 'bleu' | 'vert' | 'orange' | 'rouge' | 'neutre'
const TONS: Ton[] = ['bleu', 'vert', 'orange', 'rouge', 'neutre']

function tonDe(v: unknown): Ton {
  return TONS.includes(v as Ton) ? (v as Ton) : 'neutre'
}
export function classeValeur(v: string): string {
  if (v.length <= 14) return 'carte-valeur'
  if (v.length <= 28) return 'carte-valeur moyenne'
  return 'carte-valeur normale'
}
function Valeur({ v }: { v: string }) {
  if (!v) return null
  return (
    <div className={classeValeur(v)} title={v}>
      {v}
    </div>
  )
}
function texteDe(v: unknown): string {
  return typeof v === 'string' || typeof v === 'number' ? String(v) : ''
}
function objetsDe(v: unknown): Array<Record<string, unknown>> {
  return Array.isArray(v)
    ? v.filter((x): x is Record<string, unknown> => typeof x === 'object' && x !== null)
    : []
}

function ImageCarte({ src, alt }: { src: string; alt: string }) {
  const [echec, setEchec] = useState(false)
  if (echec || !src.startsWith('https://')) return null
  return (
    <img
      className="carte-image"
      src={src}
      alt={alt}
      loading="lazy"
      referrerPolicy="no-referrer"
      onError={() => setEchec(true)}
    />
  )
}

function Encadre({ d }: { d: Record<string, unknown> }) {
  const elements = objetsDe(d.elements)
  if (elements.length === 0) return null
  return (
    <div className="carte carte-encadre">
      {texteDe(d.titre) && <div className="carte-titre">{texteDe(d.titre)}</div>}
      <div className="carte-elements">
        {elements.map((e, i) => (
          <div key={i} className={`carte-sous ton-${tonDe(e.ton)}`}>
            <div className="carte-sous-titre">{texteDe(e.titre)}</div>
            <Valeur v={texteDe(e.valeur)} />
            {texteDe(e.texte) && <div className="carte-texte">{texteDe(e.texte)}</div>}
          </div>
        ))}
      </div>
    </div>
  )
}

function Fiche({ d }: { d: Record<string, unknown> }) {
  const badge =
    typeof d.badge === 'object' && d.badge !== null
      ? (d.badge as Record<string, unknown>)
      : null
  const details = Array.isArray(d.details) ? d.details.map(texteDe).filter(Boolean) : []
  return (
    <div className="carte carte-fiche">
      {texteDe(d.image) && <ImageCarte src={texteDe(d.image)} alt={texteDe(d.titre)} />}
      <div className="carte-fiche-corps">
        <div className="carte-fiche-tete">
          <span className="carte-fiche-titre">{texteDe(d.titre)}</span>
          {badge && texteDe(badge.texte) && (
            <span className={`carte-badge ton-${tonDe(badge.ton)}`}>{texteDe(badge.texte)}</span>
          )}
        </div>
        <Valeur v={texteDe(d.valeur)} />
        {details.length > 0 && (
          <div className="carte-details">
            {details.map((t, i) => (
              <div key={i}>{t}</div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

function Sources({ d }: { d: Record<string, unknown> }) {
  const liens = objetsDe(d.liens).filter((l) => /^https?:\/\//.test(texteDe(l.url)))
  if (liens.length === 0) return null
  // Regroupées par domaine : « site.com +N » quand plusieurs liens du même site.
  const parDomaine = new Map<string, Array<Record<string, unknown>>>()
  for (const l of liens) {
    let domaine = ''
    try {
      domaine = new URL(texteDe(l.url)).hostname.replace(/^www\./, '')
    } catch {
      continue
    }
    parDomaine.set(domaine, [...(parDomaine.get(domaine) ?? []), l])
  }
  return (
    <div className="carte carte-sources">
      {[...parDomaine.entries()].map(([domaine, groupe]) => (
        <button
          key={domaine}
          type="button"
          className="carte-source"
          title={groupe.map((l) => texteDe(l.titre) || texteDe(l.url)).join('\n')}
          onClick={() => void app.OuvrirLien(texteDe(groupe[0]?.url))}
        >
          {domaine}
          {groupe.length > 1 ? ` +${groupe.length - 1}` : ''}
        </button>
      ))}
    </div>
  )
}

// rendreCarte : le JSON d'un bloc ```carte → composant, ou null si invalide
// ou type inconnu (plusieurs fiches dans un tableau = liste avec séparateurs).
export function Carte({ source }: { source: string }) {
  let d: unknown
  try {
    d = JSON.parse(source)
  } catch {
    return null
  }
  if (Array.isArray(d)) {
    const fiches = d.filter(
      (x): x is Record<string, unknown> =>
        typeof x === 'object' && x !== null && (x as Record<string, unknown>).type === 'fiche',
    )
    if (fiches.length === 0 || fiches.length !== d.length) return null
    return (
      <div className="carte-liste">
        {fiches.map((f, i) => (
          <Fiche key={i} d={f} />
        ))}
      </div>
    )
  }
  if (typeof d !== 'object' || d === null) return null
  const o = d as Record<string, unknown>
  if (o.type === 'encadre') return <Encadre d={o} />
  if (o.type === 'fiche') return <Fiche d={o} />
  if (o.type === 'sources') return <Sources d={o} />
  return null
}

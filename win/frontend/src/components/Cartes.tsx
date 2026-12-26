// Cartes riches (lot 11c) : bloc ```carte en JSON dessiné par le rendu de
// code. JSON invalide ou type inconnu → null (l'appelant rend le bloc de
// code normal, jamais d'erreur). Images https seulement, paresseuses,
// masquées si échec. Sources : clic → navigateur par défaut (OuvrirLien).
import { useState } from 'react'
import { app } from '../wails'
import { CarteGardienSAM } from './Gardien'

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
// Premier graphème (Intl.Segmenter) : ⚙️, 🗂️, 🛰️ font plusieurs points
// de code, couper au premier caractère les casserait.
export function premierGrapheme(v: unknown): string {
  const texte = texteDe(v).trim()
  if (!texte) return ''
  try {
    const seg = new Intl.Segmenter(undefined, { granularity: 'grapheme' })
    return seg.segment(texte)[Symbol.iterator]().next().value?.segment ?? ''
  } catch {
    return Array.from(texte)[0] ?? ''
  }
}
function Badge({ d }: { d: unknown }) {
  if (typeof d !== 'object' || d === null) return null
  const b = d as Record<string, unknown>
  if (!texteDe(b.texte)) return null
  return <span className={`carte-badge ton-${tonDe(b.ton)}`}>{texteDe(b.texte)}</span>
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

function Schema({ d }: { d: Record<string, unknown> }) {
  const etapes = objetsDe(d.etapes).filter((e) => texteDe(e.titre)).slice(0, 8)
  const tuiles = objetsDe(d.tuiles).filter((t) => texteDe(t.titre)).slice(0, 6)
  if (etapes.length === 0 && tuiles.length === 0) return null
  return (
    <div className="carte carte-schema">
      {texteDe(d.titre) && <div className="carte-titre">{texteDe(d.titre)}</div>}
      {etapes.map((e, i) => (
        <div key={i} className="schema-etape">
          <div className="schema-boite">
            <div className="schema-etape-titre">{texteDe(e.titre)}</div>
            {texteDe(e.texte) && <div className="carte-texte">{texteDe(e.texte)}</div>}
          </div>
        </div>
      ))}
      {tuiles.length > 0 && (
        <div className="schema-tuiles">
          {tuiles.map((t, i) => (
            <div key={i} className="schema-tuile">
              {premierGrapheme(t.icone) && (
                <span className="carte-icone">{premierGrapheme(t.icone)}</span>
              )}
              <div>
                <div className="schema-etape-titre">{texteDe(t.titre)}</div>
                {texteDe(t.texte) && <div className="carte-texte">{texteDe(t.texte)}</div>}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function Liste({ d }: { d: Record<string, unknown> }) {
  const elements = objetsDe(d.elements).filter((e) => texteDe(e.titre)).slice(0, 20)
  if (elements.length === 0) return null
  return (
    <div className="carte carte-liste-elements">
      {texteDe(d.titre) && <div className="carte-titre">{texteDe(d.titre)}</div>}
      {texteDe(d.sous_titre) && <div className="carte-texte">{texteDe(d.sous_titre)}</div>}
      {elements.map((e, i) => (
        <div key={i} className="liste-element">
          <span className="liste-marque">
            {d.numerotee ? String(i + 1).padStart(2, '0') : premierGrapheme(e.icone) || '•'}
          </span>
          <div>
            <div className="liste-titre">{texteDe(e.titre)}</div>
            {texteDe(e.texte) && <div className="carte-texte">{texteDe(e.texte)}</div>}
          </div>
        </div>
      ))}
    </div>
  )
}

function Statuts({ d }: { d: Record<string, unknown> }) {
  const lignes = objetsDe(d.lignes).filter((l) => texteDe(l.titre)).slice(0, 10)
  if (lignes.length === 0) return null
  return (
    <div className="carte carte-statuts">
      {texteDe(d.titre) && <div className="carte-titre">{texteDe(d.titre)}</div>}
      {lignes.map((l, i) => (
        <div key={i} className="statut-ligne">
          <div className="statut-tete">
            <span className="liste-titre">{texteDe(l.titre)}</span>
            <Badge d={l.badge} />
          </div>
          {texteDe(l.texte) && <div className="carte-texte">{texteDe(l.texte)}</div>}
        </div>
      ))}
    </div>
  )
}

function Chiffres({ d }: { d: Record<string, unknown> }) {
  const tuiles = objetsDe(d.tuiles)
    .filter((t) => texteDe(t.valeur) || texteDe(t.libelle))
    .slice(0, 6)
  if (tuiles.length === 0) return null
  return (
    <div className="carte carte-chiffres">
      {tuiles.map((t, i) => (
        <div key={i} className="chiffre-tuile">
          <Valeur v={texteDe(t.valeur)} />
          {texteDe(t.libelle) && <div className="carte-texte">{texteDe(t.libelle)}</div>}
          <Badge d={t.badge} />
        </div>
      ))}
    </div>
  )
}

// Les 4 types du lot 11g ne s'affichent que s'ils ont au moins un élément
// valide ; sinon carteValide renvoie false et le bloc reste en texte brut
// (jamais de carte qui disparaît sans rien montrer).
export function carteNouvelleAContenu(o: Record<string, unknown>): boolean {
  const avec = (v: unknown, cle: string) => objetsDe(v).some((x) => texteDe(x[cle]))
  if (o.type === 'schema') return avec(o.etapes, 'titre') || avec(o.tuiles, 'titre')
  if (o.type === 'liste') return avec(o.elements, 'titre')
  if (o.type === 'statuts') return avec(o.lignes, 'titre')
  if (o.type === 'chiffres') return avec(o.tuiles, 'valeur') || avec(o.tuiles, 'libelle')
  return true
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
  if (o.type === 'schema') return <Schema d={o} />
  if (o.type === 'liste') return <Liste d={o} />
  if (o.type === 'statuts') return <Statuts d={o} />
  if (o.type === 'chiffres') return <Chiffres d={o} />
  // Lot 16E : carte du Gardien — SAM ne donne que l'identifiant de la
  // panne, la vraie panne (titre, cause, action) est lue auprès de Go
  // et « Appliquer » reste un clic humain. Identifiant absent ou vide :
  // pas de carte (le bloc reste en texte, comme un type inconnu).
  if (o.type === 'gardien') {
    const panneId = texteDe(o.panne).trim()
    return panneId ? <CarteGardienSAM panneId={panneId} /> : null
  }
  return null
}

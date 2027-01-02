// Cartes riches (lot 11c) : bloc ```carte en JSON dessiné par le rendu de
// code. JSON invalide ou type inconnu → null (l'appelant rend le bloc de
// code normal, jamais d'erreur). Images https seulement, paresseuses,
// masquées si échec. Sources : clic → navigateur par défaut (OuvrirLien).
// Lot 19-57 : la fiche gagne photo ou icône du type, logo du vendeur,
// badge « Meilleur choix » et état de preuve en pied. Photo, logo et
// preuve sont remplis par l'application (meta.cartes de fin de tour),
// jamais par le modèle ; pendant l'écriture, icône seule, et tout
// arrive d'un coup à la fin sans changer la taille de la carte.
import { createContext, useContext, useState } from 'react'
import { app } from '../wails'
import { CarteGardienSAM } from './Gardien'
import { hoteSite, LogoSite, useLogosSites } from './panneaux/LogoSite'
import { TRACES_PRODUIT, TRACES_TON, typeProduit } from './cartes-icones'
import type { MetaCarte } from '../scrollback/reducteur'
import './cartes.css'
import './panneaux/logo-site.css'

type Ton = 'bleu' | 'vert' | 'orange' | 'rouge' | 'neutre'
const TONS: Ton[] = ['bleu', 'vert', 'orange', 'rouge', 'neutre']

// Ce que la réponse qui contient les cartes sait d'elle-même, posé par
// Conversation : réponse finie ou en cours d'écriture, liste meta.cartes
// du tour (absente d'une ancienne discussion), rang de la première fiche
// « choix » de la réponse. Sans contexte (carte seule) : réponse finie,
// pas de meta, le choix est tenu dans la carte elle-même.
export interface ContexteCartesValeur {
  fini: boolean
  meta?: MetaCarte[]
  rangPremierChoix?: number
}
export const ContexteCartes = createContext<ContexteCartesValeur>({ fini: true })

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

// Adresse https valide, sinon '' : une fiche sans url valide n'a ni
// logo, ni état de preuve, ni lien.
function urlHttps(v: unknown): string {
  const url = texteDe(v).trim()
  if (!/^https:\/\//i.test(url)) return ''
  try {
    return new URL(url).hostname ? url : ''
  } catch {
    return ''
  }
}

function IconeTrace({ trace, classe }: { trace: string; classe: string }) {
  return (
    <svg
      className={classe}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={trace} />
    </svg>
  )
}

function Badge({ d, icone = false }: { d: unknown; icone?: boolean }) {
  if (typeof d !== 'object' || d === null) return null
  const b = d as Record<string, unknown>
  if (!texteDe(b.texte)) return null
  const ton = tonDe(b.ton)
  return (
    <span className={`carte-badge ton-${ton}`}>
      {icone && ton !== 'neutre' && (
        <IconeTrace trace={TRACES_TON[ton]} classe="carte-badge-icone" />
      )}
      {texteDe(b.texte)}
    </span>
  )
}
function objetsDe(v: unknown): Array<Record<string, unknown>> {
  return Array.isArray(v)
    ? v.filter((x): x is Record<string, unknown> => typeof x === 'object' && x !== null)
    : []
}

// Photo de la fiche, à gauche, 72 px ; sinon l'icône du type de
// produit, à la même place et à la même taille. La photo de la page du
// vendeur (meta) passe avant l'ancien champ image ; si elle échoue,
// l'ancienne est essayée, puis l'icône.
function PhotoFiche({ candidates, titre }: { candidates: string[]; titre: string }) {
  const [echecs, setEchecs] = useState(0)
  const src = candidates[echecs]
  const type = typeProduit(titre)
  return (
    <div className="carte-photo">
      {src ? (
        <img
          className="carte-image"
          src={src}
          alt={titre}
          loading="lazy"
          referrerPolicy="no-referrer"
          onError={() => setEchecs((n) => n + 1)}
        />
      ) : (
        <span className="carte-icone-produit" data-type-produit={type}>
          <IconeTrace trace={TRACES_PRODUIT[type]} classe="carte-icone-svg" />
        </span>
      )}
    </div>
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

function Fiche({ d, meilleurChoix }: { d: Record<string, unknown>; meilleurChoix: boolean }) {
  const contexte = useContext(ContexteCartes)
  const badge =
    typeof d.badge === 'object' && d.badge !== null
      ? (d.badge as Record<string, unknown>)
      : null
  const details = Array.isArray(d.details) ? d.details.map(texteDe).filter(Boolean) : []
  const url = urlHttps(d.url)
  const valeur = texteDe(d.valeur)
  // L'écran retrouve sa fiche dans meta.cartes par url et valeur.
  const meta = contexte.fini && url
    ? contexte.meta?.find((m) => m.url === url && m.valeur === valeur.trim().slice(0, 120))
    : undefined
  // Logo demandé seulement pour une carte affichée avec url, et
  // seulement une fois la réponse finie : rien pendant l'écriture.
  const logos = useLogosSites(url ? [url] : [], contexte.fini && !!url)
  const candidates = contexte.fini
    ? [...new Set([urlHttps(meta?.image), urlHttps(d.image)].filter(Boolean))]
    : []
  const hote = url ? hoteSite(url) : ''
  return (
    <div className={`carte carte-fiche${meilleurChoix ? ' choix' : ''}`}>
      <PhotoFiche
        key={candidates.join('\n')}
        candidates={candidates}
        titre={texteDe(d.titre)}
      />
      <div className="carte-fiche-corps">
        <div className="carte-fiche-tete">
          <span className="carte-fiche-titre">{texteDe(d.titre)}</span>
          {meilleurChoix && <span className="carte-badge carte-badge-choix">Meilleur choix</span>}
          {badge && texteDe(badge.texte) && (
            <span className={`carte-badge ton-${tonDe(badge.ton)}`}>{texteDe(badge.texte)}</span>
          )}
        </div>
        <Valeur v={valeur} />
        {details.length > 0 && (
          <div className="carte-details">
            {details.map((t, i) => (
              <div key={i}>{t}</div>
            ))}
          </div>
        )}
      </div>
      {url && (
        <div className="carte-fiche-pied">
          <button
            type="button"
            className="carte-vendeur"
            title={url}
            onClick={() => void app.OuvrirLien(url)}
          >
            {contexte.fini ? (
              <LogoSite nom={hote} adresse={url} logos={logos} />
            ) : (
              <span className="carte-vendeur-logo-vide" aria-hidden="true" />
            )}
            <span className="carte-vendeur-nom">{hote}</span>
          </button>
          {!contexte.fini && valeur && (
            <span className="carte-preuve attente" aria-hidden="true">Prix vu sur la page</span>
          )}
          {(meta?.prix === 'vu' || meta?.prix === 'vu_liste') && (
            <span className="carte-preuve vu">
              <IconeTrace trace={TRACES_TON.vert} classe="carte-preuve-icone" />
              {meta.prix === 'vu' ? 'Prix vu sur la page' : 'Prix vu sur la liste du site'}
            </span>
          )}
          {meta?.prix === 'a_verifier' && (
            <span className="carte-preuve a-verifier">
              <IconeTrace trace={TRACES_TON.orange} classe="carte-preuve-icone" />
              À vérifier
            </span>
          )}
        </div>
      )}
    </div>
  )
}

function Sources({ d }: { d: Record<string, unknown> }) {
  const contexte = useContext(ContexteCartes)
  const liens = objetsDe(d.liens).filter((l) => /^https?:\/\//.test(texteDe(l.url)))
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
  // Logo devant chaque site, demandé seulement une fois la réponse finie.
  const logos = useLogosSites(
    [...parDomaine.values()].map((groupe) => texteDe(groupe[0]?.url)),
    contexte.fini,
  )
  if (parDomaine.size === 0) return null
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
          {contexte.fini && (
            <LogoSite nom={domaine} adresse={texteDe(groupe[0]?.url)} logos={logos} />
          )}
          <span>
            {domaine}
            {groupe.length > 1 ? ` +${groupe.length - 1}` : ''}
          </span>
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
            <Badge d={l.badge} icone />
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

// Les fiches d'un bloc carte (fiche seule ou tableau de fiches), ou null
// si le bloc n'est pas une fiche. Sert à compter les fiches d'une
// réponse et à tenir le « meilleur choix » unique.
export function fichesCarte(source: string): Array<Record<string, unknown>> | null {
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
    return fiches.length > 0 && fiches.length === d.length ? fiches : null
  }
  if (typeof d === 'object' && d !== null &&
      (d as Record<string, unknown>).type === 'fiche') {
    return [d as Record<string, unknown>]
  }
  return null
}

// rendreCarte : le JSON d'un bloc ```carte → composant, ou null si invalide
// ou type inconnu (plusieurs fiches dans un tableau = grille de fiches).
// rangDepart : rang de la première fiche du bloc dans la réponse, pour
// ne garder qu'un seul « meilleur choix » ; groupe : le bloc est déjà
// dans une grille de fiches (fiches à la suite), pas de grille en plus.
export function Carte({ source, rangDepart, groupe = false }: {
  source: string
  rangDepart?: number
  groupe?: boolean
}) {
  const contexte = useContext(ContexteCartes)
  let d: unknown
  try {
    d = JSON.parse(source)
  } catch {
    return null
  }
  const fiches = fichesCarte(source)
  if (fiches) {
    const premier = fiches.findIndex((f) => f.choix === true)
    // Rang tenu par la réponse quand elle le donne ; sinon (carte seule,
    // ancienne forme ```carte) la première du bloc compte.
    const cible = contexte.rangPremierChoix !== undefined &&
        contexte.rangPremierChoix >= 0
      ? contexte.rangPremierChoix
      : rangDepart === undefined && premier >= 0 ? premier : -1
    const rendues = fiches.map((f, i) => (
      <Fiche
        key={i}
        d={f}
        meilleurChoix={f.choix === true && (rangDepart ?? 0) + i === cible}
      />
    ))
    return groupe ? <>{rendues}</> : <div className="carte-liste">{rendues}</div>
  }
  if (typeof d !== 'object' || d === null) return null
  const o = d as Record<string, unknown>
  if (o.type === 'encadre') return <Encadre d={o} />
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

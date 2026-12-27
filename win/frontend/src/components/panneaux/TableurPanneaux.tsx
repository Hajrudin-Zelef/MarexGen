// Lot 18-2 D : menus du ruban, assistant de fonction, impression et colonne
// SAM du Tableur. Composants de module (jamais recréés à chaque rendu).
import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { MARGES_MM, normaliserPage, PALETTE, TOUTES_FONCTIONS, type Fonction, type Probleme } from '../../tableurOutils'
import type { PageFeuille } from '../../tableur'

const TRACES: Record<string, string> = {
  enregistrer: 'M5 3h11l3 3v15H5z M8 3v5h8V3 M8 21v-7h8v7', annuler: 'M9 14 4 9l5-5 M4 9h9a7 7 0 0 1 0 14h-3',
  refaire: 'm15 14 5-5-5-5 M20 9h-9a7 7 0 0 0 0 14h3', plein: 'M4 9V4h5 M20 9V4h-5 M4 15v5h5 M20 15v5h-5',
  nouveau: 'M6 2h9l5 5v15H6z M14 2v6h6 M12 11v7 M8.5 14.5h7', ouvrir: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  pc: 'M4 5h16v11H4z M2 20h20 M9 20l1-4h4l1 4', pdf: 'M6 2h9l5 5v15H6z M14 2v6h6 M9 17c2-4 4-4 6 0',
  csv: 'M4 4h16v16H4z M4 9h16 M4 15h16 M9 4v16 M15 4v16', imprimer: 'M7 9V3h10v6 M7 17H4V9h16v8h-3 M7 14h10v7H7z',
  gras: 'M7 4h7a4 4 0 0 1 0 8H7z M7 12h8a4 4 0 0 1 0 8H7z', italique: 'M10 4h9 M5 20h9 M14 4l-4 16',
  souligne: 'M7 4v7a5 5 0 0 0 10 0V4 M5 21h14', barre: 'M4 12h16 M16 7c-1-2-7-3-8 0-.6 2 1 3 4 4 M8 17c1 2 8 3 8-1',
  gauche: 'M4 6h16 M4 12h10 M4 18h13', centre: 'M4 6h16 M7 12h10 M5 18h14', droite: 'M4 6h16 M10 12h10 M7 18h13',
  vhaut: 'M4 4h16 M12 20V8 M8 12l4-4 4 4', vmilieu: 'M4 12h16 M12 3v5 M9.500 6l2.500 2.500L14.500 6 M12 21v-5 M9.500 18l2.500-2.500 2.500 2.500',
  vbas: 'M4 20h16 M12 4v12 M8 12l4 4 4-4', retour: 'M4 6h13v6H8 M11 9l-3 3 3 3 M4 19h16', fusion: 'M4 5h16v14H4z M7 12h10 M9.500 9.500 7 12l2.500 2.500 M14.500 9.500 17 12l-2.500 2.500',
  nombre: 'M7 4v16 M17 4v16 M4 9h16 M4 15h16', somme: 'M18 5H7l6 7-6 7h11', remise: 'M4 4h7l9 9-7 7-9-9z M8 8h.01',
  devis: 'M6 2h9l5 5v15H6z M9 12h7 M9 16h5', copier: 'M8 8h12v12H8z M4 16V4h12',
  // Lot 18-2 E : bulle de discussion avec une petite case de tableau dedans.
  sam: 'M4 4.5h16v11H11l-4.5 4v-4H4z M8 8h8v4.5H8z M12 8v4.5 M8 10.250h8',
  image: 'M4 5h16v14H4z M8.500 10a1.800 1.800 0 1 0 0-.001 M4 17l5-5 3.500 3.500L16 12l4 4',
  signature: 'M3 17c3-7 5-9 6-5 .700 2.800-1 5-3 5 4 0 6-8 8-8 1.500 0 1 3 3 3h4 M3 21h18',
  cachet: 'M9 21h6 M12 21v-4 M7 17h10a2 2 0 0 0 2-2v-1H5v1a2 2 0 0 0 2 2z M12 14V8 M9.500 8a2.500 2.500 0 1 1 5 0',
  forme: 'M4 8h11v11H4z M15 4a5 5 0 1 0 0 10 5 5 0 0 0 0-10',
  saut: 'M6 3h12v18H6z M6 12h12 M9 7.500h6 M9 16.500h6',
  numero: 'M6 3h12v18H6z M10 17.500h4 M12 14.500v6 M10.500 16l1.500-1.500',
  echelle: 'M4 9V4h5 M20 15v5h-5 M4 4l6 6 M20 20l-6-6',
  fermer: 'M6 6l12 12 M18 6L6 18', poubelle: 'M4 7h16 M9 7V4h6v3 M6 7l1 13h10l1-13 M10 11v5 M14 11v5',
  premierPlan: 'M8 8h12v12H8z M4 16V4h12', arrierePlan: 'M4 4h12v12H4z M8 20h12V8',
  lignePlus: 'M4 5h16v5H4z M12 13v8 M8 17h8', ligneMoins: 'M4 5h16v5H4z M8 17h8', colPlus: 'M4 4h5v16H4z M16 8v8 M12 12h8', colMoins: 'M4 4h5v16H4z M12 12h8',
  monter: 'M12 19V5 M5 12l7-7 7 7', descendre: 'M12 5v14 M5 12l7 7 7-7', gaucheF: 'M19 12H5 M12 19l-7-7 7-7', droiteF: 'M5 12h14 M12 5l7 7-7 7',
  fonction: 'M18 4c-3 0-4 2-5 5l-3 9c-1 2-2 3-4 3 M6 10h8', recent: 'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16 M12 8v4l3 2',
  maths: 'M5 7h6 M8 4v6 M14 7h6 M5 15l6 6 M11 15l-6 6 M14 16h6 M14 20h6', logique: 'M12 3l8 9-8 9-8-9z M12 9v3 M12 15.500h.01',
  texte: 'M5 6V4h14v2 M12 4v16 M9 20h6', date: 'M4 6h16v14H4z M4 10h16 M8 3v5 M16 3v5', recherche: 'M4 4h11v5 M4 4v14h6 M15 11a4 4 0 1 0 0 8 4 4 0 0 0 0-8 M18 18l3 3',
  amont: 'M4 12h11 M11 8l4 4-4 4 M18 6v12', aval: 'M6 6v12 M9 12h11 M16 8l4 4-4 4', effacer: 'M9 20h11 M5 14l8-9 6 5-8 9H8z',
  alerte: 'M12 4l9 16H3z M12 10v4 M12 17h.01', formules: 'M4 5h16v14H4z M8 9l-1 6 M11 12h6 M11 15h4',
  triAZ: 'M7 4v14 M4 15l3 3 3-3 M13 7h7 M13 12h5 M13 17h3', triZA: 'M7 20V6 M4 9l3-3 3 3 M13 7h3 M13 12h5 M13 17h7', tri: 'M4 6h16 M4 12h10 M4 18h5 M18 11v8 M15 16l3 3 3-3',
  filtre: 'M4 5h16l-6 7v5l-4 2v-7z', filtreNon: 'M4 5h16l-6 7v5l-4 2v-7z M16 16l5 5 M21 16l-5 5', separer: 'M4 5h6v14H4z M14 5h6v14h-6z M12 3v18',
  doublons: 'M8 8h12v12H8z M16 4H4v12 M11 14h6', liste: 'M4 6h16v5H4z M15 8l1.500 1.500L18 8 M7 15h10 M7 19h10', chercher: 'M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12 M15.500 15.500 21 21',
  remplacer: 'M7 7h11 M15 4l3 3-3 3 M17 17H6 M9 14l-3 3 3 3', figer: 'M4 4h16v16H4z M4 9h16 M9 4v16', zoom: 'M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12 M15.500 15.500 21 21 M11 8v6 M8 11h6',
  cent: 'M4 6h16v12H4z M8 10v4 M12 10v4h2.500v-4z', note: 'M4 5h16v11H12l-4 4v-4H4z M8 9h8 M8 12h5', noteMoins: 'M4 5h16v11H12l-4 4v-4H4z M9 10.500h6',
  avant: 'M15 5l-7 7 7 7', apres: 'M9 5l7 7-7 7', cadenas: 'M6 11h12v9H6z M8.500 11V8a3.500 3.500 0 0 1 7 0v3', marges: 'M5 3h14v18H5z M8.500 3v18 M15.500 3v18 M5 6.500h14 M5 17.500h14',
  orientation: 'M4 8h10v13H4z M8 4h12v9h-6', taille: 'M6 3h12v18H6z M9 7h6 M9 11h6', zone: 'M4 4h4 M16 4h4v4 M20 16v4h-4 M8 20H4v-4 M8 8h8v8H8z',
  titres: 'M4 4h16v5H4z M4 13h16 M4 17h16 M4 21h16', ajuster: 'M5 4v16 M19 4v16 M8 12h8 M10 9.500 7.500 12l2.500 2.500 M14 9.500l2.500 2.500-2.500 2.500', plus: 'M12 5v14 M5 12h14', croix: 'M6 6l12 12 M18 6 6 18', chevron: 'm6 9 6 6 6-6',
}
// Trois dessins proposés pour SAM (lot 18-2 E) : le premier est celui du
// patch, les deux autres servent à la capture de choix.
export const ICONES_SAM = [
  TRACES.sam!,
  'M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-7l-5 4v-4H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z M8 8.500h8 M8 12h8 M12 8.500V12',
  'M4 5h13v10H9l-5 4z M7.500 8.500h7v5h-7z M11 8.500v5 M7.500 11h7 M19 8h1.500M19 12h1.500',
]
// Une couleur par famille d'actions, comme un ruban classique : on repère la
// bonne icône avant de lire son nom.
const TONS: Record<string, string> = {
  vert: 'enregistrer csv nouveau somme maths tri triAZ triZA lignePlus colPlus figer cent zone',
  bleu: 'ouvrir pc devis imprimer recherche chercher zoom amont aval orientation taille marges titres ajuster separer date remplacer saut numero echelle',
  orange: 'filtre recent liste note doublons remise texte image cachet', rouge: 'pdf ligneMoins colMoins filtreNon noteMoins alerte effacer',
  violet: 'sam fonction logique formules cadenas forme premierPlan arrierePlan',
}
const TON = Object.fromEntries(Object.entries(TONS).flatMap(([t, noms]) => noms.split(' ').map((n) => [n, t])))
export function Icone({ nom, taille = 22 }: { nom: string; taille?: number }) {
  return (
    <svg className={`ruban-svg ton-${TON[nom] ?? 'neutre'}`} width={taille} height={taille} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={TRACES[nom] ?? TRACES.plus} />
    </svg>
  )
}
export function IconeBordure({ choix, taille = 18 }: { choix: string; taille?: number }) {
  const tout = choix === 'toutes' || choix.startsWith('contour')
  const e = choix.includes('epais') ? 2.6 : 1.5
  const oui = { haut: tout || choix.startsWith('haut'), bas: tout || choix.includes('bas'), gauche: tout || choix === 'gauche', droite: tout || choix === 'droite' }
  return (
    <svg width={taille} height={taille} viewBox="0 0 18 18" fill="none" stroke="currentColor" aria-hidden="true">
      <path d="M3 3h12v12H3z M9 3v12 M3 9h12" strokeWidth="1" strokeDasharray="1 2" opacity=".6" />
      {choix === 'toutes' && <path d="M9 3v12 M3 9h12" strokeWidth={e} />}
      {oui.haut && <path d="M3 3h12" strokeWidth={e} />}
      {oui.bas && <path d="M3 15h12" strokeWidth={e} />}
      {choix.endsWith('double') && <path d="M3 12.500h12" strokeWidth="1.5" />}
      {oui.gauche && <path d="M3 3v12" strokeWidth={e} />}
      {oui.droite && <path d="M15 3v12" strokeWidth={e} />}
    </svg>
  )
}

// Menu posé en position fixe : le ruban a une hauteur fixe et couperait un
// menu ordinaire. Se ferme au clic dehors, avec Échap ou au défilement.
export function Deroulant({ libelle, bouton, classe = 'ruban-petit', aide, chevron = true, children }: {
  libelle: string; bouton: ReactNode; classe?: string; aide?: string; chevron?: boolean
  children: (fermer: () => void) => ReactNode
}) {
  const [place, setPlace] = useState<CSSProperties | null>(null)
  const zone = useRef<HTMLSpanElement>(null)
  const fermer = () => setPlace(null)
  useEffect(() => {
    if (!place) return
    const dehors = (e: Event) => { if (!zone.current?.contains(e.target as Node)) fermer() }
    const echap = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); fermer() } }
    document.addEventListener('mousedown', dehors)
    document.addEventListener('keydown', echap, true)
    window.addEventListener('resize', fermer)
    return () => {
      document.removeEventListener('mousedown', dehors)
      document.removeEventListener('keydown', echap, true)
      window.removeEventListener('resize', fermer)
    }
  }, [place])
  return (
    <span className="ruban-deroulant" ref={zone}>
      <button type="button" className={classe} aria-label={libelle} aria-haspopup="true" aria-expanded={!!place} title={aide ?? libelle}
        onClick={(e) => {
          if (place) return fermer()
          const r = e.currentTarget.getBoundingClientRect()
          const aDroite = r.left > window.innerWidth - 340
          setPlace({
            top: r.bottom + 3, maxHeight: Math.max(160, window.innerHeight - r.bottom - 14),
            ...(aDroite ? { right: Math.max(6, window.innerWidth - r.right) } : { left: Math.max(6, r.left) }),
          })
        }}>
        {bouton}{chevron && <Icone nom="chevron" taille={12} />}
      </button>
      {place && <div className="ruban-menu" role="menu" aria-label={libelle} style={place}>{children(fermer)}</div>}
    </span>
  )
}
export const Choix = ({ libelle, icone, actif, aide, clic }: { libelle: string; icone?: ReactNode; actif?: boolean; aide?: string; clic: () => void }) => (
  <button type="button" role="menuitem" className={`ruban-choix-menu${actif ? ' actif' : ''}`} aria-label={libelle} onClick={clic}>
    <span className="ruban-choix-icone">{actif && !icone ? '✓' : icone}</span>
    <span>{libelle}{aide && <small>{aide}</small>}</span>
  </button>
)

const CLE_RECENTES = 'marexgen:tableur-couleurs'
const lireRecentes = (): string[] => {
  try {
    const l: unknown = JSON.parse(localStorage.getItem(CLE_RECENTES) ?? '[]')
    return Array.isArray(l) ? l.filter((c): c is string => typeof c === 'string' && /^#[0-9a-f]{6}$/i.test(c)).slice(0, 10) : []
  } catch { return [] }
}
export function PaletteCouleurs({ aucun, choisir }: { aucun: string; choisir: (couleur?: string) => void }) {
  const [recentes] = useState(lireRecentes)
  const prendre = (c?: string) => {
    if (c) try { localStorage.setItem(CLE_RECENTES, JSON.stringify([c, ...recentes.filter((x) => x !== c)].slice(0, 10))) } catch { /* stockage indisponible */ }
    choisir(c)
  }
  const rangee = (titre: string, couleurs: string[]) => couleurs.length > 0 && (
    <><span className="palette-titre">{titre}</span><div className="palette-grille">{couleurs.map((c, i) => (
      <button key={`${c}${i}`} type="button" style={{ background: c }} aria-label={`Couleur ${c}`} title={c} onClick={() => prendre(c)} />
    ))}</div></>
  )
  return (
    <div className="palette">
      <Choix libelle={aucun} icone={<span className="palette-aucun" />} clic={() => prendre()} />
      {rangee('Couleurs et nuances', [...PALETTE.theme, ...PALETTE.nuances])}
      {rangee('Couleurs franches', PALETTE.standard)}
      {rangee('Récentes', recentes)}
      <label className="palette-autre">Autre couleur
        <input type="color" aria-label="Autre couleur" ref={(el) => {
          // Événement natif : une fois, au choix validé (onChange de React
          // suivrait chaque mouvement et viderait l'historique d'Annuler).
          if (el) el.onchange = () => prendre(el.value)
        }} />
      </label>
    </div>
  )
}

const sansAccent = (t: string) => t.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
export interface EtatFonction { fonction: Fonction | null; args: string[]; actif: number }
export function AssistantFonction({ etat, surEtat, resultat, formule, cible, surInserer, surFermer }: {
  etat: EtatFonction; surEtat: (e: EtatFonction) => void; resultat: string; formule: string; cible: string
  surInserer: () => void; surFermer: () => void
}) {
  const [cherche, setCherche] = useState('')
  const trouvees = useMemo(() => TOUTES_FONCTIONS.filter((f) => sansAccent(`${f.nom} ${f.aide}`).includes(sansAccent(cherche.trim()))), [cherche])
  const f = etat.fonction
  return (
    <section className="tableur-fenetre tableur-assistant" role="dialog" aria-label="Insérer une fonction">
      <header><strong>{f ? f.nom : 'Que veux-tu calculer ?'}</strong>
        <button type="button" aria-label="Fermer l’assistant" onClick={surFermer}><Icone nom="croix" taille={16} /></button></header>
      {!f ? (
        <>
          <input type="search" autoFocus aria-label="Chercher une fonction" placeholder="Ex. : additionner, compter, date…" value={cherche} onChange={(e) => setCherche(e.target.value)} />
          <div className="assistant-liste">{trouvees.map((x) => (
            <button key={x.nom} type="button" aria-label={`Choisir ${x.nom}`} onClick={() => surEtat({ fonction: x, args: x.args.map(() => ''), actif: 0 })}>
              <strong>{x.nom}</strong><span>{x.aide}</span></button>
          ))}{!trouvees.length && <p>Rien trouvé. Essaie un autre mot.</p>}</div>
        </>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); surInserer() }}>
          <p>{f.aide}. Exemple : <code>={f.exemple}</code></p>
          {f.args.map((a, i) => (
            <label key={a} className={etat.actif === i ? 'actif' : ''}>{a}
              <input aria-label={a} autoFocus={i === 0} value={etat.args[i] ?? ''} placeholder="Écris, ou choisis les cases dans la grille"
                onFocus={() => surEtat({ ...etat, actif: i })}
                onChange={(e) => surEtat({ ...etat, args: etat.args.map((v, j) => (j === i ? e.target.value : v)) })} />
            </label>
          ))}
          <p className="assistant-resultat"><code>={formule}</code><br />Résultat : <strong aria-label="Résultat de la formule">{resultat || '(vide)'}</strong></p>
          <footer>
            <button type="button" onClick={() => surEtat({ fonction: null, args: [], actif: 0 })}>Autre fonction</button>
            <button type="submit" className="fort">Mettre dans {cible}</button>
          </footer>
        </form>
      )}
    </section>
  )
}

// Mise à l'échelle (lot 18-2 E) : mêmes réglages dans le ruban et dans la
// fenêtre Imprimer. L'échelle libre n'est active qu'en Automatique/Automatique.
export function ReglagesEchelle({ page, echelleCalculee, surPage }: {
  page: PageFeuille; echelleCalculee: number; surPage: (p: PageFeuille) => void
}) {
  const o = normaliserPage(page)
  const libre = o.largeurPages === 0 && o.hauteurPages === 0
  const regler = (partiel: Partial<PageFeuille>) => surPage({
    ...page, largeurPages: o.largeurPages, hauteurPages: o.hauteurPages, echelle: o.echelle,
    ...partiel, ajuster: undefined,
  })
  const choixPages = (titre: string, cle: 'largeurPages' | 'hauteurPages') => (
    <label>{titre}
      <select aria-label={titre} value={o[cle]} onChange={(e) => regler({ [cle]: Number(e.target.value) })}>
        <option value={0}>Automatique</option>
        {[1, 2, 3, ...(o[cle] > 3 ? [o[cle]] : [])].map((n) =>
          <option key={n} value={n}>{n} page{n > 1 ? 's' : ''}</option>)}
      </select></label>
  )
  return (
    <div className="reglages-echelle">
      {choixPages('Largeur', 'largeurPages')}
      {choixPages('Hauteur', 'hauteurPages')}
      <label>Échelle
        <span className="echelle-valeur">
          <input type="number" aria-label="Échelle en pourcentage" min={10} max={200} step={5}
            disabled={!libre}
            value={libre ? o.echelle : Math.round(echelleCalculee * 100)}
            onChange={(e) => regler({ echelle: Math.min(200, Math.max(10, Number(e.target.value) || 100)) })} /> %
        </span></label>
    </div>
  )
}
export function ReglagesNumero({ page, surPage }: { page: PageFeuille; surPage: (p: PageFeuille) => void }) {
  const o = normaliserPage(page)
  const regler = (partiel: Partial<PageFeuille>) => surPage({
    ...page, numero: o.numero, numeroPosition: o.numeroPosition, ...partiel,
    piedRiche: undefined, ajuster: undefined,
  })
  return (
    <div className="reglages-echelle">
      <label>Numéro de page
        <select aria-label="Numéro de page" value={o.numero}
          onChange={(e) => regler({ numero: e.target.value as PageFeuille['numero'] })}>
          <option value="aucun">Aucun</option><option value="simple">1</option><option value="complet">Page 1 / 3</option>
        </select></label>
      <label>Position du numéro
        <select aria-label="Position du numéro" value={o.numeroPosition} disabled={o.numero === 'aucun'}
          onChange={(e) => regler({ numeroPosition: e.target.value as PageFeuille['numeroPosition'] })}>
          <option value="gauche">En bas à gauche</option><option value="centre">En bas au centre</option><option value="droite">En bas à droite</option>
        </select></label>
    </div>
  )
}

export function FenetreImpression({ nom, page, apercu, surPage, zoneSelection, surPdf, surFermer }: {
  nom: string; page: PageFeuille; apercu: (selection: boolean) => { html: string; echelle: number; vide: boolean; decoupage: { pages: unknown[] } }
  surPage: (p: PageFeuille) => void; zoneSelection: string; surPdf: (html: string, marge: number) => void; surFermer: () => void
}) {
  const [selection, setSelection] = useState(false)
  const cadre = useRef<HTMLIFrameElement>(null)
  const o = normaliserPage(page)
  const rendu = apercu(selection)
  const total = rendu.vide ? 0 : rendu.decoupage.pages.length
  const [pageVue, setPageVue] = useState(1)
  const vue = Math.min(pageVue, Math.max(1, total))
  const allerPage = (n: number) => {
    setPageVue(n)
    cadre.current?.contentDocument?.querySelector(`[data-page="${n}"]`)?.scrollIntoView?.({ block: 'start' })
  }
  // Le numéro suit aussi le défilement à la molette.
  const suivreDefilement = () => {
    const doc = cadre.current?.contentDocument
    setPageVue(1)
    doc?.addEventListener('scroll', () => {
      const milieu = (doc.defaultView?.innerHeight ?? 0) / 2
      const pages = [...doc.querySelectorAll<HTMLElement>('[data-page]')]
      const n = pages.findLastIndex((x) => x.getBoundingClientRect().top <= milieu)
      setPageVue(Math.max(1, n + 1))
    }, { passive: true })
  }
  const liste = <K extends keyof PageFeuille>(titre: string, cle: K, options: Array<[NonNullable<PageFeuille[K]>, string]>) => (
    <label>{titre}
      <select aria-label={titre} value={String(o[cle as keyof typeof o])} onChange={(e) => surPage({ ...page, [cle]: e.target.value })}>
        {options.map(([v, t]) => <option key={String(v)} value={String(v)}>{t}</option>)}
      </select></label>
  )
  const case_ = (titre: string, cle: 'titres' | 'quadrillage' | 'centrer') => (
    <label className="impression-case"><input type="checkbox" checked={o[cle]} onChange={(e) => surPage({ ...page, [cle]: e.target.checked })} />{titre}</label>
  )
  return (
    <div className="tableur-voile" onMouseDown={(e) => { if (e.target === e.currentTarget) surFermer() }}
      onKeyDown={(e) => { if (e.key === 'Escape') surFermer() }}>
      <section className="tableur-impression" role="dialog" aria-modal="true" aria-label="Imprimer">
        <div className="impression-reglages">
          <h2>Imprimer</h2>
          <button type="button" className="impression-bouton" autoFocus disabled={rendu.vide} aria-label="Lancer l’impression" onClick={() => {
            const f = cadre.current?.contentWindow
            f?.focus()
            f?.print()
          }}><Icone nom="imprimer" taille={34} /><span>Imprimer</span></button>
          <p>L’imprimante et le nombre de copies se choisissent dans la fenêtre suivante.</p>
          <div className="impression-defile">
          <label>Imprimer
            <select aria-label="Partie à imprimer" value={selection ? 'selection' : 'feuille'} onChange={(e) => setSelection(e.target.value === 'selection')}>
              <option value="feuille">{page.zone ? `La zone choisie (${page.zone})` : 'Toute la feuille'}</option>
              <option value="selection">Les cases sélectionnées ({zoneSelection})</option>
            </select></label>
          {liste('Orientation', 'orientation', [['portrait', 'Portrait'], ['paysage', 'Paysage']])}
          {liste('Papier', 'format', [['A4', 'A4, 21 × 29,7 cm'], ['A3', 'A3, 29,7 × 42 cm']])}
          {liste('Marges', 'marges', [['normales', 'Normales'], ['etroites', 'Étroites'], ['larges', 'Larges']])}
          <ReglagesEchelle page={page} echelleCalculee={rendu.echelle} surPage={surPage} />
          <ReglagesNumero page={page} surPage={surPage} />
          {case_('Répéter la 1re ligne sur chaque page', 'titres')}
          {case_('Imprimer le quadrillage', 'quadrillage')}
          {case_('Centrer sur la page', 'centrer')}
          {rendu.vide && <p role="alert">Il n’y a rien à imprimer ici.</p>}
          {!rendu.vide && rendu.echelle < 0.4 && <p role="alert">Échelle {Math.round(rendu.echelle * 100)} % : le texte sera difficile à lire. Essaie Paysage ou A3.</p>}
          </div>
          <footer>
            <button type="button" disabled={rendu.vide} onClick={() => surPdf(rendu.html, MARGES_MM[o.marges])}>Enregistrer en PDF</button>
            <button type="button" onClick={surFermer}>Fermer</button>
          </footer>
        </div>
        {/* Aucun script n'est autorisé dans l'aperçu ; allow-modals sert à la fenêtre d'impression. */}
        <div className="impression-apercu">
          <div className="impression-pages">
            <button type="button" aria-label="Page précédente" disabled={vue <= 1} onClick={() => allerPage(vue - 1)}><Icone nom="gaucheF" taille={15} /></button>
            <span role="status">Page {total ? vue : 0} / {total}</span>
            <button type="button" aria-label="Page suivante" disabled={vue >= total} onClick={() => allerPage(vue + 1)}><Icone nom="droiteF" taille={15} /></button>
          </div>
          <iframe ref={cadre} title={`Aperçu de ${nom}`} sandbox="allow-same-origin allow-modals" srcDoc={rendu.html} onLoad={suivreDefilement} />
        </div>
      </section>
    </div>
  )
}

export interface QuestionProps {
  titre: string; texte: string; liste?: string[]; oui?: string; non?: string; sinon?: string; danger?: boolean
  surReponse: (r: string | null) => void
}
/** Question Oui / Non. Échap ou la croix : on ne change rien. */
export function Question({ titre, texte, liste, oui = 'Oui', non = 'Non', sinon, danger, surReponse }: QuestionProps) {
  return (
    <div className="tableur-voile" onKeyDown={(e) => { e.stopPropagation(); if (e.key === 'Escape') surReponse(null) }}>
      <section className="tableur-question" role="alertdialog" aria-modal="true" aria-label={titre}>
        <header><h2>{titre}</h2><button type="button" aria-label="Annuler" title="Annuler" onClick={() => surReponse(null)}><Icone nom="fermer" taille={16} /></button></header>
        <p>{texte}</p>
        {!!liste?.length && <ul>{liste.map((x) => <li key={x}>{x}</li>)}</ul>}
        {sinon && <p>{sinon}</p>}
        <footer>
          <button type="button" className={danger ? 'danger' : 'fort'} autoFocus={!danger} onClick={() => surReponse('oui')}>{oui}</button>
          <button type="button" autoFocus={danger} onClick={() => surReponse('non')}>{non}</button>
        </footer>
      </section>
    </div>
  )
}

export interface EtatSam { occupe: boolean; accord: boolean; reponse: string; surVoir: () => void }
export function ColonneSam({ contexte, erreur, aFormule, etat, demande, surDemande, surEnvoyer, proposition, surAccepter, surRefuser, surFermer }: {
  contexte: string; erreur?: string; aFormule: boolean; etat?: EtatSam; demande: string; surDemande: (t: string) => void
  surEnvoyer: (t: string) => void; proposition: Record<string, string> | null; surAccepter: () => void; surRefuser: () => void; surFermer: () => void
}) {
  const occupe = !!etat?.occupe
  const reponse = (etat?.reponse ?? '').replace(/:::[\s\S]*?(:::|$)/g, '').trim()
  const idees = [
    erreur && `Explique et corrige l’erreur ${erreur}`, aFormule && 'Explique cette formule simplement',
    'Propose une formule pour cette case', 'Relis le tableau et signale les erreurs',
  ].filter((x): x is string => !!x)
  return (
    <aside className="tableur-colonne-sam" aria-label="Demander à SAM">
      <header><Icone nom="sam" taille={18} /><strong>Demander à SAM</strong>
        <button type="button" aria-label="Fermer la colonne SAM" onClick={surFermer}><Icone nom="croix" taille={16} /></button></header>
      <p className="sam-contexte">SAM regarde : <strong>{contexte}</strong></p>
      <div className="sam-fil" aria-live="polite">
        {proposition && (
          <div className="sam-proposition"><strong>SAM propose d’écrire :</strong>
            <ul>{Object.entries(proposition).slice(0, 12).map(([r, t]) => <li key={r}>{r} : <code>{t}</code></li>)}</ul>
            {Object.keys(proposition).length > 12 && <p>et {Object.keys(proposition).length - 12} autres cases.</p>}
            <button type="button" className="fort" aria-label="Accepter la proposition" onClick={surAccepter}>Accepter</button>
            <button type="button" aria-label="Refuser la proposition" onClick={surRefuser}>Refuser</button></div>
        )}
        {etat?.accord ? (
          <div className="sam-proposition">SAM attend ton accord. <button type="button" onClick={etat.surVoir}>Voir dans la conversation</button></div>
        ) : occupe ? <p role="status">SAM réfléchit…</p> : reponse ? <p className="sam-reponse">{reponse}</p>
          : !proposition && <p>Choisis une case ou une plage, puis pose ta question. SAM propose, et rien ne change sans ton accord.</p>}
      </div>
      <div className="sam-idees">{idees.map((i) => <button key={i} type="button" disabled={occupe} onClick={() => surEnvoyer(i)}>{i}</button>)}</div>
      <form onSubmit={(e) => { e.preventDefault(); if (demande.trim()) surEnvoyer(demande) }}>
        <textarea rows={3} aria-label="Ta demande à SAM" placeholder="Ex. : calcule le total par client" value={demande} onChange={(e) => surDemande(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (demande.trim() && !occupe) surEnvoyer(demande) } }} />
        <button type="submit" className="fort" disabled={occupe || !demande.trim()}>Envoyer</button>
      </form>
    </aside>
  )
}

export function PanneauVerification({ problemes, surAller, surFermer }: { problemes: Probleme[]; surAller: (p: Probleme) => void; surFermer: () => void }) {
  return (
    <section className="tableur-fenetre" role="dialog" aria-label="Vérification du classeur">
      <header><strong>{problemes.length ? `${problemes.length} point${problemes.length > 1 ? 's' : ''} à regarder` : 'Rien à signaler'}</strong>
        <button type="button" aria-label="Fermer la vérification" onClick={surFermer}><Icone nom="croix" taille={16} /></button></header>
      {problemes.length ? <div className="assistant-liste">{problemes.slice(0, 200).map((p, i) => (
        <button key={i} type="button" onClick={() => surAller(p)}><strong>{p.feuille} {p.ref}</strong><span>{p.texte}</span></button>
      ))}</div> : <p>Aucune erreur, aucun nombre écrit en texte, aucune somme incomplète.</p>}
    </section>
  )
}

// Calendrier de l'Agenda : mois détaillé, heures (jour et semaine), année
// et petit mois. Affichage seulement : Agenda.tsx garde les données et les
// actions (ouvrir, ajouter, déplacer, annuler).
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { DragEvent, KeyboardEvent } from 'react'
import {
  ajouterJours, dateFr, heureFr, jourISO, lundiDe, estAutomatique, JOURS_FR, MOIS_FR,
  type ElementAgenda,
} from '../../agenda'
import { feriesDu } from '../../jours-feries'
import './agenda-calendrier.css'

export type Categorie = 'rdv' | 'intervention' | 'visite' | 'echeance' | 'contrat' | 'tache'

export const CATEGORIES: Array<[Categorie, string]> = [
  ['rdv', 'Rendez-vous'], ['intervention', 'Interventions'], ['visite', 'Visites'],
  ['echeance', 'Échéances'], ['contrat', 'Contrats'], ['tache', 'Tâches'],
]

export function categorieDe(e: ElementAgenda): Categorie {
  if (e.source === 'tache') return 'tache'
  if (e.source?.startsWith('contrat-')) return 'contrat'
  if (e.genre === 'echeance' || estAutomatique(e)) return 'echeance'
  if (e.type_rdv === 'intervention' || e.type_rdv === 'visite') return e.type_rdv
  return 'rdv'
}

// Numéro de semaine ISO : la semaine appartient à l'année de son jeudi.
export function numeroSemaine(jour: Date): number {
  const jeudi = ajouterJours(lundiDe(jour), 3)
  const premier = lundiDe(new Date(jeudi.getFullYear(), 0, 4))
  return 1 + Math.round((lundiDe(jour).getTime() - premier.getTime()) / 604_800_000)
}

type ParJour = Map<string, ElementAgenda[]>

export interface ActionsCalendrier {
  surChoisir: (jour: Date) => void
  surAjouter: (iso: string, heure?: string) => void
  surOuvrir: (e: ElementAgenda) => void
  surPrendre: (e: ElementAgenda) => void
  surDeposer: (jour: Date, heure?: string) => void
}

interface VueProps extends ActionsCalendrier {
  ancre: Date
  parJour: ParJour
}

const classes = (e: ElementAgenda) =>
  `cal-evt cal-${categorieDe(e)}${e.en_retard ? ' cal-retard' : ''}${e.statut !== 'a_faire' ? ' cal-fini' : ''}`

const resume = (e: ElementAgenda) => [
  heureFr(e.debut, e.journee_entiere), e.titre, e.client, e.lieu,
].filter(Boolean).join(' — ')

const accepter = (ev: DragEvent) => ev.preventDefault()

function Puce({ e, surOuvrir, surPrendre }: { e: ElementAgenda } & Pick<ActionsCalendrier, 'surOuvrir' | 'surPrendre'>) {
  return (
    <button
      type="button"
      className={classes(e)}
      title={resume(e)}
      draggable={!estAutomatique(e)}
      onDragStart={() => surPrendre(e)}
      onClick={(ev) => { ev.stopPropagation(); surOuvrir(e) }}
    >
      {!e.journee_entiere && <b>{heureFr(e.debut, false)}</b>} {e.titre}
    </button>
  )
}

const MAX_PUCES = 3

export function VueMois({ ancre, parJour, surChoisir, surAjouter, surOuvrir, surPrendre, surDeposer }: VueProps) {
  const grille = useRef<HTMLDivElement | null>(null)
  const auClavier = useRef(false)
  const choisi = jourISO(ancre)
  const aujourdhui = jourISO(new Date())
  const debut = lundiDe(new Date(ancre.getFullYear(), ancre.getMonth(), 1))
  const fin = new Date(ancre.getFullYear(), ancre.getMonth() + 1, 0)
  const semaines = Math.ceil((Math.round((fin.getTime() - debut.getTime()) / 86_400_000) + 1) / 7)

  useEffect(() => {
    if (!auClavier.current) return
    auClavier.current = false
    grille.current?.querySelector<HTMLElement>('.cal-num[aria-current]')?.focus()
  }, [choisi])

  function clavier(ev: KeyboardEvent) {
    const pas: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }
    const mois = ev.key === 'PageUp' ? -1 : ev.key === 'PageDown' ? 1 : 0
    if (!(ev.key in pas) && !mois) return
    ev.preventDefault()
    auClavier.current = true
    surChoisir(mois
      ? new Date(ancre.getFullYear(), ancre.getMonth() + mois, 1)
      : ajouterJours(ancre, pas[ev.key] ?? 0))
  }

  return (
    <div className="cal-mois" ref={grille}>
      {JOURS_FR.map((j) => <span key={j} className="cal-tete-jour" aria-hidden="true">{j}</span>)}
      {Array.from({ length: semaines * 7 }, (_, i) => {
        const jour = ajouterJours(debut, i)
        const iso = jourISO(jour)
        const evts = parJour.get(iso) ?? []
        const feries = feriesDu(iso)
        // Une ligne de plus tient à la place de « + 1 autre ».
        const montres = evts.length > MAX_PUCES + 1 ? MAX_PUCES : evts.length
        return (
          <section
            key={iso}
            className={`cal-case${iso === aujourdhui ? ' cal-aujourdhui' : ''}${iso === choisi ? ' cal-choisi' : ''}${jour.getMonth() !== ancre.getMonth() ? ' cal-hors' : ''}${feries.length > 0 ? ' cal-ferie' : ''}${i % 7 > 4 ? ' cal-weekend' : ''}`}
            aria-label={dateFr(iso)}
            onClick={() => surChoisir(jour)}
            onDoubleClick={() => surAjouter(iso)}
            onDragOver={accepter}
            onDrop={() => surDeposer(jour)}
          >
            <div className="cal-case-tete">
              <button
                type="button"
                className="cal-num"
                tabIndex={iso === choisi ? 0 : -1}
                aria-current={iso === choisi ? 'date' : undefined}
                aria-label={[dateFr(iso), ...feries.map((f) => f.nom), evts.length > 0 ? `${evts.length} au programme` : ''].filter(Boolean).join(', ')}
                onKeyDown={clavier}
              >
                {jour.getDate()}
              </button>
              {i % 7 === 0 && <small title="Numéro de la semaine">S{numeroSemaine(jour)}</small>}
              <button
                type="button"
                className="cal-plus"
                tabIndex={-1}
                aria-label={`Ajouter le ${dateFr(iso)}`}
                title="Ajouter ce jour"
                onClick={(ev) => { ev.stopPropagation(); surAjouter(iso) }}
              >
                +
              </button>
            </div>
            {feries.map((f) => (
              <span key={f.nom} className="cal-nom-ferie" title={f.nom}>{f.nom}</span>
            ))}
            <div className="cal-puces">
              {evts.slice(0, montres).map((e) => (
                <Puce key={`${e.id}-${e.occurrence}`} e={e} surOuvrir={surOuvrir} surPrendre={surPrendre} />
              ))}
              {evts.length > montres && (
                <span className="cal-reste">+ {evts.length - montres} autres</span>
              )}
            </div>
            {evts.length > 0 && (
              <div className="cal-points" aria-hidden="true">
                {evts.slice(0, 4).map((e) => <i key={`${e.id}-${e.occurrence}`} className={classes(e)} />)}
              </div>
            )}
          </section>
        )
      })}
    </div>
  )
}

const HAUTEUR_HEURE = 52
const minutesDe = (e: ElementAgenda) => Number(e.debut.slice(11, 13)) * 60 + Number(e.debut.slice(14, 16))
const dureeDe = (e: ElementAgenda) => Math.max(30, e.duree_minutes || 30)

// Rendez-vous en même temps : côte à côte, par groupe qui se touche.
export function colonnes(evts: ElementAgenda[]): Array<{ e: ElementAgenda; col: number; total: number }> {
  const places: Array<{ e: ElementAgenda; col: number; total: number }> = []
  let groupe: typeof places = []
  let fins: number[] = []
  const clore = () => {
    for (const p of groupe) p.total = fins.length
    groupe = []
    fins = []
  }
  for (const e of [...evts].sort((a, b) => minutesDe(a) - minutesDe(b))) {
    const debut = minutesDe(e)
    if (fins.length > 0 && fins.every((f) => f <= debut)) clore()
    let col = fins.findIndex((f) => f <= debut)
    if (col < 0) col = fins.length
    fins[col] = debut + dureeDe(e)
    const place = { e, col, total: 1 }
    groupe.push(place)
    places.push(place)
  }
  clore()
  return places
}

export function GrilleHeures({ jours, parJour, ancre, surChoisir, surAjouter, surOuvrir, surPrendre, surDeposer }: VueProps & { jours: Date[] }) {
  const zone = useRef<HTMLDivElement | null>(null)
  const [maintenant, setMaintenant] = useState(() => new Date())
  useEffect(() => {
    const id = window.setInterval(() => setMaintenant(new Date()), 60_000)
    return () => window.clearInterval(id)
  }, [])
  // Ouverte sur le début de la journée de travail ; tout le jour reste là.
  useLayoutEffect(() => {
    if (zone.current) zone.current.scrollTop = 7 * HAUTEUR_HEURE
  }, [])
  const aujourdhui = jourISO(maintenant)
  // Demi-heure sous le pointeur.
  const heureSous = (ev: { clientY: number; currentTarget: Element }) => {
    const y = ev.clientY - ev.currentTarget.getBoundingClientRect().top
    const demi = Math.min(47, Math.max(0, Math.floor((y / HAUTEUR_HEURE) * 2)))
    return `${String(Math.floor(demi / 2)).padStart(2, '0')}:${demi % 2 ? '30' : '00'}`
  }
  return (
    <div className={`cal-heures${jours.length === 1 ? ' cal-un-jour' : ''}`} ref={zone}
      style={{ '--cal-jours': jours.length, '--cal-h': `${HAUTEUR_HEURE}px` } as React.CSSProperties}>
      <div className="cal-heures-tete">
        <span className="cal-coin">Journée</span>
        {jours.map((jour) => {
          const iso = jourISO(jour)
          const feries = feriesDu(iso)
          return (
            <div key={iso} className={`${iso === aujourdhui ? 'cal-aujourdhui' : ''}${feries.length > 0 ? ' cal-ferie' : ''}`}
              onDragOver={accepter} onDrop={() => surDeposer(jour)}>
              <button type="button" className="cal-jour-nom"
                aria-current={iso === jourISO(ancre) ? 'date' : undefined}
                onClick={() => surChoisir(jour)}>
                {JOURS_FR[(jour.getDay() + 6) % 7]} <b>{jour.getDate()}</b>
              </button>
              {feries.map((f) => <span key={f.nom} className="cal-nom-ferie">{f.nom}</span>)}
              {(parJour.get(iso) ?? []).filter((e) => e.journee_entiere).map((e) => (
                <Puce key={`${e.id}-${e.occurrence}`} e={e} surOuvrir={surOuvrir} surPrendre={surPrendre} />
              ))}
            </div>
          )
        })}
      </div>
      <div className="cal-heures-corps">
        <div className="cal-echelle" aria-hidden="true">
          {Array.from({ length: 24 }, (_, h) => <span key={h}>{h} h</span>)}
        </div>
        {jours.map((jour) => {
          const iso = jourISO(jour)
          return (
            <div
              key={iso}
              className="cal-colonne"
              title="Cliquer pour ajouter à cette heure"
              onClick={(ev) => surAjouter(iso, heureSous(ev))}
              onDragOver={accepter}
              onDrop={(ev) => surDeposer(jour, heureSous(ev))}
            >
              {colonnes((parJour.get(iso) ?? []).filter((e) => !e.journee_entiere)).map(({ e, col, total }) => (
                <button
                  key={`${e.id}-${e.occurrence}`}
                  type="button"
                  className={classes(e)}
                  title={resume(e)}
                  draggable={!estAutomatique(e)}
                  onDragStart={() => surPrendre(e)}
                  onClick={(ev) => { ev.stopPropagation(); surOuvrir(e) }}
                  style={{
                    top: (minutesDe(e) / 60) * HAUTEUR_HEURE,
                    height: Math.min(dureeDe(e), 1440 - minutesDe(e)) / 60 * HAUTEUR_HEURE - 2,
                    left: `${(col / total) * 100}%`,
                    width: `calc(${100 / total}% - 3px)`,
                    '--cal-haut': `${Math.min(dureeDe(e), 1440 - minutesDe(e)) / 60 * HAUTEUR_HEURE - 2}px`,
                  } as React.CSSProperties}
                >
                  <b>{heureFr(e.debut, false)}</b> {e.titre}
                  {e.client && <small>{e.client}</small>}
                  {e.lieu && <small>{e.lieu}</small>}
                </button>
              ))}
              {iso === aujourdhui && (
                <span className="cal-maintenant" aria-hidden="true"
                  style={{ top: ((maintenant.getHours() * 60 + maintenant.getMinutes()) / 60) * HAUTEUR_HEURE }} />
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

export function MiniMois({ mois, choisi, parJour, surChoisir, surMois }: {
  mois: Date
  choisi: string
  parJour: ParJour
  surChoisir: (jour: Date) => void
  surMois: (premier: Date) => void
}) {
  const premier = new Date(mois.getFullYear(), mois.getMonth(), 1)
  const aujourdhui = jourISO(new Date())
  const vides = (premier.getDay() + 6) % 7
  const nombre = new Date(mois.getFullYear(), mois.getMonth() + 1, 0).getDate()
  return (
    <div className="cal-mini">
      <button type="button" className="cal-mini-titre" onClick={() => surMois(premier)}>
        {MOIS_FR[premier.getMonth()]} {premier.getFullYear()}
      </button>
      <div className="cal-mini-grille">
        {JOURS_FR.map((j) => <span key={j} aria-hidden="true">{j[0]?.toUpperCase()}</span>)}
        {Array.from({ length: vides }, (_, i) => <i key={i} />)}
        {Array.from({ length: nombre }, (_, i) => {
          const jour = new Date(mois.getFullYear(), mois.getMonth(), i + 1)
          const iso = jourISO(jour)
          const n = parJour.get(iso)?.length ?? 0
          const feries = feriesDu(iso)
          const texte = [dateFr(iso), ...feries.map((f) => f.nom), n > 0 ? `${n} au programme` : ''].filter(Boolean).join(', ')
          return (
            <button
              key={iso}
              type="button"
              className={`${iso === aujourdhui ? 'cal-aujourdhui' : ''}${feries.length > 0 ? ' cal-ferie' : ''}${n > 0 ? ' cal-plein' : ''}`}
              aria-current={iso === choisi ? 'date' : undefined}
              aria-label={texte}
              title={texte}
              onClick={() => surChoisir(jour)}
            >
              {i + 1}
            </button>
          )
        })}
      </div>
    </div>
  )
}

export function VueAnnee({ ancre, parJour, surChoisir, surMois }: {
  ancre: Date
  parJour: ParJour
  surChoisir: (jour: Date) => void
  surMois: (premier: Date) => void
}) {
  return (
    <div className="cal-annee">
      {MOIS_FR.map((nom, m) => (
        <MiniMois key={nom} mois={new Date(ancre.getFullYear(), m, 1)} choisi={jourISO(ancre)}
          parJour={parJour} surChoisir={surChoisir} surMois={surMois} />
      ))}
    </div>
  )
}

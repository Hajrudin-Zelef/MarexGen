// Lot 18-4 A : agenda et notes — types et dates en français (miroir de
// src/agenda.py / src/notes.py). Semaine du lundi au dimanche.

export interface RappelSpec {
  genre?: string
  heure?: string
  minutes?: number
  jours?: number
}

export interface ElementAgenda {
  id: string
  genre: 'rendez-vous' | 'echeance'
  titre: string
  debut: string
  journee_entiere: boolean
  duree_minutes: number
  lieu: string
  client: string
  priorite: string
  important: boolean
  note: string
  document: string
  rappels: RappelSpec[]
  repetition: { frequence: string; fin: string; intervalle?: number } | null
  statut: string
  origine: string
  occurrence: string
  repete: boolean
  conflit: boolean
  en_retard: boolean
  statut_affiche: string
  source?: string
  // Lot 18-4 B : type de rendez-vous et échéances document/rapport.
  type_rdv?: string
  rapport_demande?: boolean
  type_document?: string
  sorte?: string
  rdv_id?: string
  rdv_occurrence?: string
  titre_rdv?: string
  debut_rdv?: string
  journee_rdv?: boolean
  semaine_debut?: string
  brouillon_id?: string
  // Lot 18-5 B : dates de contrat calculées.
  contrat_id?: string
  visite_id?: string
  echeance_id?: string
  a_programmer?: boolean
  periode?: string
}

// Échéance calculée depuis un devis, un travail ou une certification :
// elle ne se modifie qu'à sa source.
export function estAutomatique(e: ElementAgenda): boolean {
  return e.origine === 'automatique'
}

// L'agenda a changé ailleurs (carte de SAM, tâche, alerte) : l'écran
// ouvert se recharge.
const AGENDA_CHANGE = 'marexgen:agenda-change'
export function signalerAgenda(): void {
  window.dispatchEvent(new Event(AGENDA_CHANGE))
}
export function ecouterAgenda(surChange: () => void): () => void {
  window.addEventListener(AGENDA_CHANGE, surChange)
  window.addEventListener('focus', surChange)
  return () => {
    window.removeEventListener(AGENDA_CHANGE, surChange)
    window.removeEventListener('focus', surChange)
  }
}

export interface Note {
  id: string
  titre: string
  texte: string
  etiquettes: string[]
  client: string
  epingle: boolean
  cree: string
  modifie: string
  fichier: string
  empreinte: string
}

export interface AlerteAgenda {
  id: string
  element_id: string
  titre: string
  genre: string
  source?: string
  debut: string
  manque?: boolean
  en_retard?: boolean
}

export type VueAgenda = 'jour' | 'semaine' | 'mois' | 'annee' | 'liste'

export const JOURS_FR = [
  'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche',
]
export const MOIS_FR = [
  'janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août',
  'septembre', 'octobre', 'novembre', 'décembre',
]

export function jourISO(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

export function lundiDe(d: Date): Date {
  const copie = new Date(d.getFullYear(), d.getMonth(), d.getDate())
  const ecart = (copie.getDay() + 6) % 7 // lundi = 0
  copie.setDate(copie.getDate() - ecart)
  return copie
}

export function ajouterJours(d: Date, jours: number): Date {
  const copie = new Date(d)
  copie.setDate(copie.getDate() + jours)
  return copie
}

export function dateFr(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso)
  if (!m) return iso
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
  return `${JOURS_FR[(d.getDay() + 6) % 7]} ${d.getDate()} ${MOIS_FR[d.getMonth()]} ${d.getFullYear()}`
}

export function heureFr(debut: string, journeeEntiere: boolean): string {
  if (journeeEntiere) return 'journée entière'
  const m = /T(\d{2}):(\d{2})/.exec(debut)
  if (!m) return ''
  return m[2] === '00' ? `${Number(m[1])} h` : `${Number(m[1])} h ${m[2]}`
}

// Fenêtre à demander au backend selon la vue (bornée : 5 000 éléments
// sans ralentir l'écran, on ne charge que la période montrée).
export function fenetreVue(
  vue: VueAgenda,
  ancre: Date,
): { debut: string; fin: string; jours: Date[] } {
  if (vue === 'jour') {
    const debut = new Date(ancre.getFullYear(), ancre.getMonth(), ancre.getDate())
    return {
      debut: jourISO(debut),
      fin: jourISO(ajouterJours(debut, 1)),
      jours: [debut],
    }
  }
  if (vue === 'semaine') {
    const lundi = lundiDe(ancre)
    return {
      debut: jourISO(lundi),
      fin: jourISO(ajouterJours(lundi, 7)),
      jours: Array.from({ length: 7 }, (_, i) => ajouterJours(lundi, i)),
    }
  }
  if (vue === 'mois') {
    const premier = new Date(ancre.getFullYear(), ancre.getMonth(), 1)
    const debut = lundiDe(premier)
    const jours = Array.from({ length: 42 }, (_, i) => ajouterJours(debut, i))
    return { debut: jourISO(debut), fin: jourISO(ajouterJours(debut, 42)), jours }
  }
  if (vue === 'annee') {
    const an = ancre.getFullYear()
    return { debut: `${an}-01-01`, fin: `${an + 1}-01-01`, jours: [] }
  }
  // Liste : retards + 90 jours à venir.
  const debut = ajouterJours(new Date(), -370)
  return {
    debut: jourISO(debut),
    fin: jourISO(ajouterJours(new Date(), 90)),
    jours: [],
  }
}

export function titrePeriode(vue: VueAgenda, ancre: Date): string {
  if (vue === 'jour') return dateFr(jourISO(ancre))
  if (vue === 'semaine') {
    const lundi = lundiDe(ancre)
    const dimanche = ajouterJours(lundi, 6)
    return `Semaine du ${lundi.getDate()} ${MOIS_FR[lundi.getMonth()]} au ${dimanche.getDate()} ${MOIS_FR[dimanche.getMonth()]} ${dimanche.getFullYear()}`
  }
  if (vue === 'mois') return `${MOIS_FR[ancre.getMonth()]} ${ancre.getFullYear()}`
  if (vue === 'annee') return String(ancre.getFullYear())
  return 'À venir et en retard'
}

// Carte de SAM : {"type":"agenda","proposition":"ABC123"} — numéro court
// seulement, le contenu vient de l'appli (AgendaProposition).
export function numeroPropositionAgenda(source: string): string | null {
  try {
    const d = JSON.parse(source) as Record<string, unknown>
    if (d.type !== 'agenda') return null
    const numero = typeof d.proposition === 'string' ? d.proposition : ''
    return /^[A-Z0-9]{6}$/.test(numero) ? numero : null
  } catch {
    return null
  }
}

export function lireAlertes(brut: unknown): AlerteAgenda[] {
  if (!Array.isArray(brut)) return []
  return brut
    .filter((x): x is Record<string, unknown> => typeof x === 'object' && x !== null)
    .map((a) => ({
      id: String(a.id ?? ''),
      element_id: String(a.element_id ?? ''),
      titre: String(a.titre ?? ''),
      genre: String(a.genre ?? ''),
      source: String(a.source ?? ''),
      debut: String(a.debut ?? ''),
      manque: a.manque === true,
      en_retard: a.en_retard === true,
    }))
    .filter((a) => a.id && a.titre)
}

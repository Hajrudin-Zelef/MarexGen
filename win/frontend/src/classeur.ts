// Lot 19-20 : le classeur de SAM — types et normalisation tolérante des
// réponses du pont (même forme que src/classeur.py). Aucun mot « wiki »,
// « RAG » ou « LLM » à l'écran : partout « Classeur ».

import { formaterDateListe } from './listes'

export interface FaitClasseur {
  index: number
  date: string
  origine: string
  texte: string
}

export interface FicheClasseur {
  cle: string
  rayon: string
  nom: string
  titre: string
  autres_noms: string[]
  liens: string[]
  privee: boolean
  maj: string
  nb_faits: number
  faits: FaitClasseur[]
}

export interface ResumeFicheClasseur {
  cle: string
  rayon: string
  nom: string
  titre: string
  autres_noms: string[]
  privee: boolean
  maj: string
  nb_faits: number
  apercu: string
}

export interface RayonClasseur {
  id: string
  nom: string
  nombre: number
}

export interface CorbeilleClasseur {
  id: string
  titre: string
  rayon: string
  date: string
  jours_restants: number
}

export interface EtatClasseur {
  fiches: ResumeFicheClasseur[]
  rayons: RayonClasseur[]
  corbeille: CorbeilleClasseur[]
}

export interface NoteClasseur {
  cle: string
  titre: string
  rayon?: string
  action?: string
}

export interface GroupeNotesClasseur {
  note_id: string
  tour?: string | number
  session?: string
  notes: NoteClasseur[]
}

export const CLASSEUR_VIDE: EtatClasseur = { fiches: [], rayons: [], corbeille: [] }

export const TEXTE_CLASSEUR_VIDE =
  "SAM notera ici ce qu'il apprend avec toi : pannes, matériel, prix, méthodes. Tu peux tout corriger."

export const PHRASE_CLASSEUR_REGLAGE =
  "Les fiches restent sur ce PC. Une fiche utile est envoyée au modèle d'IA avec ton message, sauf si elle est privée."

export const NOMS_RAYONS: Record<string, string> = {
  materiel: 'Matériel',
  pannes: 'Pannes',
  clients: 'Clients',
  fournisseurs: 'Fournisseurs',
  methodes: 'Méthodes',
  habitudes: 'Habitudes',
  divers: 'Divers',
}

// Dessins de monpc-dessins : un par rayon, pour le reconnaître d'un coup d'œil.
const ICONES_RAYONS: Record<string, string> = {
  materiel: 'imprimantes',
  pannes: 'reparations',
  clients: 'sam',
  fournisseurs: 'prix',
  methodes: 'faire',
  habitudes: 'semaine',
  divers: 'notes',
}

export function iconeRayon(id: string): string {
  return ICONES_RAYONS[id] ?? 'notes'
}

export function compterNotes(n: number): string {
  return n > 1 ? `${n} notes` : n === 1 ? '1 note' : 'aucune note'
}

// « aujourd'hui », « hier », sinon la date : plus vite lu qu'un 31/12/2026.
export function jourClasseur(iso: string, maintenant = new Date()): string {
  if (!/^\d{4}-\d{2}-\d{2}/.test(iso)) return iso
  const jour = Date.parse(`${iso.slice(0, 10)}T00:00:00Z`)
  const ici = Date.UTC(maintenant.getFullYear(), maintenant.getMonth(), maintenant.getDate())
  const ecart = Math.round((ici - jour) / 86_400_000)
  if (ecart === 0) return "aujourd'hui"
  if (ecart === 1) return 'hier'
  return formaterDateListe(iso)
}

export function phraseOrigine(origine: string): string {
  return origine === 'constaté' ? "SAM l'a constaté" : "Tu l'as dit"
}

export function nomRayon(id: string): string {
  return NOMS_RAYONS[id] ?? id
}

function texte(valeur: unknown): string {
  return typeof valeur === 'string' ? valeur : valeur == null ? '' : String(valeur)
}

function booleen(valeur: unknown): boolean {
  return valeur === true
}

function listeTextes(valeur: unknown): string[] {
  return Array.isArray(valeur)
    ? valeur.filter((v): v is string => typeof v === 'string' && v.trim() !== '')
    : []
}

export function normaliserResumeFiche(brut: unknown): ResumeFicheClasseur | null {
  if (!brut || typeof brut !== 'object') return null
  const o = brut as Record<string, unknown>
  const cle = texte(o.cle).trim()
  if (!cle) return null
  return {
    cle,
    rayon: texte(o.rayon),
    nom: texte(o.nom),
    titre: texte(o.titre) || cle,
    autres_noms: listeTextes(o.autres_noms),
    privee: booleen(o.privee),
    maj: texte(o.maj),
    nb_faits: Number(o.nb_faits) || 0,
    apercu: texte(o.apercu),
  }
}

export function normaliserFiche(brut: unknown): FicheClasseur | null {
  if (!brut || typeof brut !== 'object') return null
  const o = brut as Record<string, unknown>
  const cle = texte(o.cle).trim()
  if (!cle) return null
  const faitsBruts = Array.isArray(o.faits) ? o.faits : []
  const faits: FaitClasseur[] = faitsBruts.flatMap((f, position) => {
    if (!f || typeof f !== 'object') return []
    const d = f as Record<string, unknown>
    const contenu = texte(d.texte)
    if (!contenu) return []
    return [{
      index: typeof d.index === 'number' ? d.index : position,
      date: texte(d.date),
      origine: texte(d.origine) || 'dit',
      texte: contenu,
    }]
  })
  return {
    cle,
    rayon: texte(o.rayon),
    nom: texte(o.nom),
    titre: texte(o.titre) || cle,
    autres_noms: listeTextes(o.autres_noms),
    liens: listeTextes(o.liens),
    privee: booleen(o.privee),
    maj: texte(o.maj),
    nb_faits: Number(o.nb_faits) || faits.length,
    faits,
  }
}

export function normaliserEtatClasseur(brut: unknown): EtatClasseur {
  if (!brut || typeof brut !== 'object') return { ...CLASSEUR_VIDE }
  const o = brut as Record<string, unknown>
  const fiches = (Array.isArray(o.fiches) ? o.fiches : [])
    .map(normaliserResumeFiche)
    .filter((f): f is ResumeFicheClasseur => f !== null)
  const rayons = (Array.isArray(o.rayons) ? o.rayons : []).flatMap((r) => {
    if (!r || typeof r !== 'object') return []
    const d = r as Record<string, unknown>
    const id = texte(d.id)
    if (!id) return []
    return [{
      id,
      nom: texte(d.nom) || nomRayon(id),
      nombre: Number(d.nombre) || 0,
    }]
  })
  const corbeille = (Array.isArray(o.corbeille) ? o.corbeille : []).flatMap((c) => {
    if (!c || typeof c !== 'object') return []
    const d = c as Record<string, unknown>
    const id = texte(d.id)
    if (!id) return []
    return [{
      id,
      titre: texte(d.titre) || id,
      rayon: texte(d.rayon),
      date: texte(d.date),
      jours_restants: Number(d.jours_restants) || 0,
    }]
  })
  return { fiches, rayons, corbeille }
}

export function normaliserNoteEvenement(brut: unknown): GroupeNotesClasseur | null {
  if (!brut || typeof brut !== 'object') return null
  const o = brut as Record<string, unknown>
  const note_id = texte(o.note_id).trim()
  if (!note_id) return null
  const notes = (Array.isArray(o.notes) ? o.notes : []).flatMap((n) => {
    if (!n || typeof n !== 'object') return []
    const d = n as Record<string, unknown>
    const cle = texte(d.cle).trim()
    const titre = texte(d.titre).trim()
    if (!cle || !titre) return []
    return [{
      cle,
      titre,
      rayon: texte(d.rayon) || undefined,
      action: texte(d.action) || undefined,
    }]
  })
  if (notes.length === 0) return null
  return {
    note_id,
    tour: typeof o.tour === 'string' || typeof o.tour === 'number' ? o.tour : undefined,
    session: texte(o.session) || undefined,
    notes,
  }
}

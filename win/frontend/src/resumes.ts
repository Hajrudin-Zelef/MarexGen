// Lot 19-35 : page « Résumés du matin » — jours, mois et données du résumé.
// Les dates viennent du titre (« Résumé du matin — jj/mm/aaaa ») ou, à
// défaut, de la date de dernière modification de la session.
import type { SessionInfo } from './wails'

export interface DonneesResume {
  date: string
  rendez_vous: string[]
  taches: string[]
  retards: string[]
  semaine: string[]
  rappels: string[]
  alertes: string[]
  pc: string[]
}

export interface ResumePage {
  id: string
  titre: string
  date: string
  priorite: string
  texte: string
  donnees: DonneesResume | null
}

export interface JourResume {
  date: string
  session: SessionInfo
}

export interface MoisResumes {
  cle: string
  libelle: string
  jours: JourResume[]
}

export const MOIS_FR = [
  'janvier', 'février', 'mars', 'avril', 'mai', 'juin',
  'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre',
]
export const JOURS_SEMAINE = [
  'dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi',
]

function texte(valeur: unknown): string {
  return typeof valeur === 'string' ? valeur : ''
}

function listeTextes(valeur: unknown): string[] {
  return Array.isArray(valeur)
    ? valeur.filter((v): v is string => typeof v === 'string' && v.trim() !== '')
    : []
}

export function dateDuTitre(titre: string): string {
  const m = /Résumé du matin\s*—\s*(\d{2})\/(\d{2})\/(\d{4})/.exec(titre ?? '')
  return m ? `${m[3]}-${m[2]}-${m[1]}` : ''
}

export function dateResumeSession(session: SessionInfo): string {
  return dateDuTitre(session.titre || '') ||
    (/^\d{4}-\d{2}-\d{2}/.exec(session['modifié'] ?? '')?.[0] ?? '')
}

// Un jour = le résumé le plus récent de ce jour-là ; les autres restent
// sur le disque et ne sont jamais supprimés.
export function joursResumes(sessions: SessionInfo[]): JourResume[] {
  const parJour = new Map<string, SessionInfo>()
  const tries = [...sessions]
    .filter((s) => s.resume === true)
    .sort((a, b) => {
      const ma = a['modifié'] ?? ''
      const mb = b['modifié'] ?? ''
      return mb.localeCompare(ma) || a.id.localeCompare(b.id)
    })
  for (const session of tries) {
    const date = dateResumeSession(session)
    if (!date) continue
    if (!parJour.has(date)) parJour.set(date, session)
  }
  return [...parJour.entries()]
    .map(([date, session]) => ({ date, session }))
    .sort((a, b) => b.date.localeCompare(a.date) ||
      (b.session['modifié'] ?? '').localeCompare(a.session['modifié'] ?? ''))
}

// Le pont borne ses listes à 15 lignes, suivies de « … et 4 de plus ».
export function compter(lignes: string[]): number {
  const reste = /^… et (\d+) de plus$/.exec(lignes[lignes.length - 1] ?? '')
  return reste ? lignes.length - 1 + Number(reste[1]) : lignes.length
}

export function moisDeDate(iso: string): { cle: string; libelle: string } {
  const m = /^(\d{4})-(\d{2})/.exec(iso ?? '')
  if (!m) return { cle: 'inconnu', libelle: 'Plus ancien' }
  const mois = Number(m[2])
  if (mois < 1 || mois > 12) return { cle: 'inconnu', libelle: 'Plus ancien' }
  return { cle: `${m[1]}-${m[2]}`, libelle: `${MOIS_FR[mois - 1]} ${m[1]}` }
}

export function grouperParMois(jours: JourResume[]): MoisResumes[] {
  const groupes: MoisResumes[] = []
  for (const jour of jours) {
    const { cle, libelle } = moisDeDate(jour.date)
    const dernier = groupes[groupes.length - 1]
    if (dernier && dernier.cle === cle) dernier.jours.push(jour)
    else groupes.push({ cle, libelle, jours: [jour] })
  }
  return groupes
}

export function dateEnLettres(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? '')
  if (!m) return iso ?? ''
  const annee = Number(m[1])
  const mois = Number(m[2])
  const jour = Number(m[3])
  if (mois < 1 || mois > 12 || jour < 1 || jour > 31) return iso ?? ''
  const d = new Date(Date.UTC(annee, mois - 1, jour))
  if (Number.isNaN(d.getTime())) return iso ?? ''
  return `${JOURS_SEMAINE[d.getUTCDay()]} ${jour} ${MOIS_FR[mois - 1]} ${annee}`
}

export function dateJour(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? '')
  if (!m) return iso ?? ''
  const mois = Number(m[2])
  if (mois < 1 || mois > 12) return iso ?? ''
  return `${Number(m[3])} ${MOIS_FR[mois - 1]} ${m[1]}`
}

export function normaliserDonneesResume(brut: unknown): DonneesResume | null {
  if (!brut || typeof brut !== 'object' || Array.isArray(brut)) return null
  const o = brut as Record<string, unknown>
  return {
    date: texte(o.date),
    rendez_vous: listeTextes(o.rendez_vous),
    taches: listeTextes(o.taches),
    retards: listeTextes(o.retards),
    semaine: listeTextes(o.semaine),
    rappels: listeTextes(o.rappels),
    alertes: listeTextes(o.alertes),
    pc: listeTextes(o.pc),
  }
}

export function normaliserResumePage(brut: unknown): ResumePage | null {
  if (!brut || typeof brut !== 'object' || Array.isArray(brut)) return null
  const o = brut as Record<string, unknown>
  const id = texte(o.id).trim()
  if (!id) return null
  return {
    id,
    titre: texte(o.titre),
    date: texte(o.date),
    priorite: texte(o.priorite),
    texte: texte(o.texte),
    donnees: normaliserDonneesResume(o.donnees),
  }
}

// Lot 19-35 : page « Résumés du matin » — jours, mois et données du résumé.
// Les dates viennent du titre (« Résumé du matin — jj/mm/aaaa ») ou, à
// défaut, de la date de dernière modification de la session.
import type { SessionInfo } from './wails'

export interface ProblemePC {
  cle: string
  titre: string
  chiffre: string
  detail: string
  niveau: string
}

export interface DonneesResume {
  date: string
  rendez_vous: string[]
  taches: string[]
  retards: string[]
  semaine: string[]
  rappels: string[]
  alertes: string[]
  pc: string[]
  problemes_pc: ProblemePC[]
}

export interface ResumePage {
  id: string
  titre: string
  date: string
  priorite: string
  hier: string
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

// Lot 19-38 : les 7 derniers jours du calendrier, aujourd'hui à droite.
// Un jour sans résumé garde sa place, grisé et non cliquable à l'écran.
export interface JourBande {
  date: string
  session: SessionInfo | null
}

export function bandeSeptJours(jours: JourResume[], aujourdhui: string): JourBande[] {
  const parDate = new Map(jours.map((j) => [j.date, j.session]))
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(aujourdhui ?? '')
  if (!m) return []
  const fin = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
  const bande: JourBande[] = []
  for (let i = 6; i >= 0; i--) {
    const d = new Date(fin - i * 86400000)
    const date = d.toISOString().slice(0, 10)
    bande.push({ date, session: parDate.get(date) ?? null })
  }
  return bande
}

export type GenreAFaire = 'retard' | 'rendez-vous' | 'tache' | 'rappel'

export interface ElementAFaire {
  texte: string
  genre: GenreAFaire
}

// « À faire » : retards, rendez-vous, tâches, rappels, dans cet ordre.
// Un même texte n'apparaît qu'une fois (la première place gagne) ; la
// ligne « … et N de plus » des listes bornées n'est pas un élément.
export function aFaire(donnees: DonneesResume): ElementAFaire[] {
  const groupes: [GenreAFaire, string[]][] = [
    ['retard', donnees.retards],
    ['rendez-vous', donnees.rendez_vous],
    ['tache', donnees.taches],
    ['rappel', donnees.rappels],
  ]
  const vus = new Set<string>()
  const elements: ElementAFaire[] = []
  for (const [genre, lignes] of groupes) {
    for (const ligne of lignes) {
      const texte = ligne.trim()
      if (!texte || /^… et \d+ de plus$/.test(texte)) continue
      const cle = texte.toLocaleLowerCase('fr')
      if (vus.has(cle)) continue
      vus.add(cle)
      elements.push({ texte, genre })
    }
  }
  return elements
}

// Ce que les listes bornées ne montrent pas (« … et 4 de plus »).
export function aFaireEnPlus(donnees: DonneesResume): number {
  return [donnees.retards, donnees.rendez_vous].reduce((total, lignes) => {
    const reste = /^… et (\d+) de plus$/.exec(lignes[lignes.length - 1] ?? '')
    return total + (reste ? Number(reste[1]) : 0)
  }, 0)
}

function normaliserProblemesPC(valeur: unknown): ProblemePC[] {
  if (!Array.isArray(valeur)) return []
  const problemes: ProblemePC[] = []
  for (const brut of valeur) {
    if (!brut || typeof brut !== 'object' || Array.isArray(brut)) continue
    const o = brut as Record<string, unknown>
    const titre = texte(o.titre).trim()
    if (!titre) continue
    problemes.push({
      cle: texte(o.cle).trim(),
      titre,
      chiffre: texte(o.chiffre).trim(),
      detail: texte(o.detail).trim(),
      niveau: texte(o.niveau).trim(),
    })
  }
  return problemes.slice(0, 3)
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
    problemes_pc: normaliserProblemesPC(o.problemes_pc),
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
    hier: texte(o.hier),
    texte: texte(o.texte),
    donnees: normaliserDonneesResume(o.donnees),
  }
}

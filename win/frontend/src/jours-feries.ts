// Jours fériés et chômés de Côte d'Ivoire : décret n° 96-205 du 7 mars 1996,
// modifié par le décret n° 2011-371 du 4 novembre 2011. Calcul local, aucun
// réseau. Les fêtes musulmanes suivent le calendrier hégirien de Windows
// (Umm al-Qura) : le gouvernement confirme la date peu avant, elle peut
// bouger d'un jour, d'où `estime`.
import { ajouterJours, jourISO } from './agenda'

export interface JourFerie {
  date: string // AAAA-MM-JJ
  nom: string
  estime: boolean
}

function paques(annee: number): Date { // Meeus, calendrier grégorien
  const a = annee % 19
  const b = Math.floor(annee / 100)
  const c = annee % 100
  const h = (19 * a + b - Math.floor(b / 4) - Math.floor((b - Math.floor((b + 8) / 25) + 1) / 3) + 15) % 30
  const l = (32 + 2 * (b % 4) + 2 * Math.floor(c / 4) - h - (c % 4)) % 7
  const m = Math.floor((a + 11 * h + 22 * l) / 451)
  const n = h + l - 7 * m + 114
  return new Date(annee, Math.floor(n / 31) - 1, (n % 31) + 1)
}

// Mois-jour hégirien -> fête. Le 27 ramadan et le 12 rabia al-awwal sont
// déjà le « lendemain » de la nuit fêtée la veille au soir.
const HEGIRIEN: Record<string, string> = {
  '9-27': 'Lendemain de la Nuit du Destin',
  '10-1': 'Fête du Ramadan (Aïd el-Fitr)',
  '12-10': 'Tabaski (Aïd el-Kébir)',
  '3-12': 'Lendemain du Maouloud',
}

function fetesMusulmanes(annee: number): JourFerie[] {
  let format: Intl.DateTimeFormat
  try {
    format = new Intl.DateTimeFormat('en-u-ca-islamic-umalqura-nu-latn', {
      day: 'numeric', month: 'numeric', timeZone: 'UTC',
    })
    if (format.resolvedOptions().calendar !== 'islamic-umalqura') return []
  } catch {
    return [] // calendrier absent : mieux vaut rien qu'une date fausse
  }
  const fetes: JourFerie[] = []
  for (let t = Date.UTC(annee, 0, 1); t < Date.UTC(annee + 1, 0, 1); t += 86_400_000) {
    const morceaux = format.formatToParts(t)
    const lire = (type: string) => morceaux.find((p) => p.type === type)?.value
    const nom = HEGIRIEN[`${lire('month')}-${lire('day')}`]
    if (nom) fetes.push({ date: new Date(t).toISOString().slice(0, 10), nom, estime: true })
  }
  return fetes
}

const cache = new Map<number, JourFerie[]>()

export function joursFeries(annee: number): JourFerie[] {
  const connu = cache.get(annee)
  if (connu) return connu
  const p = paques(annee)
  const fixe = (mois: number, jour: number, nom: string): JourFerie =>
    ({ date: jourISO(new Date(annee, mois - 1, jour)), nom, estime: false })
  const mobile = (ecart: number, nom: string): JourFerie =>
    ({ date: jourISO(ajouterJours(p, ecart)), nom, estime: false })
  const liste = [
    fixe(1, 1, 'Jour de l’An'),
    mobile(1, 'Lundi de Pâques'),
    fixe(5, 1, 'Fête du Travail'),
    mobile(39, 'Ascension'),
    mobile(50, 'Lundi de Pentecôte'),
    fixe(8, 7, 'Fête nationale'),
    fixe(8, 15, 'Assomption'),
    fixe(11, 1, 'Toussaint'),
    fixe(11, 15, 'Journée nationale de la Paix'),
    fixe(12, 25, 'Noël'),
    ...fetesMusulmanes(annee),
  ]
  // Tombée un dimanche : le lundi est férié aussi, pour ces fêtes seulement.
  const reportees = /^(Fête du Travail|Fête nationale|Noël|Fête du Ramadan|Tabaski)/
  for (const f of [...liste]) {
    const jour = new Date(`${f.date}T12:00:00`)
    if (jour.getDay() === 0 && reportees.test(f.nom)) {
      liste.push({ date: jourISO(ajouterJours(jour, 1)), nom: `Lendemain : ${f.nom}`, estime: f.estime })
    }
  }
  liste.sort((a, b) => a.date.localeCompare(b.date))
  cache.set(annee, liste)
  return liste
}

export function feriesDu(iso: string): JourFerie[] {
  return joursFeries(Number(iso.slice(0, 4))).filter((f) => f.date === iso)
}

export function prochainsFeries(depuis: string, nombre: number): JourFerie[] {
  const annee = Number(depuis.slice(0, 4))
  return [...joursFeries(annee), ...joursFeries(annee + 1)]
    .filter((f) => f.date >= depuis).slice(0, nombre)
}

// Lot 16C « Présence de SAM » : types miroirs du moteur Go et logique
// d'écran pure (réglages, libellés, icônes de sujet, état de pause).
//
// Le moteur Go décide QUAND un message part (fréquence, nuit, pause,
// SAM occupé) et émet « presence:message » ; l'écran ne fait
// qu'afficher la bulle, remonter les gestes (fermer, pas intéressé,
// pause) et l'état de SAM (répond / écoute / parle), et régler les
// préférences. Aucun message n'est inventé ici.

// SortePresence : les quatre familles de messages. Toute autre valeur
// reçue est affichée comme une astuce (jamais d'écran cassé).
export type SortePresence = 'astuce' | 'bien-etre' | 'proverbe' | 'info'

// MessagePresence : charge utile de l'événement « presence:message ».
// source / image / sujet / lien ne servent qu'aux infos ; origine ne
// sert qu'aux proverbes. Tous les champs texte peuvent arriver vides.
export interface MessagePresence {
  id: string
  sorte: SortePresence
  titre: string
  texte: string
  source?: string
  image?: string
  sujet?: string
  lien?: string
  origine?: string
}

// ReglagesPresence : miroir exact du struct Go. pauseJusqua est une
// date RFC 3339, ou vide quand la présence n'est pas en pause.
// nuitDebut / nuitFin sont des heures locales entières (22 et 7).
export interface ReglagesPresence {
  active: boolean
  frequenceMinutes: number
  nuitDebut: number
  nuitFin: number
  astuce: boolean
  bienEtre: boolean
  proverbe: boolean
  info: boolean
  pauseJusqua: string
}

// REGLAGES_PRESENCE_DEFAUT : repli hors application de bureau et avant
// la première lecture — présence active, toutes les sortes, nuit
// 22 h → 7 h. Go fait foi dès que le binding répond.
export const REGLAGES_PRESENCE_DEFAUT: ReglagesPresence = {
  active: true,
  frequenceMinutes: 10,
  nuitDebut: 22,
  nuitFin: 7,
  astuce: true,
  bienEtre: true,
  proverbe: true,
  info: true,
  pauseJusqua: '',
}

// FREQUENCES_PRESENCE : les seuls rythmes proposés à l'écran.
export const FREQUENCES_PRESENCE: Array<{ minutes: number; libelle: string }> = [
  { minutes: 10, libelle: 'Toutes les 10 minutes' },
  { minutes: 30, libelle: 'Toutes les 30 minutes' },
  { minutes: 60, libelle: 'Toutes les heures' },
]

// SORTES_PRESENCE : une case par sorte dans Paramètres > Présence.
export const SORTES_PRESENCE: Array<{ cle: 'astuce' | 'bienEtre' | 'proverbe' | 'info'; libelle: string }> = [
  { cle: 'astuce', libelle: 'Astuces (raccourcis et fonctions de SAM)' },
  { cle: 'bienEtre', libelle: 'Bien-être (pause, posture, hydratation…)' },
  { cle: 'proverbe', libelle: 'Proverbes et citations' },
  { cle: 'info', libelle: 'Infos (titres de tes sources d’actualités)' },
]

// LIBELLES_SORTE : petit surtitre de la bulle, pour situer le message
// d'un coup d'œil (et pour le lecteur d'écran).
export const LIBELLES_SORTE: Record<SortePresence, string> = {
  astuce: 'Astuce',
  'bien-etre': 'Bien-être',
  proverbe: 'Proverbe',
  info: 'Info',
}

const SORTES_CONNUES: SortePresence[] = ['astuce', 'bien-etre', 'proverbe', 'info']

function texte(valeur: unknown): string {
  return typeof valeur === 'string' ? valeur : ''
}

// normaliserMessagePresence : charge utile brute de l'événement →
// message affichable, ou null si rien d'affichable (pas d'id, ni
// titre ni texte). L'écran ne montre jamais une bulle vide.
export function normaliserMessagePresence(brut: unknown): MessagePresence | null {
  if (!brut || typeof brut !== 'object') return null
  const d = brut as Record<string, unknown>
  const id = texte(d.id).trim()
  const titre = texte(d.titre).trim()
  const corps = texte(d.texte).trim()
  if (!id || (!titre && !corps)) return null
  const sorte = SORTES_CONNUES.includes(d.sorte as SortePresence)
    ? (d.sorte as SortePresence)
    : 'astuce'
  return {
    id,
    sorte,
    titre,
    texte: corps,
    source: texte(d.source).trim() || undefined,
    image: texte(d.image).trim() || undefined,
    sujet: texte(d.sujet).trim() || undefined,
    lien: texte(d.lien).trim() || undefined,
    origine: texte(d.origine).trim() || undefined,
  }
}

// normaliserReglagesPresence : réponse Go (ou repli) → réglages
// complets. Un champ absent garde la valeur par défaut, jamais un
// undefined qui décocherait une case en silence.
export function normaliserReglagesPresence(
  brut: Partial<ReglagesPresence> | null | undefined,
): ReglagesPresence {
  const r = brut ?? {}
  return {
    active: typeof r.active === 'boolean' ? r.active : REGLAGES_PRESENCE_DEFAUT.active,
    frequenceMinutes:
      typeof r.frequenceMinutes === 'number' && r.frequenceMinutes > 0
        ? r.frequenceMinutes
        : REGLAGES_PRESENCE_DEFAUT.frequenceMinutes,
    nuitDebut: heureValide(r.nuitDebut) ? (r.nuitDebut as number) : REGLAGES_PRESENCE_DEFAUT.nuitDebut,
    nuitFin: heureValide(r.nuitFin) ? (r.nuitFin as number) : REGLAGES_PRESENCE_DEFAUT.nuitFin,
    astuce: typeof r.astuce === 'boolean' ? r.astuce : true,
    bienEtre: typeof r.bienEtre === 'boolean' ? r.bienEtre : true,
    proverbe: typeof r.proverbe === 'boolean' ? r.proverbe : true,
    info: typeof r.info === 'boolean' ? r.info : true,
    pauseJusqua: texte(r.pauseJusqua),
  }
}

// heureValide : heure locale entière 0..23, le format de Go.
export function heureValide(valeur: unknown): boolean {
  return typeof valeur === 'number' && Number.isInteger(valeur) && valeur >= 0 && valeur <= 23
}

// heureVersChamp / champVersHeure : pont avec les champs heure natifs
// (« HH:00 ») des réglages ; les minutes saisies sont ignorées, Go
// raisonne en heures entières.
export function heureVersChamp(heure: number): string {
  return String(heure).padStart(2, '0') + ':00'
}
export function champVersHeure(valeur: string): number | null {
  const m = /^(\d{2}):(\d{2})$/.exec(valeur)
  if (!m || Number(m[1]) > 23) return null
  return Number(m[1])
}

// enPause : pause encore en cours à l'instant donné (pauseJusqua
// vide, illisible ou passée = pas de pause).
export function enPause(reglages: ReglagesPresence, maintenant: Date = new Date()): boolean {
  if (!reglages.pauseJusqua) return false
  const fin = new Date(reglages.pauseJusqua)
  return !Number.isNaN(fin.getTime()) && fin.getTime() > maintenant.getTime()
}

// libellePause : « en pause jusqu'à 14:30 » le jour même, « jusqu'à
// demain 07:00 » le lendemain, sinon la date courte. Vide hors pause.
export function libellePause(
  reglages: ReglagesPresence,
  maintenant: Date = new Date(),
): string {
  if (!enPause(reglages, maintenant)) return ''
  const fin = new Date(reglages.pauseJusqua)
  const heure = fin.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
  const memeJour = fin.toDateString() === maintenant.toDateString()
  const demain = new Date(maintenant)
  demain.setDate(demain.getDate() + 1)
  if (memeJour) return `En pause jusqu’à ${heure}`
  if (fin.toDateString() === demain.toDateString()) return `En pause jusqu’à demain ${heure}`
  const jour = fin.toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })
  return `En pause jusqu’au ${jour} ${heure}`
}

// ICONES_SUJET : pastille d'une info sans image, selon le sujet de la
// source (mêmes sujets que la page Actualités). Un sujet inconnu ou
// absent garde l'icône générique « info ».
const ICONES_SUJET: Record<string, string> = {
  tech: '💻',
  sciences: '🔬',
  sport: '⚽',
  'ci-afrique': '🌍',
  'monde-eco': '🌐',
  copieurs: '🖨️',
}

export function iconeSujet(sujet: string | undefined): string {
  return (sujet && ICONES_SUJET[sujet]) || '📰'
}

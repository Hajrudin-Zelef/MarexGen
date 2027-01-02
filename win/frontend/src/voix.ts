// Lot 14l : moteur de lecture vocale (WebView2 speechSynthesis, voix de
// Windows locales, rien envoyé à Microsoft). Aucun composant dans ce fichier.
import { masquerLigneSources, decouperCartes } from './reponse'
import { masquerChoix } from './choix'
import { carteFichierDe, carteYoutubeDe, nomDeChemin } from './pieces'
import { enregistrerArretVoix, estMedia, preparerVoix } from './media'
import { fermetureFence, ouvertureFence, type Fence } from './code-montre'

export interface VoixInfo {
  nom: string
  lang: string
  local: boolean
}

export interface GroupesVoix {
  francaises: VoixInfo[]
  autres: VoixInfo[]
  enLigne: VoixInfo[]
}

export interface OptionsVoix {
  voixNom?: string
  vitesse?: number
}

export interface EtatVoix {
  id: string | null
  etat: 'arret' | 'lecture' | 'pause'
  erreur: string | null
}

// Lecture lancée à la fin d'un tour : vaut toujours pour la dernière réponse,
// dont le bloc peut ne pas être encore rendu (réponse très courte).
export const LECTURE_DIRECTE = 'reponse-en-direct'

const ETAT_INITIAL: EtatVoix = { id: null, etat: 'arret', erreur: null }
const ATTENTE_VOIX_MS = 3000
const MAX_LU = 12_000
const SUFFIXE_TRONQUE = " La suite est à l'écran."

let etat: EtatVoix = { ...ETAT_INITIAL }
const abonnesEtat = new Set<(e: EtatVoix) => void>()
const abonnesVoix = new Set<() => void>()
const synthsEcoutees = new WeakSet<object>()

let generation = 0
let morceaux: string[] = []
let indexMorceau = 0
let voixCourante: SpeechSynthesisUtterance | null = null
let optionsCourantes: OptionsVoix = {}
let voixChoisie: SpeechSynthesisVoice | null = null
let attenteVoix: { id: string; texte: string; options: OptionsVoix; generation: number } | null = null

function obtenirSynthese(): SpeechSynthesis | null {
  try {
    const w = window as unknown as { speechSynthesis?: SpeechSynthesis }
    const s = w.speechSynthesis ?? (globalThis as unknown as { speechSynthesis?: SpeechSynthesis }).speechSynthesis
    if (!s || typeof s.speak !== 'function') return null
    return s
  } catch {
    return null
  }
}

// Chromium : cancel() pendant une pause laisse le moteur en pause, et la
// lecture suivante resterait muette. resume() le remet toujours en marche.
function annulerSynthese(synth: SpeechSynthesis): void {
  try {
    if (typeof synth.cancel === 'function') synth.cancel()
    if (typeof synth.resume === 'function') synth.resume()
  } catch {
    /* ignoré */
  }
}

type ConstructeurUtterance = new (texte: string) => SpeechSynthesisUtterance

function obtenirConstructeur(): ConstructeurUtterance | null {
  try {
    const w = window as unknown as { SpeechSynthesisUtterance?: ConstructeurUtterance }
    const g = globalThis as unknown as { SpeechSynthesisUtterance?: ConstructeurUtterance }
    return w.SpeechSynthesisUtterance ?? g.SpeechSynthesisUtterance ?? null
  } catch {
    return null
  }
}

function majEtat(suivant: EtatVoix): void {
  if (etat.id === suivant.id && etat.etat === suivant.etat && etat.erreur === suivant.erreur) return
  etat = { ...suivant }
  for (const cb of [...abonnesEtat]) {
    try {
      cb({ ...etat })
    } catch {
      /* abonné fautif isolé */
    }
  }
}

export function abonnerEtatVoix(cb: (e: EtatVoix) => void): () => void {
  abonnesEtat.add(cb)
  return () => {
    abonnesEtat.delete(cb)
  }
}

export const abonner = abonnerEtatVoix

export function etatVoix(): EtatVoix {
  return { ...etat }
}

function voixDeSynthese(s: SpeechSynthesis): SpeechSynthesisVoice[] {
  try {
    const liste = s.getVoices()
    return Array.isArray(liste) ? liste : []
  } catch {
    return []
  }
}

function decrire(v: SpeechSynthesisVoice): VoixInfo {
  return { nom: String(v.name || ''), lang: String(v.lang || ''), local: v.localService === true }
}

function notifierVoix(): void {
  for (const cb of [...abonnesVoix]) {
    try {
      cb()
    } catch {
      /* ignoré */
    }
  }
}

function surVoixChangeesSynthese(): void {
  notifierVoix()
  const attente = attenteVoix
  if (!attente || attente.generation !== generation) return
  const synth = obtenirSynthese()
  if (!synth) return
  const voix = voixDeSynthese(synth)
  if (voix.length === 0) return // toujours en attente de la liste
  attenteVoix = null
  demarrerAvecVoix(attente.id, attente.texte, attente.options, attente.generation, synth)
}

function installerEcouteur(synth: SpeechSynthesis): void {
  if (synthsEcoutees.has(synth as unknown as object)) return
  synthsEcoutees.add(synth as unknown as object)
  const avecAjout = synth as unknown as {
    addEventListener?: (nom: string, cb: () => void) => void
  }
  if (typeof avecAjout.addEventListener === 'function') {
    try {
      avecAjout.addEventListener('voiceschanged', surVoixChangeesSynthese)
      return
    } catch {
      /* repli propriété */
    }
  }
  try {
    ;(synth as unknown as { onvoiceschanged: (() => void) | null }).onvoiceschanged =
      surVoixChangeesSynthese
  } catch {
    /* ignoré */
  }
}

// Relit la liste (ouverture du volet Voix) et écoute voiceschanged.
export function rafraichirVoix(): GroupesVoix {
  const synth = obtenirSynthese()
  if (synth) installerEcouteur(synth)
  return lireVoixDisponibles()
}

export function surVoixChangees(cb: () => void): () => void {
  abonnesVoix.add(cb)
  const synth = obtenirSynthese()
  if (synth) installerEcouteur(synth)
  return () => {
    abonnesVoix.delete(cb)
  }
}

export function lireVoixDisponibles(): GroupesVoix {
  const synth = obtenirSynthese()
  const voix = synth ? voixDeSynthese(synth) : []
  const groupe: GroupesVoix = { francaises: [], autres: [], enLigne: [] }
  for (const v of voix) {
    const info = decrire(v)
    if (!info.nom) continue
    if (v.localService === false) {
      groupe.enLigne.push(info)
    } else if (v.localService === true) {
      if (/^fr(?:[-_]|$)/i.test(info.lang)) groupe.francaises.push(info)
      else groupe.autres.push(info)
    }
  }
  groupe.francaises.sort((a, b) => {
    const aFr = /^fr[-_]fr$/i.test(a.lang) ? 0 : 1
    const bFr = /^fr[-_]fr$/i.test(b.lang) ? 0 : 1
    return aFr - bFr || a.nom.localeCompare(b.nom)
  })
  return groupe
}

// Choix : voix choisie si elle existe encore, sinon première locale fr-FR,
// sinon première locale fr-*, sinon aucune (jamais une voix d'une autre langue
// en silence ; une voix en ligne n'est prise que si son nom est choisi).
export function choisirVoix(
  voix: SpeechSynthesisVoice[],
  options: OptionsVoix = {},
): SpeechSynthesisVoice | null {
  const demandee = String(options.voixNom ?? '').trim()
  if (demandee) {
    const trouvee = voix.find((v) => String(v.name || '') === demandee)
    if (trouvee) return trouvee
  }
  const localesFr = voix.filter(
    (v) => v.localService === true && /^fr(?:[-_]|$)/i.test(String(v.lang || '')),
  )
  if (localesFr.length === 0) return null
  return localesFr.find((v) => /^fr[-_]fr$/i.test(String(v.lang || ''))) ?? localesFr[0] ?? null
}

export function decouperTexte(texte: string, max = 180): string[] {
  // Chaque ligne (paragraphe, élément de liste) est un morceau distinct :
  // une pause naturelle entre éléments, et jamais de phrase trop longue.
  const lignes = String(texte ?? '')
    .split(/\r?\n/)
    .map((l) => l.replace(/\s+/g, ' ').trim())
    .filter(Boolean)
  const morceaux: string[] = []
  for (const ligne of lignes) {
    if (ligne.length <= max) {
      morceaux.push(ligne)
      continue
    }
    let reste = ligne
    while (reste.length > max) {
      const coupe = trouverCoupe(reste, max)
      const morceau = reste.slice(0, coupe).trim()
      if (morceau) morceaux.push(morceau)
      reste = reste.slice(coupe).trim()
      if (!reste) break
    }
    if (reste) morceaux.push(reste)
  }
  return morceaux
}

function trouverCoupe(texte: string, max: number): number {
  // 1) fin de phrase / ponctuation forte, suivie d'un espace (jamais 3.5 ni 12:30)
  for (let i = Math.min(max, texte.length - 1); i >= 1; i--) {
    const c = texte[i]!
    if ('.!?:;'.includes(c) && (i + 1 >= texte.length || texte[i + 1] === ' ')) {
      if (i + 1 <= max) return i + 1
    }
  }
  // 2) virgule suivie d'un espace
  for (let i = Math.min(max, texte.length - 1); i >= 1; i--) {
    if (texte[i] === ',' && (i + 1 >= texte.length || texte[i + 1] === ' ')) {
      if (i + 1 <= max) return i + 1
    }
  }
  // 3) espace : jamais au milieu d'un mot ni d'un nombre
  for (let i = Math.min(max, texte.length - 1); i >= 1; i--) {
    if (texte[i] === ' ') return i
  }
  // 4) mot unique plus long que max : coupe dure (limite respectée)
  return max
}

function vitesseDe(options: OptionsVoix): number {
  const v = options.vitesse
  if (typeof v !== 'number' || !Number.isFinite(v)) return 1
  return Math.min(1.5, Math.max(0.7, v))
}

export function lire(id: string, texte: string, options: OptionsVoix = {}): void {
  const synth = obtenirSynthese()
  const Ctor = obtenirConstructeur()
  if (!synth || !Ctor) return
  preparerVoix()
  generation += 1
  const gen = generation
  attenteVoix = null
  morceaux = []
  indexMorceau = 0
  voixCourante = null
  voixChoisie = null
  optionsCourantes = { ...options }
  annulerSynthese(synth)
  installerEcouteur(synth)
  const propre = String(texte ?? '').trim()
  if (!propre) {
    majEtat({ id: null, etat: 'arret', erreur: null })
    return
  }
  const voix = voixDeSynthese(synth)
  if (voix.length === 0) {
    // getVoices() est souvent vide au démarrage : on attend voiceschanged.
    attenteVoix = { id, texte: propre, options: optionsCourantes, generation: gen }
    majEtat({ id: null, etat: 'arret', erreur: null })
    // Aucune voix installée : voiceschanged ne vient jamais, le dire.
    setTimeout(() => {
      if (gen !== generation || attenteVoix?.generation !== gen) return
      attenteVoix = null
      demarrerAvecVoix(id, propre, optionsCourantes, gen, synth)
    }, ATTENTE_VOIX_MS)
    return
  }
  demarrerAvecVoix(id, propre, optionsCourantes, gen, synth)
}

function demarrerAvecVoix(
  id: string,
  texte: string,
  options: OptionsVoix,
  gen: number,
  synth: SpeechSynthesis,
): void {
  if (gen !== generation) return
  const voix = voixDeSynthese(synth)
  const choisie = choisirVoix(voix, options)
  if (!choisie) {
    voixChoisie = null
    morceaux = []
    majEtat({ id: null, etat: 'arret', erreur: 'Aucune voix française sur ce PC' })
    return
  }
  const parties = decouperTexte(texte)
  if (parties.length === 0) {
    majEtat({ id: null, etat: 'arret', erreur: null })
    return
  }
  optionsCourantes = { ...options }
  voixChoisie = choisie
  morceaux = parties
  indexMorceau = 0
  majEtat({ id, etat: 'lecture', erreur: null })
  envoyerMorceau(gen, synth)
}

function envoyerMorceau(gen: number, synth: SpeechSynthesis): void {
  if (gen !== generation) return
  if (indexMorceau >= morceaux.length) {
    generation += 1
    voixCourante = null
    voixChoisie = null
    morceaux = []
    majEtat({ id: null, etat: 'arret', erreur: null })
    return
  }
  const Ctor = obtenirConstructeur()
  if (!Ctor) return
  const contenu = morceaux[indexMorceau] ?? ''
  const utterance = new Ctor(contenu)
  try {
    utterance.voice = voixChoisie
    utterance.lang = voixChoisie?.lang || 'fr-FR'
    utterance.rate = vitesseDe(optionsCourantes)
  } catch {
    /* propriétés en lecture seule sur certains moteurs */
  }
  voixCourante = utterance
  utterance.onend = () => {
    if (gen !== generation) return
    if (voixCourante !== utterance) return
    indexMorceau += 1
    envoyerMorceau(gen, synth)
  }
  utterance.onerror = (evenement: SpeechSynthesisErrorEvent) => {
    if (gen !== generation) return
    const erreur = String(evenement?.error ?? '')
    if (erreur === 'canceled' || erreur === 'interrupted') {
      generation += 1
      voixCourante = null
      voixChoisie = null
      morceaux = []
      majEtat({ id: null, etat: 'arret', erreur: null })
      return
    }
    generation += 1
    annulerSynthese(synth)
    voixCourante = null
    voixChoisie = null
    morceaux = []
    majEtat({ id: null, etat: 'arret', erreur: 'La lecture vocale a échoué' })
  }
  try {
    synth.speak(utterance)
  } catch {
    generation += 1
    voixCourante = null
    majEtat({ id: null, etat: 'arret', erreur: 'La lecture vocale a échoué' })
  }
}

export function pause(): void {
  const synth = obtenirSynthese()
  if (!synth || etat.etat !== 'lecture' || !etat.id) return
  try {
    if (typeof synth.pause === 'function') synth.pause()
  } catch {
    return
  }
  majEtat({ ...etat, etat: 'pause' })
}

export function reprendre(): void {
  const synth = obtenirSynthese()
  if (!synth || etat.etat !== 'pause' || !etat.id) return
  try {
    if (typeof synth.resume === 'function') synth.resume()
  } catch {
    return
  }
  majEtat({ ...etat, etat: 'lecture' })
}

export function arreter(): void {
  generation += 1
  attenteVoix = null
  morceaux = []
  indexMorceau = 0
  voixCourante = null
  voixChoisie = null
  const synth = obtenirSynthese()
  if (synth) annulerSynthese(synth)
  majEtat({ id: null, etat: 'arret', erreur: null })
}

// ── Texte lu (fonction pure texteALire) ─────────────────────────────────────
const EMOJIS = /[\p{Extended_Pictographic}\u{1F3FB}-\u{1F3FF}\u{FE0F}\u{200D}\u20E3]/gu

function sansEmojis(texte: string): string {
  return texte.replace(EMOJIS, '')
}

function nettoyerLigne(ligne: string): string {
  let s = ligne
  s = s.replace(/!\[([^\]]*)\]\([^)]*\)/g, '')
  s = s.replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
  s = s.replace(/<https?:\/\/[^>]+>/gi, '')
  s = s.replace(/https?:\/\/[^\s)]+/gi, '')
  s = s.replace(/\[\d+\]/g, '')
  s = s.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, ' ')
  s = s.replace(/[*_`#|~]/g, ' ')
  s = sansEmojis(s)
  return s.replace(/\s+/g, ' ').trim()
}

function titresCarte(source: string): string[] {
  try {
    const d: unknown = JSON.parse(source)
    const objets = Array.isArray(d) ? d : [d]
    const titres: string[] = []
    for (const o of objets) {
      if (!o || typeof o !== 'object') continue
      const carte = o as Record<string, unknown>
      const type = typeof carte.type === 'string' ? carte.type : ''
      // Lot 16E : la carte du Gardien n'a pas de titre à lire (son
      // contenu vient de Go à l'écran, pas du texte de SAM).
      if (type === 'voix' || type === 'sources' || type === 'fichier' || type === 'youtube' || type === 'gardien') {
        if (type === 'youtube' && typeof carte.titre === 'string' && carte.titre.trim()) {
          titres.push(carte.titre.trim())
        }
        continue
      }
      // Lot 19-57 : seul le titre est lu, jamais l'url de la fiche —
      // même si une adresse traîne dans le titre, elle est retirée.
      if (typeof carte.titre === 'string' && carte.titre.trim()) {
        const titre = carte.titre.replace(/https?:\/\/[^\s)]+/gi, '').replace(/\s+/g, ' ').trim()
        if (titre) titres.push(titre)
      }
    }
    return titres
  } catch {
    return []
  }
}

function traiterTexte(texte: string): string[] {
  const lignes = texte.split(/\r?\n/)
  const sortie: string[] = []
  // Lot 17-bis : la voix ne lit pas les blocs de code, montrés (~~~) ou
  // exécutés (```) ; la fence suivie est celle d'ouverture (un ``` cité
  // dans un bloc ~~~ ne le referme pas).
  let fenceCode: Fence | null = null
  let dansTable = false
  for (const brute of lignes) {
    const l = brute.trim()
    if (fenceCode) {
      if (fermetureFence(brute, fenceCode)) fenceCode = null
      dansTable = false
      continue
    }
    const ouverture = ouvertureFence(brute)
    if (ouverture) {
      sortie.push('bloc de code')
      fenceCode = ouverture
      dansTable = false
      continue
    }
    if (!l) {
      dansTable = false
      continue
    }
    const sansMarques = l.replace(/^[\s>*_#•-]+/, '')
    if (/^↳/.test(l) || /^(?:source(?:\(s\)|s)?)\s*:/i.test(l) ||
        /^[ÉE]tape\s*:/i.test(sansMarques)) {
      dansTable = false
      continue
    }
    if (l.includes('|')) {
      if (!dansTable) {
        sortie.push('tableau')
        dansTable = true
      }
      continue
    }
    dansTable = false
    let contenu = l
    const titre = /^#{1,6}\s+(.*)$/.exec(contenu)
    if (titre) contenu = titre[1] ?? ''
    contenu = contenu.replace(/^>\s*/, '')
    const liste = /^(?:[-*+]|\d+[.)])\s+(.*)$/.exec(contenu)
    if (liste) contenu = liste[1] ?? ''
    contenu = nettoyerLigne(contenu)
    if (/[\p{L}\p{N}]/u.test(contenu)) sortie.push(contenu) // ni « --- » ni ponctuation seule
  }
  return sortie
}

function tronquerLu(texte: string): string {
  if (texte.length <= MAX_LU) return texte
  const limite = MAX_LU - SUFFIXE_TRONQUE.length
  const avant = texte.slice(0, limite)
  let coupe = -1
  for (let i = avant.length - 1; i >= 0; i--) {
    if ('.!?…'.includes(avant[i]!)) {
      coupe = i + 1
      break
    }
  }
  let base = coupe > 0 ? avant.slice(0, coupe) : avant
  if (coupe <= 0) {
    const espace = base.lastIndexOf(' ')
    if (espace > 0) base = base.slice(0, espace)
  }
  return `${base.trimEnd()}${SUFFIXE_TRONQUE}`
}

// Transforme le markdown affiché en texte à lire (paragraphes, titres, listes,
// titres de cartes, liens sans adresse). Jamais : code, balises cartes, CHOIX,
// sources, méta, étapes, émojis, tableaux, adresses http, marques Markdown.
export function texteALire(markdown: string): string {
  if (!markdown) return ''
  const brut = masquerLigneSources(masquerChoix(String(markdown)))
  const morceauxSortie: string[] = []
  for (const segment of decouperCartes(brut)) {
    if (segment.genre === 'carte') {
      morceauxSortie.push(...titresCarte(segment.contenu))
    } else if (segment.genre === 'texte') {
      morceauxSortie.push(...traiterTexte(segment.contenu))
    }
  }
  const texte = morceauxSortie.join('\n').replace(/\n{3,}/g, '\n\n').trim()
  if (!texte) return ''
  return tronquerLu(texte)
}

// La carte du tour lance-t-elle déjà un média (lecture auto du 14k) ?
export function aUnMediaAutomatique(markdown: string): boolean {
  if (!markdown) return false
  for (const segment of decouperCartes(markdown)) {
    if (segment.genre !== 'carte') continue
    const fichier = carteFichierDe(segment.contenu)
    if (fichier?.lire && estMedia(nomDeChemin(fichier.chemin))) return true
    const youtube = carteYoutubeDe(segment.contenu)
    if (youtube?.lire) return true
  }
  return false
}

// media.ts rappelle arreter() dès qu'un média ou YouTube démarre.
enregistrerArretVoix(() => arreter())


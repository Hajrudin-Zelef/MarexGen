// Lot 16A : « Mon PC » — types miroirs du moteur Go (win/systeme,
// sante_types.go) et logique d'écran pure (tri des sections, libellés
// d'état écrits, formats, questions pour SAM, pages Windows).
//
// LECTURE SEULE : rien ici n'installe, ne met à jour, ne supprime ni ne
// répare. Les seuls boutons ouvrent une page de Windows (clé fixe, la
// liste des adresses vit côté Go) ou posent une question à SAM dans la
// saisie, sans l'envoyer.

export type NiveauSante = 'vert' | 'orange' | 'rouge' | 'inconnu' | 'absent'

export interface BaseSection {
  cle: string
  nom: string
  niveau: NiveauSante
  phrase: string
  present: boolean
  releveLe?: string // RFC 3339 ; dernier relevé RÉUSSI
  essaiLe?: string // RFC 3339 ; dernier essai, réussi ou non
  erreur?: string // raison en français si la section n'a pas pu être lue
  avertissement?: string // lecture partielle, le reste est montré
}

export interface MajItem {
  titre: string
  date?: string
  depuisJours?: number
  severite?: string
  kb?: string[]
}

export interface SectionMaj extends BaseSection {
  securite: MajItem[]
  autres: MajItem[]
  pilotes: MajItem[]
  redemarrageEnAttente: boolean
  redemarrageDepuis?: string
  redemarrageJours?: number
}

export interface AppliMaj {
  nom: string
  id: string
  version: string
  disponible: string
  source?: string
}

export interface SectionApplis extends BaseSection {
  etat: 'ok' | 'accord-demande' | 'winget-absent'
  total: number
  prioritaires: AppliMaj[] // « à faire en premier »
  autres: AppliMaj[] // repliées à l'écran
}

export interface SectionSecurite extends BaseSection {
  antivirus: Array<{ nom: string; actif: boolean }>
  pareFeu: Array<{ nom: string; actif: boolean }>
  signaturesDate?: string
  signaturesAgeJours?: number
  antivirusIllisible?: boolean
  pareFeuIllisible?: boolean
}

export interface DisquePhysique {
  nom: string
  media?: string
  etat: string // Healthy|Warning|Unhealthy|autre brut
  tailleOctets?: number
  usure?: number // % d'usure si lisible
  usureNote?: string // ex. « non lisible sans droits administrateur »
}

export interface SectionDisque extends BaseSection {
  disques: DisquePhysique[]
}

export interface SectionBatterie extends BaseSection {
  capaciteActuelleMwh?: number
  capaciteOrigineMwh?: number // 0/absent = capacité d'origine inconnue
  santePourcent?: number
}

export interface AppliPlantee {
  nom: string
  nombre: number // 30 jours
  nombre7Jours: number
  derniereDate: string
  module?: string
  code?: string
  phraseCode?: string
}

export interface ArretBrutal {
  date: string
  approximative?: boolean
  ecranBleu?: boolean
}

export interface SectionPlantages extends BaseSection {
  applis: AppliPlantee[]
  arrets: ArretBrutal[]
  arrets30Jours: number
  arrets7Jours: number
  ecransBleus: number
  constat?: string
  causesPossibles?: string[] // présentées comme telles, jamais un diagnostic
}

export interface ElementPlace {
  cle: string
  nom: string
  tailleOctets: number
  absent?: boolean
  partiel?: boolean
  nettoyableSansRisque: boolean
  note?: string
}

export interface SectionPlace extends BaseSection {
  elements: ElementPlace[]
  appDataTop: Array<{ nom: string; tailleOctets: number }>
  totalNettoyableOctets: number
  totalATrierOctets: number
}

export interface CarteReseau {
  type: 'wifi' | 'cable' | string
  debitMbps?: number
  signalPourcent?: number
  bande?: string
  canal?: number
}

export interface SectionReseau extends BaseSection {
  carte?: CarteReseau
  localisationRefusee?: boolean
  boxMs?: number
  boxMaxMs?: number
  internetMs?: number
  internetMaxMs?: number
  dnsOk: boolean
  dnsMs?: number
  httpsOk: boolean
  mesureBloquee?: boolean
  deconnexions7Jours: number
  deconnexionsIllisible?: boolean
  probleme?: 'wifi' | 'cable' | 'connexion' | 'dns' | 'internet' | string
  sansInternet?: boolean
  aucuneConnexion?: boolean
}

export interface Imprimante {
  nom: string
  virtuelle: boolean
  parDefaut: boolean
  reseau?: boolean
  portTeste?: boolean
  portRepond?: boolean
  erreur?: string
  travauxEnAttente: number
  travailPlusAncienMinutes?: number
}

export interface SectionImprimantes extends BaseSection {
  serviceEtat: string
  serviceArrete?: boolean
  parDefaut?: string
  imprimantes: Imprimante[]
  virtuelles: Imprimante[]
  travailBloque?: boolean
  travauxIllisible?: boolean
}

export interface AppareilErreur {
  nom: string
  code: number
  phrase: string
  information?: boolean
}

export interface SectionAppareils extends BaseSection {
  appareils: AppareilErreur[]
}

export interface Conseil {
  id: string
  phrase: string
  raison: string
  action: 'page' | 'sam' | string
  clePage?: string
  question?: string
  gravite: number
}

export interface JourUsage {
  date: string
  minutes: number
  releve?: boolean
}

export interface AppliUsage {
  nom: string
  minutes: number
}

export interface BilanSemaine {
  debut: string
  fin: string
  jours: JourUsage[]
  applications: AppliUsage[]
  arretsBrutaux: number
  plantages: number
  ameliorations: string[]
  degradations: string[]
  joursDonnees: number
  avertissement?: string
}

export interface ChangementEtat {
  date: string
  section: string // clé de section
  de: string
  a: string
  phrase: string
}

export interface ReglagesAlertesSante {
  toutCouper: boolean
  aucunAntivirus: boolean
  pareFeuCoupe: boolean
  disqueNonSain: boolean
  ecranBleu: boolean
  arretsBrutaux: boolean
  redemarrageEnAttente: boolean
  majSecurite: boolean
  appliPlantee: boolean
  imprimanteService: boolean
  travailImpressionBloque: boolean
  appareilEnErreur: boolean
  bilanSemaineBulle: boolean
}

export interface EtatSante {
  version: number
  releveLe?: string
  niveau: 'vert' | 'orange' | 'rouge' | 'inconnu'
  phrase: string
  enCours?: boolean
  verrouille?: boolean
  sections: BaseSection[]
  maj: SectionMaj
  applis: SectionApplis
  securite: SectionSecurite
  disque: SectionDisque
  batterie: SectionBatterie
  plantages: SectionPlantages
  place: SectionPlace
  reseau?: SectionReseau
  imprimantes?: SectionImprimantes
  appareils?: SectionAppareils
  historique: ChangementEtat[]
  reglages?: ReglagesAlertesSante
  conseils?: Conseil[]
  bilan?: BilanSemaine
}

function sectionVide(cle: string, nom: string): BaseSection {
  return { cle, nom, niveau: 'inconnu', phrase: 'Pas encore relevé.', present: true }
}

// ETAT_MONPC_VIDE : avant le premier relevé (ou hors Wails), tout est
// inconnu — jamais « tout va bien ».
export const ETAT_MONPC_VIDE: EtatSante = {
  version: 1,
  niveau: 'inconnu',
  phrase: 'Pas encore de relevé.',
  sections: [],
  maj: {
    ...sectionVide('maj', 'Mises à jour Windows'),
    securite: [], autres: [], pilotes: [], redemarrageEnAttente: false,
  },
  applis: {
    ...sectionVide('applis', 'Applications'),
    etat: 'ok', total: 0, prioritaires: [], autres: [],
  },
  securite: { ...sectionVide('securite', 'Sécurité'), antivirus: [], pareFeu: [] },
  disque: { ...sectionVide('disque', 'Disque'), disques: [] },
  batterie: { ...sectionVide('batterie', 'Batterie') },
  plantages: {
    ...sectionVide('plantages', 'Plantages'),
    applis: [], arrets: [], arrets30Jours: 0, arrets7Jours: 0, ecransBleus: 0,
  },
  place: {
    ...sectionVide('place', 'Place occupée'),
    elements: [], appDataTop: [], totalNettoyableOctets: 0, totalATrierOctets: 0,
  },
  reseau: {
    ...sectionVide('reseau', 'Réseau'),
    dnsOk: false, httpsOk: false, deconnexions7Jours: 0,
  },
  imprimantes: {
    ...sectionVide('imprimantes', 'Imprimantes'),
    serviceEtat: 'inconnu', imprimantes: [], virtuelles: [],
  },
  appareils: {
    ...sectionVide('appareils', 'Appareils'), appareils: [],
  },
  historique: [],
}

export const REGLAGES_ALERTES_DEFAUT: ReglagesAlertesSante = {
  toutCouper: false,
  aucunAntivirus: true,
  pareFeuCoupe: true,
  disqueNonSain: true,
  ecranBleu: true,
  arretsBrutaux: true,
  redemarrageEnAttente: true,
  majSecurite: true,
  appliPlantee: true,
  imprimanteService: true,
  travailImpressionBloque: true,
  appareilEnErreur: true,
  bilanSemaineBulle: true,
}

// Cases de Paramètres > Mon PC, dans l'ordre d'affichage.
export const ALERTES_MONPC: Array<{
  cle: Exclude<keyof ReglagesAlertesSante, 'toutCouper'>
  libelle: string
}> = [
  { cle: 'aucunAntivirus', libelle: 'Aucun antivirus actif' },
  { cle: 'pareFeuCoupe', libelle: 'Pare-feu coupé' },
  { cle: 'disqueNonSain', libelle: 'Disque non sain' },
  { cle: 'ecranBleu', libelle: 'Écran bleu' },
  { cle: 'arretsBrutaux', libelle: 'Arrêts brutaux répétés (3 en 7 jours)' },
  { cle: 'redemarrageEnAttente', libelle: 'Redémarrage en attente depuis 3 jours' },
  { cle: 'majSecurite', libelle: 'Mise à jour de sécurité en attente depuis 7 jours' },
  { cle: 'appliPlantee', libelle: 'Même application plantée 5 fois en 7 jours' },
  { cle: 'imprimanteService', libelle: "Service d'impression arrêté" },
  { cle: 'travailImpressionBloque', libelle: "Travail d'impression bloqué depuis plus de 15 min" },
  { cle: 'appareilEnErreur', libelle: 'Nouvel appareil en erreur' },
]

// L'état est écrit, pas seulement coloré.
export function libelleNiveau(niveau: string): string {
  switch (niveau) {
    case 'rouge': return 'À corriger'
    case 'orange': return 'À surveiller'
    case 'vert': return 'OK'
    default: return 'Non lu'
  }
}

const RANG_NIVEAU: Record<string, number> = { rouge: 0, orange: 1, inconnu: 2, vert: 3 }

// trierSections : rouges d'abord, puis orange, puis non lues, puis OK.
// Les sections absentes (pas de batterie) sont masquées. À niveau égal,
// l'ordre venu de Go est gardé (tri stable).
export function trierSections(sections: BaseSection[]): BaseSection[] {
  return sections
    .filter((s) => s.present && s.niveau !== 'absent')
    .slice()
    .sort((a, b) => (RANG_NIVEAU[a.niveau] ?? 2) - (RANG_NIVEAU[b.niveau] ?? 2))
}

export const NOMS_SECTIONS: Record<string, string> = {
  maj: 'Mises à jour Windows',
  applis: 'Applications',
  securite: 'Sécurité',
  disque: 'Disque',
  batterie: 'Batterie',
  plantages: 'Plantages',
  reseau: 'Réseau',
  imprimantes: 'Imprimantes',
  appareils: 'Appareils',
  place: 'Place occupée',
}

// Page Windows ouvrable par section : clé fixe seulement, l'adresse
// vit côté Go (win/app_monpc.go). Disque et Plantages n'ont pas de
// page dédiée dans la liste du brief : pas de bouton.
export const PAGE_WINDOWS_SECTION: Record<string, { cle: string; libelle: string }> = {
  maj: { cle: 'windows-update', libelle: 'Ouvrir Windows Update' },
  applis: { cle: 'applications', libelle: 'Ouvrir Applications installées' },
  securite: { cle: 'securite', libelle: 'Ouvrir Sécurité Windows' },
  batterie: { cle: 'batterie', libelle: 'Ouvrir Batterie' },
  place: { cle: 'stockage', libelle: 'Ouvrir Stockage' },
  reseau: { cle: 'reseau', libelle: 'Ouvrir Réseau' },
  imprimantes: { cle: 'imprimantes', libelle: 'Ouvrir Imprimantes' },
}

export const LIBELLES_PAGES: Record<string, string> = {
  'windows-update': 'Ouvrir Windows Update',
  applications: 'Ouvrir Applications installées',
  securite: 'Ouvrir Sécurité Windows',
  stockage: 'Ouvrir Stockage',
  batterie: 'Ouvrir Batterie',
  reseau: 'Ouvrir Réseau',
  imprimantes: 'Ouvrir Imprimantes',
}

// dateLisible : Go sérialise un time.Time zéro en année 1 (omitempty
// ne l'omet pas) — une date avant 2000 vaut « pas de date ».
export function dateLisible(valeur?: string): Date | null {
  if (!valeur) return null
  const d = new Date(valeur)
  if (Number.isNaN(d.getTime()) || d.getFullYear() < 2000) return null
  return d
}

const FORMAT_HEURE = new Intl.DateTimeFormat('fr-FR', { hour: '2-digit', minute: '2-digit' })
const FORMAT_JOUR_HEURE = new Intl.DateTimeFormat('fr-FR', {
  day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
})
const FORMAT_JOUR = new Intl.DateTimeFormat('fr-FR', {
  day: 'numeric', month: 'short', year: 'numeric',
})

// heureReleve : « relevé à 14:32 » le jour même, sinon jour + heure.
export function heureReleve(valeur?: string, maintenant = new Date()): string | null {
  const d = dateLisible(valeur)
  if (!d) return null
  const memeJour = d.getFullYear() === maintenant.getFullYear() &&
    d.getMonth() === maintenant.getMonth() && d.getDate() === maintenant.getDate()
  return memeJour ? FORMAT_HEURE.format(d) : FORMAT_JOUR_HEURE.format(d)
}

export function jourLisible(valeur?: string): string | null {
  const d = dateLisible(valeur)
  return d ? FORMAT_JOUR.format(d) : null
}

export function jourHeureLisible(valeur?: string): string | null {
  const d = dateLisible(valeur)
  return d ? FORMAT_JOUR_HEURE.format(d) : null
}

// tailleLisible : octets → « 1,4 Go » (virgule française).
export function tailleLisible(octets: number): string {
  if (!Number.isFinite(octets) || octets <= 0) return '0 o'
  const unites = ['o', 'Ko', 'Mo', 'Go', 'To']
  let valeur = octets
  let i = 0
  while (valeur >= 1024 && i < unites.length - 1) {
    valeur /= 1024
    i++
  }
  // Même arrondi que le moteur Go (tailleLisible/nombre) : une décimale
  // pour les unités, octets entiers.
  const texte = i === 0 ? String(Math.round(valeur)) : valeur.toFixed(1).replace('.', ',')
  return `${texte} ${unites[i]}`
}

export function dureeUsageLisible(minutes: number): string {
  if (!Number.isFinite(minutes) || minutes <= 0) return '0 min'
  const h = Math.floor(minutes / 60)
  const m = Math.round(minutes % 60)
  if (h <= 0) return `${m} min`
  return `${h} h ${String(m).padStart(2, '0')}`
}

// Questions posées à SAM (dans la saisie, sans envoyer) : la phrase de
// la section donne le contexte, SAM lit le détail dans sante.json.
export function questionSection(section: BaseSection): string {
  return `Regarde la section « ${section.nom} » de Mon PC (${section.phrase}) ` +
    'et explique-moi ce que je dois faire.'
}

export function questionGenerale(etat: EtatSante): string {
  return `Regarde l'état de mon PC (${etat.phrase}) et dis-moi par quoi commencer.`
}

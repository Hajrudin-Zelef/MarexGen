// Lot 16A : « Mon PC » — types miroirs du moteur Go (win/systeme,
// sante_types.go) et logique d'écran pure (tri des sections, libellés
// d'état écrits, formats, questions pour SAM, pages Windows).
//
// Lecture seule pour les sections santé : rien ici n'installe, ne met
// à jour ni ne supprime. Les boutons ouvrent une page de Windows (clé
// fixe, la liste des adresses vit côté Go) ou posent une question à
// SAM dans la saisie, sans l'envoyer. Seul le bloc « Gardien » (lot
// 16E, bas de fichier) propose des réparations, et seulement sur un
// clic de l'utilisateur sur « Appliquer ».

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
  // Lot 16E « Gardien du PC » : une case d'alerte par domaine.
  // Facultatives côté écran : un ancien fichier de réglages sans ces
  // champs vaut « activées » (défaut ci-dessous, jamais coupées en
  // silence).
  gardienWifi?: boolean
  gardienImprimante?: boolean
  gardienPilote?: boolean
  gardienSon?: boolean
  gardienPlantage?: boolean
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
  gardienWifi: true,
  gardienImprimante: true,
  gardienPilote: true,
  gardienSon: true,
  gardienPlantage: true,
}

// Cases « Gardien » de Paramètres > Mon PC, une par domaine (lot 16E).
export const ALERTES_GARDIEN: Array<{
  cle: 'gardienWifi' | 'gardienImprimante' | 'gardienPilote' | 'gardienSon' | 'gardienPlantage'
  libelle: string
}> = [
  { cle: 'gardienWifi', libelle: 'Gardien : Wi-Fi et réseau' },
  { cle: 'gardienImprimante', libelle: 'Gardien : imprimante' },
  { cle: 'gardienPilote', libelle: 'Gardien : pilote en erreur' },
  { cle: 'gardienSon', libelle: 'Gardien : son' },
  { cle: 'gardienPlantage', libelle: 'Gardien : écran bleu ou noir' },
]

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

// Une phrase simple par section : ce que c'est, sans terme technique.
export const ROLES_SECTIONS: Record<string, string> = {
  maj: 'Les corrections que Windows propose pour ce PC.',
  applis: 'Les logiciels du PC qui ont une version plus récente.',
  securite: "L'antivirus et le pare-feu, qui protègent le PC.",
  disque: 'Là où tes fichiers sont gardés.',
  batterie: 'Ce que la batterie garde par rapport à son état neuf.',
  plantages: "Les applications ou le PC qui se sont arrêtés d'un coup.",
  reseau: "La connexion du PC jusqu'à la box, puis jusqu'à Internet.",
  imprimantes: "Les imprimantes du PC et ce qui attend d'être imprimé.",
  appareils: 'Ce qui est branché ou intégré au PC.',
  place: 'Ce qui prend de la place sur le disque.',
}

export const GROUPES_SECTIONS: Array<{ nom: string; cles: string[] }> = [
  { nom: 'Protection', cles: ['securite', 'maj', 'applis'] },
  { nom: 'Santé du PC', cles: ['disque', 'batterie', 'plantages', 'place'] },
  { nom: 'Connexions et appareils', cles: ['reseau', 'imprimantes', 'appareils'] },
]

// sectionsMonPC : la liste triée que tous les écrans comptent. Avant la
// première réponse de Go, les dix sections sont là, « Non lu ».
export function sectionsMonPC(etat: EtatSante): BaseSection[] {
  const liste: Array<BaseSection | undefined> = (etat.sections ?? []).length > 0
    ? etat.sections
    : [etat.maj, etat.applis, etat.securite, etat.disque, etat.batterie, etat.plantages,
        etat.reseau, etat.imprimantes, etat.appareils, etat.place]
  return trierSections(liste.filter((s): s is BaseSection => Boolean(s?.cle)))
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

// ── Lot 16E « Gardien du PC » ─────────────────────────────────────
// Types miroirs du contrat Go (bindings GardienEtat / GardienChercher /
// GardienAppliquer / GardienAnnuler / GardienPanne). Règle absolue :
// rien n'est changé sur le PC sans un clic de l'utilisateur sur
// « Appliquer » — l'écran n'envoie que l'identifiant de la panne et
// celui de la réparation, jamais une commande. SAM peut montrer la
// carte d'une panne, il ne peut pas appliquer.

export type GraviteGardien = 'rouge' | 'orange' | 'info' | string

export interface ReparationGardien {
  id: string
  description: string // ce qui va être fait, écrit par Go
  dureeSecondes: number
  admin: boolean // Windows demandera les droits administrateur
  adminSelonWindows?: boolean // selon la configuration de Windows
  redemarrage: boolean // un redémarrage sera nécessaire ensuite
  retourArriere: 'oui' | 'non' | 'sans-objet' | 'point-restauration' | string
  confirmation: boolean // 2e confirmation : action non annulable
}

export interface PanneGardien {
  id: string
  domaine: 'wifi' | 'imprimante' | 'pilote' | 'son' | 'plantage' | string
  gravite: GraviteGardien
  titre: string
  cause: string // cause probable, écrite par Go
  certitude: 'sûre' | 'probable' | string
  preuve: string // ce qui a été lu, avec la date
  solution: string
  pageWindows?: string // clé fixe, ouverte par MonPCOuvrirPageWindows
  reparation?: ReparationGardien
}

export interface ReparationPasseeGardien {
  date: string
  panneId: string
  titre: string
  reparationId: string
  resultat: string
  annulable: boolean
}

export interface ReparationEnCoursGardien {
  panneId: string
  reparationId: string
  titre: string
}

export interface PauseMajGardien {
  connue: boolean // lecture possible ?
  active: boolean
  fin?: string // date de fin de la pause (RFC 3339)
  gereEntreprise?: boolean // PC géré par une entreprise
  phrase?: string // phrase de Go (sécurité, lecture impossible…)
}

export interface EtatGardien {
  verrouille: boolean // coffre verrouillé : rien n'est affiché ni réparé
  enCours: boolean // diagnostic en cours
  diagnosticLe?: string
  pannes: PanneGardien[]
  inconnus: string[] // « pas pu vérifier », jamais « tout va bien »
  dernieresReparations: ReparationPasseeGardien[]
  reparationEnCours?: ReparationEnCoursGardien
  pauseMaj: PauseMajGardien
}

export interface ResultatGardien {
  resultat: string // libellé exact de Go (« Réparé et vérifié »…)
  message: string
  etat: EtatGardien
}

export interface ReponsePanneGardien {
  trouvee: boolean
  panne?: PanneGardien
  etat: EtatGardien
}

export const ETAT_GARDIEN_VIDE: EtatGardien = {
  verrouille: false,
  enCours: false,
  pannes: [],
  inconnus: [],
  dernieresReparations: [],
  pauseMaj: { connue: false, active: false },
}

// normaliserEtatGardien : Go peut rendre des listes null (slice nil) et
// un binding absent rend undefined — l'écran reçoit toujours la forme
// complète, sans jamais inventer une panne ni un « tout va bien ».
export function normaliserEtatGardien(brut: unknown): EtatGardien {
  if (!brut || typeof brut !== 'object') return ETAT_GARDIEN_VIDE
  const e = brut as Partial<EtatGardien>
  return {
    verrouille: Boolean(e.verrouille),
    enCours: Boolean(e.enCours),
    diagnosticLe: typeof e.diagnosticLe === 'string' ? e.diagnosticLe : undefined,
    pannes: Array.isArray(e.pannes) ? e.pannes.filter((p) => p && typeof p.id === 'string') : [],
    inconnus: Array.isArray(e.inconnus)
      ? e.inconnus.filter((x): x is string => typeof x === 'string' && x.trim() !== '')
      : [],
    dernieresReparations: Array.isArray(e.dernieresReparations)
      ? e.dernieresReparations.filter((r) => r && typeof r.panneId === 'string')
      : [],
    reparationEnCours:
      e.reparationEnCours && typeof e.reparationEnCours === 'object'
        ? e.reparationEnCours
        : undefined,
    pauseMaj:
      e.pauseMaj && typeof e.pauseMaj === 'object'
        ? { connue: Boolean(e.pauseMaj.connue), active: Boolean(e.pauseMaj.active),
            fin: e.pauseMaj.fin, gereEntreprise: e.pauseMaj.gereEntreprise,
            phrase: e.pauseMaj.phrase }
        : { connue: false, active: false },
  }
}

const RANG_GRAVITE: Record<string, number> = { rouge: 0, orange: 1, info: 2 }

// trierPannes : les plus graves d'abord (rouge, orange, info), ordre
// de Go gardé à gravité égale (tri stable).
export function trierPannes(pannes: PanneGardien[]): PanneGardien[] {
  return pannes
    .slice()
    .sort((a, b) => (RANG_GRAVITE[a.gravite] ?? 3) - (RANG_GRAVITE[b.gravite] ?? 3))
}

// Mêmes mots que libelleNiveau : une panne et une section de même couleur
// se lisent pareil sur toute la page.
export function libelleGravite(gravite: string): string {
  switch (gravite) {
    case 'rouge': return 'À corriger'
    case 'orange': return 'À surveiller'
    case 'info': return 'Information'
    default: return 'À regarder'
  }
}

export const LIBELLES_DOMAINES_GARDIEN: Record<string, string> = {
  wifi: 'Wi-Fi et réseau',
  imprimante: 'Imprimante',
  pilote: 'Pilote',
  son: 'Son',
  plantage: 'Écran bleu ou noir',
}

export function libelleDomaineGardien(domaine: string): string {
  return LIBELLES_DOMAINES_GARDIEN[domaine] ?? domaine
}

// Ce que la carte dit AVANT le clic : retour en arrière en français
// simple, « non » dit clairement (jamais caché).
export function libelleRetourArriere(valeur: string): string {
  switch (valeur) {
    case 'oui': return 'Retour en arrière possible (bouton « Annuler » après)'
    case 'non': return 'Retour en arrière impossible : ce qui est fait ne pourra pas être annulé'
    case 'sans-objet': return 'Retour en arrière sans objet (rien à défaire)'
    case 'point-restauration':
      return 'Retour en arrière par le point de restauration de Windows (créé avant, MarexGen ne lance jamais la restauration)'
    default: return 'Retour en arrière : non précisé'
  }
}

export function libelleAdminGardien(reparation: ReparationGardien): string {
  if (reparation.adminSelonWindows) {
    return 'Windows peut demander les droits administrateur'
  }
  return reparation.admin
    ? 'Windows demandera les droits administrateur'
    : 'Sans droits administrateur'
}

export function dureeReparationLisible(secondes: number): string {
  if (!Number.isFinite(secondes) || secondes <= 0) return 'quelques secondes'
  if (secondes < 60) return `environ ${Math.round(secondes)} s`
  const minutes = Math.round(secondes / 60)
  return `environ ${minutes} min`
}

// ── Refonte « Mon PC » : sections et Gardien dits d'une seule voix ──

// Section où se voit le sujet d'une panne ; le son n'en a pas.
export const SECTION_DOMAINE: Record<string, string> = {
  wifi: 'reseau',
  imprimante: 'imprimantes',
  pilote: 'appareils',
  plantage: 'plantages',
}

export const SECTIONS_CONSEIL: Record<string, string[]> = {
  'batterie-arrets': ['batterie', 'plantages'],
  'applis-exposees': ['applis'],
  'imprimante-virtuelle': ['imprimantes'],
  'internet-lent': ['reseau'],
  'windows-old': ['place'],
}

// conseilsAffiches : le Gardien montre déjà la panne et sait la réparer,
// le conseil sur le même sujet serait un doublon.
export function conseilsAffiches(conseils: Conseil[], pannes: PanneGardien[]): Conseil[] {
  const deja = pannes.some((p) => p.id === 'imprimante-defaut-virtuelle')
  return deja ? conseils.filter((c) => c.id !== 'imprimante-virtuelle') : conseils
}

// niveauMonPC : le pire entre les sections et les pannes du Gardien. Une
// panne « information » ne change pas l'état général.
export function niveauMonPC(etat: EtatSante, pannes: PanneGardien[]): string {
  return pannes
    .filter((p) => p.gravite === 'rouge' || p.gravite === 'orange')
    .reduce<string>(
      (pire, p) => ((RANG_NIVEAU[p.gravite] ?? 2) < (RANG_NIVEAU[pire] ?? 2) ? p.gravite : pire),
      etat.niveau,
    )
}

export function resumeGardien(etat: EtatGardien | null): string {
  if (!etat) return "Lecture de l'état du Gardien…"
  const n = etat.pannes.length
  if (n > 0) return `${n} panne${n > 1 ? 's' : ''} trouvée${n > 1 ? 's' : ''}`
  return etat.diagnosticLe
    ? 'Aucune panne trouvée au dernier diagnostic.'
    : 'Pas encore de diagnostic : clique sur « Chercher les pannes ».'
}

export function pluriel(n: number, un: string, plusieurs: string): string {
  return `${n} ${n > 1 ? plusieurs : un}`
}

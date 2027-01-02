// Seam testable autour du runtime Wails v2 (pas de bindings générés : la CLI
// wails n'existe pas sur la machine de dev — build réel sur Windows, Task 12).
//
// Contrat Task 7 (win/app.go, win/main.go) :
// - les bindings Go sont exposés sur window.go.main.App (package main, struct
//   App) ; les méthodes sont les bindings PascalCase exacts ;
// - les événements du pont partent en « pont: » + nom IPC (pont:texte_delta,
//   pont:statut, pont:tour_fin {meta}, pont:erreur, pont:crash {tentative},
//   pont:suite_proposee, pont:session_chargee, …) via window.runtime.
//
// `app` et `souscrire` lisent window À CHAQUE appel : les tests injectent
// leurs doubles via vi.stubGlobal('window', …) et le code reste mince.

import type {
  GroupeFournisseurId,
  Parametres,
  PartageInfo,
  ResultatDictee,
  ResultatVocal,
  StatutDictee,
} from './parametres'
import type { ArticleLecture, EtatActu, JourLiens } from './actualites'
import {
  ETAT_GARDIEN_VIDE,
  ETAT_MONPC_VIDE,
  REGLAGES_ALERTES_DEFAUT,
  normaliserEtatGardien,
} from './monpc'
import type {
  EtatGardien,
  EtatSante,
  ReglagesAlertesSante,
  ReponsePanneGardien,
  ResultatGardien,
} from './monpc'
import { REGLAGES_PRESENCE_DEFAUT, normaliserReglagesPresence } from './presence'
import type { ReglagesPresence } from './presence'
import type { OutilEtat } from './outils'
import type { ReglagesSession } from './samagent'
import { ETAT_MODULES_VIDE, type EtatModules } from './modules'

// Lot 10 : fichier décrit par Go (DecrireFichiers / ChoisirFichiers).
export interface InfoFichier {
  id?: string
  nom: string
  chemin?: string
  taille: number
  dossier?: boolean
  erreur?: string
  executable?: boolean
}

// Lot 14j-1 : aperçu et actions sur un fichier enregistré côté Go.
export interface ApercuFichier {
  id?: string
  nom: string
  taille: number
  type: 'texte' | 'image' | 'pdf' | 'autre' | 'introuvable'
  extension?: string
  texte?: string
  erreur?: string
  tropGrand?: boolean
  executable?: boolean
}

export interface ResultatFichier {
  valeur?: string
  erreur?: string
}

// Lot 19-6 : carte « J'installe tes applis : 2 sur 5 » (app_outils.go).
export interface CarteApplisChoisies {
  visible: boolean
  titre: string
  faites: number
  total: number
  restantes: string[]
  noms_restantes: string[]
  message: string
  peut_reprendre: boolean
}

export const CARTE_APPLIS_VIDE: CarteApplisChoisies = {
  visible: false, titre: '', faites: 0, total: 0,
  restantes: [], noms_restantes: [], message: '', peut_reprendre: false,
}

// Lot 18-1 : documents professionnels (bindings Documents*, app_documents.go).
export interface ReglagesDocuments {
  reglages?: {
    version: number
    theme: Record<string, string | number>
    societe: Record<string, string>
    service: Record<string, string>
    responsable: Record<string, string>
    devis: { prefixe: string }
    // Lot 18-5 A : préfixes des contrats (CMT / CLM par défaut).
    contrat_maintenance?: { prefixe: string }
    contrat_location?: { prefixe: string }
  }
  annee?: number
  prochain_numero?: string
  types?: Array<{ type: string; nom: string }>
  avertissements?: string[]
  erreur?: string
  fichier?: InfoFichier
  chemin_pdf?: string
  chemin_word?: string
  note?: string
}

// Lot 10 : contenu du presse-papiers (LirePressePapiers).
export interface ResultatPressePapiers {
  id?: string
  genre?: 'texte' | 'image' | 'vide'
  texte?: string
  tronque?: boolean
  fichier?: string
  nom?: string
  taille?: number
  erreur?: string
}

// Reponse : miroir exact du struct Go (win/app.go) — tags JSON `nom` /
// `message,omitempty`. nom ∈ { auth_ok, auth_erreur, erreur } (erreur = délai
// dépassé côté Go, pont mort).
// Lot 12 : rappel arrivé à l'heure (ou manqué pendant que l'app était fermée).
export interface RappelDu {
  id: string
  quand: string
  texte: string
  manque?: boolean
}

// Lot 18-4 A : Réglages > Alertes (miroir de win/ntfy.go ; le jeton
// n'est jamais rendu, seulement sa présence).
export interface ReglagesAlertes {
  ntfy_actif: boolean
  ntfy_serveur: string
  ntfy_canal: string
  ntfy_avec_titre: boolean
  types: Record<string, boolean>
  rappels_defaut: Array<{ genre?: string; heure?: string; minutes?: number }>
  auto_devis?: boolean
  auto_travail?: boolean
  auto_certification?: boolean
  auto_rapport?: boolean
  auto_contrats?: boolean
  contrats_visite_jours?: number
  contrats_preavis_jours?: number
  contrats_echeance_jours?: number
  contrats_releve_jours?: number
  programmation_ok: boolean
  programmation_verifiee: boolean
  jeton_present?: boolean
  avertissement?: string
  jeton?: string
}

export interface Reponse {
  nom: string
  message?: string
}

// Lot 19-1 : activation d'un autre PC. Le code (12 caractères) n'est
// affiché qu'une fois, à la création ; la clé collée ne revient jamais.
export interface ResultatActivationPreparer {
  code?: string
  fichier?: string
  erreur?: string
}

// Choix du fichier d'activation sur le nouveau PC : seul le nom du
// fichier revient à l'écran, jamais son contenu.
export interface ResultatActivationChoisir {
  nom?: string
  annule?: boolean
  erreur?: string
}

// Premier lancement (activation ou clé propre) : nom 'ok' ou 'erreur' ;
// fournisseur = celui à tester à l'étape « C'est prêt ».
export interface ReponsePremierLancement extends Reponse {
  fournisseur?: string
  licence_presente?: boolean
}

// Lot 19-3 : licence obligatoire. etat : valable / finie / absente /
// invalide / autre_pc / date_fausse / numero_introuvable.
export interface VerdictLicence {
  etat: string
  message: string
  type: string
  creation: string
  fin: string
  numero: string
  identifiant: string
  numero_pc: string
  jours_restants: number
  avertissement: string
  vendeur: boolean
  peut_travailler: boolean
}

// Lot 19-4 : mise à jour (miroir de EtatMiseAJour, app_mise_a_jour.go).
export interface EtatMiseAJour {
  version_actuelle: string
  installee: boolean
  licence_ok: boolean
  prevenir: boolean
  disponible: boolean
  version_disponible: string
  date: string
  nouveautes: string[]
  taille: number
  complet: boolean
  prete: boolean
  telechargement: boolean
  recu: number
  sam_en_cours: boolean
  attente_sam: boolean
  bandeau: boolean
  pastille: boolean
  ecartee: boolean
  message: string
  erreur: string
  message_a_jour: string
  nouveautes_montrees: string[] | null
}

export const ETAT_MAJ_VIDE: EtatMiseAJour = {
  version_actuelle: '', installee: false, licence_ok: false, prevenir: true,
  disponible: false, version_disponible: '', date: '', nouveautes: [],
  taille: 0, complet: false, prete: false, telechargement: false, recu: 0,
  sam_en_cours: false, attente_sam: false, bandeau: false, pastille: false,
  ecartee: false, message: '', erreur: '', message_a_jour: '',
  nouveautes_montrees: null,
}

export interface EntreeRegistreLicence {
  id: string
  nom: string
  numero: string
  type: string
  date: string
  fin: string
}

// « Donner une licence » (vendeur) : la clé secrète et son mot de
// passe ne reviennent jamais à l'écran.
export interface ResultatVendeurLicence {
  visible?: boolean
  deverrouille?: boolean
  licence?: string
  registre?: EntreeRegistreLicence[]
  erreur?: string
}

// ClesCoffre : les 3 volets du setup (Task 4) — chaînes vides = volet passé.
export interface ClesCoffre {
  openrouter_api_key: string
  deepseek_api_key: string
  opencode_go_api_key: string
}

// SessionInfo : miroir exact du struct Go — ATTENTION : la clé JSON du champ
// date est ACCENTUÉE (`json:"modifié"` dans win/app.go, champ de
// Sessions.lister(), src/bridge_sessions.py) ; accès via session['modifié'].
// Emplacement de la page web, en pixels d'écran ; miroir de CadreWeb (Go).
export interface CadreWeb {
  x: number
  y: number
  largeur: number
  hauteur: number
  gauche: number // largeur cachée par un menu de la barre
  echelle: number
  visible: boolean
  rang: number
}

export interface SessionInfo {
  id: string
  titre: string
  'modifié': string
  // Lot 19-29 : résumé du matin ; discute = la personne y a répondu.
  resume?: boolean
  discute?: boolean
  // Lot 19-51 : réponses complètes non lues (pastille dans la liste).
  non_lus?: number
}

// Lot 14d : flux écran du service page.py (binding EcranPageInfo,
// win/app_page.go). url = ws://127.0.0.1:<port>/ecran ; le front ajoute
// ?jeton=… Champs vides = service absent, repli sur le direct actuel.
export interface EcranPageInfo {
  url: string
  jeton: string
}

// Lot 15 : état d'un fournisseur d'IA (binding FournisseursEtat).
// etat ∈ pret / cle_absente / cle_refusee / solde / limite /
// injoignable / eteint (le front tolère les variantes d'écriture).
// indice_cle : 4 derniers caractères au plus, jamais la clé.
// source_cle : « appli » (saisie dans l'appli, prioritaire), « coffre »
// ou « » (aucune). meme_url : une autre IA activée partage cette URL
// (llama.cpp/Strata/Basalt : même port 8080 par défaut).
export interface FournisseurEtat {
  id: string
  nom: string
  groupe: GroupeFournisseurId
  url: string
  modeles: string[]
  actif: boolean
  etat: string
  indice_cle: string
  source_cle: 'appli' | 'coffre' | ''
  meme_url: boolean
  contexte: number
  delai: number
  message: string
}

// Lot 15 : résultat de FournisseurTester (catalogue lu + une très
// courte demande au premier modèle, au clic seulement).
export interface ResultatTestFournisseur {
  fournisseur: string
  etat: string
  message: string
  modele: string
  duree_ms: number
  catalogue: string[]
}

// Contrat des bindings exposés par win/app.go (noms et signatures exacts).
interface AppWails {
  Authentifier(motDePasse: string): Promise<Reponse>
  EnvoyerMessage(texte: string): Promise<void>
  Arreter(): Promise<void>
  MasquerDirect(): Promise<void>
  // Lot 14d : coordonnées du flux écran page.py ({url, jeton} vides si
  // service absent ou coffre verrouillé) — seul canal du jeton vers le front.
  EcranPageInfo(): Promise<EcranPageInfo>
  GodmodeDefinir(password: string, passwordCoffre: string, ancien: string): Promise<void>
  GodmodeDeverrouiller(password: string): Promise<void>
  GodmodeVerrouiller(): Promise<void>
  GodmodeStatut(): Promise<void>
  MoteurStatut(nom: string): Promise<{ enregistree?: boolean; indice?: string; erreur?: string }>
  MoteurEnregistrer(nom: string, cle: string): Promise<{ enregistree?: boolean; indice?: string; erreur?: string }>
  MoteurSupprimer(nom: string): Promise<{ enregistree: boolean; erreur?: string }>
  MoteurTester(nom: string): Promise<{ moteur: string; statut: string; message: string }>
  MoteursStatut(): Promise<{ etat: Record<string, { cause?: string; fin?: number }> }>
  // Lot 15 : fournisseurs d'IA (cartes du volet « API et Modèles »).
  FournisseursEtat(): Promise<{ fournisseurs: FournisseurEtat[] }>
  FournisseurTester(id: string): Promise<ResultatTestFournisseur>
  FournisseurCleEnregistrer(id: string, cle: string, hote: string): Promise<{ enregistree: boolean; indice: string; erreur?: string }>
  FournisseurCleSupprimer(id: string): Promise<{ enregistree: false; erreur?: string }>
  RelancerPont(): Promise<void>
  DefinirFocus(focus: boolean): Promise<void>
  BasculerCompact(compact: boolean): Promise<void>
  CacherFenetre(): Promise<void>
  DefinirMode(mode: string): Promise<void>
  // SAM tient la souris (petite carte « guide »).
  SourisStop(): Promise<void>
  SourisPause(pause: boolean): Promise<void>
  SourisMessage(texte: string): Promise<void>
  DefinirOpacite(pourcent: number): Promise<void>
  DefinirCache(cache: boolean): Promise<void>
  EstAuto(): Promise<boolean>
  PoserAuto(actif: boolean): Promise<void>
  Continuer(valeur: boolean): Promise<void>
  NouvelleSession(): Promise<void>
  // Lot 19-51 : agents de SAM (boutons du bloc, état de la fenêtre
  // pour les non-lus). Arrêter est toujours permis, licence finie
  // comprise (catégories dans win/app_licence.go).
  AgentsRepondreMaintenant(groupeId: string): Promise<void>
  AgentsArreter(groupeId: string): Promise<void>
  AgentsEtat(session: string): Promise<void>
  FenetreEtat(premierPlan: boolean, page: string, discussion: string): Promise<void>
  DiscussionLue(session: string): Promise<void>
  ListerSessions(): Promise<SessionInfo[]>
  OuvrirSession(id: string): Promise<void>
  RenommerSession(id: string, titre: string): Promise<void>
  SupprimerSession(id: string): Promise<void>
  NoterReponse(id: string, valeur: number): Promise<Reponse>
  // Lot 19-20 : classeur de SAM (volet Mémoire > Classeur).
  ClasseurLister(recherche: string, rayon: string): Promise<Record<string, any>>
  ClasseurLire(cle: string): Promise<Record<string, any>>
  ClasseurCorriger(cle: string, index: number, texte: string, origine: string, date: string): Promise<Record<string, any>>
  ClasseurFaitSupprimer(cle: string, index: number): Promise<Record<string, any>>
  ClasseurRenommer(cle: string, titre: string): Promise<Record<string, any>>
  ClasseurPrivee(cle: string, privee: boolean): Promise<Record<string, any>>
  ClasseurSupprimer(cle: string): Promise<Record<string, any>>
  ClasseurRestaurer(corbeille: string): Promise<Record<string, any>>
  ClasseurAnnulerNote(noteId: string): Promise<Record<string, any>>
  ListerMemoire(): Promise<void>
  Memoriser(texte: string): Promise<void>
  Oublier(n: string): Promise<void>
  ContexteInfo(): Promise<void>
  Compacter(): Promise<void>
  ListerModeles(): Promise<void>
  ChoisirModele(index: number): Promise<void>
  SessionReglages(reglages: ReglagesSession): Promise<void>
  Deconnecter(): Promise<void>
  ParametresLire(): Promise<Parametres | null>
  ParametresEcrire(cle: string, valeur: unknown): Promise<Reponse>
  ListerCompetences(): Promise<void>
  // Lot 19-5 : reporter = « Plus tard » (étape mise de côté, représentée à la fin).
  Autoriser(autoriser: boolean, session: boolean, elever: boolean, reporter: boolean): Promise<void>
  // Lot 19-5 : commandes pont reprendre_etape / recherche_spontanee_refuser.
  ReprendreEtape(id: string): Promise<void>
  RechercheSpontaneeRefuser(id: string): Promise<void>
  ListerDepenses(): Promise<void>
  CoffreStatut(): Promise<void>
  CreerCoffre(motDePasse: string, motDePasseApp: string, cles: ClesCoffre): Promise<Reponse>
  CoffreExiste(): Promise<boolean>
  // Lot 19-1 : préparer une activation (Paramètres), la choisir et
  // l'appliquer au premier lancement, ou partir d'une clé propre.
  // Un seul mot de passe : il sert aussi de mot de passe d'application.
  ActivationPreparer(nom: string, fournisseur: string, cle: string, moteurRecherche: string, cleRecherche: string, numeroPC: string, typeLicence: string): Promise<ResultatActivationPreparer>
  ActivationChoisir(): Promise<ResultatActivationChoisir>
  PremierLancementActivation(motDePasse: string, code: string, licence: string): Promise<ReponsePremierLancement>
  PremierLancementCle(motDePasse: string, fournisseur: string, cle: string, licence: string): Promise<ReponsePremierLancement>
  // Lot 19-3 : licence, Ma licence, Donner une licence.
  LicenceEtat(): Promise<VerdictLicence>
  LicenceActiver(texte: string): Promise<VerdictLicence>
  LicenceVendeurEtat(): Promise<ResultatVendeurLicence>
  LicenceVendeurDeverrouiller(motDePasse: string): Promise<ResultatVendeurLicence>
  LicenceVendeurCreer(nom: string, numeroPC: string, typeLicence: string): Promise<ResultatVendeurLicence>
  LicenceVendeurRegistre(): Promise<ResultatVendeurLicence>
  LicenceVendeurRenouveler(id: string): Promise<ResultatVendeurLicence>
  // Lot 19-4 : mise à jour — état, chercher, télécharger, appliquer.
  MiseAJourEtat(): Promise<EtatMiseAJour>
  MiseAJourChercher(): Promise<EtatMiseAJour>
  MiseAJourTelecharger(): Promise<EtatMiseAJour>
  MiseAJourAnnuler(): Promise<EtatMiseAJour>
  MiseAJourAppliquer(attendreSAM: boolean): Promise<EtatMiseAJour>
  MiseAJourPlusTard(): Promise<EtatMiseAJour>
  MiseAJourPrevenir(prevenir: boolean): Promise<EtatMiseAJour>
  MiseAJourNouveautesVues(): Promise<EtatMiseAJour>
  MiseAJourFenetrePrete(): Promise<void>
  ListerNavigateurs(): Promise<void>
  BrowseStatut(): Promise<void>
  SessionRetenue(): Promise<boolean>
  Partager(): Promise<PartageInfo>
  ArreterPartage(): Promise<void>
  StatutPartage(): Promise<PartageInfo>
  DicteeDemarrer(): Promise<ResultatDictee>
  DicteeArreter(): Promise<ResultatDictee>
  StatutDictee(): Promise<StatutDictee>
  // Lot 19-2 : page Outils — état des 9 outils, ouverture de
  // MarexGen-Tools (nom fermé, résolution côté Go, aucun chemin ici).
  OutilsEtat(): Promise<{ outils: OutilEtat[]; erreur?: string }>
  OuvrirMarexGenTools(): Promise<{ valeur?: string; erreur?: string }>
  // Lot 19-6 : modules au choix (liste unique côté Go) et carte des
  // applis choisies à l'installation.
  ModulesEtat(): Promise<EtatModules>
  ModuleDefinir(id: string, allume: boolean): Promise<EtatModules>
  ChromiumAnnuler(): Promise<EtatModules>
  ApplisChoisiesCarte(): Promise<CarteApplisChoisies>
  LancerApplisChoisies(reprise: boolean): Promise<CarteApplisChoisies>
  EnvoyerVocal(audioBase64: string, extension: string, dureeSec: number): Promise<ResultatVocal>
  CompterMemos(id: string): Promise<void>
  ListerTaches(): Promise<void>
  AjouterTache(texte: string): Promise<void>
  AjouterTacheAvecDate(texte: string, date: string): Promise<void>
  DefinirDateTache(id: string, date: string): Promise<void>
  BasculerTache(id: string): Promise<void>
  SupprimerTache(id: string): Promise<void>
  LancerResumeMatin(): Promise<void>
  LireResume(id: string): Promise<void>
  LirePressePapiers(): Promise<ResultatPressePapiers>
  JoindreContenu(nom: string, base64: string): Promise<InfoFichier>
  DecrireFichiers(chemins: string[]): Promise<InfoFichier[]>
  ChoisirFichiers(): Promise<InfoFichier[]>
  ApercuFichier(id: string): Promise<ApercuFichier>
  TelechargerFichier(id: string): Promise<ResultatFichier>
  OuvrirAvec(id: string): Promise<ResultatFichier>
  AfficherDansDossier(id: string): Promise<ResultatFichier>
  MediaUrl(id: string): Promise<ResultatFichier>
  YoutubeUrl(id: string, titre: string): Promise<ResultatFichier>
  LireDansVlc(id: string): Promise<ResultatFichier>
  VlcDisponible(): Promise<boolean>
  OuvrirReglagesVocaux(): Promise<ResultatFichier>
  EnregistrerPartage(contenu: string, demande: string): Promise<ResultatFichier>
  CorpusStatut(): Promise<void>
  CorpusReindexer(): Promise<void>
  CorpusChercher(question: string, dossier: string): Promise<void>
  OuvrirDossierCorpus(chemin: string): Promise<{ valeur?: string; erreur?: string }>
  OuvrirLien(url: string): Promise<void>
  ChoisirDossierCorpus(): Promise<{ valeur?: string; erreur?: string }>
  CacheStatut(): Promise<void>
  CacheVider(): Promise<void>
  RappelsManques(): Promise<RappelDu[]>
  ListerRappels(): Promise<void>
  AjouterRappel(quand: string, texte: string): Promise<void>
  SupprimerRappel(id: string): Promise<void>
  Raccourci(): Promise<{ valeur?: string; erreur?: string }>
  DefinirRaccourci(texte: string): Promise<{ valeur?: string; erreur?: string }>
  RaccourciParler(): Promise<{ valeur?: string; erreur?: string }>
  DefinirRaccourciParler(texte: string): Promise<{ valeur?: string; erreur?: string }>
  EnvoyerMessageVocal(texte: string): Promise<void>
  ActualitesEtat(): Promise<EtatActu>
  ActualitesActualiser(): Promise<boolean>
  // Lot 19-42 : page DuckDuckGo dans Actualités (Windows).
  RechercheWebOuvrir(question: string, cadre: CadreWeb): Promise<{ valeur?: string; erreur?: string }>
  RechercheWebPlacer(cadre: CadreWeb): Promise<void>
  RechercheWebPreparer(): Promise<void>
  NoterLenteur(page: string, ms: number): Promise<void>
  RechercheWebAction(action: 'retour' | 'avancer' | 'actualiser' | 'fermer'): Promise<void>
  ActualitesMarquerVues(): Promise<void>
  ActualitesOuvrir(id: string): Promise<void>
  ActualitesMasquer(id: string, masque: boolean): Promise<void>
  ActualitesImage(id: string): Promise<ResultatFichier>
  ActualitesDefinirActif(actif: boolean): Promise<EtatActu>
  ActualitesSourceActif(id: string, actif: boolean): Promise<EtatActu>
  ActualitesAjouterSource(adresse: string, categorie: string): Promise<{ etat: EtatActu; erreur?: string }>
  ActualitesRetirerSource(id: string): Promise<{ etat: EtatActu; erreur?: string }>
  ActualitesReinitialiserSources(): Promise<EtatActu>
  ActualitesImporterBlogs(contenu: string): Promise<{ etat: EtatActu; ajoutes: number; presents: number; erreur?: string }>
  ActualitesLire(id: string): Promise<ArticleLecture>
  ActualitesOuvrirNavigateur(id: string): Promise<void>
  ActualitesImageLecture(idArticle: string, idImage: string): Promise<ResultatFichier>
  ActualitesRetirerCorpus(id: string): Promise<ResultatFichier>
  ActualitesLiensJours(): Promise<JourLiens[]>
  ActualitesLiensCopie(jour: string, format: string): Promise<ResultatFichier>
  ActualitesLiensMarquer(jour: string, envoye: boolean): Promise<JourLiens[]>
  ActualitesLiensRetirer(jour: string, adresse: string): Promise<JourLiens[]>
  ActualitesLiensDossier(): Promise<ResultatFichier>
  ActualitesDefinirReglagesLecture(garderCorpus: boolean, rappelSoir: boolean, rappelHeure: string): Promise<EtatActu>
  ActualitesRepondreCorpus(accepte: boolean): Promise<EtatActu>
  ActualitesTraduire(id: string): Promise<ArticleLecture>
  ActualitesTraductionArreter(id: string): Promise<void>
  MonPCEtat(): Promise<EtatSante>
  MonPCVerifierMaintenant(): Promise<EtatSante>
  MonPCOuvrirPageWindows(cle: string): Promise<ResultatFichier>
  MonPCReglagesAlertes(): Promise<ReglagesAlertesSante>
  MonPCDefinirReglagesAlertes(r: ReglagesAlertesSante): Promise<ReglagesAlertesSante>
  MonPCIgnorerConseil(id: string): Promise<EtatSante>
  // Lot 16E « Gardien du PC » : l'écran n'envoie que des identifiants
  // (panne + réparation du catalogue Go), jamais une commande.
  GardienEtat(): Promise<EtatGardien>
  GardienChercher(): Promise<EtatGardien>
  GardienAppliquer(panneId: string, reparationId: string): Promise<ResultatGardien>
  GardienAnnuler(panneId: string): Promise<ResultatGardien>
  GardienPanne(id: string): Promise<ReponsePanneGardien>
  // Lot 16C « Présence de SAM » : réglages et gestes de la bulle.
  // L'événement « presence:message » arrive par souscrire, comme
  // « gardien:maj ». PresenceEtatSam dit à Go que SAM répond, écoute
  // ou parle : aucun message ne part pendant ce temps.
  PresenceReglages(): Promise<ReglagesPresence>
  PresenceDefinirReglages(r: ReglagesPresence): Promise<ReglagesPresence>
  PresencePause(mode: '1h' | 'demain' | 'reprendre'): Promise<ReglagesPresence>
  PresenceFermer(id: string): Promise<void>
  PresencePasInteresse(id: string): Promise<void>
  PresenceEtatSam(actif: boolean): Promise<void>
  ParlerTermine(cacheAvant: boolean, modeAvant: string): Promise<void>
  DocumentsLire(): Promise<ReglagesDocuments>
  DocumentsEnregistrer(donnees: Record<string, unknown>): Promise<ReglagesDocuments>
  DocumentsVierge(typeDoc: string): Promise<ReglagesDocuments>
  DocumentsChoisirLogo(): Promise<ReglagesDocuments>
  DocumentsImporterTheme(): Promise<ReglagesDocuments>
  // Lot 18-2 : volet Documents, suivi, nos produits (relais allowlisté).
  DocumentsOutil(commande: string, donnees: Record<string, unknown>): Promise<Record<string, any>>
  DocumentsImporterSuivi(): Promise<Record<string, any>>
  // Lot 18-9 : prix fournisseurs (relais allowlisté vers prix.py).
  PrixOutil(commande: string, donnees: Record<string, unknown>): Promise<Record<string, any>>
  // Lot 18-3 A : Microsoft Office (Réglages > Documents) et accord de la
  // carte « Modifier ce fichier ? » (aucun chemin venu du frontend).
  OfficeVerifier(): Promise<Record<string, any>>
  OfficeProposition(proposition: string): Promise<Record<string, any>>
  OfficeAccord(proposition: string, hash: string): Promise<Record<string, any>>
  // Lot 18-3 B : mode Visible (Arrêter, Enregistrer/Annuler sur clic),
  // carte Ouvrir (« Montre-moi ») et état Filee des Réglages.
  OfficeArreterVisible(proposition: string): Promise<Record<string, any>>
  OfficeVisibleAction(action: string, proposition: string): Promise<Record<string, any>>
  OfficeOuvrir(chemin: string): Promise<Record<string, any>>
  FileeVerifier(): Promise<Record<string, any>>
  FileeChoisirDossier(): Promise<{ valeur?: string; erreur?: string }>
  // Lot 18-1 B : éditeur de modèles (sélecteurs Windows, aucun chemin
  // venu du frontend ; le reste passe par DocumentsOutil modeles-*).
  DocumentsChoisirLogoModele(): Promise<Record<string, any>>
  DocumentsImporterModeles(): Promise<Record<string, any>>
  DocumentsExporterModeles(): Promise<Record<string, any>>
  // Lot 18-2 B : volet Tableur (relais allowlisté + sélecteur Windows).
  TableurOutil(commande: string, donnees: Record<string, unknown>): Promise<Record<string, any>>
  // Lot 18-4 A : agenda, notes, carte de SAM, alertes (ntfy).
  AgendaOutil(commande: string, donnees: Record<string, unknown>): Promise<Record<string, any>>
  NotesOutil(commande: string, donnees: Record<string, unknown>): Promise<Record<string, any>>
  AgendaProposition(numero: string): Promise<Record<string, any>>
  AgendaPropositionAction(numero: string, action: string, corrections: Record<string, unknown>): Promise<Record<string, any>>
  AgendaAlerteAction(id: string, action: string): Promise<void>
  AgendaEtat(): Promise<{ retards: number; alertes: unknown[] }>
  AlertesReglages(): Promise<ReglagesAlertes>
  AlertesDefinirReglages(r: ReglagesAlertes): Promise<Record<string, any>>
  AlertesTester(): Promise<Record<string, any>>
  TableurOuvrirPC(): Promise<Record<string, any>>
  IconeFichier(extension: string, taille: number): Promise<string>
  quitter(): void
  actualiser(): void
}

declare global {
  interface Window {
    go?: {
      main?: {
        App?: AppWails
      }
    }
    runtime?: {
      EventsOn(nom: string, callback: (data: any) => void): void
      EventsOff(...noms: string[]): void
      OnFileDrop?(callback: (x: number, y: number, chemins: string[]) => void, useDropTarget: boolean): void
      Quit(): void
      WindowReload(): void
    }
  }
}

// bindings : cible Go fraîche à chaque appel — absent hors WebView2 (ou avant
// OnStartup) → erreur explicite plutôt qu'un undefined mystérieux.
function bindings(): AppWails {
  const cible = window.go?.main?.App
  if (!cible) {
    throw new Error('Runtime Wails indisponible (window.go.main.App) — lancer l’app de bureau.')
  }
  return cible
}

// app : objet typé pour le reste du frontend ; chaque méthode délègue au
// binding Go éponyme. ListerSessions normalise le null Go (slice nil — ruling
// Task 7) en tableau vide : Task 9/10 n'ont jamais à se protéger elles-mêmes.
export const app: AppWails = {
  Authentifier: (motDePasse) => bindings().Authentifier(motDePasse),
  EnvoyerMessage: (texte) => bindings().EnvoyerMessage(texte),
  Arreter: () => bindings().Arreter(),
  MasquerDirect: () => bindings().MasquerDirect(),
  EcranPageInfo: async () => {
    try {
      const info = await bindings().EcranPageInfo()
      return { url: info?.url ?? '', jeton: info?.jeton ?? '' }
    } catch {
      return { url: '', jeton: '' } // hors Wails : pas de service, repli
    }
  },
  GodmodeDefinir: (p, c, a) => bindings().GodmodeDefinir(p, c, a),
  GodmodeDeverrouiller: (p) => bindings().GodmodeDeverrouiller(p),
  GodmodeVerrouiller: () => bindings().GodmodeVerrouiller(),
  GodmodeStatut: () => bindings().GodmodeStatut(),
  MoteurStatut: (n) => bindings().MoteurStatut(n),
  MoteurEnregistrer: (n, c) => bindings().MoteurEnregistrer(n, c),
  MoteurSupprimer: (n) => bindings().MoteurSupprimer(n),
  MoteurTester: (n) => bindings().MoteurTester(n),
  MoteursStatut: () => bindings().MoteursStatut(),
  // Lot 15 : hors Wails ou binding absent (ancienne appli, tests),
  // replis sûrs — liste vide (l'écran retombe sur les défauts),
  // test « injoignable » explicite, aucune clé prétendue enregistrée.
  FournisseursEtat: async () => {
    try {
      const r = await bindings().FournisseursEtat()
      const liste = Array.isArray(r?.fournisseurs) ? r.fournisseurs : []
      return {
        fournisseurs: liste.map((f) => ({
          ...f,
          modeles: f.modeles ?? [],
          indice_cle: f.indice_cle ?? '',
          source_cle: f.source_cle ?? '',
          message: f.message ?? '',
        })),
      }
    } catch {
      return { fournisseurs: [] }
    }
  },
  FournisseurTester: async (id) => {
    try {
      const r = await bindings().FournisseurTester(id)
      return {
        fournisseur: r?.fournisseur ?? id,
        etat: r?.etat ?? 'injoignable',
        message: r?.message ?? '',
        modele: r?.modele ?? '',
        duree_ms: r?.duree_ms ?? 0,
        catalogue: Array.isArray(r?.catalogue) ? r.catalogue : [],
      }
    } catch {
      return {
        fournisseur: id,
        etat: 'injoignable',
        message: "Test impossible hors de l'application de bureau.",
        modele: '',
        duree_ms: 0,
        catalogue: [],
      }
    }
  },
  FournisseurCleEnregistrer: async (id, cle, hote) => {
    try {
      const r = await bindings().FournisseurCleEnregistrer(id, cle, hote)
      return { enregistree: Boolean(r?.enregistree), indice: r?.indice ?? '', erreur: r?.erreur }
    } catch {
      return { enregistree: false, indice: '', erreur: "Clé non enregistrée : l'application ne répond pas." }
    }
  },
  FournisseurCleSupprimer: async (id) => {
    try {
      const r = await bindings().FournisseurCleSupprimer(id)
      return { enregistree: false as const, erreur: r?.erreur }
    } catch {
      return { enregistree: false as const, erreur: "Retour au coffre impossible : l'application ne répond pas." }
    }
  },
  RelancerPont: () => bindings().RelancerPont(),
  DefinirFocus: (focus) => bindings().DefinirFocus(focus),
  BasculerCompact: (compact) => bindings().BasculerCompact(compact),
  CacherFenetre: () => bindings().CacherFenetre(),
  DefinirMode: (mode) => bindings().DefinirMode(mode),
  SourisStop: () => bindings().SourisStop(),
  SourisPause: (pause) => bindings().SourisPause(pause),
  SourisMessage: (texte) => bindings().SourisMessage(texte),
  DefinirOpacite: (pourcent) => bindings().DefinirOpacite(pourcent),
  DefinirCache: (cache) => bindings().DefinirCache(cache),
  EstAuto: () => bindings().EstAuto(),
  PoserAuto: (actif) => bindings().PoserAuto(actif),
  Continuer: (valeur) => bindings().Continuer(valeur),
  NouvelleSession: () => bindings().NouvelleSession(),
  // Lot 19-51 : hors Wails ou ancienne appli, rien ne casse.
  AgentsRepondreMaintenant: async (groupeId) => {
    try { await bindings().AgentsRepondreMaintenant(groupeId) } catch { /* hors appli */ }
  },
  AgentsArreter: async (groupeId) => {
    try { await bindings().AgentsArreter(groupeId) } catch { /* hors appli */ }
  },
  AgentsEtat: async (session) => {
    try { await bindings().AgentsEtat(session) } catch { /* hors appli */ }
  },
  FenetreEtat: async (premierPlan, page, discussion) => {
    try { await bindings().FenetreEtat(premierPlan, page, discussion) } catch { /* hors appli */ }
  },
  DiscussionLue: async (session) => {
    try { await bindings().DiscussionLue(session) } catch { /* hors appli */ }
  },
  ListerSessions: async () => (await bindings().ListerSessions()) ?? [],
  OuvrirSession: (id) => bindings().OuvrirSession(id),
  RenommerSession: (id, titre) => bindings().RenommerSession(id, titre),
  SupprimerSession: (id) => bindings().SupprimerSession(id),
  NoterReponse: (id, valeur) => bindings().NoterReponse(id, valeur),
  // Lot 19-20 : hors Wails ou ancienne appli, erreur courte — jamais un
  // classeur inventé par l'écran.
  ClasseurLister: async (recherche, rayon) => {
    try {
      return (await bindings().ClasseurLister(recherche ?? '', rayon ?? '')) ?? { erreur: 'Réponse vide du classeur.' }
    } catch {
      return { erreur: "Le classeur ne répond pas pour le moment." }
    }
  },
  ClasseurLire: async (cle) => {
    try {
      return (await bindings().ClasseurLire(cle)) ?? { erreur: 'Réponse vide du classeur.' }
    } catch {
      return { erreur: "Le classeur ne répond pas pour le moment." }
    }
  },
  ClasseurCorriger: async (cle, index, texte, origine, date) => {
    try {
      return (await bindings().ClasseurCorriger(cle, index, texte, origine, date)) ?? { erreur: 'Réponse vide du classeur.' }
    } catch {
      return { erreur: "Le classeur ne répond pas pour le moment." }
    }
  },
  ClasseurFaitSupprimer: async (cle, index) => {
    try {
      return (await bindings().ClasseurFaitSupprimer(cle, index)) ?? { erreur: 'Réponse vide du classeur.' }
    } catch {
      return { erreur: "Le classeur ne répond pas pour le moment." }
    }
  },
  ClasseurRenommer: async (cle, titre) => {
    try {
      return (await bindings().ClasseurRenommer(cle, titre)) ?? { erreur: 'Réponse vide du classeur.' }
    } catch {
      return { erreur: "Le classeur ne répond pas pour le moment." }
    }
  },
  ClasseurPrivee: async (cle, privee) => {
    try {
      return (await bindings().ClasseurPrivee(cle, privee)) ?? { erreur: 'Réponse vide du classeur.' }
    } catch {
      return { erreur: "Le classeur ne répond pas pour le moment." }
    }
  },
  ClasseurSupprimer: async (cle) => {
    try {
      return (await bindings().ClasseurSupprimer(cle)) ?? { erreur: 'Réponse vide du classeur.' }
    } catch {
      return { erreur: "Le classeur ne répond pas pour le moment." }
    }
  },
  ClasseurRestaurer: async (corbeille) => {
    try {
      return (await bindings().ClasseurRestaurer(corbeille)) ?? { erreur: 'Réponse vide du classeur.' }
    } catch {
      return { erreur: "Le classeur ne répond pas pour le moment." }
    }
  },
  ClasseurAnnulerNote: async (noteId) => {
    try {
      return (await bindings().ClasseurAnnulerNote(noteId)) ?? { erreur: 'Réponse vide du classeur.' }
    } catch {
      return { erreur: "Le classeur ne répond pas pour le moment." }
    }
  },
  ListerMemoire: () => bindings().ListerMemoire(),
  Memoriser: (texte) => bindings().Memoriser(texte),
  Oublier: (n) => bindings().Oublier(n),
  ContexteInfo: () => bindings().ContexteInfo(),
  Compacter: () => bindings().Compacter(),
  ListerModeles: () => bindings().ListerModeles(),
  ChoisirModele: (index) => bindings().ChoisirModele(index),
  SessionReglages: (reglages) => bindings().SessionReglages(reglages),
  Deconnecter: () => bindings().Deconnecter(),
  ParametresLire: async () => {
    try {
      return (await bindings().ParametresLire()) ?? null
    } catch {
      return null
    }
  },
  ParametresEcrire: async (cle, valeur) => {
    try {
      return await bindings().ParametresEcrire(cle, valeur)
    } catch (e) {
      return { nom: 'erreur', message: e instanceof Error ? e.message : 'écriture impossible' }
    }
  },
  ListerCompetences: () => bindings().ListerCompetences(),
  Autoriser: (autoriser, session, elever, reporter) =>
    bindings().Autoriser(autoriser, session, elever, reporter === true),
  ReprendreEtape: (id) => bindings().ReprendreEtape(id),
  RechercheSpontaneeRefuser: (id) => bindings().RechercheSpontaneeRefuser(id),
  ListerDepenses: () => bindings().ListerDepenses(),
  CoffreStatut: () => bindings().CoffreStatut(),
  CreerCoffre: (motDePasse, motDePasseApp, cles) => bindings().CreerCoffre(motDePasse, motDePasseApp, cles),
  CoffreExiste: () => bindings().CoffreExiste(),
  // Lot 19-1 : hors Wails ou binding absent, erreur claire plutôt
  // qu'un rejet — les écrans affichent le message tel quel.
  ActivationPreparer: async (nom, fournisseur, cle, moteurRecherche, cleRecherche, numeroPC, typeLicence) => {
    try {
      return (await bindings().ActivationPreparer(nom, fournisseur, cle, moteurRecherche, cleRecherche, numeroPC ?? '', typeLicence ?? '')) ?? {}
    } catch {
      return { erreur: "Création impossible : l'application ne répond pas." }
    }
  },
  ActivationChoisir: async () => {
    try {
      return (await bindings().ActivationChoisir()) ?? {}
    } catch {
      return { erreur: "Choix du fichier impossible : l'application ne répond pas." }
    }
  },
  PremierLancementActivation: async (motDePasse, code, licence) => {
    try {
      return (await bindings().PremierLancementActivation(motDePasse, code, licence ?? '')) ?? { nom: 'erreur' }
    } catch {
      return { nom: 'erreur', message: "Activation impossible : l'application ne répond pas." }
    }
  },
  PremierLancementCle: async (motDePasse, fournisseur, cle, licence) => {
    try {
      return (await bindings().PremierLancementCle(motDePasse, fournisseur, cle, licence ?? '')) ?? { nom: 'erreur' }
    } catch {
      return { nom: 'erreur', message: "Création impossible : l'application ne répond pas." }
    }
  },
  // Lot 19-3 : hors Wails ou binding absent, verdict prudent —
  // jamais un faux « valable » fabriqué par l'écran.
  LicenceEtat: async () => {
    try {
      return await bindings().LicenceEtat()
    } catch {
      return {
        etat: 'invalide', message: "Cette licence n'est pas valable. Demande-en une autre.",
        type: '', creation: '', fin: '', numero: '', identifiant: '',
        numero_pc: '', jours_restants: 0, avertissement: '',
        vendeur: false, peut_travailler: false,
      }
    }
  },
  LicenceActiver: async (texte) => {
    try {
      const verdict = await bindings().LicenceActiver(texte)
      if (verdict.etat === 'valable') {
        // Lot 19-6 : licence mise, les applis choisies à
        // l'installation partent maintenant (sans reposer la question).
        try {
          void bindings().LancerApplisChoisies(false)
        } catch { /* ancienne appli : rien à lancer */ }
      }
      return verdict
    } catch {
      return {
        etat: 'invalide', message: "Cette licence n'est pas valable. Demande-en une autre.",
        type: '', creation: '', fin: '', numero: '', identifiant: '',
        numero_pc: '', jours_restants: 0, avertissement: '',
        vendeur: false, peut_travailler: false,
      }
    }
  },
  LicenceVendeurEtat: async () => {
    try {
      return (await bindings().LicenceVendeurEtat()) ?? { visible: false }
    } catch {
      return { visible: false }
    }
  },
  LicenceVendeurDeverrouiller: async (motDePasse) => {
    try {
      return (await bindings().LicenceVendeurDeverrouiller(motDePasse)) ?? {}
    } catch {
      return { erreur: "L'application ne répond pas." }
    }
  },
  LicenceVendeurCreer: async (nom, numeroPC, typeLicence) => {
    try {
      return (await bindings().LicenceVendeurCreer(nom, numeroPC, typeLicence)) ?? {}
    } catch {
      return { erreur: "L'application ne répond pas." }
    }
  },
  LicenceVendeurRegistre: async () => {
    try {
      return (await bindings().LicenceVendeurRegistre()) ?? {}
    } catch {
      return { erreur: "L'application ne répond pas." }
    }
  },
  LicenceVendeurRenouveler: async (id) => {
    try {
      return (await bindings().LicenceVendeurRenouveler(id)) ?? {}
    } catch {
      return { erreur: "L'application ne répond pas." }
    }
  },
  // Lot 19-4 : hors Wails ou ancienne appli, état vide prudent —
  // aucune mise à jour inventée, aucun bandeau fabriqué par l'écran.
  MiseAJourEtat: async () => {
    try {
      return { ...ETAT_MAJ_VIDE, ...(await bindings().MiseAJourEtat()) }
    } catch {
      return ETAT_MAJ_VIDE
    }
  },
  MiseAJourChercher: async () => {
    try {
      return { ...ETAT_MAJ_VIDE, ...(await bindings().MiseAJourChercher()) }
    } catch {
      return { ...ETAT_MAJ_VIDE, erreur: "L'application ne répond pas." }
    }
  },
  MiseAJourTelecharger: async () => {
    try {
      return { ...ETAT_MAJ_VIDE, ...(await bindings().MiseAJourTelecharger()) }
    } catch {
      return { ...ETAT_MAJ_VIDE, erreur: "L'application ne répond pas." }
    }
  },
  MiseAJourAnnuler: async () => {
    try {
      return { ...ETAT_MAJ_VIDE, ...(await bindings().MiseAJourAnnuler()) }
    } catch {
      return ETAT_MAJ_VIDE
    }
  },
  MiseAJourAppliquer: async (attendreSAM) => {
    try {
      return { ...ETAT_MAJ_VIDE, ...(await bindings().MiseAJourAppliquer(attendreSAM)) }
    } catch {
      return { ...ETAT_MAJ_VIDE, erreur: "L'application ne répond pas." }
    }
  },
  MiseAJourPlusTard: async () => {
    try {
      return { ...ETAT_MAJ_VIDE, ...(await bindings().MiseAJourPlusTard()) }
    } catch {
      return ETAT_MAJ_VIDE
    }
  },
  MiseAJourPrevenir: async (prevenir) => {
    try {
      return { ...ETAT_MAJ_VIDE, ...(await bindings().MiseAJourPrevenir(prevenir)) }
    } catch {
      return ETAT_MAJ_VIDE
    }
  },
  MiseAJourNouveautesVues: async () => {
    try {
      return { ...ETAT_MAJ_VIDE, ...(await bindings().MiseAJourNouveautesVues()) }
    } catch {
      return ETAT_MAJ_VIDE
    }
  },
  MiseAJourFenetrePrete: async () => {
    try {
      await bindings().MiseAJourFenetrePrete()
    } catch {
      // Hors Wails : rien à déclarer.
    }
  },
  ListerNavigateurs: () => bindings().ListerNavigateurs(),
  BrowseStatut: () => bindings().BrowseStatut(),
  SessionRetenue: async () => {
    try {
      return await bindings().SessionRetenue()
    } catch {
      return false // pont injoignable : retour Login, jamais de faux connecté
    }
  },
  Partager: () => bindings().Partager(),
  ArreterPartage: () => bindings().ArreterPartage(),
  StatutPartage: () => bindings().StatutPartage(),
  DicteeDemarrer: () => bindings().DicteeDemarrer(),
  DicteeArreter: () => bindings().DicteeArreter(),
  StatutDictee: () => bindings().StatutDictee(),
  // Lot 19-2 : hors Wails ou ancienne appli, liste vide (la page
  // Outils retombe sur la liste connue, tout « Manque ») et message
  // honnête plutôt qu'un bouton qui ne fait rien.
  OutilsEtat: async () => {
    try {
      const r = await bindings().OutilsEtat()
      return { outils: Array.isArray(r?.outils) ? r.outils : [], erreur: r?.erreur }
    } catch {
      return { outils: [], erreur: 'état des outils indisponible' }
    }
  },
  OuvrirMarexGenTools: async () => {
    try {
      return (await bindings().OuvrirMarexGenTools()) ?? {}
    } catch {
      return {
        erreur:
          "Demande le fichier MarexGen-Tools à la personne qui t'a donné MarexGen.",
      }
    }
  },
  // Lot 19-6 : hors Wails ou ancienne appli, tout allumé (aucun module
  // ne disparaît) et pas de carte d'applis.
  ModulesEtat: async () => {
    try {
      const r = await bindings().ModulesEtat()
      return r && Array.isArray(r.modules) ? r : ETAT_MODULES_VIDE
    } catch {
      return ETAT_MODULES_VIDE
    }
  },
  ModuleDefinir: async (id, allume) => {
    try {
      const r = await bindings().ModuleDefinir(id, allume)
      return r && Array.isArray(r.modules) ? r : ETAT_MODULES_VIDE
    } catch {
      return { ...ETAT_MODULES_VIDE, erreur: "L'application ne répond pas." }
    }
  },
  ChromiumAnnuler: async () => {
    try {
      const r = await bindings().ChromiumAnnuler()
      return r && Array.isArray(r.modules) ? r : ETAT_MODULES_VIDE
    } catch {
      return ETAT_MODULES_VIDE
    }
  },
  ApplisChoisiesCarte: async () => {
    try {
      const r = await bindings().ApplisChoisiesCarte()
      return r && typeof r.visible === 'boolean' ? r : CARTE_APPLIS_VIDE
    } catch {
      return CARTE_APPLIS_VIDE
    }
  },
  LancerApplisChoisies: async (reprise) => {
    try {
      const r = await bindings().LancerApplisChoisies(reprise)
      return r && typeof r.visible === 'boolean' ? r : CARTE_APPLIS_VIDE
    } catch {
      return CARTE_APPLIS_VIDE
    }
  },
  EnvoyerVocal: (audioBase64, extension, dureeSec) => bindings().EnvoyerVocal(audioBase64, extension, dureeSec),
  CompterMemos: (id) => bindings().CompterMemos(id),
  ListerTaches: () => bindings().ListerTaches(),
  AjouterTache: (texte) => bindings().AjouterTache(texte),
  AjouterTacheAvecDate: (texte, date) => bindings().AjouterTacheAvecDate(texte, date),
  DefinirDateTache: (id, date) => bindings().DefinirDateTache(id, date),
  BasculerTache: (id) => bindings().BasculerTache(id),
  SupprimerTache: (id) => bindings().SupprimerTache(id),
  LancerResumeMatin: () => bindings().LancerResumeMatin(),
  LireResume: (id) => bindings().LireResume(id),
  LirePressePapiers: () => bindings().LirePressePapiers(),
  JoindreContenu: (nom, base64) => bindings().JoindreContenu(nom, base64),
  DecrireFichiers: async (chemins) => (await bindings().DecrireFichiers(chemins)) ?? [],
  ChoisirFichiers: async () => (await bindings().ChoisirFichiers()) ?? [],
  ApercuFichier: (id) => bindings().ApercuFichier(id),
  TelechargerFichier: (id) => bindings().TelechargerFichier(id),
  OuvrirAvec: (id) => bindings().OuvrirAvec(id),
  AfficherDansDossier: (id) => bindings().AfficherDansDossier(id),
  MediaUrl: (id) => bindings().MediaUrl(id),
  YoutubeUrl: (id, titre) => bindings().YoutubeUrl(id, titre),
  LireDansVlc: (id) => bindings().LireDansVlc(id),
  VlcDisponible: async () => {
    try {
      return Boolean(await bindings().VlcDisponible())
    } catch {
      return false
    }
  },
  EnregistrerPartage: (contenu, demande) => bindings().EnregistrerPartage(contenu, demande),
  OuvrirReglagesVocaux: async () => {
    try {
      return (await bindings().OuvrirReglagesVocaux()) ?? {}
    } catch {
      return { erreur: 'réglages vocaux de Windows indisponibles' }
    }
  },
  CorpusStatut: () => bindings().CorpusStatut(),
  CorpusReindexer: () => bindings().CorpusReindexer(),
  CorpusChercher: (question, dossier) => bindings().CorpusChercher(question, dossier),
  OuvrirDossierCorpus: (chemin) => bindings().OuvrirDossierCorpus(chemin),
  OuvrirLien: (url) => bindings().OuvrirLien(url),
  ChoisirDossierCorpus: () => bindings().ChoisirDossierCorpus(),
  CacheStatut: () => bindings().CacheStatut(),
  CacheVider: () => bindings().CacheVider(),
  RappelsManques: async () => (await bindings().RappelsManques()) ?? [],
  ListerRappels: () => bindings().ListerRappels(),
  AjouterRappel: (quand, texte) => bindings().AjouterRappel(quand, texte),
  SupprimerRappel: (id) => bindings().SupprimerRappel(id),
  Raccourci: () => bindings().Raccourci(),
  DefinirRaccourci: (texte) => bindings().DefinirRaccourci(texte),
  RaccourciParler: () => bindings().RaccourciParler(),
  DefinirRaccourciParler: (texte) => bindings().DefinirRaccourciParler(texte),
  EnvoyerMessageVocal: (texte) => bindings().EnvoyerMessageVocal(texte),
  ActualitesEtat: () => bindings().ActualitesEtat(),
  ActualitesActualiser: () => bindings().ActualitesActualiser(),
  RechercheWebOuvrir: (question, cadre) => bindings().RechercheWebOuvrir(question, cadre),
  RechercheWebPlacer: (cadre) => bindings().RechercheWebPlacer(cadre),
  RechercheWebPreparer: () => bindings().RechercheWebPreparer(),
  NoterLenteur: (page, ms) => bindings().NoterLenteur(page, ms),
  RechercheWebAction: (action) => bindings().RechercheWebAction(action),
  ActualitesMarquerVues: () => bindings().ActualitesMarquerVues(),
  ActualitesOuvrir: (id) => bindings().ActualitesOuvrir(id),
  ActualitesMasquer: (id, masque) => bindings().ActualitesMasquer(id, masque),
  ActualitesImage: (id) => bindings().ActualitesImage(id),
  ActualitesDefinirActif: (actif) => bindings().ActualitesDefinirActif(actif),
  ActualitesSourceActif: (id, actif) => bindings().ActualitesSourceActif(id, actif),
  ActualitesAjouterSource: (adresse, categorie) => bindings().ActualitesAjouterSource(adresse, categorie),
  ActualitesRetirerSource: (id) => bindings().ActualitesRetirerSource(id),
  ActualitesReinitialiserSources: () => bindings().ActualitesReinitialiserSources(),
  ActualitesImporterBlogs: (contenu) => bindings().ActualitesImporterBlogs(contenu),
  ActualitesLire: (id) => bindings().ActualitesLire(id),
  ActualitesOuvrirNavigateur: (id) => bindings().ActualitesOuvrirNavigateur(id),
  ActualitesImageLecture: (idArticle, idImage) => bindings().ActualitesImageLecture(idArticle, idImage),
  ActualitesRetirerCorpus: (id) => bindings().ActualitesRetirerCorpus(id),
  ActualitesLiensJours: async () => (await bindings().ActualitesLiensJours()) ?? [],
  ActualitesLiensCopie: (jour, format) => bindings().ActualitesLiensCopie(jour, format),
  ActualitesLiensMarquer: async (jour, envoye) => (await bindings().ActualitesLiensMarquer(jour, envoye)) ?? [],
  ActualitesLiensRetirer: async (jour, adresse) => (await bindings().ActualitesLiensRetirer(jour, adresse)) ?? [],
  ActualitesLiensDossier: () => bindings().ActualitesLiensDossier(),
  ActualitesDefinirReglagesLecture: (g, r, h) => bindings().ActualitesDefinirReglagesLecture(g, r, h),
  ActualitesRepondreCorpus: (accepte) => bindings().ActualitesRepondreCorpus(accepte),
  ActualitesTraduire: (id) => bindings().ActualitesTraduire(id),
  ActualitesTraductionArreter: (id) => bindings().ActualitesTraductionArreter(id),
  // Lot 16A « Mon PC » : hors Wails (navigateur de dev), repli propre —
  // état inconnu explicite, jamais un faux « tout va bien », pas
  // d'exception dans la page ni dans Paramètres.
  MonPCEtat: async () => {
    try {
      return (await bindings().MonPCEtat()) ?? ETAT_MONPC_VIDE
    } catch {
      return { ...ETAT_MONPC_VIDE, phrase: "Mon PC est disponible dans l'application de bureau." }
    }
  },
  MonPCVerifierMaintenant: async () => {
    try {
      return (await bindings().MonPCVerifierMaintenant()) ?? ETAT_MONPC_VIDE
    } catch {
      return { ...ETAT_MONPC_VIDE, phrase: "Mon PC est disponible dans l'application de bureau." }
    }
  },
  MonPCOuvrirPageWindows: async (cle) => {
    try {
      return (await bindings().MonPCOuvrirPageWindows(cle)) ?? {}
    } catch {
      return { erreur: 'page Windows indisponible hors de l’application de bureau' }
    }
  },
  MonPCReglagesAlertes: async () => {
    try {
      const r = (await bindings().MonPCReglagesAlertes()) ?? REGLAGES_ALERTES_DEFAUT
      // Ancien fichier de réglages (avant le lot 16E) : les cases du
      // Gardien absentes valent « activées », jamais coupées en silence.
      return {
        ...r,
        gardienWifi: r.gardienWifi ?? true,
        gardienImprimante: r.gardienImprimante ?? true,
        gardienPilote: r.gardienPilote ?? true,
        gardienSon: r.gardienSon ?? true,
        gardienPlantage: r.gardienPlantage ?? true,
      }
    } catch {
      return REGLAGES_ALERTES_DEFAUT
    }
  },
  MonPCDefinirReglagesAlertes: async (r) => {
    try {
      return (await bindings().MonPCDefinirReglagesAlertes(r)) ?? r
    } catch {
      return r // hors Wails : choix de session seulement, rien n'est persisté
    }
  },
  MonPCIgnorerConseil: async (id) => {
    try {
      const etat = await bindings().MonPCIgnorerConseil(id)
      if (!etat) throw new Error('réponse vide')
      return etat
    } catch {
      // hors Wails / erreur : rien n'est changé côté écran
      const actuel = await app.MonPCEtat()
      return { ...actuel, conseils: (actuel.conseils ?? []).filter((c) => c.id !== id) }
    }
  },
  // Lot 16E « Gardien du PC » : hors Wails (navigateur de dev), repli
  // propre — aucune panne inventée, aucune réparation possible, et la
  // carte de SAM dit « cette panne n'est plus là ».
  GardienEtat: async () => {
    try {
      return normaliserEtatGardien(await bindings().GardienEtat())
    } catch {
      return {
        ...ETAT_GARDIEN_VIDE,
        inconnus: ["le Gardien, disponible dans l'application de bureau"],
      }
    }
  },
  GardienChercher: async () => {
    try {
      return normaliserEtatGardien(await bindings().GardienChercher())
    } catch {
      return {
        ...ETAT_GARDIEN_VIDE,
        inconnus: ["le Gardien, disponible dans l'application de bureau"],
      }
    }
  },
  GardienAppliquer: async (panneId, reparationId) => {
    try {
      const r = await bindings().GardienAppliquer(panneId, reparationId)
      return {
        resultat: r?.resultat ?? 'Rien fait',
        message: r?.message ?? '',
        etat: normaliserEtatGardien(r?.etat),
      }
    } catch {
      return {
        resultat: 'Rien fait',
        message: "Réparation impossible hors de l'application de bureau.",
        etat: ETAT_GARDIEN_VIDE,
      }
    }
  },
  GardienAnnuler: async (panneId) => {
    try {
      const r = await bindings().GardienAnnuler(panneId)
      return {
        resultat: r?.resultat ?? 'Rien fait',
        message: r?.message ?? '',
        etat: normaliserEtatGardien(r?.etat),
      }
    } catch {
      return {
        resultat: 'Rien fait',
        message: "Retour en arrière impossible hors de l'application de bureau.",
        etat: ETAT_GARDIEN_VIDE,
      }
    }
  },
  GardienPanne: async (id) => {
    try {
      const r = await bindings().GardienPanne(id)
      return {
        trouvee: Boolean(r?.trouvee && r?.panne),
        panne: r?.panne,
        etat: normaliserEtatGardien(r?.etat),
      }
    } catch {
      return { trouvee: false, etat: ETAT_GARDIEN_VIDE }
    }
  },
  // Lot 16C « Présence de SAM » : hors Wails (navigateur de dev),
  // repli propre — réglages par défaut, gestes sans effet, jamais
  // d'exception dans la bulle ni dans Paramètres.
  PresenceReglages: async () => {
    try {
      return normaliserReglagesPresence(await bindings().PresenceReglages())
    } catch {
      return REGLAGES_PRESENCE_DEFAUT
    }
  },
  PresenceDefinirReglages: async (r) => {
    try {
      return normaliserReglagesPresence(await bindings().PresenceDefinirReglages(r))
    } catch {
      return r // hors Wails : choix de session seulement, rien n'est persisté
    }
  },
  PresencePause: async (mode) => {
    try {
      return normaliserReglagesPresence(await bindings().PresencePause(mode))
    } catch {
      // Repli dev seulement : l'état de pause reste lisible à
      // l'écran, Go fait foi dès que le binding répond.
      const fin = new Date()
      if (mode === '1h') fin.setHours(fin.getHours() + 1)
      if (mode === 'demain') {
        fin.setDate(fin.getDate() + 1)
        fin.setHours(7, 0, 0, 0)
      }
      return {
        ...REGLAGES_PRESENCE_DEFAUT,
        pauseJusqua: mode === 'reprendre' ? '' : fin.toISOString(),
      }
    }
  },
  PresenceFermer: async (id) => {
    try {
      await bindings().PresenceFermer(id)
    } catch {
      // hors Wails : la bulle se ferme quand même à l'écran
    }
  },
  PresencePasInteresse: async (id) => {
    try {
      await bindings().PresencePasInteresse(id)
    } catch {
      // hors Wails : rien à retenir
    }
  },
  PresenceEtatSam: async (actif) => {
    try {
      await bindings().PresenceEtatSam(actif)
    } catch {
      // hors Wails : pas de moteur à prévenir
    }
  },
  ParlerTermine: (cacheAvant, modeAvant) => bindings().ParlerTermine(cacheAvant, modeAvant),
  // Lot 18-1 : hors Wails ou binding absent, erreur explicite (pas de faux succès).
  DocumentsLire: async () => {
    try {
      return (await bindings().DocumentsLire()) ?? { erreur: 'Réglages documents indisponibles.' }
    } catch {
      return { erreur: "Documents indisponibles hors de l'application de bureau." }
    }
  },
  DocumentsEnregistrer: async (donnees) => {
    try {
      return (await bindings().DocumentsEnregistrer(donnees)) ?? { erreur: 'Enregistrement impossible.' }
    } catch {
      return { erreur: "Enregistrement impossible hors de l'application de bureau." }
    }
  },
  DocumentsVierge: async (typeDoc) => {
    try {
      return (await bindings().DocumentsVierge(typeDoc)) ?? { erreur: 'Modèle vierge impossible.' }
    } catch {
      return { erreur: "Modèle vierge impossible hors de l'application de bureau." }
    }
  },
  DocumentsChoisirLogo: async () => {
    try {
      return (await bindings().DocumentsChoisirLogo()) ?? {}
    } catch {
      return { erreur: "Choix du logo impossible hors de l'application de bureau." }
    }
  },
  DocumentsImporterTheme: async () => {
    try {
      return (await bindings().DocumentsImporterTheme()) ?? {}
    } catch {
      return { erreur: "Import impossible hors de l'application de bureau." }
    }
  },
  DocumentsOutil: async (commande, donnees) => {
    try {
      return (await bindings().DocumentsOutil(commande, donnees)) ?? { erreur: 'Documents indisponibles.' }
    } catch {
      return { erreur: "Documents indisponibles hors de l'application de bureau." }
    }
  },
  PrixOutil: async (commande, donnees) => {
    try {
      return (await bindings().PrixOutil(commande, donnees)) ?? { erreur: 'Prix indisponibles.' }
    } catch {
      return { erreur: "Prix indisponibles hors de l'application de bureau." }
    }
  },
  OfficeVerifier: async () => {
    try {
      return (await bindings().OfficeVerifier()) ?? { erreur: 'Vérification impossible.' }
    } catch {
      return { erreur: "Vérification impossible hors de l'application de bureau." }
    }
  },
  OfficeProposition: async (proposition) => {
    try {
      return (await bindings().OfficeProposition(proposition)) ?? { erreur: 'Proposition introuvable.' }
    } catch {
      return { erreur: "Proposition illisible hors de l'application de bureau." }
    }
  },
  OfficeAccord: async (proposition, hash) => {
    try {
      return (await bindings().OfficeAccord(proposition, hash)) ?? { erreur: 'Accord impossible à noter.' }
    } catch {
      return { erreur: "Accord impossible hors de l'application de bureau." }
    }
  },
  OfficeArreterVisible: async (proposition) => {
    try {
      return (await bindings().OfficeArreterVisible(proposition)) ?? { erreur: 'Arrêt impossible.' }
    } catch {
      return { erreur: "Arrêt impossible hors de l'application de bureau." }
    }
  },
  OfficeVisibleAction: async (action, proposition) => {
    try {
      return (await bindings().OfficeVisibleAction(action, proposition)) ?? { erreur: 'Action impossible.' }
    } catch {
      return { erreur: "Action impossible hors de l'application de bureau." }
    }
  },
  OfficeOuvrir: async (chemin) => {
    try {
      return (await bindings().OfficeOuvrir(chemin)) ?? { erreur: 'Ouverture impossible.' }
    } catch {
      return { erreur: "Ouverture impossible hors de l'application de bureau." }
    }
  },
  AgendaOutil: async (commande, donnees) => {
    try {
      return (await bindings().AgendaOutil(commande, donnees)) ?? { erreur: 'Agenda indisponible.' }
    } catch {
      return { erreur: "Agenda indisponible hors de l'application de bureau." }
    }
  },
  NotesOutil: async (commande, donnees) => {
    try {
      return (await bindings().NotesOutil(commande, donnees)) ?? { erreur: 'Notes indisponibles.' }
    } catch {
      return { erreur: "Notes indisponibles hors de l'application de bureau." }
    }
  },
  AgendaProposition: async (numero) => {
    try {
      return (await bindings().AgendaProposition(numero)) ?? { erreur: 'Proposition introuvable.' }
    } catch {
      return { erreur: "Proposition illisible hors de l'application de bureau." }
    }
  },
  AgendaPropositionAction: async (numero, action, corrections) => {
    try {
      return (await bindings().AgendaPropositionAction(numero, action, corrections)) ?? { erreur: 'Action impossible.' }
    } catch {
      return { erreur: "Action impossible hors de l'application de bureau." }
    }
  },
  AgendaAlerteAction: async (id, action) => {
    try {
      await bindings().AgendaAlerteAction(id, action)
    } catch { /* hors Wails : rien */ }
  },
  AgendaEtat: () => bindings().AgendaEtat(),
  AlertesReglages: async () => {
    try {
      return await bindings().AlertesReglages()
    } catch {
      return {
        ntfy_actif: false, ntfy_serveur: '', ntfy_canal: '',
        ntfy_avec_titre: false, types: {},
        rappels_defaut: [{ genre: 'veille', heure: '18:00' }, { minutes: 60 }],
        programmation_ok: false, programmation_verifiee: false,
      }
    }
  },
  AlertesDefinirReglages: async (r) => {
    try {
      return (await bindings().AlertesDefinirReglages(r)) ?? { erreur: 'Réglages non enregistrés.' }
    } catch {
      return { erreur: "Réglages indisponibles hors de l'application de bureau." }
    }
  },
  AlertesTester: async () => {
    try {
      return (await bindings().AlertesTester()) ?? { erreur: 'Test impossible.' }
    } catch {
      return { erreur: "Test impossible hors de l'application de bureau." }
    }
  },
  FileeVerifier: async () => {
    try {
      return (await bindings().FileeVerifier()) ?? { erreur: 'Vérification impossible.' }
    } catch {
      return { erreur: "Vérification impossible hors de l'application de bureau." }
    }
  },
  FileeChoisirDossier: async () => {
    try {
      return (await bindings().FileeChoisirDossier()) ?? {}
    } catch {
      return { erreur: "Choix du dossier impossible hors de l'application de bureau." }
    }
  },
  DocumentsImporterSuivi: async () => {
    try {
      return (await bindings().DocumentsImporterSuivi()) ?? {}
    } catch {
      return { erreur: "Import impossible hors de l'application de bureau." }
    }
  },
  DocumentsChoisirLogoModele: async () => {
    try {
      return (await bindings().DocumentsChoisirLogoModele()) ?? {}
    } catch {
      return { erreur: "Choix du logo impossible hors de l'application de bureau." }
    }
  },
  DocumentsImporterModeles: async () => {
    try {
      return (await bindings().DocumentsImporterModeles()) ?? {}
    } catch {
      return { erreur: "Import impossible hors de l'application de bureau." }
    }
  },
  DocumentsExporterModeles: async () => {
    try {
      return (await bindings().DocumentsExporterModeles()) ?? {}
    } catch {
      return { erreur: "Export impossible hors de l'application de bureau." }
    }
  },
  TableurOutil: async (commande, donnees) => {
    try {
      return (await bindings().TableurOutil(commande, donnees)) ?? { erreur: 'Tableur indisponible.' }
    } catch {
      return { erreur: "Tableur indisponible hors de l'application de bureau." }
    }
  },
  TableurOuvrirPC: async () => {
    try {
      return (await bindings().TableurOuvrirPC()) ?? {}
    } catch {
      return { erreur: "Ouverture impossible hors de l'application de bureau." }
    }
  },
  IconeFichier: async (extension, taille) => {
    try {
      return (await bindings().IconeFichier(extension, taille)) ?? ''
    } catch {
      return '' // repli : icône simple avec l'extension écrite
    }
  },
  quitter: () => {
    const runtime = window.runtime
    if (!runtime?.Quit) {
      throw new Error('Runtime Wails indisponible (window.runtime.Quit) — lancer l’app de bureau.')
    }
    runtime.Quit()
  },
  actualiser: () => {
    // Recharge l'interface (sessions persistées sur disque : rien ne se perd ;
    // le pont Python, processus séparé, n'est pas touché).
    const runtime = window.runtime
    if (!runtime?.WindowReload) {
      throw new Error('Runtime Wails indisponible (window.runtime.WindowReload) — lancer l’app de bureau.')
    }
    runtime.WindowReload()
  },
}

// souscrire : abonnement à un événement « pont:* » ; renvoie la fonction de
// désabonnement (à appeler au démontage du composant). NB : EventsOff retire
// TOUS les listeners du nom — un callback par nom et par écran (contrat d'usage).
export function souscrire(nom: string, cb: (data: any) => void): () => void {
  const runtime = window.runtime
  if (!runtime) {
    throw new Error('Runtime Wails indisponible (window.runtime) — lancer l’app de bureau.')
  }
  runtime.EventsOn(nom, cb)
  return () => {
    runtime.EventsOff(nom)
  }
}

// surDepotFichiers (lot 10) : fichiers lâchés n'importe où sur la fenêtre
// (sans cible CSS) → chemins absolus. Un seul abonnement pour toute l'app
// (App.tsx) : OnFileDrop de Wails n'en accepte qu'un. Hors WebView2 : rien.
// Jamais OnFileDropOff : il retire aussi l'écouteur de Go (même nom
// d'événement), qui autorise les fichiers lâchés. On change de destinataire.
let receveurDepot: ((chemins: string[]) => void) | null = null
let runtimeAbonne: unknown = null
export function surDepotFichiers(cb: (chemins: string[]) => void): () => void {
  const runtime = window.runtime
  if (!runtime?.OnFileDrop) return () => undefined
  receveurDepot = cb
  if (runtimeAbonne !== runtime) {
    runtimeAbonne = runtime
    runtime.OnFileDrop((_x, _y, chemins) => {
      const propres = (Array.isArray(chemins) ? chemins : []).filter(
        (c): c is string => typeof c === 'string' && c.trim() !== '',
      )
      if (propres.length > 0) receveurDepot?.(propres)
    }, false)
  }
  return () => {
    if (receveurDepot === cb) receveurDepot = null
  }
}

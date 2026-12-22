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

import type { Parametres, PartageInfo, ResultatDictee, ResultatVocal, StatutDictee } from './parametres'

// Reponse : miroir exact du struct Go (win/app.go) — tags JSON `nom` /
// `message,omitempty`. nom ∈ { auth_ok, auth_erreur, erreur } (erreur = délai
// dépassé côté Go, pont mort).
export interface Reponse {
  nom: string
  message?: string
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
export interface SessionInfo {
  id: string
  titre: string
  'modifié': string
}

// Contrat des bindings exposés par win/app.go (noms et signatures exacts).
interface AppWails {
  Authentifier(motDePasse: string): Promise<Reponse>
  EnvoyerMessage(texte: string): Promise<void>
  Arreter(): Promise<void>
  RelancerPont(): Promise<void>
  DefinirFocus(focus: boolean): Promise<void>
  BasculerCompact(compact: boolean): Promise<void>
  CacherFenetre(): Promise<void>
  DefinirMode(mode: string): Promise<void>
  DefinirOpacite(pourcent: number): Promise<void>
  DefinirCache(cache: boolean): Promise<void>
  EstAuto(): Promise<boolean>
  PoserAuto(actif: boolean): Promise<void>
  Continuer(valeur: boolean): Promise<void>
  NouvelleSession(): Promise<void>
  ListerSessions(): Promise<SessionInfo[]>
  OuvrirSession(id: string): Promise<void>
  RenommerSession(id: string, titre: string): Promise<void>
  SupprimerSession(id: string): Promise<void>
  ListerMemoire(): Promise<void>
  Memoriser(texte: string): Promise<void>
  Oublier(n: string): Promise<void>
  ContexteInfo(): Promise<void>
  Compacter(): Promise<void>
  ListerModeles(): Promise<void>
  ChoisirModele(index: number): Promise<void>
  Deconnecter(): Promise<void>
  ParametresLire(): Promise<Parametres | null>
  ParametresEcrire(cle: string, valeur: unknown): Promise<Reponse>
  ListerCompetences(): Promise<void>
  Autoriser(autoriser: boolean, session: boolean, elever: boolean): Promise<void>
  ListerDepenses(): Promise<void>
  CoffreStatut(): Promise<void>
  CreerCoffre(motDePasse: string, motDePasseApp: string, cles: ClesCoffre): Promise<Reponse>
  CoffreExiste(): Promise<boolean>
  ListerNavigateurs(): Promise<void>
  BrowseStatut(): Promise<void>
  SessionRetenue(): Promise<boolean>
  Partager(): Promise<PartageInfo>
  ArreterPartage(): Promise<void>
  StatutPartage(): Promise<PartageInfo>
  DicteeDemarrer(): Promise<ResultatDictee>
  DicteeArreter(): Promise<ResultatDictee>
  StatutDictee(): Promise<StatutDictee>
  EnvoyerVocal(audioBase64: string, extension: string, dureeSec: number): Promise<ResultatVocal>
  CompterMemos(id: string): Promise<void>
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
  RelancerPont: () => bindings().RelancerPont(),
  DefinirFocus: (focus) => bindings().DefinirFocus(focus),
  BasculerCompact: (compact) => bindings().BasculerCompact(compact),
  CacherFenetre: () => bindings().CacherFenetre(),
  DefinirMode: (mode) => bindings().DefinirMode(mode),
  DefinirOpacite: (pourcent) => bindings().DefinirOpacite(pourcent),
  DefinirCache: (cache) => bindings().DefinirCache(cache),
  EstAuto: () => bindings().EstAuto(),
  PoserAuto: (actif) => bindings().PoserAuto(actif),
  Continuer: (valeur) => bindings().Continuer(valeur),
  NouvelleSession: () => bindings().NouvelleSession(),
  ListerSessions: async () => (await bindings().ListerSessions()) ?? [],
  OuvrirSession: (id) => bindings().OuvrirSession(id),
  RenommerSession: (id, titre) => bindings().RenommerSession(id, titre),
  SupprimerSession: (id) => bindings().SupprimerSession(id),
  ListerMemoire: () => bindings().ListerMemoire(),
  Memoriser: (texte) => bindings().Memoriser(texte),
  Oublier: (n) => bindings().Oublier(n),
  ContexteInfo: () => bindings().ContexteInfo(),
  Compacter: () => bindings().Compacter(),
  ListerModeles: () => bindings().ListerModeles(),
  ChoisirModele: (index) => bindings().ChoisirModele(index),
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
  Autoriser: (autoriser, session, elever) => bindings().Autoriser(autoriser, session, elever),
  ListerDepenses: () => bindings().ListerDepenses(),
  CoffreStatut: () => bindings().CoffreStatut(),
  CreerCoffre: (motDePasse, motDePasseApp, cles) => bindings().CreerCoffre(motDePasse, motDePasseApp, cles),
  CoffreExiste: () => bindings().CoffreExiste(),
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
  EnvoyerVocal: (audioBase64, extension, dureeSec) => bindings().EnvoyerVocal(audioBase64, extension, dureeSec),
  CompterMemos: (id) => bindings().CompterMemos(id),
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

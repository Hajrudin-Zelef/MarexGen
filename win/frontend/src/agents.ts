// Lot 19-51 : les agents de SAM côté écran — types et lectures pures.
// Le pont (src/bridge_pont_agents.py) envoie le bloc d'un groupe
// (agents_etat, session_chargee.agents_blocs) ; ici on le nettoie sans
// rien inventer : un champ absent reste absent, un coût inconnu reste
// inconnu (jamais zéro).

export type EtatAgent = 'en_attente' | 'travaille' | 'fini' | 'pas_fini' | 'echoue' | 'arrete'
export type EtatGroupe = 'en_cours' | 'fini' | 'arrete' | 'repondre_maintenant'

export interface SourceAgent {
  titre: string
  url: string
  date?: string
}

export interface LigneAgent {
  cle: string // deux missions peuvent aller au même agent
  agent: string
  nom: string
  titre: string
  etat: EtatAgent
  duree_s: number
  modele: string
  fournisseur: string
  resume: string
  sources: SourceAgent[]
  cout: number | null // null = inconnu, jamais zéro inventé
  raison: string
}

export interface BlocAgents {
  groupe_id: string
  session: string
  titre: string
  etat: EtatGroupe
  lignes: LigneAgent[]
  ligne_forfait: string | null
  apres_messages: number | null // ancre : le bloc reste à sa place
  lance_le: number | null // secondes (horloge du pont), pour le temps à l'écran
}

// Ligne « Données » d'un agent (tour_fin.meta.agents, gardée avec la
// discussion rouverte).
export interface MetaAgent {
  agent?: string
  nom?: string
  titre?: string
  etat?: string
  duree_s?: number
  modele?: string
  fournisseur?: string
  cout?: number | null
}

export const LIBELLES_ETAT_AGENT: Record<EtatAgent, string> = {
  en_attente: 'en attente',
  travaille: 'travaille',
  fini: 'a fini',
  pas_fini: 'pas fini',
  echoue: 'a échoué',
  arrete: 'arrêté',
}

const ETATS_AGENT: EtatAgent[] = ['en_attente', 'travaille', 'fini', 'pas_fini', 'echoue', 'arrete']
const ETATS_GROUPE: EtatGroupe[] = ['en_cours', 'fini', 'arrete', 'repondre_maintenant']

function texte(brut: unknown, maxi = 20_000): string {
  return typeof brut === 'string' ? brut.slice(0, maxi) : ''
}

function nombre(brut: unknown): number | null {
  return typeof brut === 'number' && Number.isFinite(brut) ? brut : null
}

export function lireSourceAgent(brut: unknown): SourceAgent | null {
  if (!brut || typeof brut !== 'object') return null
  const s = brut as Record<string, unknown>
  const titre = texte(s.titre, 300)
  const url = texte(s.url, 600)
  if (!titre && !url) return null
  const date = texte(s.date, 60)
  return { titre: titre || url, url, ...(date ? { date } : {}) }
}

export function lireLigneAgent(brut: unknown): LigneAgent | null {
  if (!brut || typeof brut !== 'object') return null
  const l = brut as Record<string, unknown>
  const agent = texte(l.agent, 60)
  if (!agent) return null
  const etat = ETATS_AGENT.includes(l.etat as EtatAgent) ? (l.etat as EtatAgent) : 'en_attente'
  return {
    cle: texte(l.cle, 80) || agent,
    agent,
    nom: texte(l.nom, 80) || agent,
    titre: texte(l.titre, 120),
    etat,
    duree_s: Math.max(0, nombre(l.duree_s) ?? 0),
    modele: texte(l.modele, 240),
    fournisseur: texte(l.fournisseur, 80),
    resume: texte(l.resume),
    sources: (Array.isArray(l.sources) ? l.sources : [])
      .map(lireSourceAgent)
      .filter((s): s is SourceAgent => s !== null)
      .slice(0, 12),
    cout: nombre(l.cout),
    raison: texte(l.raison, 500),
  }
}

// Un bloc venu du pont, ou null s'il est illisible (l'écran ne casse pas).
export function lireBlocAgents(brut: unknown): BlocAgents | null {
  if (!brut || typeof brut !== 'object') return null
  const b = brut as Record<string, unknown>
  const groupe_id = texte(b.groupe_id, 80)
  const session = texte(b.session, 80)
  if (!groupe_id || !session) return null
  const lignes = (Array.isArray(b.lignes) ? b.lignes : [])
    .map(lireLigneAgent)
    .filter((l): l is LigneAgent => l !== null)
    .slice(0, 8)
  if (lignes.length === 0) return null
  return {
    groupe_id,
    session,
    titre: texte(b.titre, 120),
    etat: ETATS_GROUPE.includes(b.etat as EtatGroupe) ? (b.etat as EtatGroupe) : 'en_cours',
    lignes,
    ligne_forfait: texte(b.ligne_forfait, 300) || null,
    apres_messages: nombre(b.apres_messages),
    lance_le: nombre(b.lance_le),
  }
}

export function lireBlocsAgents(brut: unknown): BlocAgents[] {
  if (!Array.isArray(brut)) return []
  return brut
    .map(lireBlocAgents)
    .filter((b): b is BlocAgents => b !== null)
    .slice(-30)
}

// Pose ou remplace le bloc de son groupe ; les autres blocs gardent
// leur identité (un événement d'agent ne redessine pas le reste).
export function poserBlocAgents(blocs: BlocAgents[], bloc: BlocAgents): BlocAgents[] {
  const rang = blocs.findIndex((b) => b.groupe_id === bloc.groupe_id)
  if (rang < 0) return [...blocs, bloc].slice(-30)
  if (blocs[rang] === bloc) return blocs
  const suite = [...blocs]
  suite[rang] = bloc
  return suite
}

export function blocEnCours(bloc: BlocAgents): boolean {
  return bloc.etat === 'en_cours'
    && bloc.lignes.some((l) => l.etat === 'en_attente' || l.etat === 'travaille')
}

// Temps affiché : figé quand l'agent a fini ; sinon il avance à
// l'écran seulement, depuis le lancement (aucun événement par seconde).
export function dureeAffichee(ligne: LigneAgent, bloc: BlocAgents, maintenantMs: number): number {
  if (ligne.etat !== 'en_attente' && ligne.etat !== 'travaille') return ligne.duree_s
  if (bloc.lance_le !== null && bloc.lance_le > 0) {
    return Math.max(ligne.duree_s, maintenantMs / 1000 - bloc.lance_le)
  }
  return ligne.duree_s
}

export function formaterDuree(secondes: number): string {
  const s = Math.max(0, Math.floor(secondes))
  if (s < 60) return `${s} s`
  const minutes = Math.floor(s / 60)
  const reste = s % 60
  return reste ? `${minutes} min ${String(reste).padStart(2, '0')} s` : `${minutes} min`
}

// Coût : inconnu dit inconnu ; zéro seulement si le pont le dit
// (aucun appel modèle), jamais inventé ici.
export function formaterCoutAgent(cout: number | null | undefined): string {
  if (cout === null || cout === undefined || !Number.isFinite(cout)) return 'coût inconnu'
  if (cout === 0) return 'aucun coût'
  const texteCout = cout >= 0.01 ? cout.toFixed(4) : cout.toFixed(5)
  return `coût estimé : $${texteCout}`
}

// Lignes « Données » des agents, sous le pied de page du tour :
// temps, modèle et coût de chaque agent, puis le total. Un coût
// inconnu rend le total partiel, dit comme tel.
export function lignesDonneesAgents(
  agents: MetaAgent[] | undefined,
  total: number | undefined,
  inconnu: boolean | undefined,
): string[] {
  if (!agents || agents.length === 0) return []
  const lignes = ['Agents :']
  let somme = 0
  let partiel = inconnu === true
  for (const a of agents) {
    const nom = a.nom || a.agent || 'Agent'
    const titre = a.titre ? ` (${a.titre})` : ''
    const etat = ETATS_AGENT.includes(a.etat as EtatAgent)
      ? LIBELLES_ETAT_AGENT[a.etat as EtatAgent]
      : ''
    const parties = [etat]
    if (typeof a.duree_s === 'number') parties.push(formaterDuree(a.duree_s))
    if (a.modele) parties.push(a.modele)
    if (a.fournisseur && a.fournisseur !== a.modele) parties.push(a.fournisseur)
    parties.push(formaterCoutAgent(a.cout))
    if (typeof a.cout === 'number') somme += a.cout
    else partiel = true
    lignes.push(`- ${nom}${titre} : ${parties.filter(Boolean).join(' · ')}`)
  }
  const totalAffiche = typeof total === 'number' ? total : somme
  lignes.push(partiel
    ? `Total agents : $${totalAffiche.toFixed(5)} au moins (un coût est inconnu)`
    : `Total agents : $${totalAffiche.toFixed(5)}`)
  return lignes
}

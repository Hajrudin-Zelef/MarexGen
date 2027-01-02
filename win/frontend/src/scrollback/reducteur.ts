// Moteur scrollback (spec §5, Task 9) — réducteur PUR : aucune dépendance, aucun
// DOM, aucun effet de bord. `AutoFollow.tsx` câble le DOM et dispatche les
// événements de ce module ; Task 10 branchera les événements `pont:*` (wails.ts)
// sur le même réducteur.
//
// Règle centrale (§5.1) : pendant un tour, un bloc d'activité est MIS À JOUR EN
// PLACE (identifié par sa position de dernier bloc vivant correspondant), pas
// ajouté ligne à ligne. `tourFin` fige tous les blocs vivants dans leur forme
// finale ; ensuite ils deviennent des entrées normales du transcript.
//
// Stratégie d'id : préfixe sémantique + compteur dérivé de l'état (`prochaineId`),
// déterministe et unique au sein de `blocs` — jamais d'horloge ni d'aléatoire.
//   message-N (texte de l'agent / message utilisateur), statut-N (spinner),
//   sortie-N (console), meta-N (pied de page de fin de tour),
//   erreur-N / crash-N / suite-N (blocs figés d'emblée).

import { lignesDonneesAgents, type MetaAgent } from '../agents'

export interface Bloc {
  id: string
  genre: 'message' | 'activite' | 'meta'
  contenu: string
  fige: boolean
  role?: 'user' | 'assistant' // lot 11c : bulle de l'utilisateur vs réponse SAM
  arrete?: boolean // lot 14e : tour arrêté (bloc méta) → pas de boutons CHOIX
  sources?: SourceReponse[] // lot 19-50c : collectes dont SAM s'est servi
  nonVerifie?: string[] // lot 19-52 : valeurs sans preuve, dites par l'appli
  cartes?: MetaCarte[] // lot 19-57 : photo et état de preuve des fiches
}

export interface EtatScrollback {
  blocs: Bloc[]
  suiviAuto: boolean
  nonVus: number
}

export interface SourceReponse { titre: string; url: string }

// Lot 19-57 : une fiche de la réponse, remplie par l'application à la
// fin du tour (tour_fin.meta.cartes, 20 au plus, gardée avec la
// discussion). L'écran retrouve sa fiche par url et valeur ; prix vaut
// « vu », « vu_liste », « a_verifier » ou « » (rien à dire). Ancienne discussion :
// pas de liste, pas d'erreur.
export interface MetaCarte {
  url: string
  valeur: string
  image: string
  prix: 'vu' | 'vu_liste' | 'a_verifier' | ''
}

// Miroir exact du meta `tour_fin` de src/bridge.py (meta_tour, spec §4.2) :
// champs absents quand le backend ne les expose pas (pas d'appel tracé).
export interface MetaTour {
  repondu: boolean
  code_execute: boolean
  temps: number
  modele?: string // label du modèle qui a répondu
  modele_reel?: string // lot 15 : identifiant réel (auto → vrai modèle, si donné)
  fournisseur?: string // lot 15 : fournisseur qui a vraiment répondu
  tokens_entree?: number
  tokens_sortie?: number
  tokens_total?: number
  cache?: number
  cout?: number
  arrete?: boolean // lot 11d : tour coupé (bouton/garde-fou)
  sources?: SourceReponse[]
  non_verifie?: string[] // lot 19-52 : valeurs de la réponse sans preuve
  cartes?: MetaCarte[] // lot 19-57 : photo et état de preuve des fiches
  // Lot 19-51 : temps, modèle et coût de chaque agent (volet
  // « Données »), total et coût inconnu dit inconnu.
  agents?: MetaAgent[]
  agents_cout_total?: number
  agents_cout_inconnu?: boolean
}

// Message du transcript rejoué à l'ouverture d'une session (lot rapidité :
// tout le transcript part en UNE action chargerTranscript au lieu d'un
// dispatch par message).
export interface MessageTranscript {
  role: 'user' | 'assistant' | 'computer' // computer = sortie rejouée (11c-bis)
  content: string
}

// Événements : les IPC du pont (mappés 1:1 depuis les `pont:*` par Task 10) et
// les gestes utilisateur du scrollback. `messageUtilisateur` n'est pas un
// événement pont : le message envoyé (mis en file §7.5) s'affiche immédiatement.
export type EvenementScrollback =
  | { type: 'tourDebut' }
  | { type: 'texteDelta'; texte: string }
  | { type: 'execOutput'; texte: string }
  | { type: 'statut'; texte: string }
  | { type: 'statutEfface' }
  | { type: 'tourFin'; meta: MetaTour }
  | { type: 'suiteProposee' }
  | { type: 'modeleRelais'; texte: string } // lot 15 : échec + relais, ligne discrète visible
  | { type: 'erreur'; message: string }
  | { type: 'refus'; message: string }
  | { type: 'crash'; tentative: number }
  | { type: 'sessionChargee' }
  | { type: 'chargerTranscript'; messages: MessageTranscript[] }
  | { type: 'messageUtilisateur'; texte: string }
  | { type: 'retirerDernierMessageUtilisateur' }
  // Lot 19-51 : réponse corrigée par le pont (agents_correction) —
  // l'ancienne disparaît, la corrigée la remplace, jamais deux.
  | { type: 'retirerDerniereReponse' }
  | { type: 'utilisateurRemonte' }
  | { type: 'retourAuBas' }

export function etatInitial(): EtatScrollback {
  return { blocs: [], suiviAuto: true, nonVus: 0 }
}

// ── helpers purs ──────────────────────────────────────────────────────────────

function trouverDernier(blocs: readonly Bloc[], predicat: (b: Bloc) => boolean): number {
  for (let i = blocs.length - 1; i >= 0; i--) {
    const bloc = blocs[i]
    if (bloc && predicat(bloc)) return i
  }
  return -1
}

function prochaineId(blocs: readonly Bloc[], prefixe: string): string {
  const n = blocs.filter((b) => b.id.startsWith(`${prefixe}-`)).length
  return `${prefixe}-${n + 1}`
}

// compteur « nouveau contenu ↓ » (spec §5.3) : il compte des ARRIVÉES de
// contenu, pas des événements. Il s'incrémente à la CRÉATION d'un bloc (premier
// delta d'un message, première sortie d'exécution, spinner qui apparaît, pied
// de page méta de fin de tour, erreur/crash/suite, message mis en file) — une
// série de deltas qui fait grossir un bloc DÉJÀ CRÉÉ ne compte donc qu'une
// fois, même si la création remonte au suivi auto (l'utilisateur l'avait alors
// sous les yeux : le compteur n'est affiché qu'après remontée et se remet à
// zéro au retour au bas, §5.3).
function avecContenu(etat: EtatScrollback, blocs: Bloc[]): EtatScrollback {
  return { ...etat, blocs, nonVus: etat.nonVus + 1 }
}

// Concatène `texte` au dernier bloc vivant correspondant, sinon crée un bloc.
function cumuler(
  etat: EtatScrollback,
  predicat: (b: Bloc) => boolean,
  prefixe: string,
  genre: Bloc['genre'],
  texte: string,
  role?: Bloc['role'],
): EtatScrollback {
  if (!texte) return etat
  const blocs = [...etat.blocs]
  const cible = blocs[trouverDernier(blocs, predicat)]
  if (cible) {
    // mise à jour EN PLACE : le bloc grossit mais ce n'est pas une nouvelle
    // arrivée de contenu — le compteur ne bouge pas.
    blocs[blocs.indexOf(cible)] = { ...cible, contenu: cible.contenu + texte }
    return { ...etat, blocs }
  }
  // création du bloc : UNE arrivée de contenu, quels que soient les deltas ou
  // sorties qui suivront sur ce même bloc.
  blocs.push({ id: prochaineId(etat.blocs, prefixe), genre, contenu: texte, fige: false, role })
  return avecContenu(etat, blocs)
}

function figerNonFiges(blocs: readonly Bloc[]): Bloc[] {
  return blocs.map((b) => (b.fige ? b : { ...b, fige: true }))
}

function blocFige(etat: EtatScrollback, prefixe: string, contenu: string): EtatScrollback {
  return avecContenu(etat, [
    ...etat.blocs,
    { id: prochaineId(etat.blocs, prefixe), genre: 'activite', contenu, fige: true },
  ])
}

// Pied de page du CLI (agent_chat.py : pied_de_page) rendu depuis le meta du
// pont ; champs absents → parties omises, dans le même ordre que le CLI.
export function formaterMeta(meta: MetaTour): string {
  const parties: string[] = []
  // Lot 15 : le pied dit qui a VRAIMENT répondu — identifiant réel si
  // le fournisseur le donne (auto → vrai modèle), sinon le label,
  // suivi du fournisseur (« auto/chat:free · OpenRouter »).
  const nomModele = meta.modele_reel || meta.modele
  if (nomModele && meta.fournisseur && meta.fournisseur !== nomModele) {
    parties.push(`${nomModele} · ${meta.fournisseur}`)
  } else if (nomModele) {
    parties.push(nomModele)
  } else if (meta.fournisseur) {
    parties.push(meta.fournisseur)
  }
  parties.push(`${meta.temps.toFixed(1)}s`)
  if (meta.tokens_total !== undefined) {
    parties.push(`↑ ${meta.tokens_entree ?? 0} ↓ ${meta.tokens_sortie ?? 0} ⇅ ${meta.tokens_total} tokens`)
  }
  if (meta.cache !== undefined) parties.push(`en cache ${meta.cache} tokens`)
  if (meta.cout !== undefined) {
    const cout = meta.cout >= 0.01 ? meta.cout.toFixed(4) : meta.cout.toFixed(5)
    parties.push(`Coût estimé : $${cout}`)
  }
  const tete = `↳ ${parties.join(' · ')}${meta.arrete ? ' · Arrêté' : ''}`
  const agents = lignesDonneesAgents(
    meta.agents, meta.agents_cout_total, meta.agents_cout_inconnu)
  return agents.length > 0 ? [tete, ...agents].join('\n') : tete
}

// ── réducteur ────────────────────────────────────────────────────────────────

export function scrollbackReducer(etat: EtatScrollback, evenement: EvenementScrollback): EtatScrollback {
  switch (evenement.type) {
    case 'tourDebut':
      // Nouveau tour : fige les reliquats d'un tour interrompu (erreur, crash…)
      // pour que le flux suivant démarre sur des blocs neufs.
      return { ...etat, blocs: figerNonFiges(etat.blocs) }

    case 'texteDelta':
      return cumuler(etat, (b) => !b.fige && b.genre === 'message', 'message', 'message', evenement.texte, 'assistant')

    case 'execOutput':
      return cumuler(etat, (b) => !b.fige && b.id.startsWith('sortie-'), 'sortie', 'activite', evenement.texte)

    case 'statut': {
      // Ligne de statut périodique (spinner) : le MÊME bloc est réécrit en
      // place ; seul sa création compte comme « nouveau contenu ».
      const i = trouverDernier(etat.blocs, (b) => !b.fige && b.id.startsWith('statut-'))
      if (i === -1) {
        return avecContenu(etat, [
          ...etat.blocs,
          { id: prochaineId(etat.blocs, 'statut'), genre: 'activite', contenu: evenement.texte, fige: false },
        ])
      }
      const blocs = [...etat.blocs]
      const cible = blocs[i]
      if (cible) blocs[i] = { ...cible, contenu: evenement.texte }
      return { ...etat, blocs }
    }

    case 'statutEfface': {
      // Le spinner disparaît : il n'a pas de forme finale à figer.
      const i = trouverDernier(etat.blocs, (b) => !b.fige && b.id.startsWith('statut-'))
      if (i === -1) return etat
      const blocs = [...etat.blocs]
      blocs.splice(i, 1)
      return { ...etat, blocs }
    }

    case 'tourFin': {
      // §5.1 : tout se fige dans sa forme finale ; le pied de page du CLI
      // (méta) s'ajoute, figé d'emblée.
      const figes = figerNonFiges(etat.blocs)
      return avecContenu({ ...etat, blocs: figes }, [
        ...figes,
        {
          id: prochaineId(etat.blocs, 'meta'),
          genre: 'meta',
          contenu: formaterMeta(evenement.meta),
          fige: true,
          arrete: evenement.meta.arrete === true,
          sources: evenement.meta.sources,
          nonVerifie: evenement.meta.non_verifie,
          cartes: evenement.meta.cartes,
        },
      ])
    }

    case 'modeleRelais':
      // Lot 15 : ligne discrète VISIBLE dans le chat (jamais dans la
      // console repliée) — « X n'a pas répondu (…). Y prend le relais. »
      if (!evenement.texte) return etat
      return blocFige(etat, 'relais', evenement.texte)

    case 'suiteProposee':
      // v2.1 : l'agent propose « continuer ou non » — Task 10 ajoute les boutons.
      return blocFige(etat, 'suite', 'SAM propose de continuer (oui/non).')

    case 'erreur':
      return blocFige(etat, 'erreur', evenement.message)

    case 'refus':
      // Lot 14h : choix de l'utilisateur, pas une panne ; le tour finit normalement.
      return blocFige(etat, 'refus', evenement.message)

    case 'crash':
      // §7.7 : relance auto + session rechargée — jamais un crash muet.
      return blocFige(
        etat,
        'crash',
        `Pont relancé (tentative ${evenement.tentative}) — session rechargée automatiquement.`,
      )

    case 'sessionChargee':
      // Session ouverte/nouvelle : le transcript repart de zéro (l'historique
      // est rechargé à côté, Task 10).
      return etatInitial()

    case 'chargerTranscript': {
      // Lot rapidité : tous les messages figés d'un coup, même résultat que
      // l'ancien replay (messageUtilisateur / texteDelta+tourDebut par
      // message, compteur nonVus par bloc créé — retourAuBas suit dans
      // Chat.tsx) mais en un seul dispatch, donc un seul rendu.
      const blocs = [...etat.blocs]
      let compteur = blocs.filter((b) => b.id.startsWith('message-')).length
      let crees = 0
      let compteurSortie = blocs.filter((b) => b.id.startsWith('sortie-')).length
      for (const m of evenement.messages) {
        if (!m.content) continue
        crees += 1
        if (m.role === 'computer') {
          compteurSortie += 1
          blocs.push({ id: `sortie-${compteurSortie}`, genre: 'activite', contenu: m.content, fige: true })
        } else {
          compteur += 1
          blocs.push({ id: `message-${compteur}`, genre: 'message', contenu: m.content, fige: true, role: m.role })
        }
      }
      if (crees === 0) return etat
      return { ...etat, blocs, nonVus: etat.nonVus + crees }
    }

    case 'messageUtilisateur':
      if (!evenement.texte) return etat
      return avecContenu(etat, [
        ...etat.blocs,
        { id: prochaineId(etat.blocs, 'message'), genre: 'message', contenu: evenement.texte, fige: true, role: 'user' },
      ])

    case 'retirerDernierMessageUtilisateur': {
      // Lot 11h : message refusé par le pont (secret détecté) → retiré de
      // l'écran, il n'a jamais été envoyé ni enregistré.
      const i = etat.blocs.map((b) => b.genre === 'message' && b.role === 'user').lastIndexOf(true)
      if (i < 0) return etat
      return { ...etat, blocs: [...etat.blocs.slice(0, i), ...etat.blocs.slice(i + 1)] }
    }

    case 'retirerDerniereReponse': {
      // Seulement la réponse en cours d'écriture : une réponse figée
      // d'un tour passé ne disparaît jamais sur cet événement.
      const i = trouverDernier(
        etat.blocs, (b) => b.genre === 'message' && b.role !== 'user' && !b.fige)
      if (i < 0) return etat
      return { ...etat, blocs: [...etat.blocs.slice(0, i), ...etat.blocs.slice(i + 1)] }
    }

    case 'utilisateurRemonte':
      if (!etat.suiviAuto) return etat
      return { ...etat, suiviAuto: false }

    case 'retourAuBas':
      if (etat.suiviAuto && etat.nonVus === 0) return etat
      return { ...etat, suiviAuto: true, nonVus: 0 }
  }
}

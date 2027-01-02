// Lot 9 : tâches de l'utilisateur (miroir de src/bridge_taches.py) et détection des
// propositions de l'agent dans sa réponse. Une proposition n'est JAMAIS
// ajoutée seule : Chat l'affiche avec un bouton « Ajouter ».

export interface Tache {
  id: string
  texte: string
  fait: boolean
  date?: string // facultative (lot 18-4 A), '' = sans date
}

// lireTaches : charge pont:ok {taches} en ignorant toute entrée malformée.
export function lireTaches(brut: unknown): Tache[] {
  if (!Array.isArray(brut)) return []
  return brut
    .filter((t): t is Record<string, unknown> => typeof t === 'object' && t !== null)
    .filter((t) => typeof t.id === 'string' && typeof t.texte === 'string')
    .map((t) => ({ id: String(t.id), texte: String(t.texte), fait: Boolean(t.fait), date: String(t.date ?? '') }))
}

// Ligne « TÂCHE PROPOSÉE : … » (accents, casse, puces et gras markdown
// tolérés : « - **Tâche proposée** : … »).
const MOTIF = /^[\s>*_-]*t[aâ]che propos[ée]e[\s*_]*:[\s*_]*(.+?)[\s*_]*$/i
export const PROPOSITIONS_MAX = 3

export function extrairePropositions(texte: string, existantes: Tache[] = []): string[] {
  const deja = new Set(existantes.filter((t) => !t.fait).map((t) => t.texte.toLocaleLowerCase('fr')))
  const vues = new Set<string>()
  const propositions: string[] = []
  for (const ligne of texte.split(/\r?\n/)) {
    const m = MOTIF.exec(ligne)
    if (!m) continue
    const proposition = (m[1] ?? '').replace(/\s+/g, ' ').trim().slice(0, 300)
    const cle = proposition.toLocaleLowerCase('fr')
    if (!proposition || deja.has(cle) || vues.has(cle)) continue
    vues.add(cle)
    propositions.push(proposition)
    if (propositions.length >= PROPOSITIONS_MAX) break
  }
  return propositions
}

// Message interne du résumé du matin (src/bridge_resume.py, construire_message) :
// rejoué depuis la session, il s'affichait en entier comme si l'utilisateur
// l'avait tapé. On montre la même ligne courte qu'au tour_debut.
const DEBUT_RESUME_MATIN = /^RÉSUMÉ DU MATIN — \d{2}\/\d{2}\/\d{4}/

// Lot 19-51 : message interne qui annonce le résultat des agents
// (src/bridge_pont_agents.py, MARQUE_RESULTAT) : l'écran ne montre
// que « Résultat : titre », à la réouverture, dans l'historique
// (Mes demandes) et sur le téléphone aussi.
const DEBUT_RESULTAT_AGENTS = /^\[RÉSULTAT AGENTS — ([^\]\n]+)\]/

export function libelleMessageUtilisateur(texte: string): string {
  if (DEBUT_RESUME_MATIN.test(texte)) return 'Résumé du matin'
  const resultat = DEBUT_RESULTAT_AGENTS.exec(texte)
  if (resultat) return `Résultat : ${(resultat[1] ?? '').trim()}`
  return texte
}

// Lot 11c : masquer les lignes « TÂCHE PROPOSÉE » du texte AFFICHÉ (le texte
// stocké et le bandeau d'ajout sont inchangés). En flux partiel, une dernière
// ligne incomplète qui commence comme une proposition est aussi masquée.
export function masquerPropositions(texte: string): string {
  const lignes = texte.split(/\r?\n/)
  const gardees = lignes.filter((l) => !MOTIF.test(l))
  const derniere = gardees[gardees.length - 1] ?? ''
  if (/^[\s>*_-]*t[aâ]che propos/i.test(derniere) && !texte.endsWith('\n')) {
    gardees.pop()
  }
  return gardees.join('\n').replace(/\n{3,}/g, '\n\n')
}

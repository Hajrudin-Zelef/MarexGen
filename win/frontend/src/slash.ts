// Registre des commandes slash (lot 4) : une seule source pour l'autocomplétion
// de la barre, l'exécution dans Chat.tsx et le panneau Aide.

export interface CommandeSlash {
  nom: string
  description: string
  usage: string
  alias?: string[]
}

export const COMMANDES_SLASH: CommandeSlash[] = [
  { nom: 'nouvelle', description: 'Nouvelle session (contexte vidé).', usage: '/nouvelle' },
  { nom: 'sessions', description: 'Liste les sessions dans la conversation.', usage: '/sessions' },
  { nom: 'compact', description: 'Résume la session pour garder de la place.', usage: '/compact', alias: ['summarize'] },
  { nom: 'exit', description: 'Ferme proprement MarexGen.', usage: '/exit', alias: ['sortir'] },
  { nom: 'models', description: 'Ouvre le sélecteur de modèles.', usage: '/models' },
  { nom: 'permission', description: 'Affiche ou change le bouclier (auto, lecture, ecriture).', usage: '/permission [auto|lecture|ecriture]' },
  { nom: 'chat', description: 'Mode Chat : répond sans exécuter de code.', usage: '/chat' },
  { nom: 'agent', description: 'Mode Agent : exécution autorisée.', usage: '/agent' },
  { nom: 'web', description: 'Recherche web on/off.', usage: '/web [on|off]' },
  { nom: 'skills', description: 'Liste les compétences et leur activation.', usage: '/skills' },
  { nom: 'theme', description: 'Change le thème (clair, sombre).', usage: '/theme [clair|sombre]' },
  { nom: 'contexte', description: 'Ouvre Mémoire > Contexte (usage du contexte).', usage: '/contexte' },
  { nom: 'credit', description: 'Affiche les dépenses cumulées.', usage: '/credit' },
  { nom: 'memoriser', description: 'Ajoute un mémo durable.', usage: '/memoriser <texte>' },
  { nom: 'memoire', description: 'Ouvre Mémoire > Mémoire.', usage: '/memoire' },
  { nom: 'oublier', description: 'Supprime le mémo numéro n.', usage: '/oublier <n>' },
  { nom: 'help', description: 'Liste toutes les commandes.', usage: '/help' },
]

const PAR_NOM = new Map<string, CommandeSlash>()
for (const commande of COMMANDES_SLASH) {
  PAR_NOM.set(commande.nom, commande)
  for (const alias of commande.alias ?? []) {
    PAR_NOM.set(alias, { ...commande, nom: commande.nom })
  }
}

export interface AnalyseSlash {
  nom: string
  args: string[]
  inconnue?: boolean
  litteral?: string
}

/** Parse une saisie « /… ». null = pas une commande ; `litteral` = « //… »
 * à envoyer tel quel (sans un slash) ; `inconnue` = erreur visible à afficher. */
export function analyserSlash(texte: string): AnalyseSlash | null {
  if (!texte.startsWith('/')) return null
  if (texte.startsWith('//')) return { litteral: texte.slice(1) } as AnalyseSlash
  const sansSlash = texte.slice(1).trim()
  if (!sansSlash) return { nom: '', args: [], inconnue: true }
  const morceaux = sansSlash.split(/\s+/)
  const brut = morceaux[0] ?? ''
  const nom = brut.toLowerCase()
  const commande = PAR_NOM.get(nom)
  if (!commande) return { nom, args: [], inconnue: true }
  const ligneArgs = sansSlash.slice(brut.length).trim()
  if (commande.nom === 'memoriser') {
    return { nom: commande.nom, args: ligneArgs ? [ligneArgs] : [] }
  }
  return { nom: commande.nom, args: ligneArgs ? ligneArgs.split(/\s+/) : [] }
}

/** Suggestions pour l'autocomplétion : préfixe insensible à la casse, sur le
nom comme sur les aliases (/summ → /compact). */
export function suggestionsSlash(fragment: string): CommandeSlash[] {
  const f = fragment.toLowerCase()
  return COMMANDES_SLASH.filter(
    (c) => c.nom.startsWith(f) || (c.alias ?? []).some((a) => a.startsWith(f)),
  )
}

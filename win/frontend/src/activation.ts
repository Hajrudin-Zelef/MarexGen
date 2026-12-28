// Lot 19-1 : listes et phrases partagées par le premier lancement
// (activation ou clé propre) et « Préparer un autre PC » (Paramètres).
import { FOURNISSEURS_INFO } from './parametres'

// Fournisseurs en ligne seulement : une activation ne transporte pas
// une IA locale (« Sur mon PC » reste un réglage de la machine).
export const FOURNISSEURS_ACTIVATION = FOURNISSEURS_INFO.filter((f) => f.groupe === 'ligne')

// Moteurs de recherche web proposés en option dans l'activation
// (mêmes noms que les réglages Recherche, libellés simples).
export const MOTEURS_RECHERCHE: Array<{ id: string; nom: string }> = [
  { id: 'nws', nom: 'NWS' },
  { id: 'tavily', nom: 'Tavily' },
  { id: 'exa', nom: 'Exa' },
  { id: 'brave', nom: 'Brave' },
  { id: 'you', nom: 'You.com' },
  { id: 'parallel', nom: 'Parallel' },
  { id: 'oxylabs', nom: 'Oxylabs' },
  { id: 'searxng', nom: 'SearXNG' },
  { id: 'jina', nom: 'Jina' },
]

function normaliser(texte: string): string {
  return (texte ?? '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[-\s]+/g, '_')
}

// Raison simple d'un échec du test de connexion (étape « C'est prêt »),
// d'après l'état et le message du test. null = connexion réussie.
// Jamais le message technique brut à l'écran.
export function raisonEchecTest(etat: string, message: string): string | null {
  const e = normaliser(etat)
  const tout = `${e} ${normaliser(message)}`
  if (e === 'ok' || e.includes('pret') || e.includes('disponible')) return null
  if (/solde|credit|402|insuffisant/.test(tout)) {
    return 'Le solde de la clé est vide. Recharge-la, puis réessaie.'
  }
  if (/limite|quota|429/.test(tout)) {
    return 'La limite d’utilisation de la clé est atteinte. Réessaie plus tard.'
  }
  if (/absent|manquant|sans_cle/.test(tout)) {
    return 'Aucune clé trouvée pour ce fournisseur.'
  }
  if (/refus|invalide|401|403/.test(tout)) {
    return 'La clé a été refusée. Vérifie qu’elle est bien copiée en entier.'
  }
  if (/eteint|inactif|desactive/.test(tout)) {
    return 'Ce fournisseur est éteint dans les réglages.'
  }
  if (/injoignable|timeout|delai|reseau|internet|connexion|dns|erreur/.test(tout)) {
    return 'Pas de connexion à internet, ou le service ne répond pas. Vérifie ta connexion, puis réessaie.'
  }
  return 'La connexion n’a pas marché. Réessaie dans un moment.'
}

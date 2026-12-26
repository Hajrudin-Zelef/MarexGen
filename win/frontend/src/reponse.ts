// Helpers purs du rendu des réponses (lot 14c/14e/14l) : découpage des
// :::carte … :::, validation des cartes riches et masquage de la ligne
// « Sources : … ». Partagés entre Conversation et le texte lu à voix haute.
import { carteNouvelleAContenu } from './components/Cartes'
import { fermetureFence, ouvertureFence, type Fence } from './code-montre'

export type Segment = { genre: 'texte' | 'carte' | 'carte-en-cours'; contenu: string }

export function carteValide(source: string): boolean {
  try {
    const d: unknown = JSON.parse(source)
    if (Array.isArray(d)) return d.length > 0 && d.every((x) => (x as { type?: string })?.type === 'fiche')
    const type = (d as { type?: string } | null)?.type
    if (['encadre', 'fiche', 'sources'].includes(type ?? '')) return true
    // Lot 16E : carte du Gardien, seulement avec un identifiant de
    // panne (le reste vient de Go, jamais du texte de SAM).
    if (type === 'gardien') {
      const panne = (d as { panne?: unknown }).panne
      return typeof panne === 'string' && panne.trim() !== ''
    }
    return ['schema', 'liste', 'statuts', 'chiffres'].includes(type ?? '') &&
      carteNouvelleAContenu(d as Record<string, unknown>)
  } catch {
    return false
  }
}

// Découpe :::carte … ::: (lot 11c-bis : ```carte partait à l'exécution).
// Segment carte complet → Carte (JSON invalide → bloc de code) ; non fermé
// en flux → « Carte en préparation… » au lieu du JSON brut.
export function decouperCartes(contenu: string): Segment[] {
  const segments: Segment[] = []
  const lignes = contenu.split('\n')
  let tampon: string[] = []
  let dansCarte = false
  let json: string[] = []
  const pousserTexte = () => {
    if (tampon.length) segments.push({ genre: 'texte', contenu: tampon.join('\n') })
    tampon = []
  }
  // Lot 17-bis : un :::carte cité dans un bloc de code (~~~ ou ```) reste
  // du code, il ne découpe pas la réponse.
  let fence: Fence | null = null
  for (const ligne of lignes) {
    if (!dansCarte && fence) {
      tampon.push(ligne)
      if (fermetureFence(ligne, fence)) fence = null
      continue
    }
    if (!dansCarte) {
      const ouverture = ouvertureFence(ligne)
      if (ouverture) {
        fence = ouverture
        tampon.push(ligne)
        continue
      }
    }
    // Forme sur une ligne (le modèle copie parfois l'exemple) : :::carte {…} :::
    const enLigne = !dansCarte ? /^\s*:::carte\s+(.+?)\s*:::\s*$/.exec(ligne) : null
    if (enLigne) {
      pousserTexte()
      segments.push({ genre: 'carte', contenu: enLigne[1] ?? '' })
    } else if (!dansCarte && /^\s*:::carte\s*(\S.*)?$/.test(ligne)) {
      // ouverture, éventuellement suivie du début du JSON sur la même ligne
      const reste = /^\s*:::carte\s*(.*)$/.exec(ligne)?.[1] ?? ''
      pousserTexte()
      dansCarte = true
      json = reste ? [reste] : []
      continue
    } else if (dansCarte && /:::\s*$/.test(ligne)) {
      // fermeture seule ou collée à la fin du JSON : « …} ::: »
      const avant = ligne.replace(/:::\s*$/, '').trimEnd()
      if (avant) json.push(avant)
      segments.push({ genre: 'carte', contenu: json.join('\n') })
      dansCarte = false
    } else if (dansCarte) {
      json.push(ligne)
    } else {
      tampon.push(ligne)
    }
  }
  if (dansCarte) segments.push({ genre: 'carte-en-cours', contenu: json.join('\n') })
  else pousserTexte()
  return segments
}

// Lot 14c : ligne entière « Sources : … » / « Source(s) : … » masquée à
// l'affichage seulement quand des pastilles sont affichées (Copier et la
// session gardent le texte d'origine). Une ligne qui ne commence pas par ce
// libellé reste.
export function masquerLigneSources(texte: string): string {
  return texte
    .split('\n')
    .filter((ligne) => !/^\s*Source(?:\(s\)|s)?\s*:/i.test(ligne))
    .join('\n')
}

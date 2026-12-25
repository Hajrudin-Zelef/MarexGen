// Lot 14m : partage texte affiché seulement (Markdown). Pas d'étapes, pas de
// code exécuté, pas de balise :::carte ni CHOIX ; sources kept as links ;
// secrets déjà masqués à l'écran restent tels quels.
import { masquerChoix } from './choix'
import { decouperCartes, masquerLigneSources } from './reponse'
import { extraireBlocFichiers } from './pieces'
import { masquerPropositions } from './taches'
import type { SourceConsultee } from './components/Etapes'
import { fermetureFence, nettoyerCopieCode, ouvertureFence, type Fence } from './code-montre'

// Lot 17-bis : le code à montrer (~~~) fait partie de la réponse partagée,
// tel quel ; seul le code exécuté (```) est retiré. Un ``` cité dans un
// bloc ~~~ reste du contenu.
function retirerCodeExecute(texte: string): string {
  const lignes = texte.split('\n')
  const gardees: string[] = []
  let montre: Fence | null = null
  let execute: Fence | null = null
  for (const ligne of lignes) {
    if (montre) {
      gardees.push(nettoyerCopieCode(ligne))
      if (fermetureFence(ligne, montre)) montre = null
      continue
    }
    if (execute) {
      if (fermetureFence(ligne, execute)) execute = null
      continue
    }
    const ouverture = ouvertureFence(ligne)
    if (ouverture?.char === '~') {
      montre = ouverture
      gardees.push(nettoyerCopieCode(ligne))
    } else if (ouverture) {
      execute = ouverture
    } else {
      gardees.push(ligne)
    }
  }
  // Bloc montré non fermé : on le ferme pour un Markdown valide. Un bloc
  // exécuté non fermé n'est pas recopié.
  if (montre) gardees.push('~'.repeat(montre.longueur))
  return gardees.join('\n')
}

function liensCarteSources(source: string): string[] {
  try {
    const d: unknown = JSON.parse(source)
    if (!d || typeof d !== 'object' || Array.isArray(d)) return []
    const carte = d as Record<string, unknown>
    if (carte.type !== 'sources' || !Array.isArray(carte.liens)) return []
    const liens: string[] = []
    for (const item of carte.liens) {
      if (!item || typeof item !== 'object') continue
      const l = item as Record<string, unknown>
      const url = typeof l.url === 'string' ? l.url : ''
      if (!/^https?:\/\//.test(url)) continue
      const titre = typeof l.titre === 'string' && l.titre.trim() ? l.titre.trim() : url
      liens.push(`[${titre}](${url})`)
    }
    return liens
  } catch {
    return []
  }
}

export function demandePartage(question: string): string {
  const brut = String(question ?? '').trim()
  const extrait = extraireBlocFichiers(brut)
  if (!extrait) return brut
  const morceaux = [extrait.texte.trim()]
  if (extrait.fichiers.length > 0) {
    morceaux.push(`Fichiers joints : ${extrait.fichiers.map((f) => f.nom).join(', ')}`)
  }
  return morceaux.filter(Boolean).join('\n\n').trim()
}

export function reponsePartage(texteAffiche: string, sources: SourceConsultee[] = []): string {
  const sansChoix = masquerPropositions(masquerChoix(String(texteAffiche ?? '')))
  const brut = sources.length > 0 ? masquerLigneSources(sansChoix) : sansChoix
  const blocs: string[] = []
  const liensSources: string[] = []
  for (const segment of decouperCartes(brut)) {
    if (segment.genre === 'texte') {
      const propre = retirerCodeExecute(segment.contenu).trim()
      if (propre) blocs.push(propre)
    } else if (segment.genre === 'carte') {
      liensSources.push(...liensCarteSources(segment.contenu))
    }
  }
  let texte = blocs.join('\n\n').trim()
  const tousLiens = [...liensSources]
  for (const s of sources) {
    if (/^https?:\/\//.test(s.url)) {
      tousLiens.push(`[${s.titre || s.domaine}](${s.url})`)
    }
  }
  const vusUrls = new Set<string>()
  const uniques: string[] = []
  for (const lien of tousLiens) {
    const m = /\((https?:\/\/[^)]+)\)$/.exec(lien)
    if (!m) continue
    const url = m[1] ?? ''
    if (!url || vusUrls.has(url) || texte.includes(url)) continue
    vusUrls.add(url)
    uniques.push(lien)
  }
  if (uniques.length > 0) {
    const section = `Sources :\n${uniques.map((l) => `- ${l}`).join('\n')}`
    texte = texte ? `${texte}\n\n${section}` : section
  }
  return texte.trim()
}

export function markdownPartage(
  question: string,
  texteAffiche: string,
  sources: SourceConsultee[] = [],
): string {
  const demande = demandePartage(question)
  const reponse = reponsePartage(texteAffiche, sources)
  return `## Demande\n\n${demande || '(vide)'}\n\n## Réponse\n\n${reponse || '(vide)'}\n`
}

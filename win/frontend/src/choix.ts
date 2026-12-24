// Lot 14e : réponses en un clic — ligne « CHOIX : réponse 1 | réponse 2 »
// en toute DERNIÈRE ligne de la réponse (hors bloc de code), lue après
// masquerPropositions (comme TÂCHE PROPOSÉE : si SAM la met après CHOIX,
// la ligne CHOIX reste la dernière reconnue). Jamais affichée ni copiée ;
// le texte des sessions n'est pas modifié (transformation à l'affichage).
import { masquerPropositions } from './taches'

export interface ResultatChoix {
  /** Texte sans la ligne CHOIX (affichage et copie). */
  texte: string
  /** 0 à 3 choix valables ; 0 = aucun bouton. */
  choix: string[]
}

const MOTIF_CHOIX = /^choix\s*:\s*(.+)$/i
const BORD_GRAS = /(\*\*|__)+$/g

function normaliser(ligne: string): string {
  // puces, gras, titres en tête (« - **CHOIX : …** », « • choix : … »)
  return ligne.replace(/^[\s>*_#•-]+/, '').replace(/^(\*\*|__)+/, '').trim()
}

function sansGrasFinal(texte: string): string {
  return texte.replace(BORD_GRAS, '').trim()
}

function estDansBlocCode(lignes: string[], index: number): boolean {
  let ouvert = false
  for (let i = 0; i < index; i++) {
    if (/^\s*```/.test(lignes[i] ?? '')) ouvert = !ouvert
  }
  return ouvert
}

function derniereLigneNonVide(lignes: string[]): number {
  for (let i = lignes.length - 1; i >= 0; i--) {
    if ((lignes[i] ?? '').trim() !== '') return i
  }
  return -1
}

// Ligne CHOIX complète : doit contenir au moins un « | » (sinon une vraie
// phrase comme « Choix : garder le C3530. » serait cachée par erreur).
function contenuChoixComplet(ligne: string): string | null {
  const l = sansGrasFinal(normaliser(ligne))
  const m = MOTIF_CHOIX.exec(l)
  if (!m) return null
  const contenu = sansGrasFinal((m[1] ?? '').trim())
  return contenu.includes('|') ? contenu : null
}

// Ligne incomplète pendant le flux : « C », « CH », « CHO », « CHOI »,
// « CHOIX » ou « CHOIX : … » sans « | » encore reçu. « Choisis… » ne
// commence pas comme « choix » et s'affiche normalement.
function ligneIncomplete(ligne: string): boolean {
  const l = sansGrasFinal(normaliser(ligne))
  if (!l) return false
  const bas = l.toLowerCase()
  if (bas.length <= 5 && 'choix'.startsWith(bas)) return true
  return /^choix\s*:/.test(bas)
}

export function extraireChoix(
  texteBrut: string,
  options: { flux?: boolean } = {},
): ResultatChoix {
  const flux = options.flux === true
  // Même ordre qu'à l'affichage : TÂCHE PROPOSÉE retirée d'abord.
  const texte = masquerPropositions(texteBrut)
  const lignes = texte.split(/\r?\n/)
  const index = derniereLigneNonVide(lignes)
  if (index < 0 || estDansBlocCode(lignes, index)) return { texte, choix: [] }
  const ligne = lignes[index] ?? ''
  const complet = contenuChoixComplet(ligne)
  if (complet === null) {
    // Masquage d'une ligne incomplète : uniquement pendant le flux, et
    // seulement si c'est la dernière ligne.
    if (flux && ligneIncomplete(ligne)) {
      return { texte: lignes.slice(0, index).join('\n'), choix: [] }
    }
    return { texte, choix: [] }
  }
  const sansLigne = [...lignes.slice(0, index), ...lignes.slice(index + 1)].join('\n')
  const choix: string[] = []
  const vus = new Set<string>()
  for (const brut of complet.split('|')) {
    const c = sansGrasFinal(brut.trim().replace(/^[\s>*_•-]+/, ''))
    if (!c) continue
    if (c.length > 40) continue
    if (c.startsWith('/')) continue
    if (/https?:\/\/|www\.|\[[^\]]*\]\([^)]*\)/i.test(c)) continue
    const cle = c.toLowerCase()
    if (vus.has(cle)) continue
    vus.add(cle)
    choix.push(c)
    if (choix.length === 3) break
  }
  return { texte: sansLigne, choix }
}

export function masquerChoix(texteBrut: string, options: { flux?: boolean } = {}): string {
  return extraireChoix(texteBrut, options).texte
}

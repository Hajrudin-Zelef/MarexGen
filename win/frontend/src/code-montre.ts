// Lot 17-bis, point 5c : blocs de code à montrer (~~~langage … ~~~).
// Un bloc ~~~ s'affiche toujours en vrai bloc de code avec Copier, même en
// python/bash/powershell : ce n'est pas du code exécuté. Helpers partagés
// entre le rendu (Conversation), les étapes, le partage et la voix.

export interface Fence {
  char: '`' | '~'
  longueur: number
  langue: string
  citation: boolean
}

// Ouverture de fence en début de ligne (préfixe markdown ≤ 3 espaces ou
// citations « > », ou indentation franche). L'info d'une fence ``` ne peut
// pas contenir de backtick ; celle d'une fence ~~~, si.
const OUVERTURE = /^([ \t]{0,3}(?:>[ \t]?)*|[ \t]{4,})(`{3,}|~{3,})(.*)$/

export function ouvertureFence(ligne: string): Fence | null {
  const m = OUVERTURE.exec(ligne.replace(/\r$/, ''))
  if (!m) return null
  const fence = m[2] ?? ''
  const info = m[3] ?? ''
  if (fence.startsWith('`') && info.includes('`')) return null
  const langue = (/^[ \t]*([A-Za-z][\w+#.-]*)/.exec(info)?.[1] ?? '').toLowerCase()
  return {
    char: fence.startsWith('~') ? '~' : '`',
    longueur: fence.length,
    langue,
    citation: (m[1] ?? '').includes('>'),
  }
}

export function fermetureFence(ligne: string, fence: Fence): boolean {
  const m = /^([ \t]{0,3}(?:>[ \t]?)*|[ \t]{4,})(`{3,}|~{3,})[ \t]*$/.exec(
    ligne.replace(/\r$/, ''),
  )
  if (!m) return false
  const fermante = m[2] ?? ''
  return fermante.startsWith(fence.char) && fermante.length >= fence.longueur
}

// Le filet du pont casse un ``` intérieur à un bloc montré, et un début
// d'appel cité (<invoke, DSML), par un caractère invisible (sinon le
// parseur gelé les exécuterait) : copie, partage et export le retirent,
// le texte redevient identique à l'original.
export function nettoyerCopieCode(texte: string): string {
  return texte
    .replace(/\u0060\u200b(?=\u0060)/g, '`')
    .replace(/<\u200b/g, '<')
}

export type SegmentMontre =
  | { genre: 'texte'; contenu: string }
  | { genre: 'montre'; langue: string; contenu: string; ferme: boolean }

// Découpe un texte en segments prose / blocs ~~~ (pour le rendu vivant :
// pendant l'écriture, le bloc montré est déjà un vrai bloc de code).
// Un bloc non fermé (flux en cours) va jusqu'à la fin du texte.
export function decouperBlocsMontres(texte: string): SegmentMontre[] {
  const segments: SegmentMontre[] = []
  const lignes = texte.split('\n')
  let tampon: string[] = []
  let i = 0
  const pousser = () => {
    if (tampon.length) segments.push({ genre: 'texte', contenu: tampon.join('\n') })
    tampon = []
  }
  while (i < lignes.length) {
    const ouverture = ouvertureFence(lignes[i] ?? '')
    if (ouverture?.char === '~') {
      pousser()
      const code: string[] = []
      i += 1
      let ferme = false
      while (i < lignes.length) {
        const ligne = lignes[i] ?? ''
        if (fermetureFence(ligne, ouverture)) {
          ferme = true
          i += 1
          break
        }
        // Citation « > » : le préfixe n'est retiré que si l'ouverture
        // était elle-même en citation ; hors citation, « > show run »
        // est du contenu, gardé tel quel à l'écran et dans Copier.
        code.push(
          ouverture.citation ? ligne.replace(/^[ \t]{0,3}>[ \t]?/, '') : ligne,
        )
        i += 1
      }
      segments.push({
        genre: 'montre',
        langue: ouverture.langue,
        contenu: code.join('\n'),
        ferme,
      })
    } else {
      tampon.push(lignes[i] ?? '')
      i += 1
    }
  }
  pousser()
  return segments
}

// Lot 16A B1 : repli des longs blocs de code, même règle partout
// (bloc montré, code exécuté, étapes, sorties d'outils) : 24 lignes
// visibles, jamais replié pour cacher 6 lignes ou moins — un bloc de
// 30 lignes ou moins n'est donc jamais replié. Rend le nombre de lignes
// cachées si replié, 0 = jamais replié.
export const LIGNES_VISIBLES_CODE = 24
export const LIGNES_CACHEES_MIN = 6

export function lignesCachees(lignes: number): number {
  const cachees = lignes - LIGNES_VISIBLES_CODE
  return cachees > LIGNES_CACHEES_MIN ? cachees : 0
}

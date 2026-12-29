// Page Licences : rendu épuré du texte officiel, sans bibliothèque.
// Le texte n'est jamais modifié, coupé ni traduit : on le découpe seulement
// en paragraphes, titres et listes pour le lire confortablement.
import type { LicenceOutil } from './outils'

export type BlocLicence =
  | { genre: 'titre'; texte: string }
  | { genre: 'paragraphe'; texte: string }
  | { genre: 'liste'; items: string[] }
  | { genre: 'brut'; texte: string }

const PUCE = /^\s*(?:[-*•+]|\d+[.)])\s+(.*)$/
const TITRE_MD = /^#{1,6}\s+(.*)$/
const SOULIGNE = /^\s*(?:={3,}|-{3,}|_{3,})\s*$/

function estTitre(ligne: string): boolean {
  const t = ligne.trim()
  if (!t || t.length > 90) return false
  if (/[.!?;:]$/.test(t)) return false
  // Tout en majuscules (au moins deux mots ou un mot long), ou numéroté
  // comme « 1. Définitions » sans phrase derrière.
  const lettres = t.replace(/[^A-Za-zÀ-Þà-þ]/g, '')
  if (lettres.length >= 4 && lettres === lettres.toUpperCase()) return true
  return /^\d+[.)]\s+\S+(?:\s+\S+){0,7}$/.test(t) && !PUCE.test(t.replace(/^\d+[.)]\s+/, '- '))
}

export function blocsLicence(texte: string): BlocLicence[] {
  const blocs: BlocLicence[] = []
  const lignes = texte.replace(/\r\n?/g, '\n').split('\n')
  let paragraphe: string[] = []
  let liste: string[] = []
  let brut: string[] = []

  const viderParagraphe = () => {
    if (paragraphe.length) {
      blocs.push({ genre: 'paragraphe', texte: paragraphe.join(' ') })
      paragraphe = []
    }
  }
  const viderListe = () => {
    if (liste.length) {
      blocs.push({ genre: 'liste', items: liste })
      liste = []
    }
  }
  const viderBrut = () => {
    if (brut.length) {
      blocs.push({ genre: 'brut', texte: brut.join('\n') })
      brut = []
    }
  }
  const toutVider = () => {
    viderParagraphe()
    viderListe()
    viderBrut()
  }

  for (let i = 0; i < lignes.length; i++) {
    const ligne = lignes[i]!
    const t = ligne.trim()

    if (!t) {
      toutVider()
      continue
    }
    // Soulignement de titre : le paragraphe d'une ligne juste avant est un titre.
    if (SOULIGNE.test(ligne) && paragraphe.length === 1) {
      blocs.push({ genre: 'titre', texte: paragraphe[0]! })
      paragraphe = []
      continue
    }
    const titreMd = TITRE_MD.exec(t)
    if (titreMd) {
      toutVider()
      blocs.push({ genre: 'titre', texte: titreMd[1]!.trim() })
      continue
    }
    // Ligne très indentée ou tableau : gardée telle quelle.
    if (/^(?: {4,}|\t)/.test(ligne) || t.includes(' | ')) {
      viderParagraphe()
      viderListe()
      brut.push(ligne.replace(/\s+$/, ''))
      continue
    }
    viderBrut()
    const puce = PUCE.exec(ligne)
    if (puce && !/^\d+[.)]\s/.test(t)) {
      viderParagraphe()
      liste.push(puce[1]!.trim())
      continue
    }
    if (liste.length && /^\s{2,}\S/.test(ligne)) {
      // Suite d'un point de liste, repliée sur la ligne suivante.
      liste[liste.length - 1] += ` ${t}`
      continue
    }
    viderListe()
    if (paragraphe.length === 0 && estTitre(ligne)) {
      // Titre seulement s'il est seul dans son bloc (ligne suivante vide
      // ou nouveau titre) : sinon c'est le début d'un paragraphe.
      const suivante = lignes[i + 1]?.trim() ?? ''
      if (!suivante || estTitre(suivante) || TITRE_MD.test(suivante)) {
        blocs.push({ genre: 'titre', texte: t })
        continue
      }
    }
    paragraphe.push(t)
  }
  toutVider()
  return blocs
}

// Recherche simple par nom (sans tenir compte des accents ni de la casse).
export function filtrerLicences(licences: LicenceOutil[], recherche: string): LicenceOutil[] {
  const q = recherche
    .trim()
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
  if (!q) return licences
  return licences.filter((l) =>
    l.nom
      .toLowerCase()
      .normalize('NFD')
      .replace(/[̀-ͯ]/g, '')
      .includes(q),
  )
}

// Licence GPL : le lien vers le code source doit rester visible.
export function estGPL(licence: LicenceOutil): boolean {
  return /gpl/i.test(licence.licence)
}

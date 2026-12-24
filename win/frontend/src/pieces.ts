// Lot 10 : pièces jointes réellement envoyées à l'agent. Un fichier joint
// (glissé-déposé, choisi, capture du presse-papiers) part sous forme de
// CHEMIN dans le message ; un texte copié part en bloc délimité. Avant ce
// lot, les fichiers choisis n'étaient que des étiquettes non transmises.

export interface Fichier {
  nom: string
  taille: number
  chemin?: string
  dossier?: boolean
}

export interface Collage {
  texte: string
  tronque: boolean
}

// Consignes du bouton « Analyser le presse-papiers ».
export const CONSIGNES_PRESSE_PAPIERS: Array<{ id: string; libelle: string; texte: string }> = [
  { id: 'erreur', libelle: 'Expliquer cette erreur', texte: 'Explique cette erreur et dis-moi comment la corriger.' },
  { id: 'resumer', libelle: 'Résumer', texte: 'Résume ceci en français simple.' },
  { id: 'traduire', libelle: 'Traduire en français', texte: 'Traduis ceci en français.' },
  { id: 'coller', libelle: 'Joindre sans consigne', texte: '' },
]

export function composerMessage(texte: string, collage: Collage | null, fichiers: Fichier[]): string {
  let message = texte.trim()
  if (collage && collage.texte.trim()) {
    const note = collage.tronque ? ' (coupé à 50 000 caractères)' : ''
    message += `\n\n--- texte copié${note} ---\n${collage.texte.replace(/\s+$/, '')}\n--- fin du texte copié ---`
  }
  const joints = fichiers.filter((f) => f.chemin)
  if (joints.length > 0) {
    const lignes = joints.map((f) => `- "${f.chemin}"${f.dossier ? ' (dossier)' : ''}`).join('\n')
    message +=
      "\n\n[Fichiers joints par l'utilisateur — ouvre-les et lis-les avant de répondre ; " +
      `si un fichier est illisible, dis-le au lieu d’inventer :\n${lignes}]`
  }
  return message
}

// ajouterFichiers : sans doublon de chemin.
export function ajouterFichiers(existants: Fichier[], nouveaux: Fichier[]): Fichier[] {
  const vus = new Set(existants.map((f) => f.chemin).filter(Boolean))
  const resultat = [...existants]
  for (const f of nouveaux) {
    if (f.chemin && vus.has(f.chemin)) continue
    if (f.chemin) vus.add(f.chemin)
    resultat.push(f)
  }
  return resultat
}

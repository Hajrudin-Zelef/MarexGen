// Lot 19-2 : outils externes (page Paramètres > Outils + carte
// « outil manquant » de SAM). Mêmes ids, noms et usages que
// src/outils.py et win/outils — une seule liste côté front, l'état
// réel vient du binding Go OutilsEtat.

export interface OutilInfo {
  id: string
  nom: string
  usage: string
}

export const OUTILS: OutilInfo[] = [
  { id: 'hex', nom: 'Hex', usage: 'écrire ce que tu dis au micro' },
  { id: 'browse', nom: 'Browse', usage: 'agir dans ton navigateur' },
  { id: 'vlc', nom: 'VLC', usage: 'lire les vidéos et la musique' },
  { id: 'filee', nom: 'Filee', usage: 'convertir les fichiers' },
  { id: 'ffmpeg', nom: 'ffmpeg', usage: 'convertir les vidéos et le son' },
  { id: 'mpc-hc', nom: 'MPC-HC', usage: 'lire les vidéos' },
  { id: 'wordcraft', nom: 'Wordcraft', usage: 'écrire des documents' },
  { id: 'gridcraft', nom: 'Gridcraft', usage: 'faire des tableaux' },
  { id: 'pdfcraft', nom: 'Pdfcraft', usage: 'travailler les PDF' },
]

// État d'un outil rendu par le binding Go (miroir de win/outils).
export interface OutilEtat extends OutilInfo {
  pret: boolean
  etat: string // « Prêt » ou « Manque »
  chemin?: string
}

// Carte de SAM : :::carte {"type":"outil-manquant","outil":"<id>"} :::
// ou {"type":"recherche-sans-cle"}. Id inconnu = pas une carte (le
// texte reste affiché tel quel, jamais un bouton inventé).
export type CarteAide =
  | { genre: 'outil-manquant'; outil: OutilInfo }
  | { genre: 'recherche-sans-cle' }

export function carteAideDe(source: string): CarteAide | null {
  try {
    const d: unknown = JSON.parse(source)
    if (!d || typeof d !== 'object' || Array.isArray(d)) return null
    const type = (d as { type?: unknown }).type
    if (type === 'recherche-sans-cle') return { genre: 'recherche-sans-cle' }
    if (type !== 'outil-manquant') return null
    const id = (d as { outil?: unknown }).outil
    const outil = OUTILS.find((o) => o.id === id)
    return outil ? { genre: 'outil-manquant', outil } : null
  } catch {
    return null
  }
}

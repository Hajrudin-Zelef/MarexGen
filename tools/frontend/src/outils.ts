// Types et logique pure de l'écran des outils (testée sans fenêtre).
// Les états portent les mêmes noms que côté Go (internal/outils).

export type EtatOutil =
  | 'non-installe'
  | 'installation'
  | 'pret'
  | 'probleme'
  | 'a-relier'
  | 'deja-sur-pc'
  | 'copie'

export interface VueOutil {
  id: string
  nom: string
  usage: string
  version: string
  place: number
  coche: boolean
  remarque: string
  etat: EtatOutil
  raison: string
  chemin: string
  dossier: string
  supprimable: boolean
}

export interface Resultat {
  id: string
  ok: boolean
  etat: string
  message: string
}

export interface LicenceOutil {
  nom: string
  version: string
  texte: string
}

// Libellé simple de chaque état, sans mot technique.
export function libelleEtat(vue: VueOutil): string {
  switch (vue.etat) {
    case 'pret':
      return 'Prêt'
    case 'installation':
      return 'Installation…'
    case 'probleme':
      return 'Problème'
    case 'a-relier':
      return 'À relier'
    case 'deja-sur-pc':
      return 'Déjà sur ce PC'
    case 'copie':
      return 'Prêt (ta copie)'
    default:
      return 'Non installé'
  }
}

export function estPret(vue: VueOutil): boolean {
  return vue.etat === 'pret' || vue.etat === 'copie' || vue.etat === 'deja-sur-pc'
}

// Place sur le disque, en mots simples : « environ 80 Mo ».
export function placeLisible(octets: number): string {
  if (octets >= 1_000_000_000) {
    return `environ ${(octets / 1_000_000_000).toFixed(1).replace('.', ',')} Go`
  }
  return `environ ${Math.max(1, Math.round(octets / 1_000_000))} Mo`
}

// Outils que « Tout installer » doit encore installer : cochés, pas déjà là.
export function aInstaller(vues: VueOutil[]): VueOutil[] {
  return vues.filter((v) => v.coche && !estPret(v) && v.etat !== 'a-relier')
}

// Installe un par un ; l'échec d'un outil n'arrête pas les autres.
export async function toutInstaller(
  vues: VueOutil[],
  installer: (id: string) => Promise<Resultat>,
  surResultat: (resultat: Resultat) => void,
): Promise<Resultat[]> {
  const resultats: Resultat[] = []
  for (const vue of aInstaller(vues)) {
    let resultat: Resultat
    try {
      resultat = await installer(vue.id)
    } catch {
      resultat = {
        id: vue.id,
        ok: false,
        etat: 'probleme',
        message: `L'installation de ${vue.nom} s'est arrêtée. Réessaie quand tu veux.`,
      }
    }
    resultats.push(resultat)
    surResultat(resultat)
  }
  return resultats
}

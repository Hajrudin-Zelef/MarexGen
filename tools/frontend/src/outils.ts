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
  id: string
  nom: string
  version: string
  editeur: string
  licence: string
  enClair: string
  source: string
  texte: string
}

// Étape d'installation envoyée par le Go avec le pourcentage réel.
// pourcent vaut -1 quand il est inconnu : la barre ondule, sans chiffre.
export type Etape = 'verification' | 'installation' | 'controle' | 'pret' | ''

export interface Progression {
  id: string
  pourcent: number
  etape: Etape
}

// Une installation ratée ne laisse rien sur le disque : le Go rend donc
// « non installé ». L'écran garde la raison et la montre comme un problème
// (carte, robot) jusqu'à un nouvel essai.
export function avecEchecs(vues: VueOutil[], echecs: Record<string, string>): VueOutil[] {
  return vues.map((v) => {
    const raison = echecs[v.id]
    if (!raison || estPret(v) || v.etat === 'a-relier') return v
    return { ...v, etat: 'probleme', raison }
  })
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

// Ligne de détails d'une carte. « Déjà sur ce PC » : ni version ni taille,
// ce seraient celles du paquet, pas celles de l'outil présent. Une version
// vide ou une place à 0 (envoyées telles quelles par le Go dans ce cas)
// ne s'affichent pas non plus.
export function detailsCarte(vue: VueOutil): string {
  if (vue.etat === 'deja-sur-pc') return ''
  const morceaux: string[] = []
  if (vue.version) morceaux.push(`Version ${vue.version}`)
  if (vue.place > 0) morceaux.push(`${placeLisible(vue.place)} sur ton disque`)
  return morceaux.join(' · ')
}

// La remarque de Browse (« il reste à le relier ») disparaît dès qu'il est
// relié, et ne revient pas.
export function remarqueVisible(vue: VueOutil): string {
  if (vue.id === 'browse' && estPret(vue)) return ''
  return vue.remarque
}

// Même règle pour le message laissé sur la carte de Browse.
export function messageVisible(vue: VueOutil, message?: string): string {
  if (!message) return ''
  if (vue.id === 'browse' && estPret(vue)) return ''
  return message
}

export interface GroupeOutils {
  titre: string
  vues: VueOutil[]
}

// Deux groupes plutôt qu'un « dans Tout installer » répété sur chaque carte.
export function groupesOutils(vues: VueOutil[]): GroupeOutils[] {
  return [
    { titre: 'Conseillés', vues: vues.filter((v) => v.coche) },
    { titre: 'Au choix', vues: vues.filter((v) => !v.coche) },
  ].filter((g) => g.vues.length > 0)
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

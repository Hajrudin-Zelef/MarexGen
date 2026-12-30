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
  // Lot 19-4 : paquet collé au fichier, mise à jour seule (Hex,
  // Browse), origine et version installée, version publiée du
  // manifeste signé et mise à jour proposée. Optionnels : les
  // anciennes fixtures de test n'en ont pas, le Go les envoie toujours.
  paquetPresent?: boolean
  autoMaj?: boolean
  origine?: string
  versionInstallee?: string
  distantVersion?: string
  distantTaille?: number
  majVersion?: string
  majTaille?: number
}

export interface Resultat {
  id: string
  ok: boolean
  etat: string
  message: string
  // Lot 19-4, état « a-confirmer » : version et taille signées à
  // montrer avant le téléchargement.
  version?: string
  taille?: number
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
export type Etape = 'telechargement' | 'verification' | 'installation' | 'controle' | 'pret' | ''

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

// --- Lot 19-4 : téléchargement et mises à jour ---

// Taille d'un téléchargement, en mots simples : « 147 Mo ».
export function tailleTelechargement(octets: number): string {
  if (octets >= 1_000_000_000) {
    return `${(octets / 1_000_000_000).toFixed(1).replace('.', ',')} Go`
  }
  return `${Math.max(1, Math.round(octets / 1_000_000))} Mo`
}

// Ce que la carte propose comme action principale. Hex et Browse se
// mettent à jour seuls : jamais « mettre-a-jour » pour eux, même si
// une version plus récente est publiée. « Déjà sur ce PC » et « ta
// copie » : jamais touchés, aucune action d'installation.
export type ActionCarte = 'installer' | 'telecharger' | 'mettre-a-jour' | 'relier' | null

export function actionCarte(vue: VueOutil): ActionCarte {
  if (vue.etat === 'a-relier') return 'relier'
  if (vue.etat === 'pret') {
    if (!vue.autoMaj && vue.majVersion) return 'mettre-a-jour'
    return null
  }
  if (estPret(vue)) return null // deja-sur-pc, copie
  // Non installé ou en problème : paquet collé absent (version
  // légère) -> téléchargement ; sinon installation depuis le fichier.
  return vue.paquetPresent === false ? 'telecharger' : 'installer'
}

// Libellé du bouton de téléchargement, taille signée affichée avant
// le clic quand elle est connue : « Télécharger et installer (147 Mo) ».
export function libelleTelechargement(vue: VueOutil): string {
  if (vue.distantTaille && vue.distantTaille > 0) {
    return `Télécharger et installer (${tailleTelechargement(vue.distantTaille)})`
  }
  return 'Télécharger et installer'
}

// Ligne sous le nom : mise à jour prête, ou version à télécharger
// quand elle diffère de celle du catalogue embarqué.
export function ligneMaj(vue: VueOutil): string {
  const action = actionCarte(vue)
  if (action === 'mettre-a-jour' && vue.majVersion) {
    const taille = vue.majTaille ? ` (${tailleTelechargement(vue.majTaille)})` : ''
    return `Version ${vue.majVersion} prête à installer${taille}. Tes réglages sont gardés.`
  }
  if (action === 'telecharger' && vue.distantVersion && vue.distantVersion !== vue.version) {
    return `Version ${vue.distantVersion} à télécharger.`
  }
  return ''
}

// Hex et Browse installés par MarexGen-Tools : une ligne le dit,
// aucun bouton de mise à jour.
export function ligneAutoMaj(vue: VueOutil): string {
  if (vue.autoMaj && (vue.etat === 'pret' || vue.etat === 'a-relier')) {
    return `${vue.nom} se met à jour tout seul.`
  }
  return ''
}

// Outils que « Tout mettre à jour » doit mettre à jour.
export function aMettreAJour(vues: VueOutil[]): VueOutil[] {
  return vues.filter((v) => actionCarte(v) === 'mettre-a-jour')
}

// Lot 19-6 : applis choisies dans l'installateur. Le Go relit le
// fichier de choix ; faites est réel (choisies moins restantes).
export interface EtatChoix {
  present: boolean
  total: number
  faites: number
  restantes: string[]
}

export interface ResultatChoix {
  total: number
  faites: number
  restantes: string[]
  resultats: Resultat[]
  message: string
}

export const etatChoixVide: EtatChoix = {
  present: false,
  total: 0,
  faites: 0,
  restantes: [],
}

// Le bandeau, mêmes mots que la carte dans MarexGen.
export function titreChoix(etat: EtatChoix): string {
  return `J'installe tes applis : ${etat.faites} sur ${etat.total}`
}

// Démarrage automatique : licence valable seulement, applis en
// attente, un seul passage par ouverture de la fenêtre — après un
// échec (pas d'internet), la reprise passe par le bouton, pas par
// une boucle.
export function doitLancerChoix(
  licenceValable: boolean,
  etat: EtatChoix,
  dejaTente: boolean,
  enCours: boolean,
): boolean {
  return (
    licenceValable &&
    etat.present &&
    etat.restantes.length > 0 &&
    !dejaTente &&
    !enCours
  )
}

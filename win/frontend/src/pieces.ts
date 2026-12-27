// Lot 10 : pièces jointes réellement envoyées à l'agent. Un fichier joint
// (glissé-déposé, choisi, capture du presse-papiers) part sous forme de
// CHEMIN dans le message ; un texte copié part en bloc délimité. Avant ce
// lot, les fichiers choisis n'étaient que des étiquettes non transmises.

export interface Fichier {
  id?: string
  nom: string
  taille: number
  chemin?: string
  dossier?: boolean
  executable?: boolean
  erreur?: string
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

// ── Lot 14j-1 : types de fichiers, images, bloc joint exact ─────────────────
export const EXT_IMAGES = new Set(['png', 'jpg', 'jpeg', 'webp', 'gif', 'bmp'])

const EXT_EXECUTABLES = new Set([
  'exe', 'msi', 'bat', 'cmd', 'ps1', 'vbs', 'js', 'lnk', 'scr', 'reg', 'com', 'cpl',
  'hta', 'jar', 'msp', 'pif', 'vbe', 'jse', 'ws', 'wsf', 'wsh', 'msc', 'chm', 'url',
  'scf', 'inf', 'appref-ms', 'application', 'msix', 'appx', 'psm1',
])

export function extensionDe(nom: string): string {
  const n = nom.trim().replace(/[. ]+$/, '').toLowerCase()
  const i = n.lastIndexOf('.')
  if (i < 0 || i === n.length - 1) return ''
  return n.slice(i + 1).replace(/[. ]+$/, '').trim()
}

export function estImage(nom: string): boolean {
  return EXT_IMAGES.has(extensionDe(nom))
}

export function estExecutable(nom: string): boolean {
  return EXT_EXECUTABLES.has(extensionDe(nom))
}

export function typeFichier(nom: string): string {
  const e = extensionDe(nom)
  if (EXT_IMAGES.has(e)) return 'IMG'
  if (e === 'pdf') return 'PDF'
  if (e === 'doc' || e === 'docx' || e === 'odt' || e === 'rtf') return 'DOC'
  if (e === 'xls' || e === 'xlsx' || e === 'ods') return 'XLS'
  if (e === 'ppt' || e === 'pptx') return 'PPT'
  if (e === 'zip' || e === 'rar' || e === '7z' || e === 'tar' || e === 'gz') return 'ZIP'
  if (['txt', 'md', 'markdown', 'log', 'csv', 'tsv'].includes(e)) return e === 'csv' || e === 'tsv' ? 'CSV' : 'TXT'
  if (e) return 'CODE'
  return 'FICHIER'
}

export function urlFichier(id: string): string {
  return `/fichier/${encodeURIComponent(id)}`
}

export const MARQUEUR_JOINTS =
  "\n\n[Fichiers joints par l'utilisateur — ouvre-les et lis-les avant de répondre ; " +
  "si un fichier est illisible, dis-le au lieu d’inventer :\n"

export interface BlocFichiers {
  texte: string
  fichiers: Fichier[]
}

export function nomDeChemin(chemin: string): string {
  const morceaux = chemin.split(/[\\/]/)
  return morceaux[morceaux.length - 1] || chemin
}

// Reconnaît uniquement le bloc technique exact produit par composerMessage, en
// fin de message. Tout autre texte ressemblant est laissé tel quel (null).
export function extraireBlocFichiers(contenu: string): BlocFichiers | null {
  // Fichiers envoyés sans texte : le pont retire les deux retours à la ligne du
  // début, le bloc ouvre alors le message.
  const trouve = contenu.lastIndexOf(MARQUEUR_JOINTS)
  const seul = trouve < 0 && contenu.startsWith(MARQUEUR_JOINTS.trimStart())
  if (trouve < 0 && !seul) return null
  const idx = seul ? 0 : trouve
  const reste = contenu.slice(idx + (seul ? MARQUEUR_JOINTS.trimStart() : MARQUEUR_JOINTS).length)
  if (!reste.endsWith(']')) return null
  const corps = reste.slice(0, -1)
  if (!corps) return null
  const lignes = corps.split('\n')
  const fichiers: Fichier[] = []
  for (const ligne of lignes) {
    const m = /^- "(.*)"( \(dossier\))?$/.exec(ligne)
    if (!m || !m[1]) return null
    const chemin = m[1]
    fichiers.push({
      nom: nomDeChemin(chemin),
      taille: 0,
      chemin,
      dossier: Boolean(m[2]),
    })
  }
  return { texte: contenu.slice(0, idx), fichiers }
}


// ── Lot 14j-2 : cartes « fichier » de SAM ────────────────────────────────────
export interface CarteFichierInfo {
  chemin: string
  nom: string
  lire: boolean
}

// Répare le SEUL champ chemin d'une carte {"type":"fichier",...} : les barres
// obliques inverses de Windows rendent souvent le JSON invalide. Ne touche
// jamais au reste du texte ; renvoie null si ce n'est pas une carte fichier.
export function carteFichierDe(source: string): CarteFichierInfo | null {
  let parse: Record<string, unknown> | null = null
  try {
    const d: unknown = JSON.parse(source)
    if (d && typeof d === 'object' && !Array.isArray(d)) parse = d as Record<string, unknown>
  } catch {
    parse = null
  }
  const typeFichier = parse?.type === 'fichier' || /"type"\s*:\s*"fichier"/.test(source)
  if (!typeFichier) return null
  const m = /"chemin"\s*:\s*"([^"]*)"/.exec(source)
  let chemin = ''
  if (m) chemin = (m[1] ?? '').replace(/\\\\/g, '\\')
  else if (typeof parse?.chemin === 'string') chemin = parse.chemin
  if (!chemin) return null
  const lire = parse?.lire === true || /"lire"\s*:\s*true\b/.test(source)
  return { chemin, nom: nomDeChemin(chemin), lire }
}

// Pendant l'écriture : le JSON peut être encore incomplet ; on extrait quand
// même le nom du fichier en attente si le type fichier est déjà annoncé.
export function carteFichierEnAttente(source: string): CarteFichierInfo | null {
  const complete = carteFichierDe(source)
  if (complete) return complete
  if (!/"type"\s*:\s*"fichier"/.test(source)) return null
  const m = /"chemin"\s*:\s*"([^"\n]*)/.exec(source)
  if (!m || !m[1]) return null
  const chemin = m[1].replace(/\\\\/g, '\\')
  return { chemin, nom: nomDeChemin(chemin), lire: false }
}

// ── Lot 18-1 : carte « document » de SAM ────────────────────────────────────
export interface CarteDocumentInfo {
  titre: string
  pdf: string
  word: string
  excel: string
  dossier: string
}

function champCarte(source: string, cle: string): string {
  const m = new RegExp(`"${cle}"\\s*:\\s*"([^"]*)"`).exec(source)
  return m ? (m[1] ?? '').replace(/\\\\/g, '\\') : ''
}

// Carte {"type":"document","titre":…,"pdf":…,"word":…,"dossier":…} :
// boutons Lire, Word, PDF, Ouvrir le dossier. Aucun envoi.
export function carteDocumentDe(source: string): CarteDocumentInfo | null {
  if (!/"type"\s*:\s*"document"/.test(source)) return null
  const pdf = champCarte(source, 'pdf')
  const word = champCarte(source, 'word')
  const excel = champCarte(source, 'excel')
  if (!pdf && !word && !excel) return null
  return {
    titre: champCarte(source, 'titre') || 'Document',
    pdf,
    word,
    excel,
    dossier: champCarte(source, 'dossier'),
  }
}

// Chemins des cartes fichier et document d'une réponse assistant
// (10 au plus, dédoublonnés).
export function extraireCartesFichier(contenu: string): string[] {
  const chemins: string[] = []
  const re = /:::carte\s+([\s\S]*?)\s*:::/g
  let m: RegExpExecArray | null
  while ((m = re.exec(contenu)) !== null) {
    const document = carteDocumentDe(m[1] ?? '')
    const modifie = carteFichierModifieDe(m[1] ?? '')
    const trouves = document
      ? [document.pdf, document.word, document.excel].filter(Boolean)
      : modifie
        ? [modifie.chemin]
        : [carteFichierDe(m[1] ?? '')?.chemin ?? ''].filter(Boolean)
    for (const chemin of trouves) {
      if (chemins.includes(chemin)) continue
      chemins.push(chemin)
      if (chemins.length >= 10) return chemins
    }
  }
  return chemins
}

// ── Lot 18-3 A : cartes modification de fichier ─────────────────────────────
export interface CarteModifierFichierInfo {
  proposition: string
  hash: string
  nom: string
  total: number
  remplacerOriginal: boolean
  changements: Array<{ avant: string; apres: string }>
  note: string
  // Lot 18-3 B : modification directe du fichier ouvert, et choix copie
  // proposé à côté quand le réglage est « Me demander ».
  visible: boolean
  choixCopie: { proposition: string; hash: string } | null
}

// Carte {"type":"modifier-fichier",…} : avant/après, Modifier / Annuler.
// Proposition et hash sont contrôlés strictement (preuve d'accord).
export function carteModifierFichierDe(source: string): CarteModifierFichierInfo | null {
  let parse: Record<string, unknown> | null = null
  try {
    const d: unknown = JSON.parse(source)
    if (d && typeof d === 'object' && !Array.isArray(d)) parse = d as Record<string, unknown>
  } catch {
    parse = null
  }
  if (!parse || parse.type !== 'modifier-fichier') return null
  const proposition = typeof parse.proposition === 'string' ? parse.proposition : ''
  const hash = typeof parse.hash === 'string' ? parse.hash : ''
  // L'empreinte vient de l'appli (OfficeProposition) : dans le texte de SAM,
  // elle est absente, ou masquée comme un secret.
  if (!/^[0-9a-f]{16}$/.test(proposition)) return null
  const changementsBruts = Array.isArray(parse.changements) ? parse.changements : []
  const changements = changementsBruts
    .filter((c): c is Record<string, unknown> => !!c && typeof c === 'object')
    .slice(0, 20)
    .map((c) => ({
      avant: typeof c.avant === 'string' ? c.avant : '',
      apres: typeof c.apres === 'string' ? c.apres : '',
    }))
  const choixBrut =
    parse.choix_copie && typeof parse.choix_copie === 'object'
      ? (parse.choix_copie as Record<string, unknown>)
      : null
  const choixProposition =
    choixBrut && typeof choixBrut.proposition === 'string'
      ? choixBrut.proposition
      : ''
  const choixHash =
    choixBrut && typeof choixBrut.hash === 'string' ? choixBrut.hash : ''
  return {
    proposition,
    hash: /^[0-9a-f]{64}$/.test(hash) ? hash : '',
    nom: typeof parse.nom === 'string' ? parse.nom : 'ce fichier',
    total: typeof parse.total === 'number' ? parse.total : changements.length,
    remplacerOriginal: parse.remplacer_original === true,
    changements,
    note: typeof parse.note === 'string' ? parse.note : '',
    visible: parse.visible === true,
    choixCopie:
      /^[0-9a-f]{16}$/.test(choixProposition) &&
      /^[0-9a-f]{64}$/.test(choixHash)
        ? { proposition: choixProposition, hash: choixHash }
        : null,
  }
}

// Lot 18-3 B : carte de fin du mode Visible. Enregistrer / Annuler sont
// des clics de l'utilisateur, jamais un geste de SAM.
export interface CarteFichierVisibleModifieInfo {
  proposition: string
  nom: string
  phrase: string
  faits: number
  total: number
}

export function carteFichierVisibleModifieDe(
  source: string,
): CarteFichierVisibleModifieInfo | null {
  let parse: Record<string, unknown> | null = null
  try {
    const d: unknown = JSON.parse(source)
    if (d && typeof d === 'object' && !Array.isArray(d))
      parse = d as Record<string, unknown>
  } catch {
    parse = null
  }
  if (!parse || parse.type !== 'fichier-visible-modifie') return null
  const proposition =
    typeof parse.proposition === 'string' ? parse.proposition : ''
  if (!/^[0-9a-f]{16}$/.test(proposition)) return null
  return {
    proposition,
    nom: typeof parse.nom === 'string' ? parse.nom : 'ce fichier',
    phrase: typeof parse.phrase === 'string' ? parse.phrase : '',
    faits: typeof parse.faits === 'number' ? parse.faits : 0,
    total: typeof parse.total === 'number' ? parse.total : 0,
  }
}

// Lot 18-3 B : « Montre-moi » sur un fichier fermé : bouton Ouvrir.
export interface CarteOuvrirFichierInfo {
  chemin: string
  nom: string
  phrase: string
}

export function carteOuvrirFichierDe(
  source: string,
): CarteOuvrirFichierInfo | null {
  if (!/"type"\s*:\s*"ouvrir-fichier"/.test(source)) return null
  const chemin = champCarte(source, 'chemin')
  if (!chemin) return null
  return {
    chemin,
    nom: champCarte(source, 'nom') || nomDeChemin(chemin),
    phrase: champCarte(source, 'phrase'),
  }
}

export interface CarteFichierModifieInfo {
  chemin: string
  nom: string
  phrase: string
}

// Carte {"type":"fichier-modifie","chemin":…,"phrase":…} : Lire, Ouvrir,
// Ouvrir le dossier.
export function carteFichierModifieDe(source: string): CarteFichierModifieInfo | null {
  if (!/"type"\s*:\s*"fichier-modifie"/.test(source)) return null
  const chemin = champCarte(source, 'chemin')
  if (!chemin) return null
  return { chemin, nom: nomDeChemin(chemin), phrase: champCarte(source, 'phrase') }
}

// ── Lot 14k : carte YouTube ─────────────────────────────────────────────────
export interface CarteYoutubeInfo {
  id: string
  titre: string
  lire: boolean
}

const RE_ID_YOUTUBE = /^[A-Za-z0-9_-]{11}$/

export function estCarteYoutube(source: string): boolean {
  return /"type"\s*:\s*"youtube"/.test(source)
}

// Carte {"type":"youtube","id":"…","titre":"…","lire":true}. id contrôlé
// strictement (11 caractères) ; sinon null : carte ignorée, jamais d'adresse
// libre ni d'iframe.
export function carteYoutubeDe(source: string): CarteYoutubeInfo | null {
  let parse: Record<string, unknown> | null = null
  try {
    const d: unknown = JSON.parse(source)
    if (d && typeof d === 'object' && !Array.isArray(d)) parse = d as Record<string, unknown>
  } catch {
    parse = null
  }
  if (parse?.type !== 'youtube' && !estCarteYoutube(source)) return null
  let id = ''
  if (typeof parse?.id === 'string') id = parse.id
  else {
    const m = /"id"\s*:\s*"([^"]*)"/.exec(source)
    if (m) id = m[1] ?? ''
  }
  if (!RE_ID_YOUTUBE.test(id)) return null
  let titre = typeof parse?.titre === 'string' ? parse.titre : ''
  if (!titre) {
    const m = /"titre"\s*:\s*"([^"]*)"/.exec(source)
    if (m) titre = m[1] ?? ''
  }
  const lire = parse?.lire === true || /"lire"\s*:\s*true\b/.test(source)
  return { id, titre, lire }
}

// ── Lot 14l : carte voix (invisible, déclenche la lecture) ─────────────────
export function estCarteVoix(source: string): boolean {
  let parse: Record<string, unknown> | null = null
  try {
    const d: unknown = JSON.parse(source)
    if (d && typeof d === 'object' && !Array.isArray(d)) parse = d as Record<string, unknown>
  } catch {
    parse = null
  }
  return parse?.type === 'voix' || /"type"\s*:\s*"voix"/.test(source)
}

// Lot 18-1 B : éditeur de modèles A4 — l'écran seulement, le moteur
// reste src/documents.py. Toute la place du volet : modèles à gauche,
// page A4 à l'échelle au centre (cadre isolé sans script ni réseau,
// couche de clic/glissement au-dessus avec les repères data-bloc),
// réglages du bloc ou de la page à droite (repliable en petite fenêtre).
// Rien n'est appliqué avant « Valider » ; un brouillon est gardé.
//
// Contrat backend (src/documents.py, commandes modeles-*, réservées
// à l'appli) : un « candidat » complet { version, theme, logo,
// types: { <type>: { utilise, modeles: [{ id, nom, blocs, theme?,
// logo? }] } } }. Rien n'est appliqué avant modeles-valider ; les
// transformations (dupliquer/renommer/utiliser/rétablir/supprimer)
// agissent sur le candidat fourni et rendent le nouveau candidat.
//   modeles-lire {} -> { candidat, applique, brouillon: { candidat,
//     maj_le }|null, types: [{ type, nom }], originaux, limites,
//     avertissements }
//   modeles-apercu { type, id, candidat } -> { html, blocs:
//     [{ id, genre, titre, visible, cache }], avertissements }
//     (exemple inventé, jamais de signature/cachet, data-bloc +
//     data-cache dans le HTML ; positions mesurées dans le cadre)
//   modeles-essai { type, id, candidat } -> Word + PDF d'exemple
//   modeles-valider { candidat } / modeles-brouillon-ecrire
//     { candidat } / modeles-brouillon-abandonner {}
//   modeles-dupliquer|renommer|utiliser|retablir|supprimer
//     { type, id, nom?, candidat } -> { candidat, avertissements }
//   Bindings Wails à sélecteur Windows (aucun chemin du frontend) :
//   DocumentsChoisirLogoModele() -> { logo: { fichier, … } }
//   DocumentsExporterModeles() -> { exporte, nom } (état appliqué)
//   DocumentsImporterModeles() -> état éditeur (après Oui/Non à
//     l'écran, Non par défaut)
// logo = { fichier, taille_mm, position } ; theme/logo sur un modèle
// nommé = « seulement ce modèle », sinon le global s'applique.
// L'écran tient le candidat complet et n'édite qu'un modèle à la fois
// (extraction/injection ci-dessous). Lectures tolérantes aux champs
// manquants pour absorber les écarts.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { app } from '../../wails'
import type { Fichier } from '../../pieces'
import {
  alertesLisibilite,
  blocFixe,
  bornesInsertion,
  choisirCompactage,
  deplacerBloc,
  deplacerBlocPas,
  estContrat,
  nouvelIdArticle,
  nouvelIdBloc,
  numeroArticle,
  renommerCaseSignature,
  renvoisCasses,
  POLICES_EDITEUR,
  THEME_DEFAUT_EDITEUR,
  totauxCaches,
  type BlocModele,
  type CandidatModele,
  type ChampBloc,
  type LogoModele,
  type ThemeModele,
} from '../../documents'
import { QuestionSuppression } from '../Listes'
import { Question } from './TableurPanneaux'
import './editeur-modeles.css'

export const LARGEUR_A4_PX = 794 // 210 mm à 96 dpi
export const HAUTEUR_A4_PX = 1123 // 297 mm
const MAX_MODELES_PAR_TYPE = 10
const MAX_HISTORIQUE = 50

interface ModeleListe {
  id: string
  nom: string
  utilise: boolean
  original: boolean
}
interface TypeListe {
  type: string
  nom: string
  modeles: ModeleListe[]
}
interface Rect {
  gauche: number
  haut: number
  largeur: number
  hauteur: number
}

// Lot 18-6 : + contrats, devis de contrat, planning, relevé, fiche technique.
const TYPES_CONNUS: Array<[string, string]> = [
  ['devis', 'Devis'],
  ['intervention', "Fiche d'intervention"],
  ['rapport', 'Rapport hebdomadaire'],
  ['reunion', 'Compte rendu de réunion'],
  ['visite', 'Rapport de visite'],
  ['contrat_maintenance', 'Contrat de maintenance'],
  ['contrat_location', 'Contrat de location'],
  ['devis_contrat', 'Devis de contrat'],
  ['planning', 'Planning annuel'],
  ['releve', 'Relevé de compteur'],
  ['fiche_technique', 'Fiche technique'],
]

const GENRES_AJOUTABLES: Array<[string, string]> = [
  ['article', 'Article du contrat'],
  ['texte', 'Texte'],
  ['encadre', 'Encadré'],
  ['liste', 'Liste'],
  ['cases', 'Cases à cocher'],
  ['informations', 'Informations'],
]
const NOMS_GENRES: Record<string, string> = {
  entete: 'En-tête', titre: 'Titre', informations: 'Informations',
  encadre: 'Encadré', texte: 'Texte', liste: 'Liste', cases: 'Cases à cocher',
  tableau: 'Tableau', totaux: 'Totaux', montant_lettres: 'Montant en lettres',
  signatures: 'Signatures', pied: 'Pied de page',
  article: 'Article du contrat', annexe: 'Annexe',
  produits: 'Produits', options: 'Options', accessoires: 'Accessoires',
  sections: 'Sections',
}
const GENRES_NON_DUPLICABLES = ['entete', 'pied', 'totaux', 'montant_lettres', 'signatures', 'produits', 'options', 'accessoires', 'sections']

function texte(v: any, defaut = ''): string {
  return typeof v === 'string' && v ? v : defaut
}
function nombre(v: any, defaut: number): number {
  const n = Number(v)
  return Number.isFinite(n) ? n : defaut
}

// Lecture tolérante de modeles-lister.
export function analyserListeModeles(r: any): TypeListe[] {
  const noms = new Map<string, string>(
    (Array.isArray(r?.types) ? r.types : [])
      .filter((t: any) => t?.type)
      .map((t: any) => [String(t.type), texte(t.nom, String(t.type))]),
  )
  const carte =
    r?.candidat?.types ??
    r?.applique?.types ??
    (r?.types && !Array.isArray(r.types) ? r.types : null)
  if (carte && typeof carte === 'object') {
    return TYPES_CONNUS.map(([type, nomDefaut]) => {
      const entree = carte[type] ?? {}
      const modeles: ModeleListe[] = (
        Array.isArray(entree.modeles) ? entree.modeles : []
      ).map((m: any) => ({
        id: texte(m?.id, 'principal'),
        nom: texte(m?.nom, 'Modèle principal'),
        utilise: m?.id === entree.utilise,
        original: m?.id === 'principal',
      }))
      if (!modeles.length) {
        modeles.push({
          id: 'principal',
          nom: 'Modèle principal',
          utilise: true,
          original: true,
        })
      }
      if (!modeles.some((m) => m.utilise)) {
        ;(modeles[0] as ModeleListe).utilise = true
      }
      return { type, nom: noms.get(type) ?? nomDefaut, modeles }
    })
  }
  const bruts: any[] = Array.isArray(r?.types)
    ? r.types
    : TYPES_CONNUS.map(([type, nom]) => ({
        type,
        nom,
        modeles: Array.isArray(r?.modeles?.[type]) ? r.modeles[type] : [],
      }))
  return bruts.map((t) => {
    const modeles: ModeleListe[] = (Array.isArray(t?.modeles) ? t.modeles : [])
      .map((m: any, i: number) => ({
        id: texte(m?.id, i === 0 ? 'principal' : `modele-${i + 1}`),
        nom: texte(m?.nom, i === 0 ? 'Original' : `Modèle ${i + 1}`),
        utilise: Boolean(m?.utilise ?? m?.actif),
        original: Boolean(m?.original ?? (m?.id === 'principal' || i === 0)),
      }))
    if (!modeles.length) {
      modeles.push({ id: 'principal', nom: 'Modèle principal', utilise: true, original: true })
    }
    if (!modeles.some((m) => m.utilise)) (modeles[0] as ModeleListe).utilise = true
    return {
      type: texte(t?.type, 'devis'),
      nom: texte(t?.nom, texte(t?.type, 'Modèle')),
      modeles,
    }
  })
}

function analyserTheme(brut: any, base: ThemeModele): ThemeModele {
  const t = brut && typeof brut === 'object' ? brut : {}
  return {
    couleur_principale: texte(t.couleur_principale, base.couleur_principale),
    couleur_vive: texte(t.couleur_vive, base.couleur_vive),
    fond_encadre: texte(t.fond_encadre, base.fond_encadre),
    couleur_texte: texte(t.couleur_texte, base.couleur_texte),
    police: POLICES_EDITEUR.includes(t.police) ? t.police : base.police,
    taille: Math.min(12, Math.max(10, nombre(t.taille, base.taille))),
    marges: Math.min(25, Math.max(12, nombre(t.marges, base.marges))),
  }
}

function analyserLogo(brut: any): LogoModele {
  const l = brut && typeof brut === 'object' ? brut : {}
  const fichier = texte(l.fichier ?? l.nom)
  return {
    present: Boolean(l.present ?? fichier),
    nom: fichier || undefined,
    taille_mm: Math.min(80, Math.max(20, nombre(l.taille_mm, 52))),
    place: ['gauche', 'centre', 'droite'].includes(l.position ?? l.place)
      ? (l.position ?? l.place)
      : 'gauche',
  }
}

function analyserBlocs(brut: any): BlocModele[] {
  if (!Array.isArray(brut)) return []
  return brut
    .filter((b) => b && typeof b === 'object' && b.genre)
    .map((b, i) => ({
      id: texte(b.id, `bloc-${i + 1}`),
      genre: String(b.genre),
      titre: typeof b.titre === 'string' ? b.titre : undefined,
      visible: b.visible !== false,
      largeur: b.largeur === 'demi' ? 'demi' : 'pleine',
      alignement: ['gauche', 'centre', 'droite'].includes(b.alignement)
        ? b.alignement
        : 'gauche',
      source: typeof b.source === 'string' ? b.source : undefined,
      champs: Array.isArray(b.champs) ? b.champs : undefined,
      lignes_vierges:
        typeof b.lignes_vierges === 'number' ? b.lignes_vierges : undefined,
      options:
        b.options && typeof b.options === 'object' ? b.options : undefined,
    }))
}

// Modèle édité extrait du candidat complet (thème/logo effectifs :
// global + surcharge « seulement ce modèle »).
export function extraireCandidat(
  etat: any,
  type: string,
  id: string,
): CandidatModele | null {
  const entree = etat?.types?.[type]
  const modele =
    entree?.modeles?.find((m: any) => m.id === id) ?? entree?.modeles?.[0]
  // Type absent du candidat (nouveau type pas encore côté backend) :
  // modèle vide éditable, créé à l'injection, validé par le backend.
  if (!modele) {
    const themeGlobal = analyserTheme(etat?.theme, THEME_DEFAUT_EDITEUR)
    return {
      blocs: [],
      theme: themeGlobal,
      seulementCeModele: false,
      logo: analyserLogo(etat?.logo),
    }
  }
  const themeGlobal = analyserTheme(etat.theme, THEME_DEFAUT_EDITEUR)
  return {
    blocs: analyserBlocs(modele.blocs),
    theme: analyserTheme(modele.theme, themeGlobal),
    seulementCeModele: Boolean(modele.theme || modele.logo),
    logo: analyserLogo({ ...(etat.logo ?? {}), ...(modele.logo ?? {}) }),
  }
}

// Réinjecte le modèle édité dans une copie du candidat complet.
// Portée globale : theme/logo du candidat complet changent et la
// surcharge du modèle disparaît ; portée modèle : surcharge seule.
export function injecterCandidat(
  etat: any,
  type: string,
  id: string,
  interne: CandidatModele,
): any {
  const copie = JSON.parse(JSON.stringify(etat))
  copie.types = copie.types ?? {}
  copie.types[type] = copie.types[type] ?? { utilise: id, modeles: [] }
  copie.types[type].modeles = copie.types[type].modeles ?? []
  let modele = copie.types[type].modeles.find((m: any) => m.id === id)
  if (!modele) {
    modele = { id, nom: 'Modèle principal', blocs: [] }
    copie.types[type].modeles.push(modele)
    copie.types[type].utilise = copie.types[type].utilise ?? id
  }
  modele.blocs = interne.blocs
  const logo = {
    fichier: interne.logo.nom ?? '',
    taille_mm: interne.logo.taille_mm,
    position: interne.logo.place,
  }
  if (interne.seulementCeModele) {
    modele.theme = interne.theme
    modele.logo = logo
  } else {
    copie.theme = interne.theme
    copie.logo = logo
    delete modele.theme
    delete modele.logo
  }
  return copie
}

// La signature et le cachet ne sont jamais montrés dans l'éditeur :
// même si l'aperçu candidat les contenait, leurs images sont retirées.
export function retirerSignatureCachet(html: string): string {
  return html.replace(
    /<img\b[^>]*class="[^"]*(?:signature|cachet)[^"]*"[^>]*>/gi,
    '',
  )
}

// Couleurs/police/taille/marges appliquées en direct par-dessus
// l'aperçu candidat, le temps que le backend réponde (< 200 ms ressenti,
// aucun appel à chaque mouvement de souris).
function styleOptimiste(theme: ThemeModele): string {
  const sur = (v: string) => (/^#[0-9a-fA-F]{6}$/.test(v) ? v : '#1f2a30')
  return (
    '<style>@media screen{' +
    `body{padding:${theme.marges}mm!important;box-sizing:border-box;` +
    `font-family:"${theme.police}",Arial,sans-serif!important;` +
    `font-size:${theme.taille}pt!important;color:${sur(theme.couleur_texte)}!important}` +
    `h1.titre-doc,.entete-service,.signature-titre,.case{color:${sur(theme.couleur_principale)}!important}` +
    `.fond-encadre,.fond-bandeau,.logo-vide{background:${sur(theme.fond_encadre)}!important}` +
    `.bloc-table th,.bloc-table td{border-color:${sur(theme.couleur_vive)}!important}` +
    '.pied{border-top-color:' + sur(theme.couleur_vive) + '!important}' +
    '}</style>'
  )
}

const STYLES_COMPACTS = [
  '',
  '.bloc{margin-bottom:1.5mm!important}h1.titre-doc{margin-top:1mm!important}',
  '.bloc-table th,.bloc-table td:not(.sans-bordure){padding:.6mm 1.2mm!important}',
  'body{font-size:10pt!important}',
]

// Page d'exemple comme dans le PDF : resserrée si besoin, pied dans la
// marge du bas. Rend la hauteur à montrer (plus que l'A4 = deux pages).
function ajusterPage(doc: Document, theme: ThemeModele): number {
  const corps = doc.body
  if (!corps) return HAUTEUR_A4_PX
  doc.getElementById('em-ajustement')?.remove()
  const style = doc.createElement('style')
  style.id = 'em-ajustement'
  corps.appendChild(style)
  const hauteur = () => corps.getBoundingClientRect().height
  const horsPied = '[data-genre="pied"]{display:none!important}'
  const compact = (n: number) => STYLES_COMPACTS.slice(0, n + 1).join('')
  const niveau = choisirCompactage(
    (n) => {
      style.textContent = horsPied + compact(n)
      return hauteur()
    },
    HAUTEUR_A4_PX + 1,
    theme.taille > 10 ? 3 : 2,
  )
  if (niveau === null) {
    style.textContent = ''
    return Math.max(HAUTEUR_A4_PX, Math.ceil(hauteur()))
  }
  style.textContent =
    compact(niveau) +
    'body{position:relative;height:297mm;overflow:hidden}' +
    `[data-genre="pied"]{position:absolute;left:${theme.marges}mm;` +
    `right:${theme.marges}mm;bottom:3mm;margin:0!important}`
  return HAUTEUR_A4_PX
}

function rectDepuis(brut: any): Rect | null {
  if (!brut || typeof brut !== 'object') return null
  let gauche = nombre(brut.gauche ?? brut.x, NaN)
  let haut = nombre(brut.haut ?? brut.y, NaN)
  let largeur = nombre(brut.largeur, NaN)
  let hauteur = nombre(brut.hauteur, NaN)
  if ([gauche, haut, largeur, hauteur].some((n) => !Number.isFinite(n))) return null
  // Valeurs en mm plutôt qu'en fractions de page : conversion A4.
  if (largeur > 1.5 || hauteur > 1.5) {
    gauche /= 210
    largeur /= 210
    haut /= 297
    hauteur /= 297
  }
  return { gauche, haut, largeur, hauteur }
}

type QuestionEtat =
  | { genre: 'brouillon'; etat: any }
  | { genre: 'quitter'; suite: () => void }
  | { genre: 'retablir' }
  | { genre: 'supprimer' }
  | { genre: 'importer' }
  | null

interface Props {
  surFermer: () => void
  surLireDocument?: (f: Fichier) => void
}

interface Instantane {
  etat: any
  type: string
  id: string
}

export default function EditeurModeles({ surFermer, surLireDocument }: Props) {
  // Candidat complet tenu par l'écran ; rien n'est appliqué avant Valider.
  const [etat, setEtat] = useState<any>(null)
  const [appliqueJson, setAppliqueJson] = useState('')
  const [nomsTypes, setNomsTypes] = useState<any[]>([])
  const [originaux, setOriginaux] = useState<Record<string, BlocModele[]>>({})
  const [typeChoisi, setTypeChoisi] = useState('devis')
  const [modeleChoisi, setModeleChoisi] = useState('principal')
  const [passe, setPasse] = useState<Instantane[]>([])
  const [futur, setFutur] = useState<Instantane[]>([])
  const [blocChoisi, setBlocChoisi] = useState<string | null>(null)
  const [onglet, setOnglet] = useState<'bloc' | 'page'>('page')
  const [panneauReplie, setPanneauReplie] = useState(false)
  const [html, setHtml] = useState('')
  const [positions, setPositions] = useState<Record<string, Rect>>({})
  const [positionsChamps, setPositionsChamps] = useState<
    Record<string, Rect>
  >({})
  const [blocsCaches, setBlocsCaches] = useState<Set<string>>(new Set())
  const [message, setMessage] = useState('')
  const [avertissements, setAvertissements] = useState<string[]>([])
  const [occupe, setOccupe] = useState(false)
  const [question, setQuestion] = useState<QuestionEtat>(null)
  const [renommage, setRenommage] = useState<string | null>(null)
  const [genreAjout, setGenreAjout] = useState('texte')
  const [edition, setEdition] = useState<{
    blocId: string
    titre: string | null
    libelles: Array<{ cle: string; valeur: string }>
  } | null>(null)
  const [glissement, setGlissement] = useState<{
    id: string
    traitY: number
    indexInsertion: number
  } | null>(null)
  const [echelle, setEchelle] = useState(0.7)
  // Plus haute que l'A4 si l'exemple déborde : le bas reste réglable.
  const [hauteurPage, setHauteurPage] = useState(HAUTEUR_A4_PX)

  const zonePageRef = useRef<HTMLDivElement>(null)
  const iframeRef = useRef<HTMLIFrameElement>(null)
  const zonesRef = useRef(new Map<string, HTMLDivElement>())
  const demandeApercuRef = useRef(0)
  const erreurApercuRef = useRef('')
  const dernierPushRef = useRef(0)
  const etatRef = useRef<any>(null)
  etatRef.current = etat
  const selectionRef = useRef({ type: typeChoisi, id: modeleChoisi })
  selectionRef.current = { type: typeChoisi, id: modeleChoisi }

  const types = useMemo(
    () =>
      etat
        ? analyserListeModeles({ candidat: etat, types: nomsTypes })
        : [],
    [etat, nomsTypes],
  )
  const candidat = useMemo(
    () => (etat ? extraireCandidat(etat, typeChoisi, modeleChoisi) : null),
    [etat, typeChoisi, modeleChoisi],
  )
  const typeActuel = types.find((t) => t.type === typeChoisi)
  const modeleActuel = typeActuel?.modeles.find((m) => m.id === modeleChoisi)
  const modifie = Boolean(etat && JSON.stringify(etat) !== appliqueJson)
  const bloc = candidat?.blocs.find((b) => b.id === blocChoisi) ?? null
  const alertes = useMemo(
    () => (candidat ? alertesLisibilite(candidat.theme) : []),
    [candidat],
  )
  const alerteTotaux = candidat
    ? totauxCaches(typeChoisi, candidat.blocs)
    : false
  // Lot 18-5 A : renvois vers un article/annexe retiré, signalés.
  const renvois = useMemo(
    () => (candidat ? renvoisCasses(candidat.blocs) : []),
    [candidat],
  )
  // Champs re-ajoutables : ceux du modèle + ceux de l'original du type.
  const catalogue = useMemo(() => {
    const cat: Record<string, ChampBloc[]> = {}
    if (!candidat) return cat
    const originauxType = originaux[typeChoisi] ?? []
    for (const b of candidat.blocs) {
      const original = originauxType.find((o) => o.id === b.id)
      const champs: ChampBloc[] = [...(b.champs ?? [])]
      for (const c of original?.champs ?? []) {
        if (!champs.some((x) => x.cle === c.cle)) champs.push(c)
      }
      if (champs.length) cat[b.id] = champs
    }
    return cat
  }, [candidat, originaux, typeChoisi])

  // Blocs d'origine retirés : à remettre sans perdre les autres réglages.
  const blocsRetires = useMemo(
    () =>
      (originaux[typeChoisi] ?? []).filter(
        (o) => !candidat?.blocs.some((b) => b.id === o.id),
      ),
    [candidat, originaux, typeChoisi],
  )

  const outil = useCallback(
    (commande: string, donnees: Record<string, unknown>) =>
      app.DocumentsOutil(commande, donnees),
    [],
  )

  // ── chargement ──────────────────────────────────────────────────────────
  const chargerModele = useCallback((type: string, id: string) => {
    setTypeChoisi(type)
    setModeleChoisi(id)
    setBlocChoisi(null)
    setOnglet('page')
    setPositions({})
    setPositionsChamps({})
    setBlocsCaches(new Set())
  }, [])

  const appliquerReponseLire = useCallback(
    (r: any) => {
      const candidatComplet = r.candidat ?? r.applique
      if (!candidatComplet) return false
      setEtat(candidatComplet)
      setAppliqueJson(JSON.stringify(r.applique ?? candidatComplet))
      setNomsTypes(Array.isArray(r.types) ? r.types : [])
      const orig: Record<string, BlocModele[]> = {}
      for (const [type, blocs] of Object.entries(r.originaux ?? {})) {
        orig[type] = analyserBlocs(blocs)
      }
      setOriginaux(orig)
      setAvertissements(
        Array.isArray(r.avertissements) ? r.avertissements.map(String) : [],
      )
      const liste = analyserListeModeles({
        candidat: candidatComplet,
        types: r.types,
      })
      const premier = liste[0] as TypeListe
      const utilise =
        premier.modeles.find((m) => m.utilise) ?? premier.modeles[0]
      chargerModele(premier.type, (utilise as ModeleListe).id)
      const brouillon = r.brouillon?.candidat ?? r.brouillon
      if (
        brouillon &&
        JSON.stringify(brouillon) !==
          JSON.stringify(r.applique ?? candidatComplet)
      ) {
        setQuestion({ genre: 'brouillon', etat: brouillon })
      }
      return true
    },
    [chargerModele],
  )

  useEffect(() => {
    let vivant = true
    void (async () => {
      const r = await outil('modeles-lire', {})
      if (!vivant) return
      if (r.erreur) {
        setMessage(r.erreur)
        return
      }
      if (!appliquerReponseLire(r)) {
        setMessage('Modèles indisponibles.')
      }
    })()
    return () => {
      vivant = false
    }
    // Chargement initial seulement.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Échelle de la page selon la place disponible.
  useEffect(() => {
    const zone = zonePageRef.current
    if (!zone) return
    const mesurer = () =>
      setEchelle(
        Math.min(1, Math.max(0.3, (zone.clientWidth - 32) / LARGEUR_A4_PX)),
      )
    mesurer()
    if (typeof ResizeObserver === 'undefined') return
    const observateur = new ResizeObserver(mesurer)
    observateur.observe(zone)
    return () => observateur.disconnect()
  }, [candidat === null])

  // ── aperçu candidat (debounce, jamais à chaque souris) ─────────────────
  useEffect(() => {
    if (!etat) return
    const numero = ++demandeApercuRef.current
    const minuteur = setTimeout(() => {
      void outil('modeles-apercu', {
        type: typeChoisi,
        id: modeleChoisi,
        candidat: etat,
      }).then((r) => {
        if (demandeApercuRef.current !== numero) return
        if (r.erreur) {
          erreurApercuRef.current = r.erreur
          setMessage(r.erreur)
          return
        }
        const corrigee = erreurApercuRef.current
        if (corrigee) {
          erreurApercuRef.current = ''
          setMessage((m) => (m === corrigee ? '' : m))
        }
        if (typeof r.html === 'string') {
          setHtml(retirerSignatureCachet(r.html))
        }
        if (Array.isArray(r.blocs)) {
          setBlocsCaches(
            new Set(
              r.blocs.filter((b: any) => b.cache).map((b: any) => String(b.id)),
            ),
          )
        }
        if (Array.isArray(r.positions)) {
          const pos: Record<string, Rect> = {}
          const posChamps: Record<string, Rect> = {}
          for (const p of r.positions) {
            const rect = rectDepuis(p)
            if (rect && p.id) pos[String(p.id)] = rect
            for (const c of Array.isArray(p?.champs) ? p.champs : []) {
              const rc = rectDepuis(c)
              if (rc && p.id && c.cle) posChamps[`${p.id}:${c.cle}`] = rc
            }
          }
          if (Object.keys(pos).length) setPositions(pos)
          if (Object.keys(posChamps).length) setPositionsChamps(posChamps)
        }
      })
    }, 150)
    return () => clearTimeout(minuteur)
  }, [etat, typeChoisi, modeleChoisi, outil])

  // Brouillon gardé pendant l'édition (fermer l'appli ne perd rien).
  useEffect(() => {
    if (!etat || !modifie) return
    const minuteur = setTimeout(() => {
      void outil('modeles-brouillon-ecrire', { candidat: etat })
    }, 800)
    return () => clearTimeout(minuteur)
  }, [etat, modifie, outil])

  // Volet fermé juste après un changement : le brouillon part quand même.
  const modifieRef = useRef(false)
  modifieRef.current = modifie
  useEffect(
    () => () => {
      if (modifieRef.current && etatRef.current)
        void outil('modeles-brouillon-ecrire', { candidat: etatRef.current })
    },
    [outil],
  )

  // Positions mesurées dans le cadre (repères data-bloc / data-champ)
  // quand le backend ne les donne pas. Cadre sans script ni réseau.
  const mesurerPositions = useCallback(() => {
    try {
      const doc = iframeRef.current?.contentDocument
      if (!doc) return
      const { type, id } = selectionRef.current
      const theme = extraireCandidat(etatRef.current, type, id)?.theme
      setHauteurPage(ajusterPage(doc, theme ?? THEME_DEFAUT_EDITEUR))
      const pos: Record<string, Rect> = {}
      doc.querySelectorAll('[data-bloc]:not([data-cache])').forEach((el) => {
        const id = el.getAttribute('data-bloc')
        if (!id) return
        const r = (el as HTMLElement).getBoundingClientRect()
        if (r.width > 0) {
          pos[id] = {
            gauche: r.left / LARGEUR_A4_PX,
            haut: r.top / HAUTEUR_A4_PX,
            largeur: r.width / LARGEUR_A4_PX,
            hauteur: r.height / HAUTEUR_A4_PX,
          }
        }
      })
      if (Object.keys(pos).length) {
        setPositions((avant) =>
          JSON.stringify(avant) === JSON.stringify(pos) ? avant : pos,
        )
      }
      const posChamps: Record<string, Rect> = {}
      doc.querySelectorAll('[data-champ]').forEach((el) => {
        const cle = el.getAttribute('data-champ')
        const blocEl = el.closest('[data-bloc]')
        const blocId = blocEl?.getAttribute('data-bloc')
        if (!cle || !blocId) return
        const r = (el as HTMLElement).getBoundingClientRect()
        if (r.width > 0) {
          posChamps[`${blocId}:${cle}`] = {
            gauche: r.left / LARGEUR_A4_PX,
            haut: r.top / HAUTEUR_A4_PX,
            largeur: r.width / LARGEUR_A4_PX,
            hauteur: r.height / HAUTEUR_A4_PX,
          }
        }
      })
      if (Object.keys(posChamps).length) setPositionsChamps(posChamps)
    } catch {
      // Cadre inaccessible : les positions du backend font foi.
    }
  }, [])

  // ── modifications + historique (30 étapes au moins) ────────────────────
  const pousserHistorique = useCallback(() => {
    const actuel = etatRef.current
    if (!actuel) return
    const { type, id } = selectionRef.current
    setPasse((p) => [
      ...p.slice(-(MAX_HISTORIQUE - 1)),
      { etat: actuel, type, id },
    ])
    setFutur([])
  }, [])

  const modifier = useCallback(
    (suite: (c: CandidatModele) => CandidatModele, continu = false) => {
      const actuel = etatRef.current
      if (!actuel) return
      const { type, id } = selectionRef.current
      const interne = extraireCandidat(actuel, type, id)
      if (!interne) return
      const nouveau = suite(interne)
      if (nouveau === interne) return
      const maintenant = Date.now()
      // Réglages continus (couleur, curseurs) : une étape par geste.
      if (!continu || maintenant - dernierPushRef.current > 800) {
        pousserHistorique()
        dernierPushRef.current = maintenant
      } else {
        setFutur([])
      }
      setEtat(injecterCandidat(actuel, type, id, nouveau))
    },
    [pousserHistorique],
  )

  // Nouvel état complet venu du backend (transformation, brouillon repris).
  const appliquerEtat = useCallback(
    (nouvelEtat: any, type?: string, id?: string) => {
      pousserHistorique()
      setEtat(nouvelEtat)
      if (type && id) chargerModele(type, id)
    },
    [pousserHistorique, chargerModele],
  )

  const restaurer = useCallback((instantane: Instantane) => {
    setEtat(instantane.etat)
    setTypeChoisi(instantane.type)
    setModeleChoisi(instantane.id)
    setPositions({})
    setPositionsChamps({})
  }, [])

  const annuler = useCallback(() => {
    if (!etat || !passe.length) return
    setFutur((f) =>
      [{ etat, type: typeChoisi, id: modeleChoisi }, ...f].slice(
        0,
        MAX_HISTORIQUE,
      ),
    )
    restaurer(passe[passe.length - 1] as Instantane)
    setPasse((p) => p.slice(0, -1))
  }, [etat, passe, typeChoisi, modeleChoisi, restaurer])

  const refaire = useCallback(() => {
    if (!etat || !futur.length) return
    setPasse((p) => [
      ...p.slice(-(MAX_HISTORIQUE - 1)),
      { etat, type: typeChoisi, id: modeleChoisi },
    ])
    restaurer(futur[0] as Instantane)
    setFutur((f) => f.slice(1))
  }, [etat, futur, typeChoisi, modeleChoisi, restaurer])

  const modifierBloc = useCallback(
    (id: string, patch: Partial<BlocModele>, continu = false) =>
      modifier(
        (c) => ({
          ...c,
          blocs: c.blocs.map((b) => (b.id === id ? { ...b, ...patch } : b)),
        }),
        continu,
      ),
    [modifier],
  )

  const choisirBloc = (id: string | null) => {
    setBlocChoisi(id)
    setOnglet(id ? 'bloc' : 'page')
    if (id) setPanneauReplie(false)
  }

  // ── quitter avec des changements ────────────────────────────────────────
  // Changer de type/modèle ne demande rien : le candidat complet reste
  // en mémoire et le brouillon est gardé automatiquement.
  const avecConfirmation = (suite: () => void) => {
    if (modifie) setQuestion({ genre: 'quitter', suite })
    else suite()
  }
  const repondreQuitter = async (garder: boolean) => {
    const q = question
    setQuestion(null)
    if (!q || q.genre !== 'quitter') return
    if (etat) {
      await outil(
        garder ? 'modeles-brouillon-ecrire' : 'modeles-brouillon-abandonner',
        garder ? { candidat: etat } : {},
      )
    }
    modifieRef.current = false // déjà gardé ou abandonné
    q.suite()
  }

  // ── actions modèles (colonne de gauche) ────────────────────────────────
  // Transformations backend sur le candidat : rien n'est appliqué
  // avant « Valider », le résultat part en brouillon.
  const transformation = async (
    commande: string,
    extra: Record<string, unknown>,
    messageOk: string,
  ): Promise<any | null> => {
    if (!etat) return null
    setOccupe(true)
    const r = await outil(commande, {
      type: typeChoisi,
      id: modeleChoisi,
      candidat: etat,
      ...extra,
    })
    setOccupe(false)
    if (r.erreur) {
      setMessage(r.erreur)
      return null
    }
    if (Array.isArray(r.avertissements) && r.avertissements.length) {
      setAvertissements(r.avertissements.map(String))
    }
    setMessage(messageOk)
    return r
  }

  const dupliquerModele = async () => {
    if (!typeActuel || !modeleActuel) return
    if (typeActuel.modeles.length >= MAX_MODELES_PAR_TYPE) {
      setMessage(
        `${MAX_MODELES_PAR_TYPE} modèles au plus par type : supprime un modèle d’abord.`,
      )
      return
    }
    const avant = new Set(typeActuel.modeles.map((m) => m.id))
    const r = await transformation(
      'modeles-dupliquer',
      {},
      'Modèle dupliqué : rien n’est appliqué avant « Valider ».',
    )
    if (!r?.candidat) return
    const liste = analyserListeModeles({ candidat: r.candidat, types: nomsTypes })
    const nouveau = liste
      .find((t) => t.type === typeChoisi)
      ?.modeles.find((m) => !avant.has(m.id))
    appliquerEtat(r.candidat, typeChoisi, nouveau?.id ?? modeleChoisi)
    if (nouveau) setRenommage(nouveau.nom)
  }

  const renommerModele = async () => {
    const nom = (renommage ?? '').trim()
    setRenommage(null)
    if (!nom || nom === modeleActuel?.nom) return
    const r = await transformation('modeles-renommer', { nom }, 'Modèle renommé.')
    if (r?.candidat) appliquerEtat(r.candidat)
  }

  const utiliserModele = async () => {
    const r = await transformation(
      'modeles-utiliser',
      {},
      'Ce modèle sera utilisé pour les prochains documents de ce type, dès « Valider ».',
    )
    if (r?.candidat) appliquerEtat(r.candidat)
  }

  const retablirOriginal = async () => {
    setQuestion(null)
    const r = await transformation(
      'modeles-retablir',
      {},
      'Modèle d’origine rétabli : rien n’est appliqué avant « Valider ».',
    )
    if (r?.candidat) appliquerEtat(r.candidat, typeChoisi, modeleChoisi)
  }

  const supprimerModele = async () => {
    setQuestion(null)
    if (!typeActuel || modeleActuel?.utilise) return
    const restant =
      typeActuel.modeles.find((m) => m.utilise) ?? typeActuel.modeles[0]
    const r = await transformation(
      'modeles-supprimer',
      {},
      'Modèle supprimé : rien n’est appliqué avant « Valider ».',
    )
    if (r?.candidat) {
      appliquerEtat(r.candidat, typeChoisi, restant?.id ?? 'principal')
    }
  }

  const exporter = async () => {
    setOccupe(true)
    const r = await app.DocumentsExporterModeles()
    setOccupe(false)
    if (!r.erreur && !r.exporte && !r.note && !r.message) return // annulé
    setMessage(
      r.erreur ??
        texte(
          r.note ?? r.message,
          r.nom
            ? `Thème et modèles exportés dans « ${r.nom} » (état validé).`
            : 'Thème et modèles exportés.',
        ),
    )
  }

  const importer = async () => {
    setQuestion(null)
    setOccupe(true)
    const r = await app.DocumentsImporterModeles()
    setOccupe(false)
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    if (!r.candidat && !r.applique && !r.note && !r.message) return // annulé
    setMessage(texte(r.note ?? r.message, 'Thème et modèles importés.'))
    if (r.candidat || r.applique) {
      appliquerReponseLire(r)
      setPasse([])
      setFutur([])
    } else {
      const relu = await outil('modeles-lire', {})
      if (!relu.erreur) {
        appliquerReponseLire(relu)
        setPasse([])
        setFutur([])
      }
    }
  }

  // ── valider / essai ─────────────────────────────────────────────────────
  const valider = async () => {
    if (!etat) return
    setOccupe(true)
    const r = await outil('modeles-valider', { candidat: etat })
    setOccupe(false)
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    if (r.candidat || r.applique) {
      setEtat(r.candidat ?? r.applique)
      setAppliqueJson(JSON.stringify(r.applique ?? r.candidat))
      if (Array.isArray(r.avertissements)) {
        setAvertissements(r.avertissements.map(String))
      }
    } else {
      setAppliqueJson(JSON.stringify(etat))
    }
    setMessage(
      texte(
        r.message ?? r.note,
        'Modèle validé : les prochains Word et PDF de ce type sortiront ainsi. Les documents déjà créés ne changent pas.',
      ),
    )
  }

  const essai = async (format: 'word' | 'pdf') => {
    if (!etat) return
    setOccupe(true)
    const r = await outil('modeles-essai', {
      type: typeChoisi,
      id: modeleChoisi,
      candidat: etat,
      format,
    })
    setOccupe(false)
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    setMessage(
      texte(
        r.note ?? r.message,
        'Essai Word et PDF créé avec les données d’exemple, sans rien valider.',
      ),
    )
    const fichier = r.fichier ?? r.fichiers?.[0]
    if (fichier?.id && surLireDocument) {
      surLireDocument({
        id: fichier.id,
        nom: fichier.nom,
        taille: fichier.taille,
        chemin: fichier.chemin,
      })
    }
  }

  const choisirLogo = async () => {
    setOccupe(true)
    const r = await app.DocumentsChoisirLogoModele()
    setOccupe(false)
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    if (!r.logo) return // sélecteur annulé
    const logo = analyserLogo(r.logo)
    modifier((c) => ({
      ...c,
      logo: { ...c.logo, present: logo.present, nom: logo.nom },
    }))
    setMessage('Logo choisi : il sera appliqué au « Valider ».')
  }

  // ── blocs : ajouter / dupliquer / retirer ──────────────────────────────
  const ajouterBloc = () => {
    if (!candidat) return
    const retire = blocsRetires.find((b) => `retire:${b.id}` === genreAjout)
    if (retire) {
      modifier((c) => {
        const blocs = [...c.blocs]
        const { max } = bornesInsertion(blocs)
        const rang =
          retire.genre === 'entete' ? 0 : retire.genre === 'pied' ? blocs.length : max
        blocs.splice(rang, 0, JSON.parse(JSON.stringify(retire)))
        return { ...c, blocs }
      })
      setGenreAjout('texte')
      choisirBloc(retire.id)
      return
    }
    const genre =
      genreAjout === 'article' && !estContrat(typeChoisi)
        ? 'texte'
        : genreAjout
    const article = genre === 'article'
    const id = article
      ? nouvelIdArticle(candidat.blocs)
      : nouvelIdBloc(candidat.blocs, genre)
    const nouveau: BlocModele = {
      id,
      genre,
      titre: article ? 'Nouvel article' : 'Nouveau bloc',
      visible: true,
      largeur: 'pleine',
      alignement: 'gauche',
      ...(genre === 'informations'
        ? {
          champs: [{ cle: 'information', libelle: 'Information' }],
          options: { texte: '' },
        }
        : { options: { texte: '' } }),
    }
    modifier((c) => {
      const { max } = bornesInsertion(c.blocs)
      const blocs = [...c.blocs]
      // Un article se pose avant les signatures, jamais après.
      const signatures = blocs.findIndex((b) => b.genre === 'signatures')
      const rang =
        article && signatures >= 0 ? Math.min(max, signatures) : max
      blocs.splice(rang, 0, nouveau)
      return { ...c, blocs }
    })
    choisirBloc(id)
  }

  const dupliquerBloc = (b: BlocModele) => {
    if (!candidat || GENRES_NON_DUPLICABLES.includes(b.genre)) return
    const copie: BlocModele = JSON.parse(JSON.stringify(b))
    copie.id = nouvelIdBloc(candidat.blocs, b.id)
    modifier((c) => {
      const i = c.blocs.findIndex((x) => x.id === b.id)
      const blocs = [...c.blocs]
      blocs.splice(i + 1, 0, copie)
      return { ...c, blocs }
    })
    choisirBloc(copie.id)
  }

  const retirerBloc = (b: BlocModele) => {
    if (blocFixe(b)) return
    modifier((c) => ({ ...c, blocs: c.blocs.filter((x) => x.id !== b.id) }))
    if (blocChoisi === b.id) choisirBloc(null)
  }

  // ── glissement sur la page (trait de pose, aucun appel pendant) ───────
  const indexInsertionPour = useCallback(
    (yFraction: number, idGlisse: string): number => {
      if (!candidat) return 0
      const visibles = candidat.blocs
        .map((b, index) => ({ b, index, rect: positions[b.id] }))
        .filter((x) => x.b.visible && x.rect && x.b.id !== idGlisse)
        .sort((a, b2) => (a.rect as Rect).haut - (b2.rect as Rect).haut)
      for (const x of visibles) {
        const rect = x.rect as Rect
        if (yFraction < rect.haut + rect.hauteur / 2) return x.index
      }
      const { max } = bornesInsertion(candidat.blocs)
      return max
    },
    [candidat, positions],
  )

  const surPointeurBas = (e: React.PointerEvent, b: BlocModele) => {
    choisirBloc(b.id)
    if (blocFixe(b) || e.button !== 0) return
    const page = (e.currentTarget as HTMLElement).closest('.em-couche')
    if (!page) return
    const rectPage = page.getBoundingClientRect()
    const departY = e.clientY
    let actif = false
    const bouger = (ev: PointerEvent) => {
      if (!actif && Math.abs(ev.clientY - departY) < 5) return
      actif = true
      const y = (ev.clientY - rectPage.top) / rectPage.height
      setGlissement({
        id: b.id,
        traitY: Math.min(hauteurPage / HAUTEUR_A4_PX, Math.max(0, y)),
        indexInsertion: indexInsertionPour(y, b.id),
      })
    }
    const relacher = (ev: PointerEvent) => {
      window.removeEventListener('pointermove', bouger)
      window.removeEventListener('pointerup', relacher)
      if (actif) {
        const y = (ev.clientY - rectPage.top) / rectPage.height
        const index = indexInsertionPour(y, b.id)
        // Déplacement optimiste local : l'aperçu suit en debounce.
        modifier((c) => ({ ...c, blocs: deplacerBloc(c.blocs, b.id, index) }))
      }
      setGlissement(null)
    }
    window.addEventListener('pointermove', bouger)
    window.addEventListener('pointerup', relacher)
  }

  const surClavierZone = (e: React.KeyboardEvent, b: BlocModele) => {
    if (e.altKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
      e.preventDefault()
      choisirBloc(b.id)
      modifier((c) => ({
        ...c,
        blocs: deplacerBlocPas(c.blocs, b.id, e.key === 'ArrowUp' ? -1 : 1),
      }))
    } else if (e.altKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
      e.preventDefault()
      choisirBloc(b.id)
      if (!blocFixe(b)) {
        modifierBloc(b.id, {
          largeur: 'demi',
          alignement: e.key === 'ArrowLeft' ? 'gauche' : 'droite',
        })
      }
    } else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      choisirBloc(b.id)
    }
  }

  const surClavierGlobal = (e: React.KeyboardEvent) => {
    const cible = e.target as HTMLElement
    if (/INPUT|TEXTAREA|SELECT/.test(cible.tagName)) return
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
      e.preventDefault()
      if (e.shiftKey) refaire()
      else annuler()
    } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') {
      e.preventDefault()
      refaire()
    }
  }

  // ── double-clic : titre / libellés sur la page ─────────────────────────
  const ouvrirEdition = (b: BlocModele, cleChamp?: string) => {
    choisirBloc(b.id)
    // Rien à écrire sur la page (signatures, totaux…) : réglages à droite.
    if (b.genre === 'signatures' || (b.titre === undefined && !b.champs?.length))
      return
    setEdition({
      blocId: b.id,
      titre: cleChamp ? null : (b.titre ?? null),
      libelles: (b.champs ?? [])
        .filter((c) => c.cle && (!cleChamp || c.cle === cleChamp))
        .map((c) => ({ cle: c.cle as string, valeur: c.libelle ?? '' })),
    })
  }
  const validerEdition = () => {
    if (!edition) return
    const { blocId, titre, libelles } = edition
    setEdition(null)
    modifier((c) => ({
      ...c,
      blocs: c.blocs.map((b) => {
        if (b.id !== blocId) return b
        const copie = { ...b }
        if (titre !== null) copie.titre = titre
        if (libelles.length && copie.champs) {
          copie.champs = copie.champs.map((ch) => {
            const trouve = libelles.find((l) => l.cle === ch.cle)
            return trouve ? { ...ch, libelle: trouve.valeur } : ch
          })
        }
        return copie
      }),
    }))
  }

  if (!candidat) {
    return (
      <div className="em-racine">
        <p className="em-note" role="status">
          {message || 'Chargement des modèles…'}
        </p>
        <button type="button" className="em-bouton" onClick={surFermer}>
          ← Retour
        </button>
      </div>
    )
  }

  const blocsVisibles = candidat.blocs.filter(
    (b) => b.visible && !blocsCaches.has(b.id),
  )
  const htmlAffiche = html ? html + styleOptimiste(candidat.theme) : ''

  return (
    <div className="em-racine" onKeyDown={surClavierGlobal}>
      {question?.genre === 'brouillon' && (
        <Question
          titre="Brouillon retrouvé"
          texte="Un brouillon non validé existe dans l’éditeur. Le reprendre là où tu l’avais laissé, ou l’abandonner ?"
          oui="Reprendre le brouillon"
          non="Abandonner"
          surReponse={(r) => {
            const brouillon = question.etat
            setQuestion(null)
            if (r === 'oui') {
              appliquerEtat(brouillon)
              setMessage('Brouillon repris : rien n’est appliqué avant « Valider ».')
            } else if (r === 'non') {
              void outil('modeles-brouillon-abandonner', {})
            }
          }}
        />
      )}
      {question?.genre === 'quitter' && (
        <Question
          titre="Changements non validés"
          texte="Garder le brouillon pour le reprendre plus tard, ou abandonner les changements ?"
          oui="Garder le brouillon"
          non="Abandonner"
          surReponse={(r) => {
            if (r === null) setQuestion(null)
            else void repondreQuitter(r === 'oui')
          }}
        />
      )}
      {question?.genre === 'retablir' && (
        <QuestionSuppression
          nom={modeleActuel?.nom ?? 'Modèle'}
          avertissement="Rétablir le modèle d’origine ? La présentation actuelle de ce modèle sera remplacée. Les documents déjà créés ne bougent pas."
          surReponse={(oui) => {
            if (oui) void retablirOriginal()
            else setQuestion(null)
          }}
        />
      )}
      {question?.genre === 'supprimer' && (
        <QuestionSuppression
          nom={modeleActuel?.nom ?? 'Modèle'}
          avertissement="Ce modèle dupliqué sera supprimé. Les documents déjà créés ne bougent pas."
          surReponse={(oui) => {
            if (oui) void supprimerModele()
            else setQuestion(null)
          }}
        />
      )}
      {question?.genre === 'importer' && (
        <Question
          titre="Importer le thème et les modèles ?"
          texte="L’import remplace le thème et les modèles actuels, modèles dupliqués compris."
          sinon="En cas d’erreur dans le fichier, rien ne sera modifié."
          danger
          surReponse={(r) => {
            if (r === 'oui') void importer()
            else setQuestion(null)
          }}
        />
      )}

      <header className="em-barre">
        <button
          type="button"
          className="em-bouton"
          onClick={() => avecConfirmation(surFermer)}
        >
          ← Retour
        </button>
        <strong className="em-titre">
          Modèles — {typeActuel?.nom}
          {modeleActuel && !modeleActuel.original
            ? ` · ${modeleActuel.nom}`
            : ''}
          {modifie ? ' (non validé)' : ''}
        </strong>
        <span className="em-barre-espace" />
        <button
          type="button"
          className="em-bouton"
          disabled={!passe.length}
          onClick={annuler}
          title="Annuler (Ctrl+Z)"
        >
          Annuler
        </button>
        <button
          type="button"
          className="em-bouton"
          disabled={!futur.length}
          onClick={refaire}
          title="Refaire (Ctrl+Y)"
        >
          Refaire
        </button>
        <button
          type="button"
          className="em-bouton"
          disabled={occupe}
          onClick={() => void essai('word')}
        >
          Essai Word
        </button>
        <button
          type="button"
          className="em-bouton"
          disabled={occupe}
          onClick={() => void essai('pdf')}
        >
          Essai PDF
        </button>
        <button
          type="button"
          className="em-bouton principal"
          disabled={occupe || !modifie}
          onClick={() => void valider()}
        >
          Valider
        </button>
        <button
          type="button"
          className="em-bouton"
          aria-pressed={!panneauReplie}
          onClick={() => setPanneauReplie((r) => !r)}
        >
          Réglages
        </button>
      </header>

      {message && (
        <p className="em-message" role="status">
          {message}
        </p>
      )}
      {avertissements.map((a) => (
        <p className="em-alerte" role="alert" key={a}>
          {a}
        </p>
      ))}
      {alerteTotaux && (
        <p className="em-alerte" role="alert">
          Attention : les totaux du devis sont cachés. Le client ne verra
          ni le total HT, ni la TVA, ni le total TTC sur le document.
        </p>
      )}
      {renvois.map((r) => (
        <p className="em-alerte" role="alert" key={`${r.blocId}-${r.cible}`}>
          Renvoi cassé dans « {r.titre} » : l’article ou l’annexe visé
          ({r.cible}) a été retiré. Remets-le ou corrige le renvoi avant
          de valider.
        </p>
      ))}

      <div className={`em-grille${panneauReplie ? ' replie' : ''}`}>
        {/* ── gauche : les 5 types et leurs modèles ── */}
        <nav className="em-gauche" aria-label="Modèles">
          {types.map((t) => (
            <div key={t.type} className="em-type">
              <button
                type="button"
                className={`em-type-nom${t.type === typeChoisi ? ' actif' : ''}`}
                aria-expanded={t.type === typeChoisi}
                onClick={() => {
                  if (t.type === typeChoisi) return
                  const utilise =
                    t.modeles.find((m) => m.utilise) ?? t.modeles[0]
                  chargerModele(t.type, (utilise as ModeleListe).id)
                }}
              >
                {t.nom}
              </button>
              {t.type === typeChoisi && (
                <ul className="em-modeles">
                  {t.modeles.map((m) => (
                    <li key={m.id}>
                      <button
                        type="button"
                        className={`em-modele${m.id === modeleChoisi ? ' actif' : ''}`}
                        aria-current={m.id === modeleChoisi || undefined}
                        onClick={() => {
                          if (m.id === modeleChoisi) return
                          chargerModele(t.type, m.id)
                        }}
                      >
                        <span>{m.nom}</span>
                        {m.utilise && (
                          <span className="em-badge">utilisé</span>
                        )}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ))}

          <div className="em-actions-modele">
            {renommage !== null ? (
              <div className="em-renommage">
                <label>
                  Nom du modèle
                  <input
                    type="text"
                    value={renommage}
                    autoFocus
                    onChange={(e) => setRenommage(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') void renommerModele()
                      if (e.key === 'Escape') setRenommage(null)
                    }}
                  />
                </label>
                <button
                  type="button"
                  className="em-bouton"
                  onClick={() => void renommerModele()}
                >
                  Renommer
                </button>
                <button
                  type="button"
                  className="em-bouton"
                  onClick={() => setRenommage(null)}
                >
                  Annuler
                </button>
              </div>
            ) : (
              <>
                <button
                  type="button"
                  className="em-bouton"
                  disabled={
                    occupe ||
                    (typeActuel?.modeles.length ?? 0) >= MAX_MODELES_PAR_TYPE
                  }
                  onClick={() => void dupliquerModele()}
                >
                  Dupliquer
                </button>
                <button
                  type="button"
                  className="em-bouton"
                  disabled={occupe}
                  onClick={() => setRenommage(modeleActuel?.nom ?? '')}
                >
                  Renommer
                </button>
                <button
                  type="button"
                  className="em-bouton"
                  disabled={occupe}
                  onClick={() => setQuestion({ genre: 'retablir' })}
                >
                  Rétablir l’original
                </button>
                <button
                  type="button"
                  className="em-bouton"
                  disabled={occupe || modeleActuel?.utilise}
                  onClick={() => void utiliserModele()}
                >
                  Utiliser ce modèle
                </button>
                <button
                  type="button"
                  className="em-bouton danger"
                  disabled={
                    occupe || modeleActuel?.utilise || modeleActuel?.original
                  }
                  title={
                    modeleActuel?.utilise
                      ? 'Le modèle utilisé ne se supprime pas'
                      : undefined
                  }
                  onClick={() => setQuestion({ genre: 'supprimer' })}
                >
                  Supprimer
                </button>
                {(typeActuel?.modeles.length ?? 0) >=
                  MAX_MODELES_PAR_TYPE && (
                  <p className="em-note">
                    {MAX_MODELES_PAR_TYPE} modèles au plus pour ce type.
                  </p>
                )}
              </>
            )}
          </div>

          <div className="em-actions-modele">
            <button
              type="button"
              className="em-bouton"
              disabled={occupe}
              onClick={() => void exporter()}
            >
              Exporter…
            </button>
            <button
              type="button"
              className="em-bouton"
              disabled={occupe}
              onClick={() => setQuestion({ genre: 'importer' })}
            >
              Importer…
            </button>
            <p className="em-note">
              Thème et modèles, modèles dupliqués compris. La signature et
              le cachet ne sont jamais exportés.
            </p>
          </div>
        </nav>

        {/* ── centre : page A4 à l'échelle + couche de manipulation ── */}
        <div className="em-centre" ref={zonePageRef}>
          <div
            className="em-page"
            style={{
              width: LARGEUR_A4_PX * echelle,
              height: hauteurPage * echelle,
            }}
            onClick={(e) => {
              if (e.target === e.currentTarget) choisirBloc(null)
            }}
          >
            <iframe
              ref={iframeRef}
              title="Aperçu A4 du modèle (données d’exemple)"
              sandbox="allow-same-origin"
              srcDoc={htmlAffiche}
              onLoad={mesurerPositions}
              style={{
                width: LARGEUR_A4_PX,
                height: hauteurPage,
                transform: `scale(${echelle})`,
              }}
            />
            {hauteurPage > HAUTEUR_A4_PX + 4 && (
              <div
                className="em-fin-page"
                style={{ top: HAUTEUR_A4_PX * echelle }}
              >
                Fin de la page A4
              </div>
            )}
            <div
              className="em-couche"
              style={{ height: HAUTEUR_A4_PX * echelle }}
            >
              {blocsVisibles.map((b) => {
                const rect = positions[b.id]
                if (!rect) return null
                return (
                  <div
                    key={b.id}
                    ref={(el) => {
                      if (el) zonesRef.current.set(b.id, el)
                      else zonesRef.current.delete(b.id)
                    }}
                    className={`em-zone${b.id === blocChoisi ? ' choisie' : ''}${blocFixe(b) ? ' fixe' : ''}${glissement?.id === b.id ? ' glissee' : ''}`}
                    data-bloc-zone={b.id}
                    role="button"
                    tabIndex={0}
                    aria-label={`Bloc ${b.titre || b.genre}${blocFixe(b) ? ' (fixe, non déplaçable)' : ' — glisser pour déplacer, Alt + flèches au clavier'}`}
                    style={{
                      left: `${rect.gauche * 100}%`,
                      top: `${rect.haut * 100}%`,
                      width: `${rect.largeur * 100}%`,
                      height: `${rect.hauteur * 100}%`,
                    }}
                    onPointerDown={(e) => surPointeurBas(e, b)}
                    onDoubleClick={() => ouvrirEdition(b)}
                    onKeyDown={(e) => surClavierZone(e, b)}
                    onFocus={() => setBlocChoisi(b.id)}
                  >
                    {(b.champs ?? []).map((ch) => {
                      if (!ch.cle) return null
                      const rc = positionsChamps[`${b.id}:${ch.cle}`]
                      if (!rc) return null
                      return (
                        <div
                          key={ch.cle}
                          className="em-zone-champ"
                          data-champ-zone={`${b.id}:${ch.cle}`}
                          title="Double-clic : changer le libellé"
                          style={{
                            left: `${((rc.gauche - rect.gauche) / rect.largeur) * 100}%`,
                            top: `${((rc.haut - rect.haut) / rect.hauteur) * 100}%`,
                            width: `${(rc.largeur / rect.largeur) * 100}%`,
                            height: `${(rc.hauteur / rect.hauteur) * 100}%`,
                          }}
                          onDoubleClick={(e) => {
                            e.stopPropagation()
                            ouvrirEdition(b, ch.cle)
                          }}
                        />
                      )
                    })}
                  </div>
                )
              })}
              {glissement && (
                <div
                  className="em-trait"
                  style={{ top: `${glissement.traitY * 100}%` }}
                  aria-hidden="true"
                />
              )}
              {edition &&
                (() => {
                  const rect = positions[edition.blocId]
                  return (
                    <div
                      className="em-edition"
                      style={
                        rect
                          ? {
                              left: `${Math.min(55, rect.gauche * 100)}%`,
                              top: `${Math.min(80, rect.haut * 100)}%`,
                            }
                          : { left: '10%', top: '10%' }
                      }
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') {
                          e.preventDefault()
                          validerEdition()
                        } else if (e.key === 'Escape') {
                          e.preventDefault()
                          setEdition(null)
                        }
                      }}
                    >
                      {edition.titre !== null && (
                        <label>
                          Titre
                          <input
                            type="text"
                            value={edition.titre}
                            autoFocus
                            onChange={(e) =>
                              setEdition({ ...edition, titre: e.target.value })
                            }
                          />
                        </label>
                      )}
                      {edition.libelles.map((l, i) => (
                        <label key={l.cle}>
                          Libellé
                          <input
                            type="text"
                            value={l.valeur}
                            autoFocus={edition.titre === null && i === 0}
                            onChange={(e) =>
                              setEdition({
                                ...edition,
                                libelles: edition.libelles.map((x, j) =>
                                  j === i
                                    ? { ...x, valeur: e.target.value }
                                    : x,
                                ),
                              })
                            }
                          />
                        </label>
                      ))}
                      <div className="em-edition-boutons">
                        <button
                          type="button"
                          className="em-bouton principal"
                          onClick={validerEdition}
                        >
                          OK
                        </button>
                        <button
                          type="button"
                          className="em-bouton"
                          onClick={() => setEdition(null)}
                        >
                          Annuler
                        </button>
                      </div>
                      <p className="em-note">Entrée valide, Échap annule.</p>
                    </div>
                  )
                })()}
            </div>
          </div>
          <p className="em-note em-aide">
            Clique un bloc pour le régler, glisse-le pour le déplacer
            (Alt + flèches au clavier), double-clique un titre ou un
            libellé pour le changer. Données d’exemple inventées.
          </p>
        </div>

        {/* ── droite : réglages du bloc ou de la page ── */}
        {!panneauReplie && (
          <aside className="em-droite" aria-label="Réglages">
            <div className="em-onglets" role="tablist" aria-label="Réglages">
              <button
                type="button"
                role="tab"
                aria-selected={onglet === 'bloc'}
                className={onglet === 'bloc' ? 'actif' : ''}
                disabled={!bloc}
                onClick={() => setOnglet('bloc')}
              >
                Bloc
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={onglet === 'page'}
                className={onglet === 'page' ? 'actif' : ''}
                onClick={() => setOnglet('page')}
              >
                Page
              </button>
            </div>

            {onglet === 'bloc' && bloc && (
              <div className="em-reglages">
                <h4>
                  {bloc.genre === 'article' &&
                  numeroArticle(candidat.blocs, bloc.id)
                    ? `Article ${numeroArticle(candidat.blocs, bloc.id)} — `
                    : ''}
                  {bloc.titre || NOMS_GENRES[bloc.genre] || bloc.genre}
                </h4>
                {bloc.genre === 'article' && (
                  <p className="em-note">
                    Identifiant stable : {bloc.id}. La numérotation et les
                    renvois suivent tout seuls quand tu déplaces ou retires
                    un article ; écris {'{article:'}
                    {bloc.id}
                    {'}'} dans un autre article pour renvoyer ici.
                  </p>
                )}
                {renvois
                  .filter((r) => r.blocId === bloc.id)
                  .map((r) => (
                    <p className="em-alerte" role="alert" key={r.cible}>
                      Renvoi vers un article retiré : {r.cible}.
                    </p>
                  ))}
                {blocFixe(bloc) && (
                  <p className="em-note">
                    {bloc.genre === 'entete'
                      ? 'L’en-tête reste en haut de la page : on le règle, on ne le déplace pas.'
                      : 'Le pied de page reste en bas de la page : on le règle, on ne le déplace pas.'}
                  </p>
                )}
                {bloc.genre === 'signatures' && (
                  <p className="em-note">
                    La signature et le cachet restent dans la case de
                    l’entreprise, jamais dans celle du client, et leur
                    image n’est jamais montrée ici.
                  </p>
                )}
                {bloc.titre !== undefined && (
                  <label className="em-champ">
                    Titre
                    <input
                      type="text"
                      value={bloc.titre}
                      onChange={(e) =>
                        modifierBloc(bloc.id, { titre: e.target.value }, true)
                      }
                    />
                  </label>
                )}
                {[
                  'texte', 'encadre', 'liste', 'cases', 'informations',
                  'article', 'annexe',
                ].includes(bloc.genre) &&
                  bloc.options?.texte !== undefined && (
                    <label className="em-champ">
                      {bloc.genre === 'article'
                        ? "Texte de l'article"
                        : 'Texte du bloc'}
                      <textarea
                        rows={bloc.genre === 'article' ? 8 : 4}
                        maxLength={bloc.genre === 'article' ? 20000 : 2000}
                        value={String(bloc.options?.texte ?? '')}
                        placeholder={
                          bloc.genre === 'liste' || bloc.genre === 'cases'
                            ? 'Une ligne par élément'
                            : 'Ton texte'
                        }
                        onChange={(e) =>
                          modifierBloc(
                            bloc.id,
                            {
                              options: {
                                ...(bloc.options ?? {}),
                                texte: e.target.value,
                              },
                            },
                            true,
                          )
                        }
                      />
                    </label>
                  )}
                <label className="em-case">
                  <input
                    type="checkbox"
                    checked={bloc.visible}
                    onChange={(e) =>
                      modifierBloc(bloc.id, { visible: e.target.checked })
                    }
                  />
                  Bloc visible
                </label>
                {!blocFixe(bloc) && (
                  <>
                    <label className="em-champ">
                      Largeur
                      <select
                        value={bloc.largeur}
                        onChange={(e) =>
                          modifierBloc(bloc.id, {
                            largeur: e.target.value as 'pleine' | 'demi',
                          })
                        }
                      >
                        <option value="pleine">Pleine page</option>
                        <option value="demi">
                          Demi-page (côte à côte)
                        </option>
                      </select>
                    </label>
                    <label className="em-champ">
                      Alignement
                      <select
                        value={bloc.alignement}
                        onChange={(e) =>
                          modifierBloc(bloc.id, {
                            alignement: e.target.value as BlocModele['alignement'],
                          })
                        }
                      >
                        <option value="gauche">À gauche</option>
                        <option value="centre">Au centre</option>
                        <option value="droite">À droite</option>
                      </select>
                    </label>
                  </>
                )}

                {bloc.genre === 'signatures' && (
                  <fieldset className="em-champs-bloc">
                    <legend>Cases de signature</legend>
                    {(bloc.champs ?? []).map((c, i) => {
                      const automatique = /^\{/.test(c.libelle ?? '')
                      return (
                        <div className="em-champ-ligne" key={i}>
                          <input
                            type="text"
                            aria-label={`Titre de la case ${i + 1}`}
                            title={automatique ? 'Repris de Réglages > Documents' : undefined}
                            disabled={automatique}
                            value={automatique ? 'Mon service (automatique)' : (c.libelle ?? '')}
                            onChange={(e) =>
                              modifierBloc(
                                bloc.id,
                                {
                                  champs: renommerCaseSignature(
                                    bloc.champs ?? [], i, e.target.value,
                                  ),
                                },
                                true,
                              )
                            }
                          />
                        </div>
                      )
                    })}
                  </fieldset>
                )}
                {bloc.genre !== 'signatures' &&
                (catalogue[bloc.id]?.length || bloc.champs?.length) ? (
                  <fieldset className="em-champs-bloc">
                    <legend>
                      {bloc.genre === 'tableau'
                        ? 'Colonnes affichées, ordre et largeur'
                        : 'Champs affichés et ordre'}
                    </legend>
                    {(catalogue[bloc.id] ?? bloc.champs ?? []).map((cat) => {
                      const presents = bloc.champs ?? []
                      const index = presents.findIndex(
                        (c) => c.cle === cat.cle,
                      )
                      const present = index >= 0
                      const champ = present ? presents[index] : cat
                      const majChamps = (champs: ChampBloc[], continu = false) =>
                        modifierBloc(bloc.id, { champs }, continu)
                      return (
                        <div className="em-champ-ligne" key={cat.cle ?? cat.libelle}>
                          <label className="em-case">
                            <input
                              type="checkbox"
                              checked={present}
                              aria-label={`Afficher ${cat.libelle ?? cat.cle}`}
                              onChange={(e) =>
                                majChamps(
                                  e.target.checked
                                    ? [...presents, { ...cat }]
                                    : presents.filter((c) => c.cle !== cat.cle),
                                )
                              }
                            />
                          </label>
                          <input
                            type="text"
                            aria-label={`Libellé ${cat.cle ?? ''}`}
                            value={champ?.libelle ?? ''}
                            disabled={!present}
                            onChange={(e) =>
                              majChamps(
                                presents.map((c) =>
                                  c.cle === cat.cle
                                    ? { ...c, libelle: e.target.value }
                                    : c,
                                ),
                                true,
                              )
                            }
                          />
                          {bloc.genre === 'tableau' && (
                            <input
                              type="number"
                              min={1}
                              max={100}
                              aria-label={`Largeur ${cat.libelle ?? cat.cle} en pour cent`}
                              title="Largeur en %"
                              value={
                                typeof champ?.largeur === 'number'
                                  ? champ.largeur
                                  : ''
                              }
                              disabled={!present}
                              onChange={(e) =>
                                majChamps(
                                  presents.map((c) =>
                                    c.cle === cat.cle
                                      ? {
                                          ...c,
                                          largeur: Math.min(
                                            100,
                                            Math.max(
                                              1,
                                              Number(e.target.value) || 1,
                                            ),
                                          ),
                                        }
                                      : c,
                                  ),
                                )
                              }
                            />
                          )}
                          <button
                            type="button"
                            className="em-mini"
                            aria-label={`Monter ${cat.libelle ?? cat.cle}`}
                            disabled={!present || index === 0}
                            onClick={() => {
                              const champs = [...presents]
                              const [c] = champs.splice(index, 1)
                              champs.splice(index - 1, 0, c as ChampBloc)
                              majChamps(champs)
                            }}
                          >
                            ↑
                          </button>
                          <button
                            type="button"
                            className="em-mini"
                            aria-label={`Descendre ${cat.libelle ?? cat.cle}`}
                            disabled={
                              !present || index === presents.length - 1
                            }
                            onClick={() => {
                              const champs = [...presents]
                              const [c] = champs.splice(index, 1)
                              champs.splice(index + 1, 0, c as ChampBloc)
                              majChamps(champs)
                            }}
                          >
                            ↓
                          </button>
                        </div>
                      )
                    })}
                  </fieldset>
                ) : null}

                <div className="em-actions-bloc">
                  <button
                    type="button"
                    className="em-bouton"
                    onClick={() =>
                      modifierBloc(bloc.id, { visible: !bloc.visible })
                    }
                  >
                    {bloc.visible ? 'Cacher' : 'Montrer'}
                  </button>
                  <button
                    type="button"
                    className="em-bouton"
                    disabled={GENRES_NON_DUPLICABLES.includes(bloc.genre)}
                    onClick={() => dupliquerBloc(bloc)}
                  >
                    Dupliquer le bloc
                  </button>
                  <button
                    type="button"
                    className="em-bouton danger"
                    disabled={blocFixe(bloc)}
                    onClick={() => retirerBloc(bloc)}
                  >
                    Retirer le bloc
                  </button>
                </div>
              </div>
            )}

            {onglet === 'page' && (
              <div className="em-reglages">
                <h4>Page</h4>
                <label className="em-case">
                  <input
                    type="checkbox"
                    checked={candidat.seulementCeModele}
                    onChange={(e) => {
                      const seul = e.target.checked
                      // Décocher : ce modèle reprend les réglages communs. Ses
                      // couleurs ne partent jamais dans les autres modèles.
                      modifier((c) => ({
                        ...c,
                        seulementCeModele: seul,
                        ...(seul
                          ? {}
                          : {
                              theme: analyserTheme(etat?.theme, THEME_DEFAUT_EDITEUR),
                              logo: analyserLogo(etat?.logo),
                            }),
                      }))
                    }}
                  />
                  Seulement ce modèle
                </label>
                <p className="em-note">
                  {candidat.seulementCeModele
                    ? 'Couleurs, police, marges et logo ne changeront que pour ce modèle.'
                    : 'Couleurs, police, marges et logo valent pour tous les modèles.'}
                </p>

                {(
                  [
                    ['couleur_principale', 'Couleur principale (titres)'],
                    ['couleur_vive', 'Couleur des traits'],
                    ['fond_encadre', 'Fond des encadrés'],
                    ['couleur_texte', 'Couleur du texte'],
                  ] as Array<[keyof ThemeModele, string]>
                ).map(([cle, libelle]) => (
                  <label className="em-champ em-couleur" key={cle}>
                    {libelle}
                    <span>
                      <input
                        type="color"
                        aria-label={libelle}
                        value={String(candidat.theme[cle])}
                        onChange={(e) =>
                          modifier(
                            (c) => ({
                              ...c,
                              theme: { ...c.theme, [cle]: e.target.value },
                            }),
                            true,
                          )
                        }
                      />
                      <input
                        type="text"
                        aria-label={`${libelle} (code)`}
                        value={String(candidat.theme[cle])}
                        onChange={(e) => {
                          const v = e.target.value
                          if (/^#[0-9a-fA-F]{6}$/.test(v)) {
                            modifier(
                              (c) => ({
                                ...c,
                                theme: { ...c.theme, [cle]: v.toLowerCase() },
                              }),
                              true,
                            )
                          }
                        }}
                      />
                    </span>
                  </label>
                ))}
                {alertes.map((a) => (
                  <p className="em-alerte" role="alert" key={a}>
                    {a} Tu peux quand même valider.
                  </p>
                ))}

                <label className="em-champ">
                  Police
                  <select
                    value={candidat.theme.police}
                    onChange={(e) =>
                      modifier((c) => ({
                        ...c,
                        theme: { ...c.theme, police: e.target.value },
                      }))
                    }
                  >
                    {POLICES_EDITEUR.map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="em-champ">
                  Taille du texte : {candidat.theme.taille} pt
                  <input
                    type="range"
                    min={10}
                    max={12}
                    step={0.5}
                    value={candidat.theme.taille}
                    onChange={(e) =>
                      modifier(
                        (c) => ({
                          ...c,
                          theme: {
                            ...c.theme,
                            taille: Number(e.target.value),
                          },
                        }),
                        true,
                      )
                    }
                  />
                </label>
                <label className="em-champ">
                  Marges : {candidat.theme.marges} mm
                  <input
                    type="range"
                    min={12}
                    max={25}
                    step={1}
                    value={candidat.theme.marges}
                    onChange={(e) =>
                      modifier(
                        (c) => ({
                          ...c,
                          theme: {
                            ...c.theme,
                            marges: Number(e.target.value),
                          },
                        }),
                        true,
                      )
                    }
                  />
                </label>

                <h4>Logo</h4>
                <p className="em-note">
                  {candidat.logo.present
                    ? 'Un logo est choisi.'
                    : 'Aucun logo : « VOTRE LOGO » est affiché à la place.'}{' '}
                  PNG ou JPEG.
                </p>
                <button
                  type="button"
                  className="em-bouton"
                  disabled={occupe}
                  onClick={() => void choisirLogo()}
                >
                  Choisir le logo…
                </button>
                <label className="em-champ">
                  Taille du logo : {candidat.logo.taille_mm} mm
                  <input
                    type="range"
                    min={20}
                    max={80}
                    step={1}
                    value={candidat.logo.taille_mm}
                    onChange={(e) =>
                      modifier(
                        (c) => ({
                          ...c,
                          logo: {
                            ...c.logo,
                            taille_mm: Number(e.target.value),
                          },
                        }),
                        true,
                      )
                    }
                  />
                </label>
                <fieldset className="em-champs-bloc">
                  <legend>Place du logo</legend>
                  {(
                    [
                      ['gauche', 'À gauche'],
                      ['centre', 'Au centre'],
                      ['droite', 'À droite'],
                    ] as const
                  ).map(([valeur, libelle]) => (
                    <label className="em-case" key={valeur}>
                      <input
                        type="radio"
                        name="em-logo-place"
                        checked={candidat.logo.place === valeur}
                        onChange={() =>
                          modifier((c) => ({
                            ...c,
                            logo: { ...c.logo, place: valeur },
                          }))
                        }
                      />
                      {libelle}
                    </label>
                  ))}
                </fieldset>
              </div>
            )}

            <div className="em-reglages">
              <h4>Blocs de la page</h4>
              <ul className="em-liste-blocs">
                {candidat.blocs.map((b) => (
                  <li key={b.id}>
                    <button
                      type="button"
                      className={`em-bloc-nom${b.id === blocChoisi ? ' actif' : ''}${b.visible ? '' : ' cache'}`}
                      onClick={() => choisirBloc(b.id)}
                    >
                      {b.genre === 'article' &&
                      numeroArticle(candidat.blocs, b.id)
                        ? `Article ${numeroArticle(candidat.blocs, b.id)} — `
                        : ''}
                      {b.titre || NOMS_GENRES[b.genre] || b.genre}
                      {b.largeur === 'demi' ? ' · demi' : ''}
                      {!b.visible ? ' · caché' : ''}
                      {renvois.some((r) => r.blocId === b.id)
                        ? ' · renvoi cassé'
                        : ''}
                    </button>
                    <button
                      type="button"
                      className="em-mini"
                      aria-label={`${b.visible ? 'Cacher' : 'Montrer'} ${b.titre || b.genre}`}
                      onClick={() =>
                        modifierBloc(b.id, { visible: !b.visible })
                      }
                    >
                      {b.visible ? 'Cacher' : 'Montrer'}
                    </button>
                  </li>
                ))}
              </ul>
              <div className="em-ajout">
                <label>
                  Ajouter un bloc
                  <select
                    value={
                      genreAjout === 'article' && !estContrat(typeChoisi)
                        ? 'texte'
                        : genreAjout
                    }
                    onChange={(e) => setGenreAjout(e.target.value)}
                  >
                    {GENRES_AJOUTABLES.filter(
                      ([genre]) =>
                        genre !== 'article' || estContrat(typeChoisi),
                    ).map(([genre, libelle]) => (
                      <option key={genre} value={genre}>
                        {libelle}
                      </option>
                    ))}
                    {blocsRetires.map((b) => (
                      <option key={b.id} value={`retire:${b.id}`}>
                        Remettre : {b.titre || NOMS_GENRES[b.genre] || b.genre}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  className="em-bouton"
                  onClick={ajouterBloc}
                >
                  Ajouter
                </button>
              </div>
            </div>
          </aside>
        )}
      </div>
    </div>
  )
}

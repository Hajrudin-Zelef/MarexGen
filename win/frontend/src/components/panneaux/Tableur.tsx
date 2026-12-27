// Lot 18-2 (patch B) : volet Tableur — vrai tableur sans Excel.
// Grille virtualisée (seules les cellules visibles sont dessinées),
// calcul par le moteur de tableur.ts (jamais l'IA, aucun eval),
// formules françaises à l'écran, fichiers .xlsx/.csv/PDF via
// tableur_service.py (copie pour un fichier du PC, original intact),
// brouillon automatique, propositions SAM montrées avant acceptation.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { app } from '../../wails'
import {
  analyserRef,
  analyserSaisie,
  calculer,
  chercher,
  classeurVide,
  colonneLettres,
  referencesFormule,
  depuisTSV,
  formaterValeur,
  modeles,
  refTexte,
  remplacerTout,
  echangerAxe,
  trierLignes,
  versTSV,
  type Cellule,
  type Classeur,
  type Dessin,
  type Feuille,
  type FormeDessin,
  type StyleCellule,
} from '../../tableur'
import {
  analyserImage, appliquerBordure, bordsPage, bornes, calculPlages, calculRapide, calculSurMontant, casesDependantes, casesUtilisees,
  CATALOGUE, CHOIX_BORDURES, cotes, cssBord, dansPlage as estDansPlage, decouperPages, fermerParentheses,
  formuleAssistee, insererRetirer, lignesEnDouble, lignesFiltrees, listeDe, normaliserPage, pageImpression,
  MARGES_MM, plageRecopie, POLICES, recopier, redimensionner, rotationCss, separerColonne, svgForme, TAILLES, textePlage, TOUTES_FONCTIONS, valeursColonne, verifier,
  type Cadre, type CalculRapide, type ModeRecopie, type Plage, type Poignee, type Probleme,
} from '../../tableurOutils'
import { accepteTexte, estTrait, formeDe, GALERIE } from '../../tableurFormes'
import {
  AssistantFonction, Choix, ColonneSam, Question, Deroulant, FenetreImpression, Icone, IconeBordure, PaletteCouleurs,
  PanneauVerification, ReglagesEchelle,
  type EtatFonction, type EtatSam, type QuestionProps,
} from './TableurPanneaux'
import IconeFichier from '../IconeFichier'
import { BarrePages, BoutonCorbeille, ChoixAffichage, useListe } from '../Listes'
import { correspondRecherche, formaterDateListe, formaterTaille } from '../../listes'
import './tableur.css'

interface Props {
  visible: boolean
  surDemanderSam: (texte: string) => boolean | void // false : SAM est occupé
  etatSam?: EtatSam
  propositionSam: string | null
  surPropositionSamTraitee: () => void
  surCreerDevis: (lignes: Array<Record<string, any>>) => void
  surLireDocument?: (f: any) => void
}

interface Pos {
  c: number
  l: number
}

const HAUTEUR_LIGNE = 24
const LARGEUR_DEFAUT = 112
const LARGEUR_ENTETE = 46

// Un seul brouillon, toujours le même : repris après une fermeture brutale.
const ID_BROUILLON = 'volet-tableur'

interface Courant { nom: string; chemin?: string; annee?: number; origine?: string; empreinte?: string; pertes?: string[]; accord?: boolean }
const estVierge = (c: Classeur): boolean => c.feuilles.every((f) =>
  !f.dessins?.length && !f.dessinsInconnus?.length && Object.values(f.cellules).every((x) => !x.f && !x.f_excel && !x.note && (x.v ?? '') === ''))
function cloner<T>(v: T): T {
  // Les textes sont partagés, pas recopiés : 100 annulations avec des images
  // ne remplissent pas la mémoire.
  if (Array.isArray(v)) return v.map(cloner) as T
  if (v && typeof v === 'object')
    return Object.fromEntries(Object.entries(v).filter(([, x]) => x !== undefined).map(([c, x]) => [c, cloner(x)])) as T
  return v
}

function lireListe(cle: string, defaut: string[]): string[] {
  try {
    const l: unknown = JSON.parse(localStorage.getItem(cle) ?? 'null')
    return Array.isArray(l) ? l.filter((x): x is string => typeof x === 'string') : defaut
  } catch {
    return defaut
  }
}
function ecrireListe(cle: string, liste: string[]): void {
  try {
    localStorage.setItem(cle, JSON.stringify(liste))
  } catch {
    /* stockage indisponible */
  }
}

function bornesFeuille(f: Feuille): { maxCol: number; maxLigne: number } {
  let maxCol = 1
  let maxLigne = 1
  for (const ref of Object.keys(f.cellules)) {
    const r = analyserRef(ref)
    if (r) {
      maxCol = Math.max(maxCol, r.col)
      maxLigne = Math.max(maxLigne, r.ligne)
    }
  }
  return { maxCol, maxLigne }
}

// Affichage seulement (lot 18-2 C, correction 1) : une case avec un fond
// mais sans couleur de texte choisie reçoit un texte noir ou blanc selon
// le fond, pour rester lisible en thème clair comme en thème sombre
// (en-tête presque blanc + texte blanc du thème sombre = illisible).
// Rien n'est écrit dans le classeur ni dans le fichier : la couleur
// choisie par l'utilisateur, quand elle existe, est toujours gardée.
function composantesCouleur(couleur: string): [number, number, number] | null {
  const c = couleur.trim().toLowerCase()
  if (!c || c === 'transparent' || c === 'none') return null
  const hex = c.replace(/^#/, '')
  if (/^[0-9a-f]{3}$/.test(hex))
    return [...hex].map((h) => parseInt(h + h, 16)) as [number, number, number]
  if (/^[0-9a-f]{6}$/.test(hex) || /^[0-9a-f]{8}$/.test(hex)) {
    // 8 chiffres = AARRGGBB (Excel) : on saute le canal alpha.
    const rgb = hex.length === 8 ? hex.slice(2) : hex
    return [0, 2, 4].map((i) => parseInt(rgb.slice(i, i + 2), 16)) as [
      number, number, number,
    ]
  }
  const m = c.match(/^rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)/)
  if (m) return [Number(m[1]), Number(m[2]), Number(m[3])]
  return null
}

function couleurAffichee(couleur?: string): string | undefined {
  // Excel donne parfois « RRGGBB » sans # : le navigateur l'ignorerait.
  if (!couleur) return undefined
  const c = couleur.trim()
  if (/^[0-9a-fA-F]{6}$/.test(c)) return `#${c}`
  if (/^[0-9a-fA-F]{8}$/.test(c)) return `#${c.slice(2)}`
  return couleur
}

// Contexte de mesure du texte, créé une seule fois (correction 9).
let contexteMesure: CanvasRenderingContext2D | null | undefined

function couleurTexteLisible(style?: StyleCellule): string | undefined {
  if (style?.couleur) return couleurAffichee(style.couleur)
  if (!style?.fond) return undefined
  const rgb = composantesCouleur(style.fond)
  if (!rgb) return undefined
  // Luminance relative (WCAG) : on garde noir ou blanc, le plus contrasté.
  const lin = rgb.map((v) => {
    const s = v / 255
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
  })
  const luminance = 0.2126 * lin[0]! + 0.7152 * lin[1]! + 0.0722 * lin[2]!
  const contrasteNoir = (luminance + 0.05) / 0.05
  const contrasteBlanc = 1.05 / (luminance + 0.05)
  return contrasteNoir >= contrasteBlanc ? '#000000' : '#ffffff'
}

export default function Tableur({
  visible,
  surDemanderSam,
  etatSam,
  propositionSam,
  surPropositionSamTraitee,
  surCreerDevis,
  surLireDocument,
}: Props) {
  const [classeur, setClasseur] = useState<Classeur>(() => classeurVide())
  const [nom, setNom] = useState('Classeur sans titre')
  const [message, setMessage] = useState('')
  const [occupe, setOccupe] = useState(false)
  const [sel, setSel] = useState<Pos>({ c: 1, l: 1 })
  const [ancre, setAncre] = useState<Pos>({ c: 1, l: 1 })
  const [edition, setEdition] = useState<{ pos: Pos; texte: string } | null>(null)
  const [zoom, setZoom] = useState(1)
  const [plein, setPlein] = useState(false)
  const [fichiers, setFichiers] = useState<any[]>([])
  const [listeOuverte, setListeOuverte] = useState(false)
  // Lot 18-2 G : liste des classeurs enregistrés (pas la grille).
  const [rechercheClasseurs, setRechercheClasseurs] = useState('')
  const [triClasseurs, setTriClasseurs] = useState('recents')
  const classeursFiltres = useMemo(() => {
    const liste = fichiers.filter((f) =>
      correspondRecherche(`${f.nom} ${f.annee ?? ''}`, rechercheClasseurs),
    )
    if (triClasseurs === 'nom')
      liste.sort((a, b) => String(a.nom).localeCompare(String(b.nom), 'fr'))
    else if (triClasseurs === 'taille')
      liste.sort((a, b) => (b.taille ?? 0) - (a.taille ?? 0))
    return liste
  }, [fichiers, rechercheClasseurs, triClasseurs])
  const etatClasseurs = useListe('classeurs', classeursFiltres, {
    cleFiltre: `${rechercheClasseurs}|${triClasseurs}`,
  })
  // Fichier dans lequel « Enregistrer » écrit : classeur de MarexGen, ou original du PC.
  const [courant, setCourant] = useState<Courant | null>(null)
  // Contenu au dernier enregistrement : dit s'il reste quelque chose à sauvegarder.
  const sauve = useRef<Feuille[] | null>(null)
  const [question, setQuestion] = useState<(Omit<QuestionProps, 'surReponse'> & { repondre: (r: string | null) => void }) | null>(null)
  const poser = (q: Omit<QuestionProps, 'surReponse'>): Promise<string | null> =>
    new Promise((ok) => setQuestion({ ...q, repondre: (x) => { setQuestion(null); ok(x) } }))
  const [recherche, setRecherche] = useState('')
  const [remplacement, setRemplacement] = useState('')
  const [modeleChoisi, setModeleChoisi] = useState('')
  const [voirFormules, setVoirFormules] = useState(false)
  const [barreFormule, setBarreFormule] = useState(true)
  const [colonneSam, setColonneSam] = useState(false)
  const [reperes, setReperes] = useState<Plage[]>([])
  const [fenetre, setFenetre] = useState<'imprimer' | 'tri' | 'separer' | 'liste' | null>(null)
  const [problemes, setProblemes] = useState<Probleme[] | null>(null)
  const [assistant, setAssistant] = useState<(EtatFonction & { cible: Pos }) | null>(null)
  const [tris, setTris] = useState<Array<{ c: number; croissant: boolean }>>([{ c: 1, croissant: true }])
  const [saisieListe, setSaisieListe] = useState('')
  const [separateur, setSeparateur] = useState(';')
  const [traitCouleur, setTraitCouleur] = useState<string | undefined>()
  const [recentes, setRecentes] = useState<string[]>(() => lireListe('marexgen:tableur-fonctions', []))
  const [rapides, setRapides] = useState<string[]>(() =>
    lireListe('marexgen:tableur-rapide', ['enregistrer', 'annuler', 'refaire', 'imprimer']))
  const [tvaPct, setTvaPct] = useState(18)
  const [demandeSam, setDemandeSam] = useState('')
  const [proposition, setProposition] = useState<Record<string, string> | null>(null)
  const [avantProposition, setAvantProposition] = useState<Classeur | null>(null)
  const [devisOuvert, setDevisOuvert] = useState(false)
  const [devisCols, setDevisCols] = useState({ designation: 'A', quantite: 'B', prix: 'C' })
  const passe = useRef<Classeur[]>([])
  const futur = useRef<Classeur[]>([])
  const grilleRef = useRef<HTMLDivElement>(null)
  const [defil, setDefil] = useState({ x: 0, y: 0, w: 900, h: 520 })
  const minuteurBrouillon = useRef<number | undefined>(undefined)
  const brouillonCharge = useRef(false)
  const brouillonPret = useRef(false)
  const remplissage = useRef<Plage | null>(null)
  const selectionGlissee = useRef(false)
  const editionRef = useRef<{ pos: Pos; texte: string } | null>(null)
  // Formule en cours : cliquer ou glisser sur des cases y écrit leur nom.
  const pointage = useRef<{ avant: string; apres: string; ref: string; ancre: Pos; champ: HTMLInputElement | null } | null>(null)
  const majEdition = (e: { pos: Pos; texte: string } | null) => {
    pointage.current = null
    editionRef.current = e
    setEdition(e)
  }
  const pointer = (cible: Pos) => {
    const p = pointage.current, e = editionRef.current
    if (!p || !e) return
    const ref = textePlage({
      c1: Math.min(p.ancre.c, cible.c), c2: Math.max(p.ancre.c, cible.c),
      l1: Math.min(p.ancre.l, cible.l), l2: Math.max(p.ancre.l, cible.l),
    })
    majEdition({ pos: e.pos, texte: p.avant + ref + p.apres })
    pointage.current = { ...p, ref }
    // Le curseur reste juste après le nom de la case, pour continuer à taper.
    const place = p.avant.length + ref.length
    requestAnimationFrame(() => { if (p.champ?.isConnected) p.champ.setSelectionRange(place, place) })
  }
  /** Vrai si le clic sur la case sert à la formule en cours. */
  const commencerPointage = (pos: Pos, ajouter = false): boolean => {
    const e = editionRef.current
    if (!e?.texte.startsWith('=')) return false
    const actif = document.activeElement
    const champ = actif instanceof HTMLInputElement && actif.value === e.texte ? actif : null
    const place = champ?.selectionStart ?? e.texte.length
    let p = pointage.current ?? { avant: e.texte.slice(0, place), apres: e.texte.slice(place), ref: '', champ }
    // Ctrl + clic dans une fonction : la case s'ajoute après un point-virgule.
    if (ajouter && p.ref && p.avant.split('(').length > p.avant.split(')').length) p = { ...p, avant: `${p.avant}${p.ref};` }
    if (!pointage.current && !/[=+\-*/^&(;:<>]\s*$/.test(p.avant)) return false
    pointage.current = { ...p, ancre: pos }
    pointer(pos)
    return true
  }
  // Recopie en cours (cadre visé), puis choix offert juste après.
  const [cadreRecopie, setCadreRecopie] = useState<Plage | null>(null)
  const cadreRecopieRef = useRef<Plage | null>(null)
  const viserRecopie = (p: Plage | null) => { cadreRecopieRef.current = p; setCadreRecopie(p) }
  const [recopie, setRecopie] = useState<{ avant: Classeur; apres: Classeur; source: Plage; cible: Plage; mode: ModeRecopie } | null>(null)
  // Autres plages choisies avec Ctrl ; valables tant que la sélection n'a pas recommencé ailleurs.
  const [autres, setAutres] = useState<{ plages: Plage[]; ancre: Pos } | null>(null)
  // Lot 18-2 E : limites de page (cochées par défaut), dessin sélectionné.
  const [limitesPage, setLimitesPage] = useState(() => {
    try { return localStorage.getItem('marexgen:tableur-limites') !== '0' } catch { return true }
  })
  const [formesRecentes, setFormesRecentes] = useState<string[]>(() => lireListe('marexgen:tableur-formes', []))
  const [dessinSel, setDessinSel] = useState<string | null>(null)
  const [dessinApercu, setDessinApercu] = useState<Dessin | null>(null)
  const [texteDessin, setTexteDessin] = useState('')
  const fichierImageRef = useRef<HTMLInputElement>(null)

  const feuille = classeur.feuilles[classeur.feuilleActive] ?? classeur.feuilles[0]!
  const resultats = useMemo(() => calculer(classeur), [classeur])
  const { maxCol, maxLigne } = useMemo(() => bornesFeuille(feuille), [feuille])
  const nbColonnes = Math.max(26, maxCol + 4)
  const nbLignes = Math.max(200, maxLigne + 30)
  const hauteur = HAUTEUR_LIGNE * zoom
  const largeurCol = useCallback(
    (c: number) => (feuille.largeurs?.[c] ?? LARGEUR_DEFAUT) * zoom,
    [feuille.largeurs, zoom],
  )
  const positionsCol = useMemo(() => {
    const pos = [0]
    for (let c = 1; c <= nbColonnes; c++) pos.push(pos[c - 1]! + largeurCol(c))
    return pos
  }, [nbColonnes, largeurCol])
  const lignesVisibles = useMemo(
    () => (feuille.filtre && Object.keys(feuille.filtres ?? {}).length
      ? lignesFiltrees(feuille, resultats, nbLignes)
      : Array.from({ length: nbLignes }, (_, i) => i + 1)),
    [feuille, resultats, nbLignes],
  )
  // Hauteur de chaque ligne : celle du fichier, sinon assez pour la plus
  // grande police et pour tout le texte des cases avec retour à la ligne.
  const hauteursAuto = useMemo(() => {
    const h = new Map<number, number>()
    for (const [ref, cellule] of Object.entries(feuille.cellules)) {
      const st = cellule.style
      if (!st?.taille && !st?.retourLigne) continue
      const r = analyserRef(ref)
      if (!r) continue
      const px = (st.taille ?? 10) * (4 / 3)
      let lignes = 1
      if (st.retourLigne) {
        const parLigne = Math.max(1, Math.floor(((feuille.largeurs?.[r.col] ?? LARGEUR_DEFAUT) - 13) / (px * 0.6)))
        const texte = formaterValeur(resultats.get(`${feuille.nom}!${ref}`) ?? { valeur: null }, st)
        lignes = texte.split('\n').reduce((n, t) => n + Math.max(1, Math.ceil(t.length / parLigne)), 0)
      }
      h.set(r.ligne, Math.max(h.get(r.ligne) ?? HAUTEUR_LIGNE, Math.ceil(lignes * px * 1.3 + 6)))
    }
    for (const [l, points] of Object.entries(feuille.hauteurs ?? {}))
      if (points) h.set(Number(l), Math.max(8, points * (4 / 3)))
    return h
  }, [feuille, resultats])
  const positionsLigne = useMemo(() => {
    const pos = [0]
    for (const l of lignesVisibles) pos.push(pos[pos.length - 1]! + (hauteursAuto.get(l) ?? HAUTEUR_LIGNE) * zoom)
    return pos
  }, [lignesVisibles, hauteursAuto, zoom])
  const rangLigne = useMemo(() => new Map(lignesVisibles.map((l, i) => [l, i])), [lignesVisibles])
  // Découpage en pages : recalculé quand la feuille change, jamais au
  // défilement (defil n'est pas une dépendance) — même fonction que
  // l'aperçu, l'impression et le PDF.
  const decoupage = useMemo(
    () => decouperPages(feuille, resultats, feuille.page ?? {}, {
      largeurDefaut: LARGEUR_DEFAUT, visibles: new Set(lignesVisibles), hauteurs: hauteursAuto,
    }),
    [feuille, resultats, lignesVisibles, hauteursAuto],
  )
  const bords = useMemo(
    () => bordsPage(feuille, decoupage, nbColonnes, lignesVisibles, LARGEUR_DEFAUT),
    [feuille, decoupage, nbColonnes, lignesVisibles],
  )
  const dessinChoisi = (feuille.dessins ?? []).find((d) => d.id === dessinSel) ?? null
  useEffect(() => { setTexteDessin(dessinChoisi?.texte ?? '') }, [dessinSel]) // eslint-disable-line react-hooks/exhaustive-deps

  const plage = {
    c1: Math.min(ancre.c, sel.c),
    c2: Math.max(ancre.c, sel.c),
    l1: Math.min(ancre.l, sel.l),
    l2: Math.max(ancre.l, sel.l),
  }
  const plages = autres?.ancre === ancre ? [...autres.plages, plage] : [plage]
  const pourChaqueCase = (action: (ref: string) => void) => {
    const vues = new Set<string>()
    for (const p of plages)
      for (let l = p.l1; l <= p.l2; l++)
        for (let c = p.c1; c <= p.c2; c++) {
          const ref = refTexte(c, l)
          if (!vues.has(ref)) { vues.add(ref); action(ref) }
        }
  }
  const refSel = refTexte(sel.c, sel.l)
  const celluleSel = feuille.cellules[refSel]
  const resultatSel = resultats.get(`${feuille.nom}!${refSel}`)

  // ── historique (100 étapes) ──────────────────────────────────────────
  const appliquer = useCallback((nouveau: Classeur) => {
    setClasseur((avant) => {
      passe.current = [...passe.current.slice(-99), cloner(avant)]
      futur.current = []
      return nouveau
    })
  }, [])
  const annuler = () => {
    const precedent = passe.current.pop()
    if (!precedent) return
    futur.current.push(cloner(classeur))
    setClasseur(precedent)
  }
  const refaire = () => {
    const suivant = futur.current.pop()
    if (!suivant) return
    passe.current.push(cloner(classeur))
    setClasseur(suivant)
  }

  // Feuille protégée : rien ne change par erreur, un seul contrôle pour tout.
  const verrouillee = () => {
    if (!feuille.protegee) return false
    setMessage('Cette feuille est protégée. Pour la modifier : Révision, puis Protéger la feuille.')
    return true
  }
  const majFeuille = (fn: (f: Feuille) => Feuille, reglage = false) => {
    if (!reglage && verrouillee()) return
    const copie = cloner(classeur)
    copie.feuilles[copie.feuilleActive] = fn(copie.feuilles[copie.feuilleActive]!)
    appliquer(copie)
  }

  const trier = (croissant: boolean, cles = [{ c: sel.c, croissant }]) => {
    if (verrouillee()) return
    try {
      const copie = cloner(classeur)
      // Tri stable : du critère le moins important au plus important.
      for (const cle of [...cles].reverse())
        copie.feuilles[copie.feuilleActive] = trierLignes(
          copie.feuilles[copie.feuilleActive]!, cle.c, cle.croissant, 2, copie,
        )
      appliquer(copie)
      setMessage('')
    } catch (e) {
      // Tri refusé (montants protégés) : explication, rien n'a bougé.
      setMessage(e instanceof Error ? e.message : 'Tri refusé.')
    }
  }

  // ── brouillon automatique + reprise ──────────────────────────────────
  useEffect(() => {
    if (!visible || brouillonCharge.current) return
    brouillonCharge.current = true
    void (async () => {
      const r = await app.TableurOutil('brouillon-lire', { id: ID_BROUILLON })
      if (r.classeur?.feuilles?.length) {
        setClasseur(r.classeur)
        if (r.nom) setNom(r.nom)
        setMessage(
          r.avertissements?.[0] ??
            'Brouillon repris automatiquement (fermeture brutale sans perte).',
        )
      } else if (r.avertissements?.length) setMessage(r.avertissements[0])
      // Écrire seulement après la reprise, sinon le classeur vide l'effacerait.
      brouillonPret.current = true
    })()
  }, [visible])

  // Un ordre après l'autre : une écriture en retard ne ressuscite pas un
  // brouillon supprimé.
  const fileBrouillon = useRef<Promise<unknown>>(Promise.resolve())
  const ecrireBrouillon = (commande: string, donnees: Record<string, unknown>) => {
    fileBrouillon.current = fileBrouillon.current.then(() => app.TableurOutil(commande, donnees)).catch(() => {})
  }
  useEffect(() => {
    if (!brouillonPret.current) return
    window.clearTimeout(minuteurBrouillon.current)
    minuteurBrouillon.current = window.setTimeout(() => {
      // Classeur vide : rien à reprendre au prochain démarrage.
      if (estVierge(classeur)) ecrireBrouillon('brouillon-supprimer', { id: ID_BROUILLON })
      else ecrireBrouillon('brouillon-ecrire', { id: ID_BROUILLON, classeur, nom })
    }, 900)
  }, [classeur, nom])

  // Correction 6 : « Brouillon repris » s'efface tout seul après
  // 5 secondes (ou par la croix). Il est affiché en surimpression
  // (voir tableur.css), donc la grille ne bouge ni à l'arrivée ni au départ.
  const messageBrouillon = message.startsWith('Brouillon repris')
  useEffect(() => {
    if (!messageBrouillon) return
    const minuteur = window.setTimeout(
      () => setMessage((m) => (m === message ? '' : m)),
      5000,
    )
    return () => window.clearTimeout(minuteur)
  }, [message, messageBrouillon])

  // ── mesure de la grille ──────────────────────────────────────────────
  useEffect(() => {
    const el = grilleRef.current
    if (!el) return
    const mesurer = () => {
      if (el.clientWidth > 0 && el.clientHeight > 0)
        setDefil((d) => ({ ...d, w: el.clientWidth, h: el.clientHeight }))
    }
    mesurer()
    if (typeof ResizeObserver === 'undefined') return
    const o = new ResizeObserver(mesurer)
    o.observe(el)
    return () => o.disconnect()
  }, [visible, plein])

  // ── proposition SAM (JSON de cellules, montrée avant acceptation) ────
  useEffect(() => {
    if (!propositionSam) return
    try {
      const debut = propositionSam.indexOf('{')
      const fin = propositionSam.lastIndexOf('}')
      const lu = JSON.parse(propositionSam.slice(debut, fin + 1))
      const cellules = lu.cellules ?? lu
      if (cellules && typeof cellules === 'object') {
        setProposition(cellules)
        setMessage('SAM propose des cellules : elles sont surlignées, à accepter ou refuser.')
      }
    } catch {
      setMessage('Proposition de SAM illisible : rien n’a été changé.')
    }
    surPropositionSamTraitee()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [propositionSam])

  const accepterProposition = () => {
    if (!proposition) return
    setAvantProposition(cloner(classeur))
    majFeuille((f) => {
      for (const [ref, texte] of Object.entries(proposition)) {
        if (analyserRef(ref)) f.cellules[ref.toUpperCase()] = analyserSaisie(String(texte))
      }
      return f
    })
    setProposition(null)
    setMessage('Proposition de SAM appliquée. « Annuler la proposition » reste possible.')
  }

  // ── saisie ───────────────────────────────────────────────────────────
  const texteCellule = (pos: Pos): string => {
    const c = feuille.cellules[refTexte(pos.c, pos.l)]
    if (!c) return ''
    if (c.f) return `=${c.f}`
    return c.v === null || c.v === undefined ? '' : String(c.v)
  }
  const validerEdition = (deplacer?: Pos) => {
    // Entrée puis blur ne doivent valider qu'une fois (historique propre).
    if (!editionRef.current) return
    const { pos } = editionRef.current
    const texte = fermerParentheses(editionRef.current.texte)
    // « =SOMME() » : attendre les cases au lieu d'écrire un 0 trompeur.
    const vide = /^=\s*([A-Za-zÀ-ÿ.]+)\(\s*\)$/.exec(texte)
    if (vide && TOUTES_FONCTIONS.some((x) => x.nom === vide[1]!.toUpperCase() && x.args.length)) {
      setMessage(`Choisis d’abord les cases à calculer dans ${vide[1]!.toUpperCase()}(…), ou Échap pour abandonner.`)
      if (!deplacer) majEdition(null)
      return
    }
    editionRef.current = null
    const permis = listeDe(feuille, pos.c, pos.l)
    if (permis && texte.trim() && !texte.startsWith('=') && !permis.includes(texte.trim())) {
      majEdition(null)
      setMessage(`${refTexte(pos.c, pos.l)} accepte seulement : ${permis.join(', ')}.`)
      return
    }
    majFeuille((f) => {
      const ref = refTexte(pos.c, pos.l)
      const ancienne = f.cellules[ref]
      const nouvelle = analyserSaisie(texte)
      if (ancienne?.style) nouvelle.style = { ...nouvelle.style, ...ancienne.style }
      if (ancienne?.note) nouvelle.note = ancienne.note
      if (texte.trim() === '' && !nouvelle.style && !nouvelle.note) delete f.cellules[ref]
      else f.cellules[ref] = nouvelle
      return f
    })
    majEdition(null)
    if (deplacer) {
      setSel(deplacer)
      setAncre(deplacer)
    }
    grilleRef.current?.focus()
  }
  const ecrirePlage = (cellules: Cellule[][], origine: Pos) => {
    majFeuille((f) => {
      cellules.forEach((ligne, dl) =>
        ligne.forEach((cellule, dc) => {
          const ref = refTexte(origine.c + dc, origine.l + dl)
          if (cellule.v === null && !cellule.f) delete f.cellules[ref]
          else f.cellules[ref] = cellule
        }),
      )
      return f
    })
  }

  // ── dessins (images et formes, lot 18-2 E) ───────────────────────────
  const majDessin = (id: string, partiel: Partial<Dessin>) =>
    majFeuille((f) => ({ ...f, dessins: (f.dessins ?? []).map((d) => (d.id === id ? { ...d, ...partiel } : d)) }))
  const supprimerDessin = (id: string) => {
    majFeuille((f) => ({ ...f, dessins: (f.dessins ?? []).filter((d) => d.id !== id) }))
    setDessinSel(null)
  }
  const planDessin = (id: string, sens: 1 | -1) => majFeuille((f) => {
    const dessins = [...(f.dessins ?? [])].sort((a, b) => (a.plan ?? 0) - (b.plan ?? 0))
    const i = dessins.findIndex((d) => d.id === id)
    const j = i + sens
    if (i < 0 || j < 0 || j >= dessins.length) return f
    ;[dessins[i], dessins[j]] = [dessins[j]!, dessins[i]!]
    return { ...f, dessins: dessins.map((d, k) => ({ ...d, plan: k })) }
  })
  const nouvelIdDessin = () => `d${Date.now().toString(36)}${Math.floor(Math.random() * 1e6).toString(36)}`
  const insererForme = (forme: FormeDessin) => {
    if (verrouillee()) return
    const ouvert = !accepteTexte(forme), droit = formeDe(forme).prst === 'line'
    // Décalée si une autre forme est déjà là : aucune n'en cache une autre.
    let d = 0
    while ((feuille.dessins ?? []).some((x) => x.colonne === sel.c && x.ligne === sel.l && Math.abs(x.dx - 6 - d) < 8 && Math.abs(x.dy - 6 - d) < 8)) d += 22
    const dessin: Dessin = {
      id: nouvelIdDessin(), type: 'forme', forme, colonne: sel.c, ligne: sel.l, dx: 6 + d, dy: 6 + d,
      largeur: droit ? 180 : estTrait(forme) ? 130 : 120, hauteur: droit ? 28 : estTrait(forme) ? 70 : 90,
      fond: ouvert || forme === 'zone-texte' ? undefined : '#dbe2ec', trait: '#46648c', epaisseur: 1.5,
      plan: (feuille.dessins ?? []).length,
    }
    const suite = [forme, ...formesRecentes.filter((x) => x !== forme)].slice(0, 12)
    setFormesRecentes(suite)
    ecrireListe('marexgen:tableur-formes', suite)
    majFeuille((f) => ({ ...f, dessins: [...(f.dessins ?? []), dessin] }))
    setDessinSel(dessin.id)
  }
  const insererImage = async (fichier: File) => {
    if (verrouillee()) return
    if (fichier.size > 5 * 1024 * 1024) return setMessage('Image trop grande : 5 Mo au plus.')
    const octets = new Uint8Array(await fichier.arrayBuffer())
    const info = analyserImage(octets)
    if (!info) return setMessage('Image refusée : PNG ou JPEG seulement (pas de SVG ni d’adresse web), et le contenu doit être une vraie image.')
    // Grande photo réduite, et toute photo JPEG réécrite : elle est posée dans
    // le bon sens (téléphone tourné) et sans ses données cachées (lieu, appareil).
    let image = ''
    let taille = { largeur: info.largeur, hauteur: info.hauteur }
    const maxDim = 1200
    if (info.format === 'jpeg' || Math.max(info.largeur, info.hauteur) > maxDim) {
      const url = URL.createObjectURL(fichier)
      try {
        const img = new Image()
        await new Promise<void>((ok, ko) => { img.onload = () => ok(); img.onerror = () => ko(new Error('image')); img.src = url })
        // Taille une fois la photo redressée, pas celle écrite dans le fichier.
        const ratio = Math.min(1, maxDim / Math.max(img.naturalWidth, img.naturalHeight))
        const toile = document.createElement('canvas')
        toile.width = Math.max(1, Math.round(img.naturalWidth * ratio)); toile.height = Math.max(1, Math.round(img.naturalHeight * ratio))
        toile.getContext('2d')!.drawImage(img, 0, 0, toile.width, toile.height)
        image = toile.toDataURL(info.format === 'jpeg' ? 'image/jpeg' : 'image/png', 0.85)
        taille = { largeur: toile.width, hauteur: toile.height }
      } catch {
        return setMessage('Image illisible : le fichier est abîmé.')
      } finally { URL.revokeObjectURL(url) }
    }
    if (!image) {
      let binaire = ''
      octets.forEach((o) => { binaire += String.fromCharCode(o) })
      image = `data:image/${info.format};base64,${btoa(binaire)}`
    }
    const ratio = taille.hauteur / taille.largeur
    const largeur = Math.min(360, Math.max(80, taille.largeur))
    const dessin: Dessin = {
      id: nouvelIdDessin(), type: 'image', image, formatImage: info.format,
      colonne: sel.c, ligne: sel.l, dx: 6, dy: 6, largeur, hauteur: Math.round(largeur * ratio),
      plan: (feuille.dessins ?? []).length,
    }
    majFeuille((f) => ({ ...f, dessins: [...(f.dessins ?? []), dessin] }))
    setDessinSel(dessin.id)
    setMessage('Image posée. Glisse-la, redimensionne-la par le coin, Suppr pour l’enlever.')
  }
  // Lot 18-2 F : Insertion > Signature / Cachet, posés comme une image
  // du patch E (déplacer, redimensionner, Suppr, annulation, feuille
  // protégée). Un clic pendant une formule ne la perturbe pas : on
  // demande de la terminer d'abord, comme pour un dessin choisi.
  const insererSignatureCachet = async (genre: 'signature' | 'cachet') => {
    if (verrouillee()) return
    if (editionRef.current) {
      return setMessage('Termine d’abord la saisie en cours, puis insère ' +
        (genre === 'signature' ? 'la signature.' : 'le cachet.'))
    }
    const r = await app.DocumentsOutil('signature-cachet-lire', {})
    const info = r?.[genre]
    if (r.erreur || !info?.present || !info.image) {
      return setMessage(genre === 'signature'
        ? 'Aucune signature enregistrée : crée-la dans Documents > Signature et cachet.'
        : 'Aucun cachet enregistré : crée-le dans Documents > Signature et cachet.')
    }
    const largeur = Math.round((Number(info.largeur_mm) || 45) * 96 / 25.4)
    const ratio = info.largeur_px > 0 ? info.hauteur_px / info.largeur_px : 0.4
    const dessin: Dessin = {
      id: nouvelIdDessin(), type: 'image', image: info.image, formatImage: 'png',
      colonne: sel.c, ligne: sel.l, dx: 6, dy: 6,
      largeur, hauteur: Math.max(10, Math.round(largeur * ratio)),
      plan: (feuille.dessins ?? []).length,
    }
    majFeuille((f) => ({ ...f, dessins: [...(f.dessins ?? []), dessin] }))
    setDessinSel(dessin.id)
    setMessage((genre === 'signature' ? 'Signature posée' : 'Cachet posé') +
      '. Glisse-le, redimensionne-le par le coin, Suppr pour l’enlever.')
  }
  // Position libre (px surface) → ancrage case + décalage, pour que le
  // dessin suive ses lignes et colonnes.
  const ancrerDessin = (x: number, y: number): Pick<Dessin, 'colonne' | 'ligne' | 'dx' | 'dy'> => {
    const gx = Math.max(0, x - LARGEUR_ENTETE), gy = Math.max(0, y - hauteur)
    let c = 1
    while (c < nbColonnes && positionsCol[c]! <= gx) c++
    let rang = 0
    while (rang < lignesVisibles.length - 1 && positionsLigne[rang + 1]! <= gy) rang++
    return {
      colonne: c, ligne: lignesVisibles[rang] ?? 1,
      dx: Math.round((gx - positionsCol[c - 1]!) / zoom), dy: Math.round((gy - positionsLigne[rang]!) / zoom),
    }
  }
  const glisserDessin = (e: React.MouseEvent, dessin: Dessin, mode: 'deplacer' | 'tourner' | Poignee) => {
    e.stopPropagation()
    e.preventDefault()
    // Formule en cours de saisie : le clic sur un dessin ne doit ni la
    // valider, ni l'annuler, ni voler le focus (précaution lot 18-2 E).
    if (edition) return
    setDessinSel(dessin.id)
    grilleRef.current?.focus()
    if (feuille.protegee) { verrouillee(); return }
    const departX = e.clientX, departY = e.clientY
    const depart: Cadre = {
      x: LARGEUR_ENTETE + positionsCol[dessin.colonne - 1]! + dessin.dx * zoom, y: hauteur + positionsLigne[rangLigne.get(dessin.ligne) ?? 0]! + dessin.dy * zoom,
      largeur: dessin.largeur, hauteur: dessin.hauteur, rotation: dessin.rotation ?? 0,
    }
    const zone = (e.currentTarget as HTMLElement).closest('.tableur-dessin')?.getBoundingClientRect()
    let apercu = dessin
    const bouger = (ev: MouseEvent) => {
      const dcx = (ev.clientX - departX) / zoom, dcy = (ev.clientY - departY) / zoom
      if (mode === 'deplacer') {
        apercu = { ...dessin, ...ancrerDessin(depart.x + dcx * zoom, depart.y + dcy * zoom) }
      } else if (mode === 'tourner') {
        if (!zone) return
        const angle = (Math.atan2(ev.clientY - (zone.top + zone.height / 2), ev.clientX - (zone.left + zone.width / 2)) * 180) / Math.PI + 90
        const pas = ev.shiftKey ? 15 : 1
        apercu = { ...dessin, rotation: ((Math.round(angle / pas) * pas) % 360 + 360) % 360 }
      } else {
        // Une photo garde ses proportions par les coins ; une forme avec Maj.
        const r = redimensionner({ ...depart, x: depart.x / zoom, y: depart.y / zoom }, mode, dcx, dcy, dessin.type === 'image' || ev.shiftKey)
        apercu = { ...dessin, ...ancrerDessin(r.x * zoom, r.y * zoom), largeur: r.largeur, hauteur: r.hauteur }
      }
      setDessinApercu(apercu)
    }
    const finir = () => {
      window.removeEventListener('mousemove', bouger)
      window.removeEventListener('mouseup', finir)
      setDessinApercu(null)
      if (JSON.stringify(apercu) !== JSON.stringify(dessin)) majDessin(dessin.id, apercu)
    }
    window.addEventListener('mousemove', bouger)
    window.addEventListener('mouseup', finir)
  }

  const surTouche = (e: React.KeyboardEvent) => {
    if (edition) return
    // Dessin sélectionné : flèches déplacent, Suppr enlève, Échap désélectionne.
    if (dessinChoisi && !(e.ctrlKey || e.metaKey)) {
      const pas = e.shiftKey ? 10 : 1
      const deplacements: Record<string, [number, number]> = {
        ArrowLeft: [-pas, 0], ArrowRight: [pas, 0], ArrowUp: [0, -pas], ArrowDown: [0, pas],
      }
      if (e.key === 'Delete' || e.key === 'Backspace') { supprimerDessin(dessinChoisi.id); e.preventDefault(); return }
      if (e.key === 'Escape') { setDessinSel(null); e.preventDefault(); return }
      const dep = deplacements[e.key]
      if (dep) {
        const rang = rangLigne.get(dessinChoisi.ligne) ?? 0
        const x = LARGEUR_ENTETE + positionsCol[dessinChoisi.colonne - 1]! + (dessinChoisi.dx + dep[0]) * zoom
        const y = hauteur + positionsLigne[rang]! + (dessinChoisi.dy + dep[1]) * zoom
        majDessin(dessinChoisi.id, ancrerDessin(x, y))
        e.preventDefault()
        return
      }
    }
    const bouger = (dc: number, dl: number, etendre = false) => {
      const cible = {
        c: Math.max(1, Math.min(nbColonnes, sel.c + dc)),
        l: Math.max(1, Math.min(nbLignes, sel.l + dl)),
      }
      setSel(cible)
      if (!etendre) setAncre(cible)
      e.preventDefault()
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
      if (e.shiftKey) refaire()
      else annuler()
      e.preventDefault()
    } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') {
      refaire()
      e.preventDefault()
    } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'c') {
      if (plages.length > 1) return setMessage('Copier marche sur une seule plage à la fois.')
      void navigator.clipboard?.writeText(
        versTSV(feuille, `${refTexte(plage.c1, plage.l1)}:${refTexte(plage.c2, plage.l2)}`, resultats),
      )
    } else if (e.key === 'ArrowDown') bouger(0, 1, e.shiftKey)
    else if (e.key === 'ArrowUp') bouger(0, -1, e.shiftKey)
    else if (e.key === 'ArrowRight') bouger(1, 0, e.shiftKey)
    else if (e.key === 'ArrowLeft') bouger(-1, 0, e.shiftKey)
    else if (e.key === 'Tab') bouger(e.shiftKey ? -1 : 1, 0)
    else if (e.key === 'Enter' || e.key === 'F2') {
      majEdition({ pos: sel, texte: texteCellule(sel) })
      e.preventDefault()
    } else if (e.key === 'Delete' || e.key === 'Backspace') {
      majFeuille((f) => {
        pourChaqueCase((ref) => {
          // Comme dans Excel : la valeur part, la mise en forme reste.
          const { style, note } = f.cellules[ref] ?? {}
          if (style || note) f.cellules[ref] = { v: null, style, note }
          else delete f.cellules[ref]
        })
        return f
      })
      e.preventDefault()
    } else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
      majEdition({ pos: sel, texte: e.key })
      e.preventDefault()
    }
  }

  const surColler = (e: React.ClipboardEvent) => {
    const texte = e.clipboardData.getData('text')
    if (!texte) return
    e.preventDefault()
    // Collage depuis Excel : TSV ; les formules gardent leurs références.
    ecrirePlage(depuisTSV(texte), { c: plage.c1, l: plage.l1 })
    setMessage('Collé. Les formules ont été gardées, le calcul est refait par le code.')
  }

  // ── mise en forme / structure ────────────────────────────────────────
  const styler = (style: Partial<StyleCellule>) =>
    majFeuille((f) => {
      pourChaqueCase((ref) => {
        const cellule = f.cellules[ref] ?? { v: null }
        // Nouveau format choisi : celui du fichier Excel ne s'applique plus.
        cellule.style = { ...cellule.style, ...style, ...('format' in style && { codeExcel: undefined }) }
        f.cellules[ref] = cellule
      })
      return f
    })

  const transformerAxe = (
    axe: 'ligne' | 'colonne',
    position: number,
    quantite: number,
  ) => {
    if (verrouillee()) return
    appliquer(insererRetirer(classeur, axe, position, quantite))
  }

  const deplacerAxe = (axe: 'ligne' | 'colonne', sens: 1 | -1) => {
    const position = axe === 'ligne' ? sel.l : sel.c
    const cible = position + sens
    if (cible < 1 || verrouillee()) return
    try {
      appliquer(echangerAxe(classeur, axe, position, cible))
      setMessage('')
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Déplacement refusé.')
      return
    }
    const ciblePos = axe === 'ligne' ? { c: sel.c, l: cible } : { c: cible, l: sel.l }
    setSel(ciblePos)
    setAncre(ciblePos)
  }

  const ecrireCalcul = (calcul: CalculRapide) => {
    if (verrouillee()) return
    if ('erreur' in calcul) { setMessage(calcul.erreur); return }
    majFeuille((f) => {
      for (const { c, l, f: formule } of calcul.formules) {
        const ref = refTexte(c, l), avant = f.cellules[ref]
        f.cellules[ref] = { f: formule, ...(avant?.style && { style: avant.style }), ...(avant?.note && { note: avant.note }) }
      }
      return f
    })
    majEdition(null)
    const { c, l } = calcul.formules[0]!
    setSel({ c, l })
    setAncre({ c, l })
    setMessage(calcul.formules.map((x) => `${refTexte(x.c, x.l)} = ${x.f}`).slice(0, 4).join(', ') + '.')
  }
  const sommeAutomatique = (fonction = 'SOMME') => {
    const calcul = plages.length > 1 ? calculPlages(feuille, resultats, plages, fonction) : calculRapide(feuille, resultats, plage, fonction)
    if (calcul) { ecrireCalcul(calcul); return }
    if (verrouillee()) return
    majEdition({ pos: sel, texte: `=${fonction}(` })
    setMessage('Clique ou glisse sur les cases à calculer, puis appuie sur Entrée.')
  }
  const calculerSurMontant = (formule: (ref: string) => string) =>
    ecrireCalcul(calculSurMontant(feuille, resultats, sel.c, sel.l, formule))

  // ── fichiers ─────────────────────────────────────────────────────────
  const classeurPourFichier = (): Classeur => {
    // Dernière valeur calculée jointe aux formules (Excel l'affiche).
    const copie = cloner(classeur)
    for (const f of copie.feuilles)
      for (const [ref, cellule] of Object.entries(f.cellules)) {
        const r = resultats.get(`${f.nom}!${ref}`)
        if (!cellule.f || !r) continue
        // Erreur : le code d'erreur part dans le fichier, jamais un vieux montant.
        cellule.v = r.erreur ? r.erreur : r.valeur
        if (r.erreur) cellule.erreur = r.erreur
        else delete cellule.erreur
      }
    return copie
  }
  const enregistrer = async (format: 'xlsx' | 'csv' | 'pdf', pageForcee?: { html: string; marge: number }): Promise<boolean> => {
    // Dessin Excel non affichable : signalé AVANT l'enregistrement, jamais
    // perdu en silence.
    const inconnus = classeur.feuilles.flatMap((f) => (f.dessinsInconnus ?? []).map((x) => `${f.nom} : ${x}`))
    let confirmerDessinsInconnus = false
    if (format === 'xlsx' && inconnus.length) {
      if (!window.confirm(`Ce classeur contient des dessins que MarexGen ne sait pas afficher :\n${inconnus.join('\n')}\nIls ne seront pas dans le fichier enregistré. Continuer quand même ?`)) return false
      confirmerDessinsInconnus = true
    }
    // Même nom que le fichier ouvert : c'est lui que l'on met à jour.
    let cible = format === 'xlsx' && courant?.nom === nom ? courant : null
    if (cible?.origine && !cible.accord) {
      const rep = await poser({
        titre: 'Enregistrer dans ton fichier du PC ?',
        texte: `« ${nom}.xlsx » sera remplacé par ta nouvelle version. Une sauvegarde de l’ancien est gardée dans data/documents/tableurs/sauvegardes.`,
        liste: cible.pertes?.map((x) => `Ne sera pas gardé : ${x}`), sinon: 'Non : une copie sera enregistrée dans MarexGen.',
      })
      if (!rep) return false
      if (rep === 'non') { cible = null; setCourant(null) }
    }
    if (cible?.origine) {
      setOccupe(true)
      const r = await app.TableurOutil('enregistrer-original', {
        origine: cible.origine, empreinte: cible.empreinte, premiere: !cible.accord, classeur: classeurPourFichier(), confirmerDessinsInconnus,
      })
      setOccupe(false)
      if (r.erreur) { setMessage(r.erreur); return false }
      sauve.current = classeur.feuilles
      setCourant({ ...cible, empreinte: r.empreinte, accord: true })
      setMessage(`Enregistré dans ton fichier « ${r.nom} ».`)
      return true
    }
    setOccupe(true)
    const commande =
      format === 'xlsx' ? 'enregistrer' : format === 'csv' ? 'csv-ecrire' : 'exporter-pdf'
    // PDF : la page de l'aperçu d'impression, donc le même découpage,
    // avec le même papier et la même orientation.
    const pageNorm = normaliserPage(feuille.page ?? {})
    const pdf = format === 'pdf'
      ? {
          html: apercuImpression(false).html, marge: MARGES_MM[pageNorm.marges],
          format: pageNorm.format, orientation: pageNorm.orientation, ...pageForcee,
        }
      : {}
    let r = await app.TableurOutil(commande, { nom, classeur: classeurPourFichier(), confirmerDessinsInconnus, ...pdf, ...(cible?.chemin && { ecraser: true, annee: cible.annee }) })
    if (r.erreur && /existe|écraser/i.test(String(r.erreur))) {
      if (window.confirm(`${r.erreur}\nÉcraser le fichier existant ?`))
        r = await app.TableurOutil(commande, {
          nom, classeur: classeurPourFichier(), confirmerDessinsInconnus, ...pdf, ecraser: true,
        })
    }
    setOccupe(false)
    if (r.erreur) setMessage(r.erreur)
    else {
      if (format === 'xlsx') {
        sauve.current = classeur.feuilles
        setCourant({ nom, chemin: r.chemin, annee: r.annee })
      }
      setMessage(r.note ?? `Enregistré : ${r.fichier?.nom ?? nom} (data/documents/tableurs/).`)
      const f = r.fichier_pdf ?? r.fichier
      if (format === 'pdf' && f && surLireDocument) surLireDocument(f)
    }
    return !r.erreur
  }

  // ── ouvrir, fermer, supprimer ────────────────────────────────────────
  /** Remplace le classeur affiché ; l'historique repart de zéro. */
  const charger = (c: Classeur, nouveauNom: string, fichier: Courant | null) => {
    passe.current = []
    futur.current = []
    sauve.current = c.feuilles
    setClasseur(c)
    setNom(nouveauNom)
    setCourant(fichier)
    setModeleChoisi('')
    setProposition(null)
    setDessinSel(null)
    majEdition(null)
    setSel({ c: 1, l: 1 })
    setAncre({ c: 1, l: 1 })
  }
  /** « Sauvegarder ? » seulement s'il y a quelque chose à perdre. */
  const peutQuitter = async (): Promise<boolean> => {
    if (estVierge(classeur) || sauve.current === classeur.feuilles) return true
    const rep = await poser({ titre: `Sauvegarder « ${nom} » ?`, texte: 'Ce classeur a des changements qui ne sont pas enregistrés.', sinon: 'Non : ces changements seront perdus.' })
    if (!rep) return false
    return rep === 'non' || enregistrer('xlsx')
  }
  const vider = () => {
    window.clearTimeout(minuteurBrouillon.current)
    ecrireBrouillon('brouillon-supprimer', { id: ID_BROUILLON })
    charger(classeurVide(), 'Classeur sans titre', null)
  }
  const fermerClasseur = async () => {
    if (!(await peutQuitter())) return
    vider()
    setMessage('Classeur fermé.')
  }
  const supprimerClasseur = async (f?: { nom: string; chemin?: string }) => {
    const cible = f ?? { nom, chemin: courant?.chemin }
    if (!f && !cible.chemin && estVierge(classeur)) return setMessage('Il n’y a rien à supprimer.')
    const rep = await poser({
      titre: 'Supprimer ?', danger: true,
      texte: `« ${cible.nom} »`,
      sinon: cible.chemin ? 'Attention : le fichier sera retiré de MarexGen et mis dans la corbeille de Windows.'
        : courant?.origine ? 'Attention : tes changements seront perdus. Ton fichier du PC n’est pas supprimé.'
          : 'Attention : ce classeur n’a jamais été enregistré. Il sera perdu pour de bon.',
    })
    if (rep !== 'oui') return
    if (cible.chemin) {
      const r = await app.TableurOutil('supprimer', { chemin: cible.chemin })
      if (r.erreur) return setMessage(r.erreur)
      setFichiers((liste) => liste.filter((x) => x.chemin !== cible.chemin))
    }
    if (!f || f.chemin === courant?.chemin) vider()
    setMessage(`« ${cible.nom} » est supprimé.`)
  }
  const ouvrirListe = async () => {
    const r = await app.TableurOutil('liste', {})
    setFichiers(r.fichiers ?? [])
    setListeOuverte(true)
    if (r.erreur) setMessage(r.erreur)
  }
  const ouvrirFichier = async (f: any) => {
    setListeOuverte(false)
    if (!(await peutQuitter())) return
    setOccupe(true)
    const r = await app.TableurOutil('ouvrir', { chemin: f.chemin ?? f.relatif ?? f.nom, nom: f.nom })
    setOccupe(false)
    if (r.erreur) setMessage(r.erreur)
    else if (r.classeur) {
      const court = String(f.nom ?? 'Classeur').replace(/\.(xlsx|csv)$/i, '')
      charger(r.classeur, court, /\.csv$/i.test(String(f.nom)) ? null : { nom: court, chemin: f.chemin, annee: f.annee })
      setMessage((r.avertissements ?? []).join(' ') || 'Classeur ouvert.')
    }
  }
  const ouvrirPC = async () => {
    setOccupe(true)
    const r = await app.TableurOuvrirPC()
    setOccupe(false)
    if (r.erreur) return setMessage(r.erreur)
    if (!r.classeur) return
    const pertes: string[] = r.avertissements ?? []
    if (pertes.length && await poser({
      titre: 'Une partie de ce fichier ne sera pas gardée', liste: pertes, oui: 'Ouvrir une copie', non: 'Annuler',
      texte: 'Tu peux travailler sur une copie. Ton fichier du PC restera intact.',
    }) !== 'oui') return
    if (!(await peutQuitter())) return
    const court = String(r.nom ?? 'Classeur').replace(/\.(xlsx|csv)$/i, '')
    const direct = !!r.origine && !pertes.length
    charger(r.classeur, direct ? court : `${court} (copie)`, direct ? { nom: court, origine: r.origine, empreinte: r.empreinte, pertes: r.pertes } : null)
    setMessage(direct ? `« ${r.nom} » est ouvert.` : 'Copie ouverte. Ton fichier du PC n’a pas été touché.')
  }

  // Correction 9 (affichage seulement) : largeur ajustée au contenu.
  // Sert au double-clic sur le bord d'une colonne et, à l'ouverture
  // d'un modèle, à garantir que tous les titres tiennent en entier
  // (on n'élargit que si le contenu déborde, jamais on ne rétrécit
  // la largeur prévue par le modèle ; tableur.ts est inchangé).
  const mesurerTexte = (texte: string, gras: boolean): number => {
    if (contexteMesure === undefined) {
      try {
        contexteMesure = document.createElement('canvas').getContext('2d')
      } catch {
        contexteMesure = null
      }
    }
    if (contexteMesure) {
      contexteMesure.font = `${gras ? '700' : '400'} 13px 'JetBrains Mono', monospace`
      return contexteMesure.measureText(texte).width
    }
    // Repli (environnement sans canvas) : estimation prudente.
    return texte.length * (gras ? 8.4 : 7.9)
  }
  const largeurAjusteeColonne = (
    f: Feuille,
    c: number,
    res: ReturnType<typeof calculer>,
  ): number => {
    let besoin = mesurerTexte(colonneLettres(c), true)
    for (const [ref, cellule] of Object.entries(f.cellules)) {
      const r = analyserRef(ref)
      if (!r || r.col !== c) continue
      const texte = formaterValeur(
        res.get(`${f.nom}!${ref}`) ?? { valeur: cellule.v ?? null },
        cellule.style,
      )
      for (const ligne of texte.split('\n'))
        besoin = Math.max(besoin, mesurerTexte(ligne, !!cellule.style?.gras))
    }
    // Marges intérieures de la case (6 px de chaque côté) + bordure + air.
    return Math.min(480, Math.max(36, Math.ceil(besoin) + 19))
  }
  const ajusterLargeursModele = (copie: Classeur): Classeur => {
    const res = calculer(copie)
    for (const f of copie.feuilles) {
      const { maxCol } = bornesFeuille(f)
      f.largeurs = { ...f.largeurs }
      for (let c = 1; c <= maxCol; c++)
        f.largeurs[c] = Math.max(
          f.largeurs[c] ?? LARGEUR_DEFAUT,
          largeurAjusteeColonne(f, c, res),
        )
    }
    return copie
  }
  const ajusterColonneAuContenu = (c: number) => {
    const largeur = largeurAjusteeColonne(feuille, c, resultats)
    setClasseur((avant) => {
      const copie = cloner(avant)
      const f = copie.feuilles[copie.feuilleActive]!
      f.largeurs = { ...f.largeurs, [c]: largeur }
      return copie
    })
  }

  const nouveau = async (idModele?: string) => {
    if (!(await peutQuitter())) return
    const modele = modeles().find((m) => m.id === idModele)
    charger(modele ? ajusterLargeursModele(cloner(modele.classeur)) : classeurVide(), modele ? modele.nom : 'Classeur sans titre', null)
    setModeleChoisi(modele ? modele.id : '')
  }

  const demanderSam = (demande: string) => {
    const resume: string[] = []
    for (const [ref, cellule] of Object.entries(feuille.cellules).slice(0, 200))
      if (cellule.f || (cellule.v !== null && cellule.v !== undefined && cellule.v !== '')) {
        const erreur = resultats.get(`${feuille.nom}!${ref}`)?.erreur
        resume.push(`${ref}=${cellule.f ? `=${cellule.f}` : String(cellule.v)}${erreur ? ` (${erreur})` : ''}`)
      }
    const parti = surDemanderSam(
      `Tableur, feuille « ${feuille.nom} », sélection ${textePlage(plage)}. Cellules actuelles : ${resume.join(' ; ') || '(vide)'}. ` +
        `Demande : ${demande.trim()}. Réponds court, en français simple. ` +
        'Si des cellules sont à écrire, ajoute à la fin un JSON {"cellules":{"A1":"=SOMME(B1:B9)"}} ' +
        'entre :::proposition-document et :::. Écris des formules ' +
        'françaises (séparateur ;), jamais des résultats calculés de tête.',
    )
    if (parti === false) {
      setMessage('SAM est déjà occupé. Attends la fin de sa réponse, puis renvoie ta demande.')
      return
    }
    setColonneSam(true)
    setDemandeSam('')
  }

  const creerDevis = () => {
    const col = (lettre: string) =>
      Math.max(1, lettre.toUpperCase().charCodeAt(0) - 64)
    const lignes: Array<Record<string, any>> = []
    for (let l = plage.l1; l <= plage.l2; l++) {
      const designation = resultats.get(
        `${feuille.nom}!${refTexte(col(devisCols.designation), l)}`,
      )?.valeur
      if (!designation) continue
      const quantite = resultats.get(
        `${feuille.nom}!${refTexte(col(devisCols.quantite), l)}`,
      )?.valeur
      const prix = resultats.get(
        `${feuille.nom}!${refTexte(col(devisCols.prix), l)}`,
      )?.valeur
      lignes.push({
        designation: String(designation),
        quantite: typeof quantite === 'number' ? quantite : 1,
        prix_unitaire: typeof prix === 'number' ? prix : '',
      })
    }
    if (!lignes.length) {
      setMessage('Aucune ligne de devis dans la sélection : vérifiez les colonnes choisies.')
      return
    }
    setDevisOuvert(false)
    surCreerDevis(lignes)
  }

  // ── rendu grille virtualisée ─────────────────────────────────────────
  const lignePixel = (y: number): number => {
    let bas = 0
    let haut = lignesVisibles.length
    while (bas < haut) {
      const milieu = (bas + haut) >> 1
      if (positionsLigne[milieu + 1]! <= y) bas = milieu + 1
      else haut = milieu
    }
    return bas
  }
  const premiereLigne = Math.max(0, lignePixel(defil.y) - 2)
  const derniereLigne = Math.min(lignesVisibles.length, lignePixel(defil.y + defil.h) + 3)
  let premiereCol = 1
  while (premiereCol < nbColonnes && positionsCol[premiereCol]! < defil.x) premiereCol++
  premiereCol = Math.max(1, premiereCol - 1)
  let derniereCol = premiereCol
  while (
    derniereCol < nbColonnes &&
    positionsCol[derniereCol]! < defil.x + defil.w
  )
    derniereCol++

  const fusions = feuille.fusions ?? []
  const celluleFusionnee = (c: number, l: number) =>
    fusions.some((f) => {
      const [a, b] = f.split(':')
      const ra = analyserRef(a ?? '')
      const rb = analyserRef(b ?? '')
      return (
        ra && rb && c >= ra.col && c <= rb.col && l >= ra.ligne && l <= rb.ligne &&
        !(c === ra.col && l === ra.ligne)
      )
    })
  const etendueFusion = (c: number, l: number) => {
    for (const f of fusions) {
      const [a, b] = f.split(':')
      const ra = analyserRef(a ?? '')
      const rb = analyserRef(b ?? '')
      if (ra && rb && ra.col === c && ra.ligne === l)
        return { cols: rb.col - ra.col + 1, lignes: rb.ligne - ra.ligne + 1 }
    }
    return { cols: 1, lignes: 1 }
  }

  const COULEURS_REF = ['#3f78b5', '#b0563f', '#7a609b', '#4f8a4a', '#b9852c', '#3f9fb4']
  const rendreCellule = (c: number, l: number, indexLigne: number) => {
    if (celluleFusionnee(c, l)) return null
    const ref = refTexte(c, l)
    const cellule = feuille.cellules[ref]
    const r = (essaiRecopie ?? resultats).get(`${feuille.nom}!${ref}`)
    const style = cellule?.style
    const etendue = etendueFusion(c, l)
    const largeur =
      positionsCol[Math.min(nbColonnes, c + etendue.cols - 1)]! -
      positionsCol[c - 1]!
    const proposee = proposition && ref in proposition
    const bords = cotes(style)
    const sansTrait = feuille.quadrillage === false ? '1px solid transparent' : undefined
    const choixListe = c === sel.c && l === sel.l && !edition ? listeDe(feuille, c, l) : null
    return (
      <div
        key={ref}
        role="gridcell"
        aria-label={ref}
        data-ref={ref}
        className={`tableur-cellule${
          c === sel.c && l === sel.l ? ' active' : ''
        }${proposee ? ' proposee' : ''}${reperes.some((p) => estDansPlage(p, c, l)) ? ' repere' : ''}${cellule?.note ? ' avec-note' : ''}`}
        style={{
          left: LARGEUR_ENTETE + positionsCol[c - 1]!,
          top: hauteur + positionsLigne[indexLigne]!,
          width: largeur,
          height: positionsLigne[Math.min(lignesVisibles.length, indexLigne + etendue.lignes)]! - positionsLigne[indexLigne]!,
          fontWeight: style?.gras ? 700 : undefined,
          fontStyle: style?.italique ? 'italic' : undefined,
          color: couleurTexteLisible(style),
          background: couleurAffichee(style?.fond),
          borderLeft: cssBord(bords.g, 'var(--texte)'),
          borderRight: cssBord(bords.d, 'var(--texte)') ?? sansTrait,
          borderTop: cssBord(bords.h, 'var(--texte)'),
          borderBottom: cssBord(bords.b, 'var(--texte)') ?? sansTrait,
          fontFamily: style?.police ? `'${style.police}', var(--police, sans-serif)` : undefined,
          textDecoration: [style?.souligne && 'underline', style?.barre && 'line-through'].filter(Boolean).join(' ') || undefined,
          alignContent: style?.vertical === 'haut' ? 'start' : style?.vertical === 'bas' ? 'end' : 'center',
          textAlign:
            style?.alignement === 'centre'
              ? 'center'
              : style?.alignement === 'droite' ||
                  (!style?.alignement && typeof r?.valeur === 'number')
                ? 'right'
                : 'left',
          whiteSpace: style?.retourLigne ? 'normal' : 'nowrap',
          fontSize: (style?.taille ? style.taille * (4 / 3) : 13) * zoom,
        }}
        title={
          r?.erreur
            ? `${r.erreur} — ${r.explication ?? ''}`
            : r?.avertissement
              ? r.avertissement
            : proposee
              ? `Proposition SAM : ${proposition[ref]}`
              : cellule?.note ? `Commentaire : ${cellule.note}` : undefined
        }
        onMouseDown={(e) => {
          if (e.button !== 0) return
          setDessinSel(null)
          const pos = { c, l }
          const e0 = editionRef.current
          if (e0?.pos.c === c && e0.pos.l === l) return // clic dans la case en cours de saisie
          const ajouter = e.ctrlKey || e.metaKey
          if (commencerPointage(pos, ajouter)) { e.preventDefault(); suivreSouris(pointer); return }
          e.preventDefault() // pas de sélection de texte qui gêne le glisser
          if (ajouter) setAutres({ plages, ancre: pos })
          setSel(pos)
          if (!e.shiftKey || ajouter) setAncre(pos)
          selectionGlissee.current = true
          grilleRef.current?.focus()
          suivreSouris((x) => setSel((avant) => (avant.c === x.c && avant.l === x.l ? avant : x)))
        }}
        onMouseEnter={(e) => {
          if (remplissage.current) viserRecopie(plageRecopie(remplissage.current, c, l))
          else if (pointage.current && e.buttons === 1) pointer({ c, l })
          else if (selectionGlissee.current) setSel({ c, l })
        }}
        onDoubleClick={() => majEdition({ pos: { c, l }, texte: texteCellule({ c, l }) })}
      >
        {edition && edition.pos.c === c && edition.pos.l === l ? (
          <input
            aria-label={`Éditer ${ref}`}
            // Saisie dans la barre de formule : elle garde le clavier.
            autoFocus={document.activeElement?.getAttribute('aria-label') !== 'Barre de formule'}
            value={edition.texte}
            onChange={(e) => majEdition({ pos: edition.pos, texte: e.target.value })}
            onKeyDown={(e) => {
              if (e.key === 'Enter')
                validerEdition({ c, l: Math.min(nbLignes, l + 1) })
              else if (e.key === 'Tab') {
                e.preventDefault()
                validerEdition({ c: Math.min(nbColonnes, c + (e.shiftKey ? -1 : 1)), l })
              } else if (e.key === 'Escape') {
                majEdition(null)
                grilleRef.current?.focus()
              }
              e.stopPropagation()
            }}
            onBlur={() => validerEdition()}
          />
        ) : r?.erreur ? (
          // Sur un fond choisi, l'erreur garde la couleur lisible de la case.
          <span
            className="tableur-erreur"
            style={style?.fond ? { color: couleurTexteLisible(style) } : undefined}
          >
            {r.erreur}
          </span>
        ) : voirFormules && cellule?.f ? (
          `=${cellule.f}`
        ) : (
          formaterValeur(r ?? { valeur: null }, style)
        )}
        {l === 1 && feuille.filtre && !edition && (
          <span className={`tableur-fleche${feuille.filtres?.[c] ? ' actif' : ''}`} onMouseDown={(e) => e.stopPropagation()}>
            <Deroulant libelle={`Filtrer la colonne ${colonneLettres(c)}`} classe="tableur-bouton-fleche" chevron={false}
              bouton={<Icone nom={feuille.filtres?.[c] ? 'filtre' : 'chevron'} taille={13} />}>
              {() => {
                const toutes = valeursColonne(feuille, resultats, c)
                const gardees = new Set(feuille.filtres?.[c] ?? toutes)
                const garder = (valeurs?: string[]) => majFeuille((f) => {
                  const filtres = { ...f.filtres }
                  if (valeurs && valeurs.length < toutes.length) filtres[c] = valeurs
                  else delete filtres[c]
                  return { ...f, filtres }
                }, true)
                return (
                  <div className="tableur-filtre">
                    <button type="button" onClick={() => garder()}>Tout montrer</button>
                    {toutes.slice(0, 300).map((v) => (
                      <label key={v}><input type="checkbox" checked={gardees.has(v)}
                        onChange={(e) => garder(toutes.filter((x) => (x === v ? e.target.checked : gardees.has(x))))} />{v || '(vides)'}</label>
                    ))}
                  </div>
                )
              }}
            </Deroulant>
          </span>
        )}
        {choixListe && (
          <span className="tableur-fleche" onMouseDown={(e) => e.stopPropagation()}>
            <Deroulant libelle={`Choisir pour ${ref}`} classe="tableur-bouton-fleche" chevron={false} bouton={<Icone nom="chevron" taille={13} />}>
              {(fermer) => choixListe.map((v) => <Choix key={v} libelle={v} actif={cellule?.v === v} clic={() => {
                fermer()
                majFeuille((f) => {
                  const { style: st, note } = f.cellules[ref] ?? {}
                  f.cellules[ref] = { ...analyserSaisie(v), ...(st && { style: st }), ...(note && { note }) }
                  return f
                })
              }} />)}
            </Deroulant>
          </span>
        )}
      </div>
    )
  }

  /** Suit la souris jusqu'au relâchement, même hors de la grille : la vue
   *  défile au bord et la sélection ne reste jamais « collée ». */
  const suivreSouris = (surCase: (p: Pos) => void) => {
    let dernier: MouseEvent | null = null
    const agir = (ev: MouseEvent) => {
      const g = grilleRef.current, cadre = g?.getBoundingClientRect()
      if (!g || !cadre || !cadre.width) return
      const pas = (v: number, a: number, b: number) => (v < a ? Math.max(-40, v - a) : v > b ? Math.min(40, v - b) : 0)
      const dx = pas(ev.clientX, cadre.left + LARGEUR_ENTETE, cadre.left + g.clientWidth)
      const dy = pas(ev.clientY, cadre.top + hauteur, cadre.top + g.clientHeight)
      if (dx || dy) { g.scrollLeft += dx; g.scrollTop += dy }
      const x = Math.min(Math.max(ev.clientX, cadre.left), cadre.left + g.clientWidth - 1) - cadre.left + g.scrollLeft - LARGEUR_ENTETE
      const y = Math.min(Math.max(ev.clientY, cadre.top), cadre.top + g.clientHeight - 1) - cadre.top + g.scrollTop - hauteur
      let c = 1
      while (c < nbColonnes && positionsCol[c]! <= x) c++
      let rang = 0
      while (rang < lignesVisibles.length - 1 && positionsLigne[rang + 1]! <= y) rang++
      surCase({ c, l: lignesVisibles[rang] ?? 1 })
    }
    const bouger = (ev: MouseEvent) => {
      if (ev.buttons === 0) return finir()
      dernier = ev
      agir(ev)
    }
    const minuteur = window.setInterval(() => { if (dernier) agir(dernier) }, 50)
    const finir = () => {
      window.clearInterval(minuteur)
      window.removeEventListener('mousemove', bouger)
      window.removeEventListener('mouseup', finir)
      window.removeEventListener('blur', finir)
      selectionGlissee.current = false
      if (remplissage.current) terminerRecopie()
    }
    window.addEventListener('mousemove', bouger)
    window.addEventListener('mouseup', finir)
    window.addEventListener('blur', finir)
  }
  const terminerRecopie = () => {
    const source = remplissage.current, cible = cadreRecopieRef.current
    remplissage.current = null
    viserRecopie(null)
    if (!source || !cible) return
    const apres = { ...classeur, feuilles: classeur.feuilles.map((f, i) => (i === classeur.feuilleActive ? recopier(f, source, cible) : f)) }
    appliquer(apres)
    setRecopie({ avant: classeur, apres, source, cible, mode: 'auto' })
    setAncre({ c: cible.c1, l: cible.l1 })
    setSel({ c: cible.c2, l: cible.l2 })
  }
  /** Changer d'avis après la recopie : on repart de l'état d'avant. */
  const changerRecopie = (mode: ModeRecopie) => {
    if (!recopie) return
    const { avant, source, cible } = recopie
    const apres = { ...avant, feuilles: avant.feuilles.map((f, i) => (i === avant.feuilleActive ? recopier(f, source, cible, mode) : f)) }
    setClasseur(apres)
    setRecopie({ ...recopie, apres, mode })
  }
  // Valeurs montrées pendant que l'on tire, avant de relâcher.
  const essaiRecopie = useMemo(() => {
    if (!cadreRecopie || !remplissage.current) return null
    const f = recopier(feuille, remplissage.current, cadreRecopie)
    return calculer({ ...classeur, feuilles: classeur.feuilles.map((x, i) => (i === classeur.feuilleActive ? f : x)) })
  }, [cadreRecopie, feuille, classeur])
  /** Rectangle à l'écran d'une plage, lignes filtrées comprises. */
  const rectPlage = (p: Plage) => {
    let a = -1, b = -1
    for (let l = p.l1; l <= p.l2; l++) { const x = rangLigne.get(l); if (x !== undefined) { if (a < 0) a = x; b = x } }
    if (a < 0 || p.c1 > nbColonnes) return null
    const left = LARGEUR_ENTETE + positionsCol[p.c1 - 1]!, top = hauteur + positionsLigne[a]!
    return { left, top, width: LARGEUR_ENTETE + positionsCol[Math.min(nbColonnes, p.c2)]! - left, height: hauteur + positionsLigne[b + 1]! - top }
  }
  // Cases de la formule en cours, chacune avec sa couleur.
  const casesFormule = useMemo(() => {
    if (!edition?.texte.startsWith('=')) return []
    try {
      return referencesFormule(edition.texte.slice(1))
        .filter((x) => x.feuille === null || x.feuille.toLowerCase() === feuille.nom.toLowerCase())
        .slice(0, 40)
        .map(({ r1, r2 }) => {
          const b = r2 ?? r1
          return { c1: Math.min(r1.col, b.col), c2: Math.max(r1.col, b.col), l1: Math.min(r1.ligne, b.ligne), l2: Math.max(r1.ligne, b.ligne) }
        })
    } catch { return [] } // formule pas encore complète
  }, [edition, feuille.nom])

  // ── assistant de fonction, repères, impression (lot 18-2 D) ─────────
  const refCible = assistant ? refTexte(assistant.cible.c, assistant.cible.l) : ''
  const formuleEssai = assistant?.fonction ? formuleAssistee(assistant.fonction.nom, assistant.args) : ''
  const resultatEssai = useMemo(() => {
    if (!formuleEssai) return ''
    const essai: Classeur = {
      ...classeur,
      feuilles: classeur.feuilles.map((f, i) => (i === classeur.feuilleActive
        ? { ...f, cellules: { ...f.cellules, [refCible]: { f: formuleEssai } } } : f)),
    }
    const r = calculer(essai).get(`${feuille.nom}!${refCible}`)
    return r ? (r.erreur ? `${r.erreur}, ${r.explication ?? ''}` : formaterValeur(r, feuille.cellules[refCible]?.style)) : ''
  }, [formuleEssai, classeur, refCible, feuille])
  const ouvrirAssistant = (nomFonction?: string) => {
    const fonction = TOUTES_FONCTIONS.find((f) => f.nom === nomFonction) ?? null
    setAssistant({ fonction, args: fonction?.args.map(() => '') ?? [], actif: 0, cible: sel })
  }
  // Assistant ouvert : les cases choisies dans la grille remplissent le champ actif.
  useEffect(() => {
    setAssistant((a) => {
      if (!a?.fonction?.args.length) return a
      const choix = { c1: Math.min(ancre.c, sel.c), c2: Math.max(ancre.c, sel.c), l1: Math.min(ancre.l, sel.l), l2: Math.max(ancre.l, sel.l) }
      if (sel.c === a.cible.c && sel.l === a.cible.l && ancre.c === sel.c && ancre.l === sel.l) return a
      return { ...a, args: a.args.map((v, i) => (i === a.actif ? [...(autres?.ancre === ancre ? autres.plages : []), choix].map(textePlage).join(';') : v)) }
    })
  }, [sel, ancre])
  const insererAssistant = () => {
    if (!assistant?.fonction) return
    const { fonction, cible } = assistant
    majFeuille((f) => {
      const avant = f.cellules[refCible]
      f.cellules[refCible] = { f: formuleEssai, ...(avant?.style && { style: avant.style }), ...(avant?.note && { note: avant.note }) }
      return f
    })
    const suite = [fonction.nom, ...recentes.filter((n) => n !== fonction.nom)].slice(0, 6)
    setRecentes(suite)
    ecrireListe('marexgen:tableur-fonctions', suite)
    setAssistant(null)
    setSel(cible)
    setAncre(cible)
  }
  const montrerReperes = (liste: Plage[], rien: string) => {
    setReperes(liste)
    setMessage(liste.length ? `${liste.length} repère(s) affiché(s) : ${liste.slice(0, 8).map(textePlage).join(', ')}.` : rien)
  }
  const reglerPage = (page: NonNullable<Feuille['page']>) => majFeuille((f) => ({ ...f, page }))
  // Un saut n'a de sens que sur un axe en Automatique : on y passe, à l'échelle
  // actuelle, au lieu de poser un saut qui ne ferait rien.
  const ajouterSaut = (axe: 'ligne' | 'colonne') => {
    if (verrouillee()) return
    const o = decoupage.page, cle = axe === 'ligne' ? 'sautsLignes' : 'sautsColonnes', n = axe === 'ligne' ? sel.l : sel.c
    const bloque = axe === 'ligne' ? o.hauteurPages > 0 : o.largeurPages > 0
    const autre = axe === 'ligne' ? o.largeurPages : o.hauteurPages
    reglerPage({
      ...feuille.page, ajuster: undefined, largeurPages: o.largeurPages, hauteurPages: o.hauteurPages, echelle: o.echelle,
      ...(bloque && (axe === 'ligne' ? { hauteurPages: 0 } : { largeurPages: 0 })),
      ...(bloque && !autre && { echelle: Math.max(10, Math.floor(decoupage.echelle * 100)) }),
      [cle]: [...new Set([...(feuille.page?.[cle] ?? []), n])].sort((a, b) => a - b),
    })
    setMessage(`Saut de page posé avant la ${axe === 'ligne' ? `ligne ${n}` : `colonne ${colonneLettres(n)}`}.`)
    if (bloque) setMessage(`${axe === 'ligne' ? 'Hauteur' : 'Largeur'} passe en Automatique pour que le saut s’applique.`)
  }
  const apercuImpression = (selection: boolean) =>
    pageImpression(feuille, resultats, feuille.page ?? {}, LARGEUR_DEFAUT, new Set(lignesVisibles), selection ? plage : undefined, hauteursAuto)
  const allerCase = (nomFeuille: string, ref: string) => {
    const i = classeur.feuilles.findIndex((f) => f.nom === nomFeuille)
    const r = analyserRef(ref)
    if (i < 0 || !r) return
    if (i !== classeur.feuilleActive) setClasseur({ ...classeur, feuilleActive: i })
    setSel({ c: r.col, l: r.ligne })
    setAncre({ c: r.col, l: r.ligne })
    const rang = rangLigne.get(r.ligne)
    if (grilleRef.current && rang !== undefined) {
      grilleRef.current.scrollTop = Math.max(0, positionsLigne[rang]! - defil.h / 3)
      grilleRef.current.scrollLeft = Math.max(0, (positionsCol[r.col - 1] ?? 0) - defil.w / 3)
    }
  }
  const notes = Object.entries(feuille.cellules).filter(([, c]) => c.note).map(([ref]) => ref)
    .sort((a, b) => { const x = analyserRef(a)!, y = analyserRef(b)!; return x.ligne - y.ligne || x.col - y.col })
  const allerNote = (sens: 1 | -1) => {
    if (!notes.length) return setMessage('Aucun commentaire dans cette feuille.')
    const i = notes.indexOf(refSel)
    allerCase(feuille.nom, notes[(i < 0 ? (sens === 1 ? 0 : notes.length - 1) : i + sens + notes.length) % notes.length]!)
  }
  const annoter = () => {
    if (verrouillee()) return
    const texte = window.prompt(`Commentaire pour ${refSel}`, celluleSel?.note ?? '')
    if (texte === null) return
    majFeuille((f) => {
      const { note: _avant, ...reste } = f.cellules[refSel] ?? { v: null }
      f.cellules[refSel] = texte.trim() ? { ...reste, note: texte.trim() } : reste
      return f
    })
  }
  const enleverDoublons = () => {
    if (verrouillee()) return
    if (plage.l1 === plage.l2) return setMessage('Choisis d’abord les lignes à comparer, avec leurs colonnes.')
    const doubles = lignesEnDouble(feuille, resultats, plage)
    if (!doubles.length) return setMessage('Aucune ligne en double dans la sélection.')
    if (!window.confirm(`${doubles.length} ligne(s) en double : ${doubles.slice(0, 12).join(', ')}${doubles.length > 12 ? '…' : ''}.\nRetirer ces lignes entières ? Annuler les fera revenir.`)) return
    appliquer(doubles.reduceRight((c, l) => insererRetirer(c, 'ligne', l, -1), classeur))
    setMessage(`${doubles.length} ligne(s) en double retirée(s). Annuler les fait revenir.`)
  }

  // ── ruban ────────────────────────────────────────────────────────────
  const [onglet, setOnglet] = useState('Accueil')
  const [rubanReplie, setRubanReplie] = useState(true)
  const [menuRepli, setMenuRepli] = useState(false)
  const [largeurRuban, setLargeurRuban] = useState(1600)
  const rubanRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = rubanRef.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const o = new ResizeObserver(() => setLargeurRuban(el.clientWidth || 1600))
    o.observe(el)
    return () => o.disconnect()
  }, [])
  const st = celluleSel?.style
  const page = feuille.page ?? {}
  const niveauxZoom = [...new Set([0.5, 0.75, 1, 1.25, 1.5, 2, zoom])].sort((a, b) => a - b)
  const commandes: Record<string, { libelle: string; icone: string; clic: () => void }> = {
    nouveau: { libelle: 'Nouveau', icone: 'nouveau', clic: () => void nouveau() },
    fermer: { libelle: 'Fermer le classeur', icone: 'fermer', clic: () => void fermerClasseur() },
    ouvrir: { libelle: 'Ouvrir', icone: 'ouvrir', clic: () => void ouvrirListe() },
    enregistrer: { libelle: 'Enregistrer', icone: 'enregistrer', clic: () => void enregistrer('xlsx') },
    annuler: { libelle: 'Annuler', icone: 'annuler', clic: annuler },
    refaire: { libelle: 'Refaire', icone: 'refaire', clic: refaire },
    imprimer: { libelle: 'Aperçu et impression', icone: 'imprimer', clic: () => setFenetre('imprimer') },
    pdf: { libelle: 'Enregistrer en PDF', icone: 'pdf', clic: () => void enregistrer('pdf') },
    croissant: { libelle: 'Tri croissant', icone: 'triAZ', clic: () => trier(true) },
    decroissant: { libelle: 'Tri décroissant', icone: 'triZA', clic: () => trier(false) },
    devis: { libelle: 'Devis depuis la sélection', icone: 'devis', clic: () => setDevisOuvert(true) },
    sam: { libelle: 'Ouvrir la colonne SAM', icone: 'sam', clic: () => setColonneSam(true) },
  }
  type Action = { libelle: string; icone?: string; aide: string; clic: () => void; actif?: boolean; desactive?: boolean; texteVisible?: string }
  const Bouton = (classe: string, taille: number, a: Action) => (
    <button key={a.libelle} type="button" className={`${classe}${a.actif ? ' actif' : ''}`} title={classe === 'ruban-icone-seule' ? `${a.libelle} : ${a.aide}` : a.aide}
      aria-label={a.libelle} aria-pressed={a.actif} disabled={a.desactive} onClick={a.clic}>
      {a.icone && <Icone nom={a.icone} taille={taille} />}{classe !== 'ruban-icone-seule' && <span>{a.texteVisible ?? a.libelle}</span>}
    </button>
  )
  const Grand = (a: Action) => Bouton('ruban-grand', 28, a)
  const Petit = (a: Action) => Bouton('ruban-petit', 17, a)
  const IconeSeule = (a: Action) => Bouton('ruban-icone-seule', 18, a)
  const Pile = (actions: Action[]) => <div className="ruban-pile">{actions.map(Petit)}</div>
  const Case = (libelle: string, coche: boolean, clic: () => void) => (
    <label className="ruban-case"><input type="checkbox" checked={coche} onChange={clic} />{libelle}</label>
  )
  const grandMenu = (icone: string, libelle: string) => <><Icone nom={icone} taille={28} /><span>{libelle}</span></>
  const petitMenu = (icone: string, libelle: string) => <><Icone nom={icone} taille={17} /><span>{libelle}</span></>
  const menuFonctions = (icone: string, titre: string, noms: string[]) => (
    <Deroulant key={titre} libelle={`Fonctions ${titre}`} bouton={petitMenu(icone, titre)} aide={`Choisir une fonction : ${titre}`}>
      {(fermer) => noms.length ? noms.map((n) => {
        const f = TOUTES_FONCTIONS.find((x) => x.nom === n)
        return f && <Choix key={n} libelle={n} aide={f.aide} clic={() => { fermer(); ouvrirAssistant(n) }} />
      }) : <p className="ruban-menu-vide">Tes dernières fonctions apparaîtront ici.</p>}
    </Deroulant>
  )
  const menuPage = (icone: string, libelle: string, cle: 'marges' | 'orientation' | 'format', defaut: string, options: Array<[string, string, string?]>) => (
    <Deroulant libelle={libelle} classe="ruban-grand" bouton={grandMenu(icone, libelle)}>
      {(fermer) => options.map(([v, t, aide]) => (
        <Choix key={v} libelle={t} aide={aide} actif={(page[cle] ?? defaut) === v} clic={() => { fermer(); reglerPage({ ...page, [cle]: v }) }} />
      ))}
    </Deroulant>
  )
  const BoutonCouleur = (type: 'couleur' | 'fond') => {
    const actuelle = couleurAffichee(st?.[type]) ?? (type === 'couleur' ? '#000000' : 'transparent')
    const nomB = type === 'couleur' ? 'Couleur du texte' : 'Couleur de fond'
    return (
      <Deroulant libelle={nomB} aide={nomB} bouton={type === 'couleur' ? (
        <span className="ruban-lettre-couleur" aria-hidden="true">A<i style={{ background: actuelle }} /></span>
      ) : (
        <span className="ruban-pot-couleur" aria-hidden="true">
          <svg className="ruban-pot" width="19" height="17" viewBox="0 0 24 22" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <path d="M5 9h14l-1.600 10.200a2 2 0 0 1-2 1.800H8.600a2 2 0 0 1-2-1.800L5 9z M4 9h16 M8.500 9a3.500 3.500 0 0 1 7 0" />
          </svg>
          <i className={actuelle === 'transparent' ? 'ruban-bande-aucun' : undefined} style={{ background: actuelle }} />
        </span>
      )}>
        {(fermer) => <PaletteCouleurs aucun={type === 'couleur' ? 'Automatique' : 'Aucun fond'} choisir={(c) => { fermer(); styler({ [type]: c }) }} />}
      </Deroulant>
    )
  }
  const groupes: Record<string, Array<{ nom: string; largeur: number; largeurCompacte?: number; contenu: React.ReactNode }>> = {
    Fichier: [
      { nom: 'Nouveau et ouvrir', largeur: 380, largeurCompacte: 240, contenu: <div className="ruban-ligne">
        {Grand({ libelle: 'Nouveau classeur vide', icone: 'nouveau', aide: 'Commencer un classeur vide', clic: () => void nouveau() })}
        {Grand({ libelle: 'Ouvrir depuis le PC…', texteVisible: 'Ouvrir un fichier', icone: 'ouvrir', aide: 'Ouvrir un fichier Excel ou CSV de ton ordinateur et travailler dessus', clic: () => void ouvrirPC(), desactive: occupe })}
        <label className="ruban-choix">Modèles tout prêts
          <select aria-label="Nouveau classeur" value={modeleChoisi} onChange={(e) => e.target.value && void nouveau(e.target.value === 'vide' ? undefined : e.target.value)}>
            <option value="" disabled>Choisir un modèle…</option><option value="vide">Classeur vide</option>
            {modeles().map((m) => <option key={m.id} value={m.id}>{m.nom}</option>)}
          </select></label></div> },
      { nom: 'Classeur', largeur: 190, largeurCompacte: 53, contenu: Pile([
        { libelle: 'Classeurs enregistrés', icone: 'pc', aide: 'Retrouver, ouvrir ou supprimer un classeur enregistré dans MarexGen', clic: () => void ouvrirListe() },
        { libelle: 'Fermer le classeur', icone: 'fermer', aide: 'Fermer ce classeur ; il ne reviendra pas au prochain démarrage', clic: () => void fermerClasseur(), desactive: occupe },
        { libelle: 'Supprimer le classeur', icone: 'poubelle', aide: 'Supprimer ce classeur, après confirmation', clic: () => void supprimerClasseur(), desactive: occupe },
      ]) },
      { nom: 'Enregistrer', largeur: 249, largeurCompacte: 89, contenu: <div className="ruban-ligne">
        {Grand({ libelle: 'Enregistrer en Excel', icone: 'enregistrer', aide: 'Enregistrer le classeur en fichier Excel (.xlsx)', clic: () => void enregistrer('xlsx'), desactive: occupe })}
        {Pile([
          { libelle: 'Exporter en PDF', icone: 'pdf', aide: 'Créer un PDF à envoyer', clic: () => void enregistrer('pdf'), desactive: occupe },
          { libelle: 'Exporter en CSV', icone: 'csv', aide: 'Créer un fichier CSV simple, lisible partout', clic: () => void enregistrer('csv'), desactive: occupe },
        ])}</div> },
      { nom: 'Imprimer', largeur: 96, largeurCompacte: 53, contenu: Grand({ libelle: 'Imprimer', icone: 'imprimer', aide: 'Voir la page, choisir l’essentiel, puis imprimer', clic: () => setFenetre('imprimer') }) },
    ],
    Accueil: [
      { nom: 'Police', largeur: 292, largeurCompacte: 180, contenu: <div className="ruban-pile ruban-police">
        <div className="ruban-ligne">
          <select className="ruban-select-police" aria-label="Police" title="Choisir la police" value={st?.police ?? ''} onChange={(e) => styler({ police: e.target.value || undefined })}>
            <option value="">Police par défaut</option>
            {[...new Set([...POLICES, ...(st?.police ? [st.police] : [])])].map((p) => <option key={p} value={p} style={{ fontFamily: `'${p}'` }}>{p}</option>)}
          </select>
          <select className="ruban-select-taille" aria-label="Taille du texte" title="Choisir la taille du texte" value={st?.taille ?? ''} onChange={(e) => styler({ taille: Number(e.target.value) || undefined })}>
            <option value="">Auto</option>
            {[...new Set([...TAILLES, ...(st?.taille ? [st.taille] : [])])].sort((a, b) => a - b).map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
        <div className="ruban-icones-ligne">
          {[
            { libelle: 'Gras', icone: 'gras', aide: 'texte en gras', clic: () => styler({ gras: !st?.gras }), actif: !!st?.gras },
            { libelle: 'Italique', icone: 'italique', aide: 'texte penché', clic: () => styler({ italique: !st?.italique }), actif: !!st?.italique },
            { libelle: 'Souligné', icone: 'souligne', aide: 'trait sous le texte', clic: () => styler({ souligne: !st?.souligne }), actif: !!st?.souligne },
            { libelle: 'Barré', icone: 'barre', aide: 'trait sur le texte', clic: () => styler({ barre: !st?.barre }), actif: !!st?.barre },
          ].map(IconeSeule)}
          <Deroulant libelle="Bordures" aide="Bordures : choisir celles des cases sélectionnées" bouton={<IconeBordure choix="toutes" />}>
            {(fermer) => <>
              {CHOIX_BORDURES.map(([id, t]) => <Choix key={id} libelle={t} icone={<IconeBordure choix={id} />}
                clic={() => { fermer(); majFeuille((f) => plages.reduce((g, p) => appliquerBordure(g, p, id, traitCouleur), f)) }} />)}
              <label className="ruban-menu-ligne">Couleur du trait
                <input type="color" aria-label="Couleur du trait" value={traitCouleur ?? '#000000'} onChange={(e) => setTraitCouleur(e.target.value)} /></label>
            </>}
          </Deroulant>
          {BoutonCouleur('fond')}{BoutonCouleur('couleur')}
        </div>
      </div> },
      { nom: 'Alignement', largeur: 238, largeurCompacte: 150, contenu: <div className="ruban-ligne">
        <div className="ruban-pile">
          <div className="ruban-icones-ligne">{([['haut', 'vhaut', 'Aligner en haut'], ['milieu', 'vmilieu', 'Aligner au milieu'], ['bas', 'vbas', 'Aligner en bas']] as const).map(([v, icone, libelle]) =>
            IconeSeule({ libelle, icone, aide: 'dans la hauteur de la case', clic: () => styler({ vertical: v }), actif: st?.vertical === v }))}</div>
          <div className="ruban-icones-ligne">{([['gauche', 'Aligner à gauche'], ['centre', 'Centrer'], ['droite', 'Aligner à droite']] as const).map(([v, libelle]) =>
            IconeSeule({ libelle, icone: v, aide: 'dans la largeur de la case', clic: () => styler({ alignement: v }), actif: st?.alignement === v }))}</div>
        </div>
        {Pile([
          { libelle: 'Retour à la ligne', texteVisible: 'Retour ligne', icone: 'retour', aide: 'Afficher tout le texte dans la case, sur plusieurs lignes', clic: () => styler({ retourLigne: !st?.retourLigne }), actif: !!st?.retourLigne },
          { libelle: 'Fusionner les cases', texteVisible: 'Fusionner', icone: 'fusion', aide: 'Réunir les cases choisies en une seule, ou les séparer', clic: () => majFeuille((f) => { const ref = `${refTexte(plage.c1, plage.l1)}:${refTexte(plage.c2, plage.l2)}`; f.fusions = (f.fusions ?? []).includes(ref) ? (f.fusions ?? []).filter((x) => x !== ref) : [...(f.fusions ?? []), ref]; return f }) },
        ])}</div> },
      { nom: 'Nombre', largeur: 149, largeurCompacte: 97, contenu: <div className="ruban-pile ruban-nombre">
        <select aria-label="Format de cellule" title="Choisir comment les nombres s’affichent" value={st?.format ?? 'general'} onChange={(e) => styler({ format: e.target.value as StyleCellule['format'] })}>
          <option value="general">Format général</option><option value="nombre">Nombre</option><option value="montant">F CFA</option>
          <option value="pourcentage">Pourcentage</option><option value="date">Date</option><option value="heure">Heure</option><option value="duree">Durée (heures)</option><option value="texte">Texte</option>
        </select>
        <div className="ruban-ligne">
          {Petit({ libelle: 'F CFA', icone: 'nombre', aide: 'Afficher les montants en francs CFA', clic: () => styler({ format: 'montant' }), actif: st?.format === 'montant' })}
          <button type="button" className={`ruban-petit ruban-pourcentage${st?.format === 'pourcentage' ? ' actif' : ''}`} title="Afficher les nombres avec le signe %" aria-label="Pourcentage"
            aria-pressed={st?.format === 'pourcentage'} onClick={() => styler({ format: 'pourcentage' })}>%</button>
        </div></div> },
      { nom: 'Calcul', largeur: 253, largeurCompacte: 153, contenu: <div className="ruban-ligne">
        {Grand({ libelle: 'Somme automatique', icone: 'somme', aide: 'Additionner les cases choisies, sinon les nombres au-dessus ou à gauche', clic: () => sommeAutomatique() })}
        <div className="ruban-pile">
          <span className="ruban-ligne ruban-tva-ligne">
            <button type="button" className="ruban-petit ruban-tva" title="Calculer la TVA du montant choisi, sinon de celui au-dessus ou à gauche" aria-label="TVA"
              onClick={() => calculerSurMontant((ref) => `${ref}*${String(tvaPct).replace('.', ',')}%`)}>TVA</button>
            <label className="ruban-taux" title="Taux de TVA en pourcentage">Taux <input type="number" aria-label="Taux de TVA en pourcentage" value={tvaPct} min={0} onChange={(e) => setTvaPct(Number(e.target.value) || 0)} /> %</label></span>
          {Petit({ libelle: 'Remise', icone: 'remise', aide: 'Enlever un pourcentage au montant choisi, sinon à celui au-dessus ou à gauche', clic: () => { const pct = window.prompt('Remise en pourcentage ?', '10'); if (pct !== null) calculerSurMontant((ref) => `${ref}*(1-${String(Number(pct.replace(',', '.')) || 0).replace('.', ',')}%)`) } })}
        </div></div> },
      { nom: 'Devis', largeur: 98, largeurCompacte: 53, contenu: Grand({ libelle: 'Créer un devis', icone: 'devis', aide: 'Transformer les lignes choisies en devis', clic: () => setDevisOuvert(true) }) },
      { nom: 'SAM', largeur: 98, largeurCompacte: 53, contenu: Grand({ libelle: 'Demander à SAM', icone: 'sam', aide: 'Ouvrir la colonne d’aide : SAM voit la case choisie', clic: () => setColonneSam((o) => !o), actif: colonneSam }) },
    ],
    Insertion: [
      { nom: 'Lignes', largeur: 253, largeurCompacte: 90, contenu: <div className="ruban-ligne">
        {Grand({ libelle: 'Ajouter une ligne', icone: 'lignePlus', aide: 'Insérer une ligne vide à la place de la ligne choisie', clic: () => transformerAxe('ligne', sel.l, 1) })}
        {Pile([
          { libelle: 'Retirer la ligne', icone: 'ligneMoins', aide: 'Supprimer la ligne choisie (Annuler la fait revenir)', clic: () => transformerAxe('ligne', sel.l, -1) },
          { libelle: 'Monter la ligne', icone: 'monter', aide: 'Échanger avec la ligne du dessus', clic: () => deplacerAxe('ligne', -1) },
          { libelle: 'Descendre la ligne', icone: 'descendre', aide: 'Échanger avec la ligne du dessous', clic: () => deplacerAxe('ligne', 1) },
        ])}</div> },
      { nom: 'Colonnes', largeur: 285, largeurCompacte: 89, contenu: <div className="ruban-ligne">
        {Grand({ libelle: 'Ajouter une colonne', icone: 'colPlus', aide: 'Insérer une colonne vide à la place de la colonne choisie', clic: () => transformerAxe('colonne', sel.c, 1) })}
        {Pile([
          { libelle: 'Retirer la colonne', icone: 'colMoins', aide: 'Supprimer la colonne choisie (Annuler la fait revenir)', clic: () => transformerAxe('colonne', sel.c, -1) },
          { libelle: 'Colonne vers la gauche', icone: 'gaucheF', aide: 'Échanger avec la colonne de gauche', clic: () => deplacerAxe('colonne', -1) },
          { libelle: 'Colonne vers la droite', icone: 'droiteF', aide: 'Échanger avec la colonne de droite', clic: () => deplacerAxe('colonne', 1) },
        ])}</div> },
      { nom: 'Dessins', largeur: 430, largeurCompacte: 260, contenu: <div className="ruban-ligne">
        {Grand({ libelle: 'Image', icone: 'image', aide: 'Poser une image PNG ou JPEG de ton PC (5 Mo au plus) dans la case choisie', clic: () => { if (!verrouillee()) fichierImageRef.current?.click() } })}
        {Grand({ libelle: 'Signature', icone: 'signature', aide: 'Poser ta signature enregistrée dans la case choisie, comme une image', clic: () => void insererSignatureCachet('signature') })}
        {Grand({ libelle: 'Cachet', icone: 'cachet', aide: 'Poser le cachet enregistré dans la case choisie, comme une image', clic: () => void insererSignatureCachet('cachet') })}
        <Deroulant libelle="Formes" classe="ruban-grand" bouton={grandMenu('forme', 'Formes')} aide="Poser une forme dans la case choisie">
          {(fermer) => [
            ...(formesRecentes.length ? [{ famille: 'Récemment utilisées', formes: formesRecentes.map((id) => formeDe(id)) }] : []), ...GALERIE,
          ].map((famille) => (
            <div key={famille.famille} className="galerie-formes" role="group" aria-label={famille.famille}>
              <span className="palette-titre">{famille.famille}</span>
              <div>{famille.formes.map(({ id, nom: nomForme }) => (
                <button key={id} type="button" role="menuitem" aria-label={nomForme} title={nomForme} onClick={() => { fermer(); insererForme(id) }}
                  dangerouslySetInnerHTML={{ __html: svgForme({ id: 'menu', type: 'forme', forme: id, colonne: 1, ligne: 1, dx: 0, dy: 0, largeur: 20, hauteur: 15, trait: '#5f6b7a', epaisseur: 1.1 }) }} />
              ))}</div>
            </div>
          ))}
        </Deroulant></div> },
      ...(dessinChoisi ? [{
        nom: dessinChoisi.type === 'image' ? 'Image choisie' : 'Forme choisie', largeur: 430, largeurCompacte: 220,
        contenu: <div className="ruban-ligne dessin-reglages">
          {dessinChoisi.type === 'forme' && <>
            <Deroulant libelle="Fond de la forme" bouton={petitMenu('forme', 'Fond')} aide="Couleur de fond, ou aucun fond">
              {(fermer) => <PaletteCouleurs aucun="Aucun fond" choisir={(c) => { fermer(); majDessin(dessinChoisi.id, { fond: c }) }} />}
            </Deroulant>
            <label className="ruban-choix">Trait
              <input type="color" aria-label="Couleur du trait de la forme" value={dessinChoisi.trait ?? '#46648c'}
                onChange={(e) => majDessin(dessinChoisi.id, { trait: e.target.value })} /></label>
            <label className="ruban-choix">Épaisseur
              <select aria-label="Épaisseur du trait" value={dessinChoisi.epaisseur ?? 1.5}
                onChange={(e) => majDessin(dessinChoisi.id, { epaisseur: Number(e.target.value) })}>
                {[1, 1.5, 2.5, 4].map((n) => <option key={n} value={n}>{String(n).replace('.', ',')}</option>)}
              </select></label>
            {accepteTexte(dessinChoisi.forme) && (
              <label className="ruban-choix">Texte dans la forme
                <input aria-label="Texte dans la forme" value={texteDessin} placeholder="Écris ici…"
                  onChange={(e) => setTexteDessin(e.target.value)}
                  onBlur={() => { if (texteDessin !== (dessinChoisi.texte ?? '')) majDessin(dessinChoisi.id, { texte: texteDessin }) }}
                  onKeyDown={(e) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur() }} /></label>
            )}
          </>}
          <div className="ruban-pile">
            {Petit({ libelle: 'Premier plan', icone: 'premierPlan', aide: 'Mettre devant les autres dessins', clic: () => planDessin(dessinChoisi.id, 1) })}
            {Petit({ libelle: 'Arrière-plan', icone: 'arrierePlan', aide: 'Mettre derrière les autres dessins', clic: () => planDessin(dessinChoisi.id, -1) })}
          </div>
          {Petit({ libelle: 'Supprimer le dessin', icone: 'effacer', aide: 'Enlever le dessin choisi (Annuler le fait revenir)', clic: () => supprimerDessin(dessinChoisi.id) })}
        </div>,
      }] : []),
    ],
    'Mise en page': [
      { nom: 'Page', largeur: 262, largeurCompacte: 160, contenu: <div className="ruban-ligne">
        {menuPage('marges', 'Marges', 'marges', 'normales', [['normales', 'Normales', '1,5 cm'], ['etroites', 'Étroites', '0,8 cm'], ['larges', 'Larges', '2,5 cm']])}
        {menuPage('orientation', 'Orientation', 'orientation', 'portrait', [['portrait', 'Portrait'], ['paysage', 'Paysage']])}
        {menuPage('taille', 'Papier', 'format', 'A4', [['A4', 'A4', '21 × 29,7 cm'], ['A3', 'A3', '29,7 × 42 cm']])}</div> },
      { nom: 'Ce qui s’imprime', largeur: 200, largeurCompacte: 130, contenu: <div className="ruban-pile">
        <Deroulant libelle="Zone d’impression" bouton={petitMenu('zone', page.zone ? `Zone ${page.zone}` : 'Zone d’impression')}>
          {(fermer) => <>
            <Choix libelle={`Imprimer seulement ${textePlage(plage)}`} clic={() => { fermer(); reglerPage({ ...page, zone: `${refTexte(plage.c1, plage.l1)}:${refTexte(plage.c2, plage.l2)}` }) }} />
            <Choix libelle="Imprimer toute la feuille" actif={!page.zone} clic={() => { fermer(); reglerPage({ ...page, zone: undefined }) }} />
          </>}
        </Deroulant>
        {Case('Répéter la 1re ligne', page.titres ?? true, () => reglerPage({ ...page, titres: !(page.titres ?? true) }))}
        {Case('Quadrillage imprimé', !!page.quadrillage, () => reglerPage({ ...page, quadrillage: !page.quadrillage }))}</div> },
      { nom: 'Mise à l’échelle', largeur: 340, largeurCompacte: 230, contenu:
        <ReglagesEchelle page={page} echelleCalculee={decoupage.echelle} surPage={reglerPage} /> },
      { nom: 'Sauts et numéros', largeur: 210, largeurCompacte: 120, contenu: <div className="ruban-ligne">
        <Deroulant libelle="Sauts de page" classe="ruban-grand" bouton={grandMenu('saut', 'Sauts de page')}
          aide="Forcer une nouvelle page. Règle simple : quand Largeur ou Hauteur est réglé en nombre de pages, les sauts manuels de cet axe sont ignorés.">
          {(fermer) => <>
            <Choix libelle="Insérer avant la ligne" aide={`Nouvelle page avant la ligne ${sel.l}`} clic={() => { fermer(); if (sel.l >= 2) ajouterSaut('ligne'); else setMessage('Un saut se met avant une ligne à partir de la 2e.') }} />
            <Choix libelle="Insérer avant la colonne" aide={`Nouvelle page avant la colonne ${colonneLettres(sel.c)}`} clic={() => { fermer(); if (sel.c >= 2) ajouterSaut('colonne'); else setMessage('Un saut se met avant une colonne à partir de la B.') }} />
            <Choix libelle="Supprimer le saut" aide="Enlève le saut avant la ligne ou la colonne choisie" clic={() => {
              fermer()
              const lignes = (page.sautsLignes ?? []).filter((n) => n !== sel.l)
              const colonnes = (page.sautsColonnes ?? []).filter((n) => n !== sel.c)
              if (lignes.length === (page.sautsLignes ?? []).length && colonnes.length === (page.sautsColonnes ?? []).length)
                setMessage('Aucun saut avant cette ligne ni cette colonne.')
              else reglerPage({ ...page, sautsLignes: lignes, sautsColonnes: colonnes })
            }} />
            <Choix libelle="Tout supprimer" aide="Enlève tous les sauts manuels de la feuille" clic={() => { fermer(); reglerPage({ ...page, sautsLignes: [], sautsColonnes: [] }) }} />
            <p className="ruban-menu-vide">Avec un nombre de pages en Largeur ou Hauteur, les sauts de cet axe sont ignorés.</p>
          </>}
        </Deroulant>
        <Deroulant libelle="Numéro de page" classe="ruban-grand" bouton={grandMenu('numero', 'Numéro de page')}
          aide="Numéro en bas de chaque page imprimée">
          {(fermer) => {
            const o = normaliserPage(page)
            const reglerNumero = (partiel: Partial<NonNullable<Feuille['page']>>) =>
              reglerPage({ ...page, numero: o.numero, numeroPosition: o.numeroPosition, ...partiel, piedRiche: undefined, ajuster: undefined })
            return <>
              <span className="palette-titre">Forme</span>
              {([['aucun', 'Aucun'], ['simple', '1'], ['complet', 'Page 1 / 3']] as const).map(([v, t]) => (
                <Choix key={v} libelle={t} actif={o.numero === v} clic={() => { fermer(); reglerNumero({ numero: v }) }} />
              ))}
              <span className="palette-titre">Position</span>
              {([['gauche', 'En bas à gauche'], ['centre', 'En bas au centre'], ['droite', 'En bas à droite']] as const).map(([v, t]) => (
                <Choix key={v} libelle={t} actif={o.numeroPosition === v} clic={() => { fermer(); reglerNumero({ numeroPosition: v }) }} />
              ))}
              {page.piedRiche && <p className="ruban-menu-vide">En-tête/pied Excel conservé tel quel tant que ce réglage ne change pas.</p>}
            </>
          }}
        </Deroulant></div> },
      { nom: 'Impression', largeur: 104, largeurCompacte: 53, contenu: Grand({ libelle: 'Aperçu et imprimer', icone: 'imprimer', aide: 'Voir la page puis imprimer', clic: () => setFenetre('imprimer') }) },
    ],
    Formules: [
      { nom: 'Choisir une fonction', largeur: 492, largeurCompacte: 200, contenu: <div className="ruban-ligne">
        {Grand({ libelle: 'Insérer une fonction', icone: 'fonction', aide: 'Se laisser guider pas à pas, avec le résultat en direct', clic: () => ouvrirAssistant() })}
        <Deroulant libelle="Calculs automatiques" classe="ruban-grand" bouton={grandMenu('somme', 'Calcul rapide')}>
          {(fermer) => ([['SOMME', 'Somme'], ['MOYENNE', 'Moyenne'], ['NB', 'Compter les nombres'], ['MAX', 'Le plus grand'], ['MIN', 'Le plus petit']] as const).map(([f, t]) =>
            <Choix key={f} libelle={t} clic={() => { fermer(); sommeAutomatique(f) }} />)}
        </Deroulant>
        <div className="ruban-pile">{menuFonctions('recent', 'Récentes', recentes)}{menuFonctions('maths', 'Maths', CATALOGUE.Maths!.map((f) => f.nom))}{menuFonctions('logique', 'Logique', CATALOGUE.Logique!.map((f) => f.nom))}</div>
        <div className="ruban-pile">{menuFonctions('texte', 'Texte', CATALOGUE.Texte!.map((f) => f.nom))}{menuFonctions('date', 'Date', CATALOGUE.Date!.map((f) => f.nom))}{menuFonctions('recherche', 'Recherche', CATALOGUE.Recherche!.map((f) => f.nom))}</div></div> },
      { nom: 'Comprendre et vérifier', largeur: 372, largeurCompacte: 110, contenu: <div className="ruban-ligne">
        {Pile([
          { libelle: 'Cases utilisées', icone: 'amont', aide: 'Colorer les cases dont la formule a besoin', clic: () => montrerReperes(casesUtilisees(feuille, refSel), 'Cette case ne contient pas de formule qui lit cette feuille.') },
          { libelle: 'Cases qui en dépendent', icone: 'aval', aide: 'Colorer les formules qui lisent cette case', clic: () => montrerReperes(casesDependantes(feuille, refSel), 'Aucune formule de cette feuille ne lit cette case.') },
          { libelle: 'Enlever les repères', icone: 'effacer', aide: 'Retirer les couleurs de repère', clic: () => { setReperes([]); setMessage('') }, desactive: !reperes.length },
        ])}
        {Pile([
          { libelle: 'Chercher les erreurs', icone: 'alerte', aide: 'Lister les erreurs, les nombres écrits en texte et les sommes incomplètes', clic: () => setProblemes(verifier(classeur, resultats)) },
          { libelle: 'Afficher les formules', icone: 'formules', aide: 'Voir les formules à la place des résultats', clic: () => setVoirFormules((v) => !v), actif: voirFormules },
        ])}</div> },
    ],
    Données: [
      { nom: 'Trier et filtrer', largeur: 398, largeurCompacte: 190, contenu: <div className="ruban-ligne">
        {Pile([
          { libelle: 'Trier A→Z', icone: 'triAZ', aide: 'Du plus petit au plus grand, selon la colonne choisie', clic: () => trier(true) },
          { libelle: 'Trier Z→A', icone: 'triZA', aide: 'Du plus grand au plus petit, selon la colonne choisie', clic: () => trier(false) },
        ])}
        {Grand({ libelle: 'Tri personnalisé', icone: 'tri', aide: 'Trier selon plusieurs colonnes', clic: () => { setTris([{ c: sel.c, croissant: true }]); setFenetre('tri') } })}
        {Grand({ libelle: 'Filtre', icone: 'filtre', aide: 'Mettre une flèche sur chaque titre pour choisir les lignes à montrer', clic: () => majFeuille((f) => ({ ...f, filtre: !f.filtre, filtres: undefined }), true), actif: !!feuille.filtre })}
        {Petit({ libelle: 'Effacer le filtre', icone: 'filtreNon', aide: 'Remontrer toutes les lignes', clic: () => majFeuille((f) => ({ ...f, filtres: undefined }), true), desactive: !Object.keys(feuille.filtres ?? {}).length })}</div> },
      { nom: 'Outils de données', largeur: 190, largeurCompacte: 53, contenu: Pile([
        { libelle: 'Séparer en colonnes', icone: 'separer', aide: 'Couper « Nom;Ville » en deux colonnes', clic: () => setFenetre('separer') },
        { libelle: 'Enlever les doublons', icone: 'doublons', aide: 'Retirer les lignes identiques dans la sélection', clic: enleverDoublons },
        { libelle: 'Liste de choix', icone: 'liste', aide: 'Proposer des réponses toutes prêtes dans les cases choisies', clic: () => { setSaisieListe((listeDe(feuille, sel.c, sel.l) ?? []).join(' ; ')); setFenetre('liste') } },
      ]) },
      { nom: 'Importer', largeur: 98, largeurCompacte: 53, contenu: Grand({ libelle: 'Excel ou CSV du PC', icone: 'pc', aide: 'Ouvrir un fichier de ton ordinateur, sur une copie', clic: () => void ouvrirPC() }) },
      { nom: 'Rechercher et remplacer', largeur: 315, largeurCompacte: 177, contenu: <div className="ruban-pile ruban-recherche">
        <span className="ruban-ligne"><input type="search" aria-label="Rechercher dans le classeur" placeholder="Mot ou nombre à trouver…" value={recherche} onChange={(e) => setRecherche(e.target.value)} />
          {Petit({ libelle: 'Chercher', icone: 'chercher', aide: 'Aller à la case suivante qui contient ce mot', clic: () => {
            const trouves = chercher(classeur, recherche)
            if (!trouves.length) return setMessage(`« ${recherche} » introuvable.`)
            const i = (trouves.findIndex((t) => t.feuille === feuille.nom && t.ref === refSel) + 1) % trouves.length
            allerCase(trouves[i]!.feuille, trouves[i]!.ref)
            setMessage(`Résultat ${i + 1} sur ${trouves.length} : ${trouves[i]!.feuille}!${trouves[i]!.ref}.`)
          } })}</span>
        <span className="ruban-ligne"><input aria-label="Remplacer par" placeholder="Remplacer par…" value={remplacement} onChange={(e) => setRemplacement(e.target.value)} />
          {Petit({ libelle: 'Remplacer tout', icone: 'remplacer', aide: 'Remplacer partout, en une fois (annulable)', clic: () => {
            if (!recherche) return
            if (classeur.feuilles.some((f) => f.protegee)) return setMessage('Une feuille est protégée : enlève la protection avant de remplacer partout.')
            appliquer(remplacerTout(classeur, recherche, remplacement))
            setMessage('Remplacement fait (annulable).')
          } })}</span></div> },
    ],
    Révision: [
      { nom: 'Commentaires', largeur: 330, largeurCompacte: 150, contenu: <div className="ruban-ligne">
        {Grand({ libelle: celluleSel?.note ? 'Modifier le commentaire' : 'Nouveau commentaire', icone: 'note', aide: 'Laisser une remarque sur la case, sans toucher à sa valeur', clic: annoter })}
        {Pile([
          { libelle: 'Commentaire précédent', icone: 'avant', aide: 'Aller au commentaire d’avant', clic: () => allerNote(-1) },
          { libelle: 'Commentaire suivant', icone: 'apres', aide: 'Aller au commentaire d’après', clic: () => allerNote(1) },
          { libelle: 'Supprimer le commentaire', icone: 'noteMoins', aide: 'Retirer la remarque de cette case', desactive: !celluleSel?.note,
            clic: () => majFeuille((f) => { const c = { ...f.cellules[refSel] }; delete c.note; f.cellules[refSel] = c; return f }) },
        ])}</div> },
      { nom: 'Vérifier', largeur: 196, largeurCompacte: 106, contenu: <div className="ruban-ligne">
        {Grand({ libelle: 'Vérifier le classeur', icone: 'alerte', aide: 'Erreurs, nombres écrits en texte et sommes incomplètes', clic: () => setProblemes(verifier(classeur, resultats)) })}
        {Grand({ libelle: 'Faire relire par SAM', icone: 'sam', aide: 'SAM relit le tableau et te signale ce qui cloche', clic: () => demanderSam('Relis ce tableau : signale les erreurs, les oublis et les incohérences, sans rien modifier.') })}</div> },
      { nom: 'Protéger', largeur: 110, largeurCompacte: 53, contenu: Grand({ libelle: 'Protéger la feuille', icone: 'cadenas', aide: 'Éviter de modifier la feuille par erreur. Ce n’est pas un mot de passe.', clic: () => majFeuille((f) => ({ ...f, protegee: !f.protegee }), true), actif: !!feuille.protegee }) },
    ],
    Affichage: [
      { nom: 'Afficher', largeur: 290, largeurCompacte: 220, contenu: <div className="ruban-ligne">
        <div className="ruban-pile">
          {Case('Quadrillage', feuille.quadrillage !== false, () => majFeuille((f) => ({ ...f, quadrillage: f.quadrillage === false }), true))}
          {Case('Barre de formule', barreFormule, () => setBarreFormule((b) => !b))}</div>
        <div className="ruban-pile">
          {Case('Formules', voirFormules, () => setVoirFormules((v) => !v))}
          {Case('Limites de page', limitesPage, () => {
            setLimitesPage((v) => {
              try { localStorage.setItem('marexgen:tableur-limites', v ? '0' : '1') } catch { /* stockage indisponible */ }
              return !v
            })
          })}
          {Case('Colonne SAM', colonneSam, () => setColonneSam((o) => !o))}</div></div> },
      { nom: 'Zoom', largeur: 286, largeurCompacte: 180, contenu: <div className="ruban-ligne">
        <label className="ruban-choix">Taille d’affichage
          <select aria-label="Zoom" value={zoom} onChange={(e) => setZoom(Number(e.target.value))}>
            {niveauxZoom.map((z) => <option key={z} value={z}>{Math.round(z * 100)} %</option>)}
          </select></label>
        {Grand({ libelle: '100 %', icone: 'cent', aide: 'Revenir à la taille normale', clic: () => setZoom(1) })}
        {Grand({ libelle: 'Zoom sur la sélection', icone: 'zoom', aide: 'Agrandir pour que les cases choisies remplissent l’écran', clic: () => {
          const w = (positionsCol[plage.c2]! - positionsCol[plage.c1 - 1]!) / zoom
          setZoom(Math.round(Math.min(2, Math.max(0.5, (defil.w - LARGEUR_ENTETE - 20) / w)) * 20) / 20)
        } })}</div> },
      { nom: 'Fenêtre', largeur: 290, largeurCompacte: 150, contenu: <div className="ruban-ligne">
        {Grand({ libelle: 'Figer la 1re ligne', icone: 'titres', aide: 'Garder les titres visibles quand on descend', clic: () => majFeuille((f) => ({ ...f, figerLigne: !f.figerLigne }), true), actif: !!feuille.figerLigne })}
        {Grand({ libelle: 'Figer la 1re colonne', icone: 'figer', aide: 'Garder la première colonne visible quand on va à droite', clic: () => majFeuille((f) => ({ ...f, figerColonne: !f.figerColonne }), true), actif: !!feuille.figerColonne })}
        {Grand({ libelle: 'Plein écran', icone: 'plein', aide: 'Agrandir le tableur, ou revenir en arrière', clic: () => setPlein((p) => !p), actif: plein })}</div> },
    ],
  }
  const groupesOnglet = groupes[onglet]!
  // Fenêtre étroite : icônes seules, puis les groupes qui ne tiennent pas
  // passent dans « Autres boutons ». Calcul, Devis et SAM restent visibles.
  const rubanCompact = largeurRuban <= 760
  const largeurGroupe = (g: (typeof groupesOnglet)[number]) => (rubanCompact ? (g.largeurCompacte ?? g.largeur) : g.largeur)
  const prioritaires = groupesOnglet.filter((g) => ['Calcul', 'Devis', 'SAM'].includes(g.nom))
  const place = largeurRuban - 12
  let reste = place - (rubanCompact ? 55 : 108) - prioritaires.reduce((t, g) => t + largeurGroupe(g), 0)
  const tout = groupesOnglet.reduce((t, g) => t + largeurGroupe(g), 0) <= place
  const visibles = groupesOnglet.filter((g) => {
    if (tout || prioritaires.includes(g)) return true
    if (largeurGroupe(g) > reste) return false
    reste -= largeurGroupe(g)
    return true
  })
  const caches = groupesOnglet.filter((g) => !visibles.includes(g))
  const statsSelection = (() => {
    const nombres:number[]=[]
    pourChaqueCase((ref) => {
      const v = resultats.get(`${feuille.nom}!${ref}`)?.valeur
      if (typeof v === 'number') nombres.push(v)
    })
    if(!nombres.length)return null
    const somme=nombres.reduce((a,b)=>a+b,0)
    return {somme,moyenne:somme/nombres.length,nombre:nombres.length}
  })()
  const fmtNombre = (n:number)=>n.toLocaleString('fr-FR',{maximumFractionDigits:2})
  const ruban = (
    <div ref={rubanRef} className={`ruban-zone${rubanCompact ? ' ruban-compact' : ''}`}>
      <div className="ruban-barre-fine">
        <span className="ruban-barre-actions">
          {rapides.map((id) => commandes[id] && (
            <button key={id} type="button" title={commandes[id].libelle} aria-label={commandes[id].libelle} disabled={occupe} onClick={commandes[id].clic}>
              <Icone nom={commandes[id].icone} taille={17}/></button>
          ))}
          <Deroulant libelle="Personnaliser les actions rapides" classe="ruban-rapide-plus" chevron={false} bouton={<Icone nom="chevron" taille={14}/>}>
            {() => Object.entries(commandes).map(([id, c]) => (
              <Choix key={id} libelle={c.libelle} actif={rapides.includes(id)} clic={() => {
                // L'ordre de la liste reste celui de la barre.
                const suite = Object.keys(commandes).filter((x) => (x === id ? !rapides.includes(id) : rapides.includes(x)))
                setRapides(suite)
                ecrireListe('marexgen:tableur-rapide', suite)
              }}/>
            ))}
          </Deroulant>
        </span>
        <input aria-label="Nom du classeur" value={nom} onChange={e=>setNom(e.target.value)} className="tableur-nom ruban-nom"
          title="Nom du classeur : cliquez pour le changer"/>
        <button type="button" className="ruban-plein" title="Agrandir le tableur à tout l’écran, ou revenir en arrière"
          aria-label={plein?'Réduire la fenêtre':'Pleine fenêtre'} onClick={()=>setPlein(p=>!p)}>
          <Icone nom="plein" taille={17}/><span>{plein?'Réduire':'Pleine fenêtre'}</span>
        </button>
      </div>
      <div className="ruban-onglets" role="tablist" aria-label="Onglets du tableur">
        {(Object.keys(groupes)).map(o=>(
          <button key={o} type="button" role="tab" aria-selected={onglet===o}
            className={onglet===o?'actif':''} title={`Onglet ${o}`}
            onClick={()=>{setOnglet(o);setRubanReplie(false);setMenuRepli(false)}}>{o}</button>
        ))}
        <button type="button" className="ruban-replier" aria-expanded={!rubanReplie}
          title={rubanReplie?'Remontrer les boutons du ruban':'Cacher les boutons pour agrandir la grille'}
          onClick={()=>setRubanReplie(r=>!r)}>{rubanReplie?'Afficher les boutons':'Cacher les boutons'} <Icone nom="chevron" taille={13}/></button>
      </div>
      {!rubanReplie && (
        <div className="ruban" role="toolbar" aria-label={`Ruban ${onglet}`}>
          {visibles.map(g=>(
            <div key={g.nom} className="ruban-groupe"><div className="ruban-groupe-contenu">{g.contenu}</div><div className="ruban-groupe-nom">{g.nom}</div></div>
          ))}
          {caches.length>0 && (
            <div className="ruban-groupe ruban-plus-zone">
              <button type="button" className="ruban-grand" aria-expanded={menuRepli} aria-haspopup="true"
                title="Voir les autres boutons qui ne tiennent pas dans la fenêtre"
                onClick={()=>setMenuRepli(m=>!m)}>
                <Icone nom="plus" taille={28}/><span>Autres boutons</span>
              </button>
              <div className="ruban-groupe-nom">Suite</div>
              {menuRepli && (
                <div className="ruban-menu-repli" role="menu" aria-label="Autres boutons du ruban">
                  {caches.map(g=>(
                    <div key={g.nom} className="ruban-groupe"><div className="ruban-groupe-contenu">{g.contenu}</div><div className="ruban-groupe-nom">{g.nom}</div></div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )


  return (
    <div className={`tableur${plein ? ' plein' : ''}`}>
      {ruban}
      <input ref={fichierImageRef} type="file" accept=".png,.jpg,.jpeg,image/png,image/jpeg" hidden
        aria-label="Choisir une image PNG ou JPEG"
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void insererImage(f) }} />
      {barreFormule && <div className="tableur-formule">
        <span className="tableur-ref" aria-label="Cellule sélectionnée">{refSel}</span>
        <span aria-hidden="true">fx</span>
        <input
          aria-label="Barre de formule"
          value={edition ? edition.texte : texteCellule(sel)}
          onChange={(e) => majEdition({ pos: sel, texte: e.target.value })}
          onKeyDown={(e) => {
            if (e.key === 'Enter') validerEdition({ c: sel.c, l: sel.l + 1 })
            if (e.key === 'Escape') majEdition(null)
          }}
          onBlur={() => edition && validerEdition()}
          placeholder="Valeur ou =SOMME(A1:A9)"
        />
        {resultatSel?.erreur && (
          <span className="tableur-erreur" role="alert" title={resultatSel.explication}>
            {resultatSel.erreur} — {resultatSel.explication}
          </span>
        )}
        {resultatSel?.avertissement && (
          <span className="tableur-avertissement" role="status">
            {resultatSel.avertissement}
          </span>
        )}
      </div>}
      {occupe && (
        <div className="tableur-avancement" role="progressbar" aria-label="Ouverture en cours">
          <div />
        </div>
      )}
      {message && (
        <p
          className={`documents-note tableur-message${
            messageBrouillon ? ' tableur-message-brouillon' : ''
          }`}
          role="status"
        >
          <span>{message}</span>
          {messageBrouillon && (
            <button
              type="button"
              className="tableur-message-fermer"
              aria-label="Fermer le message"
              title="Fermer ce message"
              onClick={() => setMessage('')}
            >
              ×
            </button>
          )}
        </p>
      )}
      {listeOuverte && (
        <div className="tableur-dialogue" role="dialog" aria-label="Ouvrir un classeur">
          <strong>Classeurs enregistrés</strong>
          <div className="documents-filtres" style={{ marginTop: 8 }}>
            <input
              type="search"
              aria-label="Rechercher un classeur"
              placeholder="Rechercher…"
              value={rechercheClasseurs}
              onChange={(e) => setRechercheClasseurs(e.target.value)}
            />
            <select
              aria-label="Trier les classeurs"
              value={triClasseurs}
              onChange={(e) => setTriClasseurs(e.target.value)}
            >
              <option value="recents">Plus récents d'abord</option>
              <option value="nom">Nom de A à Z</option>
              <option value="taille">Plus gros d'abord</option>
            </select>
            <ChoixAffichage
              affichage={etatClasseurs.affichage}
              surChoix={etatClasseurs.setAffichage}
              etat={etatClasseurs}
              libelle="Affichage des classeurs"
            />
          </div>
          {etatClasseurs.total === 0 ? (
            <p>{rechercheClasseurs ? 'Aucun classeur pour cette recherche.' : 'Aucun classeur pour le moment.'}</p>
          ) : etatClasseurs.affichage === 'detail' ? (
            <div className="liste-detail-zone">
              <table className="liste-detail">
                <thead>
                  <tr>
                    <th>Nom</th>
                    <th>Type</th>
                    <th>Modifié le</th>
                    <th>Taille</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {etatClasseurs.affiches.map((f, i) => (
                    <tr key={f.chemin ?? f.nom ?? i}>
                      <td>
                        <button type="button" onClick={() => void ouvrirFichier(f)}>
                          {f.nom}
                        </button>
                      </td>
                      <td>{String(f.nom ?? '').endsWith('.csv') ? 'CSV' : 'Excel'}</td>
                      <td>{formaterDateListe(f.modifie)}</td>
                      <td>{formaterTaille(f.taille)}</td>
                      <td className="liste-detail-actions">
                        <BoutonCorbeille nom={f.nom} onClick={() => void supprimerClasseur(f)} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <ul>
              {etatClasseurs.affiches.map((f, i) => (
                <li key={f.chemin ?? f.nom ?? i}>
                  <IconeFichier
                    extension={String(f.nom ?? '').endsWith('.csv') ? '.csv' : '.xlsx'}
                    taille={18}
                  />
                  <button type="button" onClick={() => void ouvrirFichier(f)}>
                    {f.nom}
                  </button>
                  {f.annee && <small> {f.annee}</small>}
                  <BoutonCorbeille nom={f.nom} onClick={() => void supprimerClasseur(f)} />
                </li>
              ))}
            </ul>
          )}
          <BarrePages etat={etatClasseurs} libelle="Pages des classeurs" />
          <button type="button" onClick={() => setListeOuverte(false)}>Fermer</button>
        </div>
      )}
      {question && <Question {...question} surReponse={question.repondre} />}
      {proposition && !colonneSam && (
        <div className="tableur-dialogue" role="alertdialog" aria-label="Proposition de SAM">
          <strong>SAM propose :</strong>{' '}
          {Object.entries(proposition).map(([ref, t]) => `${ref} : ${t}`).join(' ; ')}
          <button type="button" onClick={accepterProposition}>Accepter</button>
          <button type="button" onClick={() => setProposition(null)}>Refuser</button>
        </div>
      )}
      {avantProposition && !proposition && (
        <div className="tableur-dialogue">
          <button
            type="button"
            onClick={() => {
              appliquer(avantProposition)
              setAvantProposition(null)
            }}
          >
            Annuler la proposition de SAM
          </button>
        </div>
      )}
      {devisOuvert && (
        <div className="tableur-dialogue" role="dialog" aria-label="Créer un devis">
          <strong>Créer un devis depuis les lignes {plage.l1} à {plage.l2}</strong>
          {(['designation', 'quantite', 'prix'] as const).map((cle) => (
            <label key={cle}>
              {cle === 'designation' ? 'Désignation' : cle === 'quantite' ? 'Quantité' : 'Prix unitaire HT'}{' '}
              <select
                aria-label={`Colonne ${cle}`}
                value={devisCols[cle]}
                onChange={(e) => setDevisCols({ ...devisCols, [cle]: e.target.value })}
              >
                {Array.from({ length: 12 }, (_, i) => colonneLettres(i + 1)).map((l) => (
                  <option key={l} value={l}>
                    Colonne {l}
                  </option>
                ))}
              </select>
            </label>
          ))}
          <button type="button" onClick={creerDevis}>Ouvrir le devis rempli</button>
          <button type="button" onClick={() => setDevisOuvert(false)}>Annuler</button>
        </div>
      )}
      {fenetre === 'tri' && (
        <div className="tableur-dialogue" role="dialog" aria-label="Tri personnalisé">
          <strong>Trier les lignes</strong>
          {tris.map((t, i) => (
            <span key={i} className="ruban-ligne">{i ? 'puis par' : 'par'}
              <select aria-label={`Colonne de tri ${i + 1}`} value={t.c} onChange={(e) => setTris(tris.map((x, j) => (j === i ? { ...x, c: Number(e.target.value) } : x)))}>
                {Array.from({ length: Math.max(1, bornes(feuille).maxCol, t.c) }, (_, k) => k + 1).map((c) => {
                  const titre = formaterValeur(resultats.get(`${feuille.nom}!${refTexte(c, 1)}`) ?? { valeur: null })
                  return <option key={c} value={c}>{titre || `Colonne ${colonneLettres(c)}`}</option>
                })}
              </select>
              <select aria-label={`Sens du tri ${i + 1}`} value={t.croissant ? 'a' : 'z'} onChange={(e) => setTris(tris.map((x, j) => (j === i ? { ...x, croissant: e.target.value === 'a' } : x)))}>
                <option value="a">A→Z, petit → grand</option><option value="z">Z→A, grand → petit</option>
              </select>
              {tris.length > 1 && <button type="button" aria-label={`Retirer le critère ${i + 1}`} onClick={() => setTris(tris.filter((_, j) => j !== i))}>×</button>}
            </span>
          ))}
          {tris.length < 3 && <button type="button" onClick={() => setTris([...tris, { c: Math.max(...tris.map((t) => t.c)) + 1, croissant: true }])}>Ajouter un critère</button>}
          <button type="button" className="fort" onClick={() => { setFenetre(null); trier(true, tris) }}>Trier</button>
          <button type="button" onClick={() => setFenetre(null)}>Annuler</button>
        </div>
      )}
      {fenetre === 'separer' && (
        <div className="tableur-dialogue" role="dialog" aria-label="Séparer en colonnes">
          <strong>Séparer {colonneLettres(plage.c1)}{plage.l1} à {colonneLettres(plage.c1)}{plage.l2}</strong>
          <label>Couper à chaque{' '}
            <select aria-label="Séparateur" value={separateur} onChange={(e) => setSeparateur(e.target.value)}>
              <option value=";">point-virgule ;</option><option value=",">virgule ,</option><option value=" ">espace</option><option value="-">tiret -</option><option value="/">barre /</option>
            </select></label>
          <button type="button" className="fort" onClick={() => {
            setFenetre(null)
            const { feuille: neuve, ecrase } = separerColonne(feuille, plage, separateur)
            if (ecrase && !window.confirm(`${ecrase} case(s) déjà remplie(s) à droite seront remplacées. Continuer ?`)) return
            majFeuille(() => neuve)
          }}>Séparer</button>
          <button type="button" onClick={() => setFenetre(null)}>Annuler</button>
        </div>
      )}
      {fenetre === 'liste' && (
        <div className="tableur-dialogue" role="dialog" aria-label="Liste de choix">
          <strong>Choix possibles dans {textePlage(plage)}</strong>
          <input aria-label="Choix séparés par des points-virgules" placeholder="Ex. : Payé ; En attente ; Annulé" value={saisieListe} onChange={(e) => setSaisieListe(e.target.value)} />
          <button type="button" className="fort" onClick={() => {
            const valeurs = [...new Set(saisieListe.split(';').map((v) => v.trim()).filter(Boolean))]
            // Limites du format Excel : 255 caractères, virgule réservée.
            if (valeurs.join(',').length > 255 || valeurs.some((v) => v.includes(',')))
              return setMessage('Liste trop longue, ou avec une virgule : Excel accepte 255 caractères, sans virgule dans un choix.')
            const p = `${refTexte(plage.c1, plage.l1)}:${refTexte(plage.c2, plage.l2)}`
            majFeuille((f) => {
              const autres = (f.listes ?? []).filter((x) => x.plage !== p)
              return { ...f, listes: valeurs.length ? [...autres, { plage: p, valeurs }] : autres }
            })
            setFenetre(null)
          }}>{saisieListe.trim() ? 'Appliquer' : 'Enlever la liste'}</button>
          <button type="button" onClick={() => setFenetre(null)}>Annuler</button>
        </div>
      )}
      {fenetre === 'imprimer' && (
        <FenetreImpression nom={nom} page={page} apercu={apercuImpression} surPage={reglerPage} zoneSelection={textePlage(plage)}
          surPdf={(html, marge) => { setFenetre(null); void enregistrer('pdf', { html, marge }) }} surFermer={() => setFenetre(null)} />
      )}
      {assistant && (
        <AssistantFonction etat={assistant} surEtat={(e) => setAssistant({ ...assistant, ...e })} resultat={resultatEssai} formule={formuleEssai}
          cible={refCible} surInserer={insererAssistant} surFermer={() => setAssistant(null)} />
      )}
      {problemes && (
        <PanneauVerification problemes={problemes} surAller={(p) => allerCase(p.feuille, p.ref)} surFermer={() => setProblemes(null)} />
      )}
      <div className="tableur-corps">
      <div
        ref={grilleRef}
        className="tableur-grille"
        role="grid"
        aria-label={`Feuille ${feuille.nom}`}
        tabIndex={0}
        onKeyDown={surTouche}
        onPaste={surColler}
        onScroll={(e) => {
          const el = e.currentTarget
          setDefil({ x: el.scrollLeft, y: el.scrollTop, w: el.clientWidth, h: el.clientHeight })
        }}
      >
        <div
          className="tableur-surface"
          style={{
            width: LARGEUR_ENTETE + positionsCol[nbColonnes]!,
            height: hauteur + positionsLigne[lignesVisibles.length]!,
          }}
        >
          {/* Lettres, numéros et titres figés : collés au bord par le navigateur, donc sans saut au défilement. */}
          <div className="tableur-colle coin">
          <div className="tableur-coin" style={{ width: LARGEUR_ENTETE, height: hauteur }} />
            {feuille.figerLigne && feuille.figerColonne && defil.y > 0 && defil.x > 0 && (
              <div className="tableur-fige-ligne" onMouseDown={() => { setSel({ c: 1, l: 1 }); setAncre({ c: 1, l: 1 }) }} style={{
                left: LARGEUR_ENTETE, top: hauteur, width: largeurCol(1), height: positionsLigne[1] ? positionsLigne[1] : hauteur,
                color: couleurTexteLisible(feuille.cellules.A1?.style), background: couleurAffichee(feuille.cellules.A1?.style?.fond),
              }}>{formaterValeur(resultats.get(`${feuille.nom}!A1`) ?? { valeur: null }, feuille.cellules.A1?.style)}</div>
            )}
          </div>
          <div className="tableur-colle haut">
          {Array.from(
            { length: derniereCol - premiereCol + 1 },
            (_, i) => premiereCol + i,
          ).map((c) => (
            <div
              key={`col${c}`}
              className={`tableur-entete-col${plages.some((p) => c >= p.c1 && c <= p.c2) ? ' active' : ''}`}
              style={{
                left: LARGEUR_ENTETE + positionsCol[c - 1]!,
                width: largeurCol(c),
                height: hauteur,
                fontSize: 12 * zoom,
              }}
              onMouseDown={() => {
                setSel({ c, l: Math.max(1, maxLigne) })
                setAncre({ c, l: 1 })
              }}
            >
              {colonneLettres(c)}
              <span
                className="tableur-redimensionner"
                aria-hidden="true"
                title="Glisser pour changer la largeur — double-cliquer pour l’ajuster au contenu"
                onDoubleClick={(e) => {
                  e.stopPropagation()
                  e.preventDefault()
                  ajusterColonneAuContenu(c)
                }}
                onMouseDown={(e) => {
                  e.stopPropagation()
                  const depart = e.clientX
                  const largeurDepart = feuille.largeurs?.[c] ?? LARGEUR_DEFAUT
                  const bouger = (ev: MouseEvent) => {
                    const nouvelle = Math.max(
                      36,
                      largeurDepart + (ev.clientX - depart) / zoom,
                    )
                    setClasseur((avant) => {
                      const copie = cloner(avant)
                      const f = copie.feuilles[copie.feuilleActive]!
                      f.largeurs = { ...f.largeurs, [c]: nouvelle }
                      return copie
                    })
                  }
                  const finir = () => {
                    window.removeEventListener('mousemove', bouger)
                    window.removeEventListener('mouseup', finir)
                  }
                  window.addEventListener('mousemove', bouger)
                  window.addEventListener('mouseup', finir)
                }}
              />
            </div>
          ))}
          {feuille.figerLigne && defil.y > 0 &&
            Array.from(
              { length: derniereCol - premiereCol + 1 },
              (_, i) => premiereCol + i,
            ).map((c) => (
              <div
                key={`fige-ligne${c}`}
                className="tableur-fige-ligne"
                onMouseDown={() => { setSel({ c, l: 1 }); setAncre({ c, l: 1 }) }}
                style={{
                  left: LARGEUR_ENTETE + positionsCol[c - 1]!,
                  top: hauteur,
                  width: largeurCol(c),
                  height: positionsLigne[1] ? positionsLigne[1] : hauteur,
                  color: couleurTexteLisible(feuille.cellules[refTexte(c, 1)]?.style),
                  background: couleurAffichee(feuille.cellules[refTexte(c, 1)]?.style?.fond),
                }}
              >
                {formaterValeur(
                  resultats.get(`${feuille.nom}!${refTexte(c, 1)}`) ?? { valeur: null },
                  feuille.cellules[refTexte(c, 1)]?.style,
                )}
              </div>
            ))}
          </div>
          <div className="tableur-colle gauche">
          {lignesVisibles.slice(premiereLigne, derniereLigne).map((l, i) => (
            <div
              key={`ligne${l}`}
              className={`tableur-entete-ligne${plages.some((p) => l >= p.l1 && l <= p.l2) ? ' active' : ''}`}
              style={{
                top: hauteur + positionsLigne[premiereLigne + i]!,
                width: LARGEUR_ENTETE,
                height: positionsLigne[premiereLigne + i + 1]! - positionsLigne[premiereLigne + i]!,
                fontSize: 12 * zoom,
              }}
              onMouseDown={() => {
                setSel({ c: Math.max(1, maxCol), l })
                setAncre({ c: 1, l })
              }}
            >
              {l}
            </div>
          ))}
          {feuille.figerColonne && defil.x > 0 &&
            lignesVisibles.slice(premiereLigne, derniereLigne).map((l, i) => (
              <div
                key={`fige-col${l}`}
                className="tableur-fige-colonne"
                onMouseDown={() => { setSel({ c: 1, l }); setAncre({ c: 1, l }) }}
                style={{
                  left: LARGEUR_ENTETE,
                  top: hauteur + positionsLigne[premiereLigne + i]!,
                  width: largeurCol(1),
                  height: positionsLigne[premiereLigne + i + 1]! - positionsLigne[premiereLigne + i]!,
                  color: couleurTexteLisible(feuille.cellules[refTexte(1, l)]?.style),
                  background: couleurAffichee(feuille.cellules[refTexte(1, l)]?.style?.fond),
                }}
              >
                {formaterValeur(
                  resultats.get(`${feuille.nom}!${refTexte(1, l)}`) ?? { valeur: null },
                  feuille.cellules[refTexte(1, l)]?.style,
                )}
              </div>
            ))}
          </div>
          {lignesVisibles
            .slice(premiereLigne, derniereLigne)
            .flatMap((l, i) =>
              Array.from(
                { length: derniereCol - premiereCol + 1 },
                (_, j) => premiereCol + j,
              ).map((c) => rendreCellule(c, l, premiereLigne + i)),
            )}
          {/* Limites de page (pointillés) et sauts manuels (trait plein
              coloré) : positions du même découpage que l'impression. */}
          {limitesPage && !decoupage.vide && decoupage.colonnesPages.slice(1).map((cols) => (
            <div key={`limite-c${cols[0]}`} className="tableur-limite-page verticale" aria-hidden="true"
              style={{ left: LARGEUR_ENTETE + positionsCol[cols[0]! - 1]!, top: hauteur, height: positionsLigne[lignesVisibles.length]! }} />
          ))}
          {limitesPage && !decoupage.vide && decoupage.lignesPages.slice(1).map((lgs) => {
            const rang = rangLigne.get(lgs[0]!)
            return rang === undefined ? null : (
              <div key={`limite-l${lgs[0]}`} className="tableur-limite-page horizontale" aria-hidden="true"
                style={{ top: hauteur + positionsLigne[rang]!, left: LARGEUR_ENTETE, width: positionsCol[nbColonnes]! }} />
            )
          })}
          {/* Bord de la dernière page : visible même si tout tient sur une page. */}
          {limitesPage && bords.colonne !== null && (
            <div className="tableur-limite-page verticale" data-bord="droite" aria-hidden="true"
              style={{ left: LARGEUR_ENTETE + positionsCol[bords.colonne - 1]!, top: hauteur, height: positionsLigne[lignesVisibles.length]! }} />
          )}
          {limitesPage && bords.ligne !== null && (
            <div className="tableur-limite-page horizontale" data-bord="bas" aria-hidden="true"
              style={{ top: hauteur + positionsLigne[rangLigne.get(bords.ligne)!]!, left: LARGEUR_ENTETE, width: positionsCol[nbColonnes]! }} />
          )}
          {limitesPage && (decoupage.vide ? [{ numero: 1, colonnes: [1], lignes: [1], colonnePage: 0, lignePage: 0 }] : decoupage.pages).map((pg) => {
            // La dernière page va jusqu'à son bord, même au-delà du tableau.
            const derniereC = pg.colonnePage >= decoupage.colonnesPages.length - 1, derniereL = pg.lignePage >= decoupage.lignesPages.length - 1
            const cadre = rectPlage({
              c1: pg.colonnes[0]!, l1: pg.lignes[0]!,
              c2: derniereC && bords.colonne ? Math.max(pg.colonnes[0]!, bords.colonne - 1) : pg.colonnes.at(-1)!,
              l2: derniereL && bords.ligne ? Math.max(pg.lignes[0]!, bords.ligne - 1) : pg.lignes.at(-1)!,
            })
            if (!cadre || (defil.w > 0 && (cadre.left > defil.x + defil.w || cadre.left + cadre.width < defil.x
              || cadre.top > defil.y + defil.h || cadre.top + cadre.height < defil.y))) return null
            // Filigrane d'écran seulement : l'impression a sa propre page.
            return <div key={`page${pg.numero}`} className="tableur-etiquette-page" aria-hidden="true" style={cadre}><span>Page {pg.numero}</span></div>
          })}
          {decoupage.page.hauteurPages === 0 && decoupage.page.sautsLignes.map((l) => {
            const rang = rangLigne.get(l)
            return rang === undefined ? null : (
              <div key={`saut-l${l}`} className="tableur-saut-page horizontale" aria-hidden="true"
                style={{ top: hauteur + positionsLigne[rang]! - 1, left: LARGEUR_ENTETE, width: positionsCol[nbColonnes]! }}><span>Saut de page</span></div>
            )
          })}
          {decoupage.page.largeurPages === 0 && decoupage.page.sautsColonnes.map((c) => (
            <div key={`saut-c${c}`} className="tableur-saut-page verticale" aria-hidden="true"
              style={{ left: LARGEUR_ENTETE + positionsCol[c - 1]! - 1, top: hauteur, height: positionsLigne[lignesVisibles.length]! }}><span>Saut de page</span></div>
          ))}
          {/* Images et formes posées, ancrées à leur case. */}
          {[...(feuille.dessins ?? [])].sort((a, b) => (a.plan ?? 0) - (b.plan ?? 0)).map((brut) => {
            const dessin = dessinApercu?.id === brut.id ? dessinApercu : brut
            const rang = rangLigne.get(dessin.ligne)
            if (rang === undefined) return null
            const x = LARGEUR_ENTETE + positionsCol[dessin.colonne - 1]! + dessin.dx * zoom
            const y = hauteur + positionsLigne[rang]! + dessin.dy * zoom
            if (x + dessin.largeur * zoom < defil.x - 100 || x > defil.x + defil.w + 100
              || y + dessin.hauteur * zoom < defil.y - 100 || y > defil.y + defil.h + 100) return null
            const choisi = dessinSel === dessin.id
            return (
              <div key={dessin.id} role="button" tabIndex={-1}
                aria-label={dessin.type === 'image' ? 'Image posée' : `Forme ${dessin.forme ?? ''}`}
                className={`tableur-dessin${choisi ? ' choisi' : ''}`}
                style={{ left: x, top: y, width: dessin.largeur * zoom, height: dessin.hauteur * zoom, transform: rotationCss(dessin) || undefined }}
                onMouseDown={(e) => glisserDessin(e, brut, 'deplacer')}>
                {dessin.type === 'image'
                  ? <img alt="" src={dessin.image} draggable={false} />
                  : <span className="tableur-dessin-forme" dangerouslySetInnerHTML={{ __html: svgForme(dessin) }} />}
                {choisi && (dessin.type === 'forme' && formeDe(dessin.forme).prst === 'line' ? ['o', 'e'] as const : ['no', 'n', 'ne', 'e', 'se', 's', 'so', 'o'] as const).map((p) => (
                  <span key={p} className={`tableur-dessin-poignee ${p}`} data-poignee={p} aria-hidden="true" onMouseDown={(e) => glisserDessin(e, brut, p)} />
                ))}
                {choisi && <span className="tableur-dessin-rotation" aria-hidden="true" title="Tourner (Maj : par pas de 15°)"
                  onMouseDown={(e) => glisserDessin(e, brut, 'tourner')} />}
              </div>
            )
          })}
          {/* Sélection : un contour en tirets par-dessus, les cases gardent leur fond. */}
          {casesFormule.map((p, i) => {
            const cadre = rectPlage(p)
            return cadre && <div key={`ref${i}`} className="tableur-cadre-ref" aria-hidden="true"
              style={{ ...cadre, borderColor: COULEURS_REF[i % COULEURS_REF.length], background: `${COULEURS_REF[i % COULEURS_REF.length]}1f` }} />
          })}
          {!casesFormule.length && plages.map((p, i) => {
            const cadre = rectPlage(p)
            return cadre && (plages.length > 1 || p.c1 !== p.c2 || p.l1 !== p.l2)
              && <div key={`sel${i}`} className="tableur-cadre-selection" aria-hidden="true" style={cadre} />
          })}
          {cadreRecopie && <div className="tableur-cadre-recopie" aria-hidden="true" style={rectPlage(cadreRecopie) ?? { display: 'none' }} />}
          {plages.length === 1 && !edition && !dessinChoisi && (() => {
            const cadre = rectPlage(plage)
            return cadre && <>
              <div className="tableur-poignee" title="Tirer pour recopier" style={{ left: cadre.left + cadre.width - 5, top: cadre.top + cadre.height - 5 }}
                onMouseDown={(e) => {
                  e.stopPropagation()
                  e.preventDefault()
                  if (verrouillee()) return
                  remplissage.current = plage
                  setRecopie(null)
                  suivreSouris((x) => viserRecopie(plageRecopie(plage, x.c, x.l)))
                }} />
              {recopie?.apres === classeur && plage.c2 === recopie.cible.c2 && plage.l2 === recopie.cible.l2 && (
                <span className="tableur-menu-recopie" style={{ left: cadre.left + cadre.width + 6, top: cadre.top + cadre.height + 4 }} onMouseDown={(e) => e.stopPropagation()}>
                  <Deroulant libelle="Options de recopie" bouton={<Icone nom="copier" taille={15} />}>
                    {(fermer) => ([['copier', 'Copier les cases'], ['serie', 'Continuer la série'], ['format', 'Mise en forme seulement'], ['valeurs', 'Valeurs sans la mise en forme']] as const).map(([mode, titre]) =>
                      <Choix key={mode} libelle={titre} actif={recopie.mode === mode} clic={() => { fermer(); changerRecopie(mode) }} />)}
                  </Deroulant>
                </span>
              )}
            </>
          })()}
        </div>
      </div>
      {colonneSam && (
        <ColonneSam contexte={`${feuille.nom}, ${plage.c1 === plage.c2 && plage.l1 === plage.l2 ? 'case' : 'cases'} ${textePlage(plage)}`}
          erreur={resultatSel?.erreur} aFormule={!!celluleSel?.f} etat={etatSam} demande={demandeSam} surDemande={setDemandeSam}
          surEnvoyer={demanderSam} proposition={proposition} surAccepter={accepterProposition} surRefuser={() => setProposition(null)}
          surFermer={() => setColonneSam(false)} />
      )}
      </div>
      <div className="tableur-feuilles" role="tablist" aria-label="Feuilles">
        {classeur.feuilles.map((f, i) => (
          <span
            key={`${f.nom}-${i}`}
            className={`tableur-feuille-onglet${i === classeur.feuilleActive ? ' actif' : ''}`}
          >
            <button
              type="button"
              role="tab"
              aria-selected={i === classeur.feuilleActive}
              className={i === classeur.feuilleActive ? 'actif' : ''}
              onClick={() => setClasseur({ ...classeur, feuilleActive: i })}
              onDoubleClick={() => {
                const nom2 = window.prompt('Nom de la feuille', f.nom)
                if (nom2?.trim()) {
                  const copie = cloner(classeur)
                  copie.feuilles[i]!.nom = nom2.trim()
                  appliquer(copie)
                }
              }}
            >
              {f.nom}
            </button>
            {classeur.feuilles.length > 1 && (
              <button
                type="button"
                className="tableur-feuille-fermer"
                aria-label={`Supprimer la feuille ${f.nom}`}
                title={`Supprimer la feuille « ${f.nom} »`}
                onClick={() => {
                  // Correction 8 : confirmation seulement si la feuille
                  // contient des données ; Annuler la fait revenir
                  // (suppression dans l'historique, comme avant).
                  const contientDonnees = Object.values(f.cellules).some(
                    (cellule) =>
                      !!cellule.f ||
                      (cellule.v !== null &&
                        cellule.v !== undefined &&
                        cellule.v !== ''),
                  )
                  if (
                    contientDonnees &&
                    !window.confirm(
                      `Supprimer la feuille « ${f.nom} » ? Elle contient des données. ` +
                        'Vous pourrez la faire revenir avec Annuler.',
                    )
                  )
                    return
                  const copie = cloner(classeur)
                  copie.feuilles.splice(i, 1)
                  copie.feuilleActive =
                    i < classeur.feuilleActive
                      ? classeur.feuilleActive - 1
                      : i === classeur.feuilleActive
                        ? Math.min(i, copie.feuilles.length - 1)
                        : classeur.feuilleActive
                  appliquer(copie)
                  setMessage(
                    `Feuille « ${f.nom} » supprimée. Annuler la fait revenir.`,
                  )
                }}
              >
                ×
              </button>
            )}
          </span>
        ))}
        <button
          type="button"
          onClick={() => {
            const copie = cloner(classeur)
            copie.feuilles.push({
              nom: `Feuille ${copie.feuilles.length + 1}`,
              cellules: {},
            })
            copie.feuilleActive = copie.feuilles.length - 1
            appliquer(copie)
          }}
        >
          + Feuille
        </button>
        {decoupage.depasseLargeur && (
          <span className="tableur-depasse" role="status">
            Le tableau dépasse la page
            <button type="button" onClick={() => reglerPage({
              ...page, largeurPages: 1, hauteurPages: decoupage.page.hauteurPages,
              echelle: decoupage.page.echelle, ajuster: undefined,
            })}>Ajuster à la page</button>
          </span>
        )}
        <span className="tableur-bas-droite">
          {statsSelection && <span className="tableur-stats" aria-label="Résumé de la sélection">Somme : {fmtNombre(statsSelection.somme)} · Moyenne : {fmtNombre(statsSelection.moyenne)} · Nombre : {statsSelection.nombre}</span>}
          <label className="tableur-zoom-bas">Zoom
            <select aria-label="Zoom en bas" value={zoom} onChange={(e) => setZoom(Number(e.target.value))} title="Taille d’affichage de la grille">
              {niveauxZoom.map((z) => <option key={z} value={z}>{Math.round(z * 100)} %</option>)}
            </select>
          </label>
        </span>
      </div>
    </div>
  )
}

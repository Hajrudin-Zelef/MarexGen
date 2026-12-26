// Lot 18-2 (patch B) : volet Tableur — vrai tableur sans Excel.
// Grille virtualisée (seules les cellules visibles sont dessinées),
// calcul par le moteur de tableur.ts (jamais l'IA, aucun eval),
// formules françaises à l'écran, fichiers .xlsx/.csv/PDF via
// tableur_service.py (copie pour un fichier du PC, original intact),
// brouillon automatique, propositions SAM montrées avant acceptation.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { app } from '../../wails'
import {
  ajusterFormuleInsertion,
  analyserRef,
  analyserSaisie,
  calculer,
  chercher,
  classeurVide,
  colonneLettres,
  deplacerReferences,
  depuisTSV,
  filtrerLignes,
  formaterValeur,
  modeles,
  refTexte,
  remplacerTout,
  echangerAxe,
  trierLignes,
  versTSV,
  type Cellule,
  type Classeur,
  type Feuille,
  type StyleCellule,
} from '../../tableur'
import IconeFichier from '../IconeFichier'
import './tableur.css'

interface Props {
  visible: boolean
  surDemanderSam: (texte: string) => void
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

function cloner<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T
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
  const [attentePC, setAttentePC] = useState<any>(null)
  const [recherche, setRecherche] = useState('')
  const [remplacement, setRemplacement] = useState('')
  const [filtreTexte, setFiltreTexte] = useState('')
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
  const remplissage = useRef<Pos | null>(null)
  const selectionGlissee = useRef(false)
  const editionRef = useRef<{ pos: Pos; texte: string } | null>(null)
  const majEdition = (e: { pos: Pos; texte: string } | null) => {
    editionRef.current = e
    setEdition(e)
  }
  const [cibleRemplissage, setCibleRemplissage] = useState<Pos | null>(null)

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
  const lignesVisibles = useMemo(() => {
    if (feuille.filtre && filtreTexte) {
      const gardees = new Set(filtrerLignes(feuille, sel.c, filtreTexte))
      gardees.add(1)
      return Array.from({ length: nbLignes }, (_, i) => i + 1).filter((l) => gardees.has(l))
    }
    return Array.from({ length: nbLignes }, (_, i) => i + 1)
  }, [feuille, filtreTexte, sel.c, nbLignes])

  const plage = {
    c1: Math.min(ancre.c, sel.c),
    c2: Math.max(ancre.c, sel.c),
    l1: Math.min(ancre.l, sel.l),
    l2: Math.max(ancre.l, sel.l),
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

  const majFeuille = (fn: (f: Feuille) => Feuille) => {
    const copie = cloner(classeur)
    copie.feuilles[copie.feuilleActive] = fn(copie.feuilles[copie.feuilleActive]!)
    appliquer(copie)
  }

  const trier = (croissant: boolean) => {
    try {
      const copie = cloner(classeur)
      copie.feuilles[copie.feuilleActive] = trierLignes(
        copie.feuilles[copie.feuilleActive]!, sel.c, croissant, 2, copie,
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

  useEffect(() => {
    if (!brouillonPret.current) return
    window.clearTimeout(minuteurBrouillon.current)
    minuteurBrouillon.current = window.setTimeout(() => {
      void app.TableurOutil('brouillon-ecrire', { id: ID_BROUILLON, classeur, nom })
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
    const { pos, texte } = editionRef.current
    editionRef.current = null
    majFeuille((f) => {
      const ref = refTexte(pos.c, pos.l)
      const ancienne = f.cellules[ref]
      const nouvelle = analyserSaisie(texte)
      if (ancienne?.style) nouvelle.style = ancienne.style
      if (texte.trim() === '') delete f.cellules[ref]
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

  const surTouche = (e: React.KeyboardEvent) => {
    if (edition) return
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
        for (let l = plage.l1; l <= plage.l2; l++)
          for (let c = plage.c1; c <= plage.c2; c++) delete f.cellules[refTexte(c, l)]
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
      for (let l = plage.l1; l <= plage.l2; l++)
        for (let c = plage.c1; c <= plage.c2; c++) {
          const ref = refTexte(c, l)
          const cellule = f.cellules[ref] ?? { v: null }
          cellule.style = { ...cellule.style, ...style }
          f.cellules[ref] = cellule
        }
      return f
    })

  const transformerAxe = (
    axe: 'ligne' | 'colonne',
    position: number,
    quantite: number,
  ) => {
    const copie = cloner(classeur)
    for (const f of copie.feuilles) {
      const nouvelles: Record<string, Cellule> = {}
      for (const [ref, cellule] of Object.entries(f.cellules)) {
        const r = analyserRef(ref)!
        let { col, ligne } = r
        if (f === copie.feuilles[copie.feuilleActive]) {
          if (axe === 'ligne') {
            if (quantite < 0 && ligne >= position && ligne < position - quantite) continue
            if (ligne >= position) ligne += quantite
          } else {
            if (quantite < 0 && col >= position && col < position - quantite) continue
            if (col >= position) col += quantite
          }
        }
        const c2 = { ...cellule }
        if (c2.f) {
          const ajustee = ajusterFormuleInsertion(
            c2.f, axe, position, quantite,
            f.nom, copie.feuilles[copie.feuilleActive]!.nom,
          )
          if (ajustee !== c2.f) { c2.f = ajustee; delete c2.f_excel }
        }
        nouvelles[refTexte(col, ligne)] = c2
      }
      f.cellules = nouvelles
      if (f === copie.feuilles[copie.feuilleActive] && f.fusions)
        f.fusions = f.fusions
          .map((p) => ajusterFormuleInsertion(p, axe, position, quantite))
          .filter((p) => !p.includes('#REF!'))
    }
    appliquer(copie)
  }

  const deplacerAxe = (axe: 'ligne' | 'colonne', sens: 1 | -1) => {
    const position = axe === 'ligne' ? sel.l : sel.c
    const cible = position + sens
    if (cible < 1) return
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

  const sommeAutomatique = () => {
    // Plage contiguë de nombres au-dessus, sinon la sélection.
    let debut = sel.l - 1
    while (debut >= 1) {
      const r = resultats.get(`${feuille.nom}!${refTexte(sel.c, debut)}`)
      if (typeof r?.valeur !== 'number') break
      debut--
    }
    const formule =
      debut < sel.l - 1
        ? `=SOMME(${refTexte(sel.c, debut + 1)}:${refTexte(sel.c, sel.l - 1)})`
        : `=SOMME(${refTexte(plage.c1, plage.l1)}:${refTexte(plage.c2, plage.l2)})`
    majEdition({ pos: sel, texte: formule })
  }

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
  const enregistrer = async (format: 'xlsx' | 'csv' | 'pdf') => {
    setOccupe(true)
    const commande =
      format === 'xlsx' ? 'enregistrer' : format === 'csv' ? 'csv-ecrire' : 'exporter-pdf'
    let r = await app.TableurOutil(commande, { nom, classeur: classeurPourFichier() })
    if (r.erreur && /existe|écraser/i.test(String(r.erreur))) {
      if (window.confirm(`${r.erreur}\nÉcraser le fichier existant ?`))
        r = await app.TableurOutil(commande, {
          nom, classeur: classeurPourFichier(), ecraser: true,
        })
    }
    setOccupe(false)
    if (r.erreur) setMessage(r.erreur)
    else {
      setMessage(r.note ?? `Enregistré : ${r.fichier?.nom ?? nom} (data/documents/tableurs/).`)
      const f = r.fichier_pdf ?? r.fichier
      if (format === 'pdf' && f && surLireDocument) surLireDocument(f)
    }
  }
  const ouvrirListe = async () => {
    const r = await app.TableurOutil('liste', {})
    setFichiers(r.fichiers ?? [])
    setListeOuverte(true)
    if (r.erreur) setMessage(r.erreur)
  }
  const ouvrirFichier = async (f: any) => {
    setOccupe(true)
    const r = await app.TableurOutil('ouvrir', {
      chemin: f.chemin ?? f.relatif ?? f.nom,
      nom: f.nom,
    })
    setOccupe(false)
    setListeOuverte(false)
    if (r.erreur) setMessage(r.erreur)
    else if (r.classeur) {
      appliquer(r.classeur)
      setNom(String(f.nom ?? 'Classeur').replace(/\.(xlsx|csv)$/i, ''))
      setMessage(
        (r.avertissements ?? []).join(' ') ||
          'Classeur ouvert. Le suivi annuel exporté s’ouvre ici aussi.',
      )
    }
  }
  const ouvrirPC = async () => {
    setOccupe(true)
    const r = await app.TableurOuvrirPC()
    setOccupe(false)
    if (r.erreur) setMessage(r.erreur)
    else if (r.classeur) setAttentePC(r) // avertissements montrés avant ouverture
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

  const nouveau = (idModele?: string) => {
    const modele = modeles().find((m) => m.id === idModele)
    appliquer(
      modele ? ajusterLargeursModele(cloner(modele.classeur)) : classeurVide(),
    )
    setNom(modele ? modele.nom : 'Classeur sans titre')
    setSel({ c: 1, l: 1 })
    setAncre({ c: 1, l: 1 })
  }

  const demanderSam = () => {
    const resume: string[] = []
    for (const [ref, cellule] of Object.entries(feuille.cellules).slice(0, 200))
      resume.push(`${ref}=${cellule.f ? `=${cellule.f}` : String(cellule.v ?? '')}`)
    surDemanderSam(
      `Tableur, feuille « ${feuille.nom} ». Cellules actuelles : ${resume.join(' ; ') || '(vide)'}. ` +
        `Demande : ${demandeSam || 'propose une formule utile pour la cellule ' + refSel}. ` +
        'Réponds avec les cellules à écrire en JSON {"cellules":{"A1":"=SOMME(B1:B9)"}} ' +
        'entre :::proposition-document et :::, rien d’autre. Écris des formules ' +
        'françaises (séparateur ;), jamais des résultats calculés de tête.',
    )
    setMessage('Demande envoyée à SAM : sa proposition sera surlignée ici, à accepter ou refuser.')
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
  const premiereLigne = Math.max(0, Math.floor(defil.y / hauteur) - 2)
  const derniereLigne = Math.min(
    lignesVisibles.length,
    Math.ceil((defil.y + defil.h) / hauteur) + 2,
  )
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

  const rendreCellule = (c: number, l: number, indexLigne: number) => {
    if (celluleFusionnee(c, l)) return null
    const ref = refTexte(c, l)
    const cellule = feuille.cellules[ref]
    const r = resultats.get(`${feuille.nom}!${ref}`)
    const style = cellule?.style
    const etendue = etendueFusion(c, l)
    const largeur =
      positionsCol[Math.min(nbColonnes, c + etendue.cols - 1)]! -
      positionsCol[c - 1]!
    const dansPlage = c >= plage.c1 && c <= plage.c2 && l >= plage.l1 && l <= plage.l2
    const proposee = proposition && ref in proposition
    return (
      <div
        key={ref}
        role="gridcell"
        aria-label={ref}
        data-ref={ref}
        className={`tableur-cellule${dansPlage ? ' selectionnee' : ''}${
          c === sel.c && l === sel.l ? ' active' : ''
        }${proposee ? ' proposee' : ''}`}
        style={{
          left: LARGEUR_ENTETE + positionsCol[c - 1]!,
          top: hauteur + indexLigne * hauteur,
          width: largeur,
          height: hauteur * etendue.lignes,
          fontWeight: style?.gras ? 700 : undefined,
          fontStyle: style?.italique ? 'italic' : undefined,
          color: couleurTexteLisible(style),
          background: couleurAffichee(style?.fond),
          border: style?.bordure ? '1px solid var(--bordure)' : undefined,
          textAlign:
            style?.alignement === 'centre'
              ? 'center'
              : style?.alignement === 'droite' ||
                  (!style?.alignement && typeof r?.valeur === 'number')
                ? 'right'
                : 'left',
          whiteSpace: style?.retourLigne ? 'normal' : 'nowrap',
          fontSize: 13 * zoom,
        }}
        title={
          r?.erreur
            ? `${r.erreur} — ${r.explication ?? ''}`
            : r?.avertissement
              ? r.avertissement
            : proposee
              ? `Proposition SAM : ${proposition[ref]}`
              : undefined
        }
        onMouseDown={(e) => {
          if (remplissage.current) return
          const pos = { c, l }
          setSel(pos)
          if (!e.shiftKey) setAncre(pos)
          selectionGlissee.current = true
          grilleRef.current?.focus()
        }}
        onMouseEnter={() => {
          if (remplissage.current) setCibleRemplissage({ c, l })
          else if (selectionGlissee.current) setSel({ c, l })
        }}
        onDoubleClick={() => majEdition({ pos: { c, l }, texte: texteCellule({ c, l }) })}
      >
        {edition && edition.pos.c === c && edition.pos.l === l ? (
          <input
            aria-label={`Éditer ${ref}`}
            autoFocus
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
        ) : (
          formaterValeur(r ?? { valeur: null }, style)
        )}
      </div>
    )
  }

  const terminerRemplissage = () => {
    const source = remplissage.current
    const cible = cibleRemplissage
    remplissage.current = null
    setCibleRemplissage(null)
    if (!source || !cible) return
    const celluleSource = feuille.cellules[refTexte(source.c, source.l)]
    if (!celluleSource) return
    majFeuille((f) => {
      for (let l = Math.min(source.l, cible.l); l <= Math.max(source.l, cible.l); l++)
        for (let c = Math.min(source.c, cible.c); c <= Math.max(source.c, cible.c); c++) {
          if (c === source.c && l === source.l) continue
          const copie = cloner(celluleSource)
          if (copie.f) {
            copie.f = deplacerReferences(copie.f, c - source.c, l - source.l)
            delete copie.f_excel
          }
          f.cellules[refTexte(c, l)] = copie
        }
      return f
    })
  }

  // ── ruban (lot 18-2 C, affichage seulement) ─────────────────────────
  const [onglet, setOnglet] = useState<'Fichier'|'Accueil'|'Insertion'|'Formules'|'Données'|'Affichage'>('Accueil')
  const [rubanReplie, setRubanReplie] = useState(false)
  const [menuRepli, setMenuRepli] = useState(false)
  const [palette, setPalette] = useState<'texte'|'fond'|null>(null)
  const [largeurRuban, setLargeurRuban] = useState(1600)
  const rubanRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = rubanRef.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const o = new ResizeObserver(() => setLargeurRuban(el.clientWidth || 1600))
    o.observe(el)
    return () => o.disconnect()
  }, [])
  const chemins: Record<string,string> = {
    enregistrer:'M5 3h11l3 3v15H5z M8 3v5h8V3 M8 21v-7h8v7',
    annuler:'M9 14 4 9l5-5 M4 9h9a7 7 0 0 1 0 14h-3',
    refaire:'m15 14 5-5-5-5 M20 9h-9a7 7 0 0 0 0 14h3',
    plein:'M4 9V4h5 M20 9V4h-5 M4 15v5h5 M20 15v5h-5',
    nouveau:'M6 2h9l5 5v15H6z M14 2v6h6 M12 11v7 M8.5 14.5h7',
    ouvrir:'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
    pc:'M4 5h16v11H4z M2 20h20 M9 20l1-4h4l1 4',
    pdf:'M6 2h9l5 5v15H6z M14 2v6h6 M9 17c2-4 4-4 6 0',
    csv:'M4 4h16v16H4z M4 9h16 M4 15h16 M9 4v16 M15 4v16',
    gras:'M7 4h7a4 4 0 0 1 0 8H7z M7 12h8a4 4 0 0 1 0 8H7z M7 4v16',
    italique:'M10 4h9 M5 20h9 M14 4l-4 16',
    bordures:'M4 4h16v16H4z M4 12h16 M12 4v16',
    gauche:'M4 6h16 M4 12h10 M4 18h13',
    centre:'M4 6h16 M7 12h10 M5 18h14',
    droite:'M4 6h16 M10 12h10 M7 18h13',
    retour:'M4 6h13v6H8 M11 9l-3 3 3 3 M4 19h16',
    fusion:'M4 5h16v14H4z M9 12h6 M12 9v6',
    nombre:'M7 4v16 M17 4v16 M4 9h16 M4 15h16',
    somme:'M18 5H7l6 7-6 7h11',
    tva:'M19 5 5 19 M7.5 7.5h.01 M16.5 16.5h.01',
    remise:'M4 4h7l9 9-7 7-9-9z M8 8h.01',
    devis:'M6 2h9l5 5v15H6z M9 12h7 M9 16h5',
    sam:'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z M19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z',
    lignePlus:'M4 12h16 M12 5v14 M4 5h16 M4 19h16',
    ligneMoins:'M4 12h16 M4 5h16 M4 19h16',
    monter:'M12 19V5 M5 12l7-7 7 7',
    descendre:'M12 5v14 M5 12l7 7 7-7',
    colPlus:'M12 4v16 M5 12h14 M5 4v16 M19 4v16',
    colMoins:'M12 4v16 M5 4v16 M19 4v16',
    gaucheF:'M19 12H5 M12 19l-7-7 7-7',
    droiteF:'M5 12h14 M12 5l7 7-7 7',
    fonction:'M18 4c-3 0-4 2-5 5l-3 9c-1 2-2 3-4 3 M6 10h8',
    triAZ:'M7 4v13 M4 14l3 3 3-3 M13 7h7 M13 12h5 M13 17h3',
    triZA:'M7 20V7 M4 10l3-3 3 3 M13 7h3 M13 12h5 M13 17h7',
    filtre:'M4 5h16l-6 7v5l-4 2v-7z',
    chercher:'M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12 M15.5 15.5 21 21',
    remplacer:'M7 7h11 M15 4l3 3-3 3 M17 17H6 M9 14l-3 3 3 3',
    figer:'M12 3v10 M8 9l4 4 4-4 M5 17h14 M5 21h14',
    zoom:'M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12 M15.5 15.5 21 21 M11 8v6 M8 11h6',
    plus:'M12 5v14 M5 12h14',
    chevron:'m6 9 6 6 6-6',
  }
  const Icone = ({nom, taille=22}:{nom:string;taille?:number}) => (
    <svg width={taille} height={taille} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={chemins[nom] ?? chemins.plus}/></svg>
  )
  type Action = {libelle:string; icone?:string; aide:string; clic:()=>void; actif?:boolean; desactive?:boolean; texteVisible?:string}
  const Grand = (a:Action) => (
    <button key={a.libelle} type="button" className={`ruban-grand${a.actif?' actif':''}`} title={a.aide} aria-label={a.libelle} aria-pressed={a.actif} disabled={a.desactive} onClick={a.clic}>
      {a.icone && <Icone nom={a.icone} taille={28}/>}<span>{a.texteVisible ?? a.libelle}</span>
    </button>
  )
  const Petit = (a:Action) => (
    <button key={a.libelle} type="button" className={`ruban-petit${a.actif?' actif':''}`} title={a.aide} aria-label={a.libelle} aria-pressed={a.actif} disabled={a.desactive} onClick={a.clic}>
      {a.icone && <Icone nom={a.icone} taille={17}/>}<span>{a.texteVisible ?? a.libelle}</span>
    </button>
  )
  // Correction 3 : gras, italique, bordures et les 3 alignements en
  // icônes seules côte à côte, nom complet en info-bulle et pour les
  // lecteurs d'écran — la place gagnée garde Devis et SAM visibles.
  const IconeSeule = (a:Action) => (
    <button key={a.libelle} type="button" className={`ruban-icone-seule${a.actif?' actif':''}`}
      title={`${a.libelle} — ${a.aide}`} aria-label={a.libelle} aria-pressed={a.actif}
      disabled={a.desactive} onClick={a.clic}>
      {a.icone && <Icone nom={a.icone} taille={19}/>}
    </button>
  )
  const Pile = (actions:Action[]) => <div className="ruban-pile">{actions.map(Petit)}</div>
  const couleurs = ['#000000','#404040','#808080','#c0392b','#e67e22','#f1c40f','#27ae60','#1e7a46','#2471a3','#2e86c1','#7d3c98','#ffffff']
  const BoutonCouleur = ({type}:{type:'texte'|'fond'}) => {
    const actuelle = type==='texte' ? (couleurAffichee(celluleSel?.style?.couleur) ?? '#000000') : (couleurAffichee(celluleSel?.style?.fond) ?? 'transparent')
    return (
      <span className="ruban-couleur-zone">
        <button type="button" className="ruban-petit ruban-bouton-couleur" aria-haspopup="true" aria-expanded={palette===type}
          aria-label={type==='texte'?'Couleur du texte':'Couleur de fond'}
          title={type==='texte'?'Couleur du texte — choisir la couleur des lettres de la case':'Couleur de fond — choisir la couleur derrière le texte de la case'}
          onClick={()=>setPalette(palette===type?null:type)}>
          {/* Correction 4 : texte = lettre A + bande ; fond = pot de peinture + bande. */}
          {type==='texte' ? (
            <span className="ruban-lettre-couleur" aria-hidden="true">A<i style={{background:actuelle}}/></span>
          ) : (
            <span className="ruban-pot-couleur" aria-hidden="true">
              <svg className="ruban-pot" width="19" height="17" viewBox="0 0 24 22" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                <path d="M5 9h14l-1.6 10.2a2 2 0 0 1-2 1.8H8.6a2 2 0 0 1-2-1.8L5 9z"/>
                <path d="M4 9h16M8.5 9a3.5 3.5 0 0 1 7 0M12 13.2c.9 1.1 1.4 1.9 1.4 2.7a1.4 1.4 0 1 1-2.8 0c0-.8.5-1.6 1.4-2.7z"/>
              </svg>
              <i className={actuelle==='transparent'?'ruban-bande-aucun':undefined} style={{background:actuelle}}/>
            </span>
          )}
          <span>{type==='texte'?'Texte':'Fond'}</span><Icone nom="chevron" taille={13}/>
        </button>
        {palette===type && (
          <span className="ruban-palette" role="menu" aria-label={type==='texte'?'Palette couleur du texte':'Palette couleur de fond'}>
            {couleurs.map(c=>(
              <button key={c} type="button" className="ruban-pastille" style={{background:c}} aria-label={`Couleur ${c}`} title={`Appliquer cette couleur`}
                onClick={()=>{styler(type==='texte'?{couleur:c}:{fond:c});setPalette(null)}}/>
            ))}
            {type==='fond' && <button type="button" className="ruban-aucun" onClick={()=>{styler({fond:undefined});setPalette(null)}}>Aucun fond</button>}
            <label className="ruban-autre-couleur">Autre couleur
              <input type="color" aria-label={type==='texte'?'Autre couleur du texte':'Autre couleur de fond'}
                ref={el=>{
                  // Événement natif : une seule fois, au choix validé. onChange de
                  // React suivrait chaque mouvement et viderait l'historique.
                  if(el)el.onchange=()=>{styler(type==='texte'?{couleur:el.value}:{fond:el.value});setPalette(null)}
                }}/>
            </label>
          </span>
        )}
      </span>
    )
  }
  const insererFonction = (nom:string) => majEdition({pos:sel, texte:`=${nom}(`})
  const familles: Array<[string, Array<[string,string]>]> = [
    ['Calcul',[['SOMME','Additionne des nombres'],['MOYENNE','Calcule la moyenne'],['MIN','Donne le plus petit nombre'],['MAX','Donne le plus grand nombre'],['NB','Compte les nombres'],['ARRONDI','Arrondit un nombre']]],
    ['Logique',[['SI','Choisit selon une condition'],['ET','Vrai si tout est vrai'],['OU','Vrai si au moins un est vrai'],['NON','Inverse vrai et faux'],['SIERREUR','Remplace une erreur par autre chose']]],
    ['Texte',[['CONCAT','Colle des textes ensemble'],['GAUCHE','Prend les lettres du début'],['DROITE','Prend les lettres de la fin'],['MAJUSCULE','Met le texte en majuscules'],['MINUSCULE','Met le texte en minuscules']]],
    ['Date',[['AUJOURDHUI','Donne la date du jour'],['DATE','Fabrique une date'],['ANNEE','Donne l’année d’une date'],['MOIS','Donne le mois d’une date'],['JOUR','Donne le jour d’une date']]],
    ['Recherche',[['RECHERCHEV','Cherche dans une colonne'],['RECHERCHEX','Cherche une valeur et rend sa ligne'],['INDEX','Donne une case d’un tableau'],['EQUIV','Trouve la position d’une valeur']]],
  ]
  const groupes: Record<string, Array<{nom:string;largeur:number;largeurCompacte?:number;contenu:React.ReactNode}>> = {
    Fichier:[
      {nom:'Nouveau',largeur:292,largeurCompacte:187,contenu:<div className="ruban-ligne">{Grand({libelle:'Nouveau classeur vide',icone:'nouveau',aide:'Commencer un classeur vide, sans rien dedans',clic:()=>nouveau()})}
        <label className="ruban-choix">Modèles tout prêts
          <select aria-label="Nouveau classeur" value="" onChange={e=>e.target.value&&nouveau(e.target.value==='vide'?undefined:e.target.value)}>
            <option value="">Choisir un modèle…</option><option value="vide">Classeur vide</option>
            {modeles().map(m=><option key={m.id} value={m.id}>Modèle : {m.nom}</option>)}
          </select></label></div>},
      {nom:'Ouvrir',largeur:212,largeurCompacte:53,contenu:Pile([
        {libelle:'Ouvrir un classeur enregistré',icone:'ouvrir',aide:'Retrouver un classeur déjà enregistré dans MarexGen',clic:()=>void ouvrirListe()},
        {libelle:'Ouvrir depuis le PC…',icone:'pc',aide:'Ouvrir un fichier Excel ou CSV de votre ordinateur, sur une copie',clic:()=>void ouvrirPC()},
      ])},
      {nom:'Enregistrer',largeur:249,largeurCompacte:89,contenu:<div className="ruban-ligne">
        {Grand({libelle:'Enregistrer en Excel',icone:'enregistrer',aide:'Enregistrer le classeur en fichier Excel (.xlsx)',clic:()=>void enregistrer('xlsx'),desactive:occupe})}
        {Pile([
          {libelle:'Exporter en PDF',icone:'pdf',aide:'Créer un PDF à imprimer ou à envoyer',clic:()=>void enregistrer('pdf'),desactive:occupe},
          {libelle:'Exporter en CSV',icone:'csv',aide:'Créer un fichier CSV simple, lisible partout',clic:()=>void enregistrer('csv'),desactive:occupe},
        ])}</div>},
    ],
    Accueil:[
      {nom:'Police',largeur:186,largeurCompacte:116,contenu:<div className="ruban-pile ruban-police">
        <div className="ruban-icones-ligne">{[
          {libelle:'Gras',icone:'gras',aide:'mettre le texte en gras, ou l’enlever',clic:()=>styler({gras:!celluleSel?.style?.gras}),actif:!!celluleSel?.style?.gras},
          {libelle:'Italique',icone:'italique',aide:'pencher le texte, ou le remettre droit',clic:()=>styler({italique:!celluleSel?.style?.italique}),actif:!!celluleSel?.style?.italique},
          {libelle:'Bordures',icone:'bordures',aide:'dessiner un cadre autour des cases choisies, ou l’enlever',clic:()=>styler({bordure:!celluleSel?.style?.bordure}),actif:!!celluleSel?.style?.bordure},
        ].map(IconeSeule)}</div>
        <div className="ruban-ligne ruban-couleurs">{BoutonCouleur({type:'texte'})}{BoutonCouleur({type:'fond'})}</div>
      </div>},
      {nom:'Alignement',largeur:121,largeurCompacte:111,contenu:<div className="ruban-icones-ligne">{[
        {libelle:'Aligner à gauche',icone:'gauche',aide:'mettre le texte contre le bord gauche de la case',clic:()=>styler({alignement:'gauche'}),actif:celluleSel?.style?.alignement==='gauche'},
        {libelle:'Centrer',icone:'centre',aide:'mettre le texte au milieu de la case',clic:()=>styler({alignement:'centre'}),actif:celluleSel?.style?.alignement==='centre'},
        {libelle:'Aligner à droite',icone:'droite',aide:'mettre le texte contre le bord droit de la case',clic:()=>styler({alignement:'droite'}),actif:celluleSel?.style?.alignement==='droite'},
      ].map(IconeSeule)}</div>},
      {nom:'Texte dans la case',largeur:136,largeurCompacte:132,contenu:Pile([
        {libelle:'Retour à la ligne',texteVisible:'Retour ligne',icone:'retour',aide:'Retour à la ligne — afficher tout le texte dans la case, sur plusieurs lignes',clic:()=>styler({retourLigne:!celluleSel?.style?.retourLigne}),actif:!!celluleSel?.style?.retourLigne},
        {libelle:'Fusionner les cases',texteVisible:'Fusionner',icone:'fusion',aide:'Fusionner les cases — réunir les cases choisies en une seule grande case, ou les séparer',clic:()=>majFeuille(f=>{const ref=`${refTexte(plage.c1,plage.l1)}:${refTexte(plage.c2,plage.l2)}`;f.fusions=(f.fusions??[]).includes(ref)?(f.fusions??[]).filter(x=>x!==ref):[...(f.fusions??[]),ref];return f})},
      ])},
      // Correction 5 : seul « Nombre » (nom du groupe, en dessous) reste ;
      // correction 4 : % est le vrai signe %, sans icône confondue avec TVA.
      {nom:'Nombre',largeur:149,largeurCompacte:97,contenu:<div className="ruban-pile ruban-nombre">
        <select aria-label="Format de cellule" title="Choisir comment les nombres s’affichent dans les cases choisies" value={celluleSel?.style?.format??'general'} onChange={e=>styler({format:e.target.value as StyleCellule['format']})}>
          <option value="general">Format général</option><option value="nombre">Nombre</option><option value="montant">F CFA</option>
          <option value="pourcentage">Pourcentage</option><option value="date">Date</option><option value="texte">Texte</option>
        </select>
        <div className="ruban-ligne">
          {Petit({libelle:'F CFA',icone:'nombre',aide:'Afficher les montants en francs CFA',clic:()=>styler({format:'montant'}),actif:celluleSel?.style?.format==='montant'})}
          <button type="button" className={`ruban-petit ruban-pourcentage${celluleSel?.style?.format==='pourcentage'?' actif':''}`}
            title="Pourcentage — afficher les nombres avec le signe %" aria-label="Pourcentage"
            aria-pressed={celluleSel?.style?.format==='pourcentage'}
            onClick={()=>styler({format:'pourcentage'})}>%</button>
        </div></div>},
      {nom:'Calcul',largeur:253,largeurCompacte:153,contenu:<div className="ruban-ligne">
        {Grand({libelle:'Somme automatique',icone:'somme',aide:'Additionner les nombres juste au-dessus de la case',clic:sommeAutomatique})}
        <div className="ruban-pile">
          {/* Correction 4 : TVA écrit en toutes lettres, sans l’icône %. */}
          <span className="ruban-ligne ruban-tva-ligne">
            <button type="button" className="ruban-petit ruban-tva"
              title="TVA — calculer la TVA sur le montant juste au-dessus" aria-label="TVA"
              onClick={()=>majEdition({pos:sel,texte:`=${refTexte(sel.c,Math.max(1,sel.l-1))}*${String(tvaPct).replace('.',',')}%`})}>TVA</button>
            <label className="ruban-taux" title="Taux de TVA en pourcentage">Taux <input type="number" aria-label="Taux de TVA en pourcentage" value={tvaPct} min={0} onChange={e=>setTvaPct(Number(e.target.value)||0)}/> %</label></span>
          {Petit({libelle:'Remise',icone:'remise',aide:'Enlever un pourcentage au montant juste au-dessus',clic:()=>{const pct=window.prompt('Remise en pourcentage ?','10');if(pct!==null)majEdition({pos:sel,texte:`=${refTexte(sel.c,Math.max(1,sel.l-1))}*(1-${String(Number(pct.replace(',','.'))||0).replace('.',',')}%)`})}})}
        </div></div>},
      {nom:'Devis',largeur:109,largeurCompacte:53,contenu:Grand({libelle:'Créer un devis',icone:'devis',aide:'Transformer les lignes choisies en devis tout prêt',clic:()=>setDevisOuvert(true)})},
      {nom:'SAM',largeur:172,largeurCompacte:100,contenu:<div className="ruban-pile ruban-sam-zone">
        <input aria-label="Demander à SAM" placeholder="Ex. : crée un budget" value={demandeSam}
          onChange={e=>setDemandeSam(e.target.value)} onKeyDown={e=>e.key==='Enter'&&demanderSam()}/>
        {Grand({libelle:'Demander à SAM',icone:'sam',aide:'SAM propose des cases ou une formule, vous acceptez ou refusez',clic:demanderSam})}
      </div>},
    ],
    Insertion:[
      {nom:'Lignes',largeur:253,largeurCompacte:90,contenu:<div className="ruban-ligne">
        {Grand({libelle:'Ajouter une ligne',icone:'lignePlus',aide:'Insérer une ligne vide à la place de la ligne choisie',clic:()=>transformerAxe('ligne',sel.l,1)})}
        {Pile([
          {libelle:'Retirer la ligne',icone:'ligneMoins',aide:'Supprimer la ligne choisie (annulable avec Annuler)',clic:()=>transformerAxe('ligne',sel.l,-1)},
          {libelle:'Monter la ligne',icone:'monter',aide:'Échanger la ligne choisie avec celle du dessus',clic:()=>deplacerAxe('ligne',-1)},
          {libelle:'Descendre la ligne',icone:'descendre',aide:'Échanger la ligne choisie avec celle du dessous',clic:()=>deplacerAxe('ligne',1)},
        ])}</div>},
      {nom:'Colonnes',largeur:285,largeurCompacte:89,contenu:<div className="ruban-ligne">
        {Grand({libelle:'Ajouter une colonne',icone:'colPlus',aide:'Insérer une colonne vide à la place de la colonne choisie',clic:()=>transformerAxe('colonne',sel.c,1)})}
        {Pile([
          {libelle:'Retirer la colonne',icone:'colMoins',aide:'Supprimer la colonne choisie (annulable avec Annuler)',clic:()=>transformerAxe('colonne',sel.c,-1)},
          {libelle:'Colonne vers la gauche',icone:'gaucheF',aide:'Échanger la colonne choisie avec celle de gauche',clic:()=>deplacerAxe('colonne',-1)},
          {libelle:'Colonne vers la droite',icone:'droiteF',aide:'Échanger la colonne choisie avec celle de droite',clic:()=>deplacerAxe('colonne',1)},
        ])}</div>},
    ],
    Formules: familles.map(([famille,fonctions])=>({
      nom:famille, largeur: famille==='Calcul'?301:348, largeurCompacte: famille==='Calcul'?168:178,
      contenu:<div className="ruban-fonctions">{fonctions.map(([nom,explication])=>(
        <button key={nom} type="button" className="ruban-fonction" title={`${nom} : ${explication}. Cliquez pour l’écrire dans la case.`}
          aria-label={`Insérer la fonction ${nom}`} onClick={()=>insererFonction(nom)}>
          <strong>{nom}</strong><small>{explication}</small>
        </button>))}</div>,
    })),
    Données:[
      {nom:'Tri et filtre',largeur:217,largeurCompacte:136,contenu:<div className="ruban-ligne">
        {Grand({libelle:'Trier A→Z',icone:'triAZ',aide:'Ranger les lignes de A à Z, ou du plus petit au plus grand',clic:()=>trier(true)})}
        {Grand({libelle:'Trier Z→A',icone:'triZA',aide:'Ranger les lignes de Z à A, ou du plus grand au plus petit',clic:()=>trier(false)})}
        <div className="ruban-pile">
          {Petit({libelle:'Filtre',icone:'filtre',aide:'Ne montrer que les lignes qui contiennent un mot',clic:()=>majFeuille(f=>({...f,filtre:!f.filtre})),actif:!!feuille.filtre})}
          {feuille.filtre && <input type="search" aria-label="Filtrer la colonne sélectionnée" placeholder="Mot à garder…" value={filtreTexte} onChange={e=>setFiltreTexte(e.target.value)}/>}
        </div></div>},
      {nom:'Rechercher et remplacer',largeur:315,largeurCompacte:177,contenu:<div className="ruban-pile ruban-recherche">
        <span className="ruban-ligne"><input type="search" aria-label="Rechercher dans le classeur" placeholder="Mot ou nombre à trouver…" value={recherche} onChange={e=>setRecherche(e.target.value)}/>
          {Petit({libelle:'Chercher',icone:'chercher',aide:'Aller à la première case qui contient ce mot',clic:()=>{const trouves=chercher(classeur,recherche);if(!trouves.length)setMessage(`« ${recherche} » introuvable.`);else{const t=trouves[0]!;const idx=classeur.feuilles.findIndex(f=>f.nom===t.feuille);if(idx>=0)setClasseur({...classeur,feuilleActive:idx});const r=analyserRef(t.ref);if(r){setSel({c:r.col,l:r.ligne});setAncre({c:r.col,l:r.ligne})}setMessage(`${trouves.length} résultat(s), premier : ${t.feuille}!${t.ref}.`)}}})}</span>
        <span className="ruban-ligne"><input aria-label="Remplacer par" placeholder="Remplacer par…" value={remplacement} onChange={e=>setRemplacement(e.target.value)}/>
          {Petit({libelle:'Remplacer tout',icone:'remplacer',aide:'Remplacer partout, en une fois (annulable)',clic:()=>{if(!recherche)return;appliquer(remplacerTout(classeur,recherche,remplacement));setMessage('Remplacement fait (annulable).')}})}</span>
      </div>},
    ],
    Affichage:[
      {nom:'Figer',largeur:208,largeurCompacte:99,contenu:<div className="ruban-ligne">
        {Grand({libelle:'Figer la 1re ligne',icone:'figer',aide:'Garder la première ligne visible quand on descend',clic:()=>majFeuille(f=>({...f,figerLigne:!f.figerLigne})),actif:!!feuille.figerLigne})}
        {Grand({libelle:'Figer la 1re colonne',icone:'figer',aide:'Garder la première colonne visible quand on va à droite',clic:()=>majFeuille(f=>({...f,figerColonne:!f.figerColonne})),actif:!!feuille.figerColonne})}
      </div>},
      {nom:'Zoom',largeur:135,largeurCompacte:140,contenu:<div className="ruban-pile">
        <label className="ruban-choix">Taille d’affichage
          <select aria-label="Zoom" value={zoom} onChange={e=>setZoom(Number(e.target.value))}>
            {[0.5,0.75,1,1.25,1.5,2].map(z=><option key={z} value={z}>{Math.round(z*100)} %</option>)}
          </select></label>
        {Petit({libelle:plein?'Réduire la fenêtre':'Pleine fenêtre',icone:'plein',aide:'Agrandir le tableur à tout l’écran, ou revenir en arrière',clic:()=>setPlein(p=>!p),actif:plein})}
      </div>},
    ],
  }
  const groupesOnglet = groupes[onglet]!
  // Corrections 3 et 10 : à 1200 px tout l'onglet Accueil tient
  // (1126 px de groupes déclarés, mesurés en navigateur) et « Autres boutons » disparaît. En fenêtre
  // étroite (760 px et moins, donc à 600 px) les boutons passent en
  // icônes seules et les groupes rétrécissent. Calcul (Somme
  // automatique), Devis et SAM restent toujours visibles avant
  // « Autres boutons » ; les autres groupes s'y rangent dans l'ordre.
  // Aucun bouton n'est perdu.
  const rubanCompact = largeurRuban <= 760
  const largeurGroupe = (g: (typeof groupesOnglet)[number]) =>
    rubanCompact ? (g.largeurCompacte ?? g.largeur) : g.largeur
  const largeurTotale = groupesOnglet.reduce((s,g)=>s+largeurGroupe(g),0)
  const prioritaires = groupesOnglet.filter(
    g=>g.nom==='Calcul'||g.nom==='Devis'||g.nom==='SAM',
  )
  let visibles: typeof groupesOnglet
  let caches: typeof groupesOnglet
  if (largeurTotale <= Math.max(280,largeurRuban-12)) {
    visibles = groupesOnglet
    caches = []
  } else {
    const reserveAutres = rubanCompact ? 55 : 108
    const budget = Math.max(
      0,
      largeurRuban-12-reserveAutres-
        prioritaires.reduce((s,g)=>s+largeurGroupe(g),0),
    )
    let cumul = 0
    const gardes = new Set<string>()
    for (const g of groupesOnglet) {
      if (prioritaires.includes(g)) { gardes.add(g.nom); continue }
      if (cumul+largeurGroupe(g)<=budget) { cumul+=largeurGroupe(g); gardes.add(g.nom) }
    }
    visibles = groupesOnglet.filter(g=>gardes.has(g.nom))
    caches = groupesOnglet.filter(g=>!gardes.has(g.nom))
  }
  const statsSelection = (() => {
    const nombres:number[]=[]
    for(let l=plage.l1;l<=plage.l2;l++)for(let c=plage.c1;c<=plage.c2;c++){
      const v=resultats.get(`${feuille.nom}!${refTexte(c,l)}`)?.valeur
      if(typeof v==='number')nombres.push(v)
    }
    if(!nombres.length)return null
    const somme=nombres.reduce((a,b)=>a+b,0)
    return {somme,moyenne:somme/nombres.length,nombre:nombres.length}
  })()
  const fmtNombre = (n:number)=>n.toLocaleString('fr-FR',{maximumFractionDigits:2})
  const ruban = (
    <div ref={rubanRef} className={`ruban-zone${rubanCompact ? ' ruban-compact' : ''}`}>
      <div className="ruban-barre-fine">
        <span className="ruban-barre-actions">
          <button type="button" title="Enregistrer le classeur en Excel" aria-label="Enregistrer" disabled={occupe} onClick={()=>void enregistrer('xlsx')}><Icone nom="enregistrer" taille={17}/></button>
          <button type="button" title="Annuler la dernière action (Ctrl+Z)" aria-label="Annuler" onClick={annuler}><Icone nom="annuler" taille={17}/></button>
          <button type="button" title="Refaire l’action annulée (Ctrl+Y)" aria-label="Refaire" onClick={refaire}><Icone nom="refaire" taille={17}/></button>
        </span>
        <input aria-label="Nom du classeur" value={nom} onChange={e=>setNom(e.target.value)} className="tableur-nom ruban-nom"
          title="Nom du classeur : cliquez pour le changer"/>
        <button type="button" className="ruban-plein" title="Agrandir le tableur à tout l’écran, ou revenir en arrière"
          aria-label={plein?'Réduire la fenêtre':'Pleine fenêtre'} onClick={()=>setPlein(p=>!p)}>
          <Icone nom="plein" taille={17}/><span>{plein?'Réduire':'Pleine fenêtre'}</span>
        </button>
      </div>
      <div className="ruban-onglets" role="tablist" aria-label="Onglets du tableur">
        {(Object.keys(groupes) as Array<keyof typeof groupes>).map(o=>(
          <button key={o} type="button" role="tab" aria-selected={onglet===o}
            className={onglet===o?'actif':''} title={`Onglet ${o}`}
            onClick={()=>{setOnglet(o as typeof onglet);setRubanReplie(false);setMenuRepli(false)}}>{o}</button>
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
      <div className="tableur-formule">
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
          <span className="tableur-erreur" role="alert">
            {resultatSel.erreur} — {resultatSel.explication}
          </span>
        )}
        {resultatSel?.avertissement && (
          <span className="tableur-avertissement" role="status">
            {resultatSel.avertissement}
          </span>
        )}
      </div>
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
          {fichiers.length === 0 && <p>Aucun classeur pour le moment.</p>}
          <ul>
            {fichiers.map((f, i) => (
              <li key={f.chemin ?? f.nom ?? i}>
                <IconeFichier
                  extension={String(f.nom ?? '').endsWith('.csv') ? '.csv' : '.xlsx'}
                  taille={18}
                />
                <button type="button" onClick={() => void ouvrirFichier(f)}>
                  {f.nom}
                </button>
                {f.annee && <small> {f.annee}</small>}
              </li>
            ))}
          </ul>
          <button type="button" onClick={() => setListeOuverte(false)}>Fermer</button>
        </div>
      )}
      {attentePC && (
        <div className="tableur-dialogue" role="alertdialog" aria-label="Fichier du PC">
          <strong>Ouverture sur une copie</strong>
          <p>
            Le fichier du PC est travaillé sur une copie : l’original reste intact et
            l’enregistrement se fera sous un autre nom dans le dossier des tableurs.
          </p>
          {(attentePC.avertissements ?? []).length > 0 ? (
            <ul>
              {(attentePC.avertissements as string[]).map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          ) : (
            <p>Ce que le tableur ne sait pas garder (graphiques, macros, tableaux croisés, images) serait perdu dans la copie.</p>
          )}
          <button
            type="button"
            onClick={() => {
              appliquer(attentePC.classeur)
              setNom(
                String(attentePC.nom ?? 'Copie de classeur').replace(/\.(xlsx|csv)$/i, '') +
                  ' (copie)',
              )
              setAttentePC(null)
              setMessage('Copie ouverte. L’original du PC n’a pas été touché.')
            }}
          >
            Ouvrir la copie
          </button>
          <button type="button" onClick={() => setAttentePC(null)}>Annuler</button>
        </div>
      )}
      {proposition && (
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
        onMouseUp={() => {
          selectionGlissee.current = false
          terminerRemplissage()
        }}
      >
        <div
          className="tableur-surface"
          style={{
            width: LARGEUR_ENTETE + positionsCol[nbColonnes]!,
            height: hauteur + lignesVisibles.length * hauteur,
          }}
        >
          <div className="tableur-coin" style={{ width: LARGEUR_ENTETE, height: hauteur }} />
          {Array.from(
            { length: derniereCol - premiereCol + 1 },
            (_, i) => premiereCol + i,
          ).map((c) => (
            <div
              key={`col${c}`}
              className={`tableur-entete-col${c === sel.c ? ' active' : ''}`}
              style={{
                left: LARGEUR_ENTETE + positionsCol[c - 1]!,
                width: largeurCol(c),
                height: hauteur,
                fontSize: 12 * zoom,
              }}
              onMouseDown={() => {
                setSel({ c, l: sel.l })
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
          {lignesVisibles.slice(premiereLigne, derniereLigne).map((l, i) => (
            <div
              key={`ligne${l}`}
              className={`tableur-entete-ligne${l === sel.l ? ' active' : ''}`}
              style={{
                top: hauteur + (premiereLigne + i) * hauteur,
                width: LARGEUR_ENTETE,
                height: hauteur,
                fontSize: 12 * zoom,
              }}
              onMouseDown={() => {
                setSel({ c: sel.c, l })
                setAncre({ c: 1, l })
              }}
            >
              {l}
            </div>
          ))}
          {lignesVisibles
            .slice(premiereLigne, derniereLigne)
            .flatMap((l, i) =>
              Array.from(
                { length: derniereCol - premiereCol + 1 },
                (_, j) => premiereCol + j,
              ).map((c) => rendreCellule(c, l, premiereLigne + i)),
            )}
          {feuille.figerLigne &&
            Array.from(
              { length: derniereCol - premiereCol + 1 },
              (_, i) => premiereCol + i,
            ).map((c) => (
              <div
                key={`fige-ligne${c}`}
                className="tableur-fige-ligne"
                style={{
                  left: LARGEUR_ENTETE + positionsCol[c - 1]!,
                  top: defil.y + hauteur,
                  width: largeurCol(c),
                  height: hauteur,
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
          {feuille.figerColonne &&
            lignesVisibles.slice(premiereLigne, derniereLigne).map((l, i) => (
              <div
                key={`fige-col${l}`}
                className="tableur-fige-colonne"
                style={{
                  left: defil.x + LARGEUR_ENTETE,
                  top: hauteur + (premiereLigne + i) * hauteur,
                  width: largeurCol(1),
                  height: hauteur,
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
          <div
            className="tableur-poignee"
            title="Poignée de recopie : tirer pour recopier"
            style={{
              left: LARGEUR_ENTETE + positionsCol[sel.c]! - 5,
              top: hauteur + (lignesVisibles.indexOf(sel.l) + 1) * hauteur - 5,
            }}
            onMouseDown={(e) => {
              e.stopPropagation()
              remplissage.current = { ...sel }
            }}
          />
        </div>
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
        <span className="tableur-bas-droite">
          {statsSelection && <span className="tableur-stats" aria-label="Résumé de la sélection">Somme : {fmtNombre(statsSelection.somme)} · Moyenne : {fmtNombre(statsSelection.moyenne)} · Nombre : {statsSelection.nombre}</span>}
          <label className="tableur-zoom-bas">Zoom
            <select aria-label="Zoom en bas" value={zoom} onChange={(e) => setZoom(Number(e.target.value))} title="Taille d’affichage de la grille">
              {[0.5, 0.75, 1, 1.25, 1.5, 2].map((z) => <option key={z} value={z}>{Math.round(z * 100)} %</option>)}
            </select>
          </label>
        </span>
      </div>
    </div>
  )
}

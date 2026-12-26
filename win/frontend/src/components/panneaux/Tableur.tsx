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
  deplacerReferences,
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
  type Feuille,
  type StyleCellule,
} from '../../tableur'
import {
  appliquerBordure, bornes, casesDependantes, casesUtilisees, CATALOGUE, CHOIX_BORDURES, cotes, cssBord,
  dansPlage as estDansPlage, formuleAssistee, insererRetirer, lignesEnDouble, lignesFiltrees, listeDe, pageImpression,
  MARGES_MM, POLICES, separerColonne, TAILLES, textePlage, TOUTES_FONCTIONS, valeursColonne, verifier,
  type Plage, type Probleme,
} from '../../tableurOutils'
import {
  AssistantFonction, Choix, ColonneSam, Deroulant, FenetreImpression, Icone, IconeBordure, PaletteCouleurs, PanneauVerification,
  type EtatFonction, type EtatSam,
} from './TableurPanneaux'
import IconeFichier from '../IconeFichier'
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

function cloner<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T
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
  const [attentePC, setAttentePC] = useState<any>(null)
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
          for (let c = plage.c1; c <= plage.c2; c++) {
            // Comme dans Excel : la valeur part, la mise en forme reste.
            const { style, note } = f.cellules[refTexte(c, l)] ?? {}
            if (style || note) f.cellules[refTexte(c, l)] = { v: null, style, note }
            else delete f.cellules[refTexte(c, l)]
          }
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

  const sommeAutomatique = (fonction = 'SOMME') => {
    // Plage contiguë de nombres au-dessus, sinon la sélection.
    let debut = sel.l - 1
    while (debut >= 1) {
      const r = resultats.get(`${feuille.nom}!${refTexte(sel.c, debut)}`)
      if (typeof r?.valeur !== 'number') break
      debut--
    }
    const formule =
      debut < sel.l - 1
        ? `=${fonction}(${refTexte(sel.c, debut + 1)}:${refTexte(sel.c, sel.l - 1)})`
        : `=${fonction}(${refTexte(plage.c1, plage.l1)}:${refTexte(plage.c2, plage.l2)})`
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
  const enregistrer = async (format: 'xlsx' | 'csv' | 'pdf', pageForcee?: { html: string; marge: number }) => {
    setOccupe(true)
    const commande =
      format === 'xlsx' ? 'enregistrer' : format === 'csv' ? 'csv-ecrire' : 'exporter-pdf'
    // PDF : la page de l'aperçu d'impression, donc le même rendu.
    const pdf = format === 'pdf'
      ? { html: apercuImpression(false).html, marge: MARGES_MM[feuille.page?.marges ?? 'normales'], ...pageForcee }
      : {}
    let r = await app.TableurOutil(commande, { nom, classeur: classeurPourFichier(), ...pdf })
    if (r.erreur && /existe|écraser/i.test(String(r.erreur))) {
      if (window.confirm(`${r.erreur}\nÉcraser le fichier existant ?`))
        r = await app.TableurOutil(commande, {
          nom, classeur: classeurPourFichier(), ...pdf, ecraser: true,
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
      setModeleChoisi('')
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
    setModeleChoisi(modele ? modele.id : '')
    appliquer(
      modele ? ajusterLargeursModele(cloner(modele.classeur)) : classeurVide(),
    )
    setNom(modele ? modele.nom : 'Classeur sans titre')
    setSel({ c: 1, l: 1 })
    setAncre({ c: 1, l: 1 })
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
    const bords = cotes(style)
    const sansTrait = feuille.quadrillage === false ? '1px solid transparent' : undefined
    const choixListe = c === sel.c && l === sel.l && !edition ? listeDe(feuille, c, l) : null
    return (
      <div
        key={ref}
        role="gridcell"
        aria-label={ref}
        data-ref={ref}
        className={`tableur-cellule${dansPlage ? ' selectionnee' : ''}${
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
      return { ...a, args: a.args.map((v, i) => (i === a.actif ? textePlage(choix) : v)) }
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
  const reglerPage = (page: NonNullable<Feuille['page']>) => majFeuille((f) => ({ ...f, page }), true)
  const apercuImpression = (selection: boolean) =>
    pageImpression(feuille, resultats, feuille.page ?? {}, LARGEUR_DEFAUT, new Set(lignesVisibles), selection ? plage : undefined)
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
  const [rubanReplie, setRubanReplie] = useState(false)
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
    nouveau: { libelle: 'Nouveau', icone: 'nouveau', clic: () => nouveau() },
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
      { nom: 'Nouveau', largeur: 292, largeurCompacte: 187, contenu: <div className="ruban-ligne">
        {Grand({ libelle: 'Nouveau classeur vide', icone: 'nouveau', aide: 'Commencer un classeur vide', clic: () => nouveau() })}
        <label className="ruban-choix">Modèles tout prêts
          <select aria-label="Nouveau classeur" value={modeleChoisi} onChange={(e) => e.target.value && nouveau(e.target.value === 'vide' ? undefined : e.target.value)}>
            <option value="" disabled>Choisir un modèle…</option><option value="vide">Classeur vide</option>
            {modeles().map((m) => <option key={m.id} value={m.id}>{m.nom}</option>)}
          </select></label></div> },
      { nom: 'Ouvrir', largeur: 212, largeurCompacte: 53, contenu: Pile([
        { libelle: 'Ouvrir un classeur enregistré', icone: 'ouvrir', aide: 'Retrouver un classeur déjà enregistré dans MarexGen', clic: () => void ouvrirListe() },
        { libelle: 'Ouvrir depuis le PC…', icone: 'pc', aide: 'Ouvrir un fichier Excel ou CSV de ton ordinateur, sur une copie', clic: () => void ouvrirPC() },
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
                clic={() => { fermer(); majFeuille((f) => appliquerBordure(f, plage, id, traitCouleur)) }} />)}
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
          <option value="pourcentage">Pourcentage</option><option value="date">Date</option><option value="texte">Texte</option>
        </select>
        <div className="ruban-ligne">
          {Petit({ libelle: 'F CFA', icone: 'nombre', aide: 'Afficher les montants en francs CFA', clic: () => styler({ format: 'montant' }), actif: st?.format === 'montant' })}
          <button type="button" className={`ruban-petit ruban-pourcentage${st?.format === 'pourcentage' ? ' actif' : ''}`} title="Afficher les nombres avec le signe %" aria-label="Pourcentage"
            aria-pressed={st?.format === 'pourcentage'} onClick={() => styler({ format: 'pourcentage' })}>%</button>
        </div></div> },
      { nom: 'Calcul', largeur: 253, largeurCompacte: 153, contenu: <div className="ruban-ligne">
        {Grand({ libelle: 'Somme automatique', icone: 'somme', aide: 'Additionner les nombres juste au-dessus de la case', clic: () => sommeAutomatique() })}
        <div className="ruban-pile">
          <span className="ruban-ligne ruban-tva-ligne">
            <button type="button" className="ruban-petit ruban-tva" title="Calculer la TVA sur le montant juste au-dessus" aria-label="TVA"
              onClick={() => majEdition({ pos: sel, texte: `=${refTexte(sel.c, Math.max(1, sel.l - 1))}*${String(tvaPct).replace('.', ',')}%` })}>TVA</button>
            <label className="ruban-taux" title="Taux de TVA en pourcentage">Taux <input type="number" aria-label="Taux de TVA en pourcentage" value={tvaPct} min={0} onChange={(e) => setTvaPct(Number(e.target.value) || 0)} /> %</label></span>
          {Petit({ libelle: 'Remise', icone: 'remise', aide: 'Enlever un pourcentage au montant juste au-dessus', clic: () => { const pct = window.prompt('Remise en pourcentage ?', '10'); if (pct !== null) majEdition({ pos: sel, texte: `=${refTexte(sel.c, Math.max(1, sel.l - 1))}*(1-${String(Number(pct.replace(',', '.')) || 0).replace('.', ',')}%)` }) } })}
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
      { nom: 'Mise à l’échelle', largeur: 226, largeurCompacte: 140, contenu: <label className="ruban-choix">Largeur du tableau
        <select aria-label="Ajuster à la page" value={page.ajuster ?? 'largeur'} onChange={(e) => reglerPage({ ...page, ajuster: e.target.value as 'largeur' })}>
          <option value="largeur">Toutes les colonnes sur une page</option><option value="page">Tout sur une seule page</option><option value="aucun">Taille réelle</option>
        </select></label> },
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
          <span className="tableur-erreur" role="alert">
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
              setModeleChoisi('')
              setMessage('Copie ouverte. L’original du PC n’a pas été touché.')
            }}
          >
            Ouvrir la copie
          </button>
          <button type="button" onClick={() => setAttentePC(null)}>Annuler</button>
        </div>
      )}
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
        onMouseUp={() => {
          selectionGlissee.current = false
          terminerRemplissage()
        }}
      >
        <div
          className="tableur-surface"
          style={{
            width: LARGEUR_ENTETE + positionsCol[nbColonnes]!,
            height: hauteur + positionsLigne[lignesVisibles.length]!,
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
                top: hauteur + positionsLigne[premiereLigne + i]!,
                width: LARGEUR_ENTETE,
                height: positionsLigne[premiereLigne + i + 1]! - positionsLigne[premiereLigne + i]!,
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
          <div
            className="tableur-poignee"
            title="Poignée de recopie : tirer pour recopier"
            style={{
              left: LARGEUR_ENTETE + positionsCol[sel.c]! - 5,
              top: hauteur + positionsLigne[(rangLigne.get(sel.l) ?? -1) + 1]! - 5,
            }}
            onMouseDown={(e) => {
              e.stopPropagation()
              remplissage.current = { ...sel }
            }}
          />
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

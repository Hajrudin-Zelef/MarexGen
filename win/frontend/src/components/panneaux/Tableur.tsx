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
  const [outilsOuverts, setOutilsOuverts] = useState(false)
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

  const nouveau = (idModele?: string) => {
    const modele = modeles().find((m) => m.id === idModele)
    appliquer(modele ? cloner(modele.classeur) : classeurVide())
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
          color: style?.couleur,
          background: style?.fond,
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
          <span className="tableur-erreur">{r.erreur}</span>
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

  const outils = (
    <div className="tableur-outils" role="toolbar" aria-label="Outils du tableur">
      <select
        aria-label="Nouveau classeur"
        value=""
        onChange={(e) => e.target.value && nouveau(e.target.value === 'vide' ? undefined : e.target.value)}
      >
        <option value="">Nouveau…</option>
        <option value="vide">Classeur vide</option>
        {modeles().map((m) => (
          <option key={m.id} value={m.id}>
            Modèle : {m.nom}
          </option>
        ))}
      </select>
      <button type="button" onClick={() => void ouvrirListe()}>Ouvrir</button>
      <button type="button" onClick={() => void ouvrirPC()}>Ouvrir depuis le PC…</button>
      <button type="button" disabled={occupe} onClick={() => void enregistrer('xlsx')}>
        <IconeFichier extension=".xlsx" taille={16} /> Enregistrer
      </button>
      <button type="button" disabled={occupe} onClick={() => void enregistrer('pdf')}>
        <IconeFichier extension=".pdf" taille={16} /> PDF
      </button>
      <button type="button" disabled={occupe} onClick={() => void enregistrer('csv')}>
        CSV
      </button>
      <span className="tableur-separateur" />
      <button type="button" onClick={annuler} title="Annuler (Ctrl+Z)">↩ Annuler</button>
      <button type="button" onClick={refaire} title="Refaire (Ctrl+Y)">↪ Refaire</button>
      <button
        type="button"
        aria-pressed={!!celluleSel?.style?.gras}
        onClick={() => styler({ gras: !celluleSel?.style?.gras })}
      >
        <strong>G</strong>
      </button>
      <button
        type="button"
        aria-pressed={!!celluleSel?.style?.italique}
        onClick={() => styler({ italique: !celluleSel?.style?.italique })}
      >
        <em>I</em>
      </button>
      <label>
        Texte{' '}
        <input
          type="color"
          aria-label="Couleur du texte"
          onChange={(e) => styler({ couleur: e.target.value })}
        />
      </label>
      <label>
        Fond{' '}
        <input
          type="color"
          aria-label="Couleur de fond"
          onChange={(e) => styler({ fond: e.target.value })}
        />
      </label>
      <button type="button" onClick={() => styler({ bordure: !celluleSel?.style?.bordure })}>
        Bordures
      </button>
      <select
        aria-label="Alignement"
        value={celluleSel?.style?.alignement ?? ''}
        onChange={(e) =>
          styler({ alignement: (e.target.value || undefined) as StyleCellule['alignement'] })
        }
      >
        <option value="">Alignement auto</option>
        <option value="gauche">Gauche</option>
        <option value="centre">Centre</option>
        <option value="droite">Droite</option>
      </select>
      <button
        type="button"
        onClick={() => styler({ retourLigne: !celluleSel?.style?.retourLigne })}
      >
        Retour ligne
      </button>
      <button
        type="button"
        onClick={() =>
          majFeuille((f) => {
            const ref = `${refTexte(plage.c1, plage.l1)}:${refTexte(plage.c2, plage.l2)}`
            f.fusions = (f.fusions ?? []).includes(ref)
              ? (f.fusions ?? []).filter((x) => x !== ref)
              : [...(f.fusions ?? []), ref]
            return f
          })
        }
      >
        Fusionner
      </button>
      <select
        aria-label="Format de cellule"
        value={celluleSel?.style?.format ?? 'general'}
        onChange={(e) =>
          styler({ format: e.target.value as StyleCellule['format'] })
        }
      >
        <option value="general">Format général</option>
        <option value="nombre">Nombre</option>
        <option value="montant">F CFA</option>
        <option value="pourcentage">Pourcentage</option>
        <option value="date">Date</option>
        <option value="texte">Texte</option>
      </select>
      <span className="tableur-separateur" />
      <button type="button" onClick={sommeAutomatique}>Σ Somme auto</button>
      <label>
        TVA{' '}
        <input
          type="number"
          aria-label="Taux de TVA en pourcentage"
          value={tvaPct}
          min={0}
          onChange={(e) => setTvaPct(Number(e.target.value) || 0)}
          className="tableur-petit-nombre"
        />
        %
      </label>
      <button
        type="button"
        onClick={() =>
          majEdition({ pos: sel, texte: `=${refTexte(sel.c, Math.max(1, sel.l - 1))}*${tvaPct}%` })
        }
      >
        TVA
      </button>
      <button
        type="button"
        onClick={() => {
          const pct = window.prompt('Remise en pourcentage ?', '10')
          if (pct !== null)
            majEdition({
              pos: sel,
              texte: `=${refTexte(sel.c, Math.max(1, sel.l - 1))}*(1-${Number(pct.replace(',', '.')) || 0}%)`,
            })
        }}
      >
        Remise
      </button>
      <span className="tableur-separateur" />
      <button type="button" onClick={() => transformerAxe('ligne', sel.l, 1)}>+ Ligne</button>
      <button type="button" onClick={() => transformerAxe('ligne', sel.l, -1)}>− Ligne</button>
      <button type="button" onClick={() => transformerAxe('colonne', sel.c, 1)}>+ Colonne</button>
      <button type="button" onClick={() => transformerAxe('colonne', sel.c, -1)}>− Colonne</button>
      <button type="button" onClick={() => deplacerAxe('ligne', -1)}>Ligne ↑</button>
      <button type="button" onClick={() => deplacerAxe('ligne', 1)}>Ligne ↓</button>
      <button type="button" onClick={() => deplacerAxe('colonne', -1)}>Colonne ←</button>
      <button type="button" onClick={() => deplacerAxe('colonne', 1)}>Colonne →</button>
      <button
        type="button"
        aria-pressed={!!feuille.figerLigne}
        onClick={() => majFeuille((f) => ({ ...f, figerLigne: !f.figerLigne }))}
      >
        Figer 1re ligne
      </button>
      <button
        type="button"
        aria-pressed={!!feuille.figerColonne}
        onClick={() => majFeuille((f) => ({ ...f, figerColonne: !f.figerColonne }))}
      >
        Figer 1re colonne
      </button>
      <button
        type="button"
        onClick={() => trier(true)}
      >
        Trier A→Z
      </button>
      <button
        type="button"
        onClick={() => trier(false)}
      >
        Trier Z→A
      </button>
      <button
        type="button"
        aria-pressed={!!feuille.filtre}
        onClick={() => majFeuille((f) => ({ ...f, filtre: !f.filtre }))}
      >
        Filtre
      </button>
      {feuille.filtre && (
        <input
          type="search"
          aria-label="Filtrer la colonne sélectionnée"
          placeholder="Filtrer…"
          value={filtreTexte}
          onChange={(e) => setFiltreTexte(e.target.value)}
        />
      )}
      <span className="tableur-separateur" />
      <input
        type="search"
        aria-label="Rechercher dans le classeur"
        placeholder="Rechercher…"
        value={recherche}
        onChange={(e) => setRecherche(e.target.value)}
      />
      <button
        type="button"
        onClick={() => {
          const trouves = chercher(classeur, recherche)
          if (!trouves.length) setMessage(`« ${recherche} » introuvable.`)
          else {
            const t = trouves[0]!
            const idx = classeur.feuilles.findIndex((f) => f.nom === t.feuille)
            if (idx >= 0) setClasseur({ ...classeur, feuilleActive: idx })
            const r = analyserRef(t.ref)
            if (r) {
              setSel({ c: r.col, l: r.ligne })
              setAncre({ c: r.col, l: r.ligne })
            }
            setMessage(`${trouves.length} résultat(s), premier : ${t.feuille}!${t.ref}.`)
          }
        }}
      >
        Chercher
      </button>
      <input
        aria-label="Remplacer par"
        placeholder="Remplacer par…"
        value={remplacement}
        onChange={(e) => setRemplacement(e.target.value)}
      />
      <button
        type="button"
        onClick={() => {
          if (!recherche) return
          appliquer(remplacerTout(classeur, recherche, remplacement))
          setMessage('Remplacement fait (annulable).')
        }}
      >
        Remplacer tout
      </button>
      <span className="tableur-separateur" />
      <button type="button" onClick={() => setDevisOuvert(true)}>
        Créer un devis depuis ces lignes
      </button>
      <select
        aria-label="Zoom"
        value={zoom}
        onChange={(e) => setZoom(Number(e.target.value))}
      >
        {[0.5, 0.75, 1, 1.25, 1.5, 2].map((z) => (
          <option key={z} value={z}>
            {Math.round(z * 100)} %
          </option>
        ))}
      </select>
      <button type="button" onClick={() => setPlein((p) => !p)}>
        {plein ? 'Réduire' : 'Pleine fenêtre'}
      </button>
    </div>
  )

  return (
    <div className={`tableur${plein ? ' plein' : ''}`}>
      <div className="tableur-barre">
        <input
          aria-label="Nom du classeur"
          value={nom}
          onChange={(e) => setNom(e.target.value)}
          className="tableur-nom"
        />
        <button
          type="button"
          className="tableur-outils-bouton"
          aria-expanded={outilsOuverts}
          onClick={() => setOutilsOuverts((o) => !o)}
        >
          Outils
        </button>
      </div>
      <div className={outilsOuverts ? 'tableur-outils-zone ouvert' : 'tableur-outils-zone'}>
        {outils}
      </div>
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
        <p className="documents-note tableur-message" role="status">
          {message}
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
          <span key={`${f.nom}-${i}`} className="tableur-feuille-onglet">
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
                aria-label={`Supprimer la feuille ${f.nom}`}
                onClick={() => {
                  if (!window.confirm(`Supprimer la feuille « ${f.nom} » ?`)) return
                  const copie = cloner(classeur)
                  copie.feuilles.splice(i, 1)
                  copie.feuilleActive = 0
                  appliquer(copie)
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
        <span className="tableur-sam">
          <input
            aria-label="Demander à SAM"
            placeholder="Demander à SAM : « crée un tableau de budget »…"
            value={demandeSam}
            onChange={(e) => setDemandeSam(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && demanderSam()}
          />
          <button type="button" onClick={demanderSam}>
            Demander à SAM
          </button>
        </span>
      </div>
    </div>
  )
}

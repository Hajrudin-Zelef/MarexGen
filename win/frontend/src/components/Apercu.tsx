// Lot 14j-1 : fenêtre d'aperçu dans le chat (image5) : nom, Copier,
// Télécharger, Fermer ; Échap et clic dehors ferment ; le focus revient où il
// était. HTML et SVG sont montrés comme du texte, jamais exécutés.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { colorerHtml, echapperHtml, ressembleReseau } from '../code-couleur'
import { app } from '../wails'
import type { ApercuFichier } from '../wails'
import { ActionsFichier } from './FichierCarte'
import LecteurMedia from './LecteurMedia'
import { estMedia } from '../media'
import { estExecutable, extensionDe, urlFichier, type Fichier } from '../pieces'

interface ApercuProps {
  fichier: Fichier
  images?: Fichier[]
  surFermer: () => void
  surOuvrirAvec: (f: Fichier) => void
  surAfficherDossier: (f: Fichier) => void
  vlcDispo?: boolean
  compact?: boolean
}

const LANGUES: Record<string, string> = {
  py: 'python', js: 'javascript', jsx: 'javascript', ts: 'typescript', tsx: 'typescript',
  json: 'json', md: 'markdown', markdown: 'markdown', css: 'css', xml: 'xml',
  go: 'go', rs: 'rust', c: 'c', h: 'c', cpp: 'cpp', hpp: 'cpp', java: 'java',
  kt: 'kotlin', rb: 'ruby', php: 'php', sh: 'bash', bash: 'bash', zsh: 'bash',
  yaml: 'yaml', yml: 'yaml', sql: 'sql', csv: 'plaintext', txt: 'plaintext',
  ps1: 'powershell', bat: 'dos', cmd: 'dos', vue: 'xml', html: 'xml', htm: 'xml', svg: 'xml',
}

function colorerLigne(ligne: string, langue: string | null): string {
  if (!langue) return echapperHtml(ligne)
  return colorerHtml(ligne, langue) ?? echapperHtml(ligne)
}

// Texte long : seules les lignes visibles sont montées (1 Mo sans ralentir).
// Coloration coupée au-delà de 200 Ko ; HTML et SVG restent du texte brut.
export function ApercuTexte({ texte, nom }: { texte: string; nom: string }) {
  const lignes = useMemo(() => texte.split(/\r\n|\r|\n/), [texte])
  const ext = extensionDe(nom)
  const htmlOuSvg = ext === 'html' || ext === 'htm' || ext === 'svg'
  const langueBrute = !htmlOuSvg && texte.length <= 200_000 ? (LANGUES[ext] ?? null) : null
  // Lot 16A : un .txt/.cfg qui ressemble à de la configuration réseau est
  // coloré avec la grammaire reseau ; sinon texte simple.
  const langue = langueBrute === 'plaintext' || langueBrute === null
    ? (!htmlOuSvg && texte.length <= 200_000 && ressembleReseau(texte) ? 'reseau' : langueBrute)
    : langueBrute
  const zone = useRef<HTMLDivElement>(null)
  const [debut, setDebut] = useState(0)
  const [hauteur, setHauteur] = useState(600)
  useLayoutEffect(() => {
    if (zone.current) setHauteur(zone.current.clientHeight || 600)
  }, [])
  const HAUTEUR_LIGNE = 20
  const visibles = Math.max(20, Math.ceil(hauteur / HAUTEUR_LIGNE) + 8)
  // Au-delà de 2 000 lignes, hauteur fixe : pas de retour à la ligne (sinon la
  // position du défilement sauterait), on défile en largeur.
  const virtuel = lignes.length > 2000
  const fin = virtuel ? Math.min(lignes.length, debut + visibles) : lignes.length
  const debutAffiche = virtuel ? debut : 0
  const decouper = (i: number, l: string) => {
    const html = langue ? colorerLigne(l, langue) : null
    return (
      <div className="apercu-ligne" key={i}>
        <span className="apercu-ligne-numero" aria-hidden="true">{i + 1}</span>
        {html !== null ? (
          <code className={`apercu-ligne-texte hljs${langue ? ` language-${langue}` : ''}`} dangerouslySetInnerHTML={{ __html: html || ' ' }} />
        ) : (
          <code className="apercu-ligne-texte">{l || ' '}</code>
        )}
      </div>
    )
  }
  return (
    <div
      className={virtuel ? 'apercu-texte long' : 'apercu-texte'}
      tabIndex={0}
      ref={zone}
      onScroll={(e) => {
        if (!virtuel) return
        const i = Math.floor(e.currentTarget.scrollTop / HAUTEUR_LIGNE) - 4
        setDebut(Math.max(0, Math.min(lignes.length - visibles, i)))
      }}
    >
      <div className="apercu-texte-interieur">
        {virtuel && debutAffiche > 0 && <div style={{ height: debutAffiche * HAUTEUR_LIGNE }} />}
        {lignes.slice(debutAffiche, fin).map((l, j) => decouper(debutAffiche + j, l))}
        {virtuel && fin < lignes.length && <div style={{ height: (lignes.length - fin) * HAUTEUR_LIGNE }} />}
      </div>
    </div>
  )
}

function BlocAction({ fichier, surOuvrirAvec, surAfficherDossier }: {
  fichier: Fichier
  surOuvrirAvec: (f: Fichier) => void
  surAfficherDossier: (f: Fichier) => void
}) {
  return (
    <div className="apercu-actions-bas">
      <ActionsFichier fichier={fichier} surOuvrirAvec={surOuvrirAvec} surAfficherDossier={surAfficherDossier} />
      {estExecutable(fichier.nom) && <span className="apercu-note-exec">Fichier exécutable : pas d’Ouvrir avec.</span>}
    </div>
  )
}

export default function Apercu({ fichier, images, surFermer, surOuvrirAvec, surAfficherDossier, vlcDispo = false, compact = false }: ApercuProps) {
  const [meta, setMeta] = useState<ApercuFichier | null>(null)
  const [index, setIndex] = useState(() => Math.max(0, (images ?? []).findIndex((i) => i === fichier || (i.id !== undefined && i.id === fichier.id))))
  const [avis, setAvis] = useState<string | null>(null)
  const [zoom, setZoom] = useState(1)
  const cadrePdf = useRef<HTMLIFrameElement>(null)
  const carte = useRef<HTMLDivElement>(null)
  const surFermerRef = useRef(surFermer)
  surFermerRef.current = surFermer
  const listeImages = images && images.length > 0 ? images : [fichier]
  const courant = listeImages[Math.min(index, listeImages.length - 1)] ?? fichier

  useEffect(() => {
    const precedent = document.activeElement as HTMLElement | null
    carte.current?.focus()
    const clavier = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        surFermerRef.current()
      } else if (e.key === 'Tab' && carte.current) {
        // le clavier reste dans l'aperçu tant qu'il est ouvert
        const cibles = carte.current.querySelectorAll<HTMLElement>('button, [tabindex="0"], iframe')
        const premier = cibles[0]
        const dernier = cibles[cibles.length - 1]
        const actif = document.activeElement
        if (!premier || !dernier) return
        if (!carte.current.contains(actif) || (!e.shiftKey && actif === dernier)) {
          e.preventDefault()
          premier.focus()
        } else if (e.shiftKey && (actif === premier || actif === carte.current)) {
          e.preventDefault()
          dernier.focus()
        }
      } else if (listeImages.length > 1 && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
        setIndex((i) => (e.key === 'ArrowLeft'
          ? (i - 1 + listeImages.length) % listeImages.length
          : (i + 1) % listeImages.length))
      }
    }
    document.addEventListener('keydown', clavier)
    return () => {
      document.removeEventListener('keydown', clavier)
      precedent?.focus?.()
    }
  }, [listeImages.length])

  useEffect(() => {
    let vivant = true
    setMeta(null)
    setZoom(1)
    setAvis(null)
    if (!courant.id && !courant.erreur) {
      setMeta({ nom: courant.nom, taille: courant.taille, type: 'autre' }) // dossier ou partage réseau
      return () => { vivant = false }
    }
    if (!courant.id) {
      setMeta({ nom: courant.nom, taille: courant.taille, type: 'introuvable', erreur: 'Fichier introuvable' })
      return () => { vivant = false }
    }
    Promise.resolve()
      .then(() => app.ApercuFichier(courant.id as string))
      .then((m) => {
        if (vivant) setMeta({ ...(m ?? { nom: courant.nom, taille: courant.taille, type: 'introuvable' }), nom: m?.nom || courant.nom })
      })
      .catch(() => {
      if (vivant) setMeta({ nom: courant.nom, taille: courant.taille, type: 'introuvable', erreur: 'Fichier introuvable' })
    })
    return () => { vivant = false }
  }, [courant.id, courant.erreur, courant.nom, courant.taille])

  const copier = () => {
    const texte = meta?.texte ?? ''
    navigator.clipboard?.writeText(texte)
      .then(() => setAvis('Copié'))
      .catch(() => setAvis('Copie impossible'))
  }
  const telecharger = () => {
    if (!courant.id) return
    Promise.resolve(app.TelechargerFichier(courant.id))
      .then((r) => {
        if (r?.erreur) setAvis(r.erreur)
        else if (r?.valeur) setAvis('Enregistré')
      })
      .catch(() => setAvis('Enregistrement impossible'))
  }

  const type = meta?.type ?? 'texte'
  const nomAffiche = meta?.nom || courant.nom
  const executable = meta?.executable ?? estExecutable(courant.nom)
  const fichierCourant: Fichier = { ...courant, nom: nomAffiche, executable }
  const media = estMedia(nomAffiche)

  return (
    <div
      className="apercu-overlay"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) surFermer()
      }}
    >
      <div
        className="apercu-carte"
        role="dialog"
        aria-modal="true"
        aria-label={`Aperçu ${nomAffiche}`}
        tabIndex={-1}
        ref={carte}
      >
        <div className="apercu-entete">
          <span className="apercu-nom">{nomAffiche}</span>
          <div className="apercu-boutons">
            {avis && <span className="apercu-avis" role="status">{avis}</span>}
            {meta?.type === 'texte' && !meta.tropGrand && <button type="button" onClick={copier}>Copier</button>}
            {courant.id && meta?.type !== 'introuvable' && <button type="button" onClick={telecharger}>Télécharger</button>}
            <button type="button" onClick={surFermer}>Fermer</button>
          </div>
        </div>
        <div className="apercu-corps">
          {!meta ? (
            <div className="apercu-chargement">Chargement de l’aperçu…</div>
          ) : meta.type === 'introuvable' || meta.erreur === 'Fichier introuvable' ? (
            <div className="apercu-carte-info grise">Fichier introuvable</div>
          ) : media && courant.id ? (
            <LecteurMedia
              key={courant.id}
              fichier={{ ...fichierCourant, id: courant.id }}
              vlcDispo={vlcDispo}
              compact={compact}
              dansApercu
              surOuvrirAvec={surOuvrirAvec}
              surAfficherDossier={surAfficherDossier}
            />
          ) : meta.tropGrand ? (
            <div className="apercu-carte-info">
              <strong>Trop grand pour l’aperçu</strong>
              <span>Limite : 6 Mo.</span>
              <BlocAction fichier={fichierCourant} surOuvrirAvec={surOuvrirAvec} surAfficherDossier={surAfficherDossier} />
            </div>
          ) : type === 'texte' ? (
            <>
              <ApercuTexte texte={meta.texte ?? ''} nom={nomAffiche} />
              <BlocAction fichier={fichierCourant} surOuvrirAvec={surOuvrirAvec} surAfficherDossier={surAfficherDossier} />
            </>
          ) : type === 'image' ? (
            <>
              <div className="apercu-image-zone">
                {courant.id && (
                  <img
                    className="apercu-image"
                    src={urlFichier(courant.id)}
                    alt={nomAffiche}
                    loading="lazy"
                    style={{ transform: `scale(${zoom})` }}
                  />
                )}
                {listeImages.length > 1 && (
                  <div className="apercu-image-nav">
                    <button type="button" aria-label="Image précédente" onClick={() => setIndex((i) => (i - 1 + listeImages.length) % listeImages.length)}>‹</button>
                    <span>{index + 1} / {listeImages.length}</span>
                    <button type="button" aria-label="Image suivante" onClick={() => setIndex((i) => (i + 1) % listeImages.length)}>›</button>
                  </div>
                )}
                <div className="apercu-zoom">
                  <button type="button" aria-label="Zoom arrière" onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.25).toFixed(2)))}>−</button>
                  <button type="button" aria-label="Zoom avant" onClick={() => setZoom((z) => Math.min(3, +(z + 0.25).toFixed(2)))}>+</button>
                </div>
              </div>
              <BlocAction fichier={{ ...fichierCourant, id: courant.id }} surOuvrirAvec={surOuvrirAvec} surAfficherDossier={surAfficherDossier} />
            </>
          ) : type === 'pdf' ? (
            <>
              {courant.id && (
                <iframe
                  ref={cadrePdf}
                  className="apercu-pdf"
                  src={urlFichier(courant.id)}
                  title={nomAffiche}
                />
              )}
              <div className="apercu-pdf-barre">
                <button
                  type="button"
                  onClick={() => {
                    cadrePdf.current?.contentWindow?.focus()
                    cadrePdf.current?.contentWindow?.print()
                  }}
                >
                  Imprimer
                </button>
                <span className="apercu-note-exec">
                  Zoom et pages : barre du lecteur PDF ci-dessus.
                </span>
              </div>
              <div className="apercu-pdf-repli apercu-carte-info">
                <BlocAction fichier={{ ...fichierCourant, id: courant.id }} surOuvrirAvec={surOuvrirAvec} surAfficherDossier={surAfficherDossier} />
              </div>
            </>
          ) : (
            <div className="apercu-carte-info">
              <strong>
                {courant.dossier ? 'Dossier joint : pas d’aperçu'
                  : courant.id ? 'Aperçu indisponible pour ce type de fichier'
                    : 'Pas d’aperçu pour un fichier du réseau'}
              </strong>
              <BlocAction fichier={{ ...fichierCourant, id: courant.id }} surOuvrirAvec={surOuvrirAvec} surAfficherDossier={surAfficherDossier} />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

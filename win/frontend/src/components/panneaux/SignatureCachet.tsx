// Lot 18-2 F : page Signature et cachet, deux volets, ouverte depuis
// Documents et depuis Réglages > Documents (menu de gauche inchangé).
// Signature : dessiner (souris, doigt, stylet, trait lissé) ou importer
// une photo/scan PNG/JPEG recadré, fond blanc rendu transparent au
// curseur, résultat vu avant d'enregistrer. Cachet : import seulement,
// couleur gardée. Une signature et un cachet au plus ; remplacer ou
// supprimer demande confirmation (Question, « Non » par défaut).
// L'image finale part en PNG à documents.py, qui la revérifie et la
// réécrit propre dans data/documents/signature-cachet/ — jamais dans
// le chat, jamais lue par SAM.
import { useCallback, useEffect, useRef, useState } from 'react'
import { app } from '../../wails'
import { analyserImage } from '../../tableurOutils'
import {
  bornerCadre,
  bornerLargeurMm,
  CADRE_PLEIN,
  cadrePixels,
  fondBlancTransparent,
  tailleReduite,
  type Cadre,
  type GenreSignature,
} from '../../signature'
import { Question } from './TableurPanneaux'
import './tableur.css'
import './signature.css'

interface EtatGenre {
  present: boolean
  abime: boolean
  largeur_mm: number
  largeur_px: number
  hauteur_px: number
  image: string
}

interface Etat {
  signature: EtatGenre
  cachet: EtatGenre
}

const LIBELLES: Record<GenreSignature, string> = {
  signature: 'Signature',
  cachet: 'Cachet',
}

interface PointTrait {
  x: number
  y: number
  p: number
}
interface Trait {
  couleur: string
  points: PointTrait[]
}

const COULEURS = [
  { nom: 'Bleu', valeur: '#1d3fae' },
  { nom: 'Noir', valeur: '#17181c' },
] as const

function dessinerTraits(toile: HTMLCanvasElement, traits: Trait[]) {
  const ctx = toile.getContext('2d')
  if (!ctx) return
  ctx.clearRect(0, 0, toile.width, toile.height)
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'
  for (const trait of traits) {
    const pts = trait.points
    if (pts.length === 0) continue
    ctx.strokeStyle = trait.couleur
    ctx.fillStyle = trait.couleur
    if (pts.length === 1) {
      const p = pts[0] as PointTrait
      ctx.beginPath()
      ctx.arc(p.x, p.y, 1.8 * p.p, 0, Math.PI * 2)
      ctx.fill()
      continue
    }
    // Trait lissé : courbes quadratiques par les milieux des segments,
    // épaisseur selon la pression du stylet quand elle existe.
    for (let i = 1; i < pts.length; i += 1) {
      const a = pts[i - 1] as PointTrait
      const b = pts[i] as PointTrait
      const avant = pts[i - 2] ?? a
      ctx.lineWidth = 3.4 * ((a.p + b.p) / 2)
      ctx.beginPath()
      ctx.moveTo((avant.x + a.x) / 2, (avant.y + a.y) / 2)
      ctx.quadraticCurveTo(a.x, a.y, (a.x + b.x) / 2, (a.y + b.y) / 2)
      ctx.stroke()
    }
    const dernier = pts[pts.length - 1] as PointTrait
    const avantDernier = pts[pts.length - 2] as PointTrait
    ctx.lineWidth = 3.4 * dernier.p
    ctx.beginPath()
    ctx.moveTo((avantDernier.x + dernier.x) / 2, (avantDernier.y + dernier.y) / 2)
    ctx.lineTo(dernier.x, dernier.y)
    ctx.stroke()
  }
}

/** PNG du dessin, rogné au trait (petite marge), fond transparent. */
function pngDuDessin(toile: HTMLCanvasElement): string | null {
  const ctx = toile.getContext('2d')
  if (!ctx) return null
  const { width, height } = toile
  const pixels = ctx.getImageData(0, 0, width, height).data
  let x1 = width
  let y1 = height
  let x2 = -1
  let y2 = -1
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      if ((pixels[(y * width + x) * 4 + 3] as number) > 10) {
        if (x < x1) x1 = x
        if (y < y1) y1 = y
        if (x > x2) x2 = x
        if (y > y2) y2 = y
      }
    }
  }
  if (x2 < 0) return null
  const marge = 12
  x1 = Math.max(0, x1 - marge)
  y1 = Math.max(0, y1 - marge)
  x2 = Math.min(width - 1, x2 + marge)
  y2 = Math.min(height - 1, y2 + marge)
  const sortie = document.createElement('canvas')
  sortie.width = x2 - x1 + 1
  sortie.height = y2 - y1 + 1
  sortie.getContext('2d')?.drawImage(
    toile, x1, y1, sortie.width, sortie.height, 0, 0, sortie.width, sortie.height,
  )
  return sortie.toDataURL('image/png')
}

function ZoneDessin({
  surEnregistrer,
  occupe,
}: {
  surEnregistrer: (image: string) => Promise<boolean>
  occupe: boolean
}) {
  const toileRef = useRef<HTMLCanvasElement>(null)
  const [traits, setTraits] = useState<Trait[]>([])
  const [couleur, setCouleur] = useState<string>(COULEURS[0].valeur)
  const enCours = useRef<Trait | null>(null)

  useEffect(() => {
    if (toileRef.current) dessinerTraits(toileRef.current, traits)
  }, [traits])

  const position = (e: React.PointerEvent): PointTrait => {
    const toile = toileRef.current as HTMLCanvasElement
    const rect = toile.getBoundingClientRect()
    return {
      x: ((e.clientX - rect.left) / rect.width) * toile.width,
      y: ((e.clientY - rect.top) / rect.height) * toile.height,
      // Stylet : vraie pression ; souris/doigt : trait régulier.
      p: e.pointerType === 'pen' && e.pressure > 0
        ? 0.5 + e.pressure
        : 1,
    }
  }

  return (
    <div className="signature-zone">
      <p className="signature-aide">
        Dessine dans le cadre, à la souris, au doigt ou au stylet.
      </p>
      <canvas
        ref={toileRef}
        className="signature-toile"
        width={880}
        height={280}
        aria-label="Cadre pour dessiner ta signature"
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture?.(e.pointerId)
          const trait: Trait = { couleur, points: [position(e)] }
          enCours.current = trait
          setTraits((t) => [...t, trait])
        }}
        onPointerMove={(e) => {
          if (!enCours.current) return
          const point = position(e)
          const dernier = enCours.current.points[enCours.current.points.length - 1]
          if (dernier && Math.hypot(point.x - dernier.x, point.y - dernier.y) < 1.5) return
          // Valeur prise maintenant : lever le stylet vide enCours avant que
          // l'écran ne soit redessiné.
          const trait: Trait = { ...enCours.current, points: [...enCours.current.points, point] }
          enCours.current = trait
          setTraits((t) => [...t.slice(0, -1), trait])
        }}
        onPointerUp={() => {
          enCours.current = null
        }}
        onPointerCancel={() => {
          enCours.current = null
        }}
      />
      <div className="signature-actions">
        <span className="signature-couleurs" role="radiogroup" aria-label="Couleur du trait">
          {COULEURS.map((c) => (
            <button
              key={c.valeur}
              type="button"
              role="radio"
              aria-checked={couleur === c.valeur}
              className={`signature-bouton${couleur === c.valeur ? ' actif' : ''}`}
              onClick={() => setCouleur(c.valeur)}
            >
              <span
                className="signature-pastille"
                style={{ background: c.valeur }}
                aria-hidden="true"
              />
              {c.nom}
            </button>
          ))}
        </span>
        <button
          type="button"
          className="signature-bouton"
          disabled={traits.length === 0}
          onClick={() => setTraits((t) => t.slice(0, -1))}
        >
          Annuler le dernier trait
        </button>
        <button
          type="button"
          className="signature-bouton"
          disabled={traits.length === 0}
          onClick={() => setTraits([])}
        >
          Effacer
        </button>
        <button
          type="button"
          className="signature-bouton principal"
          disabled={occupe || traits.length === 0}
          onClick={async () => {
            const toile = toileRef.current
            const image = toile ? pngDuDessin(toile) : null
            if (image && (await surEnregistrer(image))) setTraits([])
          }}
        >
          Enregistrer le dessin
        </button>
      </div>
    </div>
  )
}

function ZoneImport({
  genre,
  surEnregistrer,
  occupe,
}: {
  genre: GenreSignature
  surEnregistrer: (image: string) => Promise<boolean>
  occupe: boolean
}) {
  const fichierRef = useRef<HTMLInputElement>(null)
  const apercuRef = useRef<HTMLCanvasElement>(null)
  const imageRef = useRef<HTMLImageElement | null>(null)
  const urlRef = useRef('')
  const [nomFichier, setNomFichier] = useState('')
  const [cadre, setCadre] = useState<Cadre>(CADRE_PLEIN)
  const [force, setForce] = useState(60)
  const [pret, setPret] = useState(false)
  const [sourceImport, setSourceImport] = useState('')
  const [erreur, setErreur] = useState('')
  const glisser = useRef<{ mode: 'deplacer' | 'taille'; x: number; y: number; cadre: Cadre } | null>(null)

  const rendre = useCallback((): HTMLCanvasElement | null => {
    const img = imageRef.current
    if (!img) return null
    // Taille une fois la photo redressée (orientation de l'appareil),
    // pas celle écrite dans le fichier — comme l'insertion Tableur.
    const rect = cadrePixels(cadre, img.naturalWidth, img.naturalHeight)
    const taille = tailleReduite(rect.largeur, rect.hauteur, 1200)
    const toile = document.createElement('canvas')
    toile.width = taille.largeur
    toile.height = taille.hauteur
    const ctx = toile.getContext('2d')
    if (!ctx) return null
    ctx.drawImage(
      img, rect.x, rect.y, rect.largeur, rect.hauteur,
      0, 0, taille.largeur, taille.hauteur,
    )
    const donnees = ctx.getImageData(0, 0, taille.largeur, taille.hauteur)
    fondBlancTransparent(donnees.data, force)
    ctx.putImageData(donnees, 0, 0)
    return toile
  }, [cadre, force])

  // Aperçu du résultat avant d'enregistrer (recadrage + transparence).
  useEffect(() => {
    if (!pret) return
    const toile = rendre()
    const apercu = apercuRef.current
    if (!toile || !apercu) return
    apercu.width = toile.width
    apercu.height = toile.height
    apercu.getContext('2d')?.drawImage(toile, 0, 0)
  }, [pret, rendre])

  const choisir = async (fichier: File) => {
    setErreur('')
    if (fichier.size > 5 * 1024 * 1024) {
      setErreur('Image trop grande : 5 Mo au plus.')
      return
    }
    const octets = new Uint8Array(await fichier.arrayBuffer())
    if (!analyserImage(octets)) {
      setErreur(
        'Image refusée : PNG ou JPEG seulement (pas de SVG ni d’adresse web), ' +
          'et le contenu doit être une vraie image.',
      )
      return
    }
    const url = URL.createObjectURL(fichier)
    try {
      const img = new Image()
      await new Promise<void>((ok, ko) => {
        img.onload = () => ok()
        img.onerror = () => ko(new Error('image'))
        img.src = url
      })
      if (urlRef.current) URL.revokeObjectURL(urlRef.current)
      urlRef.current = url
      imageRef.current = img
      setSourceImport(url)
      setNomFichier(fichier.name)
      setCadre(CADRE_PLEIN)
      setPret(true)
    } catch {
      URL.revokeObjectURL(url)
      setErreur('Image illisible : le fichier est abîmé.')
    }
  }

  const surCadre = (e: React.PointerEvent, mode: 'deplacer' | 'taille') => {
    e.preventDefault()
    e.stopPropagation()
    ;(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId)
    glisser.current = { mode, x: e.clientX, y: e.clientY, cadre }
  }
  const bougerCadre = (e: React.PointerEvent) => {
    const debut = glisser.current
    const zone = (e.currentTarget as HTMLElement).closest('.signature-import-image')
    if (!debut || !zone) return
    const rect = zone.getBoundingClientRect()
    const dx = (e.clientX - debut.x) / rect.width
    const dy = (e.clientY - debut.y) / rect.height
    setCadre(bornerCadre(
      debut.mode === 'deplacer'
        ? { ...debut.cadre, x: debut.cadre.x + dx, y: debut.cadre.y + dy }
        : {
            ...debut.cadre,
            largeur: debut.cadre.largeur + dx,
            hauteur: debut.cadre.hauteur + dy,
          },
    ))
  }

  return (
    <div className="signature-zone">
      <p className="signature-aide">
        {genre === 'signature'
          ? 'Ou importe une photo ou un scan de ta signature (PNG ou JPEG).'
          : 'Importe une photo ou un scan du cachet (PNG ou JPEG). Sa couleur est gardée.'}
      </p>
      <input
        ref={fichierRef}
        type="file"
        accept=".png,.jpg,.jpeg,image/png,image/jpeg"
        hidden
        aria-label={`Choisir l’image ${genre === 'signature' ? 'de la signature' : 'du cachet'}`}
        onChange={(e) => {
          const f = e.target.files?.[0]
          e.target.value = ''
          if (f) void choisir(f)
        }}
      />
      <div className="signature-actions">
        <button
          type="button"
          className="signature-bouton"
          disabled={occupe}
          onClick={() => fichierRef.current?.click()}
        >
          Choisir une image…
        </button>
        {nomFichier && <span className="signature-note">{nomFichier}</span>}
      </div>
      {erreur && (
        <p className="signature-erreur" role="alert">
          {erreur}
        </p>
      )}
      {pret && sourceImport && (
        <>
          <p className="signature-aide">
            Recadre : glisse le cadre, tire son coin en bas à droite.
            Au clavier, flèches pour déplacer, Maj + flèches pour la taille.
          </p>
          <div className="signature-import-image">
            <img src={sourceImport} alt="" draggable={false} />
            <div
              className="signature-cadre"
              role="slider"
              tabIndex={0}
              aria-label="Cadre de recadrage"
              aria-valuetext={`gauche ${Math.round(cadre.x * 100)} %, haut ${Math.round(cadre.y * 100)} %, largeur ${Math.round(cadre.largeur * 100)} %, hauteur ${Math.round(cadre.hauteur * 100)} %`}
              style={{
                left: `${cadre.x * 100}%`,
                top: `${cadre.y * 100}%`,
                width: `${cadre.largeur * 100}%`,
                height: `${cadre.hauteur * 100}%`,
              }}
              onPointerDown={(e) => surCadre(e, 'deplacer')}
              onPointerMove={bougerCadre}
              onPointerUp={() => {
                glisser.current = null
              }}
              onKeyDown={(e) => {
                const pas = 0.02
                const dep: Record<string, Partial<Cadre>> = {
                  ArrowLeft: e.shiftKey ? { largeur: cadre.largeur - pas } : { x: cadre.x - pas },
                  ArrowRight: e.shiftKey ? { largeur: cadre.largeur + pas } : { x: cadre.x + pas },
                  ArrowUp: e.shiftKey ? { hauteur: cadre.hauteur - pas } : { y: cadre.y - pas },
                  ArrowDown: e.shiftKey ? { hauteur: cadre.hauteur + pas } : { y: cadre.y + pas },
                }
                const changement = dep[e.key]
                if (changement) {
                  e.preventDefault()
                  setCadre(bornerCadre({ ...cadre, ...changement }))
                }
              }}
            >
              <span
                className="signature-cadre-coin"
                aria-hidden="true"
                onPointerDown={(e) => surCadre(e, 'taille')}
                onPointerMove={bougerCadre}
                onPointerUp={() => {
                  glisser.current = null
                }}
              />
            </div>
          </div>
          <label className="signature-curseur">
            Fond blanc transparent
            <input
              type="range"
              min={0}
              max={100}
              value={force}
              aria-label="Fond blanc transparent"
              onChange={(e) => setForce(Number(e.target.value))}
            />
            <span>{force} %</span>
          </label>
          <p className="signature-aide">Résultat, avant d’enregistrer :</p>
          <div className="signature-apercu">
            <canvas ref={apercuRef} aria-label="Aperçu du résultat" />
          </div>
          <div className="signature-actions">
            <button
              type="button"
              className="signature-bouton"
              onClick={() => setCadre(CADRE_PLEIN)}
            >
              Tout garder
            </button>
            <button
              type="button"
              className="signature-bouton principal"
              disabled={occupe}
              onClick={async () => {
                const toile = rendre()
                if (!toile) return
                // Réécriture en PNG propre : aucune donnée cachée
                // (lieu, appareil) ne survit à la toile.
                if (await surEnregistrer(toile.toDataURL('image/png'))) {
                  setPret(false)
                  setNomFichier('')
                  imageRef.current = null
                  setSourceImport('')
                  if (urlRef.current) URL.revokeObjectURL(urlRef.current)
                  urlRef.current = ''
                }
              }}
            >
              Enregistrer l’import
            </button>
          </div>
        </>
      )}
    </div>
  )
}

export default function SignatureCachet() {
  const [etat, setEtat] = useState<Etat | null>(null)
  const [largeurs, setLargeurs] = useState<Record<GenreSignature, number>>({
    signature: 45,
    cachet: 50,
  })
  const [message, setMessage] = useState('')
  const [occupe, setOccupe] = useState(false)
  const [question, setQuestion] = useState<{
    titre: string
    texte: string
    oui: string
    repondre: (r: string | null) => void
  } | null>(null)

  const appliquer = useCallback((r: any) => {
    if (r?.signature && r?.cachet) {
      setEtat(r as Etat)
      setLargeurs({
        signature: r.signature.largeur_mm,
        cachet: r.cachet.largeur_mm,
      })
    }
  }, [])

  useEffect(() => {
    let vivant = true
    void app.DocumentsOutil('signature-cachet-lire', {}).then((r) => {
      if (!vivant) return
      if (r.erreur) setMessage(r.erreur)
      else appliquer(r)
    })
    return () => {
      vivant = false
    }
  }, [appliquer])

  const demander = (titre: string, texte: string, oui: string) =>
    new Promise<string | null>((repondre) =>
      setQuestion({ titre, texte, oui, repondre }),
    )

  const enregistrer = async (
    genre: GenreSignature,
    image: string,
  ): Promise<boolean> => {
    const present = Boolean(etat?.[genre].present)
    if (present) {
      const reponse = await demander(
        `Remplacer ${genre === 'signature' ? 'la signature' : 'le cachet'} ?`,
        `Une ${genre === 'signature' ? 'signature' : 'image de cachet'} est déjà ` +
          'enregistrée. La remplacer par celle-ci ? L’ancienne sera perdue.',
        'Remplacer',
      )
      if (reponse !== 'oui') return false
    }
    setOccupe(true)
    const r = await app.DocumentsOutil('signature-cachet-enregistrer', {
      genre,
      image,
      largeur_mm: bornerLargeurMm(largeurs[genre], genre === 'signature' ? 45 : 50),
      confirme_remplacer: present,
    })
    setOccupe(false)
    if (r.erreur) {
      setMessage(r.erreur)
      return false
    }
    appliquer(r)
    setMessage(
      `${LIBELLES[genre]} enregistré${genre === 'signature' ? 'e' : ''}. ` +
        'Il ne sera posé que si tu coches la case avant de générer.',
    )
    return true
  }

  const supprimer = async (genre: GenreSignature) => {
    const reponse = await demander(
      `Supprimer ${genre === 'signature' ? 'la signature' : 'le cachet'} ?`,
      'L’image enregistrée sera supprimée de cet ordinateur. ' +
        'Les documents déjà créés ne changent pas.',
      'Supprimer',
    )
    if (reponse !== 'oui') return
    setOccupe(true)
    const r = await app.DocumentsOutil('signature-cachet-supprimer', {
      genre,
      confirme: true,
    })
    setOccupe(false)
    if (r.erreur) setMessage(r.erreur)
    else {
      appliquer(r)
      setMessage(`${LIBELLES[genre]} supprimé${genre === 'signature' ? 'e' : ''}.`)
    }
  }

  const enregistrerLargeur = async (genre: GenreSignature, valeur: number) => {
    const largeur = bornerLargeurMm(valeur, genre === 'signature' ? 45 : 50)
    setLargeurs((l) => ({ ...l, [genre]: largeur }))
    if (!etat?.[genre].present) return
    const r = await app.DocumentsOutil('signature-cachet-largeur', {
      genre,
      largeur_mm: largeur,
    })
    if (r.erreur) setMessage(r.erreur)
    else appliquer(r)
  }

  const volet = (genre: GenreSignature) => {
    const info = etat?.[genre]
    return (
      <section className="signature-volet" aria-label={LIBELLES[genre]}>
        <h4>{LIBELLES[genre]}</h4>
        {info?.present ? (
          <>
            <div className="signature-apercu">
              <img
                src={info.image}
                alt={`${LIBELLES[genre]} enregistré${genre === 'signature' ? 'e' : ''}`}
                style={{ width: `${largeurs[genre] * 4}px` }}
              />
            </div>
            <p className="signature-note">
              Enregistré{genre === 'signature' ? 'e' : ''} sur cet ordinateur.
            </p>
          </>
        ) : (
          <p className="signature-note">
            {info?.abime
              ? 'Le fichier enregistré est abîmé : enregistre une nouvelle image.'
              : `Aucun${genre === 'signature' ? 'e signature' : ' cachet'} pour le moment.`}
          </p>
        )}
        <label className="signature-largeur">
          Largeur sur le document
          <input
            type="number"
            min={20}
            max={90}
            step={1}
            value={largeurs[genre]}
            aria-label={`Largeur ${genre === 'signature' ? 'de la signature' : 'du cachet'} en millimètres`}
            onChange={(e) =>
              setLargeurs((l) => ({ ...l, [genre]: Number(e.target.value) }))
            }
            onBlur={(e) => void enregistrerLargeur(genre, Number(e.target.value))}
          />
          mm (20 à 90)
        </label>
        {genre === 'signature' && (
          <ZoneDessin
            occupe={occupe}
            surEnregistrer={(image) => enregistrer('signature', image)}
          />
        )}
        <ZoneImport
          genre={genre}
          occupe={occupe}
          surEnregistrer={(image) => enregistrer(genre, image)}
        />
        {info?.present && (
          <div className="signature-actions">
            <button
              type="button"
              className="signature-bouton danger"
              disabled={occupe}
              onClick={() => void supprimer(genre)}
            >
              Supprimer {genre === 'signature' ? 'la signature' : 'le cachet'}
            </button>
          </div>
        )}
      </section>
    )
  }

  return (
    <div className="signature-page">
      <h3>Signature et cachet</h3>
      <p className="signature-aide">
        C’est une image de ta signature, pas une signature électronique
        certifiée. Elle n’est posée sur un document que si tu coches la
        case avant de générer ; SAM ne lit, n’envoie et ne modifie jamais
        ces images.
      </p>
      {message && (
        <p className="signature-note" role="status">
          {message}
        </p>
      )}
      {!etat ? (
        <p className="signature-note">Chargement…</p>
      ) : (
        <div className="signature-volets">
          {volet('signature')}
          {volet('cachet')}
        </div>
      )}
      {question && (
        <Question
          titre={question.titre}
          texte={question.texte}
          oui={question.oui}
          non="Non, garder"
          danger
          surReponse={(r) => {
            setQuestion(null)
            question.repondre(r)
          }}
        />
      )}
    </div>
  )
}

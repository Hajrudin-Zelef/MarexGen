// Lot 14j-1 : pièces jointes (barre de saisie et messages). Images affichées
// par /fichier/<id> en chargement différé, avec taille réservée ; cartes pour
// les autres fichiers ; bouton « Ouvrir avec » (jamais pour un exécutable :
// « Afficher dans le dossier »).
import { useState } from 'react'
import { estExecutable, estImage, typeFichier, urlFichier, type Fichier } from '../pieces'

export function formaterTaille(n: number): string {
  if (n < 1024) return `${n} o`
  if (n < 1048576) return `${Math.round(n / 1024)} Ko`
  return `${(n / 1048576).toFixed(1)} Mo`
}

interface ActionsProps {
  fichier: Fichier
  surOuvrirAvec?: (f: Fichier) => void
  surAfficherDossier?: (f: Fichier) => void
}

export function ActionsFichier({ fichier, surOuvrirAvec, surAfficherDossier }: ActionsProps) {
  if (!fichier.id) return null
  if (estExecutable(fichier.nom)) {
    return (
      <button
        type="button"
        className="fichier-action"
        onClick={(e) => {
          e.stopPropagation()
          surAfficherDossier?.(fichier)
        }}
      >
        Afficher dans le dossier
      </button>
    )
  }
  return (
    <button
      type="button"
      className="fichier-action"
      onClick={(e) => {
        e.stopPropagation()
        surOuvrirAvec?.(fichier)
      }}
    >
      Ouvrir avec
    </button>
  )
}

function detail(f: Fichier): string {
  if (f.erreur) return 'Fichier introuvable'
  return f.dossier ? 'Dossier' : formaterTaille(f.taille)
}

function icone(f: Fichier): string {
  return f.dossier ? 'DOSSIER' : typeFichier(f.nom)
}

function ImageFichier({ fichier, alt, className }: { fichier: Fichier; alt: string; className: string }) {
  const [echec, setEchec] = useState(false)
  const [chargee, setChargee] = useState(false)
  if (!fichier.id || fichier.erreur || echec) {
    const absent = echec ? 'Aperçu indisponible' : fichier.erreur ? 'Fichier introuvable' : fichier.nom
    return <span className="fichier-introuvable">{absent}</span>
  }
  return (
    <img
      data-chargee={chargee || undefined}
      onLoad={() => setChargee(true)}
      className={className}
      src={urlFichier(fichier.id)}
      alt={alt}
      loading="lazy"
      draggable={false}
      onError={() => setEchec(true)}
    />
  )
}

interface PieceProps extends ActionsProps {
  fichier: Fichier
  variante: 'barre' | 'message'
  surRetirer?: () => void
  surApercu?: (f: Fichier, images?: Fichier[]) => void
}

export function PieceFichier({ fichier, variante, surRetirer, surApercu, surOuvrirAvec, surAfficherDossier }: PieceProps) {
  const image = !fichier.dossier && estImage(fichier.nom)
  if (variante === 'barre') {
    if (image) {
      return (
        <div className="piece piece-image">
          <button
            type="button"
            className="piece-vignette"
            aria-label={`Aperçu ${fichier.nom}`}
            title={`${fichier.nom} · ${detail(fichier)}`}
            onClick={() => surApercu?.(fichier)}
          >
            <ImageFichier fichier={fichier} alt={fichier.nom} className="piece-vignette-img" />
          </button>
          {surRetirer && (
            <button type="button" className="piece-croix" aria-label={`Retirer ${fichier.nom}`} onClick={surRetirer}>
              ✕
            </button>
          )}
          <span className="piece-sr">{fichier.nom} · {detail(fichier)}</span>
          <div className="piece-actions">
            <ActionsFichier fichier={fichier} surOuvrirAvec={surOuvrirAvec} surAfficherDossier={surAfficherDossier} />
          </div>
        </div>
      )
    }
    return (
      <div className="piece piece-carte">
        <button
          type="button"
          className="piece-carte-bouton"
          aria-label={`Aperçu ${fichier.nom}`}
          title={`${fichier.nom} · ${detail(fichier)}`}
          onClick={() => surApercu?.(fichier)}
        >
          <span className="piece-icone">{icone(fichier)}</span>
          <span className="piece-nom">{fichier.nom}</span>
          <span className="piece-sr">{fichier.nom} · {detail(fichier)}</span>
        </button>
        {surRetirer && (
          <button type="button" className="piece-croix" aria-label={`Retirer ${fichier.nom}`} onClick={surRetirer}>
            ✕
          </button>
        )}
        <div className="piece-actions">
          <ActionsFichier fichier={fichier} surOuvrirAvec={surOuvrirAvec} surAfficherDossier={surAfficherDossier} />
        </div>
      </div>
    )
  }
  if (image) {
    return (
      <div className="image-message-piece">
        <button
          type="button"
          className="image-message-bouton"
          aria-label={`Aperçu ${fichier.nom}`}
          onClick={() => surApercu?.(fichier)}
        >
          <ImageFichier fichier={fichier} alt={fichier.nom} className="image-message" />
        </button>
        <ActionsFichier fichier={fichier} surOuvrirAvec={surOuvrirAvec} surAfficherDossier={surAfficherDossier} />
      </div>
    )
  }
  return (
    <div className={fichier.erreur ? 'fichier-message grise' : 'fichier-message'}>
      <button
        type="button"
        className="fichier-message-bouton"
        aria-label={`Aperçu ${fichier.nom}`}
        title={`${fichier.nom} · ${detail(fichier)}`}
        onClick={() => surApercu?.(fichier)}
      >
        <span className="piece-icone">{icone(fichier)}</span>
        <span className="fichier-message-corps">
          <span className="piece-nom">{fichier.nom}</span>
          {(fichier.taille > 0 || fichier.dossier || fichier.erreur) && <span className="piece-taille">{detail(fichier)}</span>}
        </span>
      </button>
      <ActionsFichier fichier={fichier} surOuvrirAvec={surOuvrirAvec} surAfficherDossier={surAfficherDossier} />
    </div>
  )
}

// Plusieurs images : côte à côte, même hauteur, passage à la ligne, +N au-delà de 6.
export function ImagesMessage({
  images,
  surApercu,
  surOuvrirAvec,
  surAfficherDossier,
}: {
  images: Fichier[]
  surApercu?: (f: Fichier, liste?: Fichier[]) => void
  surOuvrirAvec?: (f: Fichier) => void
  surAfficherDossier?: (f: Fichier) => void
}) {
  if (images.length === 1) {
    const seule = images[0] as Fichier
    return (
      <div className="images-message unique">
        <PieceFichier
          fichier={seule}
          variante="message"
          surApercu={(f) => surApercu?.(f, images)}
          surOuvrirAvec={surOuvrirAvec}
          surAfficherDossier={surAfficherDossier}
        />
      </div>
    )
  }
  const visibles = images.slice(0, 6)
  const reste = images.length - visibles.length
  return (
    <div className="images-message plusieurs">
      {visibles.map((f, i) => (
        <PieceFichier
          key={`${f.id ?? f.chemin ?? f.nom}-${i}`}
          fichier={f}
          variante="message"
          surApercu={(x) => surApercu?.(x, images)}
          surOuvrirAvec={surOuvrirAvec}
          surAfficherDossier={surAfficherDossier}
        />
      ))}
      {reste > 0 && (
        <button
          type="button"
          className="images-plus"
          aria-label={`Voir ${reste} autres images`}
          onClick={() => surApercu?.(images[6] as Fichier, images)}
        >
          +{reste}
        </button>
      )}
    </div>
  )
}

// Lot 18-1 : carte « document » produite par SAM (devis, fiche
// d'intervention, rapport, compte rendu, visite). Boutons Lire (vrai PDF
// dans l'aperçu), Word, PDF et Ouvrir le dossier. Aucun envoi.
import { carteDocumentDe, type Fichier } from '../pieces'

interface CarteDocumentProps {
  source: string
  enAttente?: boolean
  fichiersConnus?: Record<string, Fichier>
  surApercuFichier?: (f: Fichier, images?: Fichier[]) => void
  surOuvrirAvec?: (f: Fichier) => void
  surAfficherDossier?: (f: Fichier) => void
}

export default function CarteDocument({
  source,
  enAttente = false,
  fichiersConnus,
  surApercuFichier,
  surOuvrirAvec,
  surAfficherDossier,
}: CarteDocumentProps) {
  const carte = carteDocumentDe(source)
  if (!carte) return null
  const pdf = carte.pdf ? fichiersConnus?.[carte.pdf] : undefined
  const word = carte.word ? fichiersConnus?.[carte.word] : undefined
  if (enAttente || (!pdf && !word)) {
    return (
      <div className="carte-fichier-en-attente" role="status">
        Document en attente · <span>{carte.titre}</span>
      </div>
    )
  }
  const fichierPdf: Fichier | undefined = pdf
    ? { ...pdf, chemin: carte.pdf }
    : undefined
  const fichierWord: Fichier | undefined = word
    ? { ...word, chemin: carte.word }
    : undefined
  return (
    <div className="carte-document">
      <div className="carte-document-titre">
        <span className="piece-icone">DOC</span>
        <span className="piece-nom">{carte.titre}</span>
      </div>
      <div className="carte-document-actions">
        {fichierPdf?.id && (
          <button
            type="button"
            className="fichier-action"
            onClick={() => surApercuFichier?.(fichierPdf)}
          >
            Lire
          </button>
        )}
        {fichierWord?.id && (
          <button
            type="button"
            className="fichier-action"
            onClick={() => surOuvrirAvec?.(fichierWord)}
          >
            Word
          </button>
        )}
        {fichierPdf?.id && (
          <button
            type="button"
            className="fichier-action"
            onClick={() => surOuvrirAvec?.(fichierPdf)}
          >
            PDF
          </button>
        )}
        {(fichierPdf?.id || fichierWord?.id) && (
          <button
            type="button"
            className="fichier-action"
            onClick={() =>
              surAfficherDossier?.((fichierPdf?.id ? fichierPdf : fichierWord) as Fichier)
            }
          >
            Ouvrir le dossier
          </button>
        )}
      </div>
    </div>
  )
}

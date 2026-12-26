// Lot 18-1 : carte « document » produite par SAM (devis, fiche
// d'intervention, rapport, compte rendu, visite). Boutons Lire (vrai PDF
// dans l'aperçu), Word, PDF et Ouvrir le dossier. Aucun envoi.
import { carteDocumentDe, type Fichier } from '../pieces'
import IconeFichier, { IconeOeil } from './IconeFichier'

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
  const excel = carte.excel ? fichiersConnus?.[carte.excel] : undefined
  if (enAttente || (!pdf && !word && !excel)) {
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
  const fichierExcel: Fichier | undefined = excel
    ? { ...excel, chemin: carte.excel }
    : undefined
  const extensionPrincipale = fichierPdf?.id
    ? '.pdf'
    : fichierWord?.id
      ? '.docx'
      : '.xlsx'
  return (
    <div className="carte-document">
      <div className="carte-document-titre">
        <IconeFichier extension={extensionPrincipale} taille={22} />
        <span className="piece-nom">{carte.titre}</span>
      </div>
      <div className="carte-document-actions">
        {fichierPdf?.id && (
          <button
            type="button"
            className="fichier-action"
            onClick={() => surApercuFichier?.(fichierPdf)}
          >
            <IconeOeil /> Lire
          </button>
        )}
        {fichierWord?.id && (
          <button
            type="button"
            className="fichier-action"
            onClick={() => surOuvrirAvec?.(fichierWord)}
          >
            <IconeFichier extension=".docx" taille={14} /> Word
          </button>
        )}
        {fichierPdf?.id && (
          <button
            type="button"
            className="fichier-action"
            onClick={() => surOuvrirAvec?.(fichierPdf)}
          >
            <IconeFichier extension=".pdf" taille={14} /> PDF
          </button>
        )}
        {fichierExcel?.id && (
          <button
            type="button"
            className="fichier-action"
            onClick={() => surOuvrirAvec?.(fichierExcel)}
          >
            <IconeFichier extension=".xlsx" taille={14} /> Excel
          </button>
        )}
        {(fichierPdf?.id || fichierWord?.id || fichierExcel?.id) && (
          <button
            type="button"
            className="fichier-action"
            onClick={() =>
              surAfficherDossier?.(
                (fichierPdf?.id
                  ? fichierPdf
                  : fichierWord?.id
                    ? fichierWord
                    : fichierExcel) as Fichier,
              )
            }
          >
            <IconeFichier extension="dossier" taille={14} /> Ouvrir le dossier
          </button>
        )}
      </div>
    </div>
  )
}

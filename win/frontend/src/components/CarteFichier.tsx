// Lot 14j-2 : carte « fichier » produite par SAM en fin de réponse. Pendant
// l'écriture : seul le nom du fichier en attente. Après tour_fin (ou session
// rouverte) : même composant que les fichiers du 14j-1 (image affichée, sinon
// carte), aperçu au clic, « Ouvrir avec » / « Télécharger », et pour un
// exécutable « Afficher dans le dossier » seulement. Inexistant/réseau/
// protégé/dossier : carte grise « Fichier introuvable ».
import { carteFichierDe, carteFichierEnAttente, type Fichier } from '../pieces'
import { PieceFichier } from './FichierCarte'

interface CarteFichierProps {
  source: string
  enAttente?: boolean
  fichiersConnus?: Record<string, Fichier>
  surApercuFichier?: (f: Fichier, images?: Fichier[]) => void
  surOuvrirAvec?: (f: Fichier) => void
  surAfficherDossier?: (f: Fichier) => void
}

export default function CarteFichier({
  source,
  enAttente = false,
  fichiersConnus,
  surApercuFichier,
  surOuvrirAvec,
  surAfficherDossier,
}: CarteFichierProps) {
  const carte = enAttente ? carteFichierEnAttente(source) : carteFichierDe(source)
  if (!carte) return null
  if (enAttente) {
    return (
      <div className="carte-fichier-en-attente" role="status">
        Fichier en attente · <span>{carte.nom}</span>
      </div>
    )
  }
  const connu = fichiersConnus?.[carte.chemin]
  if (!connu) {
    return (
      <div className="carte-fichier-en-attente" role="status">
        Fichier en attente · <span>{carte.nom}</span>
      </div>
    )
  }
  if (connu.erreur || connu.dossier || !connu.id) {
    return <div className="carte-fichier-introuvable">Fichier introuvable</div>
  }
  const fichier: Fichier = { ...connu, nom: connu.nom || carte.nom, chemin: carte.chemin }
  return (
    <div className="carte-fichier-message">
      <PieceFichier
        fichier={fichier}
        variante="message"
        surApercu={(f) => surApercuFichier?.(f)}
        surOuvrirAvec={surOuvrirAvec}
        surAfficherDossier={surAfficherDossier}
      />
    </div>
  )
}

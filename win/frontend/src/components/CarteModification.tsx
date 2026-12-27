// Lot 18-3 A : cartes de modification d'un fichier de l'utilisateur.
// - « Modifier ce fichier ? » : avant/après (20 premiers au-delà de 20,
//   avec le nombre total), Modifier / Annuler. Modifier note l'accord
//   (preuve consommée par le backend) puis envoie le message à SAM :
//   cette carte suffit, pas de deuxième demande. Annuler ne touche à rien.
// - Fichier modifié : phrase de ce qui a changé, Lire / Ouvrir /
//   Ouvrir le dossier.
import { useEffect, useRef, useState } from 'react'
import {
  carteFichierModifieDe,
  carteFichierVisibleModifieDe,
  carteModifierFichierDe,
  carteOuvrirFichierDe,
  type Fichier,
} from '../pieces'
import { app } from '../wails'
import IconeFichier, { IconeOeil } from './IconeFichier'

interface CarteModifierProps {
  source: string
  surChoix?: (texte: string) => void
}

export function CarteModifierFichier({ source, surChoix }: CarteModifierProps) {
  // SAM ne recopie que le numéro ; les changements viennent de l'appli.
  const recue = carteModifierFichierDe(source)
  const id = recue?.proposition ?? ''
  const [garde, setGarde] = useState<Record<string, any> | null>(null)
  useEffect(() => {
    if (!id) return
    let vivant = true
    setGarde(null)
    void app.OfficeProposition(id).then((r) => {
      if (vivant) setGarde(r)
    })
    return () => {
      vivant = false
    }
  }, [id])
  const [etat, setEtat] = useState<'attente' | 'envoye' | 'annule' | 'erreur'>(
    'attente',
  )
  const [arretDemande, setArretDemande] = useState(false)
  const suivre = etat === 'envoye' && garde?.visible === true && !garde.fini
  useEffect(() => {
    if (!suivre) return
    // Fini en direct : relu toutes les secondes, 3 minutes au plus.
    let tours = 0
    const minuteur = setInterval(() => {
      tours += 1
      if (tours > 180) clearInterval(minuteur)
      void app.OfficeProposition(id).then((r) => {
        if (r?.fini) setGarde(r)
      })
    }, 1000)
    return () => clearInterval(minuteur)
  }, [suivre, id])
  const envoye = useRef(false)
  if (!recue) return null
  if (!garde || garde.erreur)
    return (
      <div className="carte-modification" role="status">
        <p className="carte-modification-note">
          {garde ? String(garde.erreur) : 'Lecture des changements…'}
        </p>
      </div>
    )
  const carte = carteModifierFichierDe(JSON.stringify(garde))
  if (!carte?.hash) return null

  const modifier = async (
    proposition: string = carte.proposition,
    hash: string = carte.hash,
  ) => {
    if (envoye.current) return
    envoye.current = true
    const reponse = await app.OfficeAccord(proposition, hash)
    if (reponse.erreur) {
      envoye.current = false
      setEtat('erreur')
      return
    }
    setEtat('envoye')
    surChoix?.(
      `Modifier le fichier « ${carte.nom} » (proposition ${proposition}).`,
    )
  }

  return (
    <div
      className="carte-modification"
      role="group"
      aria-label="Modifier ce fichier ?"
    >
      <div className="carte-modification-titre">
        Modifier ce fichier ? <span className="piece-nom">{carte.nom}</span>
      </div>
      {carte.total > 20 && (
        <p className="carte-modification-note">
          {carte.total} changements en tout, voici les 20 premiers.
        </p>
      )}
      <ul className="carte-modification-liste">
        {carte.changements.map((changement, i) => (
          <li key={i}>
            {changement.avant && (
              <span className="carte-modification-avant">
                {changement.avant}
              </span>
            )}
            {changement.avant && changement.apres && (
              <span aria-hidden="true"> → </span>
            )}
            {changement.apres && (
              <span className="carte-modification-apres">
                {changement.apres}
              </span>
            )}
          </li>
        ))}
      </ul>
      {carte.remplacerOriginal && (
        <p className="carte-modification-note">
          Attention : l'original sera remplacé (une sauvegarde sera gardée).
        </p>
      )}
      {carte.note && (!carte.remplacerOriginal || carte.visible) && (
        <p className="carte-modification-note">{carte.note}</p>
      )}
      {garde.fini ? (
        <p className="carte-modification-note" role="status">
          C’est fait.
        </p>
      ) : etat === 'attente' || etat === 'erreur' ? (
        <div className="carte-document-actions">
          <button
            type="button"
            className="fichier-action carte-modification-principal"
            onClick={() => void modifier()}
          >
            {carte.choixCopie ? 'Modifier devant moi' : 'Modifier'}
          </button>
          {carte.choixCopie && (
            <button
              type="button"
              className="fichier-action"
              onClick={() =>
                void modifier(
                  carte.choixCopie!.proposition,
                  carte.choixCopie!.hash,
                )
              }
            >
              Faire une copie
            </button>
          )}
          <button
            type="button"
            className="fichier-action"
            onClick={() => setEtat('annule')}
          >
            Annuler
          </button>
          {etat === 'erreur' && (
            <span role="alert">Accord impossible à noter, réessaie.</span>
          )}
        </div>
      ) : etat === 'envoye' && carte.visible ? (
        <div>
          <p className="carte-modification-note" role="status">
            {arretDemande
              ? 'Arrêt demandé : je m\u2019arrête entre deux changements.'
              : 'D\u2019accord, je modifie devant toi…'}
          </p>
          {!arretDemande && (
            <div className="carte-document-actions">
              <button
                type="button"
                className="fichier-action"
                onClick={() => {
                  setArretDemande(true)
                  void app.OfficeArreterVisible(carte.proposition)
                }}
              >
                Arrêter
              </button>
            </div>
          )}
        </div>
      ) : (
        <p className="carte-modification-note" role="status">
          {etat === 'envoye'
            ? 'D\u2019accord, je m\u2019en occupe…'
            : 'Modification annulée. Ton fichier n\u2019a pas bougé.'}
        </p>
      )}
    </div>
  )
}

interface CarteModifieProps {
  source: string
  enAttente?: boolean
  fichiersConnus?: Record<string, Fichier>
  surApercuFichier?: (f: Fichier, images?: Fichier[]) => void
  surOuvrirAvec?: (f: Fichier) => void
  surAfficherDossier?: (f: Fichier) => void
}

export function CarteFichierModifie({
  source,
  enAttente = false,
  fichiersConnus,
  surApercuFichier,
  surOuvrirAvec,
  surAfficherDossier,
}: CarteModifieProps) {
  const carte = carteFichierModifieDe(source)
  if (!carte) return null
  const connu = fichiersConnus?.[carte.chemin]
  if (enAttente || !connu) {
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
  const extension = carte.nom.includes('.')
    ? '.' + carte.nom.split('.').pop()
    : ''
  return (
    <div className="carte-document">
      <div className="carte-document-titre">
        <IconeFichier extension={extension} taille={22} />
        <span className="piece-nom">{carte.nom}</span>
      </div>
      {carte.phrase && (
        <p className="carte-modification-note">{carte.phrase}</p>
      )}
      <div className="carte-document-actions">
        <button
          type="button"
          className="fichier-action"
          onClick={() => surApercuFichier?.(fichier)}
        >
          <IconeOeil /> Lire
        </button>
        <button
          type="button"
          className="fichier-action"
          onClick={() => surOuvrirAvec?.(fichier)}
        >
          Ouvrir
        </button>
        <button
          type="button"
          className="fichier-action"
          onClick={() => surAfficherDossier?.(fichier)}
        >
          <IconeFichier extension="dossier" taille={14} /> Ouvrir le dossier
        </button>
      </div>
    </div>
  )
}


// Lot 18-3 B : fin du mode Visible. SAM n'a rien enregistré ; Enregistrer
// et Annuler sont les clics de l'utilisateur.
export function CarteFichierVisibleModifie({ source }: { source: string }) {
  const carte = carteFichierVisibleModifieDe(source)
  const [etat, setEtat] = useState<'attente' | 'occupe' | 'fait' | 'erreur'>(
    'attente',
  )
  const [message, setMessage] = useState('')
  if (!carte) return null
  const agir = async (action: 'enregistrer' | 'annuler') => {
    setEtat('occupe')
    const reponse = await app.OfficeVisibleAction(action, carte.proposition)
    if (reponse.erreur) {
      setEtat('erreur')
      setMessage(String(reponse.erreur))
      return
    }
    setEtat('fait')
    setMessage(String(reponse.phrase ?? 'Fait.'))
  }
  return (
    <div className="carte-modification" role="group" aria-label="Fichier modifié devant toi">
      <div className="carte-modification-titre">
        <span className="piece-nom">{carte.nom}</span>
      </div>
      <p className="carte-modification-note">{carte.phrase}</p>
      {etat === 'fait' ? (
        <p className="carte-modification-note" role="status">{message}</p>
      ) : (
        <div className="carte-document-actions">
          <button
            type="button"
            className="fichier-action carte-modification-principal"
            disabled={etat === 'occupe'}
            onClick={() => void agir('enregistrer')}
          >
            Enregistrer
          </button>
          <button
            type="button"
            className="fichier-action"
            disabled={etat === 'occupe'}
            onClick={() => void agir('annuler')}
          >
            Annuler
          </button>
          {etat === 'erreur' && <span role="alert">{message}</span>}
        </div>
      )}
    </div>
  )
}

// Lot 18-3 B : « Montre-moi » sur un fichier fermé.
export function CarteOuvrirFichier({ source }: { source: string }) {
  const carte = carteOuvrirFichierDe(source)
  const [message, setMessage] = useState('')
  if (!carte) return null
  return (
    <div className="carte-modification" role="group" aria-label="Ouvrir le fichier">
      <p className="carte-modification-note">{carte.phrase}</p>
      <div className="carte-document-actions">
        <button
          type="button"
          className="fichier-action carte-modification-principal"
          onClick={() => {
            void app.OfficeOuvrir(carte.chemin).then((r) => {
              setMessage(
                r.erreur
                  ? String(r.erreur)
                  : 'Ouvert : redemande-moi de le modifier devant toi.',
              )
            })
          }}
        >
          Ouvrir
        </button>
        {message && <span role="status">{message}</span>}
      </div>
    </div>
  )
}

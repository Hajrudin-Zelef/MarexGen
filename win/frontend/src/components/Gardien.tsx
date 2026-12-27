// Lot 16E « Gardien du PC » : état du Gardien pour la page Mon PC et
// carte montrée par SAM dans le chat. Même carte de panne, même bouton
// « Appliquer » dans les deux cas : la réparation ne part que sur un
// clic humain suivi d'un accord, l'écran n'envoie à Go que l'identifiant
// de la panne et celui de la réparation (catalogue fermé côté Go). Le
// titre, la cause et l'action affichés viennent toujours de Go, jamais
// du texte de SAM.
import { useCallback, useEffect, useId, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { app, souscrire } from '../wails'
import {
  LIBELLES_PAGES,
  dureeReparationLisible,
  libelleAdminGardien,
  libelleDomaineGardien,
  libelleGravite,
  libelleRetourArriere,
  normaliserEtatGardien,
} from '../monpc'
import type {
  EtatGardien,
  PanneGardien,
  ReparationGardien,
  ResultatGardien,
} from '../monpc'
import './gardien.css'

// Abonnement partagé à « gardien:maj » : le bloc Mon PC et chaque
// carte de SAM écoutent le même événement, or EventsOff de Wails
// retire TOUS les écouteurs d'un nom — un seul abonnement réel,
// redistribué ici, retiré quand plus personne n'écoute.
const ecouteursGardien = new Set<() => void>()
let desabonnerGardien: (() => void) | null = null

function abonnerGardien(cb: () => void): () => void {
  ecouteursGardien.add(cb)
  if (!desabonnerGardien) {
    try {
      const retour = souscrire('gardien:maj', () => {
        for (const ecouteur of [...ecouteursGardien]) ecouteur()
      })
      desabonnerGardien = typeof retour === 'function' ? retour : () => undefined
    } catch {
      // Hors application de bureau : pas d'événements, l'état relu à
      // l'arrivée sur l'écran suffit.
      desabonnerGardien = () => undefined
    }
  }
  return () => {
    ecouteursGardien.delete(cb)
    if (ecouteursGardien.size === 0 && desabonnerGardien) {
      desabonnerGardien()
      desabonnerGardien = null
    }
  }
}

// ── Accord demandé avant chaque action sur le PC ──────────────────
// Vrai dialogue modal : le reste de l'app est inerte tant qu'il est
// ouvert. Le focus va sur « Retour » (le choix sûr) : un second Entrée
// ne valide jamais.
export function DialogueAccord({
  titre, definitif = false, action, bloque = false, surConfirmer, surFermer, children,
}: {
  titre: string
  definitif?: boolean
  action: string
  bloque?: boolean
  surConfirmer: () => void
  surFermer: () => void
  children: ReactNode
}) {
  const dialogue = useRef<HTMLDialogElement | null>(null)
  const retour = useRef<HTMLButtonElement | null>(null)
  const idTitre = useId()

  useEffect(() => {
    const d = dialogue.current
    if (!d) return
    // Sans showModal (vieux moteur, tests), le dialogue s'ouvre quand même.
    if (typeof d.showModal === 'function') d.showModal()
    else d.setAttribute('open', '')
    retour.current?.focus({ preventScroll: true })
    return () => {
      if (typeof d.close === 'function' && d.open) d.close()
    }
  }, [])

  return (
    <dialog
      ref={dialogue}
      className="gardien-accord"
      aria-labelledby={idTitre}
      onCancel={(e) => {
        e.preventDefault()
        surFermer()
      }}
      onKeyDown={(e) => {
        // Échap ferme ce dialogue, pas le volet ou la page derrière.
        if (e.key !== 'Escape') return
        e.preventDefault()
        e.stopPropagation()
        surFermer()
      }}
    >
      <h2 id={idTitre}>{titre}</h2>
      {definitif && (
        <p className="gardien-accord-alerte">Cette action ne peut pas être annulée.</p>
      )}
      {children}
      <div className="gardien-actions">
        <button type="button" ref={retour} className="gardien-bouton" onClick={surFermer}>
          Retour
        </button>
        <button
          type="button"
          className="gardien-bouton gardien-bouton-appliquer"
          disabled={bloque}
          onClick={surConfirmer}
        >
          {action}
        </button>
      </div>
    </dialog>
  )
}

// Ce que l'utilisateur sait AVANT de dire oui : sur la carte et dans le
// dialogue, les mêmes lignes.
function CeQueFeraAppliquer({ reparation }: { reparation: ReparationGardien }) {
  return (
    <div className="gardien-reparation">
      <p className="gardien-reparation-quoi">
        <strong>Ce que fera « Appliquer » : </strong>
        {reparation.description}
      </p>
      <ul className="gardien-reparation-meta">
        <li>Durée : {dureeReparationLisible(reparation.dureeSecondes)}</li>
        <li>{libelleAdminGardien(reparation)}</li>
        {reparation.redemarrage && (
          <li>Un redémarrage du PC sera nécessaire ensuite (jamais sans te le demander)</li>
        )}
        <li className={reparation.retourArriere === 'non' ? 'gardien-sans-retour' : undefined}>
          {libelleRetourArriere(reparation.retourArriere)}
        </li>
      </ul>
    </div>
  )
}

interface CartePanneProps {
  panne: PanneGardien
  // Une réparation est déjà en cours (ou coffre verrouillé) : tous les
  // « Appliquer » sont désactivés, une seule réparation à la fois.
  bloque?: boolean
  raisonBloque?: string
  // Mon PC affiche le résultat au-dessus de la liste (la panne peut
  // disparaître de l'état relu) ; la carte de SAM l'affiche en place.
  afficherResultatLocal?: boolean
  surAppliquer: (panne: PanneGardien, reparation: ReparationGardien) => Promise<ResultatGardien>
  surOuvrirPage: (cle: string) => void
}

export function CartePanneGardien({
  panne,
  bloque = false,
  raisonBloque,
  afficherResultatLocal = true,
  surAppliquer,
  surOuvrirPage,
}: CartePanneProps) {
  const [accord, setAccord] = useState(false)
  const [enCours, setEnCours] = useState(false)
  const [resultat, setResultat] = useState<ResultatGardien | null>(null)
  const idTitre = useId()
  const reparation = panne.reparation

  async function appliquer() {
    if (!reparation || bloque || enCours) return
    setAccord(false)
    setEnCours(true)
    setResultat(null)
    try {
      const r = await surAppliquer(panne, reparation)
      if (afficherResultatLocal) setResultat(r)
    } catch {
      if (afficherResultatLocal) {
        setResultat({
          resultat: 'Rien fait',
          message: "L'application ne répond pas : rien n'a été lancé.",
          etat: normaliserEtatGardien(null),
        })
      }
    } finally {
      setEnCours(false)
    }
  }

  return (
    <article
      className={`gardien-panne gravite-${panne.gravite}`}
      aria-labelledby={idTitre}
      data-panne={panne.id}
      tabIndex={-1}
    >
      <p className="gardien-panne-entete">
        <span className={`gardien-gravite gravite-${panne.gravite}`}>
          {libelleGravite(panne.gravite)}
        </span>
        <span className="gardien-domaine">{libelleDomaineGardien(panne.domaine)}</span>
      </p>
      <h3 id={idTitre} className="gardien-panne-titre">{panne.titre}</h3>
      <p className="gardien-cause">
        {panne.certitude === 'sûre' ? 'Cause (sûre) : ' : 'Cause probable : '}
        {panne.cause}
      </p>
      {panne.solution && (
        <p className="gardien-solution">
          <strong>Solution : </strong>
          {panne.solution}
        </p>
      )}
      {reparation && <CeQueFeraAppliquer reparation={reparation} />}
      {panne.preuve && (
        <details className="gardien-preuve">
          <summary>Preuve</summary>
          <p>{panne.preuve}</p>
        </details>
      )}

      {resultat && (
        <p className="gardien-resultat" role="status">
          <strong>{resultat.resultat}</strong>
          {resultat.message ? ` — ${resultat.message}` : ''}
        </p>
      )}
      {enCours && (
        <p className="gardien-en-cours" role="status">
          Réparation en cours… l'état réel sera relu avant de conclure.
        </p>
      )}
      {bloque && reparation && !enCours && (
        <p className="gardien-note">
          {raisonBloque ?? 'Une réparation est déjà en cours : attends sa fin.'}
        </p>
      )}

      <div className="gardien-actions">
        {reparation && (
          <button
            type="button"
            className="gardien-bouton gardien-bouton-appliquer"
            disabled={bloque || enCours}
            aria-label={`Appliquer la réparation : ${panne.titre}`}
            onClick={() => setAccord(true)}
          >
            {enCours ? 'Réparation en cours…' : 'Appliquer'}
          </button>
        )}
        {panne.pageWindows && (
          <button
            type="button"
            className="gardien-bouton"
            onClick={() => surOuvrirPage(panne.pageWindows as string)}
          >
            {LIBELLES_PAGES[panne.pageWindows] ?? 'Ouvrir la page Windows'}
          </button>
        )}
      </div>

      {accord && reparation && (
        <DialogueAccord
          titre={panne.titre}
          definitif={reparation.confirmation || reparation.retourArriere === 'non'}
          action="Confirmer et appliquer"
          bloque={bloque || enCours}
          surConfirmer={() => void appliquer()}
          surFermer={() => setAccord(false)}
        >
          <CeQueFeraAppliquer reparation={reparation} />
        </DialogueAccord>
      )}
    </article>
  )
}

// Bouton « Annuler » d'une réparation passée, avec le même accord.
export function BoutonAnnulerReparation({ titre, enCours, bloque, surAnnuler }: {
  titre: string
  enCours: boolean
  bloque: boolean
  surAnnuler: () => void
}) {
  const [accord, setAccord] = useState(false)
  return (
    <>
      <button
        type="button"
        className="gardien-bouton"
        disabled={bloque}
        aria-label={`Annuler la réparation : ${titre}`}
        onClick={() => setAccord(true)}
      >
        {enCours ? 'Annulation en cours…' : 'Annuler'}
      </button>
      {accord && (
        <DialogueAccord
          titre={`Annuler la réparation : ${titre}`}
          action="Confirmer et annuler"
          bloque={bloque}
          surConfirmer={() => {
            setAccord(false)
            surAnnuler()
          }}
          surFermer={() => setAccord(false)}
        >
          <p>L'ancien état sera remis, puis vérifié par relecture.</p>
        </DialogueAccord>
      )}
    </>
  )
}

// ── État du Gardien pour la page Mon PC ───────────────────────────
// L'état vient de Go : relu à l'arrivée sur l'écran, au retour après
// fermeture pendant une réparation, et à chaque événement
// « gardien:maj ». Rien n'est gardé d'une visite à l'autre.
export interface ResultatAffiche extends ResultatGardien {
  panneId: string
}

export interface GardienMonPC {
  etat: EtatGardien | null
  enDiagnostic: boolean
  resultat: ResultatAffiche | null
  annulation: string | null // panne dont l'annulation est en cours
  chercher: () => void
  appliquer: (panne: PanneGardien, reparation: ReparationGardien) => Promise<ResultatGardien>
  annuler: (panneId: string) => void
}

function resultatPropre(panneId: string, r: Partial<ResultatGardien> | null | undefined): ResultatAffiche {
  return {
    panneId,
    resultat: r?.resultat ?? 'Rien fait',
    message: r?.message ?? '',
    etat: normaliserEtatGardien(r?.etat),
  }
}

export function useGardien(visible: boolean, surAvis: (texte: string | null) => void): GardienMonPC {
  const [etat, setEtat] = useState<EtatGardien | null>(null)
  const [recherche, setRecherche] = useState(false)
  const [resultat, setResultat] = useState<ResultatAffiche | null>(null)
  const [annulation, setAnnulation] = useState<string | null>(null)
  const dejaVisible = useRef(visible)
  const vivant = useRef(true)

  const relire = useCallback(() => {
    app
      .GardienEtat()
      .then((e) => {
        if (vivant.current) setEtat(normaliserEtatGardien(e))
      })
      .catch(() => {
        if (vivant.current) surAvis('État du Gardien illisible pour le moment.')
      })
  }, [surAvis])

  useEffect(() => {
    vivant.current = true
    relire()
    const desabonner = abonnerGardien(relire)
    return () => {
      vivant.current = false
      desabonner()
    }
  }, [relire])

  // Retour sur l'écran (fermé pendant une réparation) : état relu.
  useEffect(() => {
    if (visible && !dejaVisible.current) relire()
    dejaVisible.current = visible
  }, [visible, relire])

  function chercher() {
    if (recherche || etat?.enCours || etat?.verrouille) return
    surAvis(null)
    setResultat(null)
    setRecherche(true)
    app
      .GardienChercher()
      .then((e) => setEtat(normaliserEtatGardien(e)))
      .catch(() => surAvis('Recherche des pannes impossible pour le moment.'))
      .finally(() => setRecherche(false))
  }

  async function appliquer(
    panne: PanneGardien,
    reparation: ReparationGardien,
  ): Promise<ResultatGardien> {
    surAvis(null)
    setResultat(null)
    try {
      const propre = resultatPropre(panne.id, await app.GardienAppliquer(panne.id, reparation.id))
      setEtat(propre.etat)
      setResultat(propre)
      return propre
    } catch (erreur) {
      surAvis("L'application ne répond pas : rien n'a été lancé.")
      throw erreur
    }
  }

  function annuler(panneId: string) {
    if (annulation) return
    surAvis(null)
    setResultat(null)
    setAnnulation(panneId)
    app
      .GardienAnnuler(panneId)
      .then((r) => {
        const propre = resultatPropre(panneId, r)
        setEtat(propre.etat)
        setResultat(propre)
      })
      .catch(() => surAvis("Retour en arrière impossible : l'application ne répond pas."))
      .finally(() => setAnnulation(null))
  }

  return {
    etat,
    // Go dit « en cours » aussi pendant une réparation : ce n'est pas une recherche.
    enDiagnostic: recherche || Boolean(etat?.enCours && !etat.reparationEnCours),
    resultat, annulation, chercher, appliquer, annuler,
  }
}

// ── Carte de SAM : :::carte {"type":"gardien","panne":"<id>"} ::: ──
// Lit la vraie panne auprès de Go (GardienPanne) : le texte de SAM ne
// remplace jamais le titre, la cause ni l'action affichés. SAM ne
// peut pas appliquer — seul le clic humain sur « Appliquer » le peut.
export function CarteGardienSAM({ panneId }: { panneId: string }) {
  const [panne, setPanne] = useState<PanneGardien | null>(null)
  const [etat, setEtat] = useState<EtatGardien | null>(null)
  const [chargee, setChargee] = useState(false)
  const [avis, setAvis] = useState<string | null>(null)
  // Après un clic « Appliquer », le résultat affiché reste : un
  // événement « gardien:maj » ne doit pas le remplacer par
  // « cette panne n'est plus là ».
  const resultatAffiche = useRef(false)

  useEffect(() => {
    let vivant = true
    const relire = () => {
      app
        .GardienPanne(panneId)
        .then((r) => {
          if (!vivant || resultatAffiche.current) return
          setEtat(normaliserEtatGardien(r?.etat))
          setPanne(r?.trouvee && r?.panne ? r.panne : null)
          setChargee(true)
        })
        .catch(() => {
          if (!vivant || resultatAffiche.current) return
          setPanne(null)
          setChargee(true)
        })
    }
    relire()
    const desabonner = abonnerGardien(relire)
    return () => {
      vivant = false
      desabonner()
    }
  }, [panneId])

  async function appliquer(
    p: PanneGardien,
    reparation: ReparationGardien,
  ): Promise<ResultatGardien> {
    const r = await app.GardienAppliquer(p.id, reparation.id)
    const propre: ResultatGardien = {
      resultat: r?.resultat ?? 'Rien fait',
      message: r?.message ?? '',
      etat: normaliserEtatGardien(r?.etat),
    }
    resultatAffiche.current = true
    setEtat(propre.etat)
    // Panne toujours là après relecture : carte fraîche de Go.
    const fraiche = propre.etat.pannes.find((x) => x.id === p.id)
    if (fraiche) setPanne(fraiche)
    return propre
  }

  function ouvrirPage(cle: string) {
    setAvis(null)
    app
      .MonPCOuvrirPageWindows(cle)
      .then((r) => {
        if (r?.erreur) setAvis(`Page Windows indisponible : ${r.erreur}`)
      })
      .catch(() => setAvis('Page Windows indisponible.'))
  }

  if (!chargee) {
    return (
      <div className="carte gardien-carte-sam">
        <p className="gardien-note" role="status">Lecture de la panne…</p>
      </div>
    )
  }
  if (etat?.verrouille) {
    return (
      <div className="carte gardien-carte-sam">
        <p className="gardien-note">
          Coffre verrouillé : déverrouille l'application pour voir cette panne.
        </p>
      </div>
    )
  }
  if (!panne) {
    return (
      <div className="carte gardien-carte-sam">
        <p>Cette panne n'est plus là. Elle a peut-être déjà été réparée.</p>
      </div>
    )
  }
  return (
    <div className="carte gardien-carte-sam">
      {avis && (
        <p className="gardien-avis" role="status">{avis}</p>
      )}
      <CartePanneGardien
        panne={panne}
        bloque={Boolean(etat?.reparationEnCours)}
        surAppliquer={appliquer}
        surOuvrirPage={ouvrirPage}
      />
    </div>
  )
}
